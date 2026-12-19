import logging
from pathlib import Path

import duckdb
import typer

from loan_recon.config import Settings
from loan_recon.db import connect
from loan_recon.ingest import ingest_file
from loan_recon.reconcile import export_csv, latest_file, reconcile, summary

app = typer.Typer()


def setup(settings: Settings) -> duckdb.DuckDBPyConnection:
    """Start logging and open the database.
    Args:
        settings (Settings): The settings.
    Returns:
        duckdb.DuckDBPyConnection: The open connection.
    """
    logging.basicConfig(
        level=settings.recon_log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    return connect(settings.warehouse_dir / "loan_reconciliation.duckdb")


@app.command(help="Load all CSV files from the core/ and ledger/ folders of a directory.")
def ingest(directory: Path = Path("data/landing")) -> None:
    """Load all CSV files of a directory.
    Args:
        directory (Path): Folder with a core/ and a ledger/ subfolder.
    Example:
        uv run recon ingest
        uv run recon ingest --directory data/landing
    """
    with setup(Settings()) as con:
        for path in sorted(directory.glob("core/*.csv")):
            ingest_file(con, "core", path)
        for path in sorted(directory.glob("ledger/*.csv")):
            ingest_file(con, "ledger", path)


@app.command(help="Compare the latest core and ledger files, write results.csv.")
def run() -> None:
    """Compare the latest core and ledger files, write results.csv, print the summary.
    Example:
        uv run recon run
    """
    settings = Settings()
    with setup(settings) as con:
        run_id = reconcile(con, latest_file(con, "core"), latest_file(con, "ledger"))
        path = export_csv(con, run_id, settings.recon_output_dir)

        print(f"\nRun {run_id}")
        for status, count in summary(con, run_id).items():
            print(f"  {status:<18} {count}")
        print(f"Results: {path}")
