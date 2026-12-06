# Loan Portfolio Risk Analysis

Which credit-grade and maturity segments have the highest observed charge-off rates, and what share of originated dollars do they represent?

**Demo result** — Grade E at 60 months had a **35.8% charge-off rate** across 95 resolved loans and represented **2.2% of originated dollars** in the resolved cohort. The demo uses synthetic data. The project shows how a credit-risk analyst can review outcome rates alongside origination volume and sample size.

![Horizontal bar chart of simulated charge-off rates by credit grade and loan term](output/charge-off-rates.svg)

[Open the dashboard file](output/dashboard.html) locally in any modern browser. Filter by loan term to compare grade-level performance. Each row shows the number of resolved loans, the charge-off rate, and the original principal represented by that segment. Download the repository to use the interactive term filter.

## Reproduce the analysis

Requires Python 3.9+ with its standard SQLite module. Git is optional for running the analysis.

```powershell
python build.py
```

To analyze a real LendingClub extract, download an accepted-loans CSV or CSV.GZ from [All Lending Club loan data](https://www.kaggle.com/datasets/wordsforthewise/lending-club) and run:

```powershell
python build.py --input data/raw/accepted_2007_to_2018Q4.csv.gz --out output/real
```

The import reads loan-level CSV rows. It accepts `grade`, `loan_status`, `term` (or `term_months`), and `loan_amnt` (or `loan_amount`). Valid inputs use grades A–G, terms of 36 or 60 months, and positive whole-dollar amounts up to $1 million. The script expects one row per loan. Keep raw files under the ignored `data/raw/` path and review any real-data output before publishing.

## Findings from the synthetic run

- 5,020 of 6,000 simulated loans had a resolved outcome. 707 were charged off (14.1%) and the resolved cohort represented $90.22 million in originated dollars.
- Grade E at 60 months led segments with at least 50 loans. Grade G at 60 months had a higher raw rate (40.9%), based on 22 loans.
- Grade B at 36 months accounted for the largest amount share (18.8%) and had an 8.7% charge-off rate.

## Method

- **Cohort** — Only `Fully Paid` and `Charged Off` loans enter the metrics. The build reports valid unresolved rows and invalid rows separately.
- **Charge-off rate** — Number of charged-off loans divided by the number of resolved loans in the segment.
- **Originated amount** — Sum of the original principal amounts for loans in the segment. Amount share divides it by original principal across all resolved loans.
- **Small samples** — The dashboard flags segments below 50 loans and excludes them from the highest-rate finding.
- **Validation** — The build reconciles segment counts, charged-off counts, and originated dollars to the loan-level input and checks that amount shares sum to 100%.

The simulation deliberately raises outcome risk across grades and for 60-month loans. Its findings describe those assumptions. With real data, the resolved-only denominator can overrepresent early resolutions, especially for recent vintages and longer terms. Charge-off rate measures outcomes in this cohort and originated dollars measure original principal. These metrics do not estimate expected loss, current exposure, or a causal effect of maturity.

## Files

| Path | Purpose |
|---|---|
| `analysis.sql` | SQLite CTEs for the eligible cohort and segment KPIs |
| `build.py` | Demo generation, CSV import, validation and export |
| `dashboard.template.html` | Single-page dashboard template |
| `output/` | Dashboard, chart, Excel-compatible CSV and reconciliation summary |

## CV entry

*Built a reproducible SQL and Python credit portfolio dashboard segmenting 5,020 simulated loans by credit grade and maturity, with validated charge-off rates and originated-amount shares.*
