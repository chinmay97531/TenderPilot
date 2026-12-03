import pytest
from pydantic import SecretStr, ValidationError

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
