"""SQLite manager for wiki metadata and scraping job tracking."""

import aiosqlite
import asyncio
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

from models.schemas import WikiStatus, JobStatus


class SQLiteManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    async def init_db(self):
        """Create tables if they don't exist."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS wikis (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    base_url TEXT NOT NULL UNIQUE,
                    slug TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL DEFAULT 'not_scraped',
                    chunk_count INTEGER DEFAULT 0,
                    page_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS scrape_jobs (
                    id TEXT PRIMARY KEY,
                    wiki_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    total_pages INTEGER DEFAULT 0,
                    scraped_pages INTEGER DEFAULT 0,
                    failed_pages INTEGER DEFAULT 0,
                    started_at TEXT,
                    completed_at TEXT,
                    error_message TEXT,
                    FOREIGN KEY (wiki_id) REFERENCES wikis(id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS scraped_pages (
                    id TEXT PRIMARY KEY,
                    wiki_id TEXT NOT NULL,
                    page_title TEXT NOT NULL,
                    page_url TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    scraped_at TEXT,
                    UNIQUE(wiki_id, page_url)
                )
            """)
            await db.commit()

    # ── Wiki operations ──────────────────────────────────────────────────────

    async def create_wiki(self, name: str, base_url: str, slug: str) -> Dict[str, Any]:
        wiki_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT INTO wikis (id, name, base_url, slug, status, chunk_count, page_count, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?)""",
                (wiki_id, name, base_url, slug, WikiStatus.NOT_SCRAPED, now, now),
            )
            await db.commit()
        return await self.get_wiki(wiki_id)

    async def get_wiki(self, wiki_id: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM wikis WHERE id = ?", (wiki_id,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_wiki_by_slug(self, slug: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM wikis WHERE slug = ?", (slug,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def list_wikis(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM wikis ORDER BY created_at DESC") as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    async def update_wiki_status(self, wiki_id: str, status: WikiStatus):
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE wikis SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, wiki_id),
            )
            await db.commit()

    async def update_wiki_counts(self, wiki_id: str, chunk_count: int, page_count: int):
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE wikis SET chunk_count = ?, page_count = ?, updated_at = ? WHERE id = ?",
                (chunk_count, page_count, now, wiki_id),
            )
            await db.commit()

    async def delete_wiki(self, wiki_id: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM scraped_pages WHERE wiki_id = ?", (wiki_id,))
            await db.execute("DELETE FROM scrape_jobs WHERE wiki_id = ?", (wiki_id,))
            await db.execute("DELETE FROM wikis WHERE id = ?", (wiki_id,))
            await db.commit()

    # ── Scrape job operations ────────────────────────────────────────────────

    async def create_job(self, wiki_id: str) -> Dict[str, Any]:
        job_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT INTO scrape_jobs (id, wiki_id, status, total_pages, scraped_pages,
                   failed_pages, started_at) VALUES (?, ?, ?, 0, 0, 0, ?)""",
                (job_id, wiki_id, JobStatus.RUNNING, now),
            )
            await db.commit()
        return await self.get_job(job_id)

    async def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM scrape_jobs WHERE id = ?", (job_id,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_active_job(self, wiki_id: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM scrape_jobs WHERE wiki_id = ? AND status = 'running' ORDER BY started_at DESC LIMIT 1",
                (wiki_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def list_jobs(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT j.*, w.name as wiki_name FROM scrape_jobs j
                   JOIN wikis w ON j.wiki_id = w.id
                   ORDER BY j.started_at DESC"""
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    async def update_job_progress(
        self,
        job_id: str,
        total_pages: int,
        scraped_pages: int,
        failed_pages: int,
    ):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """UPDATE scrape_jobs SET total_pages = ?, scraped_pages = ?, failed_pages = ?
                   WHERE id = ?""",
                (total_pages, scraped_pages, failed_pages, job_id),
            )
            await db.commit()

    async def complete_job(self, job_id: str, status: JobStatus, error: Optional[str] = None):
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE scrape_jobs SET status = ?, completed_at = ?, error_message = ? WHERE id = ?",
                (status, now, error, job_id),
            )
            await db.commit()

    # ── Scraped pages tracking ────────────────────────────────────────────────

    async def mark_page_scraped(self, wiki_id: str, page_title: str, page_url: str):
        now = datetime.utcnow().isoformat()
        page_id = str(uuid.uuid4())
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT INTO scraped_pages (id, wiki_id, page_title, page_url, status, scraped_at)
                   VALUES (?, ?, ?, ?, 'completed', ?)
                   ON CONFLICT(wiki_id, page_url) DO UPDATE SET status='completed', scraped_at=?""",
                (page_id, wiki_id, page_title, page_url, now, now),
            )
            await db.commit()

    async def get_scraped_urls(self, wiki_id: str) -> set:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT page_url FROM scraped_pages WHERE wiki_id = ? AND status = 'completed'",
                (wiki_id,),
            ) as cursor:
                rows = await cursor.fetchall()
                return {r[0] for r in rows}

    async def clear_scraped_pages(self, wiki_id: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM scraped_pages WHERE wiki_id = ?", (wiki_id,))
            await db.commit()
