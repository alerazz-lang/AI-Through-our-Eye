import pandas as pd

tracts = pd.read_csv("../Data/processed/tracts_scores.csv",
                     dtype={"GEOID": str, "county": str})

denver = tracts["county"] == "031"
print("Denver, miles to a 230 kV line:", tracts.loc[denver, "dist_line_230kv_mi"].median())
print("All Colorado:", tracts["dist_line_230kv_mi"].median())

import geopandas as gpd

lines = gpd.read_file("../Data/raw/co_transmission_lines.geojson")
print("Line.segments:", len(lines))
print(lines["status"].value_counts())

in_service = ~(lines["status"].astype(str).str.upper().isin(["INACTIVE", "UNDER CONSTRUCTION"]))
print(lines.loc[in_service, "status"].value_counts())

big = lines["voltage"] >= 230
print(lines.loc[big, "status"].value_counts())