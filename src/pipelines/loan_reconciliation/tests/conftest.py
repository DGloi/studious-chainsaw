from collections.abc import Callable, Iterator
from pathlib import Path

import duckdb
import pytest
from loan_recon.db import connect
from loan_recon.ingest import ingest_file
from loan_recon.reconcile import reconcile

CORE_HEADER = "loan_id,customer_name,currency,principal,interest_rate,maturity_date,status"
LEDGER_HEADER = "LoanRef;Customer;Maturity;Ccy;Outstanding;Rate;State"

Result = dict[str, tuple[str, str | None]]
Recon = Callable[[list[str], list[str]], Result]


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    """Open an empty in-memory database for one test.
    Yields:
        duckdb.DuckDBPyConnection: The open connection.
    """
    with connect(":memory:") as connection:
        yield connection


@pytest.fixture
def recon(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> Recon:
    """Give tests a function that reconciles a few CSV lines.
    Args:
        con (duckdb.DuckDBPyConnection): The test database.
        tmp_path (Path): Temporary folder for the CSV files.
    Returns:
        Recon: The function, see _recon.
    """

    def _recon(core: list[str], ledger: list[str]) -> Result:
        """Ingest and reconcile the given lines.
        Args:
            core (list[str]): Core CSV lines, without the header.
            ledger (list[str]): Ledger CSV lines, without the header.
        Returns:
            Result: {loan_id: (status, mismatched_fields)}.
        """
        core_path, ledger_path = tmp_path / "core.csv", tmp_path / "ledger.csv"
        core_path.write_text("\n".join([CORE_HEADER, *core]) + "\n", encoding="utf-8")
        ledger_path.write_text("\n".join([LEDGER_HEADER, *ledger]) + "\n", encoding="utf-8")
        run_id = reconcile(
            con, ingest_file(con, "core", core_path), ingest_file(con, "ledger", ledger_path)
        )
        rows = con.execute(
            "SELECT loan_id, status, mismatched_fields FROM recon_result WHERE run_id = ?", [run_id]
        ).fetchall()
        return {loan_id: (status, fields) for loan_id, status, fields in rows}

    return _recon
