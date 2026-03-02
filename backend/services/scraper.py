"""Fandom/MediaWiki async scraper with real-time WebSocket progress streaming."""

import asyncio
import re
import logging
from typing import Optional, Callable, Awaitable, List, Dict, Any, Set
from urllib.parse import urljoin, urlparse, quote

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class FandomScraper:
    def __init__(
        self,
        wiki_id: str,
        base_url: str,
        max_concurrent: int = 5,
        rate_limit_delay: float = 0.5,
        already_scraped: Optional[Set[str]] = None,
    ):
        self.wiki_id = wiki_id
        self.base_url = base_url.rstrip("/")
        self.max_concurrent = max_concurrent
        self.rate_limit_delay = rate_limit_delay
        self.already_scraped: Set[str] = already_scraped or set()

        # Parse host for API URL construction
        parsed = urlparse(self.base_url)
        self.api_url = f"{parsed.scheme}://{parsed.netloc}/api.php"

        self._stop_flag = False
        self._semaphore: Optional[asyncio.Semaphore] = None

    def stop(self):
        self._stop_flag = True

    async def discover_pages(self) -> List[Dict[str, str]]:
        """Discover all pages via MediaWiki API with pagination."""
        pages: List[Dict[str, str]] = []
        apcontinue: Optional[str] = None

        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            while True:
                params: Dict[str, Any] = {
                    "action": "query",
                    "list": "allpages",
                    "aplimit": 500,
                    "format": "json",
                    "apnamespace": 0,
                }
                if apcontinue:
                    params["apcontinue"] = apcontinue

                try:
                    resp = await client.get(self.api_url, params=params)
                    resp.raise_for_status()
                    data = resp.json()
                except Exception as exc:
                    logger.warning("API discovery error: %s", exc)
                    break

                batch = data.get("query", {}).get("allpages", [])
                for p in batch:
                    title = p["title"]
                    url = f"{self.base_url}/wiki/{quote(title.replace(' ', '_'), safe='/:@!$&\'()*+,;=')}"
                    pages.append({"title": title, "url": url})

                cont = data.get("continue", {})
                apcontinue = cont.get("apcontinue")
                if not apcontinue:
                    break

                await asyncio.sleep(self.rate_limit_delay)

        logger.info("Discovered %d pages for wiki %s", len(pages), self.wiki_id)
        return pages

    async def scrape_page(
        self, client: httpx.AsyncClient, title: str, url: str
    ) -> Optional[Dict[str, Any]]:
        """Scrape a single wiki page and extract structured content."""
        try:
            await asyncio.sleep(self.rate_limit_delay)
            resp = await client.get(url)
            resp.raise_for_status()
        except Exception as exc:
            logger.warning("Failed to scrape %s: %s", url, exc)
            return None

        soup = BeautifulSoup(resp.text, "lxml")

        # Remove noise elements
        for selector in [
            ".navbox", ".infobox", ".toc", ".mw-editsection",
            ".wikia-ad", ".noprint", ".mw-jump-link", ".printfooter",
            "script", "style", "#mw-navigation", "#mw-head",
            ".WikiaArticleFooter", ".page-header__actions",
        ]:
            for el in soup.select(selector):
                el.decompose()

        content_div = (
            soup.find("div", class_="mw-parser-output")
            or soup.find("div", id="mw-content-text")
            or soup.find("div", class_="page-content")
        )
        if not content_div:
            return None

        # Extract sections with their headings
        sections: List[Dict[str, str]] = []
        current_heading = "Introduction"
        current_text_parts: List[str] = []

        for element in content_div.children:
            if not hasattr(element, "name"):
                continue
            tag = element.name
            if tag in ("h2", "h3"):
                if current_text_parts:
                    text = " ".join(current_text_parts).strip()
                    if text:
                        sections.append({"heading": current_heading, "text": text})
                current_heading = element.get_text(" ", strip=True)
                current_text_parts = []
            elif tag in ("p", "ul", "ol", "dl", "table"):
                text = element.get_text(" ", strip=True)
                if text:
                    current_text_parts.append(text)

        if current_text_parts:
            text = " ".join(current_text_parts).strip()
            if text:
                sections.append({"heading": current_heading, "text": text})

        # Extract categories
        categories: List[str] = []
        for cat_link in soup.select(".page-header__categories a, .catlinks a, [data-tracking='category'] a"):
            cat_text = cat_link.get_text(strip=True)
            if cat_text and cat_text.lower() not in ("categories", "category"):
                categories.append(cat_text)

        # Extract internal links
        internal_links: List[str] = []
        parsed_base = urlparse(self.base_url)
        for link in content_div.find_all("a", href=True):
            href = link["href"]
            full = urljoin(self.base_url, href)
            if urlparse(full).netloc == parsed_base.netloc and "/wiki/" in full:
                internal_links.append(full)

        full_text = " ".join(s["text"] for s in sections)

        return {
            "title": title,
            "url": url,
            "full_text": full_text,
            "sections": sections,
            "categories": list(set(categories)),
            "internal_links": list(set(internal_links[:50])),
        }

    async def run(
        self,
        on_progress: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
        on_page_scraped: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
    ):
        """
        Run the full scrape pipeline.

        Yields page data to `on_page_scraped` callback.
        Sends progress updates to `on_progress` callback.
        """
        self._stop_flag = False
        self._semaphore = asyncio.Semaphore(self.max_concurrent)

        pages = await self.discover_pages()
        # Filter already-scraped URLs for resume support
        pending = [p for p in pages if p["url"] not in self.already_scraped]

        total = len(pages)
        scraped = len(self.already_scraped)
        failed = 0

        async def _emit_progress(current_page: str, status: str = "running"):
            if on_progress:
                await on_progress(
                    {
                        "total": total,
                        "scraped": scraped,
                        "failed": failed,
                        "current_page": current_page,
                        "status": status,
                    }
                )

        await _emit_progress("Starting scrape…")

        async with httpx.AsyncClient(
            timeout=30,
            follow_redirects=True,
            headers={"User-Agent": "WikiReel-RAG-Bot/1.0"},
        ) as client:
            tasks = []

            async def _scrape_with_semaphore(page: Dict[str, str]):
                nonlocal scraped, failed
                if self._stop_flag:
                    return
                async with self._semaphore:
                    if self._stop_flag:
                        return
                    result = await self.scrape_page(client, page["title"], page["url"])
                    if result:
                        scraped += 1
                        if on_page_scraped:
                            await on_page_scraped(result)
                        await _emit_progress(page["title"])
                    else:
                        failed += 1
                        await _emit_progress(page["title"])

            for page in pending:
                if self._stop_flag:
                    break
                task = asyncio.create_task(_scrape_with_semaphore(page))
                tasks.append(task)

            await asyncio.gather(*tasks, return_exceptions=True)

        final_status = "stopped" if self._stop_flag else "completed"
        await _emit_progress("Done", status=final_status)
        return {"total": total, "scraped": scraped, "failed": failed, "status": final_status}
