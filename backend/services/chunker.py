"""Hierarchical section-aware chunker with sliding-window token overlap."""

import re
from typing import List, Dict, Any


# Simple whitespace tokenizer (good enough for token counting without loading a tokenizer)
def _count_tokens(text: str) -> int:
    return len(text.split())


def _split_into_token_windows(
    text: str,
    window_size: int = 400,
    overlap: int = 80,
    min_tokens: int = 50,
) -> List[str]:
    """
    Slide a window over `text` (split by words/tokens) and return overlapping chunks.
    """
    words = text.split()
    if len(words) < min_tokens:
        return []

    chunks: List[str] = []
    start = 0
    while start < len(words):
        end = min(start + window_size, len(words))
        chunk_words = words[start:end]
        if len(chunk_words) >= min_tokens:
            chunks.append(" ".join(chunk_words))
        if end == len(words):
            break
        start += window_size - overlap

    return chunks


class WikiChunker:
    def __init__(
        self,
        window_size: int = 400,
        overlap: int = 80,
        min_tokens: int = 50,
    ):
        self.window_size = window_size
        self.overlap = overlap
        self.min_tokens = min_tokens

    def chunk_page(
        self,
        wiki_id: str,
        page_title: str,
        page_url: str,
        sections: List[Dict[str, str]],
        categories: List[str],
    ) -> List[Dict[str, Any]]:
        """
        Convert a scraped page's sections into a flat list of chunk documents.

        Each chunk carries: text, wiki_id, page_title, section_title,
        page_url, chunk_index, categories, token_count.
        """
        chunks: List[Dict[str, Any]] = []
        global_index = 0

        for section in sections:
            heading = section.get("heading", "Introduction") or "Introduction"
            text = section.get("text", "").strip()

            if not text:
                continue

            token_windows = _split_into_token_windows(
                text,
                window_size=self.window_size,
                overlap=self.overlap,
                min_tokens=self.min_tokens,
            )

            # If the section is short (fits in one window but passes min), keep it whole
            if not token_windows and _count_tokens(text) >= self.min_tokens:
                token_windows = [text]

            for window_text in token_windows:
                chunks.append(
                    {
                        "text": window_text,
                        "wiki_id": wiki_id,
                        "page_title": page_title,
                        "section_title": heading,
                        "page_url": page_url,
                        "chunk_index": global_index,
                        "categories": categories,
                        "token_count": _count_tokens(window_text),
                    }
                )
                global_index += 1

        return chunks
