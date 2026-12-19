from pathlib import Path

import duckdb
import pytest
from loan_recon.cli import app
from typer.testing import CliRunner

SAMPLES = Path(__file__).parents[4] / "data" / "landing"

EXPECTED = """\
loan_id,status,mismatched_fields
LN-0001,MATCH,
LN-0002,MATCH,
LN-0003,MATCH,
LN-0004,MATCH,
LN-0005,MATCH,
LN-0006,MATCH,
LN-0007,DUPLICATE,
LN-0008,MISSING_IN_LEDGER,
LN-0009,MISMATCH,principal
LN-0010,MATCH,
LN-0011,MISMATCH,status
LN-0012,MATCH,
LN-0013,MISSING_IN_CORE,
LN-0014,MISMATCH,interest_rate;maturity_date
"""


@pytest.fixture(autouse=True)
def local_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the settings to a temporary folder, so tests never touch real data.
    Args:
        tmp_path (Path): The temporary folder.
        monkeypatch (pytest.MonkeyPatch): Sets the environment variables for one test.
    """
    monkeypatch.setenv("WAREHOUSE_DIR", str(tmp_path / "warehouse"))
    monkeypatch.setenv("RECON_OUTPUT_DIR", str(tmp_path / "output"))


def test_sample_files_end_to_end(tmp_path: Path) -> None:
    """Ingest and run on the sample files give the expected summary and results.csv."""
    runner = CliRunner()
    ingested = runner.invoke(app, ["ingest", "--directory", str(SAMPLES)])
    assert ingested.exit_code == 0, ingested.output
    result = runner.invoke(app, ["run"])
    assert result.exit_code == 0, result.output
    assert "MATCH              8" in result.output
    [csv_path] = (tmp_path / "output").glob("*/results.csv")
    assert csv_path.read_text() == EXPECTED


def test_run_without_files_fails() -> None:
    """Run stops with exit code 1 when nothing was ingested."""
    assert CliRunner().invoke(app, ["run"]).exit_code == 1


def test_ingest_loads_every_file_in_the_directory(tmp_path: Path) -> None:
    """Two core files in the folder are both loaded."""
    header = "loan_id,customer_name,currency,principal,interest_rate,maturity_date,status\n"
    (tmp_path / "core").mkdir()
    for i in range(2):
        path = tmp_path / "core" / f"{i}.csv"
        path.write_text(header + f"L{i},A,SEK,1,1,2027-01-01,ACTIVE\n")
    assert CliRunner().invoke(app, ["ingest", "--directory", str(tmp_path)]).exit_code == 0
    with duckdb.connect(str(tmp_path / "warehouse" / "loan_reconciliation.duckdb")) as con:
        assert con.execute("SELECT count(*) FROM file_manifest").fetchone() == (2,)


def test_ingest_stops_on_a_bad_file(tmp_path: Path) -> None:
    """A file with wrong columns gives exit code 1."""
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "bad.csv").write_text("loan_id,amount\nL1,1\n")
    assert CliRunner().invoke(app, ["ingest", "--directory", str(tmp_path)]).exit_code == 1
