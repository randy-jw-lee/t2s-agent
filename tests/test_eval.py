from datetime import date, datetime
from decimal import Decimal

from t2s_agent.eval import normalize_rows


def test_normalize_rows() -> None:
    assert normalize_rows(
        [(date(2025, 3, 5), datetime(2025, 3, 5, 10, 0, 0), 1, None)]
    ) == [("2025-03-05", "2025-03-05 10:00:00", 1, None)]


def test_normalize_rows_decimal_to_float() -> None:
    assert normalize_rows([[Decimal("15000.50")]]) == [(15000.5,)]
