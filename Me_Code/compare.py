import pandas as pd

text_cols = {"GEOID": str, "county": str}

mine = pd.read_csv("my_acs_tracts.csv", dtype=text_cols)
original = pd.read_csv("../Data/processed/acs_tracts.csv", dtype=text_cols)

print("Same columns:", list(mine.columns) == list(original.columns))
print("Same number of rows:", len(mine) == len(original))
print("Identical:", mine.equals(original))