"""
ingest_power.py  -  Plugged In: Colorado
Downloads Colorado's high-voltage power lines and power plants. No account needed.

  Power lines:  federal transmission line map (HIFLD, 2022 version), hosted by the
                U.S. Department of Energy's National Energy Technology Laboratory
  Power plants: U.S. Energy Information Administration (EIA) power plant layer

How to run (from the plugged-in-colorado folder):
  python3 scripts/ingest_power.py

It creates:
  data/raw/co_transmission_lines.geojson
  data/raw/co_power_plants.geojson
  data/processed/co_power_plants.csv     <- easy to open in Excel or Google Sheets
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests

# The services we download from
LINES_URL = ("https://arcgis.netl.doe.gov/server/rest/services/Hosted/"
             "Energy_Transition_Atlas_493d6/FeatureServer/18/query")
PLANTS_URL = ("https://services2.arcgis.com/FiaPA4ga0iQKduv3/ArcGIS/rest/services/"
              "Power_Plants_in_the_US/FeatureServer/0/query")

# A box around Colorado: west, south, east, north (longitude/latitude).
# Lines that cross the border are included, which helps near the state edges.
COLORADO_BOX = "-109.06,36.99,-102.04,41.01"


def download_in_box(url, label, page_size=1000):
    """Ask a map service for every feature inside the Colorado box, one page at a time."""
    features = []
    offset = 0
    while True:
        params = {
            "where": "1=1",
            "geometry": COLORADO_BOX,
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "outSR": 4326,
            "resultOffset": offset,
            "resultRecordCount": page_size,
            "f": "geojson",
        }
        try:
            r = requests.get(url, params=params, timeout=120)
            r.raise_for_status()
            page = r.json()
        except Exception as e:
            sys.exit(f"Could not download {label}: {e}\nTry again in a few minutes. "
                     "If it keeps failing, copy this whole message and ask for help.")

        if "error" in page:
            sys.exit(f"The {label} service returned an error: {page['error']}")

        batch = page.get("features", [])
        features.extend(batch)
        print(f"  {label}: {len(features)} downloaded so far...")

        if len(batch) < page_size:
            break                      # last page
        offset += page_size
        time.sleep(0.5)                # be polite to the server

    return {"type": "FeatureCollection", "features": features}


def save_geojson(collection, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(collection, f)


# ---------------------------------------------------------------------------
# 1. Power lines
# ---------------------------------------------------------------------------
print("Downloading power lines (this can take a minute)...")
lines = download_in_box(LINES_URL, "power lines")
save_geojson(lines, "data/raw/co_transmission_lines.geojson")

line_props = pd.DataFrame([f["properties"] for f in lines["features"]])

# ---------------------------------------------------------------------------
# 2. Power plants
# ---------------------------------------------------------------------------
print("\nDownloading power plants...")
plants = download_in_box(PLANTS_URL, "power plants")

# The box also catches a few plants just over the border, so keep Colorado only.
plants["features"] = [
    f for f in plants["features"]
    if str(f["properties"].get("State", "")).strip().lower() in ("colorado", "co")
]
save_geojson(plants, "data/raw/co_power_plants.geojson")

plant_df = pd.DataFrame([f["properties"] for f in plants["features"]])
keep = ["Plant_Code", "Plant_Name", "Utility_Na", "City", "County", "PrimSource",
        "Install_MW", "Total_MW", "Latitude", "Longitude", "Period"]
plant_df = plant_df[[c for c in keep if c in plant_df.columns]]
Path("data/processed").mkdir(parents=True, exist_ok=True)
plant_df.to_csv("data/processed/co_power_plants.csv", index=False)

# ---------------------------------------------------------------------------
# 3. Quick checks - read these and make sure they look sensible
# ---------------------------------------------------------------------------
print("\n--- CHECKS: POWER LINES ---")
print(f"Line segments downloaded:   {len(line_props)}   (expect roughly 1,000 or more)")
if "volt_class" in line_props.columns:
    print("Lines by voltage class:")
    print(line_props["volt_class"].value_counts().to_string())
if "status" in line_props.columns:
    print("Lines by status:")
    print(line_props["status"].value_counts().to_string())

print("\n--- CHECKS: POWER PLANTS ---")
print(f"Colorado power plants:      {len(plant_df)}   (expect a few hundred)")
if len(plant_df) == 0:
    print("WARNING: no Colorado plants found. Ask for help before moving on.")
else:
    print("Plants by fuel type:")
    print(plant_df["PrimSource"].value_counts().to_string())
    print("\n5 biggest plants:")
    print(plant_df.sort_values("Total_MW", ascending=False)
          [["Plant_Name", "County", "PrimSource", "Total_MW"]].head().to_string(index=False))
    for name in ["Comanche", "Craig"]:
        found = plant_df["Plant_Name"].str.contains(name, case=False, na=False).any()
        print(f"Found {name}: {found}")

print("\nSaved:")
print("  data/raw/co_transmission_lines.geojson")
print("  data/raw/co_power_plants.geojson")
print("  data/processed/co_power_plants.csv")
print("Don't forget to add two rows to sources_log.csv!")
