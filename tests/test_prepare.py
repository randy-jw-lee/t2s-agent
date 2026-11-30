from pathlib import Path

import pytest

from t2s_agent.catalog import parse_catalog
from t2s_agent.prepare import dbml_to_docs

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
