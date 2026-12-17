"""In-memory sliding-window rate limiter for auth and sensitive endpoints."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Request, status

from app.core.exceptions import AppError


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                raise AppError(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "RATE_LIMITED",
                    f"Too many requests. Try again in {window_seconds} seconds.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(scope: str, max_requests: int, window_seconds: int) -> Callable[[Request], None]:
    def _dep(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{scope}:{client_ip}", max_requests, window_seconds)

    return _dep
