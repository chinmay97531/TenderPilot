import asyncio
import logging
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response, status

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
    try:
        async with asyncio.timeout(deadline):
            await check()
    except Exception as exc:
        logger.warning(
            "dependency.unavailable",
            extra={
                "event_fields": {
                    "request_id": request_id,
                    "dependency": name,
                    "error_type": type(exc).__name__,
                }
            },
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
