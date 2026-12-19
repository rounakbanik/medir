"""Local search, pair inspection and the bundled browser client."""

import json
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from . import __version__
from .engine import SearchEngine, query_text
from .entities import normalize
from .indexing import dense_signature, signature
from .io import digest
from .models import SearchRequest, SearchResponse
from .repurposing import build_screen

WEB = Path(__file__).parent / "web"


class TraceRequest(SearchRequest):
    candidate: str = Field(min_length=1, max_length=200)
    direction: Literal["disease-to-drug", "drug-to-disease"] = "disease-to-drug"
    method: Literal["bm25", "dense", "hybrid"] = "bm25"


def inspect_pair(engine, request):
    """Locate the first exclusion of a pair without reading any evaluation labels."""
    forward = request.direction == "disease-to-drug"
    query = engine.registry.resolve(request.query, "disease" if forward else "drug")
    candidate = engine.registry.resolve(request.candidate, "drug" if forward else "disease")
    if not query or not candidate:
        raise ValueError("Select a known drug and disease.")
    left = engine._entity_docs[query.id]
    right = engine._entity_docs[candidate.id]
    shared = left & right
    ranked = engine.retrieve(query_text(query), request.method)
    # Keep paper order so the example is the highest-ranked shared paper.
    matches = [i for i, _ in ranked if i in shared]
    # Search a little deeper than the displayed list to explain cutoff misses.
    # The engine reuses the paper ranking above from its cache.
    result = engine.search(
        request.query,
        request.direction,
        request.method,
        100,
        request.feasibility,
        request.aggregation,
    )
    position = next(
        (n for n, r in enumerate(result.results, 1) if r.entity.id == candidate.id), None
    )
    # Report only the first failed check. A blocked drug can still have papers.
    allowed = engine.candidate_allowed(candidate)
    if not allowed:
        reason = "approval"
    elif not shared:
        reason = "coverage"
    elif not matches:
        reason = "pool"
    elif position is None or position > request.k:
        reason = "cutoff"
    else:
        reason = "returned"
    example = None
    if shared:
        # If the pool missed every shared paper, show a stable corpus example.
        index = matches[0] if matches else min(shared)
        example = engine.documents[index]
    return {
        "candidate": candidate,
        "query": query,
        "eligible": allowed,
        "query_papers": len(left),
        "candidate_papers": len(right),
        "shared": len(shared),
        "retrieved": len(ranked),
        "shared_retrieved": len(matches),
        "position": position,
        "reason": reason,
        "example": dict(id=example.id, title=example.title, url=example.url) if example else None,
    }


def create_app(settings):
    """Share the CLI engine across requests. Serialize access to its mutable model caches."""
    engine = SearchEngine(settings)
    lock = Lock()
    app = FastAPI(
        title="DrugRePurposeIR",
        version=__version__,
        description="Research literature retrieval and candidate evidence.",
    )
    app.mount("/assets", StaticFiles(directory=WEB), name="assets")
    index_hash = engine.manifest["index_hash"]
    catalogue = sorted(engine.registry.entities.values(), key=lambda e: e.name.casefold())
    diseases = [e for e in catalogue if e.kind == "disease"]
    screen = None

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/health")
    def health():
        target = settings.paths.index
        metadata = target / "dense.json"
        dense = (
            metadata.is_file()
            and (target / "embeddings.npy").is_file()
            and json.loads(metadata.read_text())["signature"]
            == dense_signature(settings, index_hash)
        )
        return {
            "status": "ok",
            "documents": len(engine.documents),
            "index_hash": index_hash,
            "dense": dense,
            "diseases": len(diseases),
            "all_cns": all(d.cns for d in diseases),
            "drugs": len(catalogue) - len(diseases),
            "eligible": len(engine.candidate_ids("drug")),
            "depth": settings.retrieval.candidate_documents,
            "aggregation": settings.retrieval.aggregation,
            "weight": settings.retrieval.bbb_weight,
            "team": bool(settings.paths.team),
            "repurposing": bool(settings.paths.team and not settings.evaluation.cutoff_year),
            "rrf": settings.retrieval.rrf_k,
            "demo": settings.paths.raw.name == "demo",
        }

    def guarded(operation):
        try:
            with lock:
                return operation()
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except (RuntimeError, OSError) as error:
            raise HTTPException(
                status_code=503, detail="Model unavailable. Check the local cache."
            ) from error

    @app.post("/search", response_model=SearchResponse)
    def search(request: SearchRequest):
        return guarded(lambda: engine.search(**request.model_dump()))

    @app.post("/trace")
    def trace(request: TraceRequest):
        return guarded(lambda: inspect_pair(engine, request))

    @app.get("/repurposing")
    def repurposing():
        """Share one full-corpus pass across the local browser's target filters."""

        def load():
            nonlocal screen
            if screen is None:
                screen = build_screen(engine, include_text=True)
            return screen

        return guarded(load)

    @app.get("/entities")
    def entities(kind: str = "disease", q: str = "", limit: int = 20):
        if kind not in {"drug", "disease"} or not 1 <= limit <= 100:
            raise HTTPException(status_code=422, detail="Invalid kind or limit (1-100)")
        needle = normalize(q)
        found = []
        for e in catalogue:
            if e.kind != kind:
                continue
            names = [normalize(n) for n in [e.name, e.id, *e.aliases]]
            if any(needle in n for n in names):
                priority = 0 if needle in names else 1 if names[0].startswith(needle) else 2
                found.append((priority, e))
        return [e for _, e in sorted(found, key=lambda item: item[0])[:limit]]

    @app.get("/study")
    def study():
        path = settings.paths.runs / "study.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="No published local benchmark")
        data = json.loads(path.read_text())
        if (
            data["index_hash"] != index_hash
            or data["settings_sha256"] != signature(settings.model_dump(exclude={"paths"}))
            or data["judgments_sha256"] != digest(settings.paths.processed / "judgments.jsonl")
        ):
            raise HTTPException(status_code=409, detail="Benchmark does not match this snapshot")
        return data

    return app
