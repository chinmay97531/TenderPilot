from fastapi import APIRouter

from app.api.v1.endpoints import (
    alerts,
    assistant,
    assistant_sources,
    auth,
    avatars,
    catalog_preparation,
    eligibility,
    google,
    health,
    ingestion_ops,
    profile,
    tenders,
    workspace,
)

api_router = APIRouter()
api_router.include_router(health.router)

api_router.include_router(tenders.router)

api_router.include_router(auth.router)
api_router.include_router(avatars.router)
api_router.include_router(google.router)
api_router.include_router(google.avatar_router)
api_router.include_router(assistant.catalog_router)
api_router.include_router(assistant_sources.router)
api_router.include_router(profile.router)

api_router.include_router(eligibility.router)

api_router.include_router(workspace.router)
api_router.include_router(alerts.router)

api_router.include_router(catalog_preparation.router)
api_router.include_router(ingestion_ops.router)
api_router.include_router(ingestion_ops.admin_router)
