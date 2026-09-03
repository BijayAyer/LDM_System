"""
Simple in-memory cache with TTL support.
For production with shared state, use Redis instead.
"""

from time import time
from typing import Any, Optional, Callable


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

    def get(self, key: str) -> Optional[Any]:
        """Get value from cache if it exists and hasn't expired."""
        if key not in self._cache:
            return None

        entry = self._cache[key]
        if entry.is_expired():
            del self._cache[key]
            return None

        return entry.value

    def set(self, key: str, value: Any, ttl: float = 300) -> None:
        """Set value in cache with TTL (default 5 minutes)."""
        self._cache[key] = CacheEntry(value, ttl)

    def clear(self, key: str) -> None:
        """Clear a specific cache entry."""
        if key in self._cache:
            del self._cache[key]

    def clear_all(self) -> None:
        """Clear all cache entries."""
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


# Global cache instance
_cache = TTLCache()


def cache_get(key: str) -> Optional[Any]:
    """Get value from global cache."""
    return _cache.get(key)


def cache_set(key: str, value: Any, ttl: float = 300) -> None:
    """Set value in global cache with TTL."""
    _cache.set(key, value, ttl)


def cache_get_or_compute(
    key: str,
    compute_fn: Callable[[], Any],
    ttl: float = 300
) -> Any:
    """Get from cache or compute and cache the value."""
    return _cache.get_or_compute(key, compute_fn, ttl)


def cache_clear(key: str) -> None:
    """Clear a specific cache entry."""
    _cache.clear(key)


def cache_clear_all() -> None:
    """Clear all cache entries."""
    _cache.clear_all()
