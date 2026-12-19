"""Unit tests for mechanism-bridged (A-B-C) retrieval."""

import math

import pytest

from drug_repurpose_ir import bridge as br


def test_pmi_matches_hand_computation():
    # A and B each in 100 of 1000 docs, co-occurring 50 times.
    # P(A,B)=0.05, P(A)P(B)=0.01 -> log 5
    assert br.pmi(50, 100, 100, 1000) == pytest.approx(math.log(5))


def test_pmi_is_zero_at_independence():
    assert br.pmi(10, 100, 100, 1000) == pytest.approx(0.0)


def test_pmi_minus_infinity_when_never_cooccurring():
    assert br.pmi(0, 100, 100, 1000) == float("-inf")


def test_ubiquitous_terms_are_dropped():
    # "humans" appears in 60% of the corpus: it bridges everything to
    # everything and must not survive, however often it co-occurs.
    terms = br.select_bridge_terms(
        candidates={"humans": 400, "inflammasome": 40},
        disease_count=500,
        term_counts={"humans": 6000, "inflammasome": 120},
        total_documents=10000,
        max_document_fraction=0.10,
    )
    assert [t.term for t in terms] == ["inflammasome"]


def test_rare_cooccurrence_is_dropped_as_unstable():
    terms = br.select_bridge_terms(
        candidates={"fluke": 2, "inflammasome": 40},
        disease_count=500,
        term_counts={"fluke": 3, "inflammasome": 120},
        total_documents=10000,
        min_cooccurrence=3,
    )
    assert [t.term for t in terms] == ["inflammasome"]


def test_negative_pmi_terms_are_excluded():
    terms = br.select_bridge_terms(
        candidates={"unrelated": 5},
        disease_count=5000,
        term_counts={"unrelated": 5000},
        total_documents=10000,
    )
    assert terms == []


def test_bridge_weight_floors_at_zero():
    assert br.BridgeTerm("t", pmi=-1.2, document_frequency=5).weight == 0.0
    assert br.BridgeTerm("t", pmi=1.5, document_frequency=5).weight == 1.5


def test_several_mechanisms_beat_one_strong_mechanism():
    terms = [
        br.BridgeTerm("inflammasome", pmi=1.0, document_frequency=100),
        br.BridgeTerm("amyloid", pmi=1.0, document_frequency=100),
    ]
    drugs_by_term = {
        "inflammasome": {"drug_multi": 0.6, "drug_single": 1.1},
        "amyloid": {"drug_multi": 0.6},
    }
    results = br.score_candidates(terms, drugs_by_term)
    assert results[0].drug == "drug_multi"
    assert results[0].score == pytest.approx(1.2)
    assert results[1].score == pytest.approx(1.1)


def test_result_reports_the_chain_that_produced_it():
    terms = [br.BridgeTerm("inflammasome", pmi=2.0, document_frequency=50)]
    results = br.score_candidates(terms, {"inflammasome": {"abacavir": 0.8}})
    assert results[0].top_terms() == ["inflammasome"]
    assert results[0].chains[0].contribution == pytest.approx(1.6)


def test_candidate_needs_no_cooccurrence_with_the_disease():
    terms = [br.BridgeTerm("inflammasome", pmi=2.0, document_frequency=50)]
    results = br.score_candidates(
        terms, {"inflammasome": {"abacavir": 0.9}}, direct_cooccurrence={"abacavir": 0}
    )
    assert results[0].drug == "abacavir"
    assert results[0].direct_cooccurrence == 0


def test_discovery_mode_suppresses_established_links():
    results = [
        br.BridgeResult("donepezil", 2.0, direct_cooccurrence=400),
        br.BridgeResult("abacavir", 1.5, direct_cooccurrence=0),
    ]
    assert [r.drug for r in br.discovery_mode(results)] == ["abacavir"]
    assert len(results) == 2


def test_class_discrimination_separates_drug_classes():
    ranked = ["abacavir", "zidovudine", "efavirenz", "ritonavir"]
    classes = {
        "abacavir": "NRTI",
        "zidovudine": "NRTI",
        "efavirenz": "NNRTI",
        "ritonavir": "PI",
    }
    ranks = br.class_ranks(ranked, classes)
    assert ranks["NRTI"] == [1, 2]
    assert br.mean_rank(ranks["NRTI"]) == pytest.approx(1.5)
    assert br.mean_rank(ranks["NRTI"]) < br.mean_rank(ranks["NNRTI"])
    assert br.mean_rank([]) is None


def test_unlabelled_drugs_are_ignored_by_class_ranks():
    assert br.class_ranks(["x", "y"], {"y": "NRTI"}) == {"NRTI": [2]}
