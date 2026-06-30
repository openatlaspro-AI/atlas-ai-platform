"""Gateway security primitives: API-key auth, token-bucket rate limit, RBAC."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class TokenBucket:
    """Simple per-key token bucket. Refills `rate` tokens per minute."""

    rate_per_min: int
    capacity: int
    tokens: float = field(default=0.0)
    last: float = field(default_factory=time.monotonic)

    def __post_init__(self) -> None:
        self.tokens = float(self.capacity)

    def allow(self) -> bool:
        now = time.monotonic()
        elapsed = now - self.last
        self.last = now
        self.tokens = min(self.capacity, self.tokens + elapsed * (self.rate_per_min / 60.0))
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False


class RateLimiter:
    def __init__(self, rate_per_min: int):
        self._rate = rate_per_min
        self._buckets: dict[str, TokenBucket] = {}

    def allow(self, key: str) -> bool:
        bucket = self._buckets.get(key)
        if bucket is None:
            bucket = TokenBucket(rate_per_min=self._rate, capacity=self._rate)
            self._buckets[key] = bucket
        return bucket.allow()


def rbac_allows(scopes: list[str], path: str) -> bool:
    """True if the path matches any allowed scope prefix for the role."""
    return any(path.startswith(scope) for scope in scopes)
