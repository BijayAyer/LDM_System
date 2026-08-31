"""
backend/utils/__init__.py
"""

from backend.utils.logging_config import get_logger, setup_logging
from backend.utils.config import (
    EXCLUDED_DIRECTORIES,
    EXCLUDED_FILES,
    RAG_CHUNK_SIZE,
    RAG_CHUNK_OVERLAP,
    RAG_DEFAULT_TOP_K,
    RAG_MAX_TOP_K,
    WATCHER_DEFAULT_DEBOUNCE_SECONDS,
    MAX_PAGE_SIZE,
    DEFAULT_PAGE_SIZE,
    MAX_FILE_SIZE,
    SUPPORTED_EXTENSIONS,
    RATE_LIMIT_PER_MINUTE,
    MAX_PATH_LENGTH,
)

__all__ = [
    "get_logger",
    "setup_logging",
    "EXCLUDED_DIRECTORIES",
    "EXCLUDED_FILES",
    "RAG_CHUNK_SIZE",
    "RAG_CHUNK_OVERLAP",
    "RAG_DEFAULT_TOP_K",
    "RAG_MAX_TOP_K",
    "WATCHER_DEFAULT_DEBOUNCE_SECONDS",
    "MAX_PAGE_SIZE",
    "DEFAULT_PAGE_SIZE",
    "MAX_FILE_SIZE",
    "SUPPORTED_EXTENSIONS",
    "RATE_LIMIT_PER_MINUTE",
    "MAX_PATH_LENGTH",
]
