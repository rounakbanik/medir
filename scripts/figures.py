"""Generate editable SVG figures from a verified benchmark, with no plotting dependencies."""

import argparse
import csv
import json
from html import escape
from pathlib import Path

from verify_results import verify

INK = "#102f40"
TEAL = "#006d60"
SOFT = "#506b7b"
PALE = "#eaf1f3"
BLUE = "#327295"
AMBER = "#994b0a"

METHODS = {
    "random": "Random",
    "bm25": "BM25",
    "bm25+feasibility": "BM25 + BBB",
    "abc": "ABC",
    "dense": "Dense",
    "hybrid": "Hybrid",
    "hybrid+feasibility": "Hybrid + BBB",
    "cross-encoder": "Cross-encoder",
}
FORWARD = "disease-to-drug"
REVERSE = "drug-to-disease"


def table(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


class Chart:
    """One editable vector document. Text and measured bars share a 1,440 by 810 canvas."""

    def __init__(self, title, subtitle, study):
        self.body = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="810" '
            'viewBox="0 0 1440 810" font-family="Helvetica Neue, Arial, sans-serif">',
            f"<title>{escape(title)}</title>",
            '<rect width="1440" height="810" fill="white"/>',
        ]
        self.text(70, 85, title, 46, INK, True)
        self.text(72, 132, subtitle, 26, SOFT)
        self.line(72, 735, 1368, 735)
        self.text(72, 774, "DrugRePurposeIR    /    Provisional indication recovery", 19, SOFT)
        self.text(
            1368,
            774,
            f"Run {study['run'][:24]}    /    Index {study['index_hash'][:10]}"
            f"    /    Labels {study['judgments_sha256'][:10]}",
            19,
            SOFT,
            right=True,
        )

    def text(self, x, y, value, size=26, color=INK, bold=False, right=False):
        anchor = "end" if right else "start"
        weight = 700 if bold else 400
        self.body.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" '
            f'font-weight="{weight}" font-size="{size}">{escape(str(value))}</text>'
        )

    def line(self, x, y, end, bottom, color="#d4e0e4", width=2):
        self.body.append(
            f'<path d="M{x} {y} L{end} {bottom}" stroke="{color}" '
            f'stroke-width="{width}" fill="none"/>'
        )

    def bar(self, x, y, length, color=TEAL, height=24):
        self.body.append(
            f'<rect x="{x}" y="{y}" width="{length:.3f}" height="{height}" fill="{color}"/>'
        )

    def save(self, path):
        path.write_text("\n".join([*self.body, "</svg>"]) + "\n")


def performance(folder, study, direction, k):
    forward = direction == FORWARD
    n = study["sizes"][direction]
    subject = (
        "Drug rankings for disease queries" if forward else "Disease rankings for drug queries"
    )
    c = Chart(
        subject, f"Top {k} results, averaged across {n} queries with positive judgments", study
    )
    c.text(72, 203, "Method", 24, SOFT)
    for x, label in [(934, "Recall"), (1140, "MRR"), (1366, "nDCG")]:
        c.text(x, 203, label, 24, SOFT, right=True)
    c.line(72, 217, 1368, 217)
    methods = [m for m in METHODS if m in study["metrics"]]
    gap = 410 / len(methods)
    for i, m in enumerate(methods):
        y = round(228 + (i + 0.62) * gap)
        v = study["metrics"][m][direction]
        emphasis = m.startswith("hybrid")
        c.text(72, y, METHODS[m], 26, INK, emphasis)
        color = TEAL if m.endswith("+feasibility") else INK if emphasis else BLUE
        c.bar(360, y - 20, 445, PALE)
        c.bar(360, y - 20, 445 * v[f"recall@{k}"], color)
        for x, key in [(934, "recall"), (1140, "mrr"), (1366, "ndcg")]:
            c.text(x, y, f"{v[f'{key}@{k}']:.3f}", 26, INK, emphasis, True)
    c.text(
        72,
        687,
        "Recall includes positives with no eligible drug or linked paper."
        if forward
        else "The 12 disease candidates make early ranks especially useful.",
        24,
        SOFT,
    )
    c.save(folder / ("drug-rankings.svg" if forward else "disease-rankings.svg"))


def label_chart(folder, study):
    c = Chart(
        "BBB labels among the top ten drugs",
        "One count per returned position across the same disease queries",
        study,
    )
    colors = [TEAL, AMBER, BLUE, SOFT]
    entries = list(study["bbb"].items())
    maximum = max(1, max(v["total"] for _, v in entries))
    for j, (name, items) in enumerate(entries):
        x = 72 + 672 * j
        c.text(x, 218, METHODS[name] + f"   (n = {items['total']})", 31, INK, True)
        c.line(x, 237, x + 612, 237)
        for i, (key, label) in enumerate(
            [
                ("positive", "BBB+"),
                ("negative", "BBB−"),
                ("unknown", "Unknown"),
                ("conflicting", "Conflict"),
            ]
        ):
            y = 315 + i * 82
            c.text(x, y, label, 25)
            c.bar(x + 153, y - 23, 310, PALE, 28)
            c.bar(x + 153, y - 23, 310 * items[key] / maximum, colors[i], 28)
            c.text(x + 527, y, items[key], 28, INK, True, True)
            pct = items[key] / max(items["total"], 1)
            c.text(x + 615, y, f"{pct:.1%}", 22, SOFT, right=True)
        recall = study["metrics"][name][FORWARD]["recall@10"]
        c.text(x, 640, "Mean Recall@10", 26)
        c.text(x + 615, 640, f"{recall:.1%}", 32, INK, True, True)
    c.text(
        72,
        702,
        "The scoring rule uses these labels. The counts measure changes in composition.",
        23,
        SOFT,
    )
    c.save(folder / "bbb.svg")


def aggregation(folder, study):
    rows = [r for r in study["aggregation"] if r["direction"] == FORWARD]
    c = Chart(
        "How paper aggregation changes drug rankings",
        "Exploratory comparison on the same disease queries, with the BBB rule off",
        study,
    )
    c.text(72, 214, "Mean Recall@10", 27, SOFT)
    for i, r in enumerate(rows):
        y = 282 + 186 * i
        c.text(72, y, METHODS[r["method"]], 31, INK, True)
        for j, (key, name, color) in enumerate(
            [("best_paper", "Best paper", BLUE), ("sum_papers", "Sum of papers", TEAL)]
        ):
            bottom = y + j * 54
            c.text(292, bottom, name)
            c.bar(504, bottom - 24, 710, PALE, 30)
            c.bar(504, bottom - 24, 710 * r[key], color, 30)
            c.text(1365, bottom, f"{r[key]:.1%}", 30, INK, True, True)
        c.text(
            292,
            y + 103,
            f"{r['wins']} queries gained, {r['ties']} tied, {r['losses']} lost",
            22,
            SOFT,
        )
    c.text(
        72,
        684,
        "These same queries informed the comparison. A separate test set is still needed.",
        23,
        SOFT,
    )
    c.save(folder / "aggregation.svg")


def source_counts(folder, study, info, diseases):
    n = info["counts"]
    c = Chart(
        "PubMed coverage by collection stage",
        "1995–2025, with at most 150 records per disease and query year",
        study,
    )
    c.text(72, 211, "Collection", 30, INK, True)
    c.text(774, 211, "Parkinson disease", 30, INK, True)
    c.line(72, 229, 674, 229)
    c.line(774, 229, 1368, 229)
    row = next(d for d in diseases if d["disease"] == "parkinson")
    groups = [
        [
            ("Rows in 12 files", n["raw_rows"]),
            ("Distinct PMIDs", n["unique_pmids"]),
            ("Retained papers", info["documents"]),
            ("Papers with a drug mention", n["documents_with_drug"]),
        ],
        [
            ("Rows across 31 query years", row["raw"]),
            ("Distinct PMIDs", row["unique_pmids"]),
            ("Retained from this file", row["retained"]),
            ("Added by exact MeSH", row["extra_mesh"]),
            ("Distinct papers with this tag", row["tagged"]),
        ],
    ]
    for j, rows in enumerate(groups):
        for i, (label, value) in enumerate(rows):
            y = 299 + i * 68
            c.text([72, 774][j], y, label)
            c.text([671, 1365][j], y, f"{int(value):,}", 32, TEAL, True, True)
    c.text(
        72,
        683,
        "One paper can carry several disease tags. The collection counts each PMID once.",
        24,
        SOFT,
    )
    c.save(folder / "collection.svg")


def pipeline(folder, study, info):
    c = Chart(
        "How direct retrieval ranks a drug or disease",
        "The two search directions use the same PubMed index",
        study,
    )
    steps = [
        ("Query", "Drug or disease name", "Canonical ID and aliases"),
        ("Paper retrieval", "BM25 or PubMedBERT", "Hybrid fuses the ranks"),
        ("Evidence", f"Up to {study['pool_depth']} papers", "Both entities must link"),
        ("Candidate ranking", "Best paper per entity", "Normalize by top score"),
    ]
    for j, (heading, line1, line2) in enumerate(steps):
        x = 72 + j * 334
        c.text(x, 232, heading, 28, INK, True)
        c.text(x, 280, line1, 23, SOFT)
        c.text(x, 315, line2, 23, SOFT)
        c.bar(x, 188, 274, TEAL, 5)
        if j < 3:
            c.line(x + 279, 253, x + 316, 253, TEAL, 3)
            c.line(x + 307, 245, x + 316, 253, TEAL, 3)
            c.line(x + 307, 261, x + 316, 253, TEAL, 3)
    c.text(72, 417, "Drug eligibility for disease queries", 28, INK, True)
    c.text(72, 460, "Match to a single ingredient in an approved original FDA application", 25)
    c.text(72, 527, "Optional CNS adjustment", 28, INK, True)
    c.text(
        72,
        569,
        f"BBB+ adds {study['bbb_weight']}, BBB− subtracts {study['bbb_weight']}, "
        "and unknown or conflicting labels add zero.",
        25,
    )
    c.line(72, 603, 1368, 603)
    c.text(72, 653, "Separate evaluation", 28, TEAL, True)
    c.text(
        390,
        653,
        f"repoDB gives {study['positives']} positives and {study['negatives']} judged negatives.",
        25,
    )
    c.text(390, 691, "Only the evaluation reads the pair outcomes.", 24, SOFT)
    c.save(folder / "pipeline.svg")


def coverage(folder, study):
    c = Chart(
        "Which known pairs reach the first ten results?",
        "Successive counts for the same positive pairs in disease searches",
        study,
    )
    maximum = max(study["coverage"].values())
    for i, (label, value) in enumerate(study["coverage"].items()):
        y = 236 + i * 88
        c.text(72, y, label, 26)
        c.bar(485, y - 27, 746, PALE, 35)
        c.bar(485, y - 27, 746 * value / maximum, TEAL if i == 4 else BLUE, 35)
        c.text(1366, y, f"{value:,}", 32, INK, True, True)
    c.text(
        72,
        680,
        "These counts weight each pair equally. Macro recall gives each disease equal weight.",
        23,
        SOFT,
    )
    c.save(folder / "eligibility.svg")


def figures(path):
    verify(path)
    folder = path / "figures"
    folder.mkdir(exist_ok=True)
    study = json.loads((path / "study.json").read_text())
    info = json.loads((path / "ingestion-report.json").read_text())
    source_counts(folder, study, info, table(path / "diseases.csv"))
    pipeline(folder, study, info)
    performance(folder, study, FORWARD, 10)
    performance(folder, study, REVERSE, 3)
    coverage(folder, study)
    label_chart(folder, study)
    aggregation(folder, study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    figures(parser.parse_args().results)
