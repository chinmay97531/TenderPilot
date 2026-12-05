from collections.abc import Awaitable
from typing import cast

from redis.asyncio import ConnectionPool, Redis

from app.core.config import Settings


def create_cache(settings: Settings) -> Redis:
    url = settings.redis_url.get_secret_value()
    tls = (
        {"ssl_cert_reqs": "required", "ssl_check_hostname": True}
        if url.startswith("rediss://")
        else {}
    )
    pool = ConnectionPool.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=settings.cache_connect_timeout,
        socket_timeout=settings.cache_socket_timeout or settings.cache_connect_timeout,
        max_connections=settings.cache_max_connections,
        **tls,
    )
    return Redis.from_pool(pool)


async def check_cache(cache: Redis) -> None:
    if not await cast(Awaitable[bool], cache.ping()):
        raise ConnectionError("Cache did not acknowledge PING")


async def cache_set(cache: Redis, settings: Settings, key: str, value: str) -> None:
    await cache.set(key, value, ex=settings.cache_default_ttl)
