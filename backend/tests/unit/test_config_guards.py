"""Fail-closed startup guards: authentication and the production database (T-1)."""

import pytest
from pydantic import ValidationError

from app.core.config import PRODUCTION_DB_NAME, Settings

KEY = "k" * 32
DEV_DB = "postgresql+asyncpg://postgres:postgres@localhost:5432/agentsforstocks_dev"
PROD_DB = f"postgresql+asyncpg://postgres:postgres@localhost:5432/{PRODUCTION_DB_NAME}"


def _settings(**kwargs: object) -> Settings:
    base: dict[str, object] = {
        "environment": "development",
        "api_keys": "",
        "allow_no_auth": False,
        "allow_production_db": False,
        "database_url": DEV_DB,
        "openviking_enabled": False,
    }
    return Settings(_env_file=None, **{**base, **kwargs})  # type: ignore[arg-type]


# --- authentication -------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("environment", ["development", "test"])
def test_no_keys_without_opt_out_refuses_to_start(environment: str) -> None:
    with pytest.raises(ValidationError, match="API_KEYS must be set") as exc:
        _settings(environment=environment)
    assert "ALLOW_NO_AUTH" in str(exc.value)


@pytest.mark.unit
def test_keys_are_enough_outside_production() -> None:
    assert _settings(api_keys=KEY).auth_enabled


@pytest.mark.unit
def test_explicit_opt_out_allows_no_auth_in_development() -> None:
    settings = _settings(allow_no_auth=True)
    assert not settings.auth_enabled


@pytest.mark.unit
def test_keys_win_over_the_opt_out() -> None:
    assert _settings(api_keys=KEY, allow_no_auth=True).auth_enabled


@pytest.mark.unit
def test_production_refuses_to_start_without_keys() -> None:
    with pytest.raises(ValidationError, match="API_KEYS must be set"):
        _settings(environment="production")


@pytest.mark.unit
@pytest.mark.parametrize("api_keys", ["", KEY])
def test_opt_out_is_refused_in_production(api_keys: str) -> None:
    with pytest.raises(ValidationError, match="ALLOW_NO_AUTH is not allowed"):
        _settings(environment="production", allow_no_auth=True, api_keys=api_keys)


@pytest.mark.unit
def test_production_with_keys_starts() -> None:
    assert _settings(environment="production", api_keys=KEY, database_url=PROD_DB).auth_enabled


# --- production database ---------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("environment", ["development", "test"])
def test_non_production_refuses_the_production_database(environment: str) -> None:
    with pytest.raises(ValidationError, match="production database") as exc:
        _settings(environment=environment, api_keys=KEY, database_url=PROD_DB)
    assert "ALLOW_PRODUCTION_DB" in str(exc.value)
    assert "postgres:postgres" not in str(exc.value)  # never echo the URL (credentials)


@pytest.mark.unit
@pytest.mark.parametrize(
    "url",
    [
        f"postgresql+asyncpg://u:p@127.0.0.1:5433/{PRODUCTION_DB_NAME}",
        f"postgresql+asyncpg://u:p@db.example.com:5432/{PRODUCTION_DB_NAME.upper()}",
        f"postgresql+asyncpg://u:p@localhost:5432/{PRODUCTION_DB_NAME}?ssl=require",
    ],
)
def test_production_database_is_recognised_by_name_not_by_host(url: str) -> None:
    with pytest.raises(ValidationError, match="production database"):
        _settings(api_keys=KEY, database_url=url)


@pytest.mark.unit
def test_explicit_allow_lets_a_non_production_run_use_the_production_database() -> None:
    settings = _settings(api_keys=KEY, database_url=PROD_DB, allow_production_db=True)
    assert settings.database_url == PROD_DB


@pytest.mark.unit
@pytest.mark.parametrize(
    "url",
    [DEV_DB, "sqlite+aiosqlite:///:memory:", "postgresql+asyncpg://u:p@localhost/agents_test"],
)
def test_other_databases_are_fine_outside_production(url: str) -> None:
    assert _settings(api_keys=KEY, database_url=url).database_url == url


@pytest.mark.unit
def test_default_database_is_not_the_production_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert Settings(_env_file=None, api_keys=KEY).database_url.endswith("_dev")
