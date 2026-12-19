# Loan reconciliation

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
