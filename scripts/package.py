"""Assemble a code-only archive with the numeric replay. Never archive the working tree."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from verify_intervals import verify as verify_intervals
from verify_results import verify

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (
    "README.md",
    "pyproject.toml",
    "requirements-lock.txt",
    ".env.example",
    "configs/*.yaml",
    "src/drug_repurpose_ir/*.py",
    "src/drug_repurpose_ir/ir/*.py",
    "src/drug_repurpose_ir/ir/provenance.json",
    "src/drug_repurpose_ir/web/*",
    "tests/*.py",
    "scripts/*.py",
    "scripts/*.mjs",
    "scripts/review.html",
    "scripts/papers.html",
    "scripts/replay.html",
    "examples/demo/local/*.jsonl",
    "docs/neuro.md",
    "docs/repurposing.md",
    "docs/repurposing.svg",
    "docs/references.md",
    "docs/pilot.md",
    "docs/data-contracts.md",
    "docs/sources.md",
    "docs/reference-integration.md",
    "docs/adding-data.md",
    "docs/codebase.md",
    "docs/methodology.md",
    "docs/usage.md",
    "docs/v1-validation.md",
    "docs/roadmap.md",
)
RESULTS = {
    "Explore.html",
    "aggregation-by-query.csv",
    "aggregation.csv",
    "annual.csv",
    "bbb-by-disease.csv",
    "bbb-movements.csv",
    "dense.json",
    "diseases.csv",
    "experiments-by-disease.csv",
    "experiments.csv",
    "ingestion-report.json",
    "lookup-checks.json",
    "losses.csv",
    "manifest.json",
    "metrics.csv",
    "paired.csv",
    "paper-traces.csv",
    "per-query.csv",
    "pmids.jsonl",
    "policies.csv",
    "positive-traces.csv",
    "replay.jsonl",
    "study.json",
    "sum-rankings.jsonl",
    "summary.json",
    "weights-by-disease.csv",
    "weights.csv",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(results, output):
    verify(results)
    verify_intervals(results)
    sources = {
        p.relative_to(ROOT).as_posix(): p
        for g in INCLUDE
        for p in ROOT.glob(g)
        if p.is_file() and not p.name.startswith(".DS_Store")
    }
    required = RESULTS - {"dense.json"}
    if missing := {n for n in required if not (results / n).is_file()}:
        raise ValueError(f"Missing results: {missing}")
    sources.update({"results/" + n: results / n for n in RESULTS if (results / n).is_file()})
    sources.update({"results/figures/" + p.name: p for p in (results / "figures").glob("*.svg")})
    if len(list((results / "figures").glob("*.svg"))) != 7:
        raise ValueError("Run scripts/figures.py before packaging")
    contents = {}
    for name, p in sorted(sources.items()):
        if p.is_symlink() or not p.resolve().is_relative_to(
            results.resolve() if name.startswith("results/") else ROOT
        ):
            raise ValueError("Only local regular files are permitted")
        contents[name] = p.read_bytes()
    # Source signature in the evaluation summary covers top-level implementation modules.
    code = {
        Path(n).name: sha(data)
        for n, data in contents.items()
        if Path(n).parent == Path("src/drug_repurpose_ir") and n.endswith(".py")
    }
    expected = json.loads(contents["results/summary.json"])["source_sha256"]
    if sha(json.dumps(code, sort_keys=True).encode()) != expected:
        raise ValueError("Implementation changed since evaluation. Recreate the benchmark.")
    contents["SHA256SUMS"] = "".join(
        f"{sha(data)}  {name}\n" for name, data in contents.items()
    ).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".tmp.zip")
    with zipfile.ZipFile(temp, "w") as archive:
        for name, data in contents.items():
            metadata = zipfile.ZipInfo("DrugRePurposeIR/" + name, date_time=(2026, 1, 1, 0, 0, 0))
            metadata.compress_type = zipfile.ZIP_DEFLATED
            metadata.external_attr = 0o100644 << 16
            archive.writestr(metadata, data)
    with zipfile.ZipFile(temp) as archive:
        if archive.testzip() is not None:
            raise ValueError("Archive CRC mismatch")
    temp.replace(output)
    print(f"Saved {output}, {len(contents)} entries. SHA-256 {sha(output.read_bytes())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "delivery" / "DrugRePurposeIR-code.zip"
    )
    options = parser.parse_args()
    package(options.results, options.output)
