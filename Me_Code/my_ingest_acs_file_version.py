# my_ingest_acs.py - written by Aleema
# This script will read the data from every census tract in Colorado and organized and clean it up.

import pandas as pd

census = pd.read_csv(
    "../Data/raw/acs_2024_tracts_raw.csv",
dtype={"state": str, "county": str, "tract": str},
)

print(census.shape)
print(census.columns)

# Dictionary part to switch country codes into friendly names:
VARIABLES = {
    "B01001_001E": "people_total",
    "B01001_003E": "m_under5",
    "B01001_004E": "m_5to9",
    "B01001_005E": "m_10to14",
    "B01001_006E": "m_15to17",
    "B01001_027E": "f_under5",
    "B01001_028E": "f_5to9",
    "B01001_029E": "f_10to14",
    "B01001_030E": "f_15to17",
    "B19013_001E": "median_household_income",
    "B25003_001E": "homes_total",
    "B25003_003E": "homes_rented"
}

print(len(VARIABLES))
census = census.rename(columns=VARIABLES)
# GEOID = state (2 digits) + county (3) + tract(6) = 11 digits
census["GEOID"] = census["state"] + census["county"] + census["tract"]
print(census["GEOID"].head(3))
print(census.columns)
print("--- Colorado totals ---")
for code, name in VARIABLES.items():
    total = census[name].sum()
    print(f"{name}: {total:,}")
print("--- GEOID checks ---")
print("All 11 digits:", census["GEOID"].str.len().eq(11).all())
print("Unique GEOIDs:", census["GEOID"].nunique())
original = pd.read_csv("../Data/processed/acs_tracts.csv", dtype={"GEOID": str})
print("Matches original:", (census["GEOID"] == original["GEOID"]).all())
print("--- Tracts with the strange income ---")
#print(census["median_household_income"].min())
#print(census["median_household_income"].max())
#print((census["median_household_income"]< 0).sum()) #Show how many tracts have a negative median number

strange = census["median_household_income"] < 0
census.loc[strange, "median_household_income"] = float("nan")

print("Average income (after):", census ["median_household_income"].mean())
print("Blank income:", census["median_household_income"].isna().sum())

print("--- Cleaning every column ___")
for col in VARIABLES.values():
    under = census[col] < 0
    census.loc[under, col] = float("nan")
    print(f"Sentinels:", census [col].isna().sum())
    #print((census["median_household_income"] == 250001).sum())
    kid_cols = ["m_under5", "m_5to9", "m_10to14", "m_15to17", "f_under5", "f_5to9", "f_10to14", "f_15to17"] #This is a list
    census["kids_under18"] = census[kid_cols].sum(axis=1)
    print("Kids under 18 in Colorado:", census["kids_under18"].sum())
census["pct_rented"] = (census["homes_rented"]/census["homes_total"] * 100).round(1)
print("Average percent rented:", census["pct_rented"].mean())
print("Blank percents:", census["pct_rented"].isna().sum())
keep = ["GEOID", "NAME", "county", "people_total", "kids_under18", "median_household_income", "homes_total", "homes_rented", "pct_rented"]
clean = census[keep]
clean.to_csv("my_acs_tracts.csv", index=False)
print("Saved my_acs_tracts.csv with", len(clean), "rows")