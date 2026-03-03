"""Hybrid search pipeline: BM25 + Dense + RRF + Cross-encoder reranking."""

import logging
from typing import List, Dict, Any, Optional

from services.bm25_store import BM25Store
from services.chroma_store import ChromaStore
from services import embedder

logger = logging.getLogger(__name__)

_reranker = None
_reranker_model_name: str = ""


def _get_reranker(model_name: str):
    global _reranker, _reranker_model_name
    if _reranker is None or _reranker_model_name != model_name:
        from sentence_transformers import CrossEncoder
        logger.info("Loading reranker model: %s", model_name)
        _reranker = CrossEncoder(model_name)
        _reranker_model_name = model_name
    return _reranker


def _reciprocal_rank_fusion(
    *rankings: List[Dict[str, Any]],
    k: int = 60,
) -> List[Dict[str, Any]]:
    """
    Merge multiple ranked lists using Reciprocal Rank Fusion.
    Each ranking is a list of dicts with a unique 'text' key.
    Returns merged list sorted by RRF score, with 'rrf_score' added.
    """
    scores: Dict[str, float] = {}
    docs_by_text: Dict[str, Dict[str, Any]] = {}

    for ranking in rankings:
        for rank, doc in enumerate(ranking):
            text = doc["text"]
            scores[text] = scores.get(text, 0.0) + 1.0 / (k + rank + 1)
            if text not in docs_by_text:
                docs_by_text[text] = doc

    merged = []
    for text, rrf_score in sorted(scores.items(), key=lambda x: x[1], reverse=True):
        doc = dict(docs_by_text[text])
        doc["rrf_score"] = rrf_score
        merged.append(doc)

    return merged


class SearchService:
    def __init__(
        self,
        bm25_store: BM25Store,
        chroma_store: ChromaStore,
        embedding_model: str,
        reranker_model: str,
    ):
        self.bm25_store = bm25_store
        self.chroma_store = chroma_store
        self.embedding_model = embedding_model
        self.reranker_model = reranker_model

    def search(
        self,
        query: str,
        wiki_slug: str,
        wiki_id: str,
        top_k: int = 5,
        category_filter: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Full hybrid search pipeline:
        1. BM25 sparse search → top 20
        2. Dense vector search → top 20
        3. RRF merge → top 40
        4. Cross-encoder rerank → top K
        """
        # Track which stage each result came from
        bm25_results = self.bm25_store.search(query, wiki_slug, top_k=20)
        bm25_texts: set = {r["text"] for r in bm25_results}

        query_emb = embedder.embed_query(query, self.embedding_model)

        # Build ChromaDB where filter for categories
        where: Optional[Dict[str, Any]] = None
        if category_filter:
            # ChromaDB supports simple string equality; we use $contains workaround
            # by filtering post-retrieval since ChromaDB's metadata filter on
            # comma-joined strings can be tricky
            pass

        dense_results = self.chroma_store.query_dense(
            wiki_slug, query_emb, top_k=20, where=None
        )
        dense_texts: set = {r["text"] for r in dense_results}

        # Apply category filter post-retrieval
        if category_filter:
            bm25_results = _filter_by_categories(bm25_results, category_filter)
            dense_results = _filter_by_categories(dense_results, category_filter)

        # RRF merge
        merged = _reciprocal_rank_fusion(bm25_results, dense_results)

        # Limit to top 40 for reranking
        candidates = merged[:40]

        if not candidates:
            return []

        # Cross-encoder reranking
        try:
            reranker = _get_reranker(self.reranker_model)
            pairs = [(query, c["text"]) for c in candidates]
            rerank_scores = reranker.predict(pairs)

            for doc, score in zip(candidates, rerank_scores):
                doc["rerank_score"] = float(score)

            candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
        except Exception as exc:
            logger.warning("Reranking failed, falling back to RRF order: %s", exc)
            for doc in candidates:
                doc["rerank_score"] = doc.get("rrf_score", 0.0)

        top_results = candidates[:top_k]

        # Build final response list
        output = []
        for doc in top_results:
            text = doc["text"]
            in_bm25 = text in bm25_texts
            in_dense = text in dense_texts
            if in_bm25 and in_dense:
                source = "hybrid"
            elif in_bm25:
                source = "bm25"
            else:
                source = "dense"

            meta = doc.get("metadata", {})
            output.append(
                {
                    "text": text,
                    "score": doc.get("rerank_score", doc.get("rrf_score", 0.0)),
                    "retrieval_source": source,
                    "metadata": {
                        "page_title": meta.get("page_title", ""),
                        "section_title": meta.get("section_title", ""),
                        "page_url": meta.get("page_url", ""),
                        "wiki_id": wiki_id,
                        "categories": meta.get("categories", []),
                    },
                }
            )
        return output


def _filter_by_categories(
    results: List[Dict[str, Any]], categories: List[str]
) -> List[Dict[str, Any]]:
    """Keep only results whose categories overlap with the filter list."""
    lower_filter = {c.lower() for c in categories}
    filtered = []
    for doc in results:
        meta = doc.get("metadata", {})
        doc_cats = meta.get("categories", [])
        if isinstance(doc_cats, str):
            doc_cats = doc_cats.split(",")
        doc_cats_lower = {c.lower().strip() for c in doc_cats}
        if doc_cats_lower & lower_filter:
            filtered.append(doc)
    return filtered
