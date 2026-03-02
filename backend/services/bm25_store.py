"""BM25 index per wiki, persisted to disk as a pickle."""

import logging
import pickle
import os
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from rank_bm25 import BM25Okapi

logger = logging.getLogger(__name__)


def _tokenize(text: str) -> List[str]:
    """Simple lowercase word tokenizer."""
    return re.findall(r"\w+", text.lower())


class BM25Store:
    def __init__(self, bm25_path: str):
        self.bm25_path = bm25_path
        Path(bm25_path).mkdir(parents=True, exist_ok=True)
        # Cache loaded indices in memory
        self._indices: Dict[str, Tuple[BM25Okapi, List[Dict[str, Any]]]] = {}

    def _pkl_path(self, wiki_slug: str) -> str:
        return os.path.join(self.bm25_path, f"{wiki_slug}.pkl")

    def build_index(self, wiki_slug: str, documents: List[Dict[str, Any]]):
        """
        Build and persist BM25 index from a list of document dicts.
        Each document must have a 'text' key.
        """
        if not documents:
            logger.warning("No documents to index for %s", wiki_slug)
            return

        corpus = [_tokenize(doc["text"]) for doc in documents]
        index = BM25Okapi(corpus)

        pkl_path = self._pkl_path(wiki_slug)
        with open(pkl_path, "wb") as f:
            pickle.dump({"index": index, "documents": documents}, f)

        self._indices[wiki_slug] = (index, documents)
        logger.info("BM25 index built for %s: %d docs", wiki_slug, len(documents))

    def _load_index(self, wiki_slug: str) -> Optional[Tuple[BM25Okapi, List[Dict[str, Any]]]]:
        if wiki_slug in self._indices:
            return self._indices[wiki_slug]

        pkl_path = self._pkl_path(wiki_slug)
        if not os.path.exists(pkl_path):
            return None

        with open(pkl_path, "rb") as f:
            data = pickle.load(f)

        self._indices[wiki_slug] = (data["index"], data["documents"])
        return self._indices[wiki_slug]

    def search(
        self,
        query: str,
        wiki_slug: str,
        top_k: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        BM25 search. Returns list of {text, score, metadata} dicts.
        """
        loaded = self._load_index(wiki_slug)
        if loaded is None:
            logger.warning("No BM25 index found for %s", wiki_slug)
            return []

        index, documents = loaded
        tokens = _tokenize(query)
        scores = index.get_scores(tokens)

        # Get top-k indices sorted by score
        ranked = sorted(
            enumerate(scores), key=lambda x: x[1], reverse=True
        )[:top_k]

        results = []
        for doc_idx, score in ranked:
            if score <= 0:
                continue
            doc = documents[doc_idx]
            meta = doc.get("metadata", {})
            categories_raw = meta.get("categories", "")
            results.append(
                {
                    "text": doc["text"],
                    "score": float(score),
                    "metadata": {
                        **meta,
                        "categories": (
                            categories_raw.split(",") if isinstance(categories_raw, str) else categories_raw
                        ),
                    },
                }
            )
        return results

    def delete_index(self, wiki_slug: str):
        pkl_path = self._pkl_path(wiki_slug)
        if os.path.exists(pkl_path):
            os.remove(pkl_path)
        self._indices.pop(wiki_slug, None)
        logger.info("Deleted BM25 index for %s", wiki_slug)

    def index_exists(self, wiki_slug: str) -> bool:
        return os.path.exists(self._pkl_path(wiki_slug))
