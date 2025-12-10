# generate_claim_limit.py
# Adds or updates a Claim_Limit column in your existing CSV.
# It keeps the same filename and writes the CSV back (in-place).

import pandas as pd
import numpy as np
from pathlib import Path

CSV_PATH = Path("life_claims_dataset.csv")  # keep same filename as you asked

if not CSV_PATH.exists():
    raise FileNotFoundError(f"{CSV_PATH} not found. Put the CSV in the project folder and re-run.")

df = pd.read_csv(CSV_PATH)

# If Sum_Assured is missing, we will set Claim_Limit to Sum_Assured (safe fallback).
# We'll generate Claim_Limit randomly but realistically using Cause_of_Claim and Policy_Type.
def calc_claim_limit(row):
    sa = row.get("Sum_Assured", np.nan)
    if pd.isna(sa) or sa == 0:
        return 0
    cause = str(row.get("Cause_of_Claim", "")).lower()
    ptype = str(row.get("Policy_Type", "")).lower()

    # base multiplier ranges by cause
    if "accident" in cause:
        low, high = 0.70, 0.95
    elif "critical" in cause or "critical illness" in cause:
        low, high = 0.60, 0.90
    elif "natural" in cause or "natural death" in cause:
        low, high = 0.50, 0.85
    else:
        low, high = 0.55, 0.90

    # small policy type tweak
    if "life" in ptype:
        low += 0.02
        high += 0.03

    # deterministic-ish random generator per row for reproducibility
    seed = 0
    if "Policy_Number" in row and pd.notna(row["Policy_Number"]):
        seed = sum(ord(ch) for ch in str(row["Policy_Number"]))
    seed = (seed + int(row.name)) % (2**32)
    rng = np.random.RandomState(seed)
    mult = rng.uniform(low, high)
    limit = int(round(sa * mult))
    # Ensure limit is at least 10% and no more than sum_assured
    limit = max(int(sa * 0.1), min(limit, int(sa)))
    return limit

# Create or overwrite Claim_Limit column
df["Claim_Limit"] = df.apply(calc_claim_limit, axis=1)

# Save back to same file (overwrite)
df.to_csv(CSV_PATH, index=False)
print(f"Updated CSV saved to {CSV_PATH} with Claim_Limit column. Preview:")
print(df.head(8).to_string(index=False))