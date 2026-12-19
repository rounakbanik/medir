"""Local study helpers must preserve blinding and leave all score inputs alone."""

import csv
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

from drug_repurpose_ir.team import write_table

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
review = runpy.run_path(str(SCRIPTS / "review_app.py"))


def test_bbb_text_audit_checks_each_row_once(tmp_path):
    root = tmp_path / "Processed"
    root.mkdir()
    names = [
        ("alpha", "alpha", "BBB+"),
        ("alpha salt", "alpha", "BBB-"),
        ("bravo", "bravo", "BBB-"),
    ]
    write_table(
        root / "b3db_clean.csv",
        (
            dict(compound_name=n, name_norm=n, name_nosalt=k, bbb_label=b, b3db_group="X")
            for n, k, b in names
        ),
    )
    drugs = {
        "1": dict(name="Alpha", bbb="conflict", bbb_matches="2", bbb_via="name"),
        "2": dict(name="Bravo sulfate", bbb="BBB-", bbb_matches="1", bbb_via="name_no_salt"),
        "3": dict(name="Other", bbb="unknown", bbb_matches="0", bbb_via=""),
    }
    check, rows = review["bbb_sources"](tmp_path, tmp_path, drugs)
    assert check["reproduced"] == 3 and check["mixed"] == check["stripped_only"] == 1
    assert rows["1"]["positive_rows"] == rows["1"]["negative_rows"] == 1
    assert rows["2"]["exact_rows"] == 0
    assert rows["3"]["source_match"] == "none"
    with (tmp_path / "bbb-sources.csv").open() as f:
        assert len(list(csv.DictReader(f))) == 3
    drugs["1"]["bbb"] = "BBB+"
    check, rows = review["bbb_sources"](tmp_path, tmp_path, drugs)
    assert check["mismatch"] == 1 and not rows["1"]["reproduced"]
    assert drugs["1"]["bbb"] == "BBB+"


def test_paper_tool_hides_order_and_escapes_titles(tmp_path):
    write_table(
        tmp_path / "paper-review.csv",
        [dict(item=1, pmid="12", disease="Example", drug="Alpha")],
    )
    write_table(
        tmp_path / "paper-key.csv",
        [dict(item=1, method="should be secret", position=3)],
    )
    text = "example </script><script>bad()</script>"
    row = dict(id="pubmed:12", title=text, abstract="First abstract", publication_date="2000")
    other = dict(row, id="pubmed:13", abstract="Other abstract")
    (tmp_path / "documents.jsonl").write_text(json.dumps(row) + "\n" + json.dumps(other))
    review["paper_review"](tmp_path, SimpleNamespace(index=tmp_path), "fixture")
    html = (tmp_path / "Papers.html").read_text()
    assert "First abstract" in html and "Other abstract" not in html
    assert "should be secret" not in html and text not in html
    assert r"\u003c/script>" in html
