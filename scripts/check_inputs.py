"""Check a new laptop's neurological input files using only standard Python."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def expected(root):
    """Read the published hashes from the clone or a new unpacked code archive."""
    names = ["ingestion-report.json", "lookup-checks.json"]
    if (root / "results/ingestion-report.json").exists():
        info, checks = [json.loads((root / "results" / name).read_bytes()) for name in names]
    else:
        with zipfile.ZipFile(root / "site/snapshot/DrugRePurposeIR-code.zip") as archive:
            info, checks = [
                json.loads(archive.read("DrugRePurposeIR/results/" + name)) for name in names
            ]
    folders = {"team": Path("data_new"), "raw": Path("data/raw")}
    required = {}
    for row in info["inputs"]:
        key, name = row["path"].split("/", 1)
        path = folders[key] / name
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Invalid source path in the study manifest")
        required[path] = row["sha256"]
    return required, checks["bbb_name_audit"].get("sha256")


def check(root, create=False):
    required, bbb_hash = expected(root)
    if create:
        for directory in {path.parent for path in required}:
            (root / directory).mkdir(exist_ok=True, parents=True)
    missing, changed = [], []
    for path, expected_hash in required.items():
        source = root / path
        if not source.is_file():
            missing.append(path)
        elif hashlib.sha256(source.read_bytes()).hexdigest() != expected_hash:
            changed.append(path)
    extra = set()
    for directory, pattern in [
        ("data_new/RAW/PUBMED", "*.jsonl"),
        ("data/raw/openfda", "*.json"),
        ("data/raw/openfda", "*.json.zip"),
    ]:
        for source in (root / directory).glob(pattern):
            path = source.relative_to(root)
            if path not in required and not source.name.endswith(".manifest.json"):
                extra.add(path)
    for name in ["ingredients.csv", "pairs.csv"]:
        path = Path("data_new/Reviewed") / name
        if path not in required and (root / path).exists():
            extra.add(path)
    print(f"{len(required) - len(missing) - len(changed)}/{len(required)} study inputs match.")
    for label, paths in [
        ("Missing", missing),
        ("Different", changed),
        ("Extra input", sorted(extra)),
    ]:
        for path in paths:
            print(f"{label}  {path}")
    audit = root / "data_new/Processed/b3db_clean.csv"
    if bbb_hash and (
        not audit.is_file() or hashlib.sha256(audit.read_bytes()).hexdigest() != bbb_hash
    ):
        print("Optional data_new/Processed/b3db_clean.csv is missing or different.")
        print("Search still works without it. The separate BBB source audit requires this file.")
    if missing or changed or extra:
        print("Check README.md for filenames. Use a new run name for any intentional differences.")
        return 1
    print("Ready to build the neurological study. Use --config configs/neuro.yaml.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true", help="Create any missing input folders.")
    raise SystemExit(check(ROOT, parser.parse_args().init))
