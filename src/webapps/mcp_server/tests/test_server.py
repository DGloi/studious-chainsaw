from pathlib import Path

import duckdb
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from warehouse_mcp import server


@pytest.fixture(autouse=True)
def warehouse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Create a small warehouse with 150 results, and point the server to it.
    Args:
        tmp_path (Path): Temporary folder for the database.
        monkeypatch (pytest.MonkeyPatch): Sets WAREHOUSE_DIR for one test.
    """
    monkeypatch.setenv("WAREHOUSE_DIR", str(tmp_path))
    with duckdb.connect(str(tmp_path / "loan_reconciliation.duckdb")) as con:
        con.execute("CREATE TABLE recon_result AS SELECT range AS loan_id FROM range(150)")


def test_query_returns_rows_as_dicts() -> None:
    """Each row comes back with its column names."""
    assert server.query("SELECT loan_id FROM recon_result WHERE loan_id = 7") == [{"loan_id": 7}]


@pytest.mark.parametrize(
    ("sql", "rows"),
    [
        ("SELECT * FROM recon_result", 100),
        ("SELECT * FROM recon_result LIMIT 5", 5),
        ("SELECT * FROM recon_result LIMIT 5000", 100),
        ("SELECT * FROM recon_result LIMIT 90%", 100),
    ],
)
def test_query_is_capped_at_100_rows(sql: str, rows: int) -> None:
    """The table has 150 rows. A small LIMIT is kept, anything else returns 100."""
    assert len(server.query(sql)) == rows


def test_query_goes_through_the_guard() -> None:
    """The query tool refuses what validate_sql refuses, and says why."""
    with pytest.raises(ToolError, match="only SELECT is allowed"):
        server.query("DROP TABLE recon_result")


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE recon_result",
        "SELECT * FROM read_text('/etc/hosts')",
        "COPY recon_result TO 'x.csv'",
        "SET enable_external_access = true",
    ],
)
def test_connection_is_locked_down(sql: str) -> None:
    """Even without the guard, the connection can't write, read files or change settings."""
    with server.connect() as con, pytest.raises(duckdb.Error):
        con.execute(sql)
