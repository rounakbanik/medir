"""Build offline, local-only review forms. No scoring or automatic biomedical decisions."""

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from drug_repurpose_ir.config import load_config
from drug_repurpose_ir.ingestion import approved_ingredients
from drug_repurpose_ir.io import digest, read_jsonl, write_json
from drug_repurpose_ir.team import write_table


def load(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def embed(template, output, payload):
    # Keep all supplied text inside the script element even for unusual titles and names.
    data = json.dumps(payload, ensure_ascii=True).replace("<", r"\u003c")
    source = Path(__file__).with_name(template).read_text()
    output.write_text(source.replace("__DATA__", data))


def bbb_sources(directory, team, drugs):
    """Check if the supplied counts and labels are reproducible using a name join.

    This is an independent audit. The upstream code is unavailable. A shared text key
    cannot validate molecular identity and no reconstructed value replaces a label.
    """
    path = team / "Processed/b3db_clean.csv"
    if not path.is_file():
        return {"available": False}, {}
    by_key = defaultdict(list)
    records = load(path)
    for i, row in enumerate(records, 1):
        # Count one source row only once when the two keys coincide.
        for key in {row["name_norm"], row["name_nosalt"]} - {""}:
            by_key[key].append((i, row))
    counts, summaries, trace = Counter(), {}, []
    for db, drug in drugs.items():
        name = " ".join(re.findall("[a-z0-9]+", drug["name"].lower()))
        # All three name_no_salt records in this export have one trailing token stripped.
        key = name.rpartition(" ")[0] if drug["bbb_via"] == "name_no_salt" else name
        matches = by_key.get(key, [])
        pos = sum(row["bbb_label"] == "BBB+" for _, row in matches)
        neg = sum(row["bbb_label"] == "BBB-" for _, row in matches)
        found = "conflict" if pos and neg else "BBB+" if pos else "BBB-" if neg else "unknown"
        exact = sum(row["name_norm"] == name for _, row in matches)
        kind = (
            "none"
            if not matches
            else "exact"
            if exact == len(matches)
            else "mixed"
            if exact
            else "stripped_only"
        )
        agrees = found == drug["bbb"] and len(matches) == pos + neg == int(drug["bbb_matches"])
        counts[kind] += 1
        counts["reproduced" if agrees else "mismatch"] += 1
        summaries[db] = dict(
            source_match=kind,
            exact_rows=exact,
            stripped_rows=len(matches) - exact,
            positive_rows=pos,
            negative_rows=neg,
            reproduced=agrees,
        )
        for i, row in matches:
            trace.append(
                dict(
                    drug_id=db,
                    drug_name=drug["name"],
                    label=drug["bbb"],
                    source_record=i,
                    match="exact" if name == row["name_norm"] else "stripped",
                    compound_name=row["compound_name"],
                    source_label=row["bbb_label"],
                    group=row["b3db_group"],
                    normalized=row["name_norm"],
                    stripped=row["name_nosalt"],
                )
            )
    write_table(directory / "bbb-sources.csv", trace)
    write_table(
        directory / "bbb-review.csv",
        (
            dict(**drug, **summaries[db])
            for db, drug in drugs.items()
            if drug["bbb"] == "conflict"
            or summaries[db]["stripped_rows"]
            or not summaries[db]["reproduced"]
        ),
    )
    return dict(available=True, sha256=digest(path), source_rows=len(records), **counts), summaries


def fda_sources(directory, apps, drugs, pairs):
    names = set()
    for db in {p["drug_id"] for p in pairs}:
        for field in ("matched_ingredients", "possible_ingredients"):
            names.update(filter(None, drugs[db][field].split("|")))
    records, numbers = [], defaultdict(set)
    for name, product, application, since in approved_ingredients(apps, Counter()):
        if name not in names:
            continue
        numbers[name].add(application)
        records.append(
            dict(
                ingredient=name,
                application=application,
                product=product.get("product_number", ""),
                brand=product.get("brand_name", ""),
                route=product.get("route", ""),
                form=product.get("dosage_form", ""),
                marketing=product.get("marketing_status", ""),
                original_application_date=since,
            )
        )
    if names != numbers.keys():
        raise ValueError("Source ingredients do not match the supplied FDA snapshot")
    write_table(directory / "approval-sources.csv", records)
    return {k: sorted(v) for k, v in numbers.items()}


def paper_review(directory, paths, run):
    papers = load(directory / "paper-review.csv")
    needed = {r["pmid"] for r in papers}
    sources = {}
    for doc in read_jsonl(paths.index / "documents.jsonl"):
        pmid = doc["id"].removeprefix("pubmed:")
        if pmid in needed:
            sources[pmid] = {k: doc[k] for k in ("title", "abstract", "publication_date")}
    if needed != sources.keys():
        raise ValueError("The paper review sample and index disagree")
    embed("papers.html", directory / "Papers.html", dict(run=run, papers=papers, sources=sources))


def build(directory, config):
    paths = load_config(config).paths
    results = directory.parent / "results"
    study = json.loads((results / "study.json").read_text())
    manifest = json.loads((results / "manifest.json").read_text())
    if (
        digest(paths.index / "documents.jsonl") != manifest["inputs"]["documents"]
        or digest(paths.index / "entities.jsonl") != manifest["inputs"]["entities"]
        or digest(paths.processed / "judgments.jsonl") != study["judgments_sha256"]
    ):
        raise ValueError("Review materials require the evaluated snapshot")
    info = json.loads((results / "ingestion-report.json").read_text())
    apps = []
    for item in info["inputs"]:
        key, name = item["path"].split("/", 1)
        src = {"raw": paths.raw, "team": paths.team}[key] / name
        if digest(src) != item["sha256"]:
            raise ValueError(f"Source data changed for {name}")
        if key == "raw" and name.startswith("openfda/"):
            apps.append(src)
    drugs = {r["drug_id"]: r for r in load(paths.processed / "drugs.csv")}
    payload = {k: load(directory / f"{k}.csv") for k in ("pair-review", "events")}
    checks, bbb = bbb_sources(directory, paths.team, drugs)
    pairs = payload["pair-review"]
    for row in pairs:
        db = row["drug_id"]
        row["matched"] = drugs[db]["matched_ingredients"]
        row["bbb_check"] = bbb.get(db)
    payload["applications"] = fda_sources(directory, apps, drugs, pairs)
    payload["run"] = study["run"]
    embed("review.html", directory / "Review.html", payload)
    paper_review(directory, paths, study["run"])
    write_json(
        results / "lookup-checks.json",
        {
            "run": study["run"],
            "bbb_name_audit": checks,
            "notes": "Source-label checks only. Name equivalence requires independent review.",
        },
    )
    print("Source checks", checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, default=Path("configs/neuro.yaml"))
    options = parser.parse_args()
    build(options.directory, options.config)
