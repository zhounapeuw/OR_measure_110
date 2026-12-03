"""
Takes two Oregon Health Authority (OHA) CCO Metrics workbooks and saves two csvs for postgres: all metrics for each CCO, and
county-level IET rates (Initiation & Engagement of SUD Treatment) for the tableau maps.

The workbooks have title rows above the header, percents saved as strings ("48.6%"), and "-" for missing values.

Input
-----
data/CCO/*Overall Population*.xlsx, sheet 'Data' (~9.6k rows)
    One row per metric x CCO x measurement year (85 metrics, 16 CCOs + 'CCO statewide', 2011-2024).
    Columns used: Measurement year, Rate type, Metric abbrv., Metric name, CCO name, Service rate, Denominator, Benchmark.
    Columns not used: change from prior year, improvement target, data warnings

data/CCO/*Geographic Disparities*.xlsx, sheet 'Data' (~84k rows)
    Same metric x CCO x year rows, but broken out by geography: Breakout (County / Primary Care Service Area / Frontier,
    Rural, Urban) and Location

Output
------
staging/cco_metrics_overall.csv
    One row per metric x CCO x year. Columns: year, rate_type, metric_abbrev, metric_name, cco, service_rate (0-1),
    denominator (statewide only), benchmark (0-1)

staging/cco_county_iet.csv
    One row per county for the latest year. Columns: county, state, initiation, engagement (ages 18+, 0-1)

Notes
-----
Denominators are only given for 'CCO statewide' (member confidentiality); the others are '-' and become NULL
All metrics are kept here; SUD/IET metrics get selected in SQL

Usage: python loaders/load_cco.py  (with measure_110 env active)

"""

import glob
import os
from pathlib import Path

import pandas as pd

##### SETUP

# set working directory to project root (one level above loaders/)
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
Path("staging").mkdir(exist_ok=True)

# input/output files; see header for info on each
OVERALL_GLOB = "data/CCO/*Overall Population*.xlsx"
GEO_GLOB = "data/CCO/*Geographic Disparities*.xlsx"
OVERALL_OUT = "staging/cco_metrics_overall.csv"
COUNTY_OUT = "staging/cco_county_iet.csv"

# workbooks are in long format, so the "Metric abbrv." column says which metric each row is (85 total). Grab these two:
#   IET_INI_18 (initiation): adults 18+, % of new SUD diagnoses that got treatment within 14 days of diagnosis
#   IET_ENG_18 (engagement): adults 18+, % of new SUD diagnoses with 2+ more visits/medication treatments within 34 days
#       of starting
IET_METRICS = {"IET_INI_18": "initiation", "IET_ENG_18": "engagement"}


##### HELPER FUNCTIONS

def find_one(pattern: str) -> str:
    """
    Finds the one file that matches the pattern. Errors out if there are zero or multiple matches, so the wrong file
    doesn't get loaded

    Parameters
    ----------
    pattern : string
        glob pattern relative to the project root

    Returns
    -------
    string
        path of the matching file

    """
    matches = glob.glob(pattern)
    if len(matches) != 1:
        raise FileNotFoundError(f"expected exactly 1 file for {pattern!r}, found {len(matches)}: {matches}")
    return matches[0]


def num(series: pd.Series) -> pd.Series:
    """
    Converts a column of messy excel cells to numbers.

    Parameters
    ----------
    series : pandas series
        Cells can be a number (0.417), a percent string ("48.6%"), or a dash/empty (OHA's placeholder for no value)

    Returns
    -------
    pandas series
        Numeric values, with dashes and empties as NaN

    Notes
    -----
    Only the % sign is removed ("48.6%" becomes 48.6), so divide by 100 afterwards to get a proportion

    """
    s = series.astype(str).str.replace("%", "", regex=False).str.strip()
    s = s.replace({"-": "", "nan": "", "": None})
    return pd.to_numeric(s, errors="coerce")


##### OVERALL POPULATION: every metric x CCO x year

# header=2 because the first two rows are a title and confidentiality note
overall = pd.read_excel(find_one(OVERALL_GLOB), sheet_name="Data", header=2)
# some excel headers have trailing spaces (eg. "CCO name "), which makes indexing by column name fail
overall.columns = [str(c).strip() for c in overall.columns]

# build output dataframe
out = pd.DataFrame({
    "year":          pd.to_datetime(overall["Measurement year"], errors="coerce").dt.year.astype("Int64"),
    "rate_type":     overall["Rate type"].astype(str).str.strip(),
    "metric_abbrev": overall["Metric abbrv."].astype(str).str.strip(),
    "metric_name":   overall["Metric name"].astype(str).str.strip(),
    "cco":           overall["CCO name"].astype(str).str.strip(),
    "service_rate":  num(overall["Service rate"]),
    "denominator":   num(overall["Denominator"]).astype("Int64"),
    "benchmark":     (num(overall["Benchmark"]) / 100.0),   # eg. 48.6% to 0.486
})
# drop rows without a metric name or year; note: astype(str) above turns NaN into the string "nan"
out = out[out["metric_name"].notna() & (out["metric_name"] != "nan") & out["year"].notna()]
out.to_csv(OVERALL_OUT, index=False)

print(f"wrote {OVERALL_OUT}: {len(out):,} rows | "
      f"{out['metric_abbrev'].nunique()} metrics | {out['cco'].nunique()} CCOs | "
      f"years {int(out['year'].min())}-{int(out['year'].max())}")

##### COUNTY-LEVEL IET: for tableau maps

# header is one row higher in this workbook
geo = pd.read_excel(find_one(GEO_GLOB), sheet_name="Data", header=1)
geo.columns = [str(c).strip() for c in geo.columns]
geo["year"] = pd.to_datetime(geo["Measurement year"], errors="coerce").dt.year
geo["rate"] = num(geo["Service rate"])
latest = int(geo["year"].max())

# each county has multiple CCOs, so use the "CCO statewide" row to get the county total (all members across CCOs)
county_rows = geo[(geo["Breakout"] == "County") & (geo["CCO name"] == "CCO statewide")
                  & (geo["year"] == latest) & geo["Metric abbrv."].isin(list(IET_METRICS))]
# pivot so each county is one row with a column for each metric (before this there are two rows per county), then rename
# the metric codes to be more interpretable
county = (county_rows.pivot_table(index="Location", columns="Metric abbrv.", values="rate")
                     .reset_index()
                     .rename(columns={"Location": "county", **IET_METRICS}))
county["state"] = "Oregon"
county = county[["county", "state", "initiation", "engagement"]]  # reorder to match postgres table columns
county.to_csv(COUNTY_OUT, index=False)
print(f"wrote {COUNTY_OUT}: {county['initiation'].notna().sum()} counties "
      f"with data (year {latest})")
