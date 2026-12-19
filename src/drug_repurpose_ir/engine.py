"""Turn a query into ranked entities with inspectable literature evidence.

Direct methods rank papers first, require query/candidate co-mentions, and
aggregate those paper scores into entities. Random and MeSH-bridge ABC are
comparison baselines. The optional BBB rule adjusts pair feasibility after
aggregation; it does not classify therapeutic versus adverse/background
mentions. Search scores must not be interpreted as efficacy probabilities.
"""

import hashlib
import json
import re
from collections import Counter, defaultdict

import numpy as np

from .config import Settings
from .entities import Registry, normalize
from .indexing import (
    cached_model_revision,
    dense_signature,
    input_signature,
    neural_environment,
    signature,
)
from .io import read_jsonl
from .models import Document, Entity, Evidence, SearchRequest, SearchResponse, SearchResult
from .reference_adapter import (
    LEXICAL_METHODS,
    lexical_query,
    load_reference_index,
    reference_cross_encoder,
    reference_ranker,
    reference_vector_ranker,
)

# Each direction tells us which kind of name to look up and what to return.
# A mechanism can be free text, so it has no required query type.
DIRECTIONS = {
    "disease-to-drug": ("disease", {"drug"}),
    "drug-to-disease": ("drug", {"disease"}),
    "mechanism": (None, {"drug", "disease"}),
}


def literature_names(entity):
    """Keep natural names in their original order. IDs are for lookup only."""
    identifiers = set(entity.identifiers.get("drugbank", []))
    aliases = [alias for alias in entity.aliases if alias not in identifiers]
    return list(dict.fromkeys([entity.name, *aliases]))


def query_text(entity):
    """For example, a DrugBank ID resolves to the name we search for in papers."""
    return " ".join(literature_names(entity))


def rrf(rankings: list[list[int]], constant: int = 60) -> dict[int, float]:
    """Fuse ordered document lists using reciprocal rank fusion (RRF).

    Args:
        rankings: Lists of document row indices, most relevant first.
        constant: Positive rank offset; each occurrence contributes 1/(offset+rank).

    Returns:
        Document row index to summed fusion score. Ranks are one-based.

    Fusion uses ordering rather than raw BM25/dot-product values, whose numerical
    scales differ. Sorting the returned mapping is the caller's responsibility.
    """
    # A document can receive contributions from both lexical and dense rank lists.
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] += 1 / (constant + rank)
    return dict(scores)


def aggregate(scores, mode, top_n):
    """Reduce one entity's nonempty supporting-paper scores to a single score.

    max uses the strongest paper; sum rewards all matched papers; top-mean
    averages up to top_n highest scores. The configuration validates mode and
    top_n. This helper assumes at least one supporting score is present.
    """
    ordered = sorted(scores, reverse=True)
    if mode == "max":
        return ordered[0]
    if mode == "sum":
        return sum(ordered)
    return float(np.mean(ordered[:top_n]))


def scale_score(score, low, high):
    """Rescale candidates within one query before adding any BBB weight."""
    if high > 0:
        # With a best score of 8, a candidate scoring 6 gets 6/8 = 0.75.
        return score / high
    if high > low:
        # Dividing by a negative winner would reverse the ranking.
        return (score - low) / (high - low)
    # All scores are tied at zero or below. Give every candidate equal weight.
    return 1.0


def bbb_adjustment(query, candidate, weight):
    """Look up the drug's blood–brain barrier label for a CNS disease."""
    if query is None:
        return 0.0
    if candidate.kind == "drug":
        drug, disease = candidate, query
    else:
        drug, disease = query, candidate

    # In reverse search the drug is fixed. All CNS diseases get the same shift.
    if not disease.cns:
        return 0.0
    if drug.bbb == "positive":
        return weight
    if drug.bbb == "negative":
        return -weight
    return 0.0  # Missing and conflicting labels stay neutral.


class SearchEngine:
    """Reuse one index and its ranked paper lists across searches.

    Start with search() for a single query. The homework rankers work on
    paper IDs. Only the last part of the pipeline ranks drugs or diseases.
    """

    def __init__(self, settings: Settings):
        """Validate snapshot compatibility and initialize lexical/search lookup state.

        Args:
            settings: Validated configuration matching the prepared data/index.

        Raises:
            ValueError: Index files are missing or the data/settings fingerprint changed.

        Neural weights are not loaded here. The supplied modules import their
        neural libraries, but BM25 does not instantiate or download a model.
        """
        self.settings = settings
        # Set cache defaults before the reference modules import neural libraries.
        neural_environment(settings)
        target = settings.paths.index
        if not (target / "manifest.json").exists():
            raise ValueError("Index missing. Run drugir prepare then drugir index.")
        self.manifest = json.loads((target / "manifest.json").read_text())
        if signature(input_signature(settings)) != self.manifest["index_hash"]:
            raise ValueError("Index is stale. Run drugir index after changing data or cutoff.")
        self.documents = [
            Document.model_validate(r) for r in read_jsonl(target / "documents.jsonl")
        ]
        self.registry = Registry(
            Entity.model_validate(r) for r in read_jsonl(target / "entities.jsonl")
        )
        # Restore the supplied inverted index and use its Ranker/BM25 classes directly.
        self.document_index = load_reference_index(settings)
        if set(self.document_index.document_metadata) != set(range(len(self.documents))):
            raise ValueError("Lexical docid/document alignment is invalid; rebuild index")
        self.ranker = reference_ranker(self.document_index, settings)
        self._lexical_rankers = {"bm25": self.ranker}
        self._vector_ranker = None
        self._cross_encoder = None
        self.model_revisions = {}
        # All methods share a cache of short ranked lists, including the dense top 200.
        self._retrieval_cache = {}
        # Reverse lookup maps support coverage reporting and the indirect MeSH-bridge baseline.
        self._entity_docs = defaultdict(set)
        self._mesh_docs = defaultdict(set)
        for i, doc in enumerate(self.documents):
            for eid in doc.entity_ids:
                self._entity_docs[eid].add(i)
            for term in doc.mesh:
                self._mesh_docs[normalize(term)].add(i)

    def candidate_allowed(self, entity: Entity) -> bool:
        """Check approval and optional historical availability for a result entity.

        Drug approval must be explicitly true when approved_only is enabled. With
        a cutoff, a drug also needs an observed approval date no later than that
        year. Diseases are not subject to drug-approval filtering. This checks result
        eligibility; entity-direction query resolution is a separate operation.
        """
        if entity.kind != "drug":
            return True
        if self.settings.retrieval.approved_only and entity.approved is not True:
            return False
        cutoff = self.settings.evaluation.cutoff_year
        if cutoff is None:
            return True
        return entity.approved_since is not None and entity.approved_since.year <= cutoff

    def candidate_ids(self, kind: str):
        """Return the full eligible catalogue IDs for one requested entity kind.

        Entities without indexed papers remain in this universe. Random retrieval
        can rank them, and evaluation can expose coverage failures instead of hiding
        difficult positives from its denominator.
        """
        # Include approved catalog entities without documents: random is a true entity baseline,
        # and evaluation does not hide corpus/normalization failures from the Recall denominator.
        return {
            e.id
            for e in self.registry.entities.values()
            if e.kind == kind and self.candidate_allowed(e)
        }

    def _load_vector_ranker(self):
        """Load the paper vectors and the very same model used to encode them."""
        target = self.settings.paths.index
        meta_path = target / "dense.json"
        if not meta_path.exists():
            raise ValueError("Dense index missing. Run drugir index --dense.")
        meta = json.loads(meta_path.read_text())
        expected = dense_signature(self.settings, self.manifest["index_hash"])
        if meta["signature"] != expected:
            raise ValueError("Dense embeddings are stale. Run drugir index --dense.")

        # Matrix row i, lexical docid i and documents[i] must refer to one paper.
        embeddings = np.load(target / "embeddings.npy", mmap_mode="r", allow_pickle=False)
        if len(embeddings) != len(self.documents):
            raise ValueError("Dense row/document alignment is invalid; rebuild index")
        revision = meta.get("resolved_revision")
        self.model_revisions["dense"] = revision
        return reference_vector_ranker(self.settings, embeddings, revision)

    def retrieve(self, text, method):
        """Return cached paper rankings, computing them only when absent.

        The per-instance cache holds at most 256 (query text, method) entries and
        refreshes their recency when reused. Callers treat returned ranking lists as
        read-only. Feasibility changes entity scores later and can reuse these papers.
        """
        # Cache by exact expanded query and method; a BBB toggle can reuse first-stage papers.
        key = (text, method)
        if key in self._retrieval_cache:
            value = self._retrieval_cache.pop(key)
            self._retrieval_cache[key] = value
            return value
        value = self._retrieve(text, method)
        if len(self._retrieval_cache) >= 256:
            self._retrieval_cache.pop(next(iter(self._retrieval_cache)))
        self._retrieval_cache[key] = value
        return value

    def _retrieve(self, text, method):
        """Return (paper row, score) pairs. The paper limit is separate from result k."""
        settings = self.settings.retrieval
        limit = settings.candidate_documents
        if method in LEXICAL_METHODS:
            # The homework Ranker looks up query terms in the inverted index.
            if method not in self._lexical_rankers:
                self._lexical_rankers[method] = reference_ranker(
                    self.document_index, self.settings, method
                )
            # A negative BM25 score is still a valid match.
            return lexical_query(self._lexical_rankers[method], text, method)[:limit]

        if method == "dense":
            if self._vector_ranker is None:
                self._vector_ranker = self._load_vector_ranker()
            # VectorRanker already returns (row, dot product). Break ties by paper ID.
            ranked = self._vector_ranker.query(text)
            return sorted(ranked, key=lambda pair: (-pair[1], self.documents[pair[0]].id))[:limit]

        if method == "hybrid":
            # Fuse positions. BM25 scores and dot products have different units.
            lexical = [i for i, _ in self.retrieve(text, "bm25")]
            dense = [i for i, _ in self.retrieve(text, "dense")]
            fused = rrf([lexical, dense], settings.rrf_k)
            ordered = sorted(fused, key=lambda i: (-fused[i], self.documents[i].id))
            return [(i, fused[i]) for i in ordered[:limit]]

        if method == "cross-encoder":
            # MiniLM reads the query and each shortlisted paper together.
            candidates = [i for i, _ in self.retrieve(text, "hybrid")]
            return self._rerank(text, candidates)
        raise ValueError(f"Unknown paper retrieval method: {method}")

    def _rerank(self, text, candidates):
        """Batch the same query and paper pairs used by the homework cross-encoder."""
        if not candidates:
            return []
        settings = self.settings.retrieval
        if self._cross_encoder is None:
            self._cross_encoder = reference_cross_encoder(self.settings, self.documents)
            self.model_revisions["cross_encoder"] = cached_model_revision(
                settings.cross_encoder_model, settings.cross_encoder_revision
            )
        pairs = [(text, self._cross_encoder.raw_text_dict[i]) for i in candidates]
        scores = self._cross_encoder.model.predict(
            pairs, batch_size=settings.batch_size, show_progress_bar=False
        )
        # Each predicted score corresponds to one paper in the input batch.
        ranked = zip(candidates, map(float, scores), strict=True)
        return sorted(ranked, key=lambda pair: (-pair[1], pair[0]))

    def _direct(self, ranked, entity, targets, aggregation):
        """Group supporting papers by eligible candidate, then score each group."""
        supports = defaultdict(dict)
        for row, paper_score in ranked:
            links = self.documents[row].entity_ids
            # A semantically similar paper can lack the actual query entity.
            # Free-text mechanism searches have no required entity link.
            if entity and entity.id not in links:
                continue
            for eid in links:
                candidate = self.registry.entities[eid]
                if candidate.kind in targets and self.candidate_allowed(candidate):
                    # One key per paper prevents repeated mentions adding extra votes.
                    supports[eid][row] = paper_score

        scores = {}
        for eid, papers in supports.items():
            # In the main experiment one candidate inherits its best paper score.
            scores[eid] = aggregate(
                papers.values(), aggregation, self.settings.retrieval.aggregation_top_n
            )
        return scores, supports

    def _random(self, query, entity, targets):
        """Give every eligible result a reproducible draw, even with no papers."""
        seed_text = f"{self.settings.retrieval.seed}:{query}"
        seed = int(hashlib.sha256(seed_text.encode()).hexdigest()[:16], 16)
        rng = np.random.default_rng(seed)
        ids = set()
        for kind in targets:
            ids.update(self.candidate_ids(kind))
        if entity:
            ids.discard(entity.id)
        # Sorting first gives the same random draw to each ID on every machine.
        return {eid: float(rng.random()) for eid in sorted(ids)}

    def _abc(self, entity, target_kinds):
        """Score indirect A-to-B-to-C associations using shared non-entity MeSH terms.

        A is the resolved query entity, B is a shared MeSH term, and C is a candidate
        entity. Candidate evidence comes from bridge papers outside A's own paper
        set. Weighting combines query-side occurrence, bridge specificity, and
        candidate paper count. Shared terms are descriptive links, not causal proof.

        Returns:
            (entity_scores, supporting_document_scores) dictionaries for search.

        Raises:
            ValueError: No unambiguous query entity was resolved.
        """
        if entity is None:
            raise ValueError("ABC requires a resolvable drug or disease query")
        query_docs = self._entity_docs[entity.id]
        # B terms are shared MeSH descriptors that are not themselves resolved entity names.
        bridges = Counter()
        # MeSH co-occurrence is a transparent A->B->C baseline, not mechanistic inference.
        for i in query_docs:
            bridges.update(
                normalize(t) for t in set(self.documents[i].mesh) if not self.registry.resolve(t)
            )
        scores, supports = defaultdict(float), defaultdict(dict)
        for term, count in sorted(bridges.items()):
            if not term:
                continue
            docs = self._mesh_docs[term]
            idf = np.log(1 + len(self.documents) / max(len(docs), 1))
            weight = count / max(len(query_docs), 1) * idf
            # Exclude direct query papers: this baseline measures indirect shared terms.
            for i in sorted(docs - query_docs):
                for eid in self.documents[i].entity_ids:
                    candidate = self.registry.entities[eid]
                    if candidate.kind in target_kinds and self.candidate_allowed(candidate):
                        scores[eid] += weight / max(len(self._entity_docs[eid]), 1)
                        supports[eid][i] = supports[eid].get(i, 0) + float(weight)
        return scores, supports

    def search(
        self,
        query: str,
        direction="disease-to-drug",
        method="bm25",
        k=10,
        feasibility=False,
        aggregation=None,
    ):
        """Resolve a query and return ranked drugs/diseases with supporting papers.

        Args:
            query: Entity name/alias/ID, or free text for mechanism direction.
            direction: disease-to-drug, drug-to-disease, or mechanism.
            method: random, bm25, dense, hybrid, cross-encoder, or abc.
            k: Maximum final entities to return, between 1 and 100.
            aggregation: Override direct-paper aggregation for this request only.
            feasibility: Apply the configured BBB adjustment to CNS pairs when true.

        Returns:
            SearchResponse containing canonical entities, normalized score components,
            bounded evidence excerpts, and applicable coverage/metadata warnings.

        Direct methods require both entities in a selected paper. Aggregate scores
        are divided by the highest entity score for this query, then BBB adjustments
        are added. Unknown/conflicting BBB labels remain neutral. Mechanism queries
        without a disease context receive no pair-specific BBB adjustment.

        Raises:
            ValueError: An entity query is unknown/ambiguous or a required index is stale.
            pydantic.ValidationError: Request values such as k/method are invalid.
        """
        request = SearchRequest(
            query=query,
            direction=direction,
            method=method,
            k=k,
            feasibility=feasibility,
            aggregation=aggregation,
        )
        query = request.query.strip()
        kind, targets = DIRECTIONS[request.direction]
        entity = self.registry.resolve(query, kind)
        if kind and entity is None:
            raise ValueError(f"Query is unknown or ambiguous as a {kind}; add an explicit alias")

        # Random draws and indirect MeSH links are baselines. Only direct methods
        # start with ranked papers and apply a user-selected aggregation rule.
        aggregation = None
        paper_ranks = {}
        if method == "random":
            scores = self._random(query, entity, targets)
            supports = {}
        elif method == "abc":
            scores, supports = self._abc(entity, targets)
        else:
            aggregation = request.aggregation or self.settings.retrieval.aggregation
            text = query_text(entity) if entity else query
            ranked = self.retrieve(text, method)
            paper_ranks = {row: rank for rank, (row, _) in enumerate(ranked, 1)}
            scores, supports = self._direct(ranked, entity, targets, aggregation)

        # Remove the query itself before finding the normalization bounds.
        if entity:
            scores.pop(entity.id, None)
        low = min(scores.values(), default=0)
        high = max(scores.values(), default=0)
        results = self._rank_entities(entity, scores, supports, low, high, feasibility)

        # Sort all candidates first. Extract excerpts only for those the user sees.
        top = results[:k]
        for result in top:
            papers = supports.get(result.entity.id, {})
            ordered = sorted(papers.items(), key=lambda item: (-item[1], item[0]))
            for row, score in ordered[: self.settings.retrieval.evidence_per_entity]:
                result.evidence.append(
                    self._evidence(row, score, entity, query, result.entity, paper_ranks.get(row))
                )

        warnings = []
        if feasibility:
            warnings.append("BBB labels are retrospective; unknown/conflicting labels are neutral.")
        if entity and not self._entity_docs[entity.id]:
            warnings.append(
                "No indexed paper contains this query entity; literature coverage is missing."
            )
        return SearchResponse(
            query=query,
            direction=direction,
            method=method,
            resolved_entity=entity.id if entity else None,
            query_entity=entity,
            aggregation=aggregation,
            candidate_count=len(results),
            max_raw_score=high,
            min_raw_score=low,
            results=top,
            warnings=warnings,
        )

    def _rank_entities(self, entity, scores, supports, low, high, feasibility):
        """Keep the retrieval score and optional BBB change visible separately."""
        results = []
        for eid, raw_score in scores.items():
            candidate = self.registry.entities[eid]
            base = scale_score(raw_score, low, high)
            adjustment = 0.0
            if feasibility:
                adjustment = bbb_adjustment(entity, candidate, self.settings.retrieval.bbb_weight)
            results.append(
                SearchResult(
                    entity=candidate,
                    raw_score=raw_score,
                    score=base + adjustment,
                    retrieval_score=base,
                    feasibility_adjustment=adjustment,
                    evidence_count=len(supports.get(eid, {})),
                    evidence=[],
                )
            )
        # Canonical IDs make ties deterministic, even for the all-equal case.
        return sorted(results, key=lambda result: (-result.score, result.entity.id))

    def _evidence(self, i, score, entity, query, candidate, paper_rank):
        """Choose an actual abstract sentence and describe its visible mentions."""
        doc = self.documents[i]
        query_names = literature_names(entity) if entity else [query]
        q = [normalize(name) for name in query_names]
        c = [normalize(name) for name in literature_names(candidate)]
        terms = set((q[0] + " " + c[0]).split())

        def matches(sentence):
            text = " " + normalize(sentence) + " "
            # Surround names with spaces so we only count whole words.
            left = any(f" {name} " in text for name in q if name)
            right = any(f" {name} " in text for name in c if name)
            drug = left if entity and entity.kind == "drug" else right
            # max() checks the tuple left to right. Both names win, then a drug mention.
            return left and right, drug, right, left, len(terms.intersection(text.split()))

        sentences = re.split(r"(?<=[.!?])\s+", doc.abstract)
        snippet = max(sentences, key=matches, default=doc.abstract)[:700]
        # A name may occur after character 700 or only in the title or metadata.
        # Report exactly what the shortened excerpt still contains.
        _, _, right, left, _ = matches(snippet)
        match = {
            (True, True): "both",
            (True, False): "query",
            (False, True): "candidate",
            (False, False): "neither",
        }
        return Evidence(
            document_id=doc.id,
            title=doc.title,
            publication_date=doc.publication_date,
            url=doc.url,
            score=float(score),
            snippet=snippet,
            paper_rank=paper_rank,
            excerpt_match=match[left, right],
        )
