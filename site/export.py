"""Export public numeric search data from a *local*, evaluated neuro index.

The web client needs paper IDs, dates, scores, and links between entities. Never
serialize Documents, private annotations, file paths, or the local review pages.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from drug_repurpose_ir.config import load_config
from drug_repurpose_ir.engine import SearchEngine, query_text
from drug_repurpose_ir.indexing import signature
from drug_repurpose_ir.io import digest

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "site" / "snapshot"


def save(name, obj):
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / name).write_text(
        json.dumps(obj, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def pmid(paper):
    return int(paper.id.removeprefix("pubmed:"))


def export(results):
    config = load_config(ROOT / "configs/neuro.yaml")
    study = json.loads((results / "study.json").read_text())
    engine = SearchEngine(config)
    index = config.paths.index
    source = {p.name: digest(p) for p in (ROOT / "src/drug_repurpose_ir").glob("*.py")}
    if (
        study["index_hash"] != engine.manifest["index_hash"]
        or study["settings_sha256"] != signature(config.model_dump(exclude={"paths"}))
        or study["judgments_sha256"] != digest(config.paths.processed / "judgments.jsonl")
        or study["source_sha256"]
        != hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
        or digest(index / "embeddings.npy")
        != json.loads((results / "dense.json").read_text())["sha256"]
    ):
        raise ValueError("Study, code, index, labels, vectors and configuration must agree.")
    entities = sorted(engine.registry.entities.values(), key=lambda e: e.name.casefold())
    lookup = {e.id: n for n, e in enumerate(entities)}
    catalogue, pairs = [], defaultdict(dict)
    for e in entities:
        fields = e.model_dump(include={"id", "kind", "name", "aliases", "cns", "bbb"})
        fields["identifiers"] = {
            k: v for k, v in e.identifiers.items() if k in {"drugbank", "mesh"}
        }
        fields["papers"] = len(engine._entity_docs[e.id])
        fields["eligible"] = engine.candidate_allowed(e)
        catalogue.append(fields)
    # A corpus-wide count and one example PMID for each linked disease/drug.
    for doc in engine.documents:
        drugs = [lookup[i] for i in doc.entity_ids if i.startswith("drug:")]
        for disease in (lookup[i] for i in doc.entity_ids if i.startswith("disease:")):
            for drug in drugs:
                pairs[disease].setdefault(drug, [0, pmid(doc)])[0] += 1
    r = config.retrieval
    health = dict(
        index_hash=study["index_hash"],
        run=study["run"],
        labels=study["judgments_sha256"],
        diseases=len(engine.candidate_ids("disease")),
        drugs=sum(e.kind == "drug" for e in entities),
        eligible=len(engine.candidate_ids("drug")),
        documents=len(engine.documents),
        dense=True,
        team=True,
        all_cns=all(e.cns for e in entities if e.kind == "disease"),
        aggregation=r.aggregation,
        weight=r.bbb_weight,
        rrf=r.rrf_k,
        depth=r.candidate_documents,
        top_n=r.aggregation_top_n,
        evidence=r.evidence_per_entity,
    )
    pools = []
    for n, e in enumerate(entities):
        methods = {}
        for method in ("bm25", "dense", "hybrid"):
            ranked = engine.retrieve(query_text(e), method)
            linked = []
            for rank, (row, score) in enumerate(ranked, 1):
                doc = engine.documents[row]
                if e.id not in doc.entity_ids:
                    continue
                targets = [lookup[t] for t in doc.entity_ids if t.split(":")[0] != e.kind]
                if targets:
                    # The local engine breaks evidence score ties by document row.
                    year = doc.publication_date.year if doc.publication_date else None
                    linked.append([rank, float(score), row, pmid(doc), year, targets])
            methods[method] = [len(ranked), linked]
        pools.append(methods)
        if (n + 1) % 100 == 0:
            print(f"Prepared {n + 1} of {len(entities)} catalogue queries", flush=True)
    save("search.json", dict(health=health, entities=catalogue, shared=pairs, pools=pools))
    print(f"Exported {study['run']} with {len(pools)} searchable entities.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    export(parser.parse_args().results)
