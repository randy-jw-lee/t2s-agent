"""DBML 스키마를 카탈로그와 테이블별 md 로 바꾼다."""

from typing import Any

from pydbml import PyDBML


def _missing_notes(tables: list[Any]) -> list[str]:
    missing: list[str] = []
    for table in tables:
        if not table.note.text.strip():
            missing.append(table.name)
        missing += [
            f"{table.name}.{col.name}"
            for col in table.columns
            if not col.note.text.strip()
        ]
    return missing


def _catalog_line(table: Any) -> str:
    description = " ".join(table.note.text.split())
    columns = ", ".join(col.name for col in table.columns)
    return f"- {table.name} | {description} | {columns}"


def _table_doc(table: Any) -> str:
    return f"# {table.name}\n\n{table.note.text.strip()}\n"


def dbml_to_docs(dbml_text: str) -> tuple[str, dict[str, str]]:
    """DBML 을 catalog.md 내용과 {테이블명: md 내용} 으로 바꾼다.

    Raises:
        ValueError: note 가 없는 테이블이나 컬럼이 있을 때.
    """
    tables = PyDBML(dbml_text).tables
    missing = _missing_notes(tables)
    if missing:
        raise ValueError(f"note 가 없다: {', '.join(missing)}")
    lines = [_catalog_line(t) for t in tables]
    catalog = "# 카탈로그\n\n" + "\n".join(lines) + "\n"
    return catalog, {t.name: _table_doc(t) for t in tables}
