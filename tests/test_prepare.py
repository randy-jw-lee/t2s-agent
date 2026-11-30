from pathlib import Path

import pytest

from t2s_agent.catalog import load_catalog, load_table_docs, parse_catalog
from t2s_agent.prepare import dbml_to_docs, main

MINI = Path(__file__).parent / "data" / "mini.dbml"


def test_catalog_round_trips() -> None:
    catalog_text, docs = dbml_to_docs(MINI.read_text(encoding="utf-8"))
    cat = parse_catalog(catalog_text)
    assert (
        set(cat.tables)
        == set(docs)
        == {
            "customers",
            "products",
            "orders",
            "order_items",
        }
    )
    assert cat.tables["orders"].columns == (
        "order_id",
        "customer_id",
        "order_date",
        "created_at",
    )
    assert "\n" not in cat.tables["customers"].description


def test_missing_note_is_error() -> None:
    with pytest.raises(ValueError, match="t.a"):
        dbml_to_docs("Table t {\n  a int\n}\n")


def test_table_doc_has_columns_types_and_keys() -> None:
    _, docs = dbml_to_docs(MINI.read_text(encoding="utf-8"))
    doc = docs["orders"]
    assert doc.startswith("# orders\n")
    assert "| order_date | date |" in doc
    assert "PK" in doc
    assert "customers.customer_id" in doc


def test_cli_writes_files(tmp_path: Path) -> None:
    assert main([str(MINI), str(tmp_path)]) == 0
    assert load_catalog(tmp_path).resolve("orders") == "orders"
    assert "# orders" in load_table_docs(tmp_path, ["orders"])


def test_cli_reports_missing_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dbml = tmp_path / "bad.dbml"
    dbml.write_text("Table t {\n  a int\n}\n", encoding="utf-8")
    assert main([str(dbml), str(tmp_path / "out")]) == 1
    assert "t.a" in capsys.readouterr().err


def test_data_dir_fixture_has_all_tables(data_dir: Path) -> None:
    assert len(load_catalog(data_dir).tables) == 4


def test_pipe_in_column_note_is_escaped() -> None:
    dbml = "Table t [note: \"표\"] {\n  st varchar [note: 'A|B 중 하나']\n}\n"
    _, docs = dbml_to_docs(dbml)
    assert "| st | varchar | A\\|B 중 하나 |  |" in docs["t"]
