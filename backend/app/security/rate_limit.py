import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        if max_requests <= 0 or window_seconds <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please retry later.",
                    headers={"Retry-After": str(window_seconds)},
                )
            dq.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    """
    Resolve client IP from the TCP peer by default so clients cannot bypass
    rate limits by spoofing X-Forwarded-For headers.
    """
    if os.getenv("CODEDNA_TRUST_PROXY", "").strip().lower() in {"1", "true", "yes"}:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request, bucket: str, default_limit: int = 120) -> None:
    if os.getenv("CODEDNA_RATE_LIMIT_ENABLED", "true").strip().lower() in {"0", "false", "no"}:
        return
    raw_global = os.getenv("CODEDNA_RATE_LIMIT_REQUESTS")
    if raw_global is not None and raw_global.strip():
        global_limit = int(raw_global)
        # Never allow a global override to loosen tighter authentication bucket limits
        limit = min(global_limit, default_limit) if bucket.startswith("auth_") else global_limit
    else:
        limit = default_limit
    window = int(os.getenv("CODEDNA_RATE_LIMIT_WINDOW_SECONDS", "60"))
    client_ip = get_client_ip(request)
    rate_limiter.check(f"{bucket}:{client_ip}", max_requests=limit, window_seconds=window)
