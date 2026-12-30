"""
add_climate.py  -  Plugged In: Colorado
Adds "how much cooling does this place need?" to every census tract.

Uses NOAA's official U.S. Climate Normals (30-year averages, 1991-2020):
  cooling_degree_days   how much cooling buildings need in a typical year.
                        Lower = cooler climate = less energy spent cooling a data center.
  summer_high_f         average June-August daily high temperature (F)

Each tract gets the values from its nearest weather station.

Run (from the plugged-in-colorado folder):
  python3 scripts/add_climate.py

The first run downloads one NOAA file (about 54 MB) into data/raw. Later runs reuse it.

Reads:   data/processed/tracts_features.geojson  (made by add_power_and_drought.py)
Creates: data/raw/climate_normals_annualseasonal.tar.gz   (the NOAA download)
         data/processed/co_climate_stations.csv
         data/processed/tracts_features.csv and .geojson   (updated with climate columns)
         maps/cooling.png
"""

import io
import sys
import tarfile
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests

RAW, PROCESSED, MAPS = Path("data/raw"), Path("data/processed"), Path("maps")
NOAA_URL = ("https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/archive/"
            "us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz")
TAR_PATH = RAW / "climate_normals_annualseasonal.tar.gz"

# A box a bit bigger than Colorado, so tracts near the border can use
# a station just across the state line if it's the closest one.
WEST, SOUTH, EAST, NORTH = -109.6, 36.5, -101.5, 41.5

METERS, MILE = "EPSG:26913", 1609.34
COOLING_COL, SUMMER_COL = "ANN-CLDD-NORMAL", "JJA-TMAX-NORMAL"

features_file = PROCESSED / "tracts_features.geojson"
if not features_file.exists():
    sys.exit("Missing data/processed/tracts_features.geojson. Run add_power_and_drought.py first.")

# ---------------------------------------------------------------------------
# 1. Download the NOAA file (only the first time)
# ---------------------------------------------------------------------------
if TAR_PATH.exists():
    print(f"Using the NOAA file already downloaded: {TAR_PATH}")
else:
    print("Downloading NOAA Climate Normals (about 54 MB)...")
    try:
        with requests.get(NOAA_URL, stream=True, timeout=120) as r:
            r.raise_for_status()
            done = 0
            with open(TAR_PATH.with_suffix(".part"), "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 1024):
                    f.write(chunk)
                    done += len(chunk)
                    print(f"\r  {done / 1e6:.0f} MB", end="", flush=True)
        TAR_PATH.with_suffix(".part").rename(TAR_PATH)
        print("\n  Download complete.")
    except Exception as e:
        sys.exit(f"\nDownload failed: {e}\nTry again later. If it keeps failing, paste this message.")

# ---------------------------------------------------------------------------
# 2. Pull out the weather stations in and around Colorado
# ---------------------------------------------------------------------------
print("Reading station files (this takes a minute or two)...")
stations = []
checked = 0
with tarfile.open(TAR_PATH, "r:gz") as tar:
    for member in tar:
        if not member.isfile() or not member.name.lower().endswith(".csv"):
            continue
        checked += 1
        if checked % 2000 == 0:
            print(f"  checked {checked} stations...")
        try:
            df = pd.read_csv(io.BytesIO(tar.extractfile(member).read()), dtype=str)
        except Exception:
            continue
        if df.empty or "LATITUDE" not in df.columns or COOLING_COL not in df.columns:
            continue
        row = df.iloc[0]
        lat = pd.to_numeric(row["LATITUDE"], errors="coerce")
        lon = pd.to_numeric(row["LONGITUDE"], errors="coerce")
        if pd.isna(lat) or not (SOUTH <= lat <= NORTH and WEST <= lon <= EAST):
            continue
        cdd = pd.to_numeric(row.get(COOLING_COL), errors="coerce")
        if pd.isna(cdd) or cdd < 0:          # NOAA uses large negative numbers for "missing"
            continue
        summer = pd.to_numeric(row.get(SUMMER_COL), errors="coerce")
        stations.append({
            "station": row.get("STATION"), "name": row.get("NAME"),
            "lat": lat, "lon": lon,
            "elevation_m": pd.to_numeric(row.get("ELEVATION"), errors="coerce"),
            "cooling_degree_days": cdd,
            "summer_high_f": summer if pd.notna(summer) and summer > -100 else None,
        })

st = pd.DataFrame(stations)
print(f"Checked {checked} station files; kept {len(st)} with cooling data near Colorado.")
if st.empty:
    sys.exit("No stations found. Paste this whole message and ask for help.")
st.to_csv(PROCESSED / "co_climate_stations.csv", index=False)

# ---------------------------------------------------------------------------
# 3. Give every tract the values of its nearest station
# ---------------------------------------------------------------------------
tracts = gpd.read_file(features_file)
tracts["GEOID"] = tracts["GEOID"].astype(str).str.zfill(11)
new_cols = ["cooling_degree_days", "summer_high_f", "climate_station", "climate_station_mi"]
tracts = tracts.drop(columns=[c for c in new_cols if c in tracts.columns])

st_gdf = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st["lon"], st["lat"]),
                          crs="EPSG:4326").to_crs(METERS)
tracts_m = tracts.to_crs(METERS)
points = gpd.GeoDataFrame({"GEOID": tracts_m["GEOID"]},
                          geometry=tracts_m.geometry.representative_point(), crs=METERS)

nearest = gpd.sjoin_nearest(points, st_gdf[["name", "cooling_degree_days", "summer_high_f", "geometry"]],
                            distance_col="d")
nearest = nearest[~nearest.index.duplicated(keep="first")]   # ties: keep one station
tracts["cooling_degree_days"] = nearest["cooling_degree_days"].round(0)
tracts["summer_high_f"] = pd.to_numeric(nearest["summer_high_f"], errors="coerce").round(1)
tracts["climate_station"] = nearest["name"]
tracts["climate_station_mi"] = (nearest["d"] / MILE).round(1)

tracts.drop(columns="geometry").to_csv(PROCESSED / "tracts_features.csv", index=False)
tracts.to_file(features_file, driver="GeoJSON")
print("Saved: data/processed/tracts_features.csv and .geojson (with climate columns)")

# ---------------------------------------------------------------------------
# 4. Checks
# ---------------------------------------------------------------------------
print("\n--- CHECKS ---")
for c in ["cooling_degree_days", "summer_high_f", "climate_station_mi"]:
    s = pd.to_numeric(tracts[c], errors="coerce")
    print(f"{c:22} min {s.min():7.1f}   median {s.median():7.1f}   max {s.max():7.1f}   blanks {s.isna().sum()}")
print("\nCoolest and warmest stations used:")
used = st[st["name"].isin(tracts["climate_station"])].sort_values("cooling_degree_days")
print(used[["name", "elevation_m", "cooling_degree_days"]].head(3).to_string(index=False))
print(used[["name", "elevation_m", "cooling_degree_days"]].tail(3).to_string(index=False))
print("Sense check: mountain towns should have very few cooling degree days;")
print("Grand Junction, Pueblo and the southeast plains should have the most.")

# ---------------------------------------------------------------------------
# 5. Map
# ---------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(11, 7))
tracts.plot(column="cooling_degree_days", cmap="coolwarm", legend=True, ax=ax, linewidth=0,
            legend_kwds={"label": "Cooling degree days per year (lower = cooler)"})
st_wgs = st_gdf.to_crs(tracts.crs)
st_wgs.plot(ax=ax, color="black", markersize=4)
ax.set_xlim(tracts.total_bounds[0] - 0.1, tracts.total_bounds[2] + 0.1)
ax.set_ylim(tracts.total_bounds[1] - 0.1, tracts.total_bounds[3] + 0.1)
ax.set_title("How much cooling a typical year needs (dots = weather stations)", fontsize=14)
ax.set_axis_off()
MAPS.mkdir(exist_ok=True)
fig.savefig(MAPS / "cooling.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print("Saved map: maps/cooling.png")
print("\nDone! Add NOAA Climate Normals 1991-2020 to sources_log.csv.")
