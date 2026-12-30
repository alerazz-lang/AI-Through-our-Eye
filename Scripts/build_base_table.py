"""
build_base_table.py  -  Plugged In: Colorado
Joins three datasets into ONE table with a row for every Colorado census tract,
then draws your first maps.

  1. Tract boundaries   (data/raw/...tract.shp)        from the Census TIGER/Line download
  2. Census numbers     (data/processed/acs_tracts.csv) made by ingest_acs.py
  3. EnviroScreen       (data/raw/...enviroscreen...)   the Excel or CSV you downloaded

Install the extra tools once:
  python3 -m pip install geopandas matplotlib openpyxl

Run (from the plugged-in-colorado folder):
  python3 scripts/build_base_table.py

It creates:
  data/processed/tracts_base.csv        <- the main table (open in Excel)
  data/processed/tracts_base.geojson    <- the same table plus tract shapes (for maps)
  maps/enviroscreen_score.png
  maps/people.png
"""

import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")            # save pictures without opening windows
import matplotlib.pyplot as plt
import pandas as pd

RAW = Path("data/raw")
PROCESSED = Path("data/processed")
MAPS = Path("maps")
PROCESSED.mkdir(parents=True, exist_ok=True)
MAPS.mkdir(parents=True, exist_ok=True)


def find_file(patterns, what):
    """Look in data/raw (and its subfolders) for a file matching any pattern."""
    for pattern in patterns:
        matches = sorted(RAW.rglob(pattern))
        if matches:
            print(f"Using {what}: {matches[0]}")
            return matches[0]
    sys.exit(f"Could not find the {what} in data/raw. Looked for: {patterns}")


# ---------------------------------------------------------------------------
# 1. Tract boundaries
# ---------------------------------------------------------------------------
tract_file = find_file(["*tract*.shp"], "tract boundaries")
tracts = gpd.read_file(tract_file)
tracts["GEOID"] = tracts["GEOID"].astype(str).str.zfill(11)
tracts = tracts[["GEOID", "geometry"]]
print(f"  {len(tracts)} tracts in the map\n")

# ---------------------------------------------------------------------------
# 2. Census numbers
# ---------------------------------------------------------------------------
acs_file = PROCESSED / "acs_tracts.csv"
if not acs_file.exists():
    sys.exit("Could not find data/processed/acs_tracts.csv. Run ingest_acs.py first.")
acs = pd.read_csv(acs_file, dtype={"GEOID": str, "county": str})
acs["GEOID"] = acs["GEOID"].str.zfill(11)
print(f"Using Census data: {acs_file}\n  {len(acs)} tracts\n")

# ---------------------------------------------------------------------------
# 3. EnviroScreen
# ---------------------------------------------------------------------------
es_file = find_file(["*nviro*creen*.xlsx", "*nviro*creen*.csv", "*NVIRO*CREEN*.*",
                     "*nviro*.xlsx", "*nviro*.csv"], "EnviroScreen file")
if es_file.suffix.lower() in (".xlsx", ".xls"):
    es = pd.read_excel(es_file, dtype=str)
else:
    es = pd.read_csv(es_file, dtype=str)
print(f"  {len(es)} rows, {len(es.columns)} columns")


# Find the column holding the 11-digit tract ID (Colorado IDs start with "08").
def looks_like_tract_id(series):
    s = series.dropna().astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(11)
    return len(s) > 0 and (s.str.len().eq(11) & s.str.startswith("08")).mean() > 0.9


id_col = next((c for c in es.columns if looks_like_tract_id(es[c])), None)
if id_col is None:
    print("Column names in the EnviroScreen file:", list(es.columns))
    sys.exit("Could not find the tract ID column. Copy this message and ask for help.")
print(f"  Tract ID column: '{id_col}'")
es["GEOID"] = es[id_col].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(11)


def find_col(*keywords, avoid=()):
    """First column whose name contains all keywords and none of the 'avoid' words."""
    for c in es.columns:
        name = c.lower()
        if all(k in name for k in keywords) and not any(a in name for a in avoid):
            return c
    return None


# The EnviroScreen columns we want, and the short names we'll give them.
wanted = {
    "es_score_pctl": find_col("enviroscreen", "percentile"),
    "ozone": find_col("ozone", avoid=("percentile",)),
    "ozone_pctl": find_col("ozone", "percentile"),
    "drought": find_col("drought", avoid=("percentile",)),
    "drought_pctl": find_col("drought", "percentile"),
    "heat_days": find_col("heat", avoid=("percentile",)),
    "heat_days_pctl": find_col("heat", "percentile"),
}
for new, old in wanted.items():
    print(f"  {new:16} <- {old if old else 'NOT FOUND'}")
found = {old: new for new, old in wanted.items() if old}
es_small = es[["GEOID"] + list(found)].rename(columns=found)
for col in found.values():
    es_small[col] = pd.to_numeric(es_small[col], errors="coerce")
print()

# ---------------------------------------------------------------------------
# 4. Join everything on GEOID
# ---------------------------------------------------------------------------
base = tracts.merge(acs, on="GEOID", how="left").merge(es_small, on="GEOID", how="left")

print("--- CHECKS: DID THE JOIN WORK? ---")
in_map = set(tracts["GEOID"])
for label, ids in [("Census", set(acs["GEOID"])), ("EnviroScreen", set(es_small["GEOID"]))]:
    matched = len(in_map & ids)
    print(f"{label:13} matched {matched} of {len(in_map)} map tracts")
    missing = sorted(in_map - ids)
    if missing:
        print(f"  {len(missing)} map tracts have no {label} row, e.g. {missing[:5]}")
    extra = sorted(ids - in_map)
    if extra:
        print(f"  {len(extra)} {label} rows have no map tract, e.g. {extra[:5]}")
print("(A handful of mismatches is normal: water areas and tracts with no people.\n"
      " Hundreds of mismatches means something is wrong, so ask for help.)\n")

# ---------------------------------------------------------------------------
# 5. Save the main table
# ---------------------------------------------------------------------------
base.drop(columns="geometry").to_csv(PROCESSED / "tracts_base.csv", index=False)
base.to_file(PROCESSED / "tracts_base.geojson", driver="GeoJSON")
print("Saved: data/processed/tracts_base.csv")
print("Saved: data/processed/tracts_base.geojson")

# ---------------------------------------------------------------------------
# 6. First maps
# ---------------------------------------------------------------------------
def draw(column, title, filename, cmap):
    if column not in base.columns or base[column].isna().all():
        print(f"Skipped map for {column} (no data)")
        return
    fig, ax = plt.subplots(figsize=(11, 7))
    base.plot(column=column, cmap=cmap, legend=True, ax=ax, linewidth=0,
              missing_kwds={"color": "lightgrey", "label": "No data"})
    ax.set_title(title, fontsize=15)
    ax.set_axis_off()
    fig.savefig(MAPS / filename, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved map: maps/{filename}")


draw("es_score_pctl", "Colorado EnviroScreen score (higher = more burdened)",
     "enviroscreen_score.png", "OrRd")
draw("people_total", "People per census tract", "people.png", "Blues")

print("\nDone! Open the maps folder and look at your first maps.")
print("Don't forget: add a note to sources_log.csv about which files you joined.")
