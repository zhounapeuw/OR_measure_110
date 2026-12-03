"""
Takes the CDC WONDER exports (Oregon overdose deaths for each drug, and Oregon population), drops the footer text, and
saves two csvs for postgres.

The exports aren't clean tables: there are notes in the footer, the Deaths column mixes numbers with the word "Suppressed",
the drug is only in the filename, and the population .xls is actually a tab-delimited text file.

Input
-----
data/cdc_wonder/OR overdose deaths*.csv
    6 files, one per drug category (multiple cause of death, monthly, 2018 through latest provisional month).
    Columns: Notes, Year, Year Code, Month, Month Code (eg. "2024/07"), Deaths (count, or "Suppressed" for 1-9),
    Population / Crude Rate / 95% CI (all "Not Applicable" for monthly data, so not used)

data/cdc_wonder/*population*.xls
    One row per year (2018-2024). Columns: Notes, Year, Year Code, Deaths (all causes), Population, Crude Rate + 95% CI.
    Only Year Code and Population are used

Output
------
staging/overdose_deaths.csv
    One row per drug and month (~612 rows). Columns: drug, year, month, is_suppressed, deaths_known (blank if suppressed)

staging/population.csv
    One row per year. Columns: year, population

Notes
-----
Suppressed months are flagged and not dropped so that SQL can estimate low/high bounds (1-9 deaths) later

Usage: python loaders/load_cdc.py  (with measure_110 env active)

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

DEATHS_GLOB = "data/cdc_wonder/OR overdose deaths*.csv"
POP_GLOB = "data/cdc_wonder/*population*.xls"
DEATHS_OUT = "staging/overdose_deaths.csv"
POP_OUT = "staging/population.csv"

# part of filename and its corresponding drug label; goes in order and takes the first match
DRUG_BY_FILENAME = [
    ("cocaine", "cocaine"),
    ("psychostim_meth", "methamphetamine"),
    ("heroin", "heroin"),
    ("methadone", "methadone"),
    ("other_opioids", "rx_opioids"),
    ("other_synth_narc", "synthetic_opioids_fentanyl"),
]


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


def drug_from_filename(name: str) -> str:
    """
    Grabs drug label from the WONDER filename using DRUG_BY_FILENAME. Returns "unknown" if nothing matches
    """
    n = name.lower()
    for fragment, drug in DRUG_BY_FILENAME:
        if fragment in n:
            return drug
    return "unknown"


##### OVERDOSE DEATHS: combine the 6 drug files into one table

death_files = sorted(glob.glob(DEATHS_GLOB))
if not death_files:
    raise FileNotFoundError(f"no files match {DEATHS_GLOB}")

parts = []
for path in death_files:
    df = pd.read_csv(path, dtype=str, engine="python", on_bad_lines="skip")
    # data rows have a month code like 2024/07; footer rows do not, so they get dropped
    df = df[df["Month Code"].astype(str).str.match(r"^\d{4}/\d{2}$", na=False)].copy()
    df["drug"] = drug_from_filename(os.path.basename(path))
    df["year"] = df["Year Code"].str.strip().astype(int)
    df["month"] = df["Month Code"].str.split("/").str[1].astype(int)
    df["is_suppressed"] = df["Deaths"].eq("Suppressed")
    df["deaths_known"] = pd.to_numeric(df["Deaths"], errors="coerce").astype("Int64")
    parts.append(df[["drug", "year", "month", "is_suppressed", "deaths_known"]])

deaths = pd.concat(parts, ignore_index=True)
deaths.to_csv(DEATHS_OUT, index=False)
print(f"overdose_deaths.csv: {len(deaths):,} rows across {deaths['drug'].nunique()} drugs")

##### POPULATION

# note: file is tab-delimited even though the extension is .xls
pop = pd.read_csv(find_one(POP_GLOB), sep="\t", dtype=str, engine="python", on_bad_lines="skip")
# same as above, drop footer rows (no 4-digit year code)
pop = pop[pop["Year Code"].astype(str).str.match(r"^\d{4}$", na=False)].copy()
pop["year"] = pop["Year Code"].str.strip().astype(int)
pop["population"] = pop["Population"].str.strip().astype(int)
pop[["year", "population"]].to_csv(POP_OUT, index=False)
print(f"population.csv: {len(pop)} rows ({pop['year'].min()}-{pop['year'].max()})")
