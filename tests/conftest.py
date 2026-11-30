from pathlib import Path

import duckdb
import pytest

from t2s_agent.prepare import write_docs

MINI = Path(__file__).parent / "data" / "mini.dbml"

MINI_DB_SQL = """
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    name VARCHAR,
    region_name VARCHAR,
    joined_at DATE
);
CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    name VARCHAR,
    price DECIMAL(12, 2)
);
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    order_date DATE,
    created_at TIMESTAMP
);
CREATE TABLE order_items (
    order_id INTEGER,
    product_id INTEGER,
    quantity INTEGER,
    PRIMARY KEY (order_id, product_id)
);
INSERT INTO customers VALUES
    (1, '김하늘', '서울특별시', DATE '2024-01-10'),
    (2, '이바다', '부산광역시', DATE '2024-06-01');
INSERT INTO products VALUES
    (100, '텀블러', 15000.00),
    (101, '머그컵', 9000.00);
INSERT INTO orders VALUES
    (10, 1, DATE '2025-03-05', TIMESTAMP '2025-03-05 10:00:00'),
    (11, 1, DATE '2025-04-01', TIMESTAMP '2025-04-01 09:30:00'),
    (12, 2, DATE '2025-03-20', TIMESTAMP '2025-03-20 14:15:00');
INSERT INTO order_items VALUES
    (10, 100, 2),
    (12, 101, 1);
"""


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """mini.dbml 을 변환한 데이터 폴더."""
    write_docs(MINI, tmp_path)
    return tmp_path


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """mini.dbml 과 같은 테이블 4개를 가진 임시 DuckDB 파일."""
    path = tmp_path / "mini.duckdb"
    with duckdb.connect(str(path)) as conn:
        conn.execute(MINI_DB_SQL)
    return path
