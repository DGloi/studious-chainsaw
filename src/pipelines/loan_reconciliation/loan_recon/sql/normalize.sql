-- Trim a value; empty becomes NULL (missing).
-- chr(160) and chr(8239) are non-breaking spaces, chr(9) is a tab: all become normal spaces first.
CREATE OR REPLACE MACRO clean(raw) AS
    nullif(trim(translate(raw, chr(160) || chr(8239) || chr(9), '   ')), '');

-- Ledger number style to standard: "1 500 000,00" -> "1500000.00".
-- Comma and dot are swapped, so "1.500" -> "1,500", which to_decimal then refuses.
CREATE OR REPLACE MACRO convert_ledger_number(raw) AS
    translate(replace(clean(raw), ' ', ''), ',.', '.,');

-- Text to an exact number, NULL if unreadable. DECIMAL, not float, so ROUND is exact half-up.
CREATE OR REPLACE MACRO to_decimal(txt) AS try_cast(txt AS DECIMAL(28, 10));

-- A value that is present but unreadable is flagged with its source and raw text,
-- so it can never equal the other side.
CREATE OR REPLACE MACRO flag_invalid(raw, parsed, source) AS
    CASE
        WHEN clean(raw) IS NOT NULL AND parsed IS NULL THEN '!INVALID:' || source || ':' || raw
        ELSE CAST(parsed AS VARCHAR)
    END;

-- SHA-256 of the five compared fields. Missing is written as \N, so two missing values are equal.
CREATE OR REPLACE MACRO compute_fingerprint(currency, principal, interest_rate, maturity_date, status) AS
    sha256(
        concat_ws(
            '|',
            coalesce(currency, '\N'),
            coalesce(principal, '\N'),
            coalesce(interest_rate, '\N'),
            coalesce(maturity_date, '\N'),
            coalesce(status, '\N')
        )
    );

CREATE OR REPLACE VIEW core_normalized AS
WITH converted AS (
    SELECT
        file_id,
        row_num,
        upper(clean(loan_id)) AS loan_id,
        upper(clean(currency)) AS currency,
        flag_invalid(principal, round(to_decimal(clean(principal)), 2), 'core') AS principal,
        flag_invalid(interest_rate, round(to_decimal(clean(interest_rate)), 4), 'core')
            AS interest_rate,
        flag_invalid(maturity_date, CAST(try_strptime(clean(maturity_date), '%Y-%m-%d') AS DATE), 'core')
            AS maturity_date,
        upper(clean(status)) AS status
    FROM raw_core
)
SELECT
    *,
    compute_fingerprint(currency, principal, interest_rate, maturity_date, status) AS fingerprint
FROM converted;

-- Same columns and formats as core_normalized. The rate is a fraction: * 100 gives percent.
CREATE OR REPLACE VIEW ledger_normalized AS
WITH converted AS (
    SELECT
        file_id,
        row_num,
        upper(clean(LoanRef)) AS loan_id,
        upper(clean(Ccy)) AS currency,
        flag_invalid(Outstanding, round(to_decimal(convert_ledger_number(Outstanding)), 2), 'ledger')
            AS principal,
        flag_invalid(Rate, round(to_decimal(convert_ledger_number(Rate)) * 100, 4), 'ledger')
            AS interest_rate,
        flag_invalid(Maturity, CAST(try_strptime(clean(Maturity), '%d.%m.%Y') AS DATE), 'ledger')
            AS maturity_date,
        upper(clean(State)) AS status
    FROM raw_ledger
)
SELECT
    *,
    compute_fingerprint(currency, principal, interest_rate, maturity_date, status) AS fingerprint
FROM converted;

-- One row per data-quality problem: unreadable values and rows without a loan_id.
CREATE OR REPLACE VIEW dq_issue AS
WITH all_rows AS (
    SELECT 'core' AS source, * FROM core_normalized
    UNION ALL
    SELECT 'ledger' AS source, * FROM ledger_normalized
)
SELECT source, file_id, row_num, loan_id, field, value AS issue
FROM all_rows
UNPIVOT (value FOR field IN (principal, interest_rate, maturity_date))
WHERE value LIKE '!INVALID:%'
UNION ALL
SELECT source, file_id, row_num, loan_id, 'loan_id', 'missing key, row not reconciled'
FROM all_rows
WHERE loan_id IS NULL;
