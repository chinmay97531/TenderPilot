import asyncio
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.exceptions import HTTPException

from app.api.v1.endpoints import development, health
from app.api.v1.router import api_router
from app.core.cache import create_cache
from app.core.config import Settings
from app.core.errors import handle_http_exception, handle_validation_error
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import create_database_engine
from app.demo.config import DemoSettings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()
    demo = DemoSettings.from_env()
    settings.validate_process("api", isolated_demo=demo is not None)
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as resources:
            engine = create_database_engine(settings)
            resources.push_async_callback(engine.dispose)
            cache = create_cache(settings)
            resources.push_async_callback(cache.aclose)
            app.state.engine = engine
            app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
            app.state.cache = cache
            yield

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        openapi_url=None if demo else "/openapi.json",
    )
    app.state.settings = settings
    app.state.assistant_slots = asyncio.Semaphore(settings.assistant_concurrency)
    app.state.embedding_slots = asyncio.Semaphore(settings.rag_query_concurrency)
    app.add_exception_handler(HTTPException, handle_http_exception)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    if demo:
        from app.demo.api import mount_demo

        app.include_router(health.router, prefix=settings.api_v1_prefix, include_in_schema=False)
        mount_demo(app, demo, api_prefix=settings.api_v1_prefix)
    else:
        app.include_router(api_router, prefix=settings.api_v1_prefix)
        if settings.dev_catalog_enabled:
            app.include_router(development.router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
