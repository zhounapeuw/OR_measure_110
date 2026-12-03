# Oregon Measure 110 — Drug Use & Medicaid Analysis

Analysis of drug-related outcomes in Oregon around Measure 110 (drug
decriminalization, effective 2021-02-01) and its partial rollback under
HB 4002 (effective 2024-09-01).

**[Project write-up: results & dashboards](https://zhounapeuw.github.io/OR_measure_110/)** · [methods](https://zhounapeuw.github.io/OR_measure_110/methods.html)

![Fentanyl & meth overdose death rates](docs/img/overdose_deaths_quarterly.png)

## Pipeline

```
raw files (data/)  →  Python loaders  →  PostgreSQL (staging → marts)  →  Tableau
```
Python loaders extract and clean the raw source files into Oregon-only
staging CSVs; PostgreSQL does all the transformation/analysis SQL.
Resulting tables can be loaded into Tableau Desktop over a live connection.

## Data sources

| Folder | Source | What it is | Cadence |
|--------|--------|------------|---------|
| `data/sdud/` | Medicaid State Drug Utilization Data (CMS) | Prescriptions reimbursed by Medicaid, per drug | Quarterly, 2018–2025 |
| `data/cdc_wonder/` | CDC WONDER Multiple Cause of Death | Oregon overdose deaths by drug category + population | Monthly deaths, annual population, 2018–2024 |
| `data/CCO/` | Oregon Health Authority CCO Metrics | Quality metrics by CCO and county, incl. SUD treatment initiation & engagement | Annual, 2011–2024 (SUD 18+ from 2019) |
| `data/SAMHSA/` | SAMHSA N-SUMHSS | Treatment-facility surveys (staged only, not used in the write-up) | Annual, 2021–2024 |


## Project layout

```
loaders/               # thin Python extract/clean -> staging CSVs
  load_sdud.py         #   SDUD: filter to Oregon, combine 8 years
  load_cdc.py          #   CDC deaths + population
sql/                   # PostgreSQL transformation & analysis SQL (run in name order)
  00_create_tables.sql #   create + load the source tables from staging CSVs
  10_overdose_rate.sql #   mart_overdose_rate (deaths per 100k by drug/year)
  20_rx_by_class.sql   #   mart_rx_by_class (MOUD/naloxone Rx per quarter)
staging/               # Oregon-only staging CSVs (git-ignored; recreate via loaders)
data/                  # raw source files (git-ignored): sdud, cdc_wonder, MMA_enrollment, SAMHSA
explore.ipynb          # exploration notebook (charts)
```
