"""Async in-memory TTL cache with per-key request coalescing."""

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple


@dataclass
class CacheEntry:
    """Cached value with expiration and UTC timestamp."""

    value: Any
    expires_at: float
    stored_at: datetime


class CacheService:
    """In-memory TTL cache with per-key locks to prevent duplicate upstream requests."""

    def __init__(self) -> None:
        self._store: Dict[str, CacheEntry] = {}
        self._locks: Dict[str, asyncio.Lock] = {}
        self._hits: int = 0
        self._misses: int = 0

    def _get_lock(self, key: str) -> asyncio.Lock:
        if key not in self._locks:
            self._locks[key] = asyncio.Lock()
        return self._locks[key]

    def get(self, key: str) -> Optional[CacheEntry]:
        """Return non-expired cache entry or None."""
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            self._store.pop(key, None)
            return None
        return entry

    def set(self, key: str, value: Any, ttl_seconds: int) -> CacheEntry:
        """Store value in cache with TTL in seconds."""
        now_mono = time.monotonic()
        entry = CacheEntry(
            value=value,
            expires_at=now_mono + max(1, ttl_seconds),
            stored_at=datetime.now(timezone.utc),
        )
        self._store[key] = entry
        return entry

    async def get_or_set(
        self,
        key: str,
        ttl_seconds: int,
        fetcher: Callable[[], Awaitable[Any]],
    ) -> Tuple[Any, datetime, bool]:
        """
        Retrieve cached value or compute via fetcher under a per-key lock.

        Returns:
            (value, last_updated_utc, is_cached)
        """
        entry = self.get(key)
        if entry is not None:
            self._hits += 1
            return entry.value, entry.stored_at, True

        lock = self._get_lock(key)
        async with lock:
            # Double-check after acquiring lock
            entry = self.get(key)
            if entry is not None:
                self._hits += 1
                return entry.value, entry.stored_at, True

            self._misses += 1
            value = await fetcher()
            entry = self.set(key, value, ttl_seconds)
            return entry.value, entry.stored_at, False

    def delete(self, key: str) -> None:
        """Remove a key from cache."""
        self._store.pop(key, None)

    def clear(self) -> None:
        """Clear all cached entries."""
        self._store.clear()

    def stats(self) -> Dict[str, int]:
        """Return cache statistics."""
        now_mono = time.monotonic()
        active = sum(1 for entry in self._store.values() if entry.expires_at > now_mono)
        return {
            "active_entries": active,
            "hits": self._hits,
            "misses": self._misses,
        }


cache_service = CacheService()
