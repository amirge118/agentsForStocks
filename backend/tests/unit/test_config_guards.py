"""Fail-closed startup guards: authentication and the production database (T-1)."""

from pathlib import Path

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


@pytest.mark.unit
@pytest.mark.parametrize(
    "url",
    [
        f"postgresql+asyncpg://u:p@localhost:5432/agentsforstocks_dev?database={PRODUCTION_DB_NAME}",
        f"postgresql+asyncpg://u:p@localhost:5432/?database={PRODUCTION_DB_NAME}",
        f"postgresql+asyncpg://u:p@localhost:5432/agentsforstocks_dev?dbname={PRODUCTION_DB_NAME}",
        f"postgresql+asyncpg://u:p@localhost:5432/?dbname={PRODUCTION_DB_NAME.upper()}",
    ],
)
def test_query_parameters_cannot_override_the_database_name(url: str) -> None:
    with pytest.raises(ValidationError, match="production database"):
        _settings(api_keys=KEY, database_url=url)


@pytest.mark.unit
@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://u:p@localhost:5432",
        "postgresql+asyncpg://u:p@localhost:5432/",
        "postgresql+asyncpg://u:p@localhost:5432/?ssl=require",
    ],
)
def test_url_without_a_database_name_is_refused_outside_production(url: str) -> None:
    with pytest.raises(ValidationError, match="no database name"):
        _settings(api_keys=KEY, database_url=url)


@pytest.mark.unit
def test_production_does_not_need_the_database_checks() -> None:
    url = "postgresql+asyncpg://u:p@db:5432/"
    assert _settings(environment="production", api_keys=KEY, database_url=url).auth_enabled


# --- environment spelling and variable names -------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("environment", ["Production", "PRODUCTION", "prod", " production"])
def test_environment_must_be_spelled_exactly(environment: str) -> None:
    with pytest.raises(ValidationError):
        _settings(environment=environment, allow_no_auth=True, database_url=PROD_DB)


@pytest.mark.unit
@pytest.mark.parametrize("value", [True, "TRUE", "true", "1", "yes"])
def test_opt_out_in_any_spelling_is_refused_in_production(value: object) -> None:
    with pytest.raises(ValidationError, match="ALLOW_NO_AUTH is not allowed"):
        _settings(environment="production", allow_no_auth=value, api_keys=KEY)


@pytest.mark.unit
def test_opt_out_is_read_from_the_real_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOW_NO_AUTH", "TRUE")
    monkeypatch.delenv("API_KEYS", raising=False)
    assert not Settings(_env_file=None, database_url=DEV_DB).auth_enabled
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="ALLOW_NO_AUTH is not allowed"):
        Settings(_env_file=None, database_url=PROD_DB)


@pytest.mark.unit
def test_production_db_allow_is_read_from_the_real_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_KEYS", KEY)
    monkeypatch.setenv("DATABASE_URL", PROD_DB)
    with pytest.raises(ValidationError, match="production database"):
        Settings(_env_file=None)
    monkeypatch.setenv("ALLOW_PRODUCTION_DB", "true")
    assert Settings(_env_file=None).allow_production_db


# --- startup errors never echo secrets ----------------------------------------------

# Short, unusual values that fit in whatever pydantic would print
SECRET_PASSWORD = "S3cretPWx"
SECRET_SHORT_KEY = "wk-" + "q7" * 14  # 31 chars: one short of the minimum
SECRET_PROVIDER_KEY = "gk-Zx81"


@pytest.mark.unit
def test_startup_errors_do_not_echo_secrets() -> None:
    assert len(SECRET_SHORT_KEY) == 31
    db_url = f"postgresql+asyncpg://u:{SECRET_PASSWORD}@localhost:5432/{PRODUCTION_DB_NAME}"
    cases: list[dict[str, object]] = [
        {"database_url": db_url, "api_keys": KEY},  # production DB branch
        {"database_url": db_url.replace(PRODUCTION_DB_NAME, ""), "api_keys": KEY},  # no name
        {"database_url": db_url, "api_keys": ""},  # missing-key branch
        {"api_keys": SECRET_SHORT_KEY},  # weak-key branch
        {"api_keys": KEY, "environment": "bogus"},  # field validation error
    ]
    for case in cases:
        with pytest.raises(ValidationError) as exc:
            _settings(gemini_api_key=SECRET_PROVIDER_KEY, **case)
        text = str(exc.value)
        # pydantic shows only the head and tail of the input (so a long secret can hide
        # in the middle); the reliable check is that the input is not shown at all
        assert "input_value" not in text, case
        for secret in (SECRET_PASSWORD, SECRET_SHORT_KEY, SECRET_PROVIDER_KEY):
            assert secret not in text, (case, secret)


# --- drift --------------------------------------------------------------------------


@pytest.mark.unit
def test_production_db_name_matches_the_compose_default() -> None:
    compose = Path(__file__).resolve().parents[3] / "docker-compose.yml"
    text = compose.read_text()
    assert f"${{POSTGRES_DB:-{PRODUCTION_DB_NAME}}}" in text
    assert text.count("POSTGRES_DB:-") == text.count(f"POSTGRES_DB:-{PRODUCTION_DB_NAME}}}")
