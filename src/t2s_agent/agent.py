"""`adk web` 과 `adk run` 이 찾는 root_agent 를 `.env` 설정으로 만든다."""

from t2s_agent.catalog import load_catalog
from t2s_agent.config import load_settings
from t2s_agent.execute import DuckDBExecutor
from t2s_agent.flow import build_agent

_settings = load_settings()

root_agent = build_agent(
    _settings.model,
    load_catalog(_settings.data_dir),
    _settings.data_dir,
    DuckDBExecutor(_settings.duckdb_path) if _settings.duckdb_path else None,
    _settings.max_retries,
    _settings.temperature,
)
