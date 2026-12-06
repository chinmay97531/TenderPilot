import re
from os import environ
from typing import Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, SecretStr, field_validator

from app.core.config import Settings

HOST = re.compile(
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?::[1-9][0-9]{0,4})?",
    re.ASCII,
)


class DemoSettings(BaseModel):
    """Deliberately ignore .env files; only explicitly injected process values enable demo."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True, extra="forbid")

    host: str
    api_token: SecretStr

    @field_validator("host")
    @classmethod
    def valid_host(cls, value: str) -> str:
        if not HOST.fullmatch(value) or len(value) > 259:
            raise ValueError("DEMO_HOST must be an exact lowercase host, optionally with a port")
        # urlsplit enforces the allowable port range.
        _ = urlsplit(f"https://{value}").port
        if value.endswith(":443"):
            raise ValueError("Omit the default HTTPS port from DEMO_HOST")
        return value

    @field_validator("api_token")
    @classmethod
    def valid_token(cls, value: SecretStr) -> SecretStr:
        if not re.fullmatch(r"[a-f0-9]{64}", value.get_secret_value()):
            raise ValueError("DEMO_API_TOKEN must be 32 random bytes encoded as lowercase hex")
        return value

    @classmethod
    def from_env(cls) -> Self | None:
        enabled = environ.get("DEMO_ENABLED", "")
        if enabled in {"", "0"}:
            return None
        if enabled != "1":
            raise ValueError("DEMO_ENABLED must be 0 or 1")
        return cls(
            host=environ.get("DEMO_HOST", ""),
            api_token=SecretStr(environ.get("DEMO_API_TOKEN", "")),
        )

    def validate_app(self, settings: Settings) -> None:
        if (
            settings.app_env != "production"
            or settings.cors_origins != [f"https://{self.host}"]
            or settings.dev_catalog_enabled
            or settings.dev_catalog_token
            or settings.auth_dev_outbox
            or not settings.auth_signing_key
            or settings.auth_signing_key == self.api_token
            or settings.ai_enabled
            or settings.ai_allow_external
            or settings.ai_allow_private_documents
            or settings.requirement_allow_external
            or not settings.rag_enabled
            or settings.rag_provider != "mock"
            or settings.rag_allow_external_private
            or settings.rag_allow_external_queries
            or not settings.assistant_enabled
            or settings.assistant_provider != "mock"
            or settings.assistant_allow_external_private
            or settings.storage_backend != "local"
            or settings.aws_s3_bucket
            or settings.fetch_data
            or settings.gem_live_authorized
            or settings.gem_snapshot_path
            or settings.gem_sync_interval_seconds
            or any(
                (
                    settings.gemini_api_key,
                    settings.google_client_id,
                    settings.google_client_secret,
                    settings.ai_api_key,
                    settings.rag_embedding_key,
                    settings.assistant_api_key,
                )
            )
        ):
            raise ValueError(
                "The isolated demo requires production cookies, its exact HTTPS origin, "
                "local storage, and credential-free mock providers only"
            )
