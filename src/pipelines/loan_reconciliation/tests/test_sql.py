"""Testing The SQL macros and views of normalize.sql"""

import duckdb
import pytest


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" ln-0012 ", "ln-0012"),
        ("\u00a0SEK\t", "SEK"),
        ("   ", None),
        (None, None),
    ],
)
def test_clean(con: duckdb.DuckDBPyConnection, raw: str | None, expected: str | None) -> None:
    assert con.execute("SELECT clean(?)", [raw]).fetchone() == (expected,)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1 500 000,00", "1500000.00"),
        ("12\u00a0500\u00a0000,00", "12500000.00"),
        ("-0,5", "-0.5"),
        ("1.500", "1,500"),  # not a ledger number: to_decimal refuses it
    ],
)
def test_convert_ledger_number(con: duckdb.DuckDBPyConnection, raw: str, expected: str) -> None:
    assert con.execute("SELECT convert_ledger_number(?)", [raw]).fetchone() == (expected,)


@pytest.mark.parametrize("raw", ["abc", "1,500", "1.2.3"])
def test_to_decimal_refuses_bad_numbers(con: duckdb.DuckDBPyConnection, raw: str) -> None:
    assert con.execute("SELECT to_decimal(?)", [raw]).fetchone() == (None,)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("abc", "!INVALID:core:abc"), ("", None), ("1.5", "1.5000000000")],
)
def test_flag_invalid(con: duckdb.DuckDBPyConnection, raw: str, expected: str | None) -> None:
    query = "SELECT flag_invalid($raw, to_decimal($raw), 'core')"
    assert con.execute(query, {"raw": raw}).fetchone() == (expected,)


def test_ledger_normalized(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""
        INSERT INTO raw_ledger VALUES
        ('f1', 1, ' ln-1 ', 'A', '10.01.2027', 'eur', '125 000,125', '0,0295', 'Active')
        """)
    row = con.execute("""
        SELECT loan_id, currency, principal, interest_rate, maturity_date, status
        FROM ledger_normalized
        """).fetchone()
    assert row == ("LN-1", "EUR", "125000.13", "2.9500", "2027-01-10", "ACTIVE")
