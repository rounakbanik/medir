"""Make a standalone viewer of the measured rankings without copying PubMed text."""

import argparse
import json
from pathlib import Path

from verify_results import verify


def records(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)


def build(run):
    results = run / "results"
    verify(results)
    study = json.loads((results / "study.json").read_text())
    queries = {q["query_id"]: q for q in records(results / "replay.jsonl")}
    names = {q["query_id"]: q["query"] for q in records(run / "queries.jsonl")}
    # Include the names of unreturned positives through reverse query IDs. Never use raw paper text.
    for q in queries.values():
        q["details"] = {}
    for row in records(run / "rankings.jsonl"):
        q = queries[row["query_id"]]
        m = row["method"]
        if [x["entity"]["id"] for x in row["results"]] != q["rankings"][m]:
            raise ValueError("Replay and saved rankings differ")
        details = []
        for item in row["results"]:
            e = item["entity"]
            names[e["id"]] = e["name"]
            papers = [
                p["document_id"][7:]
                for p in item["evidence"]
                if p["document_id"].startswith("pubmed:") and p["document_id"][7:].isdecimal()
            ]
            details.append(
                [item["score"], item["feasibility_adjustment"], item["evidence_count"], papers]
            )
        q["details"][m] = details
    data = json.dumps(
        dict(queries=queries, names=names, study=study), separators=(",", ":")
    ).replace("<", r"\u003c")
    source = Path(__file__).with_name("replay.html").read_text()
    (results / "Explore.html").write_text(source.replace("__DATA__", data))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    build(p.parse_args().run)
