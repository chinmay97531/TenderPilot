import asyncio
import math
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from typing import Literal, Protocol
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings
from app.integrations.tenders.gem_http import retry_deadline
from app.retrieval.chunking import normalize


class EmbeddingError(Exception):
    def __init__(
        self, code: str, *, retryable: bool = False, not_before: datetime | None = None
    ) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.not_before = not_before


class Embeddings(Protocol):
    async def batch(self, values: list[str]) -> list[list[float]]: ...
    async def one(self, value: str) -> list[float]: ...


def validate(vectors: list[list[float]], count: int, dimensions: int) -> list[list[float]]:
    if len(vectors) != count or any(
        len(row) != dimensions
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or abs(value) > 1e6
            or not math.isfinite(value)
            for value in row
        )
        or not any(abs(value) >= 1e-20 for value in row)
        for row in vectors
    ):
        raise EmbeddingError("invalid_embeddings")
    return vectors


def layout(settings: Settings) -> str:
    return sha256(
        f"v1:{settings.rag_chunk_tokens}:{settings.rag_overlap_tokens}".encode()
    ).hexdigest()


def profile(settings: Settings) -> str:
    provider_id = settings.rag_embedding_url if settings.rag_provider == "openai" else "mock-v1"
    return sha256(
        f"{provider_id}:{settings.rag_model}:{settings.rag_dimensions}".encode()
    ).hexdigest()


class MockEmbeddings:
    """Deterministic lexical hash vectors for offline infrastructure tests."""

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions

    async def batch(self, values: list[str]) -> list[list[float]]:
        result = []
        for value in values:
            row = [0.0] * self.dimensions
            terms = re.findall(r"\w+", normalize(value).casefold()) or ["empty"]
            for term in terms:
                digest = sha256(term.encode()).digest()
                row[int.from_bytes(digest[:4]) % self.dimensions] += 1 if digest[4] % 2 else -1
            if not any(row):
                row[0] = 1.0
            result.append(row)
        return result

    async def one(self, value: str) -> list[float]:
        return (await self.batch([value]))[0]


class OpenAIEmbeddings:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        url = urlsplit(settings.rag_embedding_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or not settings.rag_embedding_key
            or not settings.rag_allow_external_private
        ):
            raise EmbeddingError("external_embedding_disabled")
        self.settings = settings
        self.transport = transport

    async def batch(self, values: list[str]) -> list[list[float]]:
        cfg = self.settings
        key = cfg.rag_embedding_key
        assert key is not None
        async with httpx.AsyncClient(
            timeout=cfg.rag_request_timeout, transport=self.transport, trust_env=False
        ) as client:
            for attempt in range(cfg.rag_request_retries + 1):
                delay = float(2**attempt)
                code = "embedding_transport"
                until = None
                try:
                    async with asyncio.timeout(cfg.rag_request_timeout):
                        response = await client.post(
                            cfg.rag_embedding_url,
                            headers={"Authorization": "Bearer " + key.get_secret_value()},
                            json={
                                "model": cfg.rag_model,
                                "input": values,
                                "dimensions": cfg.rag_dimensions,
                            },
                        )
                    if response.is_success:
                        data = response.json()["data"]
                        vectors = {entry["index"]: entry["embedding"] for entry in data}
                        if len(data) != len(values) or set(vectors) != set(range(len(values))):
                            raise EmbeddingError("invalid_embeddings")
                        return validate(
                            [vectors[index] for index in range(len(values))],
                            len(values),
                            cfg.rag_dimensions,
                        )
                    if response.status_code not in {408, 429} and response.status_code < 500:
                        raise EmbeddingError("embedding_rejected")
                    code = (
                        "embedding_rate_limit"
                        if response.status_code == 429
                        else "embedding_unavailable"
                    )
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            value = (
                                int(retry_after)
                                if re.fullmatch(r"[0-9]{1,9}", retry_after)
                                else parsedate_to_datetime(retry_after)
                            )
                            until = retry_deadline(value)
                        except (TypeError, ValueError, OverflowError):
                            pass
                        if until:
                            delay = max(delay, (until - datetime.now(UTC)).total_seconds())
                except (TimeoutError, httpx.TransportError):
                    pass
                except (ValueError, KeyError, TypeError, OverflowError):
                    raise EmbeddingError("invalid_embeddings") from None
                if attempt == cfg.rag_request_retries or delay > 30:
                    raise EmbeddingError(code, retryable=True, not_before=until)
                await asyncio.sleep(delay)
        raise AssertionError("unreachable")

    async def one(self, value: str) -> list[float]:
        return (await self.batch([value]))[0]


def embedding_provider(settings: Settings, purpose: Literal["worker", "search"]) -> Embeddings:
    if settings.rag_provider == "mock":
        return MockEmbeddings(settings.rag_dimensions)
    if purpose == "search" and not settings.rag_allow_external_queries:
        raise EmbeddingError("external_queries_disabled")
    return OpenAIEmbeddings(settings)
