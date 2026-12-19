# Loan reconciliation

## How to run

I use Python 3.12 and [uv](https://docs.astral.sh/uv/) (`pip install uv`). All commands run from the repo root.

```bash
uv sync --all-packages   # install, versions pinned in uv.lock
uv run recon ingest      # load the files from data/landing/core and data/landing/ledger
uv run recon run         # reconcile and print the summary
uv run pytest src        # run the tests
```

- The results are in `output/<run_id>/results.csv`.
- The database is `data/warehouse/loan_reconciliation.duckdb`.
- To load other files: `uv run recon ingest --directory some/folder`, with a `core/` and a `ledger/` subfolder.

Or with Docker. This needs Docker and `make`, but not Python or uv:

```bash
make build   # build the image
make run     # ingest and reconcile
make test    # run the tests
```

The repo uses git's SHA-256 format, so cloning needs git 2.29 or newer.

## Design decisions

- **DuckDB does the heavy work, not Python:** reading the files, converting, hashing and comparing the rows all run as SQL inside the DuckDB engine, which is compiled and uses all CPU cores. Python only starts the steps, passes the file ids and logs. No row goes through a Python loop.
- **Rules in SQL:** the business rules are in two files, `normalize.sql` and `reconcile.sql`. It needs no server, and most of it would carry over to a cloud warehouse.
- **Raw data kept as text:** I load every value as received and convert it later, so a bad value never stops the load and I can always show what the source sent.
- **Exact decimals, not floats:** half-up rounding must be exact. `125000.125` has to become `125000.13`.
- **Match on `loan_id`, compare with the fingerprint:** `loan_id` pairs the rows and the fingerprint decides if they are equal. I only compare field by field to explain a mismatch.
- **One view per source:** each view translates its own format, so the comparison doesn't need to know where the data came from.
- **All or nothing:** each load and each run is one transaction, so a failure leaves nothing half written.

## Assumptions

- I assume each file is a full export of one system, not only the changes.
- I assume the latest core and ledger files belong to the same day. The files carry no date, so I can't check it.
- I load the same file only once. I compare the content, not the name. "Latest" means the last one I loaded.
- If I can't read a number or a date (e.g. `abc` as principal), I report it in `dq_issue` and the loan becomes a `MISMATCH`, even if both files have the same bad value.
- If a row has no `loan_id`, I report it in `dq_issue` and leave it out of the results.
- If a `loan_id` appears twice in one file, I report a `DUPLICATE` even when the rows are identical.
- I show `loan_id` trimmed and in upper case in the results.

## Production notes

- **Late or missing file:** today I could compare a new core file with an old ledger file. I would use one landing folder per date, pair the files on it, and not start if one is missing.
- **Reruns:** I can reconcile the same files many times. To avoid that, I could add a signature in a run metadata table, linked to the results by a foreign key.
- **More than two files:** my `recon_run` table has one column per source. I would use a separate table with one row per file used in a run.
- **Concurrency:** DuckDB allows one writer, an open DBeaver blocks my run. I prefer running Parquet/Iceberg ( or delta) on blob storage.
- **Scale (50M rows/day):** my normalization is a view, recomputed at each read. I would partition the raw data by load date or anything fitting, and store it as a table if it is read often.
- **File ids:** today Python hashes each file to get its id. I would have the id in a metadata table filled upstream when the file lands, and the pipeline would only read it.
- **Scheduling:** I would start the run when both files of the day have arrived, with an orchestrator like Airflow, and alert if one is still missing at a set time.
- **Monitoring:** I already log row counts, results per status and bad values. I would store them per run and alert when mismatches jump, a file is much smaller than usual, or a run fails.
- **Secrets:**
- **CI/CD:** CI already runs lint, types and tests on each push. I would add a step that builds the Docker image, deploys it to a test environment, and then to production after approval.
