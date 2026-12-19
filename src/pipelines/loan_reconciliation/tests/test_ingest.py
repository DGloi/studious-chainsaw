from pathlib import Path

import duckdb
import pytest
from loan_recon.ingest import ingest_file
from loan_recon.reconcile import latest_file

HEADER = "loan_id,customer_name,currency,principal,interest_rate,maturity_date,status\n"


def count(con: duckdb.DuckDBPyConnection, query: str) -> int:
    """Run a count query.
    Args:
        con (duckdb.DuckDBPyConnection): The test database.
        query (str): A query returning one number.
    Returns:
        int: The number.
    """
    row = con.execute(query).fetchone()
    assert row is not None
    return int(row[0])


def test_same_bytes_are_loaded_once(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    """The same content under another file name is skipped."""
    for name in ("a.csv", "b.csv"):
        (tmp_path / name).write_text(HEADER + "L1,A,SEK,1,1,2027-01-01,ACTIVE\n")
        ingest_file(con, "core", tmp_path / name)
    assert count(con, "SELECT count(*) FROM raw_core") == 1


def test_file_with_wrong_columns_is_rejected_whole(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    """A bad file raises an error and leaves nothing behind, not even in the manifest."""
    path = tmp_path / "bad.csv"
    path.write_text("loan_id,amount\nL1,1\n")
    with pytest.raises(duckdb.Error):
        ingest_file(con, "core", path)
    assert count(con, "SELECT count(*) FROM file_manifest") == 0


def test_latest_file_is_the_last_ingested(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    """The last file loaded is used, and a source without files raises an error."""
    ids = []
    for i in range(2):
        path = tmp_path / f"{i}.csv"
        path.write_text(HEADER + f"L{i},A,SEK,1,1,2027-01-01,ACTIVE\n")
        ids.append(ingest_file(con, "core", path))
    assert latest_file(con, "core") == ids[1]
    with pytest.raises(LookupError):
        latest_file(con, "ledger")
