"""Screen the team corpus for drug-specific repurposing research.

This is a separate, retrospective task. It uses recorded indications to
screen candidates, so the old indication-recovery labels cannot evaluate it.
No paper judgments enter this module. Human review happens after ranking.
"""

import json
import re
from collections import Counter, defaultdict

from .engine import literature_names, query_text
from .entities import normalize
from .ingestion import table_rows
from .io import digest
from .reference_adapter import lexical_query
from .team import disease_id, drug_key

# BM25 orders comparable evidence. The patterns below decide what can enter.
EXPANSION = "repurposing repurpose repurposed drug repositioning new therapeutic indication"
INTENT = re.compile(
    r"\bre[- ]?purpos\w*\b|\bdrug re[- ]?position\w*\b|"
    r"\bre[- ]?position(?:ed|ing) (?:of )?(?:an? |existing |approved )*(?:drugs?|medications?)\b|"
    r"\b(?:new therapeutic (?:uses?|indications?)|previously approved|originally "
    r"(?:developed|approved)|used for other indications)\b",
    re.I,
)
# A title that merely describes a screen still needs a specific candidate sentence.
ROLE = re.compile(
    r"\b(?:candidates?|identified|top[- ]ranked|prioriti[sz]ed|promising|"
    r"potential (?:benefits?|therap\w*|treatment)|neuroprotect\w*|investigat\w*|"
    r"proposed|predicted|therapeutic (?:potential|effects?)|validated)\b",
    re.I,
)
EXCLUDE = re.compile(
    r"\b(?:imag(?:e|ing)|tracers?|diagnosti\w*|pricing|prices?|costs?|"
    r"adverse (?:events?|effects?|reactions?)|toxicit(?:y|ies)|poisoning|risk of developing|"
    r"contraindications?|comparators?|negative controls?|positive controls?|standard drugs?|"
    r"first[- ]line|already used|current standard|derivatives of|apart from|"
    r"established treatment|early detection|(?:no|without) (?:evidence of )?repurposing)\b",
    re.I,
)
# These are literal source-label cues, not a biomedical ontology. Never infer
# influenza from a substring such as "Haemophilus influenzae pneumonia".
INFECTIOUS = re.compile(
    r"\b(?:infections?|infective|bacterial|viral|hiv|hepatitis [bc]|tuberculosis|"
    r"malaria|candidiasis|herpes simplex|leprosy|leishmaniasis|cytomegalovirus)\b",
    re.I,
)
INFLUENZA = {"Influenza", "Influenza due to Influenza A virus"}


def indications(settings):
    """Join approved events by ID. Reject changed exports until preparation is rerun."""
    paths = settings.paths
    if not paths.team or settings.evaluation.cutoff_year is not None:
        raise ValueError("Repurposing requires the retrospective team collection.")
    report = json.loads((paths.processed / "ingestion-report.json").read_text())
    hashes = {item["path"]: item["sha256"] for item in report["inputs"]}

    def rows(name):
        path = paths.team / "Processed" / name
        if digest(path) != hashes.get("team/Processed/" + name):
            raise ValueError("Indications changed. Prepare and index the team data again.")
        return table_rows(path)

    approved, mapped = defaultdict(set), defaultdict(set)
    for row in rows("repodb_all.csv"):
        if row["status"] == "approved" and row["ind_name"].strip():
            approved[drug_key(row["drug_id"])].add(row["ind_name"])

    flags = []
    for row in rows("repodb_pairs_in_scope.csv"):
        drug = drug_key(row["drug_id"])
        matches = approved[drug].intersection(row["repodb_indications"].split("|"))
        if not matches:
            continue
        if row["disease_id"] == "influenza" and not matches.intersection(INFLUENZA):
            flags.append(dict(id=drug, uses=sorted(matches)))
            continue
        mapped[drug].add(disease_id(row["disease_id"]))
    return approved, mapped, flags


def is_infectious(use):
    return use in INFLUENZA or bool(INFECTIOUS.search(use))


def mentions(text, names):
    """Check word boundaries and punctuation using the same normalizer as the registry."""
    words = " " + normalize(text) + " "
    return any(" " + normalize(name) + " " in words for name in names)


def signal(paper, target, drug):
    """Return an explainable match tier, or hold the drug-paper link for review."""
    title = paper.title
    if EXCLUDE.search(title):
        return "context"
    names = literature_names(target)
    target_title = mentions(title, names)
    drug_title = mentions(title, [drug.name])
    cue_title = INTENT.search(title)

    # In "repurposing X affects Y levels", Y can be a biomarker rather
    # than the proposed therapy. Hold background and control mentions.
    context = re.compile(
        rf"\b{re.escape(drug.name)}\s+(?:levels?|concentrations?|as (?:a )?control)\b|"
        rf"\b(?:compared (?:with|to)|versus|vs\.?|induced by)\s+{re.escape(drug.name)}\b|"
        rf"\b{re.escape(drug.name)}[- ]induced\b",
        re.I,
    )
    if context.search(title):
        return "context"

    if target_title and drug_title and cue_title:
        return "title"
    # Query provenance alone cannot make an abstract about another disease relevant.
    # Check each candidate separately, including in multi-drug review articles.
    signals = set()
    incidental = False
    for sentence in re.split(r"(?<=[.!?])\s+", paper.abstract):
        if not mentions(sentence, [drug.name]):
            continue
        if EXCLUDE.search(sentence) or context.search(sentence):
            incidental = True
            continue
        if not (target_title or mentions(sentence, names)):
            continue
        if INTENT.search(sentence) and (
            drug_title or ROLE.search(sentence) or re.search(r"\bre[- ]?purpos\w*", sentence, re.I)
        ):
            signals.add("sentence")
        if cue_title and ROLE.search(sentence):
            signals.add("candidate")
    if "sentence" in signals:
        return "sentence"
    if "candidate" in signals:
        return "candidate"
    if incidental:
        return "context"
    # The title itself names the studied pair. Require a direct repurposing
    # cue in the abstract here, as "previously approved" alone is ambiguous.
    if target_title and drug_title and re.search(r"\bre[- ]?purpos\w*", paper.abstract, re.I):
        return "pair"
    return "unclear"


TIERS = ["title", "sentence", "pair", "candidate"]


def screen_target(engine, target, rows, approved, mapped, include_text):
    """Search all linked papers with an intent cue before imposing any top-k limit."""
    # The baseline uses engine.retrieve(), which stops at 200. Use the same
    # homework BM25 directly here, with an expanded query and no truncation.
    query = query_text(target)
    scores = dict(lexical_query(engine.ranker, query + " " + EXPANSION, "bm25"))
    pool = {i for i, _ in engine.retrieve(query, "bm25")}
    named = literature_names(target)
    groups, held, skipped = defaultdict(list), [], Counter()
    for i in rows:
        paper = engine.documents[i]
        pmid = paper.id.removeprefix("pubmed:")
        for key in sorted(set(paper.entity_ids)):
            drug = engine.registry.entities[key]
            if drug.kind != "drug":
                continue
            if not drug.approved or not engine.candidate_allowed(drug):
                skipped["ingredient"] += 1
                continue
            # A different use must actually be recorded. An absent approval
            # for this target says nothing about novelty or chronology.
            if not approved.get(key):
                skipped["missing"] += 1
                continue
            if target.id in mapped.get(key, ()) or any(mentions(u, named) for u in approved[key]):
                skipped["known"] += 1
                continue
            match = signal(paper, target, drug)
            if match not in TIERS:
                held.append(dict(drug=key, pmid=pmid, flag=match))
                continue
            entry = dict(
                pmid=pmid,
                year=paper.publication_date.year if paper.publication_date else None,
                signal=match,
                in_pool=i in pool,
                bm25=round(scores.get(i, 0), 6),
            )
            if include_text:  # Only the private FastAPI response includes paper text.
                entry["title"] = paper.title
            groups[key].append(entry)

    def order(item):
        return TIERS.index(item["signal"]), -item["bm25"], item["pmid"]

    results = []
    for key, evidence in groups.items():
        evidence.sort(key=order)
        results.append(dict(drug=key, papers=evidence))
    results.sort(key=lambda r: (order(r["papers"][0]), r["drug"]))
    # Freeze one lead paper per baseline drug for a separate, matched review.
    baseline = engine.search(target.id, method="bm25", aggregation="max", k=10)
    leads = [
        dict(drug=r.entity.id, pmid=r.evidence[0].document_id.removeprefix("pubmed:"))
        for r in baseline.results
    ]
    return dict(
        id=target.id,
        name=target.name,
        intent_papers=len(rows),
        skipped=dict(skipped),
        results=results,
        held=held,
        baseline=leads,
    )


def build_screen(engine, *, include_text=False):
    """Run once per local server or export. The public output contains no paper text."""
    approved, mapped, flags = indications(engine.settings)
    targets = engine.settings.diseases
    linked = defaultdict(list)
    target_ids = {d.id for d in targets}
    for i, paper in enumerate(engine.documents):
        if INTENT.search(paper.text):
            for key in sorted(target_ids.intersection(paper.entity_ids)):
                linked[key].append(i)
    lists = [
        screen_target(engine, d, linked[d.id], approved, mapped, include_text) for d in targets
    ]
    # Only include the small set of drug records needed to display and judge these lists.
    ids = {
        item["drug"]
        for t in lists
        for group in ("results", "baseline", "held")
        for item in t[group]
    }
    drugs = {}
    for key in sorted(ids):
        drug = engine.registry.entities[key]
        uses = sorted(approved[key], key=lambda s: (not is_infectious(s), len(s), s))
        drugs[key] = dict(
            name=drug.name,
            bbb=drug.bbb,
            uses=uses[:3],
            total=len(uses),
            infectious=bool(uses and is_infectious(uses[0])),
        )
    return dict(
        schema=1,
        index=engine.manifest["index_hash"],
        targets=lists,
        drugs=drugs,
        influenza_flags=flags,
    )
