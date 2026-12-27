import asyncio
import time
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional, Tuple
from collections import OrderedDict

from app.config import settings


class TTLCache:
    """
    In-memory asynchronous-friendly TTL cache with capacity bounding
    and oldest-first (FIFO) eviction.
    """

    def __init__(self, ttl_seconds: Optional[int] = None, max_entries: Optional[int] = None):
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._cache: OrderedDict[str, Tuple[float, Any]] = OrderedDict()

    @property
    def ttl_seconds(self) -> int:
        if self._ttl_seconds is not None:
            return self._ttl_seconds
        return getattr(settings, "RECOMMENDATION_CACHE_TTL_SECONDS", 600)

    @property
    def max_entries(self) -> int:
        if self._max_entries is not None:
            return self._max_entries
        return getattr(settings, "RECOMMENDATION_CACHE_MAX_ENTRIES", 500)

    def get(self, key: str) -> Optional[Any]:
        if self.ttl_seconds <= 0:
            return None
        item = self._cache.get(key)
        if item is None:
            return None
        expires_at, value = item
        if time.monotonic() > expires_at:
            self._cache.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        if self.ttl_seconds <= 0 or self.max_entries <= 0:
            return
        # If key already exists, remove it first so it is inserted as newest
        self._cache.pop(key, None)
        while len(self._cache) >= self.max_entries:
            self._cache.popitem(last=False)
        self._cache[key] = (time.monotonic() + self.ttl_seconds, value)

    def clear(self) -> None:
        self._cache.clear()

    def __len__(self) -> int:
        return len(self._cache)


class SingleFlight:
    """
    Ensures that for a given key, only one asynchronous operation executes at a time.
    Subsequent concurrent callers wait for the active operation to complete.
    """

    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = {}
        self._ref_counts: Dict[str, int] = {}
        self._coordination_lock = asyncio.Lock()

    @asynccontextmanager
    async def acquire(self, key: str):
        async with self._coordination_lock:
            if key not in self._locks:
                self._locks[key] = asyncio.Lock()
                self._ref_counts[key] = 0
            self._ref_counts[key] += 1
            lock = self._locks[key]

        await lock.acquire()
        try:
            yield
        finally:
            lock.release()
            async with self._coordination_lock:
                self._ref_counts[key] -= 1
                if self._ref_counts[key] <= 0:
                    self._locks.pop(key, None)
                    self._ref_counts.pop(key, None)


# Module-level instances
recommendation_cache = TTLCache()
recommendation_single_flight = SingleFlight()
