"""Adapter for annual PubMed exports and the team's keyed repoDB/B3DB tables.

Keep the vocabulary, paper links and pair outcomes independent. Each output row
can be traced to the original files without mutating the teammate's exports.
"""

import csv
import io
import re
from collections import Counter, defaultdict
from datetime import date

from .entities import Registry, normalize
from .ingestion import approved_ingredients, table_rows
from .io import atomic_text, digest, read_jsonl, write_json, write_jsonl
from .models import Document, Entity, Judgment

EXCLUDED_TYPES = {
    "Retracted Publication",
    "Retraction of Publication",
    "Published Erratum",
    "Editorial",
    "Comment",
    "Letter",
}
BBB = {"BBB+": "positive", "BBB-": "negative", "conflict": "conflicting", "unknown": None}
FAILED = {"suspended", "terminated", "withdrawn"}


def write_table(path, rows):
    rows = list(rows)
    if not rows:
        atomic_text(path, "")
        return
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic_text(path, buffer.getvalue())


def unique(rows, fields):
    """Index a table by one or more columns, rejecting blank and duplicate keys."""
    result = {}
    for row in rows:
        key = tuple(row[k].strip() for k in fields)
        if not all(key) or key in result:
            raise ValueError(f"Missing or duplicate {fields} key {key}")
        result[key] = row
    return result


def cleaned(text):
    return " ".join(re.sub("<[^>]*>", " ", text).split())


def disease_id(tag):
    return "disease:" + tag.replace("_", "-")


def drug_key(db):
    return "drug:" + db.lower()


SALT_TOKENS = frozenset(
    """
    acetate adipate anhydrous arginine aspartate baclofen benzoate besilate
    besylate bicarbonate bitartrate
    bromide calcium carbonate chloride citrate diethanolamine dihydrate
    dihydrochloride dipotassium disodium edisylate embonate esylate fumarate
    gluconate hemihydrate hyclate hydrobromide hydrochloride iodide isethionate
    camsylate decanoate edetate enanthate estolate gluceptate hippurate
    lactate lactobionate laurate lysine magnesium malate maleate mandelate
    meglumine mesilate mesylate monohydrate napadisylate napsylate nicotinate
    nitrate olamine oxalate palmitate pamoate phosphate potassium propionate
    pantothenate salicylate sebacate sodium stearate subacetate succinate
    sulfate sulphate tannate tartrate teoclate tosilate tosylate
    trifluoroacetate trihydrate tromethamine undecanoate valerate xinafoate
    """.split()
)


def strip_salt(key):
    """Remove trailing salt and hydrate tokens from a normalised ingredient name."""
    tokens = key.split()
    while len(tokens) > 1 and tokens[-1] in SALT_TOKENS:
        tokens = tokens[:-1]
    stripped = " ".join(tokens)
    if stripped == key or len(stripped) < 4:
        return ""
    return stripped


def salt_normalized_index(ingredients):
    """Map each salt-stripped ingredient name to its FDA records."""
    grouped = defaultdict(list)
    for ingredient, records in ingredients.items():
        base = strip_salt(ingredient)
        if base and base not in ingredients:
            grouped[base].extend(records)
    return grouped


def quarantine_name(value):
    return not value.strip() or value.strip().upper() == "NA"


def screen(row, abstract, bounds, seen):
    """Return the first reason for dropping a paper so exclusions add up."""
    if row["language"] != "eng":
        return "language"
    if len(abstract) < 150:
        return "short"
    if EXCLUDED_TYPES.intersection(row["pub_types"]):
        return "publication_type"
    if row["year"] not in bounds:
        return "article_year"
    if abstract in seen:
        return "duplicate_abstract"
    return "kept"


def read_collection(files, settings, counts):
    """Merge by PMID before exclusions and keep all source query keys, even repeats."""
    a = settings.acquisition
    bounds = range(a.pubmed_start_year, a.pubmed_end_year + 1)
    scope = {d.id for d in settings.diseases}
    if {disease_id(p.stem) for p in files} != scope or len(files) != len(scope):
        raise ValueError("Expected one PubMed JSONL file per configured disease")
    # One PMID may appear in two files or years. Keep the article once,
    # all its original search keys, and the raw size of every annual search.
    records, origins, cells = {}, defaultdict(list), Counter()
    for path in sorted(files):
        for row in read_jsonl(path):
            pmid = str(row["pmid"])
            tag, year = row.pop("query_disease_id"), row.pop("query_year")
            if not pmid.isdecimal() or tag != path.stem or year not in bounds:
                raise ValueError(f"Invalid collection key {path.name}, {pmid}, {tag}, {year}")
            # The two search fields can differ, but the article must agree.
            if pmid in records and records[pmid] != row:
                raise ValueError(f"Inconsistent records for PMID {pmid}")
            records[pmid] = row
            origins[pmid].append((tag, year))
            cells[tag, year] += 1
            counts["raw_rows"] += 1
            counts["year_mismatch_rows"] += row["year"] != year
    if max(cells.values(), default=0) > a.pubmed_per_disease:
        raise ValueError("Annual query cap exceeded")
    counts["unique_pmids"] = len(records)
    counts["repeated_rows"] = counts["raw_rows"] - len(records)
    counts["multi_query_pmids"] = sum(len({t for t, _ in v}) > 1 for v in origins.values())
    counts["observed_cells"] = len(cells)
    counts["at_cap_cells"] = sum(n == a.pubmed_per_disease for n in cells.values())
    # An empty cell means no rows were supplied. It could also be a missing export.
    grid = [
        dict(query_disease_id=p.stem, query_year=y, rows=cells[p.stem, y])
        for p in sorted(files)
        for y in bounds
    ]
    counts["unobserved_cells"] = len(grid) - len(cells)
    return records, origins, grid, bounds


def link_collection(files, settings, matcher, counts):
    """Convert accepted articles to searchable documents and log every exclusion."""
    records, origins, grid, bounds = read_collection(files, settings, counts)
    linked, ledger, seen = [], [], {}
    for pmid, row in records.items():
        abstract = cleaned(row["abstract"])
        reason = screen(row, abstract, bounds, seen)
        counts[reason] += 1
        # Disease links come from the original PubMed searches. An additional
        # MeSH subject heading must match both the configured name and ID.
        tags = sorted({disease_id(t) for t, _ in origins[pmid]})
        mesh = {m["name"]: m["ui"] for m in row["mesh"]}
        extra = sorted(
            d.id
            for d in settings.diseases
            if d.id not in tags and d.name in mesh and mesh[d.name] in d.identifiers["mesh"]
        )
        ledger.append(
            dict(
                pmid=pmid,
                query_keys=origins[pmid],
                article_year=row["year"],
                journal=row.get("journal"),
                language=row["language"],
                publication_types=row["pub_types"],
                query_tags=tags,
                mesh_extra=extra,
                disposition=reason,
                duplicate_of=seen.get(abstract),
            )
        )
        if reason != "kept":
            continue
        seen[abstract] = pmid
        title = cleaned(row["title"])
        # Match canonical drug names in text only. A drug mentioned five times
        # still supplies one link, and a paper with no drug stays in the index.
        drugs = matcher.mentions(title) | matcher.mentions(abstract)
        counts["documents_with_drug"] += bool(drugs)
        linked.append(
            Document(
                id="pubmed:" + pmid,
                source="pubmed",
                title=title,
                abstract=abstract,
                publication_date=date(row["year"], 12, 31),
                date_precision="year",
                mesh=list(mesh),
                mesh_ids=mesh,
                chemicals=row["chemicals"],
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                entity_ids=sorted(set(tags + extra) | drugs),
            )
        )
    if not linked:
        raise ValueError("No usable PubMed records")
    return sorted(linked, key=lambda d: d.id), ledger, grid


def read_decisions(path, fields, inputs):
    if not path.exists():
        return {}
    inputs.append(path)
    rows = unique(table_rows(path), fields)
    for key, row in rows.items():
        if not row["reviewer"].strip() or not row["reason"].strip():
            raise ValueError(f"Missing reviewer or reason for {key}")
    return rows


def possible_ingredients(key, ingredients):
    """Suggest longer or shorter names to review. Never approve a partial match."""
    if not key:
        return []
    suggestions = set()
    for ingredient, applications in ingredients.items():
        if ingredient.startswith(key + " ") or key.startswith(ingredient + " "):
            for name, _, _ in applications:
                suggestions.add(name)
    return sorted(suggestions)


def catalogue(drugs, labels, applications, raw, mappings, counts):
    """Use only canonical names for text links. Never union all names sharing a DB ID."""
    ids = unique(drugs, ["drug_id"])
    bbb = unique(labels, ["drug_id"])
    if ids.keys() != bbb.keys() or not mappings.keys() <= ids.keys():
        raise ValueError("Unmatched DrugBank keys in BBB or review table")
    # repoDB sometimes lists several names for one ID. Keep these for review
    # without silently adding every variant as a new search term.
    names = defaultdict(set)
    for row in raw:
        names[row["drug_id"]].add(row["drug_name"] or "(missing)")
    ingredients = defaultdict(list)
    for name, _, application, since in approved_ingredients(applications, counts):
        ingredients[normalize(name)].append((name, application, since))
    if not ingredients:
        raise ValueError("Missing original single-ingredient FDA approval data")
    salt_index = salt_normalized_index(ingredients)
    # The registry resolves typed IDs. The smaller matcher scans papers.
    # The audit records why each drug was or was not eligible to appear.
    registry, matcher, audit = Registry(), Registry(), {}
    for (db,), row in ids.items():
        label = bbb[(db,)]
        name = row["drug_name"].strip()
        if label["drug_name"].strip() != name or label["bbb_label"] not in BBB:
            raise ValueError(f"Inconsistent BBB record for {db}")
        if not re.fullmatch(r"DB\d+", db):
            raise ValueError(f"Invalid DrugBank key {db}")
        key = normalize(name) if not quarantine_name(name) else ""
        review = mappings.get((db,))
        # A human override must still point at an ingredient present in the FDA file.
        lookup = normalize(review["ingredient"]) if review else key
        matches = ingredients.get(lookup, []) if key else []
        salt_matched = False
        if key and not matches and not review:
            salt_matches = salt_index.get(key, [])
            if salt_matches:
                matches, salt_matched = salt_matches, True
        if review and not matches:
            raise ValueError(f"Unverified ingredient or unknown drug in review for {db}")
        dates = [d for _, _, d in matches if d]
        identifiers = {"drugbank": [db]}
        sources = ["team:drugs", "team:drug_bbb"]
        if matches:
            identifiers["fda_application"] = sorted({app for _, app, _ in matches})
            sources.append("openfda:drugsfda")
        if salt_matched:
            sources.append("normalized:salt")
        if review:
            sources.append("reviewed:ingredient")
        entity = Entity(
            id=drug_key(db),
            name=name if key else f"Unresolved {db}",
            kind="drug",
            aliases=[db],
            identifiers=identifiers,
            sources=sources,
            bbb=BBB[label["bbb_label"]],
            approved=True if matches else None,
            approved_since=min(dates, default=None),
        )
        registry.add(entity)
        # Short strings can also be ordinary words or abbreviations.
        if len(key) >= 4:
            matcher.add(Entity(id=entity.id, name=name, kind="drug"))
        candidates = [] if matches else possible_ingredients(key, ingredients)
        approval_match = "unknown"
        if matches:
            if review:
                approval_match = "reviewed"
            else:
                approval_match = "salt_normalized" if salt_matched else "exact"
        audit[db] = dict(
            drug_id=db,
            name=name,
            source_names="|".join(sorted(names[db])),
            identity_flag=not key or len(names[db]) > 1,
            approval_match=approval_match,
            matched_ingredients="|".join(sorted({m[0] for m in matches})),
            possible_ingredients="|".join(candidates),
            application_ids="|".join(identifiers.get("fda_application", [])),
            bbb=label["bbb_label"],
            bbb_via=label["matched_via"],
            bbb_matches=label["b3db_matches"],
        )
    if matcher.ambiguous_aliases:
        raise ValueError("Ambiguous canonical names in team vocabulary")
    return registry, matcher, audit


def pair_tables(rows, raw, audit, scope, decisions):
    """Build the main answer key, two sensitivity checks and a human review table."""
    # Group source events by drug and indication. One broad disease can
    # cover several indication names, each with multiple trial outcomes.
    pairs = unique(rows, ["drug_id", "disease_id"])
    events, approved = defaultdict(list), defaultdict(set)
    for r in raw:
        events[r["drug_id"], r["ind_name"]].append(r)
        if r["status"] == "approved":
            approved[r["drug_id"]].add(r["ind_name"])
    columns = {"primary": [], "update": [], "exclude_mixed": []}
    ledger, used = [], set()
    for (db, tag), row in sorted(pairs.items()):
        disease = disease_id(tag)
        if row["category"] != "neurological":
            if disease in scope:
                raise ValueError(f"Wrong category for {tag}")
            continue
        if disease not in scope or db not in audit:
            raise ValueError(f"Unresolved team pair {db}, {tag}")
        inds = set(row["repodb_indications"].split("|"))
        if any((db, i) not in events for i in inds):
            raise ValueError(f"Unmatched indication for {db}, {tag}")
        group = [e for i in inds for e in events[db, i]]
        statuses = {e["status"] for e in group}
        other = len(approved[db] - inds)

        # Main policy: any approval within this disease group is a positive.
        # The progress update additionally required another approved indication.
        # A group containing only stopped outcomes is negative under both rules.
        positive = "approved" in statuses
        mixed = positive and len(statuses) > 1
        main = "relevant" if positive else "non_relevant"
        update = main
        if positive and not other:
            update = "unjudged"

        # Check our reconstruction against the supplied table before overrides.
        reported = {"approved"} if positive else statuses
        if (
            statuses - (FAILED | {"approved"})
            or reported != set(row["repodb_status"].split("/"))
            or other != int(row["n_other_approved_indications"])
            or update != row["relevance"]
        ):
            raise ValueError(f"Outcome disagrees with repoDB for {db}, {tag}")
        decision = decisions.get((db, tag))
        if decision:
            used.add((db, tag))
            main = decision["decision"]
            if main not in {"relevant", "non_relevant", "unjudged"}:
                raise ValueError(f"Unknown decision for {db}, {tag}")
        # The third check drops mixed histories. Unjudged pairs stay visible
        # in the ledger but never become negative examples in the answer keys.
        for column, label in (
            ("primary", main),
            ("update", update),
            ("exclude_mixed", "unjudged" if mixed else main),
        ):
            if label != "unjudged":
                columns[column].append(
                    Judgment(
                        drug_id=drug_key(db),
                        disease_id=disease,
                        relevance=int(label == "relevant"),
                        source="reviewed" if decision and column != "update" else "team:repodb",
                        status="/".join(sorted(statuses)),
                    )
                )
        # Drug eligibility is separate from pair relevance. Keep positives
        # without an FDA match in the recall denominator and flag them here.
        info = audit[db]
        flags = []
        if mixed:
            flags.append("approved_and_stopped")
        if info["identity_flag"] or info["name"] != row["drug_name"]:
            flags.append("check_name")
        if info["approval_match"] == "unknown" and positive:
            flags.append("no_exact_FDA_match")
        if info["bbb"] == "conflict":
            flags.append("BBB_conflict")
        ledger.append(
            dict(
                drug_id=db,
                disease_id=tag,
                drug_name=info["name"],
                pair_name=row["drug_name"],
                indication_names=row["repodb_indications"],
                indication_ids="|".join(sorted({e["ind_id"] for e in group})),
                statuses="|".join(sorted(statuses)),
                n_other_approved=other,
                primary=main,
                update=update,
                mixed=mixed,
                flags="|".join(flags),
                reviewed=bool(decision),
                approval_match=info["approval_match"],
                possible_ingredients=info["possible_ingredients"],
                bbb=info["bbb"],
            )
        )
    if used != decisions.keys():
        raise ValueError("Review references unknown neurological pair")
    return columns, ledger


def disease_counts(scope, grid, ledger, pairs, tally):
    """Count raw rows, distinct PMIDs, kept papers, extra MeSH links and labels."""
    # Compute each disease separately. A shared article counts once in each
    # disease it is linked to, but only once in the overall document count.
    table = []
    for disease in sorted(scope):
        tag = disease.split(":")[1].replace("-", "_")
        from_query = [r for r in ledger if disease in r["query_tags"]]
        kept = sum(r["disposition"] == "kept" for r in from_query)
        labels = Counter(r["primary"] for r in pairs if r["disease_id"] == tag)
        table.append(
            dict(
                disease=tag,
                raw=sum(c["rows"] for c in grid if c["query_disease_id"] == tag),
                unique_pmids=len(from_query),
                retained=kept,
                extra_mesh=tally[disease] - kept,
                tagged=tally[disease],
                positive=labels["relevant"],
                negative=labels["non_relevant"],
                explicit_unjudged=labels["unjudged"],
            )
        )
    return table


def ingest_team(settings):
    """Prepare the 12-disease study. Start here when tracing the input files."""
    root, output = settings.paths.team, settings.paths.processed
    processed = root / "Processed"
    files = sorted((root / "RAW" / "PUBMED").glob("*.jsonl"))
    apps = sorted(
        p
        for p in (settings.paths.raw / "openfda").glob("*.json*")
        if p.name.endswith((".json.zip", ".json")) and not p.name.endswith(".manifest.json")
    )
    inputs = [*files, *apps]
    counts = Counter()

    def read(name):
        path = processed / (name + ".csv")
        inputs.append(path)
        return list(table_rows(path))

    # 1. Read any documented decisions without changing the original exports.
    review = root / "Reviewed"
    mappings = read_decisions(review / "ingredients.csv", ["drug_id"], inputs)
    decisions = read_decisions(review / "pairs.csv", ["drug_id", "disease_id"], inputs)
    # 2. Build the vocabulary and look up approval and BBB metadata by drug.
    raw = read("repodb_all")
    registry, matcher, audit = catalogue(
        read("drugs"), read("drug_bbb"), apps, raw, mappings, counts
    )
    for d in settings.diseases:
        registry.add(d.model_copy(deep=True))
    scope = {d.id for d in settings.diseases}
    # 3. Merge repeated PMIDs, screen papers and attach drug and disease IDs.
    docs, ledger, grid = link_collection(files, settings, matcher, counts)
    # 4. Only now turn pair outcomes into labels. Search reads the documents
    # and vocabulary, while evaluation reads the separate judgments file.
    columns, pairs = pair_tables(read("repodb_pairs_in_scope"), raw, audit, scope, decisions)
    entities = sorted(registry.entities.values(), key=lambda e: e.id)
    for e in entities:
        if registry.resolve(e.id, e.kind) != e or registry.resolve(e.name, e.kind) != e:
            raise ValueError(f"Unresolvable entity {e.id}")
    # 5. Report where coverage was lost and write the prepared files.
    tally = Counter(i for d in docs for i in d.entity_ids)
    for db, row in audit.items():
        row["papers"] = tally[drug_key(db)]
    table = disease_counts(scope, grid, ledger, pairs, tally)
    counts["mixed_pairs"] = sum(r["mixed"] for r in pairs)
    counts["identity_flags"] = sum(r["identity_flag"] for r in audit.values())
    counts["positive_pairs"] = sum(j.relevance for j in columns["primary"])
    counts["negative_pairs"] = len(columns["primary"]) - counts["positive_pairs"]
    counts["absent_pairs"] = len(scope) * len(audit) - len(pairs)
    counts["query_diseases"] = sum(r["positive"] > 0 for r in table)
    counts["query_drugs"] = len({j.drug_id for j in columns["primary"] if j.relevance})
    counts["unique_category_pmids"] = len(docs)
    write_jsonl(output / "entities.jsonl", entities)
    write_jsonl(output / "documents.jsonl", docs)
    for key, labels in columns.items():
        suffix = "" if key == "primary" else "-" + key
        write_jsonl(output / f"judgments{suffix}.jsonl", labels)
    write_jsonl(output / "collection.jsonl", ledger)
    write_table(output / "annual.csv", grid)
    write_table(output / "diseases.csv", table)
    write_table(output / "drugs.csv", audit.values())
    write_table(output / "pairs.csv", pairs)
    report = dict(
        schema_version=1,
        counts=dict(counts),
        documents=len(docs),
        entities=len(entities),
        drugs=len(audit),
        approved_drugs=sum(e.approved is True for e in entities),
        drugs_with_bbb=sum(e.bbb is not None for e in entities),
        bbb=dict(Counter(i["bbb"] for i in audit.values())),
        judgments=len(columns["primary"]),
        label_policy="any mapped approval, then reviewed changes",
        alternatives={
            k: dict(positive=sum(j.relevance for j in v), judged=len(v))
            for k, v in columns.items()
            if k != "primary"
        },
        disease_document_counts={k: tally[k] for k in sorted(scope)},
        inputs=[
            dict(
                path=(
                    "team/" + str(p.relative_to(root))
                    if p.is_relative_to(root)
                    else "raw/" + str(p.relative_to(settings.paths.raw))
                ),
                sha256=digest(p),
            )
            for p in inputs
        ],
        limitations=[
            "Collection logs unavailable for empty cells.",
            "Co-mention and query provenance do not establish therapeutic effects.",
            "Unmatched ingredients have unknown eligibility. No chronology is inferred.",
        ],
    )
    write_json(output / "ingestion-report.json", report)
    return report
