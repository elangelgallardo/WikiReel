"""Wiki management endpoints."""

import re
import logging
from typing import List
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Depends
from fastapi import Request

from models.schemas import WikiCreate, WikiResponse, WikiStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/wikis", tags=["wikis"])


def _make_slug(base_url: str) -> str:
    """Derive a short slug from a Fandom base URL."""
    parsed = urlparse(base_url)
    # e.g. leagueoflegends.fandom.com → leagueoflegends
    host = parsed.netloc.lower()
    slug = re.sub(r"\.fandom\.com$|\.wikia\.com$|\.wiki$", "", host)
    slug = re.sub(r"[^a-z0-9]", "_", slug)
    slug = slug.strip("_") or re.sub(r"[^a-z0-9_]", "_", host)
    return slug[:64]


@router.post("", response_model=WikiResponse, status_code=201)
async def create_wiki(payload: WikiCreate, request: Request):
    db = request.app.state.db
    chroma = request.app.state.chroma

    slug = _make_slug(payload.base_url)

    # Check for duplicate slug
    existing = await db.get_wiki_by_slug(slug)
    if existing:
        raise HTTPException(status_code=409, detail=f"Wiki with slug '{slug}' already exists.")

    wiki = await db.create_wiki(payload.name, payload.base_url, slug)
    return _to_response(wiki)


@router.get("", response_model=List[WikiResponse])
async def list_wikis(request: Request):
    db = request.app.state.db
    wikis = await db.list_wikis()
    return [_to_response(w) for w in wikis]


@router.delete("/{wiki_id}", status_code=204)
async def delete_wiki(wiki_id: str, request: Request):
    db = request.app.state.db
    chroma = request.app.state.chroma
    bm25 = request.app.state.bm25

    wiki = await db.get_wiki(wiki_id)
    if not wiki:
        raise HTTPException(status_code=404, detail="Wiki not found.")

    # Remove ChromaDB collection
    chroma.delete_collection(wiki["slug"])
    # Remove BM25 index
    bm25.delete_index(wiki["slug"])
    # Remove from SQLite
    await db.delete_wiki(wiki_id)
    return None


def _to_response(wiki: dict) -> WikiResponse:
    return WikiResponse(
        id=wiki["id"],
        name=wiki["name"],
        base_url=wiki["base_url"],
        slug=wiki["slug"],
        status=WikiStatus(wiki["status"]),
        chunk_count=wiki["chunk_count"],
        page_count=wiki["page_count"],
        created_at=wiki["created_at"],
        updated_at=wiki["updated_at"],
    )
