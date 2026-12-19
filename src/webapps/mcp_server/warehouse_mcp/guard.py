import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

MAX_ROWS = 100

# The only tables a model may read.
TABLES = {
    "recon_run": "One row per run: run_id, the two files compared, created_at_utc.",
    "recon_result": "One row per loan per run: status (MATCH, MISMATCH, MISSING_IN_LEDGER, "
    "MISSING_IN_CORE, DUPLICATE) and mismatched_fields separated by ';'.",
    "core_normalized": "Core loans. Values are text, cast them for maths. Join on file_id and loan_id.",
    "ledger_normalized": "Ledger loans, same columns as core_normalized.",
    "dq_issue": "Values that could not be read and rows without a loan_id.",
    "file_manifest": "Files loaded: file_id, source (core or ledger), file_name, ingested_at_utc.",
}

# Our raw tables and the DuckDB system tables start with these.
HIDDEN_PREFIXES = ("raw_", "sqlite_", "duckdb_", "pg_", "pragma_")

# Not allowed anywhere in the query, also not inside a CTE or a subquery.
FORBIDDEN = (exp.DML, exp.DDL, exp.Into, exp.Lock, exp.Describe)


def validate_sql(sql: str) -> str:
    """Check that a query is safe to run, and cap the number of rows.
    Args:
        sql (str): The query, usually written by a model.
    Returns:
        str: The query to run, with a LIMIT of at most MAX_ROWS.
    Raises:
        ValueError: If the query is not a single SELECT on the allowed tables.
    """
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
        if len(statements) != 1:
            raise ValueError("exactly one statement is allowed")
        query = statements[0]
        if not isinstance(query, exp.Query) or query.find(*FORBIDDEN):
            raise ValueError("only SELECT is allowed")
        check_tables(query)
    except SqlglotError as error:
        raise ValueError(f"could not parse the query: {error}") from error

    limit = query.args.get("limit")
    is_small = (
        isinstance(limit, exp.Limit)
        and not limit.args.get("limit_options")  # LIMIT 50%
        and limit.expression.is_int
        and 0 <= int(limit.expression.to_py()) <= MAX_ROWS
    )
    if not is_small:
        query.set("limit", exp.Limit(expression=exp.Literal.number(MAX_ROWS)))
    return query.sql(dialect="duckdb", comments=False)


def check_tables(query: exp.Query) -> None:
    """Refuse any table, file or table function that is not in TABLES.
    Args:
        query (exp.Query): The parsed query.
    Raises:
        ValueError: If something else is read.
    """
    allowed = set(TABLES)

    # A query can also read the CTEs it defines, unless they are named like a hidden table.
    for cte in query.find_all(exp.CTE):
        name = cte.alias.lower()
        if name.startswith(HIDDEN_PREFIXES):
            raise ValueError(f"not allowed: a CTE named {name}. Use another name")
        allowed.add(name)

    for table in query.find_all(exp.Table):
        is_function = not isinstance(table.this, exp.Identifier)  # read_csv('x')
        has_schema = bool(table.db)  # information_schema.tables
        if is_function or has_schema or table.name.lower() not in allowed:
            raise ValueError(f"not allowed: {table.sql('duckdb')}. Use: {', '.join(TABLES)}")
