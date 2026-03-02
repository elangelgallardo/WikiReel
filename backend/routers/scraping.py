"""Scraping job endpoints and WebSocket live progress stream."""

import asyncio
import json
import logging
from typing import Dict, Any

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from models.schemas import ScrapeJobResponse, JobStatus, WikiStatus
from services.scraper import FandomScraper
from services.chunker import WikiChunker
from services import embedder

logger = logging.getLogger(__name__)

router = APIRouter(tags=["scraping"])

# Active scrapers: wiki_id → FandomScraper
_active_scrapers: Dict[str, FandomScraper] = {}
# Active WebSocket connections: wiki_id → list of websockets
_ws_subscribers: Dict[str, list] = {}


async def _broadcast(wiki_id: str, message: Dict[str, Any]):
    dead = []
    for ws in _ws_subscribers.get(wiki_id, []):
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        try:
            _ws_subscribers[wiki_id].remove(ws)
        except ValueError:
            pass


# ── REST endpoints ────────────────────────────────────────────────────────────

@router.post("/api/scrape/{wiki_id}/start", response_model=ScrapeJobResponse)
async def start_scrape(wiki_id: str, request: Request):
    db = request.app.state.db
    chroma = request.app.state.chroma
    bm25 = request.app.state.bm25
    settings = request.app.state.settings

    wiki = await db.get_wiki(wiki_id)
    if not wiki:
        raise HTTPException(status_code=404, detail="Wiki not found.")

    if wiki_id in _active_scrapers:
        raise HTTPException(status_code=409, detail="Scraping job already running for this wiki.")

    job = await db.create_job(wiki_id)
    await db.update_wiki_status(wiki_id, WikiStatus.SCRAPING)

    # Load already-scraped URLs for resume support
    already_scraped = await db.get_scraped_urls(wiki_id)

    scraper = FandomScraper(
        wiki_id=wiki_id,
        base_url=wiki["base_url"],
        max_concurrent=settings.MAX_CONCURRENT_REQUESTS,
        rate_limit_delay=settings.RATE_LIMIT_DELAY,
        already_scraped=already_scraped,
    )
    _active_scrapers[wiki_id] = scraper
    chunker = WikiChunker()

    async def on_progress(progress: Dict[str, Any]):
        await db.update_job_progress(
            job["id"],
            progress["total"],
            progress["scraped"],
            progress["failed"],
        )
        await _broadcast(wiki_id, {"type": "progress", **progress})

    async def on_page_scraped(page_data: Dict[str, Any]):
        # Chunk the page
        chunks = chunker.chunk_page(
            wiki_id=wiki_id,
            page_title=page_data["title"],
            page_url=page_data["url"],
            sections=page_data["sections"],
            categories=page_data["categories"],
        )
        if not chunks:
            return

        # Embed all chunks for this page
        texts = [c["text"] for c in chunks]
        try:
            embeddings = embedder.embed_texts(texts, settings.EMBEDDING_MODEL)
        except Exception as exc:
            logger.warning("Embedding failed for page %s: %s", page_data["title"], exc)
            return

        # Store in ChromaDB
        chroma.add_chunks(wiki["slug"], chunks, embeddings)

        # Track in SQLite
        await db.mark_page_scraped(wiki_id, page_data["title"], page_data["url"])

        await _broadcast(
            wiki_id,
            {
                "type": "page",
                "title": page_data["title"],
                "chunks": len(chunks),
                "url": page_data["url"],
            },
        )

    async def _run_job():
        try:
            result = await scraper.run(
                on_progress=on_progress,
                on_page_scraped=on_page_scraped,
            )
            final_status = (
                JobStatus.STOPPED if result["status"] == "stopped" else JobStatus.COMPLETED
            )
            await db.complete_job(job["id"], final_status)

            # Rebuild BM25 index
            all_docs = chroma.get_all_documents(wiki["slug"])
            if all_docs:
                bm25.build_index(wiki["slug"], all_docs)

            # Update wiki status + counts
            stats = chroma.get_collection_stats(wiki["slug"])
            page_count = len(await db.get_scraped_urls(wiki_id))
            await db.update_wiki_counts(wiki_id, stats["chunk_count"], page_count)
            await db.update_wiki_status(wiki_id, WikiStatus.READY)

            await _broadcast(
                wiki_id,
                {
                    "type": "completed",
                    "status": final_status,
                    "total": result["total"],
                    "scraped": result["scraped"],
                    "failed": result["failed"],
                },
            )
        except Exception as exc:
            logger.exception("Scraping job failed for wiki %s", wiki_id)
            await db.complete_job(job["id"], JobStatus.FAILED, str(exc))
            await db.update_wiki_status(wiki_id, WikiStatus.FAILED)
            await _broadcast(wiki_id, {"type": "error", "message": str(exc)})
        finally:
            _active_scrapers.pop(wiki_id, None)

    asyncio.create_task(_run_job())

    return _job_to_response(job, wiki["name"])


@router.post("/api/scrape/{wiki_id}/stop", response_model=ScrapeJobResponse)
async def stop_scrape(wiki_id: str, request: Request):
    db = request.app.state.db

    wiki = await db.get_wiki(wiki_id)
    if not wiki:
        raise HTTPException(status_code=404, detail="Wiki not found.")

    scraper = _active_scrapers.get(wiki_id)
    if not scraper:
        raise HTTPException(status_code=409, detail="No active scraping job for this wiki.")

    scraper.stop()

    job = await db.get_active_job(wiki_id)
    if job:
        return _job_to_response(job, wiki["name"])

    raise HTTPException(status_code=404, detail="Active job not found.")


@router.get("/api/scrape/{wiki_id}/status", response_model=ScrapeJobResponse)
async def get_scrape_status(wiki_id: str, request: Request):
    db = request.app.state.db
    wiki = await db.get_wiki(wiki_id)
    if not wiki:
        raise HTTPException(status_code=404, detail="Wiki not found.")

    job = await db.get_active_job(wiki_id)
    if not job:
        # Return last completed job
        jobs = await db.list_jobs()
        wiki_jobs = [j for j in jobs if j["wiki_id"] == wiki_id]
        if not wiki_jobs:
            raise HTTPException(status_code=404, detail="No jobs found for this wiki.")
        job = wiki_jobs[0]

    return _job_to_response(job, wiki["name"])


@router.get("/api/scrape/jobs", response_model=list)
async def list_jobs(request: Request):
    db = request.app.state.db
    jobs = await db.list_jobs()
    return [
        {
            "id": j["id"],
            "wiki_id": j["wiki_id"],
            "wiki_name": j.get("wiki_name", ""),
            "status": j["status"],
            "total_pages": j["total_pages"],
            "scraped_pages": j["scraped_pages"],
            "failed_pages": j["failed_pages"],
            "started_at": j["started_at"],
            "completed_at": j["completed_at"],
            "error_message": j.get("error_message"),
        }
        for j in jobs
    ]


# ── WebSocket endpoint ────────────────────────────────────────────────────────

@router.websocket("/ws/scrape/{wiki_id}")
async def ws_scrape_progress(websocket: WebSocket, wiki_id: str):
    await websocket.accept()
    if wiki_id not in _ws_subscribers:
        _ws_subscribers[wiki_id] = []
    _ws_subscribers[wiki_id].append(websocket)

    try:
        # Keep connection alive; client can send pings
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        try:
            _ws_subscribers[wiki_id].remove(websocket)
        except (ValueError, KeyError):
            pass


# ── Helpers ───────────────────────────────────────────────────────────────────

def _job_to_response(job: dict, wiki_name: str) -> ScrapeJobResponse:
    return ScrapeJobResponse(
        id=job["id"],
        wiki_id=job["wiki_id"],
        wiki_name=wiki_name,
        status=JobStatus(job["status"]),
        total_pages=job["total_pages"],
        scraped_pages=job["scraped_pages"],
        failed_pages=job["failed_pages"],
        started_at=job.get("started_at"),
        completed_at=job.get("completed_at"),
        error_message=job.get("error_message"),
    )
