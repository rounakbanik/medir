"""Evaluate entity rankings against independent drug/disease pair judgments.

This module owns metric definitions, label exclusions, reproducible query
sets, query-level bootstrap intervals, paired comparisons, and run artifacts.
Missing relevant entities stay in recall denominators. The default task is
known indication recovery, not a claim of prospective repurposing discovery.
"""

import csv
from collections import defaultdict
from datetime import UTC, date, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np

from .engine import SearchEngine
from .indexing import signature
from .io import atomic_text, digest, read_jsonl, write_json, write_jsonl
from .models import Judgment
from .reference_adapter import LEXICAL_METHODS, reference_metrics


def ranking_metrics(ranked: list[str], judgments: dict[str, int], ks: list[int]):
    """Calculate binary Recall, MAP, reciprocal rank, nDCG, and coverage at each k.

    Args:
        ranked: Entity IDs in retrieved order; duplicates are removed stably.
        judgments: Entity ID to binary relevance for this one query.
        ks: Positive rank cutoffs, validated by the configuration loader.

    Returns:
        A mapping with recall@k, map@k, mrr@k, ndcg@k, unjudged@k, and returned@k.

    Recall divides by all positive judgments, including positives never returned.
    MAP/nDCG call the reference functions unchanged. MAP's denominator uses the
    positives in the supplied result list, capped at k; it is not recall's denominator.
    nDCG uses binary gains and log2(rank+1) discounting. Unjudged entities score
    zero relevance but are counted separately among returned results. Empty
    result lists produce zero metrics, while queries with no positives are invalid.

    Raises:
        ValueError: The query has no positive judgments.
    """
    # Stable deduplication prevents one entity occupying multiple metric positions.
    ranked = list(dict.fromkeys(ranked))
    positive = {eid for eid, rel in judgments.items() if rel > 0}
    if not positive:
        raise ValueError("Recall/MRR/nDCG require at least one relevant judgment")
    metrics = {}
    ranked_relevances = [int(eid in positive) for eid in ranked]
    ideal_relevances = sorted(judgments.values(), reverse=True)
    # Positions start at one. With the first hit at rank 3, MRR is zero
    # at k=1 and 1/3 at k=3 or higher.
    first_hit = next((rank for rank, hit in enumerate(ranked_relevances, 1) if hit), None)
    for k in ks:
        top = ranked[:k]
        # Binary gains count known positives; judged negatives and unknowns both contribute zero.
        hits = ranked_relevances[:k]
        map_value, ndcg_value = reference_metrics(ranked_relevances, ideal_relevances, k)
        metrics[f"recall@{k}"] = sum(hits) / len(positive)
        metrics[f"mrr@{k}"] = 1 / first_hit if first_hit and first_hit <= k else 0.0
        metrics[f"map@{k}"] = map_value
        metrics[f"ndcg@{k}"] = ndcg_value
        metrics[f"unjudged@{k}"] = (
            sum(eid not in judgments for eid in top) / len(top) if top else 0.0
        )
        metrics[f"returned@{k}"] = len(top)
    return metrics


def bootstrap(values, samples=1000, seed=650):
    """Estimate a mean and percentile 95% interval by resampling query values.

    Args:
        values: One metric or paired metric difference per evaluated query.
        samples: Number of bootstrap resamples; zero returns only the mean.
        seed: Reproducible NumPy random seed.

    Returns:
        Mapping with mean, ci95 bounds (or None), and sample count n.

    Empty input returns mean=None. This is a query-level descriptive bootstrap,
    not a disease-cluster bootstrap; shared pairs across directions are correlated.
    """
    values = np.asarray(values, dtype=float)
    if not len(values):
        return {"mean": None, "ci95": None, "n": 0}
    mean = float(np.mean(values))
    if not samples:
        return {"mean": mean, "ci95": None, "n": len(values)}
    # Use a local generator so evaluation does not change unrelated global random state.
    rng = np.random.default_rng(seed)
    # Bound the size of each resampled array for large runs.
    means = np.empty(samples)
    block = max(1, 500_000 // len(values))
    for i in range(0, samples, block):
        n = min(block, samples - i)
        means[i : i + n] = rng.choice(values, (n, len(values)), replace=True).mean(axis=1)
    return {"mean": mean, "ci95": np.quantile(means, [0.025, 0.975]).tolist(), "n": len(values)}


def pair_judgments(rows, settings):
    """Select usable pair labels and count temporal/conflict exclusions.

    Temporal mode requires outcome and prior-indication dates, a named prior
    indication, outcome after cutoff, and prior date no later than cutoff.
    A pair with both relevance values is excluded instead of resolved by source
    order. Checking a prior indication against the target name happens later
    when evaluate has access to the entity registry.

    Returns:
        (labels, exclusions), where labels maps (drug_id, disease_id) to 0/1.
    """
    groups = defaultdict(set)
    excluded = defaultdict(int)
    temporal = settings.evaluation.mode == "temporal-repurposing"
    cutoff = (
        date(settings.evaluation.cutoff_year, 12, 31) if settings.evaluation.cutoff_year else None
    )
    for row in rows:
        # Missing temporal facts exclude a label; dataset download dates are never substituted.
        if temporal:
            if not row.confirmed_date or not row.prior_indication_date or not row.prior_indication:
                excluded["missing_verified_temporal_fields"] += 1
                continue
            if row.confirmed_date <= cutoff or row.prior_indication_date > cutoff:
                excluded["outside_temporal_split"] += 1
                continue
        groups[(row.drug_id, row.disease_id)].add(row.relevance)
    labels = {}
    # Collapse repeated source rows only when they agree on binary relevance.
    for pair, values in groups.items():
        if len(values) != 1:
            excluded["conflicting_pair_outcomes"] += 1
        else:
            labels[pair] = values.pop()
    return labels, dict(excluded)


def paired_metrics(rows, comparison, baseline, settings):
    """Resample matched query differences only within the direction being compared."""

    def selected(method):
        return {(r["direction"], r["query_id"]): r for r in rows if r["method"] == method}

    a, b = selected(comparison), selected(baseline)
    if not a or a.keys() != b.keys():
        raise ValueError("Paired methods must cover the same nonempty set of queries")
    result = {}
    for direction in sorted({key[0] for key in a}):
        keys = [key for key in sorted(a) if key[0] == direction]
        metrics = sorted({m for key in keys for m in a[key] if "@" in m})
        result[direction] = {
            m: bootstrap(
                [a[key][m] - b[key][m] for key in keys if m in a[key] and m in b[key]],
                settings.evaluation.bootstrap_samples,
                settings.retrieval.seed,
            )
            for m in metrics
        }
    return result


def build_queries(engine, directions, max_queries=None):
    """Build one answer key for every method and record coverage separately."""
    settings = engine.settings
    rows = [
        Judgment.model_validate(r) for r in read_jsonl(settings.paths.processed / "judgments.jsonl")
    ]
    labels, exclusions = pair_judgments(rows, settings)
    if not labels:
        raise ValueError(
            "No usable judgments. Temporal evaluation requires verified dated outcomes; "
            "repoDB alone cannot supply them. Add local/judgments.jsonl or use indication-recovery."
        )
    # Verify prior indications once for the entire label set, before scoring.
    if settings.evaluation.mode == "temporal-repurposing":
        for row in rows:
            if (row.drug_id, row.disease_id) in labels and row.prior_indication:
                prior = engine.registry.resolve(row.prior_indication, "disease")
                if prior and prior.id == row.disease_id:
                    raise ValueError("Temporal judgment prior_indication equals its target disease")

    # One pair supplies a disease query label and a reverse drug query label.
    queries = defaultdict(dict)
    for (drug, disease), rel in labels.items():
        queries[("disease-to-drug", disease)][drug] = rel
        queries[("drug-to-disease", drug)][disease] = rel
    selected = [
        (key, values)
        for key, values in sorted(queries.items())
        if key[0] in directions and any(values.values())
    ]
    # A stable prefix is for smoke testing only; it is not a representative random sample.
    if max_queries:
        selected = selected[:max_queries]
    if not selected:
        raise ValueError("No queries with positive judgments remain")
    # Approval depends on the candidate and cutoff. Compute each set just once.
    eligible_ids = {
        "disease-to-drug": engine.candidate_ids("drug"),
        "drug-to-disease": engine.candidate_ids("disease"),
    }
    query_manifest = []
    for (direction, query_id), judgments in selected:
        query_entity = engine.registry.entities[query_id]
        if (
            settings.evaluation.cutoff_year
            and query_entity.kind == "drug"
            and not engine.candidate_allowed(query_entity)
        ):
            exclusions["query_drug_not_approved_as_of_cutoff"] = (
                exclusions.get("query_drug_not_approved_as_of_cutoff", 0) + 1
            )
            continue
        # Preserve all scoped positives, then report eligibility/coverage as separate diagnostics.
        positives = {i for i, rel in judgments.items() if rel}
        eligible = positives & eligible_ids[direction]
        docs = engine._entity_docs
        covered = {eid for eid in positives if docs[eid]}
        # Two entities can each have papers but never appear together in one.
        direct = {eid for eid in covered if docs[eid] & docs[query_id]}
        query_manifest.append(
            {
                "direction": direction,
                "query_id": query_id,
                "query": query_entity.name,
                "judgments": judgments,
                "relevant_total": len(positives),
                "relevant_eligible": len(eligible),
                "relevant_in_corpus": len(covered),
                "relevant_direct_evidence": len(direct),
                "relevant_eligible_direct": len(direct & eligible),
            }
        )
    if not query_manifest:
        raise ValueError("No eligible dated queries remain")
    return query_manifest, exclusions


def score_query(response, question, ks):
    """Compare final entity IDs to the answer key after search has finished."""
    ranked = [result.entity.id for result in response.results]
    metrics = ranking_metrics(ranked, question["judgments"], ks)
    for k in ks:
        # Even perfect paper ranking cannot recover a blocked or unlinked pair.
        reachable = question["relevant_eligible_direct"]
        metrics[f"direct_ceiling@{k}"] = min(k, reachable) / question["relevant_total"]
        metrics[f"empty@{k}"] = int(not ranked)

        # Only a CNS disease query returns a list of drugs to check for BBB status.
        if response.direction == "disease-to-drug" and response.query_entity.cns:
            labels = [result.entity.bbb for result in response.results[:k]]
            missing = sum(label in (None, "conflicting") for label in labels)
            metrics[f"non_bbb@{k}"] = labels.count("negative") / len(labels) if labels else 0.0
            metrics[f"unknown_bbb@{k}"] = missing / len(labels) if labels else 0.0
    return metrics


def run_methods(engine, methods, query_manifest):
    """Run each variant on identical queries. Keep both metrics and full evidence."""
    ks = engine.settings.evaluation.ks
    per_query, rankings = [], []
    for variant in methods:
        # A suffix switches on BBB after retrieval. The paper ranker stays the same.
        method = variant.removesuffix("+feasibility")
        for question in query_manifest:
            response = engine.search(
                question["query_id"],
                direction=question["direction"],
                method=method,
                k=max(ks),
                feasibility=variant.endswith("+feasibility"),
            )
            # CSV stores scalar values. The full answer key lives in queries.jsonl.
            row = {key: value for key, value in question.items() if key != "judgments"}
            per_query.append({"method": variant, **row, **score_query(response, question, ks)})
            rankings.append(
                {
                    **response.model_dump(mode="json"),
                    "method": variant,
                    "query_id": question["query_id"],
                }
            )
        print(f"Evaluated {variant}: {len(query_manifest)} queries", flush=True)
    return per_query, rankings


def summarize(per_query, methods, directions, settings):
    """Report means and paired differences. Each query gets one vote."""
    # Some diagnostics apply only to CNS queries, so discover the union of recorded metrics.
    metric_keys = sorted({key for row in per_query for key in row if "@" in key})
    # Macro means give equal weight to queries, not to individual relevant pairs.
    summary = {}
    for variant in methods:
        summary[variant] = {}
        for direction in [*directions, "both"]:
            subset = [
                r
                for r in per_query
                if r["method"] == variant and (direction == "both" or r["direction"] == direction)
            ]
            summary[variant][direction] = {
                key: bootstrap(
                    [r[key] for r in subset if key in r],
                    settings.evaluation.bootstrap_samples,
                    settings.retrieval.seed,
                )
                for key in metric_keys
            }
    # Paired differences compare methods on the same query before bootstrapping.
    paired = {}
    if "bm25" in methods:
        baseline = {(r["direction"], r["query_id"]): r for r in per_query if r["method"] == "bm25"}
        for variant in methods:
            if variant == "bm25":
                continue
            subset = [r for r in per_query if r["method"] == variant]
            paired[variant + " minus bm25"] = {
                key: bootstrap(
                    [
                        r[key] - baseline[(r["direction"], r["query_id"])][key]
                        for r in subset
                        if key in r
                    ],
                    settings.evaluation.bootstrap_samples,
                    settings.retrieval.seed,
                )
                for key in metric_keys
            }
    paired_by_direction = {}
    for comparison in methods:
        bases = {"bm25", comparison.removesuffix("+feasibility")} - {comparison}
        for base in sorted(bases.intersection(methods)):
            paired_by_direction[f"{comparison} minus {base}"] = paired_metrics(
                per_query, comparison, base, settings
            )
    return summary, paired, paired_by_direction


def save_run(engine, output, query_manifest, exclusions, per_query, rankings, methods, directions):
    """Write a self-contained record of the inputs, software, answers and scores."""
    summary, paired, paired_by_direction = summarize(
        per_query, methods, directions, engine.settings
    )
    settings = engine.settings
    # Use a new UTC-named run folder by default; never overwrite an earlier summary.
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    output = output or settings.paths.runs / stamp
    if (output / "summary.json").exists():
        raise ValueError(f"Evaluation output already exists: {output}; choose a new directory")
    output.mkdir(parents=True, exist_ok=True)
    write_json(
        output / "summary.json",
        {
            "mode": settings.evaluation.mode,
            "cutoff_year": settings.evaluation.cutoff_year,
            "query_count": len(query_manifest),
            "exclusions": exclusions,
            "metrics": summary,
            "paired_deltas": paired,
            "paired_by_direction": paired_by_direction,
            "source_sha256": signature(
                {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
            ),
            "settings_sha256": signature(settings.model_dump(exclude={"paths"})),
            "index_inputs": engine.manifest["inputs"],
            "index_hash": engine.manifest["index_hash"],
            "judgments_sha256": digest(settings.paths.processed / "judgments.jsonl"),
            "model_revisions": engine.model_revisions,
            "packages": package_versions(),
            "ir_backend": "reference/starter-code (packaged in drug_repurpose_ir.ir)",
            "map_definition": (
                "Unchanged reference map_score; denominator is "
                "min(positives in the supplied ranking, k)."
            ),
            "limitations": [
                "Unjudged pairs score zero; unjudged@k measures their share of returned results.",
                "Indication recovery is not evidence of novel repurposing or clinical efficacy.",
                "Time-filtered literature does not date pretrained models or current BBB labels.",
            ],
        },
    )
    # Save the resolved configuration beside metrics so an experiment can be reconstructed.
    write_json(output / "config.json", settings.model_dump(mode="json"))
    write_jsonl(output / "queries.jsonl", query_manifest)
    write_jsonl(output / "rankings.jsonl", rankings)
    fields = sorted({key for row in per_query for key in row})
    with (output / "per-query.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(per_query)
    lines = ["# Indication recovery", "", f"Index `{engine.manifest['index_hash']}`", ""]
    for direction in directions:
        size = sum(q["direction"] == direction for q in query_manifest)
        lines += [
            f"## {direction} · {size} queries",
            "",
            "| Method | Recall@10 | MRR@10 | nDCG@10 | Unjudged@10 |",
            "|---|---:|---:|---:|---:|",
        ]
        for variant in methods:
            data = summary[variant][direction]
            cells = [
                f"{data[key]['mean']:.4f}" if data.get(key, {}).get("mean") is not None else "—"
                for key in ["recall@10", "mrr@10", "ndcg@10", "unjudged@10"]
            ]
            lines.append("| " + " | ".join([variant, *cells]) + " |")
        lines.append("")
    lines.append("Macro means by query. See summary.json for intervals and exclusions.")
    atomic_text(output / "README.md", "\n".join(lines) + "\n")
    # LATEST is a text pointer, not a directory containing another copy of the run.
    atomic_text(settings.paths.runs / "LATEST", str(output.resolve()) + "\n")
    return output


def evaluate(settings, methods=None, directions=None, output: Path | None = None, max_queries=None):
    """Run a fixed entity-query benchmark and persist inspectable results.

    Args:
        settings: Corpus/index, scoring, cutoff, and metric settings.
        methods: Method variants; append +feasibility to enable BBB reranking.
        directions: Supported entity search directions, or None for both.
        output: New run directory; None creates a UTC-timestamped directory.
        max_queries: Optional stable-sorted prefix for smoke tests, not a sample.

    Returns:
        Path to the completed run directory.

    Queries without positives are excluded. Each remaining query records all
    judged positives and separate eligibility/corpus/co-occurrence coverage.
    Every method uses the same selected queries and judgments. Aggregates are
    macro means by direction and jointly; paired deltas compare against BM25
    when it is included. BBB rate summaries apply only to CNS disease queries.

    Outputs include summary/config JSON, per-query CSV, complete ranked results,
    a query manifest, a short README, and the runs/LATEST pointer. Existing run
    summaries are not overwritten. Neural methods may load/download their models.

    Raises:
        ValueError: Methods/directions, labels, dates, index, or run destination
            are unusable for the requested evaluation.
    """
    if output is not None and (output / "summary.json").exists():
        raise ValueError(f"Evaluation output already exists: {output}; choose a new directory")
    # Validate method names before an expensive model-backed benchmark starts.
    methods = methods or ["random", "bm25", "bm25+feasibility", "abc"]
    allowed = {"random", "dense", "hybrid", "cross-encoder", "abc"} | LEXICAL_METHODS
    for variant in methods:
        if variant.removesuffix("+feasibility") not in allowed:
            raise ValueError(f"Unknown evaluation method: {variant}")
    if len(set(methods)) != len(methods):
        raise ValueError("Duplicate evaluation methods")
    directions = directions or ["disease-to-drug", "drug-to-disease"]
    if set(directions) - {"disease-to-drug", "drug-to-disease"}:
        raise ValueError("Evaluation supports disease-to-drug and drug-to-disease")
    engine = SearchEngine(settings)
    # The retrieval engine sees query IDs, never the answer key.
    queries, exclusions = build_queries(engine, directions, max_queries)
    per_query, rankings = run_methods(engine, methods, queries)
    return save_run(engine, output, queries, exclusions, per_query, rankings, methods, directions)


def package_versions():
    """Record installed versions of key runtime packages for run provenance.

    Missing optional packages are omitted rather than preventing lexical-only
    evaluation. This records versions; it does not install or modify packages.
    """
    result = {}
    for package in [
        "drug-repurpose-ir",
        "numpy",
        "nltk",
        "pandas",
        "sentence-transformers",
        "torch",
    ]:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            pass
    return result
