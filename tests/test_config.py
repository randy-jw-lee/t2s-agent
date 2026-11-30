from pathlib import Path

import pytest

from t2s_agent import config
from t2s_agent.config import Settings, load_settings


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """작업 폴더의 .env 가 지운 변수를 다시 채우지 않게 한다."""
    monkeypatch.setattr(config, "load_dotenv", lambda: False)


def test_load_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T2S_MODEL", "m")
    monkeypatch.setenv("T2S_DATA_DIR", "/d")
    monkeypatch.delenv("T2S_DUCKDB_PATH", raising=False)
    monkeypatch.delenv("T2S_MAX_RETRIES", raising=False)
    monkeypatch.delenv("T2S_TEMPERATURE", raising=False)
    assert load_settings() == Settings("m", Path("/d"), None, 2, None)


def test_temperature_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T2S_MODEL", "openai/gpt-x")
    monkeypatch.setenv("T2S_DATA_DIR", "/d")
    monkeypatch.setenv("T2S_TEMPERATURE", "0")
    assert load_settings().temperature == 0.0


def test_missing_model_is_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("T2S_MODEL", raising=False)
    monkeypatch.setenv("T2S_DATA_DIR", "/d")
    with pytest.raises(RuntimeError, match="T2S_MODEL"):
        load_settings()


@pytest.fixture
def required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T2S_MODEL", "m")
    monkeypatch.setenv("T2S_DATA_DIR", "/d")
    monkeypatch.delenv("T2S_TEMPERATURE", raising=False)
    monkeypatch.delenv("T2S_MAX_RETRIES", raising=False)


@pytest.mark.usefixtures("required")
def test_empty_max_retries_is_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("T2S_MAX_RETRIES", "")
    assert load_settings().max_retries == 2


@pytest.mark.usefixtures("required")
@pytest.mark.parametrize("value", ["-1", "abc", "1.5"])
def test_bad_max_retries_is_error(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("T2S_MAX_RETRIES", value)
    with pytest.raises(RuntimeError, match=f"T2S_MAX_RETRIES.*'{value}'"):
        load_settings()


@pytest.mark.usefixtures("required")
def test_bad_temperature_is_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("T2S_TEMPERATURE", "abc")
    with pytest.raises(RuntimeError, match="T2S_TEMPERATURE.*'abc'"):
        load_settings()
