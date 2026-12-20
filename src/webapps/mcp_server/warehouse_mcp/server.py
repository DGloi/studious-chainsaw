import logging
import os
from pathlib import Path
from threading import Timer
from typing import Any

import duckdb
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from warehouse_mcp.guard import TABLES, validate_sql

TIMEOUT_SECONDS = 10

log = logging.getLogger(__name__)
server = MCPServer(
    "warehouse",
    instructions="Read-only access to loan reconciliation results. Call list_tables first, "
    "then query with DuckDB SQL. Use the latest run unless asked otherwise.",
)


def connect() -> duckdb.DuckDBPyConnection:
    """Open the warehouse read-only, with no access to files, network or settings.
    Returns:
        duckdb.DuckDBPyConnection: The open connection.
    """
    path = Path(os.environ.get("WAREHOUSE_DIR", "data/warehouse")) / "loan_reconciliation.duckdb"
    config: dict[str, Any] = {"enable_external_access": False, "lock_configuration": True}
    return duckdb.connect(str(path), read_only=True, config=config)


@server.tool()
def list_tables() -> dict[str, dict[str, Any]]:
    """List the tables that can be queried, with their meaning and columns."""
    with connect() as con:
        return {
            table: {
                "description": description,
                "columns": con.table(table).columns,
            }
            for table, description in TABLES.items()
        }


@server.tool()
def query(sql: str) -> list[dict[str, Any]]:
    """Run one read-only DuckDB SELECT on the tables from list_tables. Returns at most 100 rows.
    Args:
        sql (str): The SELECT statement.
    Returns:
        list[dict[str, Any]]: The rows.
    Raises:
        ToolError: If the query is refused or fails. The model sees the reason and can retry.
    """
    try:
        safe_sql = validate_sql(sql)
        log.info("running: %s", safe_sql)
        return fetch(safe_sql)
    except (ValueError, duckdb.Error) as error:
        log.warning("failed: %s | %s", sql, error)
        raise ToolError(str(error)) from error


def fetch(sql: str) -> list[dict[str, Any]]:
    """Run a validated query, and stop it after TIMEOUT_SECONDS.
    Args:
        sql (str): A query returned by validate_sql.
    Returns:
        list[dict[str, Any]]: The rows.
    """
    with connect() as con:
        # Stop the query if it is still running after TIMEOUT_SECONDS.
        timer = Timer(TIMEOUT_SECONDS, con.interrupt)
        timer.start()
        try:
            cursor = con.execute(sql)

            # Rows come without column names, so turn each one into {"loan_id": "LN-0009", ...}.
            columns = [column[0] for column in cursor.description or []]
            return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        finally:
            # The query is done or failed, so the timer is not needed any more.
            timer.cancel()


def main() -> None:
    """Start the server on stdio. Logs go to stderr, stdout belongs to the protocol."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    server.run()
