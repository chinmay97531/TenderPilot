"""Shared, backend-only Gemini Developer API generation transport."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx import AsyncBaseTransport, AsyncClient
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.ai.gemini_quota import GeminiQuotaTransport
from app.core.config import Settings


@asynccontextmanager
async def gemini_model(
    settings: Settings,
    name: str,
    request_timeout: float,
    *,
    transport: AsyncBaseTransport | None = None,
) -> AsyncIterator[GoogleModel]:
    key = settings.gemini_api_key
    if not key:
        raise ValueError("Gemini credentials unavailable")
    # Agent usage limits govern retries. The provider must not multiply requests.
    async with AsyncClient(
        timeout=request_timeout,
        trust_env=False,
        follow_redirects=False,
        transport=transport if transport is not None else GeminiQuotaTransport(settings),
    ) as client:
        yield GoogleModel(
            name, provider=GoogleProvider(api_key=key.get_secret_value(), http_client=client)
        )
