"""Run the 12-disease study in stages with separate processes for the large models."""

import argparse
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from drug_repurpose_ir.config import load_config

METHODS = "random,bm25,bm25+feasibility,dense,hybrid,hybrid+feasibility,abc,cross-encoder"


def execute(*args):
    command = [sys.executable, *map(str, args)]
    print(" ".join(command), flush=True)
    subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/neuro.yaml"))
    parser.add_argument("--embedding-device", choices=["cpu", "mps", "cuda"])
    parser.add_argument("--name", default=datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
    parser.add_argument(
        "--skip-prepare",
        action="store_true",
        help="Use already prepared inputs, still checking the index fingerprints",
    )
    parser.add_argument("--skip-cross", action="store_true", help="Shorter run without MiniLM")
    args = parser.parse_args()
    settings = load_config(args.config)
    if not settings.paths.team or Path(args.name).name != args.name or args.name in {"", ".."}:
        parser.error("Expected team configuration and a single run name")
    run = settings.paths.runs / args.name
    if run.exists():
        parser.error(f"{run} already exists. Choose another --name.")
    config = ["--config", str(args.config)]
    cli = ["-m", "drug_repurpose_ir.cli"]
    if not args.skip_prepare:
        execute(*cli, "prepare", *config)
    extra = ["--embedding-device", args.embedding_device] if args.embedding_device else []
    execute(*cli, "index", *config, "--dense", *extra)
    methods = METHODS.removesuffix(",cross-encoder") if args.skip_cross else METHODS
    execute(*cli, "evaluate", *config, "--methods", methods, "--output", run)
    scripts = Path(__file__).resolve().parent
    execute(scripts / "analyze_run.py", run, *config, "--publish")
    execute(scripts / "verify_intervals.py", run / "results")
    execute(scripts / "figures.py", run / "results")
    execute(scripts / "review_app.py", run / "review", *config)
    execute(scripts / "replay.py", run)
    print(f"Local study and review files are under {run}")


if __name__ == "__main__":
    main()
