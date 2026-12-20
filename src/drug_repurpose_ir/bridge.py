"""Mechanism-bridged retrieval: the Swanson A-B-C path.

The direct retrieval path scores a candidate drug by abstracts in which it
co-occurs with the query disease. That path cannot find a drug nobody has yet
written about alongside the disease -- which is exactly the drug a repurposing
search is looking for.

From disease A it extracts mechanism-bearing terms B, ranks them by pointwise
mutual information, discards terms too common to carry information, and scores
each candidate drug C by the strength of its chains A -> B -> C. No step
requires A and C to co-occur.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field


def pmi(count_ab: int, count_a: int, count_b: int, total: int) -> float:
    """Pointwise mutual information between a disease and a candidate term.

    PMI(A, B) = log[ P(A,B) / (P(A) P(B)) ], measuring association beyond
    chance. Raw co-occurrence counts would promote terms frequent everywhere;
    PMI promotes terms distinctively associated with this disease.

    Returns -inf when the pair never co-occurs, so it can never be selected.
    """
    if total <= 0:
        raise ValueError("total document count must be positive")
    if count_ab <= 0 or count_a <= 0 or count_b <= 0:
        return float("-inf")
    return math.log((count_ab / total) / ((count_a / total) * (count_b / total)))


@dataclass(frozen=True)
class BridgeTerm:
    """A mechanism term linking a disease to candidate drugs."""

    term: str
    pmi: float
    document_frequency: int

    @property
    def weight(self) -> float:
        """Non-negative bridge weight.

        Negative PMI means the term appears with this disease less than chance
        predicts, which is evidence against it being a bridge, so it
        contributes nothing rather than subtracting.
        """
        return max(0.0, self.pmi)


def select_bridge_terms(
    candidates: dict[str, int],
    disease_count: int,
    term_counts: dict[str, int],
    total_documents: int,
    max_document_fraction: float = 0.10,
    top_m: int = 25,
    min_cooccurrence: int = 3,
) -> list[BridgeTerm]:
    """Rank mechanism terms for one disease and keep the informative ones.

    Two filters matter more than the ranking itself. max_document_fraction
    drops terms appearing in more than this share of the corpus: a term present
    in a large fraction of documents bridges everything to everything, which is
    the classic failure mode of A-B-C systems. min_cooccurrence drops terms
    seen with the disease only once or twice, where PMI is large but unstable.
    """
    if not 0.0 < max_document_fraction <= 1.0:
        raise ValueError("max_document_fraction must be in (0, 1]")
    ceiling = max_document_fraction * total_documents
    scored: list[BridgeTerm] = []
    for term, count_ab in candidates.items():
        count_b = term_counts.get(term, 0)
        if count_ab < min_cooccurrence or count_b > ceiling:
            continue
        value = pmi(count_ab, disease_count, count_b, total_documents)
        if value == float("-inf") or value <= 0.0:
            continue
        scored.append(BridgeTerm(term=term, pmi=value, document_frequency=count_b))
    scored.sort(key=lambda t: (-t.pmi, t.term))
    return scored[:top_m]


@dataclass
class Chain:
    """One A -> B -> C path, kept so a result can explain itself."""

    bridge_term: str
    bridge_weight: float
    drug_weight: float

    @property
    def contribution(self) -> float:
        return self.bridge_weight * self.drug_weight


@dataclass
class BridgeResult:
    """A candidate drug with the chains that produced it."""

    drug: str
    score: float
    chains: list[Chain] = field(default_factory=list)
    direct_cooccurrence: int = 0

    def top_terms(self, n: int = 3) -> list[str]:
        ordered = sorted(self.chains, key=lambda c: (-c.contribution, c.bridge_term))
        return [c.bridge_term for c in ordered[:n]]


def score_candidates(
    bridge_terms: list[BridgeTerm],
    drugs_by_term: dict[str, dict[str, float]],
    direct_cooccurrence: dict[str, int] | None = None,
) -> list[BridgeResult]:
    """Score drugs by the summed strength of their chains through the bridge.

        score(C, A) = sum over B of w(A,B) * w(B,C)

    Summing is deliberate and is the opposite of the max default used when
    aggregating abstracts onto a pair. Several independent mechanisms reaching
    the same drug is genuine corroboration; several near-duplicate papers on
    one mechanism is not.
    """
    direct = direct_cooccurrence or {}
    totals: dict[str, float] = defaultdict(float)
    chains: dict[str, list[Chain]] = defaultdict(list)
    for term in bridge_terms:
        weight = term.weight
        if weight <= 0.0:
            continue
        for drug, drug_weight in drugs_by_term.get(term.term, {}).items():
            if drug_weight <= 0.0:
                continue
            chain = Chain(term.term, weight, drug_weight)
            totals[drug] += chain.contribution
            chains[drug].append(chain)
    results = [
        BridgeResult(drug=d, score=s, chains=chains[d], direct_cooccurrence=direct.get(d, 0))
        for d, s in totals.items()
    ]
    results.sort(key=lambda r: (-r.score, r.drug))
    return results


def discovery_mode(results: list[BridgeResult], max_direct: int = 0) -> list[BridgeResult]:
    """Keep only drugs the literature has not already linked to the disease.

    Default mode shows everything with direct_cooccurrence reported alongside,
    so established treatments stay visible; discovery mode suppresses them so
    the list contains only unwritten hypotheses. The two are evaluated
    separately: recovering a known indication and proposing an unwritten one
    are different tasks with different ground truth.
    """
    return [r for r in results if r.direct_cooccurrence <= max_direct]


def class_ranks(ranked_drugs: list[str], drug_classes: dict[str, str]) -> dict[str, list[int]]:
    """One-based ranks of each drug class within a ranked list.

    Published cohort evidence associates reduced Alzheimer's incidence with
    NRTIs but not with NNRTIs, protease inhibitors or integrase inhibitors, so
    a system that found the right mechanism should separate those classes. One
    that merely learned "HIV drugs relate to the brain" will interleave them.
    """
    ranks: dict[str, list[int]] = defaultdict(list)
    for position, drug in enumerate(ranked_drugs, start=1):
        label = drug_classes.get(drug)
        if label is not None:
            ranks[label].append(position)
    return dict(ranks)


def mean_rank(ranks: list[int]) -> float | None:
    """Mean of a class's ranks, or None when the class never appears."""
    return sum(ranks) / len(ranks) if ranks else None
