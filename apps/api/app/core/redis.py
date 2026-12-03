"""Redis client management for sessions, caching, and rate limiting."""

from functools import lru_cache

from redis import Redis

from app.core.config import get_settings


@lru_cache
def get_redis_client() -> Redis:
    """Return shared Redis client with decoded UTF-8 strings."""
    settings = get_settings()
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=0.15,
        socket_timeout=0.5,
    )
