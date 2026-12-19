"""Offline team adapter, policy isolation, ranking and local frontend regressions."""

import json
from collections import Counter
from datetime import date

import numpy as np
import pytest

from drug_repurpose_ir.acquisition import fetch
from drug_repurpose_ir.config import Paths, Settings
from drug_repurpose_ir.engine import SearchEngine, query_text
from drug_repurpose_ir.entities import Registry
from drug_repurpose_ir.evaluation import paired_metrics
from drug_repurpose_ir.ingestion import ingest
from drug_repurpose_ir.io import digest, read_jsonl, write_json, write_jsonl
from drug_repurpose_ir.models import Entity
from drug_repurpose_ir.team import catalogue, link_collection, pair_tables, write_table
from drug_repurpose_ir.vector_cache import encode_chunks


def paper(pmid, disease="brain", **changes):
    row = dict(
        pmid=str(pmid),
        title="First paper",
        abstract="<b>Alpha</b> " + "long text " * 18,
        year=2008,
        query_year=2008,
        query_disease_id=disease,
        mesh=[dict(name="Other", ui="D2")],
        chemicals=["Beta"],
        language="eng",
        pub_types=["Journal Article"],
    )
    return {**row, **changes}


@pytest.fixture
def team(tmp_path):
    settings = Settings(
        paths=Paths(
            team=tmp_path / "team",
            raw=tmp_path / "raw",
            processed=tmp_path / "proc",
            index=tmp_path / "idx",
            runs=tmp_path / "runs",
        ),
        diseases=[
            Entity(
                id="disease:" + tag, kind="disease", name=name, identifiers={"mesh": [ui]}, cns=True
            )
            for tag, name, ui in [("brain", "Brain", "D1"), ("other", "Other", "D2")]
        ],
    )
    root = settings.paths.team
    pub = root / "RAW" / "PUBMED"
    write_jsonl(
        pub / "brain.jsonl",
        [
            paper(1),
            paper(2, language="deu"),
            paper(3, abstract=""),
            paper(4, pub_types=["Retracted Publication"]),
            paper(5, year=2027),
            paper(6),
            paper(7, abstract="new text " * 25),
        ],
    )
    write_jsonl(pub / "other.jsonl", [paper(1, "other", query_year=2009)])
    write_json(
        settings.paths.raw / "openfda" / "sample.json",
        [
            dict(
                application_number="NDA001",
                submissions=[
                    dict(
                        submission_status="AP",
                        submission_type="ORIG",
                        submission_status_date="20050101",
                    )
                ],
                products=[
                    dict(active_ingredients=[dict(name="ALPHA")]),
                    dict(active_ingredients=[dict(name="BETA SALT")]),
                    dict(active_ingredients=[dict(name="BETA"), dict(name="GAMMA")]),
                ],
            )
        ],
    )
    proc = root / "Processed"
    drugs = [
        dict(drug_id=k, drug_name=v) for k, v in [("DB1", "Alpha"), ("DB2", "Beta"), ("DB3", "NA")]
    ]
    write_table(proc / "drugs.csv", drugs)
    write_table(
        proc / "drug_bbb.csv",
        [
            dict(**d, bbb_label=label, matched_via="name", b3db_matches=1)
            for d, label in zip(drugs, ["BBB+", "conflict", "unknown"], strict=True)
        ],
    )
    raw = [
        dict(drug_id=k, drug_name=v, ind_name=ind, ind_id=ind[:1], status=status)
        for k, v, ind, status in [
            ("DB1", "Alpha", "Brain", "approved"),
            ("DB1", "Different", "Brain", "terminated"),
            ("DB2", "Beta", "Brain", "approved"),
            ("DB2", "Beta", "Outside", "approved"),
            ("DB3", "", "Other", "suspended"),
        ]
    ]
    write_table(proc / "repodb_all.csv", raw)
    write_table(
        proc / "repodb_pairs_in_scope.csv",
        [
            dict(
                **d,
                category="neurological",
                disease_id=tag,
                repodb_indications=tag.title(),
                repodb_status=status,
                n_other_approved_indications=other,
                relevance=relevance,
            )
            for d, tag, status, other, relevance in [
                (drugs[0], "brain", "approved", 0, "unjudged"),
                (drugs[1], "brain", "approved", 1, "relevant"),
                (drugs[2], "other", "suspended", 0, "non_relevant"),
            ]
        ],
    )
    return settings


def test_team_pipeline_merges_filters_and_preserves_provenance(team):
    report = ingest(team)
    out = team.paths.processed
    counts = report["counts"]
    assert [
        counts[k]
        for k in (
            "raw_rows",
            "unique_pmids",
            "multi_query_pmids",
            "year_mismatch_rows",
            "language",
            "short",
            "publication_type",
            "article_year",
            "duplicate_abstract",
            "kept",
        )
    ] == [8, 7, 1, 2, 1, 1, 1, 1, 1, 2]
    docs = list(read_jsonl(out / "documents.jsonl"))
    assert docs[0]["entity_ids"] == ["disease:brain", "disease:other", "drug:db1"]
    assert docs[1]["entity_ids"] == ["disease:brain", "disease:other"]
    assert docs[0]["mesh_ids"] == {"Other": "D2"}
    assert docs[0]["publication_date"] == "2008-12-31"
    assert docs[0]["date_precision"] == "year"
    assert docs[0]["abstract"].startswith("Alpha long text")
    records = list(read_jsonl(out / "collection.jsonl"))
    assert records[0]["query_keys"] == [["brain", 2008], ["other", 2009]]
    assert records[5]["duplicate_of"] == "1"
    hashes = {p.name: digest(p) for p in out.iterdir()}
    assert ingest(team) == report
    assert hashes == {p.name: digest(p) for p in out.iterdir()}
    with pytest.raises(ValueError, match="local inputs"):
        fetch(team)


def test_judgments_and_search_are_isolated(team):
    report = ingest(team)
    out = team.paths.processed
    main = list(read_jsonl(out / "judgments.jsonl"))
    assert [j["relevance"] for j in main] == [1, 1, 0]
    assert report["counts"]["mixed_pairs"] == 1
    assert [j["drug_id"] for j in read_jsonl(out / "judgments-update.jsonl")] == [
        "drug:db2",
        "drug:db3",
    ]
    assert len(list(read_jsonl(out / "judgments-exclude_mixed.jsonl"))) == 2
    assert report["approved_drugs"] == 1 and report["counts"]["identity_flags"] == 2
    before = [digest(out / p) for p in ("documents.jsonl", "entities.jsonl")]
    write_table(
        team.paths.team / "Reviewed" / "pairs.csv",
        [
            dict(
                drug_id="DB2",
                disease_id="brain",
                decision="unjudged",
                reviewer="tester",
                reason="ambiguous",
            )
        ],
    )
    assert ingest(team)["judgments"] == 2
    assert before == [digest(out / p) for p in ("documents.jsonl", "entities.jsonl")]
    reg = Registry(Entity.model_validate(r) for r in read_jsonl(out / "entities.jsonl"))
    assert reg.resolve("NA") is None
    assert reg.resolve("Different") is None
    assert reg.resolve("DB1").approved_since == date(2005, 1, 1)
    assert query_text(reg.resolve("DB1")) == "Alpha"
    assert reg.resolve("Beta").approved is None and reg.resolve("Beta").bbb == "conflicting"


def test_auditable_exact_ingredient_override(team):
    path = team.paths.team / "Reviewed" / "ingredients.csv"
    row = dict(drug_id="DB2", ingredient="BETA SALT", reviewer="tester", reason="fixture")
    write_table(path, [row])
    assert ingest(team)["approved_drugs"] == 2
    for invalid in [
        dict(row, reviewer=""),
        dict(row, ingredient="Missing"),
        dict(row, drug_id="DB7"),
    ]:
        write_table(path, [invalid])
        with pytest.raises(ValueError):
            ingest(team)
    write_table(path, [row, row])
    with pytest.raises(ValueError, match="duplicate"):
        ingest(team)


def test_collection_rejects_conflict_or_missing_scope(team):
    pub = team.paths.team / "RAW" / "PUBMED"
    with pytest.raises(ValueError, match="per configured disease"):
        link_collection([pub / "brain.jsonl"], team, Registry(), Counter())
    write_jsonl(pub / "other.jsonl", [paper(1, "other", title="conflict")])
    with pytest.raises(ValueError, match="Inconsistent"):
        ingest(team)
    write_jsonl(pub / "other.jsonl", [paper(1, "other")])
    team.acquisition.pubmed_per_disease = 1
    with pytest.raises(ValueError, match="cap"):
        ingest(team)


def test_bad_keys_and_wrong_labels_rejected(team):
    proc = team.paths.team / "Processed"
    from drug_repurpose_ir.ingestion import table_rows

    rows = list(table_rows(proc / "repodb_pairs_in_scope.csv"))
    raw = list(table_rows(proc / "repodb_all.csv"))
    with pytest.raises(ValueError, match="duplicate"):
        pair_tables(rows + rows, raw, {}, set(), {})
    with pytest.raises(ValueError, match="Unresolved"):
        pair_tables(rows, raw, {}, set(), {})
    with pytest.raises(ValueError, match="disagrees"):
        pair_tables([dict(rows[0], relevance="relevant")], raw, {"DB1": {}}, {"disease:brain"}, {})
    with pytest.raises(ValueError, match="Unmatched"):
        catalogue(list(table_rows(proc / "drugs.csv")), [], [], raw, {}, Counter())


def test_chunk_cache_reorders_rows_and_invalidates_text(team, tmp_path):
    class FakeModel:
        device = "cpu"
        calls = 0

        def encode(self, texts, **kwargs):
            self.calls += 1
            return np.array([[1, 0] if t.startswith("A") else [0, 1] for t in texts])

    model = FakeModel()

    def run(texts):
        return encode_chunks(texts, model, tmp_path / "chunks", team, chunk_size=2)

    assert run(["A", "Bbb", "Aa"]).tolist() == [[1, 0], [0, 1], [1, 0]]
    assert run(["Bbb", "Aa", "A"]).tolist() == [[0, 1], [1, 0], [1, 0]]
    assert model.calls == 2
    run(["Bbb", "Ao", "A"])
    assert model.calls == 3
    team.retrieval.dense_revision = "a" * 40
    run(["Bbb", "Ao", "A"])
    assert model.calls == 5


def test_paired_comparisons_respect_directions(team):
    rows = [
        dict(method=m, direction=d, query_id=q, **{"recall@1": v})
        for m, d, q, v in [
            ("a", "forward", "x", 1),
            ("b", "forward", "x", 0),
            ("b", "reverse", "y", 1),
            ("a", "reverse", "y", 0),
        ]
    ]
    deltas = paired_metrics(rows, "a", "b", team)
    assert deltas["forward"]["recall@1"]["mean"] == 1
    assert deltas["reverse"]["recall@1"]["mean"] == -1
    with pytest.raises(ValueError, match="Paired"):
        paired_metrics(rows[:-1], "a", "b", team)


def test_bbb_reverse_non_cns_and_trace(corpus):
    engine = SearchEngine(corpus)
    r = engine.search("Alpha", "drug-to-disease", feasibility=True)
    adj = {x.entity.id: x.feasibility_adjustment for x in r.results}
    assert adj["disease:brain"] == 0.15
    assert engine.search("Alpha", "drug-to-disease").results[0].feasibility_adjustment == 0
    assert all(
        x.feasibility_adjustment == 0
        for x in engine.search("Viral infection", feasibility=True).results
    )
    # Exercise a non-CNS pair even if this fixture has no mention in the infection papers.
    engine.registry.entities["disease:brain"].cns = False
    assert all(
        x.feasibility_adjustment == 0
        for x in engine.search("Alpha", "drug-to-disease", feasibility=True).results
    )
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from drug_repurpose_ir.api import create_app

    client = TestClient(create_app(corpus))
    assert client.get("/").status_code == 200
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/health").json()["dense"] is False
    assert client.get("/entities?kind=drug&q=drug:alpha").json()[0]["name"] == "Alpha"
    for candidate, reason in [
        ("Alpha", "returned"),
        ("Absent", "coverage"),
        ("Unapproved", "approval"),
    ]:
        res = client.post("/trace", json={"query": "Brain disease", "candidate": candidate})
        assert res.status_code == 200 and res.json()["reason"] == reason
    assert (
        client.post("/trace", json={"query": "Brain disease", "candidate": "Missing"}).status_code
        == 422
    )
    assert client.get("/study").status_code == 404
    write_json(corpus.paths.runs / "study.json", {"index_hash": "wrong"})
    assert client.get("/study").status_code == 409
    assert "judgments" not in json.dumps(
        client.post("/search", json={"query": "Brain disease"}).json()
    )


def test_query_aggregation_is_request_scoped(corpus):
    engine = SearchEngine(corpus)
    first = engine.search("Brain disease")
    combined = engine.search("Brain disease", aggregation="sum")
    assert first.aggregation == "max"
    assert combined.aggregation == "sum"
    for r in combined.results:
        if len(r.evidence) == r.evidence_count:
            assert r.raw_score == pytest.approx(sum(e.score for e in r.evidence))
            assert r.evidence[0].paper_rank is not None
    assert engine.search("Brain disease") == first
    with pytest.raises(ValueError):
        engine.search("Brain disease", aggregation="typo")


def test_one_bbb_value_and_no_ambiguous_normalized_names(team):
    from drug_repurpose_ir.ingestion import table_rows

    folder = team.paths.team / "Processed"
    bbb = list(table_rows(folder / "drug_bbb.csv"))
    write_table(folder / "drug_bbb.csv", bbb + bbb[:1])
    with pytest.raises(ValueError, match="duplicate"):
        ingest(team)
    bbb[1]["drug_name"] = "ALPHA"
    write_table(folder / "drug_bbb.csv", bbb)
    drugs = list(table_rows(folder / "drugs.csv"))
    drugs[1]["drug_name"] = "ALPHA"
    write_table(folder / "drugs.csv", drugs)
    with pytest.raises(ValueError, match="Ambiguous"):
        ingest(team)


def test_temporal_mode_rejects_team_outcomes(team):
    from drug_repurpose_ir.evaluation import evaluate
    from drug_repurpose_ir.indexing import build_index

    team.evaluation.mode = "temporal-repurposing"
    team.evaluation.cutoff_year = 2010
    ingest(team)
    build_index(team)
    with pytest.raises(ValueError, match="No usable judgments"):
        evaluate(team, ["bm25"])


def test_literal_id_snippets_use_resolved_names(corpus):
    engine = SearchEngine(corpus)
    answer = engine.search("disease:brain")
    assert answer.results == engine.search("Brain disease").results
    assert answer.query_entity.name == "Brain disease"
    assert answer.results[0].evidence[0].excerpt_match in {"both", "candidate", "query"}


def test_partial_ingredient_match_needs_review(team):
    """A longer ingredient name is a suggestion, while the pair label stays positive."""
    from drug_repurpose_ir.ingestion import table_rows

    ingest(team)
    processed = team.paths.processed
    drugs = {r["drug_id"]: r for r in table_rows(processed / "drugs.csv")}
    assert drugs["DB2"]["possible_ingredients"] == "BETA SALT"
    assert drugs["DB2"]["approval_match"] == "unknown"
    pair = next(row for row in table_rows(processed / "pairs.csv") if row["drug_id"] == "DB2")
    assert pair["primary"] == "relevant"
    assert "no_exact_FDA_match" in pair["flags"]


def test_pair_inspection_distinguishes_retrieval_depth_from_display_limit(corpus, monkeypatch):
    pytest.importorskip("fastapi")
    from drug_repurpose_ir.api import TraceRequest, inspect_pair

    engine = SearchEngine(corpus)
    request = TraceRequest(query="Brain disease", candidate="Beta", k=1)
    pool = [(0, 10.0)]
    monkeypatch.setattr(engine, "retrieve", lambda text, method: pool)
    # Beta has one shared paper. First the paper misses the pool, then the
    # drug misses the top one, then the user asks to see two results.
    missing = inspect_pair(engine, request)
    assert missing["reason"] == "pool" and missing["example"]["id"] == "p2"
    pool.append((1, 4.0))
    below = inspect_pair(engine, request)
    assert below["reason"] == "cutoff" and below["position"] == 2
    request.k = 2
    assert inspect_pair(engine, request)["reason"] == "returned"


def test_repurposing_is_a_separate_search_over_all_papers(team):
    from drug_repurpose_ir.indexing import build_index
    from drug_repurpose_ir.repurposing import build_screen

    path = team.paths.team / "RAW/PUBMED/brain.jsonl"
    # Alpha is an approved Brain drug, but only an investigational use for Other.
    # Force the baseline to spend its one available paper on a generic match.
    first = paper(1, title="Other " * 15, abstract="Alpha pricing for Other. " * 20)
    second = paper(
        8,
        title="Repurposing Alpha for Other and Brain",
        abstract="We investigate Alpha in a new setting. " * 10,
    )
    # Keep the document frequency below half so the query term has positive IDF.
    unrelated = [
        paper(i, title="Brain", abstract=f"Unrelated {i}. " * 20, mesh=[]) for i in range(9, 13)
    ]
    write_jsonl(path, [first, second, *unrelated])
    write_jsonl(team.paths.team / "RAW/PUBMED/other.jsonl", [dict(first, query_disease_id="other")])
    team.retrieval.candidate_documents = 1
    ingest(team)
    build_index(team)
    engine = SearchEngine(team)
    original = engine.search("Other").model_dump()
    data = build_screen(engine)
    brain, other = data["targets"]
    assert not brain["results"] and brain["skipped"]["known"] == 1
    assert other["baseline"] == [dict(drug="drug:db1", pmid="1")]
    match = other["results"][0]["papers"][0]
    assert match["pmid"] == "8" and match["signal"] == "title"
    assert match["in_pool"] is False
    assert data["drugs"]["drug:db1"]["uses"] == ["Brain"]
    assert "title" not in match and "abstract" not in match
    assert engine.search("Other").model_dump() == original

    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from drug_repurpose_ir.api import create_app

    client = TestClient(create_app(team))
    assert client.get("/health").json()["repurposing"]
    local = client.get("/repurposing").json()
    assert local["targets"][1]["results"][0]["papers"][0].pop("title") == second["title"]
    assert local == data
    # Refuse to join a different set of recorded indications to this snapshot.
    events = team.paths.team / "Processed/repodb_all.csv"
    events.write_text(events.read_text() + "\n")
    with pytest.raises(ValueError, match="Indications changed"):
        build_screen(engine)


@pytest.mark.parametrize(
    "title, abstract, expected",
    [
        ("Repurposing Alpha for Other", "Study.", "title"),
        ("Therapy in Other", "We study repurposing Alpha for Other.", "sentence"),
        ("Testing Alpha for Other", "Drug repurposing motivates this work.", "pair"),
        ("Drug repositioning for Other", "We identified Alpha as a candidate.", "candidate"),
        ("Repurposing Beta for Other", "Alpha was a comparator.", "context"),
        ("Repurposing Beta for Other", "Repurposing Beta changed Alpha levels.", "context"),
        ("Repurposing Alpha for Other imaging", "A diagnostic tracer.", "context"),
        ("Costs of repurposing Alpha for Other", "Analysis.", "context"),
        ("Alpha for Other", "Alpha is a repurposed first-line treatment for Other.", "context"),
        ("Repurposing Alpha for a different disease", "Alpha was studied.", "unclear"),
        ("Repurposing Alphabet for Other", "Alphabet was studied.", "unclear"),
    ],
)
def test_repurposing_requires_a_drug_specific_role(team, title, abstract, expected):
    from drug_repurpose_ir.models import Document
    from drug_repurpose_ir.repurposing import signal

    paper = Document(id="pubmed:1", title=title, abstract=abstract)
    drug = Entity(id="drug:db1", kind="drug", name="Alpha")
    assert signal(paper, team.diseases[1], drug) == expected


def test_infectious_filter_does_not_use_influenza_substrings():
    from drug_repurpose_ir.repurposing import is_infectious

    assert is_infectious("Influenza")
    assert is_infectious("Pneumonia, Bacterial")
    assert not is_infectious("Haemophilus influenzae pneumonia")
    assert not is_infectious("Influenza-like symptoms")
