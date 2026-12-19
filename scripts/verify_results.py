"""Independently recompute displayed macro metrics with the Python standard library."""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


def calculate(ids, labels, k):
    if len(ids) != len(set(ids)):
        raise ValueError("Repeated candidate ID")
    relevant = {key for key, value in labels.items() if value == 1}
    if not relevant:
        raise ValueError("Query with no positive")
    ranks = [rank for rank, eid in enumerate(ids[:k], 1) if eid in relevant]

    def discount(rank):
        return 1 / math.log2(rank + 1)

    return {
        "recall": len(ranks) / len(relevant),
        "mrr": 1 / min(ranks) if ranks else 0.0,
        "ndcg": sum(map(discount, ranks)) / sum(map(discount, range(1, min(k, len(relevant)) + 1))),
        "unjudged": sum(eid not in labels for eid in ids[:k]) / max(1, len(ids[:k])),
        "returned": len(ids[:k]),
        "empty": int(not ids),
    }


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def check_close(actual, expected, context):
    if not math.isclose(float(actual), float(expected), rel_tol=1e-10, abs_tol=1e-12):
        raise ValueError(f"Mismatch for {context}: {actual} vs {expected}")


def check_collection(directory, study):
    info = json.loads((directory / "ingestion-report.json").read_text())
    n = info["counts"]
    annual = read_csv(directory / "annual.csv")
    diseases = read_csv(directory / "diseases.csv")
    grid = {(r["query_disease_id"], int(r["query_year"])): int(r["rows"]) for r in annual}
    if len(grid) != len(annual) or max(grid.values()) > 150:
        raise ValueError("Invalid annual sampling ledger")
    check_close(sum(grid.values()), n["raw_rows"], "row count")
    check_close(sum(v == 150 for v in grid.values()), n["at_cap_cells"], "cap")
    check_close(sum(v == 0 for v in grid.values()), n["unobserved_cells"], "missing cells")
    pmids = set()
    disposition, unique, kept = Counter(), Counter(), Counter()
    with (directory / "pmids.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["pmid"] in pmids:
                raise ValueError("Duplicate record in the combined PMID ledger")
            pmids.add(row["pmid"])
            disposition[row["disposition"]] += 1
            tags = {tag for tag, _ in row["query_keys"]}
            unique.update(tags)
            if row["disposition"] == "kept":
                kept.update(tags)
    check_close(len(pmids), n["unique_pmids"], "unique PMIDs")
    check_close(disposition["kept"], info["documents"], "corpus")
    for reason, count in disposition.items():
        check_close(count, n[reason], reason)
    for row in diseases:
        tag = row["disease"]
        check_close(row["raw"], sum(v for (t, _), v in grid.items() if t == tag), tag)
        check_close(row["unique_pmids"], unique[tag], tag)
        check_close(row["retained"], kept[tag], tag)
        check_close(row["tagged"], kept[tag] + int(row["extra_mesh"]), tag)
    for key in ("positive", "negative"):
        check_close(sum(int(d[key]) for d in diseases), study[key + "s"], key)
    print(f"Reconciled {len(grid)} annual cells and {len(pmids)} distinct PMIDs.")


def check_paper_path(directory, study, seen, summed):
    """Rebuild the main forward lists directly from saved paper IDs, links and scores."""
    method = "hybrid" if "hybrid" in study["metrics"] else "bm25"
    direction = "disease-to-drug"
    weights = read_csv(directory / "weights-by-disease.csv")
    pools = defaultdict(list)
    for r in read_csv(directory / "paper-traces.csv"):
        pools[r["query_id"]].append(r)
    if set(pools) != {q for d, q in seen if d == direction}:
        raise ValueError("Forward query set differs from trace")
    groups = defaultdict(Counter)
    for qid, papers in pools.items():
        q = seen[direction, qid]
        if (
            len(papers) > study["pool_depth"]
            or len(set(p["pmid"] for p in papers)) != len(papers)
            or [int(p["rank"]) for p in papers] != list(range(1, len(papers) + 1))
        ):
            raise ValueError(f"Invalid paper pool for {qid}")
        links, bbb = defaultdict(list), {}
        for p in papers:
            if p["query_linked"] != "True" or not p["eligible_drugs"]:
                continue
            for db, sign in zip(
                p["eligible_drugs"].split("|"), p["eligible_bbb"].split("|"), strict=True
            ):
                if db not in p["drugs"].split("|") or bbb.setdefault(db, sign) != sign:
                    raise ValueError(f"Inconsistent linked ID or BBB label for {db}")
                links[db].append(float(p["score"]))
        best = {db: max(scores) for db, scores in links.items()}
        total = {db: sum(sorted(scores, reverse=True)) for db, scores in links.items()}
        for variant, score_map, extra, expected in [
            ("best", best, 0, q["rankings"][method]),
            ("with BBB", best, study["bbb_weight"], q["rankings"][method + "+feasibility"]),
            ("sum", total, 0, summed[method, direction, qid]),
        ]:
            ids = order(score_map, bbb, extra)
            if ids[:20] != expected:
                raise ValueError(f"Paper replay mismatch for {qid} {variant}")
            if variant != "sum":
                groups[method if not extra else method + "+feasibility"].update(
                    bbb[i] for i in ids[:10]
                )
        for r in weights:
            if r["query"] != papers[0]["query"]:
                continue
            ids = order(best, bbb, float(r["weight"]))[:10]
            metrics = calculate(ids, q["judgments"], 10)
            for metric in ("recall", "mrr", "ndcg", "unjudged"):
                check_close(metrics[metric], r[metric + "@10"], (qid, r["weight"], metric))
            counts = Counter(bbb[db] for db in ids)
            for key in ("positive", "negative", "unknown", "conflicting"):
                check_close(r[key], counts[key], (qid, r["weight"], key))
    for name, v in study["bbb"].items():
        for key in ("positive", "negative", "unknown", "conflicting"):
            check_close(v[key], groups[name][key], (name, key))
        check_close(v["total"], sum(groups[name].values()), (name, "total"))
    print(f"Rebuilt {method} lists for {len(pools)} queries, checked {len(weights)} weights.")


def order(scores, labels, weight):
    high = max(scores.values(), default=1)
    if high <= 0:
        raise ValueError("Expected positive lexical or fused scores for paper replay")
    signs = {"positive": 1, "negative": -1, "conflicting": 0, "unknown": 0}
    adjusted = {db: s / high + weight * signs[labels[db]] for db, s in scores.items()}
    return sorted(adjusted, key=lambda db: (-adjusted[db], db))


def verify(directory):
    study = json.loads((directory / "study.json").read_text())
    results = defaultdict(list)
    seen = {}
    with (directory / "replay.jsonl").open() as stream:
        for line in stream:
            q = json.loads(line)
            d = q["direction"]
            key = d, q["query_id"]
            if key in seen or set(q["rankings"]) != set(study["metrics"]):
                raise ValueError(f"Malformed result set for {key}")
            seen[key] = q
            for method, ids in q["rankings"].items():
                for k in study["ks"]:
                    results[method, d, k].append(calculate(ids, q["judgments"], k))
    count = 0
    with (directory / "metrics.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            m, d, k = row["method"], row["direction"], int(row["k"])
            values = results.pop((m, d, k))
            if len(values) != study["sizes"][d]:
                raise ValueError("Query count mismatch")
            for metric in values[0]:
                measured = mean(x[metric] for x in values)
                numbers = [float(row[metric])]
                metric_id = f"{metric}@{k}"
                numbers.append(study["metrics"][m][d][metric_id])
                if not all(math.isclose(a, measured, abs_tol=1e-12) for a in numbers):
                    raise ValueError(f"Metric mismatch for {d}, {m}, {metric_id}")
                count += 1
            if k == 10:
                print(f"{d:16} {m:22} Recall@10 {float(row['recall']):.4f}")
    if results or not count:
        raise ValueError("Incomplete verification")
    # Independently re-score the extra rankings as well as the designated primary run.
    summed = {}
    with (directory / "sum-rankings.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            key = row["method"], row["direction"], row["query_id"]
            if key in summed or key[1:] not in seen:
                raise ValueError("Unexpected aggregation result")
            summed[key] = row["ranked"]
    with (directory / "aggregation.csv").open(newline="") as stream:
        checks = 0
        for row in csv.DictReader(stream):
            method, direction = row["method"], row["direction"]
            metric, cutoff = row["metric"].split("@")
            queries = [q for (d, _), q in seen.items() if d == direction]
            for mode in ["sum_papers", "best_paper"]:
                values = []
                for q in queries:
                    ids = (
                        summed[method, direction, q["query_id"]]
                        if mode == "sum_papers"
                        else q["rankings"][method]
                    )
                    values.append(calculate(ids, q["judgments"], int(cutoff))[metric])
                if not math.isclose(mean(values), float(row[mode]), abs_tol=1e-12):
                    raise ValueError(f"Aggregation mismatch for {method} {direction} {mode}")
                checks += 1
    if not checks:
        raise ValueError("No aggregation results")
    check_collection(directory, study)
    check_paper_path(directory, study, seen, summed)
    print(f"Verified {checks} exploratory aggregation means.")
    print(f"Verified {count} metric values from {len(seen)} queries.")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path("results"))
    verify(parser.parse_args().directory)
