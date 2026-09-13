"""
cache_service.py
----------------
Cache implementation supporting Redis for distributed production deployments
with automatic fallback to a thread-safe in-memory TTLCache.
"""

import os
import json
import threading
from time import time
from typing import Any, Optional, Callable

from backend.utils import get_logger

logger = get_logger(__name__)

try:
    import redis
    _REDIS_AVAILABLE = True
except ImportError:
    _REDIS_AVAILABLE = False


class CacheEntry:
    def __init__(self, value: Any, ttl: float):
        self.value = value
        self.created_at = time()
        self.ttl = ttl

    def is_expired(self) -> bool:
        return (time() - self.created_at) > self.ttl


class TTLCache:
    """Thread-safe in-memory cache with TTL."""

    def __init__(self):
        self._cache: dict[str, CacheEntry] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        """Get value from cache if it exists and hasn't expired."""
        with self._lock:
            if key not in self._cache:
                return None

            entry = self._cache[key]
            if entry.is_expired():
                del self._cache[key]
                return None

            return entry.value

    def purge_expired(self) -> int:
        """Remove all expired entries."""
        with self._lock:
            expired = [k for k, v in self._cache.items() if v.is_expired()]
            for k in expired:
                del self._cache[k]
            return len(expired)

    def set(self, key: str, value: Any, ttl: float = 300) -> None:
        """Set value in cache with TTL (default 5 minutes)."""
        with self._lock:
            self._cache[key] = CacheEntry(value, ttl)

    def clear(self, key: str) -> None:
        """Clear a specific cache entry."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]

    def clear_all(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()

    def get_or_compute(
        self,
        key: str,
        compute_fn: Callable[[], Any],
        ttl: float = 300
    ) -> Any:
        """Get from cache or compute and cache the value."""
        cached = self.get(key)
        if cached is not None:
            return cached

        value = compute_fn()
        self.set(key, value, ttl)
        return value


# Setup Redis client if configured
_redis_client = None
_redis_url = os.getenv("REDIS_URL", "").strip()

if _redis_url and _REDIS_AVAILABLE:
    try:
        _redis_client = redis.Redis.from_url(_redis_url, decode_responses=True)
        _redis_client.ping()
        logger.info(f"Redis cache initialized with {_redis_url}")
    except Exception as e:
        logger.warning(f"Could not connect to Redis at {_redis_url} ({e}). Using TTLCache.")
        _redis_client = None

# Global in-memory cache instance (primary or fallback)
_memory_cache = TTLCache()


def cache_get(key: str) -> Optional[Any]:
    """Get value from Redis if available, else in-memory cache."""
    if _redis_client is not None:
        try:
            val = _redis_client.get(key)
            if val is not None:
                try:
                    return json.loads(val)
                except Exception:
                    return val
        except Exception as e:
            logger.warning(f"Redis GET failed for key {key}: {e}")
    return _memory_cache.get(key)


def cache_set(key: str, value: Any, ttl: float = 300) -> None:
    """Set value in cache with TTL."""
    if _redis_client is not None:
        try:
            val_str = json.dumps(value) if not isinstance(value, str) else value
            _redis_client.setex(key, int(ttl), val_str)
            return
        except Exception as e:
            logger.warning(f"Redis SET failed for key {key}: {e}")
    _memory_cache.set(key, value, ttl)


def cache_get_or_compute(
    key: str,
    compute_fn: Callable[[], Any],
    ttl: float = 300
) -> Any:
    """Get from cache or compute and cache the value."""
    cached = cache_get(key)
    if cached is not None:
        return cached

    value = compute_fn()
    cache_set(key, value, ttl)
    return value


def cache_clear(key: str) -> None:
    """Clear a specific cache entry."""
    if _redis_client is not None:
        try:
            _redis_client.delete(key)
        except Exception:
            pass
    _memory_cache.clear(key)


def cache_clear_all() -> None:
    """Clear all cache entries."""
    if _redis_client is not None:
        try:
            _redis_client.flushdb()
        except Exception:
            pass
    _memory_cache.clear_all()

