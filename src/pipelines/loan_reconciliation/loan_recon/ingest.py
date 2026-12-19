import hashlib
import logging
from pathlib import Path
from typing import Literal

import duckdb

from loan_recon.db import transaction

log = logging.getLogger(__name__)

Source = Literal["core", "ledger"]

# Columns are selected by name: a file with a missing or renamed column is rejected.
LOAD_SQL: dict[Source, str] = {
    "core": """
        INSERT INTO raw_core
        SELECT $file_id, row_number() OVER (), loan_id, customer_name, currency,
               principal, interest_rate, maturity_date, status
        FROM read_csv($path, delim = ',', quote = '"', header = true, all_varchar = true)
    """,
    "ledger": """
        INSERT INTO raw_ledger
        SELECT $file_id, row_number() OVER (), LoanRef, Customer, Maturity,
               Ccy, Outstanding, Rate, State
        FROM read_csv($path, delim = ';', quote = '"', header = true, all_varchar = true)
    """,
}


def ingest_file(con: duckdb.DuckDBPyConnection, source: Source, path: Path) -> str:
    """Load one file into its raw table. A file already ingested is skipped.
    Args:
        con (duckdb.DuckDBPyConnection): The open connection.
        source (Source): "core" or "ledger".
        path (Path): The CSV file.
    Returns:
        str: The file_id, SHA-256 of the file's bytes.
    """
    with path.open("rb") as file:
        file_id = hashlib.file_digest(file, "sha256").hexdigest()

    if con.execute("SELECT 1 FROM file_manifest WHERE file_id = ?", [file_id]).fetchone():
        log.info("skipped %s file %s: already ingested as %s", source, path, file_id[:12])
        return file_id

    with transaction(con):
        con.execute(
            "INSERT INTO file_manifest (file_id, source, file_name) VALUES (?, ?, ?)",
            [file_id, source, path.name],
        )
        row = con.execute(LOAD_SQL[source], {"file_id": file_id, "path": str(path)}).fetchone()

    log.info("ingested %s file %s as %s: %s rows", source, path, file_id[:12], row and row[0])
    return file_id
