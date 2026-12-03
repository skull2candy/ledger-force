"""Redis-backed fixed-window rate limiting dependency."""

import time

from fastapi import Depends, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.redis import get_redis_client

_REDIS_RETRY_AFTER_MONOTONIC = 0.0
_REDIS_UNAVAILABLE_BACKOFF_SECONDS = 15.0


class RateLimiter:
    """Callable FastAPI dependency enforcing per-IP/route request limits."""

    def __init__(self, bucket: str, max_requests: int, window_seconds: int = 60) -> None:
        self.bucket = bucket
        self.max_requests = max_requests
        self.window_seconds = window_seconds

    def __call__(
        self,
        request: Request,
        redis_client: Redis = Depends(get_redis_client),
        settings: Settings = Depends(get_settings),
    ) -> None:
        global _REDIS_RETRY_AFTER_MONOTONIC
        if settings.environment == "test":
            return

        now_mono = time.monotonic()
        if now_mono < _REDIS_RETRY_AFTER_MONOTONIC:
            return

        client_ip = request.client.host if request.client else "unknown"
        key = f"rl:{self.bucket}:{client_ip}"
        try:
            pipeline = redis_client.pipeline()
            pipeline.incr(key)
            pipeline.expire(key, self.window_seconds, nx=True)
            count, _ = pipeline.execute()
            if int(count) > self.max_requests:
                raise AppError(
                    code="RATE_LIMIT_EXCEEDED",
                    message="Too many requests. Please try again shortly.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
        except RedisError:
            # Fail open with brief cooldown so offline Redis in dev doesn't stall every auth request.
            _REDIS_RETRY_AFTER_MONOTONIC = now_mono + _REDIS_UNAVAILABLE_BACKOFF_SECONDS
            return


def auth_rate_limiter() -> RateLimiter:
    """Rate limiter tuned for authentication endpoints."""
    settings = get_settings()
    return RateLimiter(bucket="auth", max_requests=settings.rate_limit_auth_per_minute)
