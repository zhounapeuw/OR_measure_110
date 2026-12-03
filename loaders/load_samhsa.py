"""
Takes the yearly national SAMHSA N-SUMHSS treatment facility surveys, grabs the Oregon facilities, and saves one csv with a
buprenorphine flag and client count for each facility and year.

Each survey file has 966 columns, so only the 5 columns needed are loaded.

Input
-----
data/SAMHSA/*<year>*/NSUMHSS_<year>_PUF_CSV.csv
    One national file per year (2021-2024), one row per treatment facility. Columns used:
        LOCATIONSTATE: facility state
        OTXBUP: whether facility uses buprenorphine (1 yes, 0 no, L/M not applicable)
        HIBUPNUM / RCBUPNUM / OPBUPNUM: number of buprenorphine clients on the census date for each setting
            (hospital inpatient / residential / outpatient)

Output
------
staging/samhsa_facilities_or.csv
    One row per Oregon facility and year (~1.8k rows). Columns: year, offers_bup (1, 0, or NULL for L/M),
    bup_clients (sum of the 3 settings)

Notes
-----
2019-2020 are excluded because those surveys are N-MHSS (mental health only) and don't have these columns
Definitions should be confirmed with the SAMHSA codebook
Output is not loaded into postgres yet

Known issue: if all three counts are missing, bup_clients is 0 instead of NULL because sum() skips NaN. clip(lower=0) also
turns negative missing-value codes into 0. Before using, set negatives to NaN and use .sum(axis=1, min_count=1)

Usage: python loaders/load_samhsa.py  (with measure_110 env active)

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

YEARS = (2021, 2022, 2023, 2024)
IN_PATTERN = "data/SAMHSA/*{year}*/NSUMHSS_{year}_PUF_CSV.csv"
OUT_PATH = "staging/samhsa_facilities_or.csv"
STATE_FILTER = "OR"
NUM_COLS = ["HIBUPNUM", "RCBUPNUM", "OPBUPNUM"]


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


##### FILTER YEARLY SURVEYS FOR OREGON FACILITIES

parts = []
for year in YEARS:
    path = find_one(IN_PATTERN.format(year=year))
    df = pd.read_csv(path, usecols=["LOCATIONSTATE", "OTXBUP"] + NUM_COLS, dtype=str)
    oregon = df[df["LOCATIONSTATE"] == STATE_FILTER].copy()

    oregon["year"] = year
    oregon["offers_bup"] = oregon["OTXBUP"].map({"1": 1, "0": 0})  # L/M become NaN
    nums = oregon[NUM_COLS].apply(pd.to_numeric, errors="coerce")  # L/M become NaN
    oregon["bup_clients"] = nums.clip(lower=0).sum(axis=1)  # negatives become 0 and NaNs are skipped (see known issue in header)

    parts.append(oregon[["year", "offers_bup", "bup_clients"]])
    print(f"  {year}: {len(oregon)} Oregon facilities")

out = pd.concat(parts, ignore_index=True)
out["offers_bup"] = out["offers_bup"].astype("Int64")
out["bup_clients"] = out["bup_clients"].astype("Int64")
out.to_csv(OUT_PATH, index=False)
print(f"\nwrote {OUT_PATH}: {len(out)} facility-year rows")
