import pytest
from pydantic import SecretStr

from app.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="testing",
        database_url=SecretStr("postgresql://localhost:1/tenderpilot_test"),
        database_ssl_mode="disable",
        redis_url=SecretStr("redis://localhost:1/0"),
        readiness_timeout=0.1,
    )
