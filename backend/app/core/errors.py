from http import HTTPStatus

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


def error_response(
    request: Request,
    status_code: int,
    message: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {"message": message, "request_id": request.state.request_id},
        },
        headers=headers,
    )


async def handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "Request failed"
    return error_response(
        request, exc.status_code, message, dict(exc.headers) if exc.headers else None
    )


async def handle_validation_error(request: Request, _exc: Exception) -> JSONResponse:
    return error_response(request, 422, "Request validation failed")
