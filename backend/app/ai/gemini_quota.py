"""Apply a shared Gemini request budget and pause on upstream quota errors."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from math import ceil
from time import time
from typing import Any, cast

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

_RETRY_DELAY = re.compile(r"^([0-9]+(?:\.[0-9]+)?)s$")
_RETRY_IN = re.compile(
    r"retry in\s+(?:(\d+)h)?(?:(\d+)m)?([0-9]+(?:\.[0-9]+)?)s",
    re.IGNORECASE,
)


# Operator pause stays until resume; TTL is a safety net if the key is never cleared.
OPERATOR_EMBED_PAUSE_SECONDS = 30 * 24 * 60 * 60


def quota_key_prefix(key: SecretStr) -> str:
    fingerprint = sha256(key.get_secret_value().encode()).hexdigest()[:20]
    return "tenderpilot:gemini:{" + fingerprint + "}"


def operator_embed_pause_key(key: SecretStr) -> str:
    return quota_key_prefix(key) + ":operator_embed_pause"


async def operator_embed_paused(cache: Any, key: SecretStr) -> bool:
    return bool(await cache.exists(operator_embed_pause_key(key)))


async def set_operator_embed_pause(
    cache: Any, key: SecretStr, *, ttl: int = OPERATOR_EMBED_PAUSE_SECONDS
) -> None:
    await cache.set(
        operator_embed_pause_key(key),
        "1",
        ex=max(60, min(ttl, OPERATOR_EMBED_PAUSE_SECONDS)),
    )


async def clear_operator_embed_pause(cache: Any, key: SecretStr) -> bool:
    return bool(await cache.delete(operator_embed_pause_key(key)))


def parse_gemini_retry_seconds(payload: Mapping[str, Any] | None, fallback: int) -> int:
    """Extract Google's retry window from a Gemini 429 body when present."""
    if not payload:
        return max(60, min(fallback, 86400))
    error = payload.get("error")
    if not isinstance(error, Mapping):
        return max(60, min(fallback, 86400))
    details = error.get("details")
    if isinstance(details, list):
        for item in details:
            if not isinstance(item, Mapping):
                continue
            type_name = str(item.get("@type", ""))
            if not type_name.endswith("RetryInfo"):
                continue
            raw = str(item.get("retryDelay", "")).strip()
            matched = _RETRY_DELAY.match(raw)
            if matched:
                return max(60, min(86400, ceil(float(matched.group(1)))))
    message = str(error.get("message", ""))
    matched = _RETRY_IN.search(message)
    if matched:
        hours = int(matched.group(1) or 0)
        minutes = int(matched.group(2) or 0)
        seconds = float(matched.group(3) or 0)
        return max(60, min(86400, ceil(hours * 3600 + minutes * 60 + seconds)))
    return max(60, min(fallback, 86400))


def retry_seconds(header: str, payload: Mapping[str, Any] | None, fallback: int) -> int:
    """Honor the longer provider signal. Use the configured pause only without a hint."""
    delay = fallback
    if header:
        try:
            if header.isdecimal():
                delay = int(header)
            else:
                until = parsedate_to_datetime(header).astimezone(UTC)
                delay = ceil((until - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            pass
        else:
            return max(min(delay, 86400), parse_gemini_retry_seconds(payload, 60))
    return parse_gemini_retry_seconds(payload, fallback)


async def embedding_block(settings: Settings) -> str | None:
    """Avoid claiming work during a known pause. The transport still reserves atomically."""
    key = settings.gemini_api_key
    if settings.rag_provider != "gemini" or key is None:
        return None
    prefix = quota_key_prefix(key)
    cache = create_cache(settings)
    try:
        operator, quota, used = await cache.mget(
            [
                operator_embed_pause_key(key),
                prefix + ":quota",
                f"{prefix}:minute:{int(time()) // 60}",
            ]
        )
        if operator:
            return "operator_paused"
        if quota or int(used or 0) >= settings.gemini_requests_per_minute:
            return "embedding_rate_limit"
    except (RedisError, ValueError):
        return "embedding_budget_unavailable"
    finally:
        await cache.aclose()
    return None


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
        key = self.settings.gemini_api_key
        assert key is not None
        try:
            if await operator_embed_paused(self.cache, key):
                return Response(
                    429,
                    headers={"X-TenderPilot-Limit": "operator"},
                    json={
                        "error": {
                            "code": 429,
                            "status": "RESOURCE_EXHAUSTED",
                            "message": "Gemini embeddings paused by operator",
                        }
                    },
                )
        except RedisError:
            raise TransportError("Gemini request budget unavailable") from None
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
            else:
                try:
                    ttl = int(await self.cache.ttl(pause) or 0)
                except RedisError:
                    ttl = 0
                if ttl > 0:
                    headers = {"Retry-After": str(ttl), "X-TenderPilot-Limit": "quota"}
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
            delay = self.settings.gemini_quota_pause_seconds
            # Async transport responses are streamed; copy bytes before rebuilding.
            try:
                body = await response.aread()
            except Exception:  # noqa: BLE001 - keep pause behavior if body is unreadable
                await response.aclose()
                body = b""
            payload: Mapping[str, Any] | None
            try:
                loaded = json.loads(body.decode()) if body else None
                payload = loaded if isinstance(loaded, Mapping) else None
            except Exception:  # noqa: BLE001 - keep pause behavior if body is unreadable
                payload = None
            delay = retry_seconds(response.headers.get("Retry-After", ""), payload, delay)
            try:
                # Overlapping workers must never shorten an existing provider pause.
                await cast(
                    Awaitable[int],
                    self.cache.eval(
                        "if redis.call('TTL',KEYS[1]) < tonumber(ARGV[1]) then "
                        "redis.call('SET',KEYS[1],'1','EX',ARGV[1]) end "
                        "return redis.call('TTL',KEYS[1])",
                        1,
                        pause,
                        delay,
                    ),
                )
            except RedisError:
                await response.aclose()
                raise TransportError("Gemini request budget unavailable") from None
            # Rebuild without upstream Content-Encoding: raw body may already be decoded
            # or still compressed; re-wrapping gzip bytes makes httpx raise DecodingError.
            return Response(
                429,
                headers={"Retry-After": str(delay)},
                json=payload
                or {
                    "error": {
                        "code": 429,
                        "status": "RESOURCE_EXHAUSTED",
                        "message": "Gemini request budget paused",
                    }
                },
                request=request,
            )
        return response

    async def aclose(self) -> None:
        await self.network.aclose()
        await self.cache.aclose()
