"""`.env` 와 환경 변수에서 실행 설정을 읽는다."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    model: str
    data_dir: Path
    duckdb_path: Path | None
    max_retries: int
    temperature: float | None


def load_settings() -> Settings:
    """`.env` 를 읽은 뒤 T2S_ 로 시작하는 환경 변수로 설정을 만든다.

    Raises:
        RuntimeError: T2S_MODEL 이나 T2S_DATA_DIR 이 없거나, 숫자
            설정의 값이 잘못됐을 때.
    """
    load_dotenv()
    duckdb_path = os.environ.get("T2S_DUCKDB_PATH")
    temperature = os.environ.get("T2S_TEMPERATURE")
    return Settings(
        model=_required("T2S_MODEL"),
        data_dir=Path(_required("T2S_DATA_DIR")),
        duckdb_path=Path(duckdb_path) if duckdb_path else None,
        max_retries=_max_retries(),
        temperature=_temperature(temperature) if temperature else None,
    )


def _max_retries() -> int:
    value = os.environ.get("T2S_MAX_RETRIES") or "2"
    if not value.isdecimal():
        raise RuntimeError(
            f"환경 변수 T2S_MAX_RETRIES 는 0 이상의 정수여야 합니다: {value!r}"
        )
    return int(value)


def _temperature(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        raise RuntimeError(
            f"환경 변수 T2S_TEMPERATURE 는 숫자여야 합니다: {value!r}"
        ) from None


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"환경 변수 {name} 를 .env 에 설정해야 합니다")
    return value
