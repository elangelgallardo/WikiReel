"""WikiReel RAG Ingestion Service — FastAPI entry point."""

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

# ── Settings ──────────────────────────────────────────────────────────────────

@dataclass
class Settings:
    CHROMA_PATH: str = os.getenv("CHROMA_PATH", "./data/chromadb")
    SQLITE_PATH: str = os.getenv("SQLITE_PATH", "./data/wikireel.db")
    BM25_PATH: str = os.getenv("BM25_PATH", "./data/bm25")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    RERANKER_MODEL: str = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
    MAX_CONCURRENT_REQUESTS: int = int(os.getenv("MAX_CONCURRENT_REQUESTS", "5"))
    RATE_LIMIT_DELAY: float = float(os.getenv("RATE_LIMIT_DELAY", "0.5"))


settings = Settings()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    from db.sqlite_manager import SQLiteManager
    from services.chroma_store import ChromaStore
    from services.bm25_store import BM25Store
    from services.search_service import SearchService

    db = SQLiteManager(settings.SQLITE_PATH)
    await db.init_db()

    chroma = ChromaStore(settings.CHROMA_PATH)
    bm25 = BM25Store(settings.BM25_PATH)
    search_service = SearchService(
        bm25_store=bm25,
        chroma_store=chroma,
        embedding_model=settings.EMBEDDING_MODEL,
        reranker_model=settings.RERANKER_MODEL,
    )

    app.state.db = db
    app.state.chroma = chroma
    app.state.bm25 = bm25
    app.state.search_service = search_service
    app.state.settings = settings

    logger.info("WikiReel RAG backend started.")
    yield
    logger.info("WikiReel RAG backend shutting down.")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="WikiReel RAG Ingestion Service",
    description="Scrape, chunk, embed, and search Fandom wikis for LLM context retrieval.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────

from routers.wikis import router as wikis_router
from routers.scraping import router as scraping_router
from routers.search import router as search_router

app.include_router(wikis_router)
app.include_router(scraping_router)
app.include_router(search_router)


@app.get("/", tags=["health"])
async def root():
    return {"service": "WikiReel RAG Ingestion Service", "status": "running", "version": "1.0.0"}


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok"}
