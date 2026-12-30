"""
add_power_and_drought.py  -  Plugged In: Colorado
Adds power and drought information to every census tract.

For each tract it calculates:
  dist_line_115kv_mi   miles to the nearest in-service power line of 115 kV or more
  dist_line_230kv_mi   miles to the nearest in-service power line of 230 kV or more
  dist_big_plant_mi    miles to the nearest power plant of 100 MW or more
  plant_mw_25mi        total power plant capacity (MW) within 25 miles
  clean_mw_25mi        solar + wind capacity (MW) within 25 miles
  severe_drought_pct   % of weeks the county spent mostly in severe drought or worse
                       (only if drought files are in data/raw)

Run (from the plugged-in-colorado folder):
  python3 scripts/add_power_and_drought.py

Reads:   data/processed/tracts_base.geojson   (made by build_base_table.py)
         data/raw/co_transmission_lines.geojson and co_power_plants.geojson
         data/raw/*drought*.csv               (optional)
Creates: data/processed/tracts_features.csv and tracts_features.geojson
         maps/power_lines.png  (and maps/drought.png if drought data was found)
"""

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

RAW, PROCESSED, MAPS = Path("data/raw"), Path("data/processed"), Path("maps")
MAPS.mkdir(exist_ok=True)

METERS = "EPSG:26913"        # a Colorado map projection measured in meters
MILE = 1609.34               # meters in a mile
RADIUS_MI = 25               # "nearby" for power plant capacity


def need(path):
    if not Path(path).exists():
        sys.exit(f"Missing {path}. Run the earlier scripts first.")
    return path


# ---------------------------------------------------------------------------
# 1. Load everything and convert to meters
# ---------------------------------------------------------------------------
tracts = gpd.read_file(need(PROCESSED / "tracts_base.geojson")).to_crs(METERS)
tracts["GEOID"] = tracts["GEOID"].astype(str).str.zfill(11)
lines = gpd.read_file(need(RAW / "co_transmission_lines.geojson")).to_crs(METERS)
plants = gpd.read_file(need(RAW / "co_power_plants.geojson")).to_crs(METERS)
print(f"Loaded {len(tracts)} tracts, {len(lines)} line segments, {len(plants)} plants")

# Start fresh if this script was run before (so columns don't double up)
new_cols = ["dist_line_115kv_mi", "dist_line_230kv_mi", "dist_big_plant_mi",
            "plant_mw_25mi", "clean_mw_25mi", "severe_drought_pct"]
tracts = tracts.drop(columns=[c for c in new_cols if c in tracts.columns])

# One point inside each tract to measure from
points = tracts[["GEOID"]].copy()
points = points.set_geometry(tracts.geometry.representative_point())

# ---------------------------------------------------------------------------
# 2. Distance to power lines
# ---------------------------------------------------------------------------
lines["voltage"] = pd.to_numeric(lines["voltage"], errors="coerce")
#Line below was changed by Aleema - the variable "NOT AVAILABLE" made it seem like it was considered off, but we want it to be conisdered unknown
in_service = ~(lines["status"].astype(str).str.upper().isin(["INACTIVE", "UNDER CONSTRUCTION"]))
print(f"In-service segments: {in_service.sum()} of {len(lines)}")


def nearest_miles(target, label):
    if len(target) == 0:
        print(f"WARNING: no {label} found; that column will be blank.")
        return pd.Series(float("nan"), index=points.index)
    joined = gpd.sjoin_nearest(points, target[["geometry"]], distance_col="d")
    return (joined.groupby(level=0)["d"].min() / MILE).round(2)


for kv in (115, 230):
    big = lines[in_service & (lines["voltage"] >= kv)]
    print(f"  {kv} kV or more: {len(big)} segments")
    tracts[f"dist_line_{kv}kv_mi"] = nearest_miles(big, f"{kv} kV lines")

# ---------------------------------------------------------------------------
# 3. Power plants
# ---------------------------------------------------------------------------
plants["Total_MW"] = pd.to_numeric(plants["Total_MW"], errors="coerce").fillna(0)
tracts["dist_big_plant_mi"] = nearest_miles(plants[plants["Total_MW"] >= 100],
                                            "plants of 100 MW or more")

circles = points.copy()
circles["geometry"] = points.buffer(RADIUS_MI * MILE)
near = gpd.sjoin(circles, plants[["Total_MW", "PrimSource", "geometry"]],
                 predicate="contains")
tracts["plant_mw_25mi"] = near.groupby(level=0)["Total_MW"].sum().reindex(tracts.index).fillna(0).round(0)
clean = near[near["PrimSource"].astype(str).str.lower().isin(["solar", "wind"])]
tracts["clean_mw_25mi"] = clean.groupby(level=0)["Total_MW"].sum().reindex(tracts.index).fillna(0).round(0)

# ---------------------------------------------------------------------------
# 4. Drought (optional): county files from the U.S. Drought Monitor
# ---------------------------------------------------------------------------
drought_files = sorted(RAW.rglob("*rought*.csv"))
if not drought_files:
    print("\nNo drought CSV files found in data/raw, so drought is skipped.")
else:
    print(f"\nFound {len(drought_files)} drought file(s)")
    d = pd.concat([pd.read_csv(f, dtype=str) for f in drought_files], ignore_index=True)
    cols = {c.lower(): c for c in d.columns}
    if not all(k in cols for k in ("fips", "d2", "d3", "d4", "mapdate")):
        print("Drought file columns:", list(d.columns))
        print("These aren't the columns this script expects. Paste this message and ask for help.")
    else:
        d = d.rename(columns={cols[k]: k.upper() for k in ("fips", "d0", "d1", "d2", "d3", "d4", "mapdate") if k in cols})
        for c in ("D0", "D1", "D2", "D3", "D4"):
            if c in d.columns:
                d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0)
        d["FIPS"] = d["FIPS"].str.zfill(5)
        d = d.drop_duplicates(["FIPS", "MAPDATE"])
        # The Drought Monitor offers two formats. "Cumulative" means D2 already
        # includes D3 and D4; "categorical" means each column is separate.
        cumulative = (d["D2"] >= d["D3"]).all() and (d["D3"] >= d["D4"]).all() and \
                     (d["D2"] >= d["D4"]).all() and (d.get("D1", d["D2"]) >= d["D2"]).all()
        severe = d["D2"] if cumulative else d["D2"] + d["D3"] + d["D4"]
        d["severe_week"] = severe >= 50            # most of the county in severe drought or worse
        share = (d.groupby("FIPS")["severe_week"].mean() * 100).round(1)
        weeks = d.groupby("FIPS")["MAPDATE"].nunique()
        print(f"  Format looks {'cumulative' if cumulative else 'categorical'}; "
              f"{weeks.median():.0f} weeks per county; {share.size} counties")
        tracts["severe_drought_pct"] = tracts["GEOID"].str[:5].map(share)

# ---------------------------------------------------------------------------
# 5. Save
# ---------------------------------------------------------------------------
out = tracts.to_crs("EPSG:4326")
out.drop(columns="geometry").to_csv(PROCESSED / "tracts_features.csv", index=False)
out.to_file(PROCESSED / "tracts_features.geojson", driver="GeoJSON")
print("\nSaved: data/processed/tracts_features.csv and .geojson")

# ---------------------------------------------------------------------------
# 6. Checks
# ---------------------------------------------------------------------------
print("\n--- CHECKS ---")
for c in new_cols:
    if c in tracts.columns and tracts[c].notna().any():
        s = tracts[c]
        print(f"{c:20} min {s.min():8.1f}   median {s.median():8.1f}   max {s.max():8.1f}   blanks {s.isna().sum()}")
print("Sense check: Denver-area tracts should be only a few miles from a 230 kV line,")
print("and the far plains or mountain valleys should be much farther.")

# ---------------------------------------------------------------------------
# 7. Maps
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(11, 7))
tracts.plot(column="dist_line_230kv_mi", cmap="YlGnBu_r", legend=True, ax=ax, linewidth=0,
            legend_kwds={"label": "Miles to nearest 230 kV+ line"})
lines[in_service & (lines["voltage"] >= 230)].plot(ax=ax, color="black", linewidth=0.6)
big_plants = plants[plants["Total_MW"] >= 100]
big_plants.plot(ax=ax, color="red", markersize=big_plants["Total_MW"] / 15, alpha=0.7)
ax.set_title("Distance to big power lines (black) and plants of 100 MW+ (red)", fontsize=14)
ax.set_axis_off()
fig.savefig(MAPS / "power_lines.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("Saved map: maps/power_lines.png")

if "severe_drought_pct" in tracts.columns and tracts["severe_drought_pct"].notna().any():
    fig, ax = plt.subplots(figsize=(11, 7))
    tracts.plot(column="severe_drought_pct", cmap="YlOrBr", legend=True, ax=ax, linewidth=0,
                legend_kwds={"label": "% of weeks in severe drought or worse"})
    ax.set_title("Drought history by county", fontsize=14)
    ax.set_axis_off()
    fig.savefig(MAPS / "drought.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("Saved map: maps/drought.png")

print("\nDone! Add notes to sources_log.csv about the 115/230 kV cutoffs and the 25-mile radius.")
