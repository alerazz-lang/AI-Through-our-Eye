"""
make_scores.py  -  Plugged In: Colorado  (Week 2, step 1)
Turns the raw numbers in tracts_features into simple 0-10 scores the game can use,
and saves small files the game can load.

How scoring works:
  Each value is ranked across all Colorado tracts (a percentile), then scaled to 0-10.
  10 always means "good for this value". For example, for "Water Supply",
  10 = the least drought history in the state; 0 = the most.

YOU decide the values: edit the VALUES list below (keep, cut, or change direction).

Run (from the plugged-in-colorado folder):
  python3 scripts/make_scores.py

Reads:   data/processed/tracts_features.geojson
Creates: data/processed/tracts_scores.csv      <- every score, open in Excel
         game/tracts.geojson                    <- simplified tract shapes + scores for the game
         game/values.json                       <- the list of values and how each was made
         maps/score_<value>.png                 <- one map per value
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PROCESSED, MAPS, GAME = Path("data/processed"), Path("maps"), Path("game")
MAPS.mkdir(exist_ok=True)
GAME.mkdir(exist_ok=True)
METERS, MILE = "EPSG:26913", 1609.34
NEARBY_MI = 15          # "within 15 miles" for the Census panel and people nearby

# ---------------------------------------------------------------------------
# THE VALUES  -  edit this list with your mentor
#   key:       short id used by the game
#   label:     what players see
#   side:      "pro" (reasons people support) or "con" (reasons people worry)
#   column:    which column in the table it's based on
#   higher_is: "better" or "worse" for this value
#   meaning:   one plain sentence explaining it (shown in the app's "how scores are made")
# ---------------------------------------------------------------------------
VALUES = [
    dict(key="grid", label="Power Line Access", side="pro",
         column="dist_line_230kv_mi", higher_is="worse",
         meaning="Miles to the nearest in-service power line of 230 kV or more."),
    dict(key="jobs", label="Local Workforce", side="pro",
         column="people_15mi", higher_is="better",
         meaning="People living within 15 miles, a stand-in for the local workforce."),
    dict(key="clean", label="Solar & Wind Energy Nearby", side="pro",
         column="clean_mw_25mi", higher_is="better",
         meaning="Megawatts of solar and wind power plants within 25 miles."),
    dict(key="water", label="Water Supply", side="con",
         column="severe_drought_pct", higher_is="worse",
         meaning="Share of weeks in the last 10 years the county was mostly in severe drought or worse."),
    dict(key="cool", label="Cooling Needs", side="con",
         column="cooling_degree_days", higher_is="worse",
         meaning="How hot the summers can get using statistics from NOAA cooling degree days. Hotter places need more power or water to keep the computers cool."),
    dict(key="homes", label="Distance from Homes & Schools", side="con",
         column="people_15mi", higher_is="worse",
         meaning="People living within 15 miles. Fewer means fewer neighbors affected."),
    dict(key="air", label="Air Quality", side="con",
         column="ozone", higher_is="worse",
         meaning="Ozone level from Colorado EnviroScreen."),
    dict(key="burden", label="Burdened Areas", side="con",
         column="es_score_pctl", higher_is="worse",
         meaning="Colorado EnviroScreen score: how much pollution and health burden the area already carries."),
]
# Cut for now (decide with your mentor): "Tax money for schools" and "Electric bills".
# There is no fair, simple data for them yet. Better to leave out than to guess.

# ---------------------------------------------------------------------------
# 1. Load
# ---------------------------------------------------------------------------
src = PROCESSED / "tracts_features.geojson"
if not src.exists():
    sys.exit("Missing data/processed/tracts_features.geojson. Run the Week 1 scripts first.")
t = gpd.read_file(src)
t["GEOID"] = t["GEOID"].astype(str).str.zfill(11)
print(f"Loaded {len(t)} tracts")

# Fallback: if county drought data wasn't available, use EnviroScreen's tract drought
if "severe_drought_pct" not in t.columns or t["severe_drought_pct"].isna().all():
    print("No county drought data; using EnviroScreen 'drought' for the water value.")
    for v in VALUES:
        if v["key"] == "water":
            v["column"], v["meaning"] = "drought", "Drought indicator from Colorado EnviroScreen."

# ---------------------------------------------------------------------------
# 2. "Within 15 miles" numbers (for scores and for the game's Census panel)
# ---------------------------------------------------------------------------
tm = t.to_crs(METERS)
pts = gpd.GeoDataFrame({"i": range(len(tm))}, geometry=tm.geometry.representative_point(), crs=METERS)
circles = pts.copy()
circles["geometry"] = pts.buffer(NEARBY_MI * MILE)
pair = gpd.sjoin(circles, pts, predicate="contains")        # which tract points fall in each circle
num = lambda c: pd.to_numeric(t[c], errors="coerce").fillna(0).values

pair["people"] = num("people_total")[pair["i_right"]]
pair["kids"] = num("kids_under18")[pair["i_right"]]
pair["homes"] = num("homes_total")[pair["i_right"]]
pair["rented"] = num("homes_rented")[pair["i_right"]]
inc = pd.to_numeric(t["median_household_income"], errors="coerce").values
pair["inc_x_pop"] = (pd.Series(inc[pair["i_right"]]).fillna(0).values * pair["people"])
pair["pop_w_inc"] = pd.Series(inc[pair["i_right"]]).notna().values * pair["people"]

g = pair.groupby("i_left")
t["people_15mi"] = g["people"].sum().reindex(range(len(t))).fillna(0).values
t["kids_15mi"] = g["kids"].sum().reindex(range(len(t))).fillna(0).values
t["pct_rented_15mi"] = (g["rented"].sum() / g["homes"].sum() * 100).reindex(range(len(t))).round(1).values
# Approximate: population-weighted average of each tract's median income
t["income_15mi_approx"] = (g["inc_x_pop"].sum() / g["pop_w_inc"].sum()).reindex(range(len(t))).round(-3).values
print(f"Computed 'within {NEARBY_MI} miles' numbers")

# ---------------------------------------------------------------------------
# 3. Scores: percentile rank -> 0 to 10, where 10 is always "good"
# ---------------------------------------------------------------------------
print("\n--- SCORES ---")
for v in VALUES:
    col = v["column"]
    if col not in t.columns:
        print(f"{v['key']:7} SKIPPED: column '{col}' not found")
        v["skip"] = True
        continue
    raw = pd.to_numeric(t[col], errors="coerce")
    pct = raw.rank(pct=True)                       # 0..1, higher raw = higher rank
    if v["higher_is"] == "worse":
        pct = 1 - pct + (1 / raw.notna().sum())    # flip so 10 = good
    t[f"score_{v['key']}"] = (pct.clip(0, 1) * 10).round(1)
    s = t[f"score_{v['key']}"]
    print(f"{v['key']:7} from {col:22} avg {s.mean():4.1f}  blanks {s.isna().sum()}")
VALUES = [v for v in VALUES if not v.get("skip")]

# ---------------------------------------------------------------------------
# 4. Save the table, the game files, and maps
# ---------------------------------------------------------------------------
t.drop(columns="geometry").to_csv(PROCESSED / "tracts_scores.csv", index=False)
print("\nSaved: data/processed/tracts_scores.csv")

keep = (["GEOID", "NAME", "county", "people_15mi", "kids_15mi", "pct_rented_15mi", "income_15mi_approx"]
        + [v["column"] for v in VALUES] + [f"score_{v['key']}" for v in VALUES])
keep = list(dict.fromkeys(c for c in keep if c in t.columns))      # no duplicates
game = t[keep + ["geometry"]].copy()
game["geometry"] = game.geometry.simplify(0.002, preserve_topology=True)  # smaller file
game.to_file(GAME / "tracts.geojson", driver="GeoJSON")
size = (GAME / "tracts.geojson").stat().st_size / 1e6
print(f"Saved: game/tracts.geojson ({size:.1f} MB)")

# County outlines for the map: merge each county's tracts into one shape
t["county_fips"] = t["GEOID"].str[:5]
if "NAME" in t.columns:
    t["county_name"] = (t["NAME"].astype(str).str.split(r"[;,]").str[1]
                        .str.strip().str.replace(" County", "", regex=False))
else:
    t["county_name"] = t["county_fips"]
counties = t[["county_fips", "county_name", "geometry"]].dissolve(by="county_fips", aggfunc="first").reset_index()
counties["geometry"] = counties.geometry.simplify(0.003, preserve_topology=True)
counties.to_file(GAME / "counties.geojson", driver="GeoJSON")
print(f"Saved: game/counties.geojson ({len(counties)} counties, expect 64)")

with open(GAME / "values.json", "w") as f:
    json.dump([{k: v[k] for k in ("key", "label", "side", "column", "higher_is", "meaning")}
               for v in VALUES], f, indent=2)
print("Saved: game/values.json")

for v in VALUES:
    fig, ax = plt.subplots(figsize=(9, 6))
    t.plot(column=f"score_{v['key']}", cmap="RdYlGn", vmin=0, vmax=10, legend=True, ax=ax, linewidth=0)
    ax.set_title(f"{v['label']} (10 = best for this value)", fontsize=13)
    ax.set_axis_off()
    fig.savefig(MAPS / f"score_{v['key']}.png", dpi=120, bbox_inches="tight")
    plt.close(fig)
print(f"Saved {len(VALUES)} score maps in maps/")

print("\nSense checks: open the score maps.")
print("  grid:   green along the Front Range and near big plants")
print("  cool:   green in the mountains, red in Grand Junction and the southeast")
print("  homes:  red in Denver and Colorado Springs, green in rural areas")
print("  jobs:   the opposite of homes (that's a real trade-off!)")
