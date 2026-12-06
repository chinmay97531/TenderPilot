import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy.pool import NullPool

from app.core.cache import create_cache
from app.core.config import Settings
from app.db.session import create_database_engine, database_url


def test_reads_environment_and_allows_absent_ai_credentials(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AI_API_KEY", "")
    monkeypatch.setenv("DB_POOL_SIZE", "7")
    monkeypatch.setenv("CORS_ORIGINS", '["https://frontend.example"]')

    settings = Settings(_env_file=None)
    assert settings.app_env == "production"
    assert settings.ai_api_key is None
    assert settings.db_pool_size == 7
    assert settings.cors_origins == ["https://frontend.example"]


def test_configuration_validation_hides_secret_values():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])

    with pytest.raises(ValidationError):
        Settings(_env_file=None, celery_task_soft_time_limit=31, celery_task_time_limit=30)

    settings = Settings(_env_file=None, ai_api_key=SecretStr("example-secret"))
    assert "example-secret" not in repr(settings)


def production_settings(**overrides) -> Settings:
    values = {
        "app_env": "production",
        "database_url": SecretStr("postgresql://db.example/tenderpilot?sslmode=verify-full"),
        "migration_database_url": SecretStr("postgresql://direct.example/tp?sslmode=verify-full"),
        "redis_url": SecretStr("rediss://:fixture-password@cache.example/0"),
        "celery_broker_url": SecretStr("rediss://:fixture-password@cache.example/1"),
        "celery_result_backend": SecretStr("rediss://:fixture-password@cache.example/2"),
        "cors_origins": ["https://frontend.example"],
        "auth_signing_key": SecretStr(bytes(range(32)).hex()),
    }
    return Settings(_env_file=None, **(values | overrides))


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("auth_signing_key", SecretStr("b" * 64), "AUTH_SIGNING_KEY"),
        ("cors_origins", ["http://localhost:3000"], "HTTPS"),
        ("database_ssl_mode", "require", "verify-full"),
        ("redis_url", SecretStr("redis://:fixture-password@cache.example/0"), "TLS"),
        (
            "redis_url",
            SecretStr("rediss://:fixture-password@cache.example/0?ssl_cert_reqs=none"),
            "certificate",
        ),
        (
            "redis_url",
            SecretStr("rediss://:fixture-password@cache.example/0?ssl_cert_reqs=CERT_REQUIRED"),
            "ssl_cert_reqs=required",
        ),
        ("auth_dev_outbox", True, "AUTH_DEV_OUTBOX"),
    ],
)
def test_production_api_rejects_unsafe_settings(field, value, message):
    with pytest.raises(ValueError, match=message) as exc:
        production_settings(**{field: value}).validate_process("api")
    assert "fixture-password" not in str(exc.value)


def test_production_processes_require_only_their_own_credentials():
    settings = production_settings(auth_signing_key=None, cors_origins=[])
    settings.validate_process("worker")
    settings.validate_process("migration")
    production_settings().validate_process("api")
    with pytest.raises(ValueError, match="MIGRATION_DATABASE_URL"):
        production_settings(migration_database_url=None).validate_process("migration")
    with pytest.raises(ValueError, match="CELERY_BROKER_URL"):
        production_settings(
            celery_broker_url=SecretStr("redis://worker.example/1")
        ).validate_process("worker")


def test_cloud_timeouts_and_legacy_environment_aliases(monkeypatch):
    monkeypatch.setenv("DB_CONNECT_TIMEOUT", "8")
    monkeypatch.setenv("CACHE_CONNECT_TIMEOUT", "4")
    monkeypatch.setenv("READINESS_TIMEOUT", "11")

    legacy = Settings(_env_file=None)
    assert (legacy.db_connect_timeout, legacy.readiness_timeout) == (8, 11)
    assert (legacy.cache_connect_timeout, legacy.cache_socket_timeout) == (4, 4)

    for key, value in {
        "DATABASE_CONNECT_TIMEOUT_SECONDS": "15",
        "DATABASE_QUERY_TIMEOUT_SECONDS": "10",
        "REDIS_CONNECT_TIMEOUT_SECONDS": "5",
        "REDIS_SOCKET_TIMEOUT_SECONDS": "6",
        "READINESS_TIMEOUT_SECONDS": "20",
    }.items():
        monkeypatch.setenv(key, value)

    cloud = Settings(_env_file=None)
    assert (cloud.db_connect_timeout, cloud.db_query_timeout, cloud.readiness_timeout) == (
        15,
        10,
        20,
    )
    assert (cloud.cache_connect_timeout, cloud.cache_socket_timeout) == (5, 6)


@pytest.mark.parametrize(
    "name,value",
    [
        ("DATABASE_CONNECT_TIMEOUT_SECONDS", "0"),
        ("DATABASE_QUERY_TIMEOUT_SECONDS", "inf"),
        ("REDIS_CONNECT_TIMEOUT_SECONDS", "-1"),
        ("REDIS_SOCKET_TIMEOUT_SECONDS", "nan"),
        ("READINESS_TIMEOUT_SECONDS", "0"),
    ],
)
def test_infrastructure_timeouts_must_be_positive_and_finite(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


async def test_runtime_and_migration_pool_options(settings, monkeypatch):
    options = []

    def build_engine(_url, **kwargs):
        options.append(kwargs)

    monkeypatch.setattr("app.db.session.create_async_engine", build_engine)
    settings.db_connect_timeout = 15
    settings.db_query_timeout = 10
    settings.database_ssl_mode = "verify-full"
    create_database_engine(settings)
    settings.database_pool_mode = "null"
    create_database_engine(settings)
    create_database_engine(settings, migration=True)

    queue, serverless, migration = options
    assert queue["pool_pre_ping"] is True
    assert queue["pool_timeout"] == settings.db_pool_timeout
    assert queue["connect_args"]["timeout"] == 15
    assert queue["connect_args"]["command_timeout"] == 10
    assert queue["connect_args"]["ssl"].check_hostname
    assert serverless["poolclass"] is migration["poolclass"] is NullPool
    assert serverless["connect_args"]["command_timeout"] == 10
    assert "command_timeout" not in migration["connect_args"]


async def test_valkey_uses_separate_connect_and_socket_timeouts(settings):
    settings.cache_connect_timeout = 5
    settings.cache_socket_timeout = 6
    settings.redis_url = SecretStr("rediss://localhost:1/0")
    async with create_cache(settings) as cache:
        kwargs = cache.connection_pool.connection_kwargs
        assert kwargs["socket_connect_timeout"] == 5
        assert kwargs["socket_timeout"] == 6


async def test_database_url_normalization_and_migration_override(settings):
    settings.database_url = SecretStr("postgres://localhost/tenderpilot?sslmode=disable")
    settings.db_user = "local"
    settings.db_password = SecretStr("dummy@password")
    settings.migration_database_url = SecretStr(
        "postgresql://migration@localhost/tenderpilot?sslmode=verify-full"
    )
    settings.database_ssl_mode = None

    url = database_url(settings)
    assert url.drivername == "postgresql+asyncpg"
    assert url.username == "local"
    assert url.password == "dummy@password"
    assert database_url(settings, migration=True).username == "migration"

    engine = create_database_engine(settings, migration=True)
    try:
        assert "sslmode" not in engine.url.query
    finally:
        await engine.dispose()


def test_storage_aliases_and_fetch_default(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("AWS_REGION", "us-east-2")
    monkeypatch.setenv("S3_BUCKET_NAME", "fixture-tenders")
    monkeypatch.setenv("S3_PRESIGNED_URL_EXPIRY", "120")
    config = Settings(_env_file=None)
    assert config.aws_s3_bucket == "fixture-tenders"
    assert config.s3_presigned_url_expiry == 120
    assert not config.fetch_data
    monkeypatch.setenv("FETCH_DATA", "true")
    assert Settings(_env_file=None).fetch_data
    monkeypatch.setenv("FETCH_DATA", "unrecognized")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
