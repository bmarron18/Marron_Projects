#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 11 Dec 2026
Modified: 11 Dec 2026
Authors : bruce-vdb, claude

-----------------------------------------------------------------------------
RL_WF02a_v1.0.py  <== short name
RL_WF02a_PULL-sentinel2_SELECT-sits_CALC-roistats_BUILD-csvs+png+txt_v1.0.py
-----------------------------------------------------------------------------
  "sits" = Satellite Image Time Series. One year (START_DATE .. END_DATE) of
  Sentinel-2 data for ONE circular ROI is searched, a set of dates is selected
  and approved by the user, and for EVERY approved date the WF01a v2.3
  ppstats / roistats and the WF01b v2.4 VIBE Index (VIBEdex) are computed.

  1. SEARCH   COPERNICUS/S2_SR_HARMONIZED for every acquisition date that
              covers the ROI between START_DATE and END_DATE (server-side
              table, identical to WF01a v2.3). For each date: number of
              tiles, scene cloud %, % of the ROI covered, % of the ROI clear
              (active cloud mask).
              -> sits-all_<latlon>_<year>.csv
                 (row, date, n_tiles, tiles, scene_cloud_pct, roi_cover_pct,
                  roi_clear_pct)
  2. PAUSE-1  (a) all dates are listed
              (b) the user enters a selection threshold 0-1; it is compared
                  with roi_clear_pct / 100  (0.80 -> roi_clear_pct >= 80 %)
              (c) all dates are listed again; selected dates carry a "*"
              (d) review loop: approve, or add (+) / remove (-) dates by row
                  number, row range or date; repeat until final approval
              (e) only the approved dates are listed
              (f) the user enters the number of growing weeks per year
              Set CLEAR_THRESHOLD / SELECTED_DATES / GROWING_WEEKS to skip prompts.
  3. CSV-1    sits-selected_<latlon>_<year>.csv is created
              (date, scene_cloud_pct, roi_cover_pct, roi_clear_pct) and is
              completed in step 5.
  4. PER DATE (lazy server-side GEE graph, one graph per approved date)
              (a) bands B2, B3, B4, B8, B8A, B11 (all tiles of the date
                  mosaicked, cloud mask, reflectance 0-1).
                  Cloud mask: CLOUD_MASK_METHOD = "csplus" (Cloud Score+, cs_cdf)
              (b) PPSTATS (per-pixel statistics, identical to WF01a v2.3)
                  ndvi = (B8 - B4) / (B8 + B4)
                  ndbi = (B11 - B8A) / (B11 + B8A)  (Normalized Difference Built-up Index)
                  raoq = Rao's Q of NDVI: mean pairwise distance |ndvi_i - ndvi_j|
                         over all pixel pairs of a (2r+1) x (2r+1) moving window
                         (3x3 by default). Raw NDVI, NO rescaling.
              (c) ROISTATS (identical to WF01a v2.3, all 27 columns A..AA)
                  i)   Rao's Q for the ROI           = mean of the raoq ppstat
                  ii)  RAW effective mesh size       = sum(a_i^2) / A_total   (m2, ha)
                  iii) RELATIVE effective mesh size  = MESH_raw / A_total     (0-1)
                       patches a_i = connected pixels with ndvi > MESH_NDVI_THRESHOLD
                  iv)  Unbiased (true) ROI NDVI      = (mean NIR - mean Red) /
                       (mean NIR + mean Red), ONLY pixels with ndvi > NDVI_THRESHOLD
                  v)   Unbiased (true) ROI NDBI      = (mean B11 - mean B8A) /
                       (mean B11 + mean B8A), ONLY pixels with ndbi > NDBI_THRESHOLD
                  -> one <EXPORT_PREFIX_BASE>_<YYYYMMDD>_roistats.csv per date
                     (same format as the WF01a v2.3 roistats file)
              (d) VIBE Index (identical to WF01b v2.4 Part C)
                  VIBEdex = m * f^2 * (1/A)^exponent * d
                    m = ratio_gt_<T>_to_total, f = growing weeks / 52,
                    A = ndvi_unbiased; exponent [0.2,0.4) 2.0 | [0.4,0.6) 2.5 | [0.6,1.0] 3.0
                    d = continuous, bilinear between the D_CORNERS values of
                        MESH (mesh_relative) and Rao's Q (raoq_roi), both
                        rescaled 0-1 between reference limits (P5, P95)
  5. CSV-1    sits-selected_<latlon>_<year>.csv completed:
              date, scene_cloud_pct, roi_cover_pct, roi_clear_pct, cloud_mask,
              area_total_m2, n_px_total, ndvi_threshold, ndvi_unbiased,
              ndbi_threshold, ndbi_unbiased, raoq_roi, mesh_connectivity,
              mesh_ndvi_threshold, mesh_total_area, mesh_raw_m2, n_patches,
              mesh_relative, VIBEdex, VIBEdex_flag (MAX / MIN)
  6. PLOT     plot_date-vs-VIBEdex_<latlon>_<year>.png (max, min, median marked)
  7. FREQ     sits-selected_freq-dist-outputs.txt (one frequency table per
              variable in FREQ_VARIABLES)
  8. EXPORTS  (all into ONE folder on the Desktop)
        <DESKTOP_DIR>/sits_processed-data_<latlon>_<year>/
            sits-all_<latlon>_<year>.csv
            sits-selected_<latlon>_<year>.csv
            plot_date-vs-VIBEdex_<latlon>_<year>.png
            sits-selected_freq-dist-outputs.txt
            roistats_per-date/<EXPORT_PREFIX_BASE>_<YYYYMMDD>_roistats.csv  (one per date)
            audit/sits-roistats-full_<latlon>_<year>.csv    (all 27 roistats, all dates)
            audit/sits-vibe-components_<latlon>_<year>.csv  (VIBE audit trail, WF01b schema)
            audit/sits_column_key.csv                       (file, letter, column, description)

     <latlon> = lat<LAT>_lon<LON>, e.g. lat19.190335_lon-100.088829
     <year>   = year of START_DATE (or "YYYY-YYYY" if the window spans two years)

Method notes
  * Every calculation is the WF01a v2.3 / WF01b v2.4 calculation, unchanged.
    Only the per-pixel CSV, the GeoTIFFs, the MESH patch raster, the maps and
    the grid check are NOT produced (they are not needed for the roistats).
  * COMPUTE_MODE = "export": one Earth Engine table export per date (they run in
    parallel on GEE and are polled together; a failed date does not stop the
    others). COMPUTE_MODE = "getinfo": the dates are computed one after the
    other with getInfo() (no bucket needed; may time out on large ROIs).
  * SKIP_EXISTING = True: a date whose per-date roistats CSV already exists in
    roistats_per-date AND was made with the same settings is not recomputed.
  * d reference limits (VIBE): 1) D_MESH_LIMITS + D_RAOQ_LIMITS, 2) the frozen
    JSON VIBE_d_reference_limits_<settings>.json in D_REF_ROOT (same file as
    WF01b v2.4), 3) a pool of comparable roistats (D_REF_POOL = "all": WF01a
    and WF02a roistats under D_REF_ROOT; "this_run": the approved dates only),
    4) D_PROVISIONAL_LIMITS (warning). Freeze on purpose with D_REF_FREEZE = True.
  * roistats NODATA (-9999, e.g. no pixel above a threshold) is written as an
    EMPTY cell in sits-selected (the per-date roistats files keep -9999).
  * mesh_total_area is the A_total DEFINITION ("valid" / "roi"), a text column
    (as in WF01a); its frequency table is therefore a category table. The
    numeric A_total is area_total_m2.

  NB
    * The script PAUSES twice in step 2 (set CLEAR_THRESHOLD, SELECTED_DATES,
      AUTO_APPROVE and GROWING_WEEKS to run without prompts).
    * Raise TILE_SCALE if exports fail with "User memory limit exceeded".
    * To rebuild CSVs / PNG / TXT from existing per-date roistats without any
      new GEE computation: keep SKIP_EXISTING = True (all dates are found locally).

  ---------------------------------------------------------------------------
  QUICK START
  ---------------------------------------------------------------------------
  1. Packages (in the ai-apis venv):
   <<< bash
          cd ~/spyder-6/envs && source ./ai-apis/bin/activate
          python3 -m pip install --upgrade pip &&
          pip install --upgrade earthengine-api geemap google-cloud-storage numpy pandas matplotlib tifffile imagecodecs pyproj &&
          deactivate
   >>>

  2. Set the environment variable, GOOGLE_APPLICATION_CREDENTIALS, in local computer that points to the
  downloaded .json file
  <<< bash
      echo 'export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"' >> ~/.bashrc
      subl ~/.bashrc
      source ~/.bashrc
  >>>

  3. Run:  python3 RL_WF02a_v1.0.py   (or cell by cell in Spyder)

  4. Clean the bucket (WF02a writes into gs://<bucket>/WF02a/...):
 <<< bash
     gcloud storage ls -l --recursive gs://ag-remote-bucket01/

     gcloud storage rm --recursive gs://ag-remote-bucket01/WF02a/
>>>

"""
# %%
import hashlib
import json
import os
import re
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

import ee
from google.cloud import storage

# =============================================================================
# CONFIGURATION
# =============================================================================
# ---- Region of interest and search window ----------------------------------
ROI_LON_LAT = [-100.088829, 19.190335]   # Longitude, Latitude (UMA, VdB Mexico)
BUFFER_M = 3000                          # circular ROI radius, metres

START_DATE = "2022-01-01"
END_DATE = "2023-01-01"                  # end exclusive

LIST_ROI_CLEAR = True        # compute ROI coverage / clear % per date (server-side; REQUIRED)
LIST_STATS_SCALE = 60        # metres; coarse scale is enough for the date table

# ---- Date selection (PAUSE-1) ------------------------------------------------
CLEAR_THRESHOLD = None       # None = ask; 0-1, selects roi_clear_pct >= 100 * threshold
AUTO_APPROVE = False         # True + CLEAR_THRESHOLD set = no review loop
SELECTED_DATES = None        # None = interactive; or a list, e.g. ["2022-01-06", "2022-02-15"]
GROWING_WEEKS = None         # None = ask (1-52)
WEEKS_PER_YEAR = 52

# ---- Bands, cloud mask, export grid ------------------------------------------
BANDS = ["B2", "B3", "B4", "B8", "B8A", "B11"]
APPLY_CLOUD_MASK = True

CLOUD_MASK_METHOD = "csplus"    # "csplus" = Cloud Score+ (recommended)
                                # "scl" = legacy

# -- Cloud Score+ (option "csplus")
CS_PLUS_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CS_PLUS_BAND = "cs_cdf"      # "cs_cdf" (recommended) or "cs"
CS_PLUS_THRESHOLD = 0.60     # keep pixels with cs_cdf >= threshold (usual range 0.50-0.65)
CSPLUS_SCENE_CLOUD_MAX = 100 # 100 = NO scene-level filter (every tile of the date is used)

RESAMPLE_20M = None          # None (nearest) | "bilinear" | "bicubic"

EXPORT_CRS = "EPSG:32614"    # WGS 84 / UTM zone 14N (metres)
EXPORT_SCALE = 10            # metres
GEOTIFF_NODATA = -9999       # (kept for consistency with WF01a; no GeoTIFFs in WF02a)
TILE_SCALE = 8               # memory head-room for reduceRegion/reduceToVectors


# -- legacy SCL option ("scl"): used only when CLOUD_MASK_METHOD = "scl"
# SCL classes REMOVED: 0 no data, 1 saturated/defective, 3 cloud shadow,
# 8 cloud medium prob, 9 cloud high prob, 10 thin cirrus, 11 snow/ice
MASK_SCL_CLASSES = [0, 1, 3, 8, 9, 10, 11]
LIST_CLOUD_MAX = 60          # scene CLOUDY_PIXEL_PERCENTAGE limit (scl mode: listing AND mosaic)


# ---- Per-pixel and ROI statistics (identical to WF01a v2.3) -------------------
NDVI_THRESHOLD = 0.25        # pixels with ndvi <= threshold are excluded (m, A, counts)
MESH_NDVI_THRESHOLD = 0.60   # MESH habitat = ndvi > this (patches for MESH only).
                             # Keep FIXED across dates / sites (d limits are pooled by it).
NDBI_BANDS = ("B11", "B8A")  # (SWIR-1, narrow NIR): ndbi = (B11 - B8A) / (B11 + B8A)
NDBI_THRESHOLD = 0.0         # ndbi_unbiased uses ONLY pixels with ndbi > threshold

RAOQ_INPUT = "ndvi"          # Rao's Q is computed on RAW NDVI only (fixed; roistats Y)
RAOQ_RADIUS_PX = 1           # 1 -> 3x3 window (keep 1 for comparability)

MESH_EIGHT_CONNECTED = True  # True = 8-neighbour patches, False = 4-neighbour
MESH_TOTAL_AREA = "valid"    # "valid" = unmasked ROI area | "roi" = circle area


# ---- VIBE Index (VIBEdex)  (identical to WF01b v2.4 Part C) --------------------------------
A_EXPONENT_BINS = [
    (0.2, 0.4, 2.0),
    (0.4, 0.6, 2.5),
    (0.6, 1.0, 3.0),
]

D_CORNERS = {   # (MESH class, RaoQ class): d ; non-decreasing in both inputs
    ("Low", "Low"): 0.6,
    ("Low", "High"): 0.7,
    ("High", "Low"): 0.8,
    ("High", "High"): 1.3,
}

D_CORNERS_V20 = {   # v2.0 table, ONLY for the d_legacy_split audit column
    ("Low", "Low"): 0.7,
    ("Low", "High"): 0.6,
    ("High", "Low"): 0.8,
    ("High", "High"): 1.3,
}

HIGH_LOW_SPLIT = 0.5          # only for the d_legacy_split audit column

D_REF_PCT = (5, 95)
D_MESH_LIMITS = None          # e.g. (0.02, 0.45); set both to override everything else
D_RAOQ_LIMITS = None          # e.g. (0.02, 0.12)
D_REF_ROOT = None             # None = DESKTOP_DIR (same root as WF01b v2.4 by default)

D_REF_POOL = "all"            # "all" = WF01a + WF02a roistats under D_REF_ROOT | "this_run"

D_REF_GLOBS = ("SENTINEL2_*/*_roistats.csv",                        # WF01a runs
               "sits_processed-data_*/roistats_per-date/*_roistats.csv")  # WF02a runs

D_REF_LIMITS_FILE = None      # None = <D_REF_ROOT>/VIBE_d_reference_limits_<settings>.json

D_REF_MATCH_COLUMNS = ["raoq_input", "raoq_radius_px", "ndvi_threshold",
                       "mesh_total_area", "mesh_connectivity", "mesh_ndvi_threshold"]

D_REF_MIN_N = 10              # minimum pooled values before pooled limits are used
D_REF_FREEZE = False          # True = write the pooled limits to the JSON (on purpose, once)

D_PROVISIONAL_LIMITS = {"mesh": (0.0, 1.0), "raoq": (0.0, 0.2)}   # NOT frozen, warning

# ---- Graphics / frequency tables -------------------------------------------------
LATLON_DECIMALS = 6

PLOT_FIG_SIZE = (14, 7)
PLOT_DPI = 200
PLOT_LINE_COLOR = "seagreen"
FREQ_VARIABLES = ["n_px_total", "ndvi_unbiased", "ndbi_unbiased", "raoq_roi",
                  "mesh_total_area", "n_patches", "mesh_relative", "VIBEdex"]

FREQ_N_CLASSES = None         # None = Sturges: ceil(log2(N) + 1); or an int
FREQ_DECIMALS = 4

# ---- Outputs -------------------------------------------------------------------
BUCKET_NAME = "ag-remote-bucket01"
EXPORT_PREFIX_BASE = "UMA_S2"            # per-date roistats: <base>_<YYYYMMDD>_roistats.csv
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "sits_processed-data"
LATLON_PREFIX = None                     # None = lat<LAT>_lon<LON>; or any text

COMPUTE_MODE = "export"      # "export" (GEE batch tasks via the bucket) | "getinfo"
RUN_EXPORT = True            # export mode: start the GEE tasks
RUN_DOWNLOAD = True          # export mode: download the per-date CSVs
SKIP_EXISTING = True         # reuse per-date roistats already in roistats_per-date
WRITE_AUDIT_FILES = True     # audit/ sub-folder (full roistats, VIBE components, key)
EXPORT_TIMEOUT_S = 4 * 60 * 60
POLL_EVERY_S = 30

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert {"B4", "B8"} <= set(BANDS), "BANDS must contain B4 and B8 for NDVI."
assert set(NDBI_BANDS) <= set(BANDS), "BANDS must contain B11 and B8A for NDBI."
assert RAOQ_INPUT == "ndvi", "WF01a v2.2+ / WF02a compute Rao's Q on NDVI only."
assert int(RAOQ_RADIUS_PX) >= 1, "RAOQ_RADIUS_PX must be >= 1 (1 = 3x3)."
assert -1.0 < MESH_NDVI_THRESHOLD < 1.0, "MESH_NDVI_THRESHOLD must be in (-1, 1)."
assert -1.0 <= NDBI_THRESHOLD < 1.0, "NDBI_THRESHOLD must be in [-1, 1)."
assert MESH_TOTAL_AREA in ("valid", "roi")
assert CLOUD_MASK_METHOD in ("csplus", "scl")
assert CS_PLUS_BAND in ("cs", "cs_cdf")
assert 0.0 < CS_PLUS_THRESHOLD < 1.0
assert LIST_ROI_CLEAR, "WF02a selects dates by roi_clear_pct: LIST_ROI_CLEAR must be True."
assert CLEAR_THRESHOLD is None or 0.0 <= CLEAR_THRESHOLD <= 1.0, "CLEAR_THRESHOLD must be 0-1."
assert GROWING_WEEKS is None or 1 <= int(GROWING_WEEKS) <= WEEKS_PER_YEAR
assert COMPUTE_MODE in ("export", "getinfo")
assert D_REF_POOL in ("all", "this_run")
_c = D_CORNERS
assert (_c[("Low", "High")] >= _c[("Low", "Low")] and _c[("High", "High")] >= _c[("High", "Low")]
        and _c[("High", "Low")] >= _c[("Low", "Low")]
        and _c[("High", "High")] >= _c[("Low", "High")]), \
    "D_CORNERS must make d non-decreasing in both MESH and Rao's Q."
assert set(D_CORNERS) == set(D_CORNERS_V20)

# One explicit 10 m grid: pixel edges on multiples of EXPORT_SCALE (centres at ...5 m)
CRS_TRANSFORM = [EXPORT_SCALE, 0, 0, 0, -EXPORT_SCALE, 0]

# Band descriptions (column key)
BAND_INFO = {
    "B2": "blue, native 10 m", "B3": "green, native 10 m", "B4": "red, native 10 m",
    "B5": "red edge 1, native 20 m", "B6": "red edge 2, native 20 m",
    "B7": "red edge 3, native 20 m", "B8": "NIR, native 10 m",
    "B8A": "narrow NIR, native 20 m", "B11": "SWIR-1, native 20 m",
    "B12": "SWIR-2, native 20 m",
}


def col_letter(i):
    """0 -> A, 25 -> Z, 26 -> AA (spreadsheet column letter of position i)."""
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def thr_tag(v):
    """0.25 -> '0p25', 0.0 -> '0', -0.1 -> 'm0p1' (safe in column names)."""
    return f"{v:g}".replace("-", "m").replace(".", "p")


def _norm_setting(v):
    """Comparable text of a roistats setting (WF01b v2.4): 0.25 -> '0p25', 1.0 -> '1'."""
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "na"
    s = str(v).strip()
    try:
        f = float(s)
        if not np.isfinite(f):
            return "na"
        return str(int(f)) if f.is_integer() else thr_tag(f)
    except ValueError:
        return re.sub(r"[^a-z0-9]+", "", s.lower()) or "na"


def run_settings(row, columns):
    """{column: normalized value} for D_REF_MATCH_COLUMNS ('na' if the column is absent)."""
    return {c: (_norm_setting(row[c]) if c in columns else "na") for c in D_REF_MATCH_COLUMNS}


# %%
# =============================================================================
# CREDENTIALS & INITIALISE
# =============================================================================
gac_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
if not gac_path or not os.path.isfile(gac_path):
    sys.exit("GOOGLE_APPLICATION_CREDENTIALS is not set or points to a missing file.")

with open(gac_path) as f:
    gac = json.load(f)

project_id = gac["project_id"]
credentials = ee.ServiceAccountCredentials(gac["client_email"], gac_path)
ee.Initialize(credentials, project=project_id)
assert ee.Number(1).add(1).getInfo() == 2, "Earth Engine basic call failed"

# %%
# =============================================================================
# REGION OF INTEREST (ROI) + EXPORT GRID
# =============================================================================
roi = ee.Geometry.Point(ROI_LON_LAT)
area_of_interest = roi.buffer(BUFFER_M)      # circle: all statistics and CSVs
aoi_box = area_of_interest.bounds()          # square (bounding box)
export_proj = ee.Projection(EXPORT_CRS, CRS_TRANSFORM)   # 10 m grid, edges on multiples of 10 m
metre_proj = ee.Projection(EXPORT_CRS)                    # 1 unit = 1 m (coordinates)

roi_x, roi_y = roi.transform(EXPORT_CRS, 0.01).coordinates().getInfo()
print(f"ROI centre: E {roi_x:.1f}, N {roi_y:.1f}  ({EXPORT_CRS})")

RR = dict(geometry=area_of_interest, crs=EXPORT_CRS, scale=EXPORT_SCALE,
          maxPixels=1e13, tileScale=TILE_SCALE)

# %%
# =============================================================================
# COLLECTION + HELPERS (cloud mask: Cloud Score+ or SCL, scale factor)
# =============================================================================
S2 = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")


def scl_clear(scl):
    """1 = clear, 0 = a class in MASK_SCL_CLASSES (masked where SCL is masked)."""
    return scl.remap(MASK_SCL_CLASSES, [0] * len(MASK_SCL_CLASSES), 1).rename("clear")


def clear_mask(img):
    """Per-image clear mask (1 = keep) for the active CLOUD_MASK_METHOD."""
    if CLOUD_MASK_METHOD == "csplus":
        return img.select(CS_PLUS_BAND).gte(CS_PLUS_THRESHOLD).rename("clear")
    return scl_clear(img.select("SCL"))


def scale_bands(img, apply_mask):
    """Select BANDS, scale DN -> reflectance 0-1, optional resampling + cloud mask."""
    optical = img.select(BANDS).multiply(0.0001)
    if RESAMPLE_20M:
        optical = optical.resample(RESAMPLE_20M)
    if apply_mask:
        optical = optical.updateMask(clear_mask(img))
    return ee.Image(optical.copyProperties(img, ["system:time_start"]))


s2_roi_all = S2.filterBounds(area_of_interest).filterDate(START_DATE, END_DATE)
s2_roi = s2_roi_all
if CLOUD_MASK_METHOD == "csplus":
    # Cloud Score+ images share system:index with S2_SR_HARMONIZED
    s2_roi = s2_roi.linkCollection(ee.ImageCollection(CS_PLUS_COLLECTION), ["cs", "cs_cdf"])
    SCENE_CLOUD_MAX = CSPLUS_SCENE_CLOUD_MAX
    MASK_TXT = f"csplus:{CS_PLUS_BAND}>={CS_PLUS_THRESHOLD:g}"
else:
    SCENE_CLOUD_MAX = LIST_CLOUD_MAX
    MASK_TXT = "scl"

listing = (s2_roi.filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", SCENE_CLOUD_MAX))
           if SCENE_CLOUD_MAX < 100 else s2_roi)
CLOUD_MASK_VALUE = MASK_TXT if APPLY_CLOUD_MASK else "none"
print(f"Cloud mask method: {MASK_TXT}  (applied: {APPLY_CLOUD_MASK}); "
      f"scene-level filter: "
      f"{'none' if SCENE_CLOUD_MAX >= 100 else f'CLOUDY_PIXEL_PERCENTAGE < {SCENE_CLOUD_MAX}'}")

# %%
# =============================================================================
# OUTPUT FOLDER  (single Desktop folder for ALL local outputs)
# =============================================================================
_lon, _lat = ROI_LON_LAT
_dd = LATLON_DECIMALS
LATLON_TAG = LATLON_PREFIX or f"lat{_lat:.{_dd}f}_lon{_lon:.{_dd}f}"
LATLON_LABEL = f"lat {_lat:.{_dd}f}, lon {_lon:.{_dd}f}"
_y0 = pd.Timestamp(START_DATE).strftime("%Y")
_y1 = (pd.Timestamp(END_DATE) - pd.Timedelta(days=1)).strftime("%Y")
YEAR_TAG = _y0 if _y0 == _y1 else f"{_y0}-{_y1}"

OUTPUT_DIR = DESKTOP_DIR / f"{FOLDER_PREFIX}_{LATLON_TAG}_{YEAR_TAG}"
ROISTATS_DIR = OUTPUT_DIR / "roistats_per-date"
AUDIT_DIR = OUTPUT_DIR / "audit"
for _d in (OUTPUT_DIR, ROISTATS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
if WRITE_AUDIT_FILES:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

SITS_ALL_CSV = OUTPUT_DIR / f"sits-all_{LATLON_TAG}_{YEAR_TAG}.csv"
SITS_SELECTED_CSV = OUTPUT_DIR / f"sits-selected_{LATLON_TAG}_{YEAR_TAG}.csv"
PLOT_PNG = OUTPUT_DIR / f"plot_date-vs-VIBEdex_{LATLON_TAG}_{YEAR_TAG}.png"
FREQ_TXT = OUTPUT_DIR / "sits-selected_freq-dist-outputs.txt"
ROISTATS_FULL_CSV = AUDIT_DIR / f"sits-roistats-full_{LATLON_TAG}_{YEAR_TAG}.csv"
VIBE_COMP_CSV = AUDIT_DIR / f"sits-vibe-components_{LATLON_TAG}_{YEAR_TAG}.csv"
COLUMN_KEY_CSV = AUDIT_DIR / "sits_column_key.csv"
BUCKET_DIR = f"WF02a/{LATLON_TAG}_{YEAR_TAG}"      # bucket "folder" for the per-date exports

print("Output folder:", OUTPUT_DIR)

# %%
# =============================================================================
# 1. SEARCH: AVAILABLE DATES FOR THE ROI (one row per date, computed server-side)
#    -> sits-all_<latlon>_<year>.csv
# =============================================================================
n_scenes = listing.size().getInfo()
print(f"Scenes found ({START_DATE} to {END_DATE}): {n_scenes}")
if n_scenes == 0:
    sys.exit("No scenes matched; widen the dates or the scene cloud limit.")

date_list = (
    listing.aggregate_array("system:time_start")
    .map(lambda t: ee.Date(t).format("YYYY-MM-dd"))
    .distinct()
    .sort()
)


def date_summary(ds):
    ds = ee.String(ds)
    d0_ = ee.Date.parse("YYYY-MM-dd", ds)
    day = listing.filterDate(d0_, d0_.advance(1, "day"))
    feat = ee.Feature(None, {
        "date": ds,
        "n_tiles": day.size(),
        "tiles": day.aggregate_array("MGRS_TILE").distinct().join(","),
        "scene_cloud_pct": day.aggregate_mean("CLOUDY_PIXEL_PERCENTAGE"),
    })
    if LIST_ROI_CLEAR:
        has_data = day.select("SCL").mosaic().gt(0).unmask(0)
        clear = day.map(clear_mask).mosaic().unmask(0).And(has_data)
        frac = ee.Image.cat([
            has_data.rename("cover"),                    # ROI has data
            clear.rename("clear"),                       # ROI has clear data (active mask)
        ]).reduceRegion(
            reducer=ee.Reducer.mean(), geometry=area_of_interest,
            crs=EXPORT_CRS, scale=LIST_STATS_SCALE, maxPixels=1e9,
        )
        feat = feat.set({
            "roi_cover_pct": ee.Number(frac.get("cover")).multiply(100),
            "roi_clear_pct": ee.Number(frac.get("clear")).multiply(100),
        })
    return feat


summary = ee.FeatureCollection(date_list.map(date_summary)).getInfo()
dates_df = pd.DataFrame([f["properties"] for f in summary["features"]])
col_order = ["date", "n_tiles", "tiles", "scene_cloud_pct", "roi_cover_pct", "roi_clear_pct"]
dates_df = dates_df[[c for c in col_order if c in dates_df.columns]]
dates_df.index = np.arange(1, len(dates_df) + 1)

dates_df.to_csv(SITS_ALL_CSV, index_label="row")
print("Saved:", SITS_ALL_CSV)

# %%
# =============================================================================
# 2. PAUSE-1: THRESHOLD, REVIEW / ADJUST, FINAL APPROVAL, GROWING WEEKS
# =============================================================================
available = dates_df["date"].tolist()
QUIT_WORDS = ("q", "quit", "exit")


def safe_input(prompt):
    try:
        return input(prompt)
    except EOFError:
        sys.exit("No interactive input available. Set CLEAR_THRESHOLD + AUTO_APPROVE "
                 "(or SELECTED_DATES) and GROWING_WEEKS in the configuration.")


def show_dates(df, selected=None, title=None):
    """Print the date table; with `selected`, a '*' column flags the selected dates."""
    t = df.copy()
    if selected is not None:
        t.insert(0, "sel", np.where(t["date"].isin(selected), "*", ""))
    if title:
        print(f"\n{title}")
    with pd.option_context("display.max_rows", None, "display.width", 140,
                           "display.float_format", "{:.1f}".format):
        print(t)
    print(f"(roi_clear_pct uses the {MASK_TXT} mask)")


def ask_threshold():
    while True:
        s = safe_input("\nEnter the image-selection threshold (0-1) for roi_clear_pct "
                       "(e.g. 0.8 = roi_clear_pct >= 80 %), or q to quit: ").strip()
        if s.lower() in QUIT_WORDS:
            sys.exit("Stopped by user.")
        try:
            v = float(s)
        except ValueError:
            print(f"  '{s}' is not a number, try again.")
            continue
        if 0.0 <= v <= 1.0:
            return v
        print(f"  {v} is outside 0-1, try again.")


def flag_by_threshold(thr):
    """Dates with roi_clear_pct >= 100 * thr (sorted)."""
    pct = pd.to_numeric(dates_df["roi_clear_pct"], errors="coerce")
    return sorted(dates_df.loc[pct >= thr * 100.0 - 1e-9, "date"].tolist())


def parse_dates(text):
    """'3, 5-7 2022-01-06' -> (dates, bad tokens): row numbers, row ranges, or dates."""
    out, bad = set(), []
    for tok in re.split(r"[,\s]+", text.strip()):
        if not tok:
            continue
        if tok in available:
            out.add(tok)
        elif re.fullmatch(r"\d+", tok) and 1 <= int(tok) <= len(available):
            out.add(available[int(tok) - 1])
        elif re.fullmatch(r"\d+-\d+", tok):
            a, b = sorted(int(v) for v in tok.split("-"))
            if 1 <= a and b <= len(available):
                out.update(available[a - 1:b])
            else:
                bad.append(tok)
        else:
            bad.append(tok)
    return sorted(out), bad


def ask_growing_weeks():
    while True:
        s = safe_input(f"\nEnter the number of active growing weeks per year (1-{WEEKS_PER_YEAR}): ")
        if s.strip().lower() in QUIT_WORDS:
            sys.exit("Stopped by user.")
        try:
            w = int(s.strip())
        except ValueError:
            print(f"  '{s}' is not a whole number. Try again.")
            continue
        if 1 <= w <= WEEKS_PER_YEAR:
            return w
        print(f"  {w} is outside 1-{WEEKS_PER_YEAR}. Try again.")


REVIEW_HELP = (
    "\nReview the '*' dates:\n"
    "  a                 approve the '*' dates (final)\n"
    "  + 3, 7-9, DATE    add rows / row ranges / dates\n"
    "  - 12 2022-05-01   remove rows / row ranges / dates\n"
    "  t                 enter a new threshold (re-selects from scratch)\n"
    "  r                 reset to the current threshold selection\n"
    "  q                 quit"
)

threshold_used = CLEAR_THRESHOLD
if SELECTED_DATES is not None:
    _bad = [d for d in SELECTED_DATES if d not in available]
    if _bad:
        sys.exit(f"SELECTED_DATES not in the date list: {_bad}")
    approved = sorted(set(SELECTED_DATES))
    print(f"\nSELECTED_DATES from the configuration: {len(approved)} date(s).")
else:
    show_dates(dates_df, title="2(a)  ALL ACQUISITION DATES")
    thr = CLEAR_THRESHOLD if CLEAR_THRESHOLD is not None else ask_threshold()
    selected = flag_by_threshold(thr)
    if AUTO_APPROVE and CLEAR_THRESHOLD is not None:
        if not selected:
            sys.exit(f"No date reaches roi_clear_pct >= {thr * 100:g} %.")
        print(f"\nAUTO_APPROVE: {len(selected)} date(s) with roi_clear_pct >= {thr * 100:g} %.")
    else:
        while True:
            show_dates(dates_df, selected,
                       title=f"2(c)  * = selected  (threshold {thr:g} -> roi_clear_pct >= "
                             f"{thr * 100:g} %, plus manual changes): {len(selected)} of "
                             f"{len(available)} dates")
            print(REVIEW_HELP)
            cmd = safe_input("Command: ").strip()
            low = cmd.lower()
            if low in ("a", "approve", "y", "yes"):
                if not selected:
                    print("  Nothing is selected - add dates or lower the threshold first.")
                    continue
                break
            if low in QUIT_WORDS:
                sys.exit("Stopped by user.")
            if low == "t":
                thr = ask_threshold()
                selected = flag_by_threshold(thr)
                continue
            if low == "r":
                selected = flag_by_threshold(thr)
                continue
            if cmd[:1] in ("+", "-"):
                ds_, bad_ = parse_dates(cmd[1:])
                if bad_:
                    print(f"  ignored (not a row / range / date in the list): {bad_}")
                if not ds_:
                    print("  no valid date given.")
                    continue
                if cmd[0] == "+":
                    selected = sorted(set(selected) | set(ds_))
                    print(f"  added: {ds_}")
                else:
                    selected = sorted(set(selected) - set(ds_))
                    print(f"  removed: {ds_}")
                continue
            print(f"  '{cmd}' is not a command.")
    approved = selected
    threshold_used = thr

approved_df = dates_df[dates_df["date"].isin(approved)].copy()
show_dates(approved_df, title=f"2(e)  FINAL APPROVED DATES: {len(approved_df)}")

GROWING_WEEKS_USED = int(GROWING_WEEKS) if GROWING_WEEKS is not None else ask_growing_weeks()
F_VAL = GROWING_WEEKS_USED / WEEKS_PER_YEAR
print(f"\n2(f)  growing weeks = {GROWING_WEEKS_USED}  ->  f = {GROWING_WEEKS_USED}/"
      f"{WEEKS_PER_YEAR} = {F_VAL:.4f}")

# %%
# =============================================================================
# 3. CREATE CSV-1: sits-selected_<latlon>_<year>.csv (completed in step 5)
# =============================================================================
SELECTED_BASE_COLS = ["date", "scene_cloud_pct", "roi_cover_pct", "roi_clear_pct"]
approved_df[SELECTED_BASE_COLS].to_csv(SITS_SELECTED_CSV, index=False)
print("Created:", SITS_SELECTED_CSV)

# %%
# =============================================================================
# 4. PPSTATS + ROISTATS PER DATE  (lazy server-side graph, identical to WF01a v2.3)
# =============================================================================
NDBI_SWIR, NDBI_NIR = NDBI_BANDS
T = NDVI_THRESHOLD
TM = MESH_NDVI_THRESHOLD
TB = NDBI_THRESHOLD
NODATA = -9999


def compute_raos_q(image, band_names, radius_px):
    """
    Rao's Q per pixel = mean of all N^2 pairwise Euclidean distances between
    the band vectors of the N = (2r+1)^2 pixels in a square window.
    Called with ONE band (NDVI), so d_ij = |ndvi_i - ndvi_j|.
    `image` must already be on a fixed projection. Pixels whose window
    contains a masked pixel are masked.
    """
    n_side = 2 * radius_px + 1
    n = n_side * n_side
    nb = len(band_names)
    kernel = ee.Kernel.square(radius_px, "pixels")

    nbh = image.neighborhoodToArray(kernel)
    columns = [
        nbh.select(b).arrayReshape(ee.Image(ee.Array([n, 1])), 2) for b in band_names
    ]
    pixels = columns[0]
    for c in columns[1:]:
        pixels = pixels.arrayCat(c, 1)                       # [n, nb]

    p1 = pixels.arrayReshape(ee.Image(ee.Array([n, 1, nb])), 3).arrayRepeat(1, n)
    p2 = pixels.arrayReshape(ee.Image(ee.Array([1, n, nb])), 3).arrayRepeat(0, n)
    dist = p1.subtract(p2).pow(2).arrayReduce(ee.Reducer.sum(), [2]).sqrt()  # [n, n, 1]

    q = dist.arrayReduce(ee.Reducer.mean(), [0, 1]).arrayGet([0, 0, 0]).rename("raoq")

    complete = (
        image.mask().reduce(ee.Reducer.min())
        .reduceNeighborhood(ee.Reducer.min(), kernel)
    )
    return q.updateMask(complete.gt(0))


_w = 2 * RAOQ_RADIUS_PX + 1
_n = _w * _w
print(f"Rao's Q: input = raw NDVI (no rescale), window {_w}x{_w}, distance |ndvi_i - ndvi_j|, "
      f"range 0 .. {2 * 2 * (_n // 2) * (_n - _n // 2) / _n ** 2:.3f} (full NDVI range -1..1)")

# --- one-row table per date. ONE schema: letter = spreadsheet column position.
thr = thr_tag(T)                              # 0.25 -> "0p25"
thr_b = thr_tag(TB)                           # 0.0  -> "0"
COL_N_LOW = f"n_px_ndvi_le_{thr}"
COL_N_HIGH = f"n_px_ndvi_gt_{thr}"
COL_RATIO = f"ratio_gt_{thr}_to_total"
COL_NDVI_MEAN_GT = f"ndvi_mean_gt_{thr}"
COL_NDBI_N_HIGH = f"n_px_ndbi_gt_{thr_b}"
COL_NDBI_MEAN_GT = f"ndbi_mean_gt_{thr_b}"

ROISTATS_SCHEMA = [            # (column, description) -> letter from position (WF01a v2.3)
    ("date", "acquisition date"),                                              # A
    ("cloud_mask", "cloud mask method (csplus:..., scl, none)"),               # B
    ("n_px_total", "valid ROI pixels (ndvi not masked)"),                      # C
    ("ndvi_threshold", "NDVI threshold T"),                                    # D
    (COL_N_LOW, "pixels with ndvi <= T"),                                      # E
    (COL_N_HIGH, "pixels with ndvi > T"),                                      # F
    (COL_RATIO, "n_px_ndvi_gt / n_px_total  (VIBE m)"),                        # G
    ("ndvi_unbiased", "(mean NIR - mean Red)/(sum) over ndvi > T  (VIBE A)"),  # H
    ("raoq_roi", "mean moving-window Rao's Q of NDVI in the ROI"),             # I
    ("mesh_relative", "MESH_raw / A_total (0-1); patches ndvi > T_mesh (AA)"), # J
    ("ndvi_mean_all", "mean per-pixel NDVI, all valid pixels"),                # K
    (COL_NDVI_MEAN_GT, "mean per-pixel NDVI, ndvi > T"),                       # L
    ("n_px_raoq", "pixels with a valid Rao's Q"),                              # M
    ("raoq_radius_px", "Rao's Q window radius (pixels; 1 = 3x3)"),             # N
    ("raoq_normalized",
     "input rescaled 0-1 before Rao's Q (always False, raw NDVI)"),            # O
    ("mesh_raw_m2", "sum(a_i^2)/A_total, m2 (patches ndvi > T_mesh)"),         # P
    ("mesh_raw_ha", "sum(a_i^2)/A_total, ha (patches ndvi > T_mesh)"),         # Q
    ("n_patches", "number of MESH patches (ndvi > T_mesh)"),                   # R
    ("area_total_m2", "A_total, m2"),                                          # S
    ("mesh_total_area", "A_total definition (valid / roi)"),                   # T
    ("ndbi_unbiased",
     f"(mean {NDBI_SWIR} - mean {NDBI_NIR})/(sum) over ndbi > T_ndbi"),        # U
    ("ndbi_threshold", "NDBI threshold T_ndbi"),                               # V
    (COL_NDBI_N_HIGH, "pixels with ndbi > T_ndbi"),                            # W
    (COL_NDBI_MEAN_GT, "mean per-pixel NDBI, ndbi > T_ndbi"),                  # X
    ("raoq_input", "input of Rao's Q (ndvi = NDVI only, d = |ndvi_i - ndvi_j|)"),  # Y
    ("mesh_connectivity", "MESH patch connectivity (8 or 4 neighbours)"),      # Z
    ("mesh_ndvi_threshold",
     "MESH habitat threshold T_mesh (patches = ndvi > T_mesh)"),               # AA
]
ROISTAT_COLUMNS = [c for c, _ in ROISTATS_SCHEMA]
assert len(ROISTAT_COLUMNS) == 27

# Settings of THIS run (used for SKIP_EXISTING and the d reference pool)
_SETTING_VALUES = {
    "raoq_input": RAOQ_INPUT, "raoq_radius_px": RAOQ_RADIUS_PX, "ndvi_threshold": T,
    "mesh_total_area": MESH_TOTAL_AREA,
    "mesh_connectivity": 8 if MESH_EIGHT_CONNECTED else 4,
    "mesh_ndvi_threshold": TM,
}
THIS_RUN_SETTINGS = {c: _norm_setting(_SETTING_VALUES.get(c)) for c in D_REF_MATCH_COLUMNS}


def date_roistats(sel_date):
    """
    Lazy server-side graph for ONE date ("YYYY-MM-DD") -> ee.Feature holding the
    27 WF01a v2.3 roistats. Same code path as WF01a Cells 8-12 (extract, ndvi,
    ndbi, Rao's Q, counts, unbiased NDVI / NDBI, Rao's Q ROI, MESH).
    """
    # --- (a) EXTRACT: all tiles of the date mosaicked, cloud mask, reflectance 0-1
    d0 = ee.Date(sel_date)
    day_collection = listing.filterDate(d0, d0.advance(1, "day"))
    bands_img = (
        day_collection.map(lambda im: scale_bands(im, APPLY_CLOUD_MASK))
        .mosaic()
        .select(BANDS)
    )

    # --- (b) PPSTATS
    ndvi = bands_img.normalizedDifference(["B8", "B4"]).rename("ndvi")
    veg = ndvi.gt(T)                     # 1 = kept (ndvi > T), 0 = excluded
    habitat = ndvi.gt(TM)                # MESH habitat (ndvi > T_mesh)
    ndbi = bands_img.normalizedDifference([NDBI_SWIR, NDBI_NIR]).rename("ndbi")
    built = ndbi.gt(TB)                  # 1 = built-up / bare (ndbi > T_ndbi)
    # Fix the grid BEFORE the window so radius = 10 m pixels
    raoq = compute_raos_q(ndvi.reproject(export_proj), ["ndvi"], RAOQ_RADIUS_PX)

    # --- (c) ROISTATS: counts
    counts = ee.Image.cat([
        ndvi.updateMask(veg.Not()).rename("n_low"),
        ndvi.updateMask(veg).rename("n_high"),
        ndbi.updateMask(built).rename("n_ndbi_high"),
    ]).reduceRegion(reducer=ee.Reducer.count(), **RR)
    n_low = ee.Number(counts.get("n_low"))
    n_high = ee.Number(counts.get("n_high"))
    n_ndbi_high = ee.Number(counts.get("n_ndbi_high"))
    n_total = n_low.add(n_high)
    ratio_high = n_high.divide(n_total.max(1))

    # unbiased NDVI: ratio of the band means over ndvi > T
    veg_means = (
        ee.Image.cat([bands_img.select(["B8", "B4"]), ndvi])
        .updateMask(veg)
        .reduceRegion(reducer=ee.Reducer.mean().unweighted(), **RR)
    )
    nir_bar = ee.Number(veg_means.get("B8"))
    red_bar = ee.Number(veg_means.get("B4"))
    ndvi_unbiased = ee.Number(ee.Algorithms.If(
        n_high.gt(0), nir_bar.subtract(red_bar).divide(nir_bar.add(red_bar)), NODATA))
    ndvi_mean_gt = ee.Number(ee.Algorithms.If(n_high.gt(0), veg_means.get("ndvi"), NODATA))
    ndvi_mean_all = ee.Number(ee.Algorithms.If(
        n_total.gt(0),
        ndvi.reduceRegion(reducer=ee.Reducer.mean().unweighted(), **RR).get("ndvi"),
        NODATA))

    # unbiased NDBI: SAME method, ratio of the band means over ndbi > T_ndbi
    built_means = (
        ee.Image.cat([bands_img.select([NDBI_SWIR, NDBI_NIR]), ndbi])
        .updateMask(built)
        .reduceRegion(reducer=ee.Reducer.mean().unweighted(), **RR)
    )
    swir_bar = ee.Number(built_means.get(NDBI_SWIR))
    nir8a_bar = ee.Number(built_means.get(NDBI_NIR))
    ndbi_unbiased = ee.Number(ee.Algorithms.If(
        n_ndbi_high.gt(0), swir_bar.subtract(nir8a_bar).divide(swir_bar.add(nir8a_bar)),
        NODATA))
    ndbi_mean_gt = ee.Number(ee.Algorithms.If(n_ndbi_high.gt(0), built_means.get("ndbi"),
                                              NODATA))

    # Rao's Q for the ROI
    raoq_stats = raoq.reduceRegion(
        reducer=ee.Reducer.mean().unweighted().combine(ee.Reducer.count(), sharedInputs=True),
        **RR)
    n_raoq = ee.Number(raoq_stats.get("raoq_count"))
    raoq_roi = ee.Number(ee.Algorithms.If(n_raoq.gt(0), raoq_stats.get("raoq_mean"), NODATA))

    # MESH: patches = connected pixels with ndvi > MESH_NDVI_THRESHOLD (habitat)
    patch_img = (
        habitat.selfMask().toInt().rename("veg")
        .addBands(ee.Image.pixelArea().rename("area"))
        .clip(area_of_interest)
    )
    patches = patch_img.reduceToVectors(
        reducer=ee.Reducer.sum(),
        geometry=area_of_interest,
        crs=EXPORT_CRS,
        scale=EXPORT_SCALE,
        geometryType="centroid",
        eightConnected=MESH_EIGHT_CONNECTED,
        labelProperty="veg",
        maxPixels=1e13,
        tileScale=TILE_SCALE,
    )
    patches = patches.map(lambda f: f.set("a2", ee.Number(f.get("sum")).pow(2)))
    sum_a2 = ee.Number(patches.aggregate_sum("a2"))
    n_patches = patches.size()

    area_valid = ee.Number(
        ee.Image.pixelArea().updateMask(ndvi.mask())
        .reduceRegion(reducer=ee.Reducer.sum().unweighted(), **RR).get("area"))
    area_roi = area_of_interest.area(maxError=1)
    area_total = area_valid if MESH_TOTAL_AREA == "valid" else area_roi

    mesh_raw_m2 = sum_a2.divide(area_total)
    mesh_relative = mesh_raw_m2.divide(area_total)

    values = {
        "date": sel_date,
        "cloud_mask": CLOUD_MASK_VALUE,
        "n_px_total": n_total,
        "ndvi_threshold": T,
        COL_N_LOW: n_low,
        COL_N_HIGH: n_high,
        COL_RATIO: ratio_high,
        "ndvi_unbiased": ndvi_unbiased,
        "raoq_roi": raoq_roi,
        "mesh_relative": mesh_relative,
        "ndvi_mean_all": ndvi_mean_all,
        COL_NDVI_MEAN_GT: ndvi_mean_gt,
        "n_px_raoq": n_raoq,
        "raoq_radius_px": RAOQ_RADIUS_PX,
        "raoq_normalized": "False",
        "mesh_raw_m2": mesh_raw_m2,
        "mesh_raw_ha": mesh_raw_m2.divide(1e4),
        "n_patches": n_patches,
        "area_total_m2": area_total,
        "mesh_total_area": MESH_TOTAL_AREA,
        "ndbi_unbiased": ndbi_unbiased,
        "ndbi_threshold": TB,
        COL_NDBI_N_HIGH: n_ndbi_high,
        COL_NDBI_MEAN_GT: ndbi_mean_gt,
        "raoq_input": RAOQ_INPUT,
        "mesh_connectivity": 8 if MESH_EIGHT_CONNECTED else 4,
        "mesh_ndvi_threshold": TM,
    }
    assert set(values) == set(ROISTAT_COLUMNS)
    return ee.Feature(None, values)


def roistats_local_path(ds):
    return ROISTATS_DIR / f"{EXPORT_PREFIX_BASE}_{ds.replace('-', '')}_roistats.csv"


def roistats_blob_prefix(ds):
    return f"{BUCKET_DIR}/{EXPORT_PREFIX_BASE}_{ds.replace('-', '')}_roistats"


def local_roistats_ok(path):
    """True if `path` is a complete roistats CSV made with THIS run's settings."""
    if not path.is_file():
        return False
    try:
        df = pd.read_csv(path)
    except (ValueError, OSError, pd.errors.ParserError):
        return False
    if df.empty or not set(ROISTAT_COLUMNS) <= set(df.columns):
        return False
    r = df.iloc[0]
    return (run_settings(r, df.columns) == THIS_RUN_SETTINGS
            and str(r["cloud_mask"]) == CLOUD_MASK_VALUE
            and _norm_setting(r["ndbi_threshold"]) == _norm_setting(TB))


# %%
# =============================================================================
# 4. COMPUTE ON GEE: one table export per date (or getInfo), polled together
# =============================================================================
todo = [d for d in approved if not (SKIP_EXISTING and local_roistats_ok(roistats_local_path(d)))]
print(f"\nApproved dates: {len(approved)} | already computed locally (same settings): "
      f"{len(approved) - len(todo)} | to compute now: {len(todo)}  (mode: {COMPUTE_MODE})")

export_completed, export_failed, export_unfinished = [], {}, {}

if todo and COMPUTE_MODE == "export" and RUN_EXPORT:
    tasks = {}
    for ds in todo:
        try:
            task = ee.batch.Export.table.toCloudStorage(
                collection=ee.FeatureCollection([date_roistats(ds)]),
                description=f"WF02a_{EXPORT_PREFIX_BASE}_{ds.replace('-', '')}_roistats"[:100],
                bucket=BUCKET_NAME,
                fileNamePrefix=roistats_blob_prefix(ds),
                fileFormat="CSV",
                selectors=ROISTAT_COLUMNS,
            )
            task.start()
            tasks[ds] = task
        except Exception as exc:
            export_failed[ds] = f"could not start: {exc}"
            print(f"  !! {ds}: could not start ({exc}) - other dates continue")
    print(f"Export tasks started: {len(tasks)}")

    t0 = time.time()
    pending = dict(tasks)
    while pending:
        for ds, t in list(pending.items()):
            try:
                status = t.status()
            except Exception as exc:
                print(f"  status check failed for {ds} ({exc}); will retry")
                continue
            state = status.get("state")
            if state == "COMPLETED":
                export_completed.append(ds)
                del pending[ds]
            elif state in ("FAILED", "CANCELLED", "CANCEL_REQUESTED"):
                export_failed[ds] = f"{state}: {status.get('error_message')}"
                print(f"  [{int(time.time() - t0):>5}s] !! {ds}: {export_failed[ds]}")
                del pending[ds]
        print(f"  [{int(time.time() - t0):>5}s] completed {len(export_completed)}, "
              f"failed {len(export_failed)}, pending {len(pending)}")
        if not pending:
            break
        if time.time() - t0 > EXPORT_TIMEOUT_S:
            export_unfinished = {ds: t.id for ds, t in pending.items()}
            print(f"  Timed out after {EXPORT_TIMEOUT_S} s; still running on GEE:")
            for ds, tid in export_unfinished.items():
                print(f"    {ds}  (task id {tid})")
            print("  Re-run later with RUN_EXPORT = False to download them.")
            break
        time.sleep(POLL_EVERY_S)

if todo and COMPUTE_MODE == "export" and RUN_DOWNLOAD:
    client = storage.Client(project=project_id)
    bucket = client.bucket(BUCKET_NAME)
    want = sorted(export_completed) if RUN_EXPORT else todo
    n_dl = 0
    for ds in want:
        blobs = [b for b in client.list_blobs(bucket, prefix=roistats_blob_prefix(ds))
                 if b.name.endswith(".csv")]
        if not blobs:
            print(f"  {ds}: no CSV in gs://{BUCKET_NAME}/{roistats_blob_prefix(ds)}*")
            continue
        newest = max(blobs, key=lambda b: b.updated or datetime.min)
        newest.download_to_filename(str(roistats_local_path(ds)))
        n_dl += 1
    print(f"Downloaded {n_dl} per-date roistats CSV(s) -> {ROISTATS_DIR}")

getinfo_failed = {}
if todo and COMPUTE_MODE == "getinfo":
    for i, ds in enumerate(todo, 1):
        t0 = time.time()
        try:
            props = date_roistats(ds).getInfo()["properties"]
            pd.DataFrame([{c: props.get(c) for c in ROISTAT_COLUMNS}])[ROISTAT_COLUMNS] \
                .to_csv(roistats_local_path(ds), index=False)
            print(f"  [{i}/{len(todo)}] {ds}: done in {time.time() - t0:.0f} s")
        except Exception as exc:
            getinfo_failed[ds] = str(exc)
            print(f"  [{i}/{len(todo)}] !! {ds}: {exc}  (other dates continue; "
                  "try COMPUTE_MODE = 'export')")

# %%
# =============================================================================
# 4. ASSEMBLE THE ROISTATS OF ALL APPROVED DATES
# =============================================================================
frames, missing_dates = [], []
for ds in approved:
    p = roistats_local_path(ds)
    if local_roistats_ok(p):
        frames.append(pd.read_csv(p).iloc[[0]][ROISTAT_COLUMNS])
    else:
        missing_dates.append(ds)
        if p.is_file():
            print(f"  WARNING: {p.name} exists but was made with other settings - not used.")

if not frames:
    sys.exit("No roistats available for any approved date (see the messages above).")
roistats_df = pd.concat(frames, ignore_index=True)
roistats_df["date"] = roistats_df["date"].astype(str)
print(f"\nroistats available for {len(roistats_df)} of {len(approved)} approved date(s).")
if missing_dates:
    print(f"  missing ({len(missing_dates)}): {missing_dates}  -> empty rows in sits-selected")

# NODATA (-9999) -> NaN for every numeric roistat (blank in sits-selected)
rs_clean = roistats_df.copy()
for _c in ROISTAT_COLUMNS:
    if pd.api.types.is_numeric_dtype(rs_clean[_c]):
        rs_clean[_c] = rs_clean[_c].where(rs_clean[_c] != NODATA, np.nan)

# %%
# =============================================================================
# 4(d). VIBE INDEX FUNCTIONS  (identical to WF01b v2.4 Part C)
#   VIBEdex = m * f^2 * (1/A)^exponent * d
# =============================================================================
A_COL = "ndvi_unbiased"      # roistats H
RAOQ_COL = "raoq_roi"        # roistats I
MESH_COL = "mesh_relative"   # roistats J
M_COL = COL_RATIO            # roistats G


def a_exponent(a):
    for k, (lo, hi, ex) in enumerate(A_EXPONENT_BINS):
        last = k == len(A_EXPONENT_BINS) - 1
        if lo <= a < hi or (last and a == hi):
            return ex
    return np.nan


def high_low(v):
    return "High" if v > HIGH_LOW_SPLIT else "Low"


def rescale(x, lo, hi):
    """Linear 0-1 rescale between fixed limits, clipped."""
    if hi <= lo:
        raise ValueError("hi must exceed lo")
    return float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))


def d_continuous(mesh, rao, mesh_lim, rao_lim):
    """Bilinear interpolation between the four D_CORNERS values (monotonic corners)."""
    mm = rescale(mesh, *mesh_lim)
    q = rescale(rao, *rao_lim)
    c = D_CORNERS
    d = (c[("Low", "Low")] * (1 - mm) * (1 - q) + c[("Low", "High")] * (1 - mm) * q
         + c[("High", "Low")] * mm * (1 - q) + c[("High", "High")] * mm * q)
    return d, mm, q


def _valid(v):
    v = np.asarray(v, dtype=float)
    return v[np.isfinite(v) & (v != NODATA)]


def get_d_limits(this_run_df):
    """
    Reference limits (P5, P95) for MESH and Rao's Q, in this order:
      1) D_MESH_LIMITS + D_RAOQ_LIMITS (config)
      2) frozen JSON for THIS run's settings (same file as WF01b v2.4)
      3) pool: D_REF_POOL = "all" -> every roistats CSV under D_REF_ROOT matching
         D_REF_GLOBS (WF01a + WF02a runs; duplicates removed by path and content;
         only rows with the SAME settings), or "this_run" -> the approved dates.
         Frozen to the JSON ONLY if D_REF_FREEZE = True.
      4) D_PROVISIONAL_LIMITS (warning, not frozen)
    """
    settings = dict(THIS_RUN_SETTINGS)
    tag = "-".join(settings[c] for c in D_REF_MATCH_COLUMNS)
    root = Path(D_REF_ROOT).expanduser() if D_REF_ROOT else DESKTOP_DIR
    lim_file = (Path(D_REF_LIMITS_FILE).expanduser() if D_REF_LIMITS_FILE
                else root / f"VIBE_d_reference_limits_{tag}.json")
    print(f"settings of this run ({', '.join(D_REF_MATCH_COLUMNS)}): {tag}")

    def chk(name, lim):
        lo, hi = float(lim[0]), float(lim[1])
        if not (np.isfinite(lo) and np.isfinite(hi) and hi > lo):
            raise ValueError(f"{name} limits invalid: {lim}")
        return lo, hi

    if D_MESH_LIMITS is not None and D_RAOQ_LIMITS is not None:
        return dict(mesh=chk("MESH", D_MESH_LIMITS), raoq=chk("RAOQ", D_RAOQ_LIMITS),
                    source="config (D_MESH_LIMITS, D_RAOQ_LIMITS)", settings=tag)

    if lim_file.is_file():
        js = json.loads(lim_file.read_text())
        js_set = js.get("settings")
        if js_set is not None and js_set != settings:
            print(f"WARNING: frozen file {lim_file.name} was made for settings {js_set}, "
                  f"this run has {settings} -> file NOT used.")
        else:
            if js_set is None:
                print(f"WARNING: frozen file {lim_file.name} has no settings record; "
                      "used as given.")
            return dict(mesh=chk("MESH", js["mesh"]), raoq=chk("RAOQ", js["raoq"]),
                        source=f"frozen file {lim_file}", settings=tag)

    if D_REF_POOL == "this_run":
        mesh_v = _valid(this_run_df[MESH_COL])
        raoq_v = _valid(this_run_df[RAOQ_COL])
        used = [f"this run ({len(this_run_df)} dates)"]
        print(f"d reference pool: this run only ({len(this_run_df)} dates)")
    else:
        found = sorted({p for g in D_REF_GLOBS for p in root.glob(g)})
        files, seen_paths, seen_hash, n_dup = [], set(), set(), 0
        for p in found:
            rp = p.resolve()
            if rp in seen_paths:
                n_dup += 1
                continue
            seen_paths.add(rp)
            try:
                h = hashlib.sha1(rp.read_bytes()).hexdigest()
            except OSError:
                continue
            if h in seen_hash:
                n_dup += 1
                continue
            seen_hash.add(h)
            files.append(rp)

        mesh_l, raoq_l, used, n_other, n_bad = [], [], [], 0, 0
        for p in files:
            try:
                df = pd.read_csv(p)
            except (ValueError, OSError, pd.errors.ParserError):
                n_bad += 1
                continue
            if MESH_COL not in df.columns or RAOQ_COL not in df.columns:
                n_bad += 1
                continue
            keep = np.array([run_settings(r, df.columns) == settings
                             for _, r in df.iterrows()], dtype=bool)
            if not keep.any():
                n_other += 1
                continue
            mesh_l.extend(df.loc[keep, MESH_COL].tolist())
            raoq_l.extend(df.loc[keep, RAOQ_COL].tolist())
            used.append(p)
        mesh_v, raoq_v = _valid(mesh_l), _valid(raoq_l)
        print(f"d reference pool under {root} ({', '.join(D_REF_GLOBS)}): {len(found)} "
              f"file(s) found, {n_dup} duplicate(s) removed, {n_other} with other settings, "
              f"{n_bad} unusable, {len(used)} used")

    n_val = min(mesh_v.size, raoq_v.size)
    lo_p, hi_p = D_REF_PCT
    if n_val >= D_REF_MIN_N:
        mesh_lim = tuple(float(v) for v in np.nanpercentile(mesh_v, [lo_p, hi_p]))
        raoq_lim = tuple(float(v) for v in np.nanpercentile(raoq_v, [lo_p, hi_p]))
        if mesh_lim[1] > mesh_lim[0] and raoq_lim[1] > raoq_lim[0]:
            if D_REF_FREEZE:
                lim_file.write_text(json.dumps(dict(
                    mesh=mesh_lim, raoq=raoq_lim, percentiles=[lo_p, hi_p],
                    settings=settings, settings_tag=tag,
                    n_files=len(used), n_mesh=int(mesh_v.size), n_raoq=int(raoq_v.size),
                    pool=D_REF_POOL, globs=[str(root / g) for g in D_REF_GLOBS],
                    created=datetime.now().isoformat(timespec="seconds"),
                    files=[str(p) for p in used]), indent=2))
                src = f"pooled P{lo_p}/P{hi_p} ({D_REF_POOL}, n = {n_val}), FROZEN to {lim_file}"
            else:
                src = (f"pooled P{lo_p}/P{hi_p} ({D_REF_POOL}, n = {n_val}; NOT frozen, "
                       "set D_REF_FREEZE = True once the set is complete)")
                print("NOTE: pooled d limits are not frozen and will change when dates / "
                      "sites are added.")
            return dict(mesh=mesh_lim, raoq=raoq_lim, source=src, settings=tag)

    print(f"WARNING: only {n_val} comparable reference values (need {D_REF_MIN_N}). Using "
          f"PROVISIONAL limits {D_PROVISIONAL_LIMITS} (not frozen).")
    return dict(mesh=chk("MESH", D_PROVISIONAL_LIMITS["mesh"]),
                raoq=chk("RAOQ", D_PROVISIONAL_LIMITS["raoq"]),
                source="PROVISIONAL (D_PROVISIONAL_LIMITS)", settings=tag)


VIBE_COMPONENT_SCHEMA = [   # (column, description) -> letter from position (WF01b v2.4)
    ("date", "acquisition date (roistats A)"),
    ("Lat", "ROI centre latitude (ROI_LON_LAT)"),
    ("Lon", "ROI centre longitude (ROI_LON_LAT)"),
    ("m", "ratio_gt_<T>_to_total (roistats G)"),
    ("growing_weeks", "active growing weeks"),
    ("f", "growing_weeks / 52"),
    ("A", "ndvi_unbiased (roistats H)"),
    ("exponent", "A exponent from A_EXPONENT_BINS"),
    ("inv_A", "1 / A"),
    ("inv_A_pow", "(1 / A) ^ exponent"),
    ("mesh_relative", "roistats J"),
    ("raoq_roi", "roistats I (Rao's Q of NDVI)"),
    ("mesh_lo", "MESH reference lower limit (P5)"),
    ("mesh_hi", "MESH reference upper limit (P95)"),
    ("raoq_lo", "Rao's Q reference lower limit (P5)"),
    ("raoq_hi", "Rao's Q reference upper limit (P95)"),
    ("mesh_scaled", "MESH rescaled 0-1 between the limits"),
    ("raoq_scaled", "Rao's Q rescaled 0-1 between the limits"),
    ("d", "continuous d (bilinear between D_CORNERS, monotonic)"),
    ("d_legacy_split", "v2.0 d (v2.0 corners, 0.5 split; comparison only)"),
    ("d_limits_source", "where the reference limits came from"),
    ("VIBE-Index", "m * f^2 * (1/A)^exponent * d  (= VIBEdex)"),
    ("d_ref_settings", "run settings used to select the d reference pool"),
]

# %%
# =============================================================================
# 4(d) + 5. VIBEdex PER DATE -> sits-selected_<latlon>_<year>.csv (completed)
# =============================================================================
print("\nVIBE INDEX")
print(f"growing weeks = {GROWING_WEEKS_USED}  ->  f = {F_VAL:.4f}   |   m column (G): {M_COL}")
lims = get_d_limits(rs_clean)
print(f"d reference limits ({lims['source']}):\n"
      f"  MESH  {lims['mesh'][0]:.5f} - {lims['mesh'][1]:.5f}\n"
      f"  RaoQ  {lims['raoq'][0]:.5f} - {lims['raoq'][1]:.5f}")

records = []
for _, r in rs_clean.iterrows():
    mm, A, mesh, rao = (float(r[c]) for c in (M_COL, A_COL, MESH_COL, RAOQ_COL))
    ex = a_exponent(A) if np.isfinite(A) else np.nan
    d_legacy = (D_CORNERS_V20[(high_low(mesh), high_low(rao))]
                if np.isfinite(mesh) and np.isfinite(rao) else np.nan)
    missing = [n for n, v in (("m", mm), ("A", A), ("MESH", mesh), ("RaoQ", rao))
               if not np.isfinite(v) or v == NODATA]
    d, mesh_s, rao_s, inv_A_pow, vibe = (np.nan,) * 5
    if missing:
        print(f"WARNING {r['date']}: no value for {missing}; VIBEdex set to NaN.")
    else:
        d, mesh_s, rao_s = d_continuous(mesh, rao, lims["mesh"], lims["raoq"])
        if np.isnan(ex):
            print(f"WARNING {r['date']}: {A_COL} = {A:.4f} is outside every A bin "
                  "(0.2-1.0); VIBEdex set to NaN.")
        else:
            inv_A_pow = (1.0 / A) ** ex
            vibe = mm * F_VAL ** 2 * inv_A_pow * d
    inv_A = (1.0 / A) if np.isfinite(A) and A != 0 else np.nan
    records.append({
        "date": r["date"], "Lat": float(_lat), "Lon": float(_lon), "m": mm,
        "growing_weeks": GROWING_WEEKS_USED, "f": F_VAL, "A": A, "exponent": ex,
        "inv_A": inv_A, "inv_A_pow": inv_A_pow,
        "mesh_relative": mesh, "raoq_roi": rao,
        "mesh_lo": lims["mesh"][0], "mesh_hi": lims["mesh"][1],
        "raoq_lo": lims["raoq"][0], "raoq_hi": lims["raoq"][1],
        "mesh_scaled": mesh_s, "raoq_scaled": rao_s, "d": d,
        "d_legacy_split": d_legacy, "d_limits_source": lims["source"],
        "VIBE-Index": vibe, "d_ref_settings": lims["settings"],
    })
    print(f"  {r['date']}: m {mm:.4f} | A {A:.4f} (exp {ex}) | MESH {mesh:.4f} -> "
          f"{mesh_s:.3f} | RaoQ {rao:.4f} -> {rao_s:.3f} | d {d:.4f} | VIBEdex {vibe:.6f}")

vibe_all = pd.DataFrame(records)[[c for c, _ in VIBE_COMPONENT_SCHEMA]]

SELECTED_COLUMNS = SELECTED_BASE_COLS + [
    "cloud_mask", "area_total_m2", "n_px_total", "ndvi_threshold", "ndvi_unbiased",
    "ndbi_threshold", "ndbi_unbiased", "raoq_roi", "mesh_connectivity",
    "mesh_ndvi_threshold", "mesh_total_area", "mesh_raw_m2", "n_patches",
    "mesh_relative", "VIBEdex", "VIBEdex_flag",
]
final_df = (
    approved_df[SELECTED_BASE_COLS]
    .merge(rs_clean[[c for c in SELECTED_COLUMNS if c in rs_clean.columns]], on="date",
           how="left")
    .merge(vibe_all[["date", "VIBE-Index"]].rename(columns={"VIBE-Index": "VIBEdex"}),
           on="date", how="left")
)
final_df["VIBEdex"] = pd.to_numeric(final_df["VIBEdex"], errors="coerce").round(6)
final_df["VIBEdex_flag"] = ""
_v = final_df["VIBEdex"]
if _v.notna().any():
    VIBE_MAX, VIBE_MIN, VIBE_MED = float(_v.max()), float(_v.min()), float(_v.median())
    final_df.loc[_v == VIBE_MIN, "VIBEdex_flag"] = "MIN"
    final_df.loc[_v == VIBE_MAX, "VIBEdex_flag"] = "MAX"   # MAX wins if all equal
    MAX_DATES = final_df.loc[_v == VIBE_MAX, "date"].tolist()
    MIN_DATES = final_df.loc[_v == VIBE_MIN, "date"].tolist()
else:
    VIBE_MAX = VIBE_MIN = VIBE_MED = np.nan
    MAX_DATES, MIN_DATES = [], []
final_df = final_df[SELECTED_COLUMNS]
final_df.to_csv(SITS_SELECTED_CSV, index=False)
print("\nSaved:", SITS_SELECTED_CSV)
print(f"  VIBEdex MAX = {VIBE_MAX:.6f} on {MAX_DATES}")
print(f"  VIBEdex MIN = {VIBE_MIN:.6f} on {MIN_DATES}")
print(f"  VIBEdex median = {VIBE_MED:.6f}  ({int(_v.notna().sum())} of {len(final_df)} dates)")

if WRITE_AUDIT_FILES:
    roistats_df.to_csv(ROISTATS_FULL_CSV, index=False)
    vibe_all.to_csv(VIBE_COMP_CSV, index=False)
    SELECTED_DESC = {
        "date": "acquisition date", "scene_cloud_pct": "mean scene CLOUDY_PIXEL_PERCENTAGE",
        "roi_cover_pct": "% of the ROI with data", "roi_clear_pct": "% of the ROI clear (mask)",
        "VIBEdex": "VIBE Index = m * f^2 * (1/A)^exponent * d",
        "VIBEdex_flag": "MAX / MIN VIBEdex of the selected dates",
    }
    SELECTED_DESC.update({c: d for c, d in ROISTATS_SCHEMA if c not in SELECTED_DESC})
    key_rows = []
    for fname, schema in (
            (SITS_ALL_CSV.name, [("row", "row number"), ("date", "acquisition date"),
                                 ("n_tiles", "tiles of the date"), ("tiles", "MGRS tiles"),
                                 ("scene_cloud_pct", "mean scene cloud %"),
                                 ("roi_cover_pct", "% of the ROI with data"),
                                 ("roi_clear_pct", "% of the ROI clear (active mask)")]),
            (SITS_SELECTED_CSV.name, [(c, SELECTED_DESC.get(c, "")) for c in SELECTED_COLUMNS]),
            ("<base>_<YYYYMMDD>_roistats.csv / " + ROISTATS_FULL_CSV.name, ROISTATS_SCHEMA),
            (VIBE_COMP_CSV.name, VIBE_COMPONENT_SCHEMA)):
        for i, (c, desc) in enumerate(schema):
            key_rows.append(dict(file=fname, letter=col_letter(i), column=c, description=desc))
    pd.DataFrame(key_rows).to_csv(COLUMN_KEY_CSV, index=False)
    print(f"Audit files: {ROISTATS_FULL_CSV.name}, {VIBE_COMP_CSV.name}, "
          f"{COLUMN_KEY_CSV.name}  (in {AUDIT_DIR})")

# %%
# =============================================================================
# 6. X-Y PLOT: ACQUISITION DATE vs VIBEdex (max, min, median marked)
# =============================================================================
pdf = final_df[["date", "VIBEdex"]].copy()
pdf["dt"] = pd.to_datetime(pdf["date"])
ok = pdf[pdf["VIBEdex"].notna()]
if ok.empty:
    print("No VIBEdex values - plot skipped.")
else:
    plt.close("all")
    fig, ax = plt.subplots(figsize=PLOT_FIG_SIZE)
    ax.plot(ok["dt"], ok["VIBEdex"], "-o", color=PLOT_LINE_COLOR, ms=4, lw=1.2,
            label="VIBEdex", zorder=3)
    ax.axhline(VIBE_MED, color="grey", ls="--", lw=1,
               label=f"median = {VIBE_MED:.4f}", zorder=2)
    r_max = ok[ok["VIBEdex"] == VIBE_MAX]
    r_min = ok[ok["VIBEdex"] == VIBE_MIN]
    ax.scatter(r_max["dt"], r_max["VIBEdex"], marker="^", s=150, c="red", edgecolors="k",
               zorder=5, label=f"max = {VIBE_MAX:.4f} ({', '.join(r_max['date'])})")
    ax.scatter(r_min["dt"], r_min["VIBEdex"], marker="v", s=150, c="royalblue",
               edgecolors="k", zorder=5,
               label=f"min = {VIBE_MIN:.4f} ({', '.join(r_min['date'])})")
    for _, rr in r_max.iterrows():
        ax.annotate(f"MAX {rr['VIBEdex']:.4f}\n{rr['date']}", (rr["dt"], rr["VIBEdex"]),
                    xytext=(0, 12), textcoords="offset points", ha="center", va="bottom",
                    fontsize=8, color="red")
    for _, rr in r_min.iterrows():
        ax.annotate(f"MIN {rr['VIBEdex']:.4f}\n{rr['date']}", (rr["dt"], rr["VIBEdex"]),
                    xytext=(0, -14), textcoords="offset points", ha="center", va="top",
                    fontsize=8, color="royalblue")
    ax.text(ok["dt"].max(), VIBE_MED, f"  median {VIBE_MED:.4f}", va="bottom", ha="right",
            fontsize=8, color="grey")
    nan_rows = pdf[pdf["VIBEdex"].isna()]
    if not nan_rows.empty:
        ax.scatter(nan_rows["dt"], [0.02] * len(nan_rows), marker="x", c="grey",
                   transform=ax.get_xaxis_transform(), zorder=4,
                   label=f"no VIBEdex ({len(nan_rows)} date(s))")
    ax.margins(y=0.15)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.set_title(f"VIBEdex by acquisition date - {LATLON_LABEL} - {YEAR_TAG}")
    ax.set_xlabel("Acquisition date")
    ax.set_ylabel("VIBEdex")
    ax.grid(alpha=0.3)
    ax.legend(loc="best", fontsize=8)
    _thr_txt = f"{threshold_used:g}" if threshold_used is not None else "n/a (SELECTED_DATES)"
    info = (f"{len(ok)} of {len(pdf)} approved dates with a VIBEdex | clear threshold "
            f"{_thr_txt} | growing weeks {GROWING_WEEKS_USED} (f = {F_VAL:.3f}) | cloud mask "
            f"{CLOUD_MASK_VALUE} | T {T:g}, T_mesh {TM:g}, T_ndbi {TB:g} | d limits: "
            f"{lims['source']}")
    fig.text(0.5, 0.01, "\n".join(textwrap.wrap(info, 170)), ha="center", va="bottom",
             fontsize=8)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(PLOT_PNG, dpi=PLOT_DPI)
    print("Saved:", PLOT_PNG)
    try:
        plt.show()
    except Exception as exc:
        print("On-screen display skipped:", exc)
    plt.close(fig)

# %%
# =============================================================================
# 7. FREQUENCY DISTRIBUTION TABLES -> sits-selected_freq-dist-outputs.txt
# =============================================================================
def sturges(n):
    return max(1, int(np.ceil(np.log2(n) + 1))) if n > 0 else 1


def freq_dist_text(series, name, source, n_classes=None, dec=FREQ_DECIMALS):
    """One frequency table (class intervals [a, b), last [a, b]) in the WF02a text format."""
    num = pd.to_numeric(series, errors="coerce").astype(float)
    valid = num[np.isfinite(num)].to_numpy()
    n_all, n = len(series), len(valid)
    lines = [f"Frequency distribution: {name}", f"Source: {source}",
             f"N = {n}   (skipped blank/non-numeric: {n_all - n})"]

    def table(labels, counts, total, head="Class interval"):
        w = max(26, max(len(s) for s in labels) + 2)
        width = w + 10 + 12 + 12
        out = ["", f"{head:<{w}}{'Freq':>10}{'Rel. freq':>12}{'Cum. freq':>12}", "-" * width]
        cum = 0
        for lab, c in zip(labels, counts):
            cum += int(c)
            out.append(f"{lab:<{w}}{int(c):>10}{c / total:>12.3f}{cum:>12}")
        out += ["-" * width, f"{'Total':<{w}}{total:>10}{1.0:>12.3f}"]
        return out

    if n == 0:
        cats = series.dropna().astype(str).str.strip()
        cats = cats[cats != ""]
        if cats.empty:
            lines.append("No values - no table.")
            return "\n".join(lines)
        vc = cats.value_counts().sort_index()
        lines.append(f"Non-numeric column: category table of {len(cats)} value(s).")
        lines += table([str(k) for k in vc.index], vc.to_numpy(), len(cats),
                       head="Category")
        return "\n".join(lines)

    vmin, vmax, mean = float(valid.min()), float(valid.max()), float(valid.mean())
    sd = float(valid.std(ddof=1)) if n > 1 else 0.0
    lines.append(f"Min = {vmin:.{dec}f}   Max = {vmax:.{dec}f}   Mean = {mean:.{dec}f}   "
                 f"SD = {sd:.{dec}f}")
    k = int(n_classes) if n_classes else sturges(n)
    if vmax == vmin:
        edges, counts = np.array([vmin, vmax]), np.array([n])
    else:
        width = (vmax - vmin) / k
        edges = vmin + width * np.arange(k + 1)
        edges[-1] = vmax
        idx = np.clip(np.floor((valid - vmin) / width).astype(int), 0, k - 1)
        counts = np.bincount(idx, minlength=k)
    labels = []
    for i in range(len(edges) - 1):
        close = "]" if i == len(edges) - 2 else ")"
        labels.append(f"[{edges[i]:.{dec}f}, {edges[i + 1]:.{dec}f}{close}")
    lines += table(labels, counts, n)
    return "\n".join(lines)


blocks = [
    "WF02a frequency distributions of selected roistats + VIBEdex",
    f"File: {SITS_SELECTED_CSV.name}",
    f"Site: {LATLON_LABEL}   Year: {YEAR_TAG}   Dates: {len(final_df)}",
    f"Classes: {'Sturges, ceil(log2(N) + 1)' if not FREQ_N_CLASSES else FREQ_N_CLASSES}; "
    f"intervals [a, b), last [a, b]; SD = sample standard deviation",
    f"Created: {datetime.now().isoformat(timespec='seconds')}",
    "",
]
for var in FREQ_VARIABLES:
    if var not in final_df.columns:
        blocks += [f"Frequency distribution: {var}", "Column not found - skipped.", ""]
        continue
    blocks += [freq_dist_text(final_df[var], var, SITS_SELECTED_CSV.name, FREQ_N_CLASSES), "",
               ""]
FREQ_TXT.write_text("\n".join(blocks), encoding="utf-8")
print("Saved:", FREQ_TXT)

# %%
# =============================================================================
# 8. DONE: outputs in ONE Desktop folder
# =============================================================================
print("\nAll outputs in:", OUTPUT_DIR)
for p in (SITS_ALL_CSV, SITS_SELECTED_CSV, PLOT_PNG, FREQ_TXT):
    print(f"  {'OK ' if p.is_file() else '-- '} {p.name}")
print(f"  per-date roistats: {len(list(ROISTATS_DIR.glob('*_roistats.csv')))} file(s) in "
      f"{ROISTATS_DIR.name}/")
if export_failed or export_unfinished or getinfo_failed or missing_dates:
    print(f"NOTE: failed {len(export_failed) + len(getinfo_failed)}, unfinished "
          f"{len(export_unfinished)}, dates without roistats {len(missing_dates)} "
          "(re-run: completed dates are reused with SKIP_EXISTING = True).")
print("Done.")
