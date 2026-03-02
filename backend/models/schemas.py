from pydantic import BaseModel, HttpUrl, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class WikiStatus(str, Enum):
    NOT_SCRAPED = "not_scraped"
    SCRAPING = "scraping"
    READY = "ready"
    FAILED = "failed"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"


# ── Wiki schemas ─────────────────────────────────────────────────────────────

class WikiCreate(BaseModel):
    name: str
    base_url: str

    @field_validator("base_url")
    @classmethod
    def validate_fandom_url(cls, v: str) -> str:
        v = v.strip().rstrip("/") + "/"
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return v


class WikiResponse(BaseModel):
    id: str
    name: str
    base_url: str
    slug: str
    status: WikiStatus
    chunk_count: int
    page_count: int
    created_at: str
    updated_at: str


# ── Scraping schemas ──────────────────────────────────────────────────────────

class ScrapeJobResponse(BaseModel):
    id: str
    wiki_id: str
    wiki_name: str
    status: JobStatus
    total_pages: int
    scraped_pages: int
    failed_pages: int
    started_at: Optional[str]
    completed_at: Optional[str]
    error_message: Optional[str]


class ScrapeProgress(BaseModel):
    total: int
    scraped: int
    failed: int
    current_page: str
    status: str


# ── Search schemas ────────────────────────────────────────────────────────────

class SearchFilters(BaseModel):
    categories: Optional[List[str]] = None


class SearchRequest(BaseModel):
    query: str
    wiki_id: str
    top_k: int = 5
    filters: Optional[SearchFilters] = None


class SearchResultItem(BaseModel):
    text: str
    score: float
    retrieval_source: str  # "bm25", "dense", or "hybrid"
    metadata: Dict[str, Any]


class SearchResponse(BaseModel):
    query: str
    wiki_id: str
    results: List[SearchResultItem]
    total_found: int


# ── Stats schemas ─────────────────────────────────────────────────────────────

class WikiStats(BaseModel):
    wiki_id: str
    wiki_name: str
    total_chunks: int
    total_pages: int
    avg_chunk_size: float
    top_categories: List[Dict[str, Any]]
    collection_size_mb: float
    last_scraped: Optional[str]


# ── Chunk document (internal) ─────────────────────────────────────────────────

class ChunkDocument(BaseModel):
    text: str
    wiki_id: str
    page_title: str
    section_title: str
    page_url: str
    chunk_index: int
    categories: List[str]
    token_count: int
