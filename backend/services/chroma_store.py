"""ChromaDB abstraction — one collection per wiki, fully isolated."""

import logging
import re
from typing import List, Dict, Any, Optional
from pathlib import Path

import chromadb
from chromadb.config import Settings

logger = logging.getLogger(__name__)

_client: Optional[chromadb.PersistentClient] = None


def _get_client(chroma_path: str) -> chromadb.PersistentClient:
    global _client
    if _client is None:
        Path(chroma_path).mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=chroma_path,
            settings=Settings(anonymized_telemetry=False),
        )
    return _client


def _slug_to_collection(wiki_slug: str) -> str:
    sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", wiki_slug)
    return f"wiki_{sanitized}"


class ChromaStore:
    def __init__(self, chroma_path: str):
        self.chroma_path = chroma_path
        self.client = _get_client(chroma_path)

    def _collection(self, wiki_slug: str):
        name = _slug_to_collection(wiki_slug)
        return self.client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(
        self,
        wiki_slug: str,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ):
        """Upsert chunks with their embeddings into the wiki's collection."""
        col = self._collection(wiki_slug)
        if not chunks:
            return

        ids: List[str] = []
        docs: List[str] = []
        metas: List[Dict[str, Any]] = []

        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            chunk_id = (
                f"{wiki_slug}_{chunk['page_title']}_{chunk['chunk_index']}"
            )
            # Sanitize: keep only str/int/float/bool in metadata
            meta = {
                "wiki_id": str(chunk["wiki_id"]),
                "page_title": str(chunk["page_title"]),
                "section_title": str(chunk["section_title"]),
                "page_url": str(chunk["page_url"]),
                "chunk_index": int(chunk["chunk_index"]),
                "categories": ",".join(chunk.get("categories", [])),
                "token_count": int(chunk["token_count"]),
            }
            ids.append(chunk_id)
            docs.append(chunk["text"])
            metas.append(meta)

        col.upsert(ids=ids, documents=docs, embeddings=embeddings, metadatas=metas)
        logger.debug("Upserted %d chunks into collection %s", len(ids), wiki_slug)

    def query_dense(
        self,
        wiki_slug: str,
        query_embedding: List[float],
        top_k: int = 20,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Vector similarity search within a single wiki collection."""
        col = self._collection(wiki_slug)

        kwargs: Dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        try:
            results = col.query(**kwargs)
        except Exception as exc:
            logger.warning("Dense query error: %s", exc)
            return []

        hits: List[Dict[str, Any]] = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            categories_raw = meta.get("categories", "")
            hits.append(
                {
                    "text": doc,
                    "score": float(1 - dist),  # cosine similarity
                    "metadata": {
                        **meta,
                        "categories": categories_raw.split(",") if categories_raw else [],
                    },
                }
            )
        return hits

    def get_collection_stats(self, wiki_slug: str) -> Dict[str, Any]:
        col = self._collection(wiki_slug)
        count = col.count()
        return {"collection_name": _slug_to_collection(wiki_slug), "chunk_count": count}

    def list_collections(self) -> List[str]:
        return [c.name for c in self.client.list_collections()]

    def delete_collection(self, wiki_slug: str):
        name = _slug_to_collection(wiki_slug)
        try:
            self.client.delete_collection(name)
            logger.info("Deleted ChromaDB collection: %s", name)
        except Exception as exc:
            logger.warning("Could not delete collection %s: %s", name, exc)

    def get_all_documents(self, wiki_slug: str) -> List[Dict[str, Any]]:
        """Return all documents in a collection (for BM25 index rebuild)."""
        col = self._collection(wiki_slug)
        count = col.count()
        if count == 0:
            return []
        results = col.get(include=["documents", "metadatas"])
        docs = []
        for doc, meta in zip(results["documents"], results["metadatas"]):
            docs.append({"text": doc, "metadata": meta})
        return docs
