import pandas as pd

census = pd.read_csv("../Data/raw/acs_2024_tracts_raw.csv")

print(census.head())
numbers = (len(census))
people = (census["B01001_001E"].sum())

print(f"To sum it up, there are {numbers:,} of census tracts and {people:,} people in Colorado ")