"""Unit tests for Settings validation, defaults, and secret redaction."""

import json
from collections.abc import Callable

import pytest
from pydantic import ValidationError

from core.settings import DatabaseSettings, Settings

REQUIRED_ENV = {
    "LLM_PROVIDER": "openai",
    "OPENAI_API_KEY": "test-openai-key-not-real",
    "OPENAI_CHAT_MODEL": "gpt-4o-mini",
    "POSTGRES_HOST": "localhost",
    "POSTGRES_DB": "rag_test",
    "POSTGRES_USER": "rag_user",
    "POSTGRES_PASSWORD": "test-password-not-real",
}


@pytest.fixture
def fake_env(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Clear every variable Settings reads, then set the required ones to fake values."""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)

    return dict(REQUIRED_ENV)


def test_valid_values_load_with_expected_types(fake_env: dict[str, str]) -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "openai"
    assert settings.openai_chat_model == "gpt-4o-mini"
    assert settings.postgres_host == "localhost"
    assert settings.postgres_db == "rag_test"
    assert settings.postgres_user == "rag_user"
    assert isinstance(settings.postgres_port, int)
    assert settings.postgres_port == 5432


def test_defaults_apply_when_unset(fake_env: dict[str, str]) -> None:
    settings = Settings(_env_file=None)

    assert settings.openai_embedding_model == "text-embedding-3-small"
    assert settings.embedding_dimensions == 1536


@pytest.mark.parametrize(
    "render",
    [
        str,
        repr,
        lambda s: s.model_dump_json(),
    ],
)
def test_secrets_are_hidden_in_serialization(
    fake_env: dict[str, str], render: Callable[[Settings], str]
) -> None:
    settings = Settings(_env_file=None)
    rendered = render(settings)

    assert fake_env["OPENAI_API_KEY"] not in rendered
    assert fake_env["POSTGRES_PASSWORD"] not in rendered


@pytest.mark.parametrize(
    "var_name",
    [
        "POSTGRES_PASSWORD",
        "OPENAI_API_KEY",
        "POSTGRES_HOST",
        "LLM_PROVIDER",
    ],
)
def test_missing_required_var_raises_validation_error(
    fake_env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    var_name: str,
) -> None:
    monkeypatch.delenv(var_name, raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert var_name.lower() in str(exc_info.value).lower()

    message = str(exc_info.value)
    assert var_name.lower() in message


def test_empty_secret_counts_as_missing(
    fake_env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "")

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert "openai_api_key" in str(exc_info.value).lower()


@pytest.mark.parametrize(
    ("var_name", "bad_value", "hidden_value"),
    [
        ("POSTGRES_PORT", "not-a-port", "not-a-port"),
        ("EMBEDDING_DIMENSIONS", "0", None),
        ("LLM_PROVIDER", "gemini", None),
        ("POSTGRES_PORT", "70000", None),
    ],
)
def test_invalid_values_raise_validation_error(
    fake_env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    var_name: str,
    bad_value: str,
    hidden_value: str | None,
) -> None:
    monkeypatch.setenv(var_name, bad_value)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    message = str(exc_info.value)
    if hidden_value is not None:
        assert hidden_value not in message

    assert var_name.lower() in message


def test_model_dump_json_valid_json(fake_env: dict[str, str]) -> None:
    settings = Settings(_env_file=None)
    payload = json.loads(settings.model_dump_json())

    assert payload["postgres_port"] == 5432


def test_database_settings_loads_without_openai_variables(
    monkeypatch: pytest.MonkeyPatch, fake_env: dict[str, str]
) -> None:
    """Verify DatabaseSettings loads Postgres config without OpenAI variables."""
    for key in ("LLM_PROVIDER", "OPENAI_API_KEY", "OPENAI_CHAT_MODEL"):
        monkeypatch.delenv(key, raising=False)
        fake_env.pop(key, None)

    db = DatabaseSettings(_env_file=None)

    assert db.postgres_host == fake_env["POSTGRES_HOST"]
    assert db.postgres_port == 5432
    assert db.postgres_host == "localhost"
    assert db.postgres_db == "rag_test"
    assert db.postgres_user == "rag_user"
    assert isinstance(db.postgres_port, int)
