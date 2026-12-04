import logging
import re
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response

logger = logging.getLogger(__name__)
REQUEST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get("x-request-id", "")
        request_id = incoming if REQUEST_ID.fullmatch(incoming) else uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = perf_counter()
        status = None

        async def send_response(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                response_headers = MutableHeaders(scope=message)
                response_headers["x-request-id"] = request_id
                if scope["state"].get("private_response"):
                    response_headers["cache-control"] = "private, no-store"
            await send(message)

        try:
            await self.app(scope, receive, send_response)
        except Exception as exc:
            logger.error(
                "request.failed",
                extra={
                    "event_fields": {"request_id": request_id, "error_type": type(exc).__name__}
                },
            )
            if status is not None:
                raise
            response = error_response(Request(scope), 500, "Internal Server Error")
            await response(scope, receive, send_response)
        finally:
            route = scope.get("route")
            logger.info(
                "request.completed",
                extra={
                    "event_fields": {
                        "request_id": request_id,
                        "method": scope["method"],
                        "route": getattr(route, "path", None),
                        "status_code": status,
                        "duration_ms": round((perf_counter() - started) * 1000, 2),
                    }
                },
            )
