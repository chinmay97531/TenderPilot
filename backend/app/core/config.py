import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Literal, Self
from urllib.parse import parse_qs, urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

SslMode = Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
Process = Literal["api", "worker", "migration"]
IngestionExecutionMode = Literal["celery", "serverless"]
GEMINI_GENERATION_MODEL = "gemini-3.5-flash-lite"
GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"

LOOPBACK = {"localhost", "127.0.0.1", "::1"}
SIGNING_KEY = re.compile(r"(?:[0-9a-f]{2}){32,64}")
CRON_SECRET = re.compile(r"[0-9a-f]{64,}")


def _check_database(
    secret: SecretStr | None, mode: SslMode | None, name: str, *, demo: bool
) -> None:
    if secret is None:
        raise ValueError(f"{name} is required")
    try:
        url = make_url(secret.get_secret_value())
    except (ArgumentError, ValueError):
        raise ValueError(f"{name} must be a PostgreSQL connection URL") from None
    if url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"} or not url.host:
        raise ValueError(f"{name} must be a PostgreSQL connection URL with a host")
    if demo and url.host != "demo-postgres":
        raise ValueError(f"{name} must point to the isolated demo-postgres service")
    if (
        not demo
        and url.host not in LOOPBACK
        and (mode or url.query.get("sslmode")) != "verify-full"
    ):
        raise ValueError(f"{name} requires verify-full TLS for a hosted connection")


def _check_redis(secret: SecretStr, name: str, *, demo: bool) -> None:
    try:
        url = urlsplit(secret.get_secret_value())
        _ = url.port
    except ValueError:
        raise ValueError(f"{name} must be a Redis connection URL") from None
    if url.scheme not in {"redis", "rediss"} or not url.hostname:
        raise ValueError(f"{name} must be a Redis connection URL with a host")
    options = parse_qs(url.query)
    if demo and url.hostname != "demo-valkey":
        raise ValueError(f"{name} must point to the isolated demo-valkey service")
    if not demo and url.hostname not in LOOPBACK and (url.scheme != "rediss" or not url.password):
        raise ValueError(f"{name} requires authenticated TLS for a hosted connection")
    # redis-py accepts the lowercase spelling. Celery also accepts the SSL constant name.
    certificate_values = {"required"} if name == "REDIS_URL" else {"required", "CERT_REQUIRED"}
    if url.scheme == "rediss" and any(
        option not in certificate_values for option in options.get("ssl_cert_reqs", [])
    ):
        raise ValueError(f"{name} must verify the TLS certificate (use ssl_cert_reqs=required)")
    if url.scheme == "rediss" and any(
        option.lower() not in {"true", "1", "yes", "on"}
        for option in options.get("ssl_check_hostname", [])
    ):
        raise ValueError(f"{name} must verify the TLS certificate and hostname")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
        populate_by_name=True,
    )

    app_env: Literal["development", "testing", "production"] = "development"
    app_name: str = "TenderPilot"
    api_v1_prefix: str = "/api/v1"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    database_ssl_mode: SslMode | None = None
    database_ssl_root_cert: str | None = None
    # Optional credential overrides used by local Compose to handle reserved URL characters.
    db_user: str | None = None
    db_password: SecretStr | None = None
    db_pool_size: int = Field(5, ge=1)
    db_max_overflow: int = Field(10, ge=0)
    db_pool_timeout: float = Field(5, gt=0)
    db_connect_timeout: float = Field(
        5,
        gt=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices("DATABASE_CONNECT_TIMEOUT_SECONDS", "DB_CONNECT_TIMEOUT"),
    )
    db_query_timeout: float = Field(
        10, gt=0, allow_inf_nan=False, validation_alias="DATABASE_QUERY_TIMEOUT_SECONDS"
    )
    db_pool_recycle: int = Field(1800, ge=1)
    database_pool_mode: Literal["queue", "null"] = "queue"

    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    cache_connect_timeout: float = Field(
        3,
        gt=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices("REDIS_CONNECT_TIMEOUT_SECONDS", "CACHE_CONNECT_TIMEOUT"),
    )
    cache_socket_timeout: float | None = Field(
        None,
        gt=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices("REDIS_SOCKET_TIMEOUT_SECONDS", "CACHE_CONNECT_TIMEOUT"),
    )
    cache_max_connections: int = Field(20, ge=1)
    cache_default_ttl: int = Field(300, ge=1)
    readiness_timeout: float = Field(
        3,
        gt=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices("READINESS_TIMEOUT_SECONDS", "READINESS_TIMEOUT"),
    )

    celery_broker_url: SecretStr = SecretStr("redis://localhost:6379/1")
    celery_result_backend: SecretStr = SecretStr("redis://localhost:6379/2")
    celery_queue: str = Field("tenderpilot.default", min_length=1)
    celery_worker_concurrency: int = Field(2, ge=1)
    celery_task_soft_time_limit: int = Field(25, ge=1)
    celery_task_time_limit: int = Field(30, ge=2)
    celery_task_max_retries: int = Field(3, ge=0)
    celery_task_retry_delay: int = Field(5, ge=1)

    auth_signing_key: SecretStr | None = None
    auth_dev_outbox: bool = False
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    auth_access_seconds: int = Field(900, ge=60, le=1800)
    auth_session_days: int = Field(30, ge=1, le=90)

    dev_catalog_enabled: bool = False
    dev_catalog_token: SecretStr | None = None

    fetch_data: bool = False
    gem_live_authorized: bool = False
    gem_verify_auction_pdfs: bool = False
    gem_snapshot_path: Path | None = None
    gem_connect_timeout_seconds: int = Field(15, ge=1, le=30)
    gem_sync_interval_seconds: int = Field(0, ge=0)
    gem_max_documents_per_batch: int = Field(1000, ge=1, le=1000)
    gem_max_batch_bytes: int = Field(200 * 1024 * 1024, gt=0)
    gem_approved_documents_per_batch: int = Field(0, ge=0)
    gem_approved_requests_per_day: int = Field(0, ge=0)
    gem_approved_request_delay_seconds: float = Field(0, ge=0, le=120, allow_inf_nan=False)

    @property
    def gem_budget_ready(self) -> bool:
        return bool(
            self.gem_approved_documents_per_batch
            and self.gem_approved_requests_per_day
            and self.gem_approved_request_delay_seconds
        )

    @property
    def gem_document_limit(self) -> int:
        return min(self.gem_max_documents_per_batch, self.gem_approved_documents_per_batch)

    gem_document_interval_seconds: int = Field(60, ge=30, le=3600)
    gem_document_batch_size: int = Field(2, ge=1, le=5)
    gem_document_request_delay_seconds: float = Field(5, ge=2, le=120)
    gem_document_recheck_seconds: int = Field(3600, ge=300, le=86400)
    document_extraction_interval_seconds: int = Field(15, ge=5, le=3600)
    document_index_interval_seconds: int = Field(20, ge=5, le=3600)

    ingestion_execution_mode: IngestionExecutionMode = "celery"
    cron_secret: SecretStr | None = None
    serverless_ingestion_document_limit: int = Field(8, ge=1, le=10)
    serverless_ingestion_time_budget_seconds: int = Field(240, ge=30, le=290)
    serverless_ingestion_temp_dir: Path | None = None

    @property
    def gem_remote_enabled(self) -> bool:
        return self.fetch_data and self.gem_live_authorized

    @property
    def serverless_temp_root(self) -> Path:
        if self.serverless_ingestion_temp_dir is not None:
            return self.serverless_ingestion_temp_dir
        if os.environ.get("VERCEL") == "1":
            return Path("/tmp/tenderpilot")
        return Path(__file__).resolve().parents[2] / "local-data"

    # Provider keys and generation budgets
    gemini_api_key: SecretStr | None = None
    gemini_requests_per_minute: int = Field(15, ge=1, le=120)
    gemini_quota_pause_seconds: int = Field(86400, ge=60, le=86400)
    ai_enabled: bool = False
    ai_allow_external: bool = False
    ai_allow_private_documents: bool = False
    ai_max_concurrent_jobs: int = Field(2, ge=1, le=8)
    ai_max_input_tokens: int = Field(48_000, ge=3000, le=300_000)
    ai_batch_tokens: int = Field(12_000, ge=3000, le=64_000)
    ai_max_output_tokens: int = Field(6000, ge=256, le=32_000)
    ai_max_requests: int = Field(8, ge=1, le=30)
    ai_input_price_per_million: Decimal | None = Field(None, ge=0)
    ai_output_price_per_million: Decimal | None = Field(None, ge=0)
    ai_max_cost_per_analysis: Decimal | None = Field(None, gt=0)
    ai_provider: str = "gemini"
    llm_model: str | None = GEMINI_GENERATION_MODEL
    ai_api_key: SecretStr | None = Field(
        None, validation_alias=AliasChoices("AI_API_KEY", "OPENAI_API_KEY")
    )
    ai_request_timeout: float = Field(30, gt=0, le=120)
    ai_max_retries: int = Field(2, ge=0, le=5)

    document_storage_path: Path | None = None
    document_max_bytes: int = Field(20 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    document_max_pages: int = Field(150, ge=1, le=1000)
    document_timeout_seconds: int = Field(60, ge=5, le=600)
    document_memory_mb: int = Field(512, ge=128, le=4096)
    document_max_attempts: int = Field(3, ge=1, le=8)
    document_worker_concurrency: int = Field(2, ge=1, le=8)

    rag_enabled: bool = False
    rag_provider: Literal["mock", "gemini", "openai"] = "gemini"
    rag_model: str = Field(GEMINI_EMBEDDING_MODEL, pattern=r"^[a-zA-Z0-9_.:-]{1,150}$")
    rag_dimensions: int = Field(768, ge=1, le=3072)
    rag_chunk_tokens: int = Field(600, ge=64, le=1500)
    rag_overlap_tokens: int = Field(100, ge=0, le=500)
    rag_batch_size: int = Field(16, ge=1, le=32)
    rag_max_attempts: int = Field(4, ge=1, le=8)
    rag_request_timeout: float = Field(15, gt=0, le=45)
    rag_request_retries: int = Field(2, ge=0, le=3)
    rag_search_timeout: float = Field(12, gt=0, le=30)
    rag_query_concurrency: int = Field(2, ge=1, le=8)
    rag_embedding_url: str = "https://api.openai.com/v1/embeddings"
    rag_embedding_key: SecretStr | None = None
    rag_allow_external_private: bool = False
    rag_allow_external_queries: bool = False

    assistant_enabled: bool = False
    assistant_provider: Literal["mock", "gemini", "openai"] = "gemini"
    assistant_model: str = Field(GEMINI_GENERATION_MODEL, pattern=r"^[a-zA-Z0-9_.:-]{1,140}$")
    assistant_api_key: SecretStr | None = None
    assistant_allow_external_private: bool = False
    requirement_allow_external: bool = False
    assistant_input_price_per_million: Decimal | None = Field(None, ge=0)
    assistant_output_price_per_million: Decimal | None = Field(None, ge=0)
    assistant_context_tokens: int = Field(6000, ge=1000, le=24000)
    assistant_output_tokens: int = Field(1200, ge=100, le=2500)
    assistant_max_requests: int = Field(4, ge=2, le=8)
    assistant_tool_calls: int = Field(6, ge=1, le=12)
    assistant_chunk_limit: int = Field(8, ge=2, le=12)
    assistant_history_turns: int = Field(4, ge=1, le=8)
    assistant_timeout: float = Field(25, gt=0, le=60)
    assistant_retries: int = Field(1, ge=0, le=2)
    assistant_concurrency: int = Field(2, ge=1, le=6)
    assistant_requests_per_minute: int = Field(8, ge=1, le=30)

    @model_validator(mode="after")
    def validate_retrieval(self) -> Self:
        if "rag_model" not in self.model_fields_set and self.rag_provider == "mock":
            self.rag_model = "mock-v1"
        if "rag_dimensions" not in self.model_fields_set and self.rag_provider == "mock":
            self.rag_dimensions = 256
        if "assistant_model" not in self.model_fields_set and self.assistant_provider == "mock":
            self.assistant_model = "assistant-offline-v1"
        if self.rag_overlap_tokens >= self.rag_chunk_tokens:
            raise ValueError("RAG_OVERLAP_TOKENS must be less than RAG_CHUNK_TOKENS")
        if self.rag_enabled and self.rag_provider == "openai":
            if not self.rag_allow_external_private or not self.rag_embedding_key:
                raise ValueError(
                    "External indexing requires explicit authorization and credentials"
                )
        return self

    @property
    def embedding_available(self) -> bool:
        if self.rag_provider == "mock":
            return True
        key = self.gemini_api_key if self.rag_provider == "gemini" else self.rag_embedding_key
        return bool(self.rag_allow_external_private and key)

    @property
    def assistant_available(self) -> bool:
        if self.assistant_provider == "mock":
            return True
        key = self.gemini_api_key if self.assistant_provider == "gemini" else self.assistant_api_key
        return bool(self.assistant_allow_external_private and key)

    storage_backend: Literal["local", "s3"] = "local"
    aws_region: str | None = None
    aws_s3_bucket: str | None = Field(
        None, validation_alias=AliasChoices("S3_BUCKET_NAME", "AWS_S3_BUCKET")
    )
    s3_document_bucket_name: str | None = None
    s3_presigned_url_expiry: int = Field(300, ge=30, le=900)
    aws_access_key_id: SecretStr | None = None
    aws_secret_access_key: SecretStr | None = None
    aws_session_token: SecretStr | None = None

    @model_validator(mode="after")
    def validate_cloud_options(self) -> Self:
        if bool(self.aws_access_key_id) != bool(self.aws_secret_access_key):
            raise ValueError("Configure both AWS credential fields or use the AWS provider chain")
        if self.storage_backend == "s3":
            bucket = self.s3_document_bucket_name or self.aws_s3_bucket
            if not bucket or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
                raise ValueError(
                    "Set a valid S3_DOCUMENT_BUCKET_NAME or S3_BUCKET_NAME for STORAGE_BACKEND=s3"
                )
            if not self.aws_region:
                raise ValueError("AWS_REGION is required for STORAGE_BACKEND=s3")
        if bool(self.google_client_id) != bool(self.google_client_secret):
            raise ValueError("Configure both Google OAuth client fields")
        return self

    def validate_process(self, process: Process, *, isolated_demo: bool = False) -> None:
        if self.app_env != "production":
            return
        if process == "migration":
            _check_database(
                self.migration_database_url,
                self.database_ssl_mode,
                "MIGRATION_DATABASE_URL",
                demo=isolated_demo,
            )
            return
        _check_database(
            self.database_url, self.database_ssl_mode, "DATABASE_URL", demo=isolated_demo
        )
        if "redis_url" not in self.model_fields_set:
            raise ValueError("REDIS_URL is required in production")
        _check_redis(self.redis_url, "REDIS_URL", demo=isolated_demo)
        if process == "worker":
            if not {"celery_broker_url", "celery_result_backend"} <= self.model_fields_set:
                raise ValueError("CELERY_BROKER_URL and CELERY_RESULT_BACKEND are required")
            _check_redis(self.celery_broker_url, "CELERY_BROKER_URL", demo=isolated_demo)
            _check_redis(self.celery_result_backend, "CELERY_RESULT_BACKEND", demo=isolated_demo)
            return
        if not self.cors_origins or any(
            not origin.startswith("https://") for origin in self.cors_origins
        ):
            raise ValueError("CORS_ORIGINS must contain exact HTTPS origins in production")
        key = self.auth_signing_key.get_secret_value() if self.auth_signing_key else ""
        if not SIGNING_KEY.fullmatch(key) or len(set(bytes.fromhex(key))) < 16:
            raise ValueError("AUTH_SIGNING_KEY must be 32–64 random bytes encoded in lowercase hex")
        if self.auth_dev_outbox:
            raise ValueError("AUTH_DEV_OUTBOX is unavailable in production")
        if self.ingestion_execution_mode == "serverless":
            secret = self.cron_secret.get_secret_value() if self.cron_secret else ""
            if not CRON_SECRET.fullmatch(secret):
                raise ValueError(
                    "CRON_SECRET must be at least 32 random bytes encoded as lowercase hex"
                )

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        if not value.startswith("/") or value.endswith("/") or "//" in value:
            raise ValueError("API_V1_PREFIX must be an absolute path without a trailing slash")
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, values: list[str]) -> list[str]:
        for value in values:
            url = urlsplit(value)
            _ = url.port
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username is not None
                or url.path
                or url.query
                or url.fragment
            ):
                raise ValueError("CORS_ORIGINS must contain HTTP(S) origins without paths")
        return values

    @model_validator(mode="after")
    def validate_development_catalog(self) -> Self:
        if self.dev_catalog_enabled:
            if self.app_env != "development":
                raise ValueError("DEV_CATALOG_ENABLED requires APP_ENV=development")
            token = self.dev_catalog_token
            if token is None or not re.fullmatch(r"[a-f0-9]{64}", token.get_secret_value()):
                raise ValueError(
                    "DEV_CATALOG_TOKEN must be 32 random bytes encoded as lowercase hex"
                )
        return self

    @model_validator(mode="after")
    def validate_task_limits(self) -> Self:
        if self.celery_task_soft_time_limit >= self.celery_task_time_limit:
            raise ValueError(
                "CELERY_TASK_SOFT_TIME_LIMIT must be shorter than CELERY_TASK_TIME_LIMIT"
            )
        return self

    @model_validator(mode="after")
    def validate_serverless_cron_secret(self) -> Self:
        if self.cron_secret is None:
            return self
        secret = self.cron_secret.get_secret_value()
        if not CRON_SECRET.fullmatch(secret):
            raise ValueError(
                "CRON_SECRET must be at least 32 random bytes encoded as lowercase hex"
            )
        return self
