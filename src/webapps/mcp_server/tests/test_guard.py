"""The guardrail: what a model may and may not run."""

import pytest
from warehouse_mcp.guard import validate_sql


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT * FROM recon_result", "SELECT * FROM recon_result LIMIT 100"),
        ("SELECT * FROM recon_result LIMIT 100000", "SELECT * FROM recon_result LIMIT 100"),
        ("SELECT * FROM recon_result LIMIT 5", "SELECT * FROM recon_result LIMIT 5"),
        (
            "SELECT * FROM recon_result WHERE status = 'DELETE'",
            "SELECT * FROM recon_result WHERE status = 'DELETE' LIMIT 100",
        ),
    ],
)
def test_allowed(sql: str, expected: str) -> None:
    """A single SELECT passes, and its LIMIT is added or lowered to 100."""
    assert validate_sql(sql) == expected


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM recon_result; DROP TABLE recon_result",
        "DELETE FROM recon_result",
        "WITH x AS (DELETE FROM recon_result RETURNING *) SELECT * FROM x",
        "SELECT * INTO x FROM recon_result",
        "not sql at all",
    ],
)
def test_only_one_select(sql: str) -> None:
    """Anything that is not a single SELECT is rejected."""
    with pytest.raises(ValueError):
        validate_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM raw_core",
        "SELECT * FROM read_csv('data/landing/core/core_loans.csv')",
        "SELECT * FROM information_schema.tables",
        "WITH a AS (SELECT * FROM raw_core), raw_core AS (SELECT 1) SELECT * FROM a",
    ],
)
def test_only_allowed_tables(sql: str) -> None:
    """Raw tables, files and system tables are rejected, also when hidden behind a CTE."""
    with pytest.raises(ValueError, match="not allowed"):
        validate_sql(sql)
