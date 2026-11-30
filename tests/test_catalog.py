import pytest

from t2s_agent.catalog import parse_catalog

CATALOG = """# 카탈로그

- orders | 고객이 넣은 주문 한 건 | order_id, customer_id, order_date
- customers | 고객 | 등급 포함 | customer_id, name
"""


def test_parse_catalog() -> None:
    cat = parse_catalog(CATALOG)
    assert list(cat.tables) == ["orders", "customers"]
    assert cat.tables["orders"].columns == (
        "order_id",
        "customer_id",
        "order_date",
    )
    assert cat.tables["customers"].description == "고객 | 등급 포함"
    assert cat.text == CATALOG
    assert cat.schema()["customers"] == ["customer_id", "name"]


def test_resolve_ignores_case() -> None:
    cat = parse_catalog(CATALOG)
    assert cat.resolve("Orders") == "orders"
    assert cat.resolve("payments") is None


def test_malformed_line_reports_line_number() -> None:
    with pytest.raises(ValueError, match="3번째 줄"):
        parse_catalog("# 제목\n\n- orders | 설명만 있음\n")


def test_duplicate_table_is_error() -> None:
    with pytest.raises(ValueError, match="orders"):
        parse_catalog("- orders | a | x\n- Orders | b | y\n")
