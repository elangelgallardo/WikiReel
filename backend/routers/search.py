"""Hybrid search and stats endpoints."""

import logging
import os
from typing import List

from fastapi import APIRouter, HTTPException, Request

from models.schemas import SearchRequest, SearchResponse, SearchResultItem, WikiStats

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["search"])


@router.post("/search", response_model=SearchResponse)
async def hybrid_search(payload: SearchRequest, request: Request):
    db = request.app.state.db
    search_svc = request.app.state.search_service

    wiki = await db.get_wiki(payload.wiki_id)
    if not wiki:
        raise HTTPException(status_code=404, detail="Wiki not found.")

    category_filter = None
    if payload.filters and payload.filters.categories:
        category_filter = payload.filters.categories

    results = search_svc.search(
        query=payload.query,
        wiki_slug=wiki["slug"],
        wiki_id=payload.wiki_id,
        top_k=payload.top_k,
        category_filter=category_filter,
    )

    items = [
        SearchResultItem(
            text=r["text"],
            score=r["score"],
            retrieval_source=r["retrieval_source"],
            metadata=r["metadata"],
        )
        for r in results
    ]

    return SearchResponse(
        query=payload.query,
        wiki_id=payload.wiki_id,
        results=items,
        total_found=len(items),
    )


@router.get("/stats/{wiki_id}", response_model=WikiStats)
async def get_stats(wiki_id: str, request: Request):
    db = request.app.state.db
    chroma = request.app.state.chroma
    settings = request.app.state.settings

    wiki = await db.get_wiki(wiki_id)
    if not wiki:
        raise HTTPException(status_code=404, detail="Wiki not found.")

    # ChromaDB stats
    col_stats = chroma.get_collection_stats(wiki["slug"])
    total_chunks = col_stats["chunk_count"]

    # Page count from SQLite
    scraped_urls = await db.get_scraped_urls(wiki_id)
    total_pages = len(scraped_urls)

    # Sample documents for avg chunk size + top categories
    all_docs = chroma.get_all_documents(wiki["slug"])

    avg_chunk_size = 0.0
    category_counts: dict = {}

    if all_docs:
        token_counts = []
        for doc in all_docs:
            text = doc.get("text", "")
            token_counts.append(len(text.split()))
            meta = doc.get("metadata", {})
            cats_raw = meta.get("categories", "")
            cats = cats_raw.split(",") if isinstance(cats_raw, str) else cats_raw
            for cat in cats:
                cat = cat.strip()
                if cat:
                    category_counts[cat] = category_counts.get(cat, 0) + 1

        avg_chunk_size = sum(token_counts) / len(token_counts) if token_counts else 0.0

    top_categories = [
        {"category": cat, "count": cnt}
        for cat, cnt in sorted(category_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    ]

    # Estimate collection size on disk
    chroma_path = settings.CHROMA_PATH
    collection_size_mb = _estimate_dir_size_mb(chroma_path)

    # Last scraped timestamp from SQLite jobs
    jobs = await db.list_jobs()
    wiki_jobs = [j for j in jobs if j["wiki_id"] == wiki_id and j.get("completed_at")]
    last_scraped = wiki_jobs[0]["completed_at"] if wiki_jobs else None

    return WikiStats(
        wiki_id=wiki_id,
        wiki_name=wiki["name"],
        total_chunks=total_chunks,
        total_pages=total_pages,
        avg_chunk_size=round(avg_chunk_size, 1),
        top_categories=top_categories,
        collection_size_mb=round(collection_size_mb, 2),
        last_scraped=last_scraped,
    )


def _estimate_dir_size_mb(path: str) -> float:
    total = 0
    try:
        for dirpath, _, filenames in os.walk(path):
            for fn in filenames:
                fp = os.path.join(dirpath, fn)
                try:
                    total += os.path.getsize(fp)
                except OSError:
                    pass
    except Exception:
        pass
    return total / (1024 * 1024)
