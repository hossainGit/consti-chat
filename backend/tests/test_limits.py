"""Tests for the per-IP rate limiter and the answer cache."""

from app.limits import AnswerCache, RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_limiter_allows_limit_then_blocks_with_wait_time():
    clock = FakeClock()
    limiter = RateLimiter(limit=5, window_seconds=60, clock=clock)
    assert [limiter.check("1.2.3.4") for _ in range(5)] == [0.0] * 5
    clock.now += 10
    assert limiter.check("1.2.3.4") == 50.0  # the oldest request leaves the window in 50 s


def test_limiter_counts_each_ip_separately():
    limiter = RateLimiter(limit=1, window_seconds=60, clock=FakeClock())
    assert limiter.check("a") == 0.0
    assert limiter.check("b") == 0.0
    assert limiter.check("a") > 0


def test_limiter_window_slides():
    clock = FakeClock()
    limiter = RateLimiter(limit=2, window_seconds=60, clock=clock)
    limiter.check("ip")
    clock.now += 30
    limiter.check("ip")
    clock.now += 31  # the first request is now 61 s old
    assert limiter.check("ip") == 0.0
    assert limiter.check("ip") > 0


def test_cache_key_ignores_case_and_spacing():
    cache = AnswerCache(ttl_seconds=60)
    cache.put("What does Article 27 say?", "Equal before law [Art. 27]", [{"citation": "Art. 27"}])
    hit = cache.get("  what does   ARTICLE 27 say? ")
    assert hit is not None and hit.answer == "Equal before law [Art. 27]"
    assert cache.get("What does Article 28 say?") is None
