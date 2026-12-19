from collections.abc import Generator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

import duckdb


def read_sql(name: str) -> str:
    """Read a SQL file from the package's sql/ folder.
    Args:
        name (str): File name, e.g. "schema.sql".
    Returns:
        str: The SQL text.
    """
    return (files("loan_recon") / "sql" / name).read_text(encoding="utf-8")


def connect(path: Path | str) -> duckdb.DuckDBPyConnection:
    """Open the database and create the tables, macros and views if needed.
    Args:
        path (Path | str): Database file, or ":memory:" for an in-memory database.
    Returns:
        duckdb.DuckDBPyConnection: The open connection.
    """
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(read_sql("schema.sql"))
    con.execute(read_sql("normalize.sql"))
    return con


@contextmanager
def transaction(con: duckdb.DuckDBPyConnection) -> Generator[None]:
    """Save all writes made in the `with` block together, or none of them.
    Commits if the block succeeds. If it raises, rolls back and re-raises the error,
    so a failed ingest or run leaves nothing behind and can be retried.
    Args:
        con (duckdb.DuckDBPyConnection): The open connection.
    Yields:
        None: Control to the `with` block.
    Example:
        with transaction(con):
            con.execute("INSERT INTO file_manifest ...")
            con.execute("INSERT INTO raw_core ...")
    """
    con.begin()
    try:
        yield
    except BaseException:
        con.rollback()
        raise
    con.commit()
