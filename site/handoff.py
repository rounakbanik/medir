"""Build the teammate guide and in-browser forms from explicitly selected fields."""

import csv
import html
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "tracker"
SNAPSHOT = HERE / "snapshot"
REPO = "https://github.com/rounakbanik/medir"


def embed(obj):
    return json.dumps(obj, separators=(",", ":")).replace("<", r"\u003c")


def tasks():
    rows = []
    details = json.loads((SOURCE / "tasks.json").read_text())
    status = (SOURCE / "STATUS.md").read_text()
    for mark, code, title in re.findall(r"^- \[([ xX])\] ([CFVRS]\d+) (.+)$", status, re.M):
        owner, weight, detail, href, link = details.pop(code)
        if href.startswith("repo:"):
            href = REPO + "/blob/main/" + href[5:]
        if not href.startswith(("#", "../", "https://")):
            raise ValueError(f"Unexpected task destination {href}")
        rows.append(
            dict(
                id=code,
                title=title,
                owner=owner,
                weight=weight,
                detail=detail,
                href=href,
                linkText=link,
                done=mark.lower() == "x",
            )
        )
    if details:
        raise ValueError(f"Check the task lines in STATUS.md for {list(details)}")
    for category, expected in zip("CFRVS", (15, 5, 100, 100, 0), strict=True):
        if sum(t["weight"] for t in rows if t["id"].startswith(category)) != expected:
            raise ValueError(f"Task weights disagree for {category}")
    return rows


def forms(target, study):
    data = json.loads((SNAPSHOT / "review-items.json").read_text())
    if (data["run"], data["index"], data["labels"]) != (
        study["run"],
        study["index_hash"],
        study["judgments_sha256"],
    ):
        raise ValueError("Review prompts belong to a different run")
    if len(data["rows"]) != study["positives"] + study["negatives"]:
        raise ValueError("Recheck pair counts and update the guide")
    if any(key in data for key in ("notes", "abstract", "reviewer")):
        raise ValueError("Exclude source text and private notes")
    pair_data = {
        "run": study["run"],
        "public": True,
        "pair-review": data["rows"],
        "events": data["indications"],
        "applications": data["applications"],
    }
    papers = []
    for row in data["papers"]:
        if not row["pmid"].isdecimal():
            raise ValueError("Invalid PMID")
        papers.append(
            dict(
                **row,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{row['pmid']}/",
                relation="",
                context="",
                reviewer="",
                notes="",
            )
        )
    for name, content in [("Review", pair_data), ("Papers", dict(run=study["run"], papers=papers))]:
        template = (HERE.parent / "scripts" / f"{name.lower()}.html").read_text()
        if template.count("__DATA__") != 1:
            raise ValueError("Missing review template slot")
        (target / f"{name}.html").write_text(template.replace("__DATA__", embed(content)))
    for name in ("bbb", "identity", "key"):
        with (target / f"{name}.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=data[name][0].keys())
            writer.writeheader()
            writer.writerows(data[name])


def handoff(output, version, study, figures, screen):
    target = output / "tracker"
    target.mkdir()
    forms(target, study)
    for name in ("tracker.css", "tracker.js", "judge.mjs"):
        shutil.copyfile(SOURCE / name, target / name)
    shutil.copyfile(HERE.parent / "scripts/evidence.mjs", target / "evidence.mjs")
    shutil.copyfile(HERE.parent / "docs/repurposing.svg", target / "methodology.svg")
    catalogue = json.loads((SNAPSHOT / "search.json").read_text())["entities"]
    names = {e["id"]: e["name"] for e in catalogue}
    with (target / "influenza.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["drug_id", "drug", "mapped_group", "approved_strings", "decision", "source"]
        )
        for row in screen["influenza_flags"]:
            writer.writerow(
                [
                    row["id"][5:].upper(),
                    names[row["id"]],
                    "influenza",
                    "|".join(row["uses"]),
                    "",
                    "",
                ]
            )
    with (target / "held.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["target", "drug_id", "drug", "pmid", "flag", "link", "decision"])
        for t in screen["targets"]:
            for row in t["held"]:
                pmid, key = row["pmid"], row["drug"]
                writer.writerow(
                    [
                        t["name"],
                        key[5:].upper(),
                        screen["drugs"][key]["name"],
                        pmid,
                        row["flag"],
                        f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                        "",
                    ]
                )
    images = []
    for stem in figures:
        title = {
            "bbb": "BBB adjustment",
            "drug-rankings": "Drug rankings",
            "disease-rankings": "Disease rankings",
        }.get(stem, stem.capitalize())
        shutil.copyfile(SNAPSHOT / f"figures/{stem}.png", output / f"results/figures/{stem}.png")
        base = f"../results/figures/{stem}"
        images.append(
            f'<figure><a href="{base}.png"><img loading="lazy" width="1920" height="1080" '
            f'src="{base}.png" alt="Expand {title} chart"></a><figcaption><strong>{title}</strong>'
            f'<a download href="{base}.png">PNG</a><a download href="{base}.svg">SVG</a>'
            "</figcaption></figure>"
        )
    scores = []
    for method, data in study["metrics"].items():
        label = {"bm25": "BM25", "abc": "ABC", "cross-encoder": "Cross-encoder"}.get(
            method.split("+")[0], method.split("+")[0].capitalize()
        )
        if "+" in method:
            label += " + BBB"
        forward = data["disease-to-drug"]["recall@10"]
        reverse = data["drug-to-disease"]["recall@3"]
        scores.append(
            f"<tr><td>{html.escape(label)}</td><td>{forward:.1%}</td><td>{reverse:.1%}</td></tr>"
        )
    text = (SOURCE / "index.html").read_text()
    fields = dict(
        REV=version,
        SHORT=version[:7],
        SCREEN=screen["version"],
        SRC=REPO + "/blob/main/src/drug_repurpose_ir",
        REPO=REPO,
        SCORES="".join(scores),
        INDEX=study["index_hash"][:12],
        LABELS=study["judgments_sha256"][:12],
        FIGURES="".join(images),
        TASKS=embed(tasks()),
    )
    (target / "index.html").write_text(re.sub(r"__([A-Z]+)__", lambda m: fields[m[1]], text))
