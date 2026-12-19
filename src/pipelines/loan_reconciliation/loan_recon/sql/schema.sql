CREATE TABLE IF NOT EXISTS file_manifest (
    file_id         VARCHAR PRIMARY KEY,  -- SHA-256 of the file's bytes
    source          VARCHAR NOT NULL,     -- core | ledger
    file_name       VARCHAR NOT NULL,
    ingested_at_utc TIMESTAMP NOT NULL DEFAULT (current_timestamp AT TIME ZONE 'UTC')
);


CREATE TABLE IF NOT EXISTS raw_core (
    file_id       VARCHAR NOT NULL,
    row_num       BIGINT NOT NULL,
    loan_id       VARCHAR,
    customer_name VARCHAR,
    currency      VARCHAR,
    principal     VARCHAR,
    interest_rate VARCHAR,
    maturity_date VARCHAR,
    status        VARCHAR
);


CREATE TABLE IF NOT EXISTS raw_ledger (
    file_id     VARCHAR NOT NULL,
    row_num     BIGINT NOT NULL,
    LoanRef     VARCHAR,
    Customer    VARCHAR,
    Maturity    VARCHAR,
    Ccy         VARCHAR,
    Outstanding VARCHAR,
    Rate        VARCHAR,
    State       VARCHAR
);


CREATE TABLE IF NOT EXISTS recon_run (
    run_id         VARCHAR PRIMARY KEY,
    core_file_id   VARCHAR NOT NULL,
    ledger_file_id VARCHAR NOT NULL,
    created_at_utc TIMESTAMP NOT NULL DEFAULT (current_timestamp AT TIME ZONE 'UTC')
);


CREATE TABLE IF NOT EXISTS recon_result (
    run_id             VARCHAR NOT NULL,
    loan_id            VARCHAR NOT NULL,
    status             VARCHAR NOT NULL,
    mismatched_fields  VARCHAR,
    core_fingerprint   VARCHAR,
    ledger_fingerprint VARCHAR
);
