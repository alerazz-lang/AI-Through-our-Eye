# my_ingest_acs.py - written by me
# This script will read the data from every census tract in Colorado and organizes and clean it up.

#---------- STEP 1: Tools and API Key ----------
import pandas as pd
import os
import sys
import requests
API_KEY = os.environ.get("CENSUS_API_KEY")
if not API_KEY:
    sys.exit("No key found. Run: export CENSUS_API_KEY=\"your-key\"")
#The files are stored in my finder and therefore to access them I must get to the Terminal to access them
 
#---------- STEP 2: What to ask the Censu for ----------    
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
URL = "https://api.census.gov/data/2024/acs/acs5"
params = {
    "get": "NAME," + ",".join(VARIABLES.keys()),
    "for": "tract:*",
    "in": "state:08",
    "key": API_KEY
}
#This dictionary makes sure that all the numbers turn into friendly names I can use when coding

#---------- STEP 3: Asking the Census for data ----------
print("Asking the Census for every Colorado tract...")
response = requests.get(URL, params=params, timeout=60)

if response.status_code != 200:
    print(response.text[:500])
    sys.exit("The Census didn't answer. Check your key.")
    
rows = response.json()
census = pd.DataFrame(rows[1:], columns=rows[0])
census.to_csv("../Data/processed/acs_raw.csv", index=False)
print("Got", len(census), "tracts")
#Asks for data and makes sure the stsudes code is 200. Saves the raw data so it can be used later

#---------- STEP 4: Renaming and building GEOIDs ----------
census = census.rename(columns=VARIABLES)
census["GEOID"] = census["state"] + census["county"] + census["tract"]
#print(census.columns)
print("--- GEOID checks ---")
print("All 11 digits:", census["GEOID"].str.len().eq(11).all())
print("Unique GEOIDs:", census["GEOID"].nunique())
print("--- Cleaning every column ___")
for col in VARIABLES.values():
    census[col] = pd.to_numeric(census[col])
    under = census[col] < 0
    census.loc[under, col] = float("nan")
    print(f"{col}:", census [col].isna().sum())
#GEOID is important since it identifies the specific counties and towns of Colorado    
    
    
kid_cols = ["m_under5", "m_5to9", "m_10to14", "m_15to17", "f_under5", "f_5to9", "f_10to14", "f_15to17"] #This is a list
census["kids_under18"] = census[kid_cols].sum(axis=1)
print("Kids under 18 in Colorado:", census["kids_under18"].sum())
census["pct_rented"] = (census["homes_rented"]/census["homes_total"] * 100).round(1)
print("Average percent rented:", census["pct_rented"].mean())
print("Blank percents:", census["pct_rented"].isna().sum())
under = census["homes_total"] < 0
census.loc[under, "pct_rented"] = float("nan")
keep = ["GEOID", "NAME", "county", "people_total", "kids_under18", "median_household_income", "homes_total", "homes_rented", "pct_rented"]
clean = census[keep]
clean.to_csv("../Data/processed/acs_tracts.csv", index=False)
print("Saved my_acs_tracts.csv with", len(clean), "rows")
print("Average income (after):", census ["median_household_income"].mean())
print("Blank income:", census["median_household_income"].isna().sum())