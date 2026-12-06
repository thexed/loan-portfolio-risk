WITH resolved AS (
    SELECT grade, term_months, loan_amount,
           CASE WHEN loan_status = 'Charged Off' THEN 1 ELSE 0 END AS charged_off
    FROM loans
    WHERE loan_status IN ('Fully Paid', 'Charged Off')
),
by_segment AS (
    SELECT grade, term_months,
           COUNT(*) AS loan_count,
           SUM(charged_off) AS charge_off_count,
           SUM(loan_amount) AS originated_usd
    FROM resolved
    GROUP BY grade, term_months
)
SELECT grade, term_months, loan_count, charge_off_count, originated_usd,
       1.0 * charge_off_count / loan_count AS charge_off_rate,
       1.0 * originated_usd / SUM(originated_usd) OVER () AS amount_share
FROM by_segment
ORDER BY grade, term_months;
