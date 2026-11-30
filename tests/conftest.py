from pathlib import Path

import pytest

from t2s_agent.prepare import write_docs

MINI = Path(__file__).parent / "data" / "mini.dbml"


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """mini.dbml 을 변환한 데이터 폴더."""
    write_docs(MINI, tmp_path)
    return tmp_path
