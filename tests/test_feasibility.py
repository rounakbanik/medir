"""Unit tests for the constraint-based feasibility evaluation."""

import math

import pytest

from drug_repurpose_ir import feasibility as fz


def test_exposure_decays_with_rank():
    assert fz.exposure(1) == pytest.approx(1.0)
    assert fz.exposure(3) == pytest.approx(1 / math.log2(4))
    assert fz.exposure(1) > fz.exposure(2) > fz.exposure(10)


def test_violation_uses_returned_count_not_k():
    labels = ["positive", "negative", "unknown"]
    assert fz.violation_at_k(labels, 10) == pytest.approx(1 / 3)
    assert fz.indeterminate_at_k(labels, 10) == pytest.approx(1 / 3)


def test_unknown_labels_are_not_counted_as_violations():
    assert fz.violation_at_k(["unknown", "conflict"], 10) == 0.0


def test_exposure_feasibility_is_rank_sensitive():
    early = fz.exposure_feasibility(["negative", "positive"], 10)
    late = fz.exposure_feasibility(["positive", "negative"], 10)
    assert late > early


def test_exposure_feasibility_none_without_measured_labels():
    assert fz.exposure_feasibility(["unknown", "conflict"], 10) is None


def test_ndcg_perfect_and_empty():
    assert fz.ndcg_at_k(["a", "b"], {"a", "b"}, 2) == pytest.approx(1.0)
    assert fz.ndcg_at_k(["x", "y"], set(), 2) == 0.0


def test_rerank_leaves_indeterminate_drugs_untouched():
    scored = [("a", 0.50), ("b", 0.48), ("c", 0.46)]
    bbb = {"a": "negative", "b": "unknown", "c": "positive"}
    assert fz.rerank(scored, bbb, 0.15) == ["c", "b", "a"]
    assert fz.rerank(scored, bbb, 0.0) == ["a", "b", "c"]


def test_tradeoff_curve_trades_utility_for_feasibility():
    queries = [
        {
            # The only relevant drug is BBB-, so enforcing the constraint must
            # cost nDCG. This is the tension the curve is meant to expose.
            "scored": [("good", 0.9), ("safe", 0.8)],
            "positives": ["good"],
            "bbb": {"good": "negative", "safe": "positive"},
        }
    ]
    unconstrained, constrained = fz.tradeoff_curve(queries, [0.0, 0.3], k=10)
    assert unconstrained.ndcg > constrained.ndcg
    assert constrained.violation <= unconstrained.violation
    assert unconstrained.as_row()["bbb_weight"] == 0.0


def test_select_weight_respects_the_utility_budget():
    points = [
        fz.TradeoffPoint(0.0, ndcg=0.50, recall=0.4, violation=0.40, exposure_feasibility=0.6),
        fz.TradeoffPoint(0.15, ndcg=0.49, recall=0.4, violation=0.20, exposure_feasibility=0.8),
        fz.TradeoffPoint(0.50, ndcg=0.30, recall=0.2, violation=0.05, exposure_feasibility=0.95),
    ]
    assert fz.select_weight(points, max_utility_loss=0.02) == 0.15
    assert fz.select_weight(points, max_utility_loss=0.25) == 0.50


def test_split_is_stratified_disjoint_and_deterministic():
    queries = [
        {"id": f"q{i}",
         "direction": "disease-to-drug" if i % 2 else "drug-to-disease",
         "category": "neurological" if i % 3 else "infectious"}
        for i in range(40)
    ]
    dev, test = fz.split_queries(queries, dev_fraction=0.4, seed=650)
    dev_ids = {q["id"] for q in dev}
    test_ids = {q["id"] for q in test}
    assert not dev_ids & test_ids
    assert len(dev_ids | test_ids) == 40
    assert {q["direction"] for q in dev} == {q["direction"] for q in test}
    assert fz.split_queries(queries, 0.4, 650)[0] == dev


def test_cohens_kappa_matches_hand_computation():
    assert fz.cohens_kappa([1, 1, 0, 0], [1, 1, 0, 0]) == pytest.approx(1.0)
    assert fz.cohens_kappa([1, 0, 1, 0], [1, 0, 0, 1]) == pytest.approx(0.0)


def test_annotation_pilot_reports_agreement():
    pilot = fz.AnnotationPilot(
        rubric="3-point CNS plausibility rubric v1",
        annotator_a={"pair1": 2, "pair2": 1, "pair3": 0},
        annotator_b={"pair1": 2, "pair2": 1, "pair3": 1},
    )
    assert pilot.shared_items() == ["pair1", "pair2", "pair3"]
    assert 0.0 < pilot.kappa() < 1.0


def test_snapshot_label_vocabulary_is_accepted():
    # The shipped search.json uses "conflicting" and null, not "conflict".
    labels = ["positive", "conflicting", None, "negative"]
    assert fz.violation_at_k(labels, 10) == pytest.approx(0.25)
    assert fz.indeterminate_at_k(labels, 10) == pytest.approx(0.5)
    assert fz.rerank(
        [("a", 0.9), ("b", 0.8)], {"a": "conflicting", "b": "positive"}, 0.15
    ) == ["b", "a"]
