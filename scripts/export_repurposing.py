"""Export a reproducible, text-free screen for the public site and evidence review."""

import argparse
import hashlib
import json
from pathlib import Path

from drug_repurpose_ir.config import load_config
from drug_repurpose_ir.engine import SearchEngine
from drug_repurpose_ir.io import digest, write_json
from drug_repurpose_ir.repurposing import build_screen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/neuro.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    engine = SearchEngine(load_config(options.config))
    data = build_screen(engine)
    # A new question set or ranking needs a new review file. Do not silently
    # merge responses for an earlier version of the experiment.
    data["implementation"] = digest(
        Path(__file__).resolve().parents[1] / "src/drug_repurpose_ir/repurposing.py"
    )
    data["version"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    write_json(options.output, data)
    for target in data["targets"]:
        counts = {kind: len(target[kind]) for kind in ("results", "held", "baseline")}
        print(target["name"], json.dumps(counts))
    print(f"Review version {data['version']}")


if __name__ == "__main__":
    main()
