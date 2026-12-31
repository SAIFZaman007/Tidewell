"""Sliding-window rate limiter kept in memory."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    """Per process. Use Redis if you run more than one API instance."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, seconds: int) -> None:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and hits[0] <= now - seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests. Please try again shortly.")
        hits.append(now)


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    """The Next.js proxy forwards the caller's address. It can be spoofed if the API
    is exposed directly, so the daily chat limit does not depend on it."""
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "?")
