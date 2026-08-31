"""
embeddings.py

Sentence-transformer embeddings for the RAG store.

The model is loaded lazily. Importing this module used to load
~90MB of model weights as a side effect, which meant anything
that merely imported the RAG package -- including the FastAPI
app at startup -- paid that cost and crashed at import time if
the model wasn't cached locally.
"""

from __future__ import annotations

import threading

MODEL_NAME = "all-MiniLM-L6-v2"

# all-MiniLM-L6-v2 produces 384-dimensional vectors. VectorStore
# is created with this value so the two can't drift apart.
EMBEDDING_DIMENSION = 384

_model = None
_model_lock = threading.Lock()


def get_model():
    """Load (once) and return the sentence-transformer model."""

    global _model

    if _model is not None:
        return _model

    with _model_lock:

        if _model is None:

            from sentence_transformers import SentenceTransformer

            print(f"[RAG] Loading embedding model: {MODEL_NAME}")

            _model = SentenceTransformer(MODEL_NAME)

        return _model


def create_embedding(text: str):
    """
    Convert one piece of text into a normalised embedding.
    """

    return get_model().encode(
        text,
        normalize_embeddings=True,
    )


def create_embeddings(texts: list[str], batch_size: int = 32):
    """
    Embed many texts in one batched call.

    Encoding a whole document's chunks together is several times
    faster than calling create_embedding() per chunk, because the
    model runs one batched forward pass instead of N.
    """

    if not texts:
        return []

    return get_model().encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
