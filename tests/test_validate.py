from collections.abc import Collection

import pytest

from t2s_agent.prompts import writer_instruction
from t2s_agent.validate import check_sql

SCHEMA = {
    "customers": ["customer_id", "name", "region_name", "joined_at"],
    "orders": ["order_id", "customer_id", "order_date", "created_at"],
    "products": ["product_id", "name", "price"],
}
ALL = set(SCHEMA)


def kinds(sql: str, selected: Collection[str] = ALL) -> list[str]:
    return [i.kind for i in check_sql(sql, SCHEMA, selected)]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT name FROM customers WHERE region_name = '서울특별시'",
        "SELECT C.NAME FROM CUSTOMERS AS C",
        (
            "SELECT c.name, COUNT(*) AS n FROM orders o JOIN customers c "
            "ON o.customer_id = c.customer_id GROUP BY c.name "
            "ORDER BY n DESC LIMIT 5"
        ),
        (
            "WITH t AS (SELECT customer_id, COUNT(*) AS n FROM orders "
            "GROUP BY customer_id) SELECT c.name, t.n FROM t "
            "JOIN customers c ON c.customer_id = t.customer_id"
        ),
        (
            "SELECT EXTRACT(YEAR FROM order_date) AS y, COUNT(*) FROM orders "
            "GROUP BY 1"
        ),
        "SELECT order_id FROM orders WHERE order_date >= DATE '2025-03-01'",
        (
            "SELECT order_id, ROW_NUMBER() OVER (PARTITION BY customer_id "
            "ORDER BY order_date DESC) AS rn FROM orders"
        ),
        "SELECT name FROM customers UNION SELECT name FROM products",
        (
            "SELECT DATE_TRUNC('month', order_date) AS m, COUNT(*) "
            "FROM orders GROUP BY 1"
        ),
        "SELECT DATE_DIFF('day', created_at, order_date) FROM orders",
        (
            "SELECT order_id FROM orders "
            "WHERE order_date - INTERVAL '3 years' < created_at"
        ),
        (
            "SELECT order_id FROM orders "
            "WHERE order_date + INTERVAL '7' DAY > created_at"
        ),
        (
            "SELECT CASE WHEN price > 100 THEN 'high' ELSE 'low' END, "
            "ROUND(AVG(price), 2), UPPER(TRIM(name)) || '!' "
            "FROM products GROUP BY name, price"
        ),
        "SELECT name, price FROM products ORDER BY price DESC, name LIMIT 10",
        (
            "SELECT CASE WHEN price > 100 THEN 'a' WHEN price > 10 THEN 'b' "
            "ELSE 'c' END AS g, CAST(price AS INTEGER) FROM products"
        ),
        "SELECT COUNT(DISTINCT customer_id) FROM orders",
        "SELECT name || ' (' || region_name || ')' FROM customers",
        (
            "SELECT c.name, (SELECT COUNT(*) FROM orders o "
            "WHERE o.customer_id = c.customer_id) AS n FROM customers c"
        ),
        (
            "SELECT t.customer_id, t.n FROM (SELECT customer_id, COUNT(*) "
            "AS n FROM orders GROUP BY customer_id) AS t WHERE t.n > 1"
        ),
        (
            "SELECT order_id, "
            "RANK() OVER (PARTITION BY customer_id ORDER BY order_date), "
            "DENSE_RANK() OVER (ORDER BY order_date DESC), "
            "LAG(order_date) OVER (ORDER BY order_date), "
            "LEAD(order_date, 1) OVER (ORDER BY order_date), "
            "SUM(order_id) OVER (PARTITION BY customer_id) FROM orders"
        ),
        (
            "SELECT COALESCE(region_name, '없음'), NULLIF(name, ''), "
            "ABS(-1), LOWER(name), LENGTH(name), SUBSTRING(name, 1, 2) "
            "FROM customers"
        ),
        (
            "SELECT EXTRACT(MONTH FROM order_date), "
            "DATE_DIFF('year', created_at, order_date), "
            "order_date + INTERVAL 1 MONTH FROM orders"
        ),
        "SELECT name FROM customers UNION ALL SELECT name FROM products",
        (
            "SELECT c.name FROM customers c WHERE EXISTS "
            "(SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id)"
        ),
        (
            "SELECT c.name FROM customers c WHERE NOT EXISTS "
            "(SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id)"
        ),
        "SELECT name FROM customers WHERE region_name IN ('a', 'b')",
        (
            "SELECT name FROM customers WHERE customer_id NOT IN "
            "(SELECT customer_id FROM orders)"
        ),
        "SELECT name FROM products WHERE price BETWEEN 10 AND 20",
        "SELECT name FROM customers WHERE name NOT LIKE '김%'",
        "SELECT name FROM customers WHERE joined_at IS NULL",
        "SELECT DISTINCT region_name FROM customers",
        "SELECT order_id FROM orders WHERE order_id > 1 AND order_id < 5",
        "SELECT order_id FROM orders WHERE order_id < 1 OR order_id > 5",
        (
            "SELECT name FROM customers WHERE name IS NOT NULL "
            "AND NOT region_name = 'x' OR name = 'y'"
        ),
        (
            "SELECT c.name, p.name, COUNT(*) AS n FROM orders o "
            "JOIN customers c ON o.customer_id = c.customer_id "
            "JOIN products p ON p.product_id = o.order_id "
            "WHERE (c.region_name = 'a' OR c.region_name = 'b') "
            "AND p.price >= 10 AND o.order_date < DATE '2025-01-01' "
            "GROUP BY c.name, p.name"
        ),
        (
            "SELECT customer_id, COUNT(*) FROM orders GROUP BY customer_id "
            "HAVING COUNT(*) > 3 AND MAX(order_date) >= DATE '2025-01-01'"
        ),
        (
            "SELECT (price + 1) * 2 - price / 3 FROM products "
            "WHERE price <> 0 AND price != 1 AND price <= 5"
        ),
    ],
)
def test_valid_sql_has_no_issues(sql: str) -> None:
    assert check_sql(sql, SCHEMA, ALL) == []


@pytest.mark.parametrize(
    ("sql", "kind"),
    [
        ("SELECT name FROM customers WHERE", "syntax"),
        ("", "syntax"),
        ("SELECT 'abc", "syntax"),
        ("DELETE FROM orders", "not_select"),
        ("SELECT 1; SELECT 2", "not_select"),
        ("SELECT name FROM customer", "unknown_name"),
        ("SELECT nmae FROM customers", "unknown_name"),
        (
            "WITH t AS (SELECT name FROM customers) SELECT t.zzz FROM t",
            "unknown_name",
        ),
        (
            (
                "SELECT customer_id FROM orders o JOIN customers c "
                "ON o.customer_id = c.customer_id"
            ),
            "ambiguous",
        ),
        (
            (
                "SELECT order_id FROM orders o JOIN orders p "
                "ON o.order_id = p.order_id"
            ),
            "ambiguous",
        ),
        (
            (
                "SELECT o.name FROM orders o JOIN customers c "
                "ON o.customer_id = c.customer_id JOIN products p "
                "ON p.name = c.name"
            ),
            "unknown_name",
        ),
        ("SELECT strftime(order_date, '%Y') FROM orders", "not_portable"),
        ("SELECT string_agg(name, ',') FROM customers", "not_portable"),
        ("SELECT IF(price > 1, 1, 0) FROM products", "not_portable"),
        ("SELECT my_udf(price) FROM products", "not_portable"),
        (
            "SELECT DATE_DIFF('hour', created_at, order_date) FROM orders",
            "not_portable",
        ),
        (
            (
                "SELECT order_id FROM orders "
                "WHERE order_date + INTERVAL 1 HOUR > created_at"
            ),
            "not_portable",
        ),
        (
            (
                "SELECT customer_id FROM orders "
                "EXCEPT ALL SELECT customer_id FROM customers"
            ),
            "not_portable",
        ),
    ],
)
def test_issue_kinds(sql: str, kind: str) -> None:
    assert kinds(sql) == [kind]


def test_table_not_selected_is_unknown_name() -> None:
    issues = check_sql("SELECT name FROM products", SCHEMA, {"orders"})
    assert [i.kind for i in issues] == ["unknown_name"]
    assert "products" in issues[0].message


def test_message_names_the_column() -> None:
    issues = check_sql("SELECT nmae FROM customers", SCHEMA, ALL)
    assert "nmae" in issues[0].message


def test_ambiguous_message_names_the_column() -> None:
    issues = check_sql(
        "SELECT customer_id FROM orders o JOIN customers c "
        "ON o.customer_id = c.customer_id",
        SCHEMA,
        ALL,
    )
    assert "customer_id" in issues[0].message


def test_not_portable_message_names_the_function() -> None:
    issues = check_sql(
        "SELECT strftime(order_date, '%Y') FROM orders", SCHEMA, ALL
    )
    assert "STRFTIME" in issues[0].message.upper()


def test_not_portable_message_names_the_unit() -> None:
    issues = check_sql(
        "SELECT DATE_DIFF('hour', created_at, order_date) FROM orders",
        SCHEMA,
        ALL,
    )
    assert "HOUR" in issues[0].message.upper()


@pytest.mark.parametrize(
    ("order", "ok"),
    [
        ("order_date NULLS FIRST", True),
        ("order_date DESC NULLS LAST", True),
        ("order_date DESC NULLS FIRST", False),
        ("order_date", False),
    ],
)
def test_aggregate_window_nulls_order(order: str, ok: bool) -> None:
    sql = f"SELECT SUM(order_id) OVER (ORDER BY {order}) FROM orders"
    assert kinds(sql) == ([] if ok else ["not_portable"])


@pytest.mark.parametrize(
    "shape",
    [
        "EXTRACT(YEAR FROM d)",
        "DATE_TRUNC('month', d)",
        "DATE_DIFF('day', a, b)",
        "d + INTERVAL '7' DAY",
        "DATE '2025-03-01'",
        "SUM(x) OVER (ORDER BY d NULLS FIRST)",
        "SUM(x) OVER (ORDER BY d DESC NULLS LAST)",
    ],
)
def test_prompt_examples_pass_validation(shape: str) -> None:
    """프롬프트가 보여 주는 모양이 검증을 통과해야 한다."""
    assert shape in writer_instruction("질문", "문서", None)
    sql = f"SELECT {shape} FROM t"
    assert check_sql(sql, {"t": ["d", "a", "b", "x"]}, {"t"}) == []


@pytest.mark.parametrize(
    ("expr", "unit"),
    [
        ("EXTRACT(DOW FROM order_date)", "DOW"),
        ("EXTRACT(WEEK FROM order_date)", "WEEK"),
        ("EXTRACT(EPOCH FROM created_at)", "EPOCH"),
        ("EXTRACT(HOUR FROM created_at)", "HOUR"),
        ("DATE_TRUNC('week', order_date)", "WEEK"),
        ("DATE_TRUNC('quarter', order_date)", "QUARTER"),
        ("DATE_TRUNC('hour', created_at)", "HOUR"),
        ("DATE_TRUNC('day', order_date)", "DAY"),
    ],
)
def test_extract_and_trunc_units_are_limited(expr: str, unit: str) -> None:
    issues = check_sql(f"SELECT {expr} FROM orders", SCHEMA, ALL)
    assert [i.kind for i in issues] == ["not_portable"]
    assert unit in issues[0].message


@pytest.mark.parametrize(
    "expr",
    [
        "EXTRACT(YEAR FROM order_date)",
        "EXTRACT(month FROM order_date)",
        "EXTRACT(DAY FROM order_date)",
        "DATE_TRUNC('month', order_date)",
        "DATE_TRUNC('year', order_date)",
    ],
)
def test_extract_and_trunc_allowed_units(expr: str) -> None:
    assert kinds(f"SELECT {expr} FROM orders") == []


def test_syntax_message_has_no_terminal_codes() -> None:
    issues = check_sql("SELECT name FROM customers WHERE", SCHEMA, ALL)
    assert issues[0].kind == "syntax"
    assert "\x1b" not in issues[0].message
    assert "WHERE" in issues[0].message
