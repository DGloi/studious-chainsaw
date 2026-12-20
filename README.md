# Loan reconciliation

## Install and run

I used Python 3.12 and [uv](https://docs.astral.sh/uv/) (`pip install uv`). All commands run from the repo root.
The repo uses git's SHA-256 format, so cloning needs git 2.29 or newer.

```bash
uv sync --all-packages   # install, versions pinned in uv.lock
uv run recon ingest      # load data/landing/core and data/landing/ledger
uv run recon run         # reconcile, print the summary, write output/<run_id>/results.csv
uv run pytest src        # tests
```

With Docker (needs Docker and `make` only): `make build`, `make run`, `make test`.

- Database: `data/warehouse/loan_reconciliation.duckdb`.
- Other files: `uv run recon ingest --directory some/folder`, with `core/` and `ledger/` inside.

### Connect the MCP server (GitHub Copilot in VS Code)

1. Run `make run` once, so the image and the results exist.
2. Open the repo in VS Code. The config is in `.mcp.json`.
3. Command Palette (`Cmd+Shift+P`) → **MCP: List Servers** → `warehouse` → start.

If `warehouse` is not listed, create `.vscode/mcp.json`:

```json
{
  "servers": {
    "warehouse": {
      "type": "stdio",
      "command": "docker",
      "args": ["compose", "run", "--rm", "-T", "mcp_server"]
    }
  }
}
```

## Requirements

| Brief | Where |
|---|---|
| R1 CLI | `cli.py`: `recon ingest`, `recon run` |
| R1 business rules | `sql/normalize.sql` (normalization, fingerprint), `sql/reconcile.sql` (status, mismatched fields) |
| R1 `recon_result` table | `sql/schema.sql` |
| R1 `results.csv`, sorted by `loan_id` | `reconcile.py`, `export_csv` |
| R1 summary per status | `cli.py`, `run` |
| R2 tests | `tests/test_rules.py` (business rules), `test_sql.py`, `test_ingest.py`, `test_cli.py` |
| R3 logging | `ingest.py`, `reconcile.py`: files loaded, rows, bad values, summary per run |
| R4 README | this file |
| O1 HTTP API | not done, see production notes |
| O2 Docker | two Dockerfiles, `compose.yaml`, `Makefile` |
| O3 Ask the data | MCP server in `src/webapps/mcp_server`, guardrail `guard.py`, `validate_sql`. No `recon ask` or `FakeLLM`, see choices |
| O4 hygiene | black, ruff, mypy, pytest in `.pre-commit-config.yaml`; CI in `.github/workflows` |

## Assumptions

- The latest core and ledger files are from the same day. The files have no date, so I can't check it.
- A file is loaded once, identified by the SHA-256 of its content, not its name (`ingest.py`). "Latest" = last loaded (`reconcile.py`, `latest_file`).
- An unreadable number or date is reported in `dq_issue` and the loan becomes `MISMATCH`, even if both sides have the same bad value (`flag_invalid` in `normalize.sql`).
- A row without `loan_id` is reported in `dq_issue` and left out of the results.
- A `loan_id` twice in one file is a `DUPLICATE`, even if the rows are identical.
- `loan_id` is shown trimmed and in upper case.

## Choices

- ** Processing in SQL in DuckDB, not Python:** DuckDB query engine is much more efficient than raw Python. So loading, converting, hashing and comparing all run in DuckDB. Python only starts the steps and logs. The rules are in `normalize.sql` and `reconcile.sql`.
- **Raw data kept as text** (`schema.sql`)
- **Exact decimals, not floats** (`to_decimal` in `normalize.sql`): half-up rounding must be exact.
- **All or nothing** (`transaction` in `db.py`): a failed load or run leaves nothing half written.
- **MCP server instead of `recon ask`:** any AI client can use it with its own model, so I have no LLM code and no `FakeLLM` to maintain.
- **The model never touches the database directly:**
  - `validate_sql` (`guard.py`): one `SELECT`, only listed tables, at most 100 rows.
  - The connection (`server.py`, `connect`) is read-only, can't open files, and stops after 10 s.
  - The raw tables are hidden, because they contain customer names.

## Production notes

- **Late or missing file:** one landing folder per date, pair the files on it, don't start if one is missing.
- **Reruns:** today the same files can be reconciled many times. I'd add a signature in a run metadata table.
- **Concurrency:** DuckDB allows one writer, so an open DBeaver blocks a run. I'd use Parquet/Iceberg (or Delta) on blob storage ( Buckets).
- **Scale (50M rows/day):** normalization is a view, recomputed at each read. I'd partition the raw data by load date and store it as a table if read often.
- **File ids:** today Python hashes each file. I'd prefer to have the id in a metadata table filled upstream when the file lands.
- **Scheduling:** an orchestrator like Airflow to start the jobs when we see fit ( cron? on file arrivals?)
- **Monitoring:** row counts, results per status and bad values are logged. I could them per run and alert when mismatches jump, a file is much smaller than usual, or a run fails.
- **Secrets:** none today. I'd connect tools with Entra ID identities and least privilege, not passwords or keys.
- **CI/CD:** CI runs lint, types and tests on each push. I'd add building the image, deploying to test, then to production after approval.
- **HTTP API (O1):** one internal API with defined queries, a route per use (dashboards, analysts), that other pipelines can plug into.
- **AI access:** DuckDB has no users, so the allowed tables are in my code. I'd give the model its own read-only database user and log every query and prompts to evaluate its query writting and intents. The guardrail checks safety but not correctness, so I'd also test the model on questions with known answers.
