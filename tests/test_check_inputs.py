import hashlib
import json
import runpy
from pathlib import Path

check = runpy.run_path(str(Path(__file__).parents[1] / "scripts/check_inputs.py"))["check"]


def test_first_time_setup_and_snapshot_drift(tmp_path, capsys):
    results = tmp_path / "results"
    results.mkdir()
    paths = ["team/RAW/PUBMED/als.jsonl", "team/Processed/drugs.csv", "raw/openfda/one.json.zip"]
    rows = [{"path": p, "sha256": hashlib.sha256(b"fixture").hexdigest()} for p in paths]
    (results / "ingestion-report.json").write_text(json.dumps({"inputs": rows}))
    (results / "lookup-checks.json").write_text('{"bbb_name_audit":{"sha256":"test"}}')
    assert check(tmp_path, create=True) == 1
    assert "Missing  data_new/RAW/PUBMED/als.jsonl" in capsys.readouterr().out
    for path in [
        "data_new/RAW/PUBMED/als.jsonl",
        "data_new/Processed/drugs.csv",
        "data/raw/openfda/one.json.zip",
    ]:
        (tmp_path / path).write_bytes(b"fixture")
    (tmp_path / "data/raw/openfda/one.json.zip.manifest.json").touch()
    assert check(tmp_path, create=True) == 0
    assert "Optional" in capsys.readouterr().out
    (tmp_path / "data_new/RAW/PUBMED/extra.jsonl").touch()
    (tmp_path / "data_new/Processed/drugs.csv").write_bytes(b"reviewed")
    (tmp_path / "data_new/Reviewed").mkdir()
    (tmp_path / "data_new/Reviewed/pairs.csv").touch()
    assert check(tmp_path) == 1
    output = capsys.readouterr().out
    assert "Different  data_new/Processed/drugs.csv" in output
    assert "Extra input  data_new/RAW/PUBMED/extra.jsonl" in output
    assert "Extra input  data_new/Reviewed/pairs.csv" in output
