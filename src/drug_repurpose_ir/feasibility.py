"""Constraint-based feasibility evaluation.

The indication-recovery benchmark (repoDB) answers one question: does the
system recover known approved drug-indication pairs? It cannot answer a
second, different question: are the ranked candidates biologically actionable
for a CNS target? repoDB records regulatory outcomes, not blood-brain barrier
behaviour, so folding feasibility into the relevance label would be measuring
a property the ground truth does not contain.

Feasibility is therefore treated as a constraint on exposure: relevance is
scored against repoDB, feasibility against B3DB, and the two are reported
jointly as a trade-off curve instead of collapsed into one number.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field

FEASIBLE = "positive"
INFEASIBLE = "negative"
# The shipped snapshot writes "conflicting" and uses null for absent labels,
# so both spellings and None are accepted. A label this module does not
# recognise is treated as indeterminate, never as a violation.
INDETERMINATE = ("unknown", "conflict", "conflicting", None)


def exposure(rank: int) -> float:
    """Position-discounted attention at a one-based rank: 1 / log2(rank + 1)."""
    if rank < 1:
        raise ValueError("ranks are one-based")
    return 1.0 / math.log2(rank + 1)


def violation_at_k(labels: list[str], k: int) -> float:
    """Share of returned candidates in the top k with a measured BBB- label.

    Denominator is the number of results actually returned within k, not k
    itself, so a short list is not rewarded for being short.
    """
    window = labels[:k]
    if not window:
        return 0.0
    return sum(1 for label in window if label == INFEASIBLE) / len(window)


def indeterminate_at_k(labels: list[str], k: int) -> float:
    """Share of the top k whose BBB status is unknown or internally conflicting."""
    window = labels[:k]
    if not window:
        return 0.0
    return sum(1 for label in window if label not in (FEASIBLE, INFEASIBLE)) / len(window)


def exposure_feasibility(labels: list[str], k: int):
    """Exposure-weighted share of top-k attention going to BBB+ candidates.

    Rank sensitive, unlike violation_at_k: an infeasible drug at rank 1 costs
    far more than the same drug at rank 10. Indeterminate labels are held out
    of both numerator and denominator. Returns None when nothing in the window
    has a measured label.
    """
    window = labels[:k]
    determined = [
        (i + 1, label) for i, label in enumerate(window) if label in (FEASIBLE, INFEASIBLE)
    ]
    if not determined:
        return None
    total = sum(exposure(r) for r, _ in determined)
    feasible = sum(exposure(r) for r, label in determined if label == FEASIBLE)
    return feasible / total


def ndcg_at_k(ranked: list[str], positives: set[str], k: int) -> float:
    """Binary nDCG@k with log2(rank + 1) discounts.

    Negative and unjudged candidates both contribute zero gain, which is the
    pooling convention used throughout the benchmark.
    """
    gains = [1.0 if e in positives else 0.0 for e in ranked[:k]]
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(k, len(positives))))
    return dcg / idcg if idcg > 0 else 0.0


def recall_at_k(ranked: list[str], positives: set[str], k: int) -> float:
    """Share of all judged positives for this query that appear in the top k."""
    if not positives:
        return 0.0
    return len(set(ranked[:k]) & positives) / len(positives)


@dataclass
class TradeoffPoint:
    """One setting of the feasibility weight, scored on both axes."""

    weight: float
    ndcg: float
    recall: float
    violation: float
    exposure_feasibility: float | None

    def as_row(self) -> dict:
        ef = self.exposure_feasibility
        return {
            "bbb_weight": self.weight,
            "ndcg@k": round(self.ndcg, 4),
            "recall@k": round(self.recall, 4),
            "violation@k": round(self.violation, 4),
            "exposure_feasibility@k": None if ef is None else round(ef, 4),
        }


def rerank(scored: list[tuple[str, float]], bbb: dict[str, str], weight: float) -> list[str]:
    """Apply the additive BBB adjustment and return the reordered entity ids.

    Retrieval scores must already be scaled to [0, 1] within the query, which
    is what makes a single additive weight interpretable across queries. A BBB+
    drug gains weight, a BBB- drug loses it, and an indeterminate drug is left
    untouched so that missing data never manufactures a ranking change.
    """
    adjusted = []
    for entity, score in scored:
        label = bbb.get(entity, "unknown")
        if label == FEASIBLE:
            score += weight
        elif label == INFEASIBLE:
            score -= weight
        adjusted.append((entity, score))
    adjusted.sort(key=lambda pair: (-pair[1], pair[0]))
    return [e for e, _ in adjusted]


def tradeoff_curve(queries: list[dict], weights: list[float], k: int = 10) -> list[TradeoffPoint]:
    """Sweep the feasibility weight and score utility and constraint jointly.

    No single weight is "correct": the curve shows how much ranking utility is
    being traded for how much constraint satisfaction, and the operating point
    is then chosen on a development split rather than asserted.
    """
    points = []
    for weight in weights:
        ndcgs, recalls, violations, exposures = [], [], [], []
        for q in queries:
            ranked = rerank(q["scored"], q["bbb"], weight)
            positives = set(q["positives"])
            labels = [q["bbb"].get(e, "unknown") for e in ranked]
            ndcgs.append(ndcg_at_k(ranked, positives, k))
            recalls.append(recall_at_k(ranked, positives, k))
            violations.append(violation_at_k(labels, k))
            value = exposure_feasibility(labels, k)
            if value is not None:
                exposures.append(value)
        points.append(TradeoffPoint(
            weight=weight, ndcg=_mean(ndcgs), recall=_mean(recalls),
            violation=_mean(violations),
            exposure_feasibility=_mean(exposures) if exposures else None))
    return points


def select_weight(points: list[TradeoffPoint], max_utility_loss: float = 0.02) -> float:
    """Pick the strongest feasibility weight that stays within a utility budget.

    A stated policy applied to a development split, not a number tuned until
    the test numbers improved.
    """
    if not points:
        raise ValueError("no trade-off points supplied")
    baseline = next((p.ndcg for p in points if p.weight == 0.0), points[0].ndcg)
    affordable = [p for p in points if p.ndcg >= baseline - max_utility_loss]
    if not affordable:
        return 0.0
    return min(affordable, key=lambda p: (p.violation, -p.weight)).weight


def split_queries(queries: list[dict], dev_fraction: float = 0.4, seed: int = 650):
    """Stratified development/test split over the evaluation queries.

    Stratified on (direction, disease category) because the two directions have
    very different candidate-set sizes and the two categories very different
    positive counts. Every tuning decision is made on the development fold
    only, and the test fold is scored once.
    """
    if not 0.0 < dev_fraction < 1.0:
        raise ValueError("dev_fraction must be strictly between 0 and 1")
    rng = random.Random(seed)
    strata: dict[tuple, list[dict]] = {}
    for q in queries:
        strata.setdefault((q.get("direction", "?"), q.get("category", "?")), []).append(q)
    dev, test = [], []
    for key in sorted(strata):
        bucket = sorted(strata[key], key=lambda q: q.get("id", ""))
        rng.shuffle(bucket)
        cut = max(1, round(len(bucket) * dev_fraction)) if len(bucket) > 1 else 0
        dev.extend(bucket[:cut])
        test.extend(bucket[cut:])
    return dev, test


@dataclass
class AnnotationPilot:
    """Agreement bookkeeping for the small CNS plausibility pilot.

    Two annotators apply a written three-point rubric to a fixed sample of CNS
    pairs, agreement is reported as Cohen's kappa, and the labels are used only
    to characterise what the repoDB benchmark misses. They never enter the
    headline ranking metrics.
    """

    rubric: str
    annotator_a: dict[str, int] = field(default_factory=dict)
    annotator_b: dict[str, int] = field(default_factory=dict)

    def shared_items(self) -> list[str]:
        return sorted(set(self.annotator_a) & set(self.annotator_b))

    def kappa(self) -> float:
        items = self.shared_items()
        return cohens_kappa([self.annotator_a[i] for i in items],
                            [self.annotator_b[i] for i in items])


def cohens_kappa(a: list[int], b: list[int]) -> float:
    """Cohen's kappa for two annotators over the same items.

    kappa = (po - pe) / (1 - pe), where po is observed agreement and pe is
    agreement expected from the marginals.
    """
    if len(a) != len(b):
        raise ValueError("annotators must label the same items")
    n = len(a)
    if n == 0:
        raise ValueError("no shared items to score")
    observed = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum((ca[l] / n) * (cb[l] / n) for l in set(ca) | set(cb))
    return 1.0 if expected == 1.0 else (observed - expected) / (1 - expected)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0
