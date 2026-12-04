import asyncio
import logging
from collections.abc import Awaitable, Callable
from socket import gaierror
from time import monotonic

from fastapi import APIRouter, Request, Response, status
from sqlalchemy.exc import DBAPIError

from app.core.cache import check_cache
from app.db.session import check_database
from app.schemas.health import Liveness, Readiness

router = APIRouter(tags=["operations"])
logger = logging.getLogger(__name__)


@router.get("/health")
async def liveness() -> Liveness:
    return Liveness()


async def dependency_ready(
    name: str, check: Callable[[], Awaitable[None]], deadline: float, request_id: str
) -> bool:
    started = monotonic()
    timeout = asyncio.timeout(deadline)
    try:
        async with timeout:
            await check()
    except Exception as exc:
        fields: dict[str, str | float | int | bool] = {
            "request_id": request_id,
            "dependency": name,
            "error_type": type(exc).__name__,
            "elapsed_ms": round((monotonic() - started) * 1000, 2),
            "timeout_seconds": deadline,
            "deadline_exceeded": timeout.expired(),
        }
        cause = exc
        for _ in range(8):
            if isinstance(cause, gaierror):
                fields["dns_error"] = True
                if isinstance(cause.errno, int):
                    fields["dns_errno"] = cause.errno
                break
            next_cause = (
                cause.orig
                if isinstance(cause, DBAPIError)
                else cause.__cause__ or cause.__context__
            )
            if not isinstance(next_cause, Exception) or next_cause is cause:
                break
            cause = next_cause
        if cause is not exc:
            fields["cause_type"] = type(cause).__name__
        logger.warning(
            "dependency.unavailable",
            extra={"event_fields": fields},
        )
        return False
    return True


@router.get(
    "/ready", responses={503: {"model": Readiness, "description": "Dependency unavailable"}}
)
async def readiness(request: Request, response: Response) -> Readiness:
    state = request.app.state
    timeout = state.settings.readiness_timeout
    request_id = request.state.request_id
    results = await asyncio.gather(
        dependency_ready("database", lambda: check_database(state.engine), timeout, request_id),
        dependency_ready("cache", lambda: check_cache(state.cache), timeout, request_id),
    )
    response.headers["Cache-Control"] = "no-store"
    if all(results):
        return Readiness(status="ready")

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(status="not_ready")
