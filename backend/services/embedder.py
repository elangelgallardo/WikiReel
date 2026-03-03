"""Singleton embedding service backed by sentence-transformers."""

import logging
from typing import List
import os

logger = logging.getLogger(__name__)

_model = None
_model_name: str = ""


def _get_model(model_name: str):
    global _model, _model_name
    if _model is None or _model_name != model_name:
        from sentence_transformers import SentenceTransformer
        logger.info("Loading embedding model: %s", model_name)
        _model = SentenceTransformer(model_name)
        _model_name = model_name
        logger.info("Embedding model loaded.")
    return _model


def embed_texts(texts: List[str], model_name: str) -> List[List[float]]:
    """Return embeddings as a list of float lists."""
    model = _get_model(model_name)
    embeddings = model.encode(
        texts,
        batch_size=64,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return embeddings.tolist()


def embed_query(query: str, model_name: str) -> List[float]:
    """Embed a single query string."""
    return embed_texts([query], model_name)[0]
