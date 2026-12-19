import logging
import uuid
from pathlib import Path

import duckdb

from loan_recon.db import read_sql, transaction
from loan_recon.ingest import Source

log = logging.getLogger(__name__)


def latest_file(con: duckdb.DuckDBPyConnection, source: Source) -> str:
    """Find the latest ingested file of a source.
    Args:
        con (duckdb.DuckDBPyConnection): The open connection.
        source (Source): "core" or "ledger".
    Returns:
        str: The file_id.
    Raises:
        LookupError: If no file is found.
    """
    row = con.execute(
        """
        SELECT file_id, file_name FROM file_manifest
        WHERE source = ?
        ORDER BY ingested_at_utc DESC LIMIT 1
        """,
        [source],
    ).fetchone()
    if row is None:
        raise LookupError(f"no ingested {source} file found, run 'recon ingest' first")
    log.info("using %s file %s (%s)", source, row[1], row[0][:12])
    return str(row[0])


def reconcile(con: duckdb.DuckDBPyConnection, core_file_id: str, ledger_file_id: str) -> str:
    """Compare two ingested files, store the results and log data-quality issues.
    Args:
        con (duckdb.DuckDBPyConnection): The open connection.
        core_file_id (str): The core file.
        ledger_file_id (str): The ledger file.
    Returns:
        str: The run_id.
    """
    run_id = str(uuid.uuid4())
    params = {"run_id": run_id, "core_file_id": core_file_id, "ledger_file_id": ledger_file_id}
    log.info("run %s started", run_id)

    with transaction(con):
        con.execute(
            """
            INSERT INTO recon_run (run_id, core_file_id, ledger_file_id)
            VALUES ($run_id, $core_file_id, $ledger_file_id)
            """,
            params,
        )
        con.execute("INSERT INTO recon_result " + read_sql("reconcile.sql"), params)

    issues = con.execute(
        """
        SELECT source, row_num, loan_id, field, issue FROM dq_issue
        WHERE file_id IN (?, ?) ORDER BY source, row_num
        """,
        [core_file_id, ledger_file_id],
    ).fetchall()
    for source, row_num, loan_id, field, issue in issues:
        log.warning(
            "data quality: %s row %s loan %s %s: %s", source, row_num, loan_id, field, issue
        )

    log.info("run %s finished: %s", run_id, summary(con, run_id))
    return run_id


def summary(con: duckdb.DuckDBPyConnection, run_id: str) -> dict[str, int]:
    """Count the loans per status.
    Args:
        con (duckdb.DuckDBPyConnection): The open connection.
        run_id (str): The run.
    Returns:
        dict[str, int]: Number of loans for each status.
    """
    rows = con.execute(
        "SELECT status, count(*) FROM recon_result WHERE run_id = ? GROUP BY status ORDER BY status",
        [run_id],
    ).fetchall()
    return dict(rows)


def export_csv(con: duckdb.DuckDBPyConnection, run_id: str, output_dir: Path) -> Path:
    """Write results.csv for one run, sorted by loan_id.
    Args:
        con (duckdb.DuckDBPyConnection): The open connection.
        run_id (str): The run.
        output_dir (Path): The file goes to <output_dir>/<run_id>/results.csv.
    Returns:
        Path: The file written.
    """
    path = output_dir / run_id / "results.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
        """
        COPY (
            SELECT loan_id, status, mismatched_fields FROM recon_result
            WHERE run_id = $run_id ORDER BY loan_id
        ) TO $path (HEADER, DELIMITER ',')
        """,
        {"run_id": run_id, "path": str(path)},
    )
    log.info("wrote %s", path)
    return path
