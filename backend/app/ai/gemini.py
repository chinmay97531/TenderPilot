"""Shared, backend-only Gemini Developer API generation transport."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from httpx import AsyncBaseTransport, AsyncClient

from app.core.config import Settings

if TYPE_CHECKING:
    from pydantic_ai.models.google import GoogleModel


@asynccontextmanager
async def gemini_model(
    settings: Settings,
    name: str,
    request_timeout: float,
    *,
    transport: AsyncBaseTransport | None = None,
) -> AsyncIterator["GoogleModel"]:
    from pydantic_ai.models.google import GoogleModel
    from pydantic_ai.providers.google import GoogleProvider

    from app.ai.gemini_quota import GeminiQuotaTransport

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
