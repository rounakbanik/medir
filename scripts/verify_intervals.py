"""Recompute paired query-level percentile intervals from CSVs with NumPy only."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np


def table(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def verify(directory):
    settings = json.loads((directory / "study.json").read_text())
    per_query = table(directory / "per-query.csv")
    values = {(r["direction"], r["query_id"], r["method"]): r for r in per_query}
    if len(values) != len(per_query):
        raise ValueError("Duplicate per-query row")
    draws = {}
    for d, n in settings["sizes"].items():
        rng = np.random.default_rng(settings["seed"])
        draws[d] = rng.integers(n, size=(settings["resamples"], n))

    def compare(direction, deltas, row, avg):
        x = np.asarray(deltas)
        if x.shape != (settings["sizes"][direction],):
            raise ValueError("Unexpected number of matched cases")
        means = x[draws[direction]].mean(axis=1)
        lo, hi = np.percentile(means, [2.5, 97.5])
        expected = [float(row[col]) for col in (avg, "low", "high")]
        np.testing.assert_allclose([x.mean(), lo, hi], expected, rtol=1e-10, atol=1e-12)

    comparisons = table(directory / "paired.csv")
    for r in comparisons:
        a, b = r["comparison"].split(" minus ")
        d, m = r["direction"], r["metric"]
        ids = sorted(q for direction, q, variant in values if direction == d and variant == a)
        deltas = [float(values[d, q, a][m]) - float(values[d, q, b][m]) for q in ids]
        compare(d, deltas, r, "mean")
    aggregation = table(directory / "aggregation.csv")
    detail = table(directory / "aggregation-by-query.csv")
    for r in aggregation:
        deltas = [
            float(q["sum_papers"]) - float(q["best_paper"])
            for q in detail
            if all(q[k] == r[k] for k in ("direction", "method", "metric"))
        ]
        compare(r["direction"], deltas, r, "difference")
        leave = (
            [np.mean([x for j, x in enumerate(deltas) if j != i]) for i in range(len(deltas))]
            if len(deltas) > 1
            else deltas
        )
        np.testing.assert_allclose(
            [min(leave), max(leave)],
            [float(r[k + "_leave_one_out_delta"]) for k in ("smallest", "largest")],
            atol=1e-12,
        )
    print(f"Verified {len(comparisons)} method and {len(aggregation)} aggregation intervals.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path("results"))
    verify(parser.parse_args().directory)
