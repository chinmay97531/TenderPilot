"""Apply a shared Gemini request budget and pause on upstream quota errors."""

from collections.abc import Awaitable
from hashlib import sha256
from time import time
from typing import cast

from httpx import AsyncBaseTransport, AsyncHTTPTransport, Request, Response, TransportError
from pydantic import SecretStr
from redis.exceptions import RedisError

from app.core.cache import create_cache
from app.core.config import Settings

RESERVE = """
if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
local count = redis.call('INCR', KEYS[2])
if count == 1 then redis.call('EXPIRE', KEYS[2], 70) end
if count > tonumber(ARGV[1]) then return 1 end
return 2
"""


def quota_key_prefix(key: SecretStr) -> str:
    fingerprint = sha256(key.get_secret_value().encode()).hexdigest()[:20]
    return "tenderpilot:gemini:{" + fingerprint + "}"


class GeminiQuotaTransport(AsyncBaseTransport):
    def __init__(self, settings: Settings) -> None:
        key = settings.gemini_api_key
        assert key is not None
        self.prefix = quota_key_prefix(key)
        self.settings = settings
        self.cache = create_cache(settings)
        self.network = AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, request: Request) -> Response:
        if request.url.host != "generativelanguage.googleapis.com" or request.url.scheme != "https":
            raise TransportError("Gemini request host refused")
        pause = self.prefix + ":quota"
        now = int(time())
        try:
            decision = await cast(
                Awaitable[int],
                self.cache.eval(
                    RESERVE,
                    2,
                    pause,
                    f"{self.prefix}:minute:{now // 60}",
                    self.settings.gemini_requests_per_minute,
                ),
            )
        except RedisError:
            raise TransportError("Gemini request budget unavailable") from None
        if decision != 2:
            headers = {}
            if decision == 1:
                headers = {"Retry-After": str(60 - now % 60), "X-TenderPilot-Limit": "minute"}
            return Response(
                429,
                headers=headers,
                json={
                    "error": {
                        "code": 429,
                        "status": "RESOURCE_EXHAUSTED",
                        "message": "Gemini request budget paused",
                    }
                },
            )
        response = await self.network.handle_async_request(request)
        if response.status_code == 429:
            try:
                await self.cache.set(pause, "1", ex=self.settings.gemini_quota_pause_seconds)
            except RedisError:
                await response.aclose()
                raise TransportError("Gemini request budget unavailable") from None
        return response

    async def aclose(self) -> None:
        await self.network.aclose()
        await self.cache.aclose()
