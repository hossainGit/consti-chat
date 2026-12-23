"""Per-IP rate limiting and a short-lived answer cache for /chat.

Both live in this process's memory: simple, and enough for one server.
With several server processes you would move them to a shared store (Redis).
"""

import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass

from cachetools import TTLCache


class RateLimiter:
    """At most ``limit`` requests per ``window_seconds`` for each key (an IP address).

    "Sliding window": we remember when each recent request happened and count
    the ones inside the last window, so there is no burst at minute boundaries.
    """

    def __init__(
        self, limit: int, window_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic
    ):
        self.limit = limit
        self.window = window_seconds
        self._clock = clock  # replaceable, so tests need not wait a minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> float:
        """Count one request. Returns 0 if allowed, else the seconds to wait."""
        now = self._clock()
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window:  # forget requests outside the window
            hits.popleft()
        if len(hits) >= self.limit:
            return self.window - (now - hits[0])
        hits.append(now)
        return 0.0


@dataclass
class CachedAnswer:
    answer: str
    sources: list[dict]


class AnswerCache:
    """Remembers answers to first questions (no chat history) for ``ttl_seconds``.

    Follow-up questions are never cached: "and who appoints them?" means
    something different in every conversation.
    """

    def __init__(self, ttl_seconds: float, maxsize: int = 500):
        self._cache: TTLCache[str, CachedAnswer] = TTLCache(maxsize=maxsize, ttl=ttl_seconds)

    @staticmethod
    def key(question: str) -> str:
        """Case and extra spaces do not matter: "Article 27?" == "article  27?"."""
        return " ".join(question.lower().split())

    def get(self, question: str) -> CachedAnswer | None:
        return self._cache.get(self.key(question))

    def put(self, question: str, answer: str, sources: list[dict]) -> None:
        self._cache[self.key(question)] = CachedAnswer(answer, sources)

    def clear(self) -> None:
        """Forget everything: called when documents are added or removed, since
        a saved answer may no longer match what the documents say."""
        self._cache.clear()
