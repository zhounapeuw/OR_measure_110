"""
Takes the yearly national SDUD files (State Drug Utilization Data from CMS; Medicaid outpatient prescriptions), grabs the
Oregon rows, and saves them into one csv for postgres.

Streams line by line with the csv module because the national files are ~41M rows / 3.7 GB (too big to load with pandas).
The csv module also handles commas inside of quoted product names (eg. "Creon 6,00")

Input
-----
data/sdud/*.csv
    8 national files (2018-2025). Each row is a drug package (NDC) x state x quarter x utilization type
    (FFSU = fee-for-service, MCOU = managed care). 15 columns:
        ids: Utilization Type, State, NDC, Labeler Code, Product Code, Package Size
        time: Year, Quarter
        drug: Product Name (truncated to 10 characters and padded with spaces)
        volume: Units Reimbursed (quantity dispensed), Number of Prescriptions (fills)
        money: Total / Medicaid / Non Medicaid Amount Reimbursed
        flag: Suppression Used (true means counts < 11 and the numbers are blank)

Output
------
staging/sdud_or.csv
    Same 15 columns, only Oregon rows (~753k). ~54% of rows are suppressed (blank numeric fields)

Notes
-----
Rows are copied as is; type conversion and cleaning happen in SQL

Usage: python loaders/load_sdud.py  (with measure_110 env active)

"""

import csv
import glob
import os
from pathlib import Path

##### SETUP

# set working directory to project root (one level above loaders/)
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
Path("staging").mkdir(exist_ok=True)

IN_GLOB = "data/sdud/*.csv"
OUT_PATH = "staging/sdud_or.csv"
STATE_FILTER = "OR"

##### FILTER YEARLY FILES FOR OREGON

source_files = sorted(glob.glob(IN_GLOB))  # grab yearly csv files in order
if not source_files:
    raise FileNotFoundError(f"no files match {IN_GLOB}")

kept = 0
first_header = None

with open(OUT_PATH, "w", newline="", encoding="utf-8") as fout:
    # initialize output csv
    writer = csv.writer(fout)

    for path in source_files:
        with open(path, newline="", encoding="utf-8") as fin:
            reader = csv.reader(fin)
            header = next(reader)  # first row is the column names
            state_idx = header.index("State")  # index of the state column
            if first_header is None:
                first_header = header
                writer.writerow(header)  # only write header once in the output file
            elif header != first_header:  # columns would silently misalign in the combined file
                raise ValueError(f"{os.path.basename(path)}: columns differ from the first file")
            # go through each row and keep the ones from the state of interest
            for row in reader:
                if len(row) > state_idx and row[state_idx] == STATE_FILTER:  # length check skips blank lines
                    writer.writerow(row)
                    kept += 1
        print(f"  processed {os.path.basename(path)} (Oregon rows so far: {kept:,})")

print(f"\nwrote {OUT_PATH}: {kept:,} Oregon rows")
