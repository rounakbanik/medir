"""Create public review prompts from the current study, excluding notes and source text."""

import argparse
import csv
import json
import re
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "snapshot"


def csv_rows(directory, name, fields):
    with (directory / name).open(encoding="utf8", newline="") as stream:
        return [{field: row[field] for field in fields.split()} for row in csv.DictReader(stream)]


def export(directory):
    # Reuse verified joins from review_app.py. Never copy the private form itself.
    page = (directory / "Review.html").read_text()
    payload = json.loads(page.split('id="source">', 1)[1].split("</script>", 1)[0])
    study = json.loads((directory.parent / "results/study.json").read_text())
    if study["run"] != payload["run"]:
        raise ValueError("Review belongs to another study")
    fields = (
        "drug_id disease_id drug_name indication_names indication_ids primary update "
        "flags approval_match possible_ingredients bbb shared source_names matched"
    )
    rows = []
    for row in payload["pair-review"]:
        entry = {field: row[field] for field in fields.split()}
        if row.get("bbb_check"):
            entry["bbb_check"] = {
                key: row["bbb_check"][key]
                for key in (
                    "positive_rows",
                    "negative_rows",
                    "exact_rows",
                    "stripped_rows",
                    "reproduced",
                )
            }
        rows.append(entry)
    # Preserve the outcomes associated with each indication, with no trial IDs or row-level notes.
    groups = {}
    for event in payload["events"]:
        fields = "drug_id disease_id ind_name ind_id".split()
        key = tuple(event[k] for k in fields)
        group = groups.setdefault(key, dict(zip(fields, key, strict=True), outcomes=set()))
        group["outcomes"].add(" ".join(filter(None, [event["status"], event["phase"]])))
    for group in groups.values():
        group["outcomes"] = " / ".join(sorted(group["outcomes"]))
    applications = {}
    for name, ids in payload["applications"].items():
        if any(not re.fullmatch(r"(?:NDA|BLA|ANDA)\d{6}", item) for item in ids):
            raise ValueError(f"Unrecognized application for {name}")
        applications[name] = sorted(ids, key=lambda x: (x.startswith("ANDA"), x))
    data = dict(
        run=payload["run"],
        index=study["index_hash"],
        labels=study["judgments_sha256"],
        rows=rows,
        indications=list(groups.values()),
        applications=applications,
        papers=csv_rows(directory, "paper-review.csv", "item disease drug pmid"),
        key=csv_rows(directory, "paper-key.csv", "item method position"),
        bbb=csv_rows(
            directory,
            "bbb-review.csv",
            "drug_id name bbb exact_rows stripped_rows positive_rows negative_rows",
        ),
        identity=csv_rows(directory, "identity-review.csv", "drug_id name source_names"),
    )
    (OUTPUT / "review-items.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    export(parser.parse_args().directory)
