-- One row per loan and source, with the number of times the loan appears (copies).
-- Rows without a key are in dq_issue instead.
WITH core AS (
    SELECT *, count(*) OVER (PARTITION BY loan_id) AS copies
    FROM core_normalized
    WHERE file_id = $core_file_id AND loan_id IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY loan_id ORDER BY row_num) = 1
),
ledger AS (
    SELECT *, count(*) OVER (PARTITION BY loan_id) AS copies
    FROM ledger_normalized
    WHERE file_id = $ledger_file_id AND loan_id IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY loan_id ORDER BY row_num) = 1
),
-- One status per loan: the first true condition wins.
classified AS (
    SELECT
        coalesce(c.loan_id, l.loan_id) AS loan_id,
        CASE
            WHEN c.copies > 1 OR l.copies > 1 THEN 'DUPLICATE'
            WHEN l.loan_id IS NULL THEN 'MISSING_IN_LEDGER'
            WHEN c.loan_id IS NULL THEN 'MISSING_IN_CORE'
            WHEN c.fingerprint = l.fingerprint THEN 'MATCH'
            ELSE 'MISMATCH'
        END AS status,
        c,
        l
    FROM core AS c
    FULL JOIN ledger AS l ON c.loan_id = l.loan_id
)
-- Same column order as the recon_result table.
SELECT
    $run_id AS run_id,
    loan_id,
    status,
    CASE
        WHEN status = 'MISMATCH' THEN concat_ws(
            ';',
            CASE WHEN c.currency IS DISTINCT FROM l.currency THEN 'currency' END,
            CASE WHEN c.principal IS DISTINCT FROM l.principal THEN 'principal' END,
            CASE WHEN c.interest_rate IS DISTINCT FROM l.interest_rate THEN 'interest_rate' END,
            CASE WHEN c.maturity_date IS DISTINCT FROM l.maturity_date THEN 'maturity_date' END,
            CASE WHEN c.status IS DISTINCT FROM l.status THEN 'status' END
        )
    END AS mismatched_fields,
    CASE WHEN status <> 'DUPLICATE' THEN c.fingerprint END AS core_fingerprint,
    CASE WHEN status <> 'DUPLICATE' THEN l.fingerprint END AS ledger_fingerprint
FROM classified
