# my_scores.py - written by me
# Turns the raw numbers for every Colorado census tract into 
#0-10 scores for the map ---> 10 always means good

import pandas as pd
import json

tracts = pd.read_csv("../Data/processed/tracts_scores.csv", dtype={"GEOID": str})
print(tracts.shape)





#List:
VALUES = [
    {"key": "grid", "label": "Power Line Access", "side": "pro", "column": "dist_line_230kv_mi", "higher_is": "worse", "meaning": "Data centers use many, many megawatts of power, so the closer an area is to a big power line means access to more power for the data centers"},
    
    {"key": "jobs", "label": "Local Workforce", "side": "pro", "column": "people_15mi", "higher_is": "better", "meaning": "Able-bodied workers being nearby is a great opportunity for people to get temporary jobs to build the data centers, therefore the more the better"},
    
    {"key": "clean", "label": "Solar & Wind Energy Nearby", "side": "pro", "column": "clean_mw_25mi", "higher_is": "better", "meaning": "Clean energy means that the power that data centers may use are more greener for the environment"},
    
    {"key": "water", "label": "Water Supply", "side": "con", "column": "drought", "higher_is": "worse", "meaning": "Areas that have higher risks of drought or lower percentages of water are places to avoid since data centers use up a lot water to cool their systems down"},
    
    {"key": "cool", "label": "Cooling Needs", "side": "con", "column": "cooling_degree_days", "higher_is": "worse", "meaning": "How hot the summers can get using statistics from NOAA cooling degree days. Hotter places need more power or water to keep the computers cool." },
    
    {"key": "homes", "label": "Distance from Homes & Schools", "side": "con", "column": "kids_15mi", "higher_is": "worse", "meaning": "Neighborhoods and schools may be disrupted due to excessive noise or power usage from data centers, so the farther in miles a data center is from these places the better"},
    
    {"key": "air", "label": "Air Quality", "side": "con", "column": "ozone", "higher_is": "worse", "meaning": "Data centers may emit more pollution in the atmosphere, so places that are already air polluted are not great fits for a data center" },
    
    {"key": "burden", "label": "Burdened Areas", "side": "con", "column": "es_score_pctl", "higher_is": "worse", "meaning": "Areas that are already struggling with aspects including income, housing and more may not have the means to handle more burden from housing a data center"},
]
print(len(VALUES))

for v in VALUES:
    col = v["column"]
    pct = tracts[col].rank(pct=True)
    if v["higher_is"] == "worse":
        n = tracts[col].notna().sum()
        flipped = 1 - pct + 1/n
    names = "my_" + v["key"]
    tracts[names] = (flipped.clip(0,1) * 10).round(1)
    original = "score_grid"
    same = tracts[names] + tracts[original]
    print(names, tracts["my_grid"].equals(tracts["score_grid"]))
by_geoid = tracts.set_index("GEOID")
            
    
with open("../game/values.json","w") as f:
    json.dump(VALUES, f, indent=2)
print("Saved game/values.json with", len(VALUES), "values")

with open("../game/tracts.geojson") as f:
    game_map = json.load(f)
    
for feature in game_map["features"]:
    props = feature["properties"]
    row = by_geoid.loc[props["GEOID"]]
    for v in VALUES:
        score = row["my_" + v["key"]]
        raw = row[v["column"]]
        if pd.isna(score) == True:
            score = None
        if pd.isna(raw) == True:
            raw = None
        else:
            score = float(score)
        score_name = "score_" + v["key"]
        props[score_name] = score
        props[v["column"]] = raw
        
with open("../game/tracts.geojson", "w") as f:
    json.dump(game_map, f, allow_nan=False)
print("Saved my scores into game/tracts.geojson")
