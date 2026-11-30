"""DBML 스키마를 카탈로그와 테이블별 md 로 바꾼다."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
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


def _keys(table: Any, refs: list[Any]) -> dict[str, list[str]]:
    """컬럼명마다 PK 와 `FK → 테이블.컬럼` 표시를 모은다.

    복합 PK 는 컬럼 속성이 아니라 indexes 의 pk 로 적혀 둘 다 본다.
    """
    keys: dict[str, list[str]] = {c.name: [] for c in table.columns}
    pk = {c.name for c in table.columns if c.pk} | {
        c.name for i in table.indexes if i.pk for c in i.subjects
    }
    for name in pk:
        keys[name].append("PK")
    for ref in refs:
        if ref.table1 is table:
            for child, parent in zip(ref.col1, ref.col2, strict=True):
                target = f"{ref.table2.name}.{parent.name}"
                keys[child.name].append(f"FK → {target}")
    return keys


def _cell(text: str) -> str:
    """note 를 md 표의 한 칸에 들어가게 한 줄로 펴고 | 를 이스케이프한다."""
    return " ".join(text.split()).replace("|", r"\|")


def _table_doc(table: Any, refs: list[Any]) -> str:
    keys = _keys(table, refs)
    rows = [
        f"| {c.name} | {c.type} | {_cell(c.note.text)} "
        f"| {', '.join(keys[c.name])} |"
        for c in table.columns
    ]
    header = "| 컬럼 | 타입 | 설명 | 키 |\n|---|---|---|---|"
    note = table.note.text.strip()
    return f"# {table.name}\n\n{note}\n\n{header}\n" + "\n".join(rows) + "\n"


def dbml_to_docs(dbml_text: str) -> tuple[str, dict[str, str]]:
    """DBML 을 catalog.md 내용과 {테이블명: md 내용} 으로 바꾼다.

    Raises:
        ValueError: note 가 없는 테이블이나 컬럼이 있을 때.
    """
    parsed = PyDBML(dbml_text)
    tables = parsed.tables
    missing = _missing_notes(tables)
    if missing:
        raise ValueError(f"note 가 없다: {', '.join(missing)}")
    lines = [_catalog_line(t) for t in tables]
    catalog = "# 카탈로그\n\n" + "\n".join(lines) + "\n"
    return catalog, {t.name: _table_doc(t, parsed.refs) for t in tables}


def write_docs(dbml_path: Path, data_dir: Path) -> None:
    """DBML 을 `catalog.md` 와 `tables/<테이블명>.md` 로 쓴다."""
    catalog, docs = dbml_to_docs(dbml_path.read_text(encoding="utf-8"))
    tables_dir = data_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "catalog.md").write_text(catalog, encoding="utf-8")
    for name, doc in docs.items():
        (tables_dir / f"{name}.md").write_text(doc, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """DBML 을 데이터 폴더로 변환하고, note 가 빠지면 1 을 돌려준다."""
    parser = argparse.ArgumentParser(prog="python -m t2s_agent.prepare")
    parser.add_argument("dbml", type=Path)
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args(argv)
    try:
        write_docs(args.dbml, args.data_dir)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
