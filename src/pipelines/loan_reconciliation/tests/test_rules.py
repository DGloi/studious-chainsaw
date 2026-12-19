"""Business rules, section 4 of the brief."""

import hashlib
from collections.abc import Callable

import duckdb
import pytest

Recon = Callable[[list[str], list[str]], dict[str, tuple[str, str | None]]]

CORE = "L1,A,SEK,100.00,3.25,2027-04-03,ACTIVE"
LEDGER = "L1;A;03.04.2027;SEK;100,00;0,0325;Active"


def test_equal_rows_match(recon: Recon) -> None:
    """The same loan written in both formats is a MATCH."""
    assert recon([CORE], [LEDGER]) == {"L1": ("MATCH", None)}


def test_key_ignores_case_and_whitespace(recon: Recon) -> None:
    """Rule 1: " l1 " in the ledger is the same loan as "L1" in core."""
    assert recon([CORE], [LEDGER.replace("L1", " l1 ")]) == {"L1": ("MATCH", None)}


def test_customer_name_is_not_compared(recon: Recon) -> None:
    """Rule 2: a different customer name is still a MATCH."""
    assert recon([CORE], [LEDGER.replace(";A;", ";Other;")]) == {"L1": ("MATCH", None)}


@pytest.mark.parametrize(
    ("core", "ledger"),
    [
        ("0.005", "0,01"),
        ("0.0049", "0,00"),
        ("125000.125", "125 000,13"),
        ("-0.005", "-0,01"),
        ("1500000.00", "1\u00a0500\u202f000,00"),
    ],
)
def test_principal_is_rounded_half_up_to_2_decimals(recon: Recon, core: str, ledger: str) -> None:
    """Rule 3: principal is rounded half-up, also with negative numbers and special spaces."""
    result = recon([CORE.replace("100.00", core)], [LEDGER.replace("100,00", ledger)])
    assert result == {"L1": ("MATCH", None)}


@pytest.mark.parametrize(
    ("core", "ledger", "status"),
    [
        ("3.25", "0,0325", "MATCH"),
        ("3.12345", "0,031235", "MATCH"),
        ("3.1234", "0,031235", "MISMATCH"),
    ],
)
def test_rate_is_percent_rounded_half_up_to_4_decimals(
    recon: Recon, core: str, ledger: str, status: str
) -> None:
    """Rule 3: the ledger fraction becomes a percentage, then is rounded half-up."""
    result = recon([CORE.replace("3.25", core)], [LEDGER.replace("0,0325", ledger)])
    assert result["L1"][0] == status


def test_missing_on_both_sides_is_equal(recon: Recon) -> None:
    """Rule 3: an empty rate in both files is not a difference."""
    result = recon([CORE.replace("3.25", "")], [LEDGER.replace("0,0325", " ")])
    assert result == {"L1": ("MATCH", None)}


def test_missing_on_one_side_is_a_difference(recon: Recon) -> None:
    """Rule 3: a status missing in the ledger only is a MISMATCH on status."""
    assert recon([CORE], [LEDGER.replace("Active", "")]) == {"L1": ("MISMATCH", "status")}


def test_all_mismatched_fields_are_listed(recon: Recon) -> None:
    """Rule 5: every field that differs is listed, in the order of the brief."""
    result = recon([CORE], ["L1;A;04.04.2027;EUR;101,00;0,0326;Closed"])
    fields = "currency;principal;interest_rate;maturity_date;status"
    assert result == {"L1": ("MISMATCH", fields)}


def test_loan_in_one_source_only(recon: Recon) -> None:
    """Rule 5: a loan in one file only is reported as missing in the other."""
    result = recon([CORE], [LEDGER.replace("L1", "L2")])
    assert result == {"L1": ("MISSING_IN_LEDGER", None), "L2": ("MISSING_IN_CORE", None)}


def test_duplicate_in_one_source_is_not_compared(recon: Recon) -> None:
    """Rule 5: a key twice in one file gives one DUPLICATE, whatever the other file has."""
    assert recon([CORE], [LEDGER, LEDGER.replace("L1", "l1 ")]) == {"L1": ("DUPLICATE", None)}
    assert recon([CORE, CORE], []) == {"L1": ("DUPLICATE", None)}


def test_fingerprint_is_sha256_of_the_normalized_fields(
    recon: Recon, con: duckdb.DuckDBPyConnection
) -> None:
    """Rule 4: the SQL fingerprint equals the one computed by Python on the same text."""
    recon([CORE], [LEDGER.replace("0,0325", "")])
    rows = con.execute("SELECT core_fingerprint, ledger_fingerprint FROM recon_result").fetchall()
    expected = [r"SEK|100.00|3.2500|2027-04-03|ACTIVE", r"SEK|100.00|\N|2027-04-03|ACTIVE"]
    assert rows == [tuple(hashlib.sha256(text.encode()).hexdigest() for text in expected)]


def test_invalid_values_are_flagged_and_never_equal(
    recon: Recon, con: duckdb.DuckDBPyConnection
) -> None:
    """Unreadable values are listed in dq_issue and differ, even when both files have "abc"."""
    result = recon(
        [CORE.replace("100.00", "abc").replace("2027-04-03", "2027-02-31")],
        [LEDGER.replace("100,00", "abc").replace("0,0325", "0.0325")],
    )
    assert result == {"L1": ("MISMATCH", "principal;interest_rate;maturity_date")}
    issues = con.execute("SELECT source, field, issue FROM dq_issue ORDER BY ALL").fetchall()
    assert issues == [
        ("core", "maturity_date", "!INVALID:core:2027-02-31"),
        ("core", "principal", "!INVALID:core:abc"),
        ("ledger", "interest_rate", "!INVALID:ledger:0.0325"),
        ("ledger", "principal", "!INVALID:ledger:abc"),
    ]


def test_row_without_key_is_reported_not_reconciled(
    recon: Recon, con: duckdb.DuckDBPyConnection
) -> None:
    """A row without loan_id is listed in dq_issue and left out of the results."""
    assert recon([CORE, CORE.replace("L1", " ")], [LEDGER]) == {"L1": ("MATCH", None)}
    assert con.execute("SELECT source, field FROM dq_issue").fetchall() == [("core", "loan_id")]
