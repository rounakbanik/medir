"""Build the reproducibility bundle, review queues and charts' source tables from one run."""

import argparse
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from verify_results import verify

from drug_repurpose_ir.config import load_config
from drug_repurpose_ir.engine import SearchEngine, query_text
from drug_repurpose_ir.evaluation import bootstrap, ranking_metrics
from drug_repurpose_ir.indexing import signature
from drug_repurpose_ir.ingestion import table_rows
from drug_repurpose_ir.io import digest, read_jsonl, write_json, write_jsonl
from drug_repurpose_ir.team import disease_id, drug_key, write_table

FORWARD = "disease-to-drug"
REVERSE = "drug-to-disease"
MEASURES = ("recall", "mrr", "ndcg", "unjudged", "returned", "empty")
DIRECT = ("bm25", "dense", "hybrid")


def read(path):
    return json.loads(path.read_text())


def rank_ids(response):
    return [r["entity"]["id"] for r in response["results"]]


def main_tables(summary, queries, responses, study, out):
    """Export means, paired intervals and a replay using only IDs and judgments."""
    data = summary["metrics"]
    fields = []
    for method, metrics in data.items():
        study["metrics"][method] = {}
        for direction in (FORWARD, REVERSE):
            compact = {
                name: value["mean"]
                for name, value in metrics[direction].items()
                if value["mean"] is not None
            }
            study["metrics"][method][direction] = compact
            for k in study["ks"]:
                fields.append(
                    dict(
                        method=method,
                        direction=direction,
                        k=k,
                        n=study["sizes"][direction],
                        **{m: compact[f"{m}@{k}"] for m in MEASURES},
                        recall_low=metrics[direction][f"recall@{k}"]["ci95"][0],
                        recall_high=metrics[direction][f"recall@{k}"]["ci95"][1],
                    )
                )
    write_table(out / "metrics.csv", fields)
    write_table(
        out / "paired.csv",
        (
            dict(
                comparison=c,
                direction=d,
                metric=m,
                n=v["n"],
                mean=v["mean"],
                low=v["ci95"][0],
                high=v["ci95"][1],
            )
            for c, by_direction in summary["paired_by_direction"].items()
            for d, by_metric in by_direction.items()
            for m, v in by_metric.items()
            if m.split("@")[0] in MEASURES
        ),
    )
    write_jsonl(
        out / "replay.jsonl",
        (
            dict(
                query_id=qid,
                direction=d,
                judgments=q["judgments"],
                rankings={m: rank_ids(responses[m, d, qid]) for m in data},
            )
            for (d, qid), q in queries.items()
        ),
    )


def alternative_policies(settings, queries, responses, methods, out):
    """Rescore the same rankings on each policy's positive-query subset."""
    rows = []
    for policy, filename in [
        ("any-approval", "judgments"),
        ("update", "judgments-update"),
        ("exclude-mixed", "judgments-exclude_mixed"),
    ]:
        labels = defaultdict(dict)
        for row in read_jsonl(settings.paths.processed / (filename + ".jsonl")):
            drug, disease = row["drug_id"], row["disease_id"]
            labels[FORWARD, disease][drug] = row["relevance"]
            labels[REVERSE, drug][disease] = row["relevance"]
        for direction in (FORWARD, REVERSE):
            keys = [k for k, v in labels.items() if k[0] == direction and any(v.values())]
            missing = set(keys) - queries.keys()
            if missing:
                print(f"{policy} requires {len(missing)} additional queries. Skipping {direction}.")
                continue
            for m in methods:
                values = [
                    ranking_metrics(rank_ids(responses[m, *k]), labels[k], [10]) for k in keys
                ]
                rows.append(
                    dict(
                        policy=policy,
                        direction=direction,
                        method=m,
                        queries=len(keys),
                        positives=sum(sum(labels[k].values()) for k in keys),
                        **{
                            metric: mean(v[metric + "@10"] for v in values)
                            for metric in ("recall", "mrr", "ndcg")
                        },
                    )
                )
    write_table(out / "policies.csv", rows)


def composition(responses):
    labels = Counter(
        r["entity"]["bbb"] or "unknown" for resp in responses for r in resp["results"][:10]
    )
    return dict(
        positive=labels["positive"],
        negative=labels["negative"],
        unknown=labels["unknown"],
        conflicting=labels["conflicting"],
        neutral=labels["unknown"] + labels["conflicting"],
        total=sum(labels.values()),
    )


def rank_changes(study, queries, responses, focus, out):
    changes = []
    for m in [focus, focus + "+feasibility"]:
        study["bbb"][m] = composition(responses[m, d, qid] for d, qid in queries if d == FORWARD)
    for (d, qid), q in queries.items():
        before = responses[focus, d, qid]
        after = responses[focus + "+feasibility", d, qid]
        if d == REVERSE and rank_ids(before) != rank_ids(after):
            raise ValueError("Constant reverse adjustment changed order")
        if d != FORWARD:
            continue
        previous = {r["entity"]["id"]: (i, r) for i, r in enumerate(before["results"], 1)}
        current = {r["entity"]["id"]: (i, r) for i, r in enumerate(after["results"], 1)}
        for eid in sorted(previous.keys() | current.keys()):
            a, ra = previous.get(eid, (None, None))
            b, rb = current.get(eid, (None, None))
            if min(a or 101, b or 101) > 10:
                continue
            r = ra or rb
            changes.append(
                dict(
                    query=q["query"],
                    candidate=r["entity"]["name"],
                    candidate_id=eid,
                    bbb=r["entity"]["bbb"] or "unknown",
                    label=q["judgments"].get(eid, "unjudged"),
                    before=a or ">20",
                    after=b or ">20",
                    in_before=int(bool(a and a <= 10)),
                    in_after=int(bool(b and b <= 10)),
                    retrieval=r["retrieval_score"],
                    adjustment=rb["feasibility_adjustment"] if rb else "",
                    score=rb["score"] if rb else "",
                    papers=r["evidence_count"],
                    pmid=r["evidence"][0]["document_id"].split(":")[-1],
                )
            )
    write_table(out / "bbb-movements.csv", changes)


def review(settings, engine, focus, queries, responses, folder):
    """Local-only, editable review materials. The identification queue is independent of rank."""
    src = settings.paths.processed
    pairs = list(table_rows(src / "pairs.csv"))
    drugs = {r["drug_id"]: r for r in table_rows(src / "drugs.csv")}
    docs = engine._entity_docs
    raw = defaultdict(list)
    for e in table_rows(settings.paths.team / "Processed" / "repodb_all.csv"):
        raw[e["drug_id"]].append(e)
    events, queue = [], []
    for pair in pairs:
        db, tag = pair["drug_id"], pair["disease_id"]
        qid, did = disease_id(tag), drug_key(db)
        common = docs[qid] & docs[did]
        drug = drugs[db]
        pair.update(
            shared=len(common),
            source_names=drug["source_names"],
            bbb_via=drug["bbb_via"],
            decision="",
            reviewer="",
            reason="",
        )
        for e in raw[db]:
            if e["ind_name"] in pair["indication_names"].split("|"):
                events.append(dict(disease_id=tag, **e))
        if pair["approval_match"] == "unknown" and pair["primary"] == "relevant":
            queue.append(
                dict(
                    drug_id=db,
                    drug_name=drug["name"],
                    disease_id=tag,
                    shared=len(common),
                    possible_ingredients=drug["possible_ingredients"],
                    ingredient="",
                    reviewer="",
                    reason="",
                )
            )
    write_table(
        folder / "pair-review.csv", sorted(pairs, key=lambda r: (not r["flags"], -r["shared"]))
    )
    write_table(folder / "events.csv", events)
    write_table(folder / "approval-review.csv", sorted(queue, key=lambda r: -r["shared"]))
    write_table(
        folder / "identity-review.csv", (v for v in drugs.values() if v["identity_flag"] == "True")
    )
    write_table(
        folder / "bbb-review.csv",
        (v for v in drugs.values() if v["bbb"] == "conflict" or v["bbb_via"] == "name_no_salt"),
    )
    # One strongest displayed paper per distinct pair and method, with rank/method held separately.
    blind, audit = {}, []
    for (d, qid), q in queries.items():
        if d != FORWARD:
            continue
        for m in dict.fromkeys(["bm25", focus, focus + "+feasibility"]):
            for position, r in enumerate(responses[m, d, qid]["results"][:5], 1):
                p = r["evidence"][0]
                key = qid, r["entity"]["id"], p["document_id"]
                blind[key] = dict(
                    disease=q["query"],
                    drug=r["entity"]["name"],
                    pmid=key[2][7:],
                    url=p["url"],
                    relation="",
                    context="",
                    reviewer="",
                    notes="",
                )
                audit.append((key, m, position))
    keys = sorted(blind)
    random.Random(settings.retrieval.seed).shuffle(keys)
    numbers = {key: i for i, key in enumerate(keys, 1)}
    write_table(folder / "paper-review.csv", (dict(item=numbers[k], **blind[k]) for k in keys))
    write_table(
        folder / "paper-key.csv",
        (dict(item=numbers[key], method=m, position=p) for key, m, p in audit),
    )
    write_table(
        folder / "collection-gaps.csv",
        (r for r in table_rows(src / "annual.csv") if r["rows"] == "0"),
    )
    return pairs


def trace_pair(engine, ent, eid, direction, variant, pool, ranking):
    """Follow one known positive from eligibility to its final rank."""
    docs = engine._entity_docs
    qid = ent.id
    candidate = engine.registry.entities[eid]
    eligible = engine.candidate_allowed(candidate)
    common = docs[qid] & docs[eid]
    in_pool = [(idx, position) for position, (idx, _) in enumerate(pool, 1) if idx in common]
    position = ranking.index(eid) + 1 if eid in ranking else None
    # First failure wins. One positive must contribute to exactly one count.
    if not eligible:
        reason = "no_approval_match"
    elif not common:
        reason = "no_linked_paper"
    elif not in_pool:
        reason = "outside_paper_pool"
    elif position is None or position > 10:
        reason = "below_entity_cutoff"
    else:
        reason = "hit"
    if position is not None and (not eligible or not in_pool):
        raise ValueError("Run and loaded evidence disagree")
    idx = in_pool[0][0] if in_pool else min(common, default=None)
    return dict(
        method=variant,
        direction=direction,
        query=ent.name,
        candidate=candidate.name,
        query_id=qid,
        candidate_id=eid,
        eligible=eligible,
        shared=len(common),
        in_pool=len(in_pool),
        first_paper_rank=in_pool[0][1] if in_pool else "",
        example_pmid=engine.documents[idx].id[7:] if idx is not None else "",
        rank=position or (">20" if eligible and in_pool else ""),
        outcome=reason,
    )


def weight_comparisons(engine, q, focus, before, after):
    """Change only the BBB weight. Check both ends against the saved rankings."""
    r = engine.settings.retrieval
    for weight in sorted({0, 0.025, 0.05, 0.1, 0.15, 0.2, 0.3, r.bbb_weight}):
        old = r.bbb_weight
        r.bbb_weight = weight
        try:
            answer = engine.search(
                q["query_id"], FORWARD, focus, k=20, feasibility=True
            ).model_dump(mode="json")
        finally:
            r.bbb_weight = old
        ids = rank_ids(answer)
        if (weight == 0 and ids != before) or (weight == old and ids != after):
            raise ValueError("Weight replay failed to match the saved run")
        yield dict(
            query=q["query"],
            weight=weight,
            **composition([answer]),
            **ranking_metrics(ids, q["judgments"], [10]),
        )


def aggregation_comparisons(engine, q, focus, responses):
    """Compare ways of pooling papers and a separate run without the approval filter."""
    r = engine.settings.retrieval
    qid = q["query_id"]
    tests = []
    # Restore the approval filter even if scoring fails mid-experiment.
    for method in dict.fromkeys(["bm25", focus]):
        old = r.approved_only
        try:
            for mode, approved in [
                ("max", True),
                ("sum", True),
                ("top-mean", True),
                ("max", False),
            ]:
                r.approved_only = approved
                answer = engine.search(qid, FORWARD, method, k=20, aggregation=mode)
                ids = [i.entity.id for i in answer.results]
                if (
                    mode == r.aggregation
                    and approved == old
                    and ids != rank_ids(responses[method, FORWARD, qid])
                ):
                    raise ValueError("Aggregation replay did not match the saved run")
                tests.append(
                    dict(
                        query=q["query"],
                        method=method,
                        aggregation=mode,
                        require_approval=approved,
                        **ranking_metrics(ids, q["judgments"], [10]),
                    )
                )
        finally:
            r.approved_only = old
    return tests


def coverage_tables(errors, focus, study, out):
    """Count how many known pairs survive each stage, then tally first losses."""
    focus_errors = [r for r in errors if r["direction"] == FORWARD and r["method"] == focus]
    eligible = [r for r in focus_errors if r["eligible"]]
    linked = [r for r in eligible if r["shared"]]
    retrieved = [r for r in linked if r["in_pool"]]
    hits = [r for r in retrieved if r["outcome"] == "hit"]
    study["coverage"] = {
        "Positive pairs": len(focus_errors),
        "Eligible under FDA rule": len(eligible),
        "Also linked in corpus": len(linked),
        f"Also in {focus.upper() if focus == 'bm25' else focus} pool": len(retrieved),
        "Also in top 10": len(hits),
    }
    if len(focus_errors) != study["positives"]:
        raise ValueError("Positive denominators do not reconcile")

    stages = (
        "no_approval_match",
        "no_linked_paper",
        "outside_paper_pool",
        "below_entity_cutoff",
        "hit",
    )
    totals = defaultdict(Counter)
    for row in errors:
        totals[row["direction"], row["method"]][row["outcome"]] += 1

    losses = []
    for direction in (FORWARD, REVERSE):
        for method in dict.fromkeys(row["method"] for row in errors):
            counts = totals[direction, method]
            losses.append(
                dict(
                    direction=direction, method=method, **{stage: counts[stage] for stage in stages}
                )
            )
    write_table(out / "losses.csv", losses)


def paper_examples(engine, forward, focus, out, folder):
    """Save paper traces for verification and richer examples for private review."""
    # Save the complete direct paper path for each forward query for hand checking.
    paths = []
    for q in forward:
        qid = q["query_id"]
        query = engine.registry.entities[qid]
        for rank, (idx, score) in enumerate(engine.retrieve(query_text(query), focus), 1):
            doc = engine.documents[idx]
            candidates = [eid for eid in doc.entity_ids if eid.startswith("drug:")]
            allowed = [
                i for i in candidates if engine.candidate_allowed(engine.registry.entities[i])
            ]
            paths.append(
                dict(
                    query=q["query"],
                    query_id=qid,
                    rank=rank,
                    pmid=doc.id[7:],
                    score=score,
                    query_linked=qid in doc.entity_ids,
                    drugs="|".join(candidates),
                    eligible_drugs="|".join(allowed),
                    eligible_bbb="|".join(
                        engine.registry.entities[i].bbb or "unknown" for i in allowed
                    ),
                )
            )
    write_table(out / "paper-traces.csv", paths)
    examples = []
    for q, d in [
        ("disease:migraine", FORWARD),
        ("disease:alzheimer", FORWARD),
        ("disease:als", FORWARD),
        ("Abacavir", REVERSE),
        ("Sumatriptan", REVERSE),
    ]:
        for flag in (False, True):
            ans = engine.search(q, d, focus, 100, flag)
            examples.append(dict(adjustment=flag, **ans.model_dump(mode="json")))
    write_jsonl(folder / "examples.jsonl", examples)


def diagnose(engine, study, queries, responses, out, folder, focus):
    """Separate missed-pair diagnostics from exploratory disease-only comparisons."""
    errors, forward, weight_rows, tests, delta = [], [], [], [], []
    methods = [m for m in DIRECT if m in study["metrics"]]
    for (direction, qid), q in queries.items():
        ent = engine.registry.entities[qid]
        positive = [eid for eid, label in q["judgments"].items() if label]
        # BBB changes entity order, so the two variants share the same paper pool.
        for method in methods:
            pool = engine.retrieve(query_text(ent), method)
            for variant in [method, method + "+feasibility"]:
                if variant not in study["metrics"]:
                    continue
                ranking = rank_ids(responses[variant, direction, qid])
                for eid in positive:
                    errors.append(trace_pair(engine, ent, eid, direction, variant, pool, ranking))

        # Each reverse query fixes the drug, so all CNS results get the same adjustment.
        if direction != FORWARD:
            continue
        forward.append(q)
        before = rank_ids(responses[focus, direction, qid])
        after = rank_ids(responses[focus + "+feasibility", direction, qid])
        base = ranking_metrics(before, q["judgments"], [10])
        adjusted = ranking_metrics(after, q["judgments"], [10])
        delta.append(
            dict(
                disease=q["query"],
                positives=len(positive),
                eligible_direct=q["relevant_eligible_direct"],
                swapped=len(set(before[:10]) - set(after[:10])),
                recall_before=base["recall@10"],
                recall_after=adjusted["recall@10"],
                change=adjusted["recall@10"] - base["recall@10"],
                ndcg_before=base["ndcg@10"],
                ndcg_after=adjusted["ndcg@10"],
            )
        )
        weight_rows.extend(weight_comparisons(engine, q, focus, before, after))
        tests.extend(aggregation_comparisons(engine, q, focus, responses))

    write_table(out / "positive-traces.csv", errors)
    write_table(out / "bbb-by-disease.csv", delta)
    write_table(out / "weights-by-disease.csv", weight_rows)
    write_table(out / "experiments-by-disease.csv", tests)
    write_table(out / "weights.csv", group_mean(weight_rows, ["weight"]))
    write_table(
        out / "experiments.csv", group_mean(tests, ["method", "aggregation", "require_approval"])
    )
    coverage_tables(errors, focus, study, out)
    paper_examples(engine, forward, focus, out, folder)


def accumulation(engine, queries, responses, study, out):
    """Keep post-hoc sum comparisons separate from headline metrics and rankings."""
    settings = engine.settings
    results, detail, replay = [], [], []
    for method in ("bm25", "hybrid"):
        if method not in study["metrics"]:
            continue
        for direction in (FORWARD, REVERSE):
            rows = []
            for (d, qid), q in queries.items():
                if direction != d:
                    continue
                a = rank_ids(responses[method, d, qid])
                b = [r.entity.id for r in engine.search(qid, d, method, 20, False, "sum").results]
                replay.append(dict(method=method, direction=d, query_id=qid, ranked=b))
                left, right = [ranking_metrics(r, q["judgments"], [1, 3, 10]) for r in (a, b)]
                for metric in ("recall@10", "mrr@10", "ndcg@10", "recall@1", "recall@3"):
                    rows.append(
                        dict(
                            direction=d,
                            method=method,
                            query=q["query"],
                            metric=metric,
                            best_paper=left[metric],
                            sum_papers=right[metric],
                            difference=right[metric] - left[metric],
                        )
                    )
            detail.extend(rows)
            for metric in sorted({x["metric"] for x in rows}):
                selected = [x for x in rows if x["metric"] == metric]
                diffs = [x["difference"] for x in selected]
                paired = bootstrap(
                    diffs, settings.evaluation.bootstrap_samples, settings.retrieval.seed
                )
                leave_out = (
                    [(sum(diffs) - v) / (len(diffs) - 1) for v in diffs]
                    if len(diffs) > 1
                    else diffs
                )
                results.append(
                    dict(
                        direction=direction,
                        method=method,
                        metric=metric,
                        queries=len(diffs),
                        best_paper=mean(x["best_paper"] for x in selected),
                        sum_papers=mean(x["sum_papers"] for x in selected),
                        difference=paired["mean"],
                        low=paired["ci95"][0],
                        high=paired["ci95"][1],
                        wins=sum(x > 0 for x in diffs),
                        ties=diffs.count(0),
                        losses=sum(x < 0 for x in diffs),
                        smallest_leave_one_out_delta=min(leave_out),
                        largest_leave_one_out_delta=max(leave_out),
                    )
                )
    write_table(out / "aggregation.csv", results)
    write_table(out / "aggregation-by-query.csv", detail)
    write_jsonl(out / "sum-rankings.jsonl", replay)
    study["aggregation"] = [r for r in results if r["metric"] == "recall@10"]


def group_mean(rows, keys):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    for k, v in groups.items():
        means = {
            m: mean(r[m] for r in v) for m in ("recall@10", "mrr@10", "ndcg@10", "unjudged@10")
        }
        counts = {
            m: sum(r[m] for r in v)
            for m in ("positive", "negative", "unknown", "conflicting", "total")
            if m in v[0]
        }
        yield dict(**dict(zip(keys, k, strict=True)), n=len(v), **means, **counts)


def analyze(settings, run, publish):
    # Make sure the run, labels and loaded paper index describe the same study.
    summary = read(run / "summary.json")
    src = settings.paths.processed
    if not settings.paths.team or settings.evaluation.mode != "indication-recovery":
        raise ValueError("These diagnostics require the neurological indication-recovery config")
    if 20 not in settings.evaluation.ks or max(settings.evaluation.ks) != 20:
        raise ValueError("Use the neurological cutoffs through rank 20")
    if summary["judgments_sha256"] != digest(src / "judgments.jsonl") or summary[
        "settings_sha256"
    ] != signature(settings.model_dump(exclude={"paths"})):
        raise ValueError("Stale evaluations cannot be published")
    engine = SearchEngine(settings)
    if summary["index_hash"] != engine.manifest["index_hash"]:
        raise ValueError("Loaded index differs from the evaluated index")
    info = read(src / "ingestion-report.json")
    queries = {(q["direction"], q["query_id"]): q for q in read_jsonl(run / "queries.jsonl")}
    responses = {
        (r["method"], r["direction"], r["query_id"]): r for r in read_jsonl(run / "rankings.jsonl")
    }
    counts = Counter(d for d, _ in queries)
    if (
        counts[FORWARD] != info["counts"]["query_diseases"]
        or counts[REVERSE] != info["counts"]["query_drugs"]
    ):
        raise ValueError("Use a full run, including both directions")
    out, folder = run / "results", run / "review"
    out.mkdir(exist_ok=True)
    folder.mkdir(exist_ok=True)
    study = {
        key: summary[key]
        for key in (
            "index_hash",
            "settings_sha256",
            "judgments_sha256",
            "source_sha256",
            "model_revisions",
        )
    }
    study.update(
        run=run.name,
        sizes=dict(counts),
        metrics={},
        bbb={},
        ks=settings.evaluation.ks,
        positives=info["counts"]["positive_pairs"],
        negatives=info["counts"]["negative_pairs"],
        bbb_weight=settings.retrieval.bbb_weight,
        pool_depth=settings.retrieval.candidate_documents,
        seed=settings.retrieval.seed,
        resamples=settings.evaluation.bootstrap_samples,
    )
    main_tables(summary, queries, responses, study, out)
    methods = study["metrics"]
    focus = "hybrid" if "hybrid" in methods else "bm25"
    alternative_policies(settings, queries, responses, methods, out)
    rank_changes(study, queries, responses, focus, out)
    review(settings, engine, focus, queries, responses, folder)
    diagnose(engine, study, queries, responses, out, folder, focus)
    accumulation(engine, queries, responses, study, out)
    for source in ("ingestion-report.json", "diseases.csv", "annual.csv"):
        shutil.copyfile(src / source, out / source)
    for source in ("per-query.csv", "summary.json"):
        shutil.copyfile(run / source, out / source)
    for source in ("manifest.json", "dense.json"):
        if source == "manifest.json" or "dense" in summary["model_revisions"]:
            shutil.copyfile(settings.paths.index / source, out / source)
    write_jsonl(
        out / "pmids.jsonl",
        (
            {k: r[k] for k in ("pmid", "query_keys", "article_year", "disposition", "duplicate_of")}
            for r in read_jsonl(src / "collection.jsonl")
        ),
    )
    write_json(out / "study.json", study)
    verify(out)
    if publish:
        write_json(settings.paths.runs / "study.json", study)
    print(study["coverage"], study["bbb"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--config", type=Path, default=Path("configs/neuro.yaml"))
    parser.add_argument(
        "--publish", action="store_true", help="Refresh the local app benchmark tab"
    )
    options = parser.parse_args()
    analyze(load_config(options.config), options.run, options.publish)
