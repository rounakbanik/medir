"""Build GitHub Pages from an explicit file list. No index, model or pip install required."""

import argparse
import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from handoff import handoff

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "src/drug_repurpose_ir/web"
SNAPSHOT = HERE / "snapshot"
ARCHIVE = SNAPSHOT / "DrugRePurposeIR-code.zip"
ARCHIVE_SHA = "75e0c46002fdd5cbb9eaaffae52cad53e94e2ae2611a38b733a85ceeb21d45a7"
RESULTS = """
Explore.html aggregation-by-query.csv aggregation.csv annual.csv bbb-by-disease.csv
bbb-movements.csv diseases.csv experiments-by-disease.csv experiments.csv
ingestion-report.json losses.csv metrics.csv paired.csv paper-traces.csv per-query.csv
pmids.jsonl policies.csv positive-traces.csv replay.jsonl study.json sum-rankings.jsonl
weights-by-disease.csv weights.csv
""".split()
FIGURES = "aggregation bbb collection disease-rankings drug-rankings eligibility pipeline".split()


def replace_once(html, old, new):
    if html.count(old) != 1:
        raise ValueError(f"Expected one {old!r} in the web template")
    return html.replace(old, new)


def build(output):
    if output.exists():
        raise ValueError("Choose a fresh output directory to avoid publishing leftover files.")
    version = os.getenv("GITHUB_SHA", "local")
    if not re.fullmatch(r"[a-f0-9]{40}|local", version):
        raise ValueError("Invalid build revision")
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != ARCHIVE_SHA:
        raise ValueError("Verify the new study archive and update ARCHIVE_SHA before publishing.")
    assets = output / "assets"
    assets.mkdir(parents=True)
    for name in ["style.css", "mark.svg", "app.js", "repurposing.js"]:
        shutil.copyfile(WEB / name, assets / name)
    shutil.copyfile(HERE / "snapshot.mjs", assets / "snapshot.mjs")
    shutil.copyfile(SNAPSHOT / "search.json", output / "search.json")
    results = output / "results"
    (results / "figures").mkdir(parents=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        for name in RESULTS + [f"figures/{fig}.svg" for fig in FIGURES]:
            (results / name).write_bytes(archive.read("DrugRePurposeIR/results/" + name))
    shutil.copyfile(ARCHIVE, results / ARCHIVE.name)
    study = json.loads((results / "study.json").read_text())
    screen = json.loads((SNAPSHOT / "repurposing.json").read_text())
    source = hashlib.sha256((WEB.parent / "repurposing.py").read_bytes()).hexdigest()
    payload = {key: val for key, val in screen.items() if key != "version"}
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    if screen["implementation"] != source or screen["index"] != study["index_hash"]:
        raise ValueError("Regenerate the repurposing screen for this implementation and index.")
    if screen["schema"] != 1 or screen["version"] != fingerprint:
        raise ValueError("Repurposing export changed. Recreate the screen and review version.")
    shutil.copyfile(SNAPSHOT / "repurposing.json", output / "repurposing.json")
    html = (WEB / "index.html").read_text()
    html = replace_once(html, "<body>", f'<body data-snapshot="{version}">')
    html = replace_once(html, "<!-- team-link -->", '<a href="./tracker/">Team tracker</a>')
    handoff(output, version, study, FIGURES, screen)
    html = replace_once(
        html,
        '<a href="/docs" target="_blank" rel="noopener">Local API ↗</a>',
        '<a href="./results/Explore.html">Benchmark replay ↗</a>',
    )
    for name in ["style.css", "app.js", "repurposing.js"]:
        html = replace_once(html, f'./assets/{name}"', f'./assets/{name}?v={version}"')
    (output / "index.html").write_text(html)
    (output / ".nojekyll").touch()
    (output / "release.json").write_text(
        json.dumps(
            {
                "commit": version,
                "study": study["run"],
                "archive_sha256": ARCHIVE_SHA,
                "screen": fingerprint,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
