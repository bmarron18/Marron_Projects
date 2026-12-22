#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 28 Nov 2026
Modified: 12 Dec 2026
Authors : bruce-vdb, claude

-----------------------------------------------------------------------------
RL_WF01a_v3.0.py  <== short name
RL_WF01a_PULL-sentinel2_SELECT-date_CALC-ndvi+ndbi+roistats+VIBEdex_BUILD-csv+png+html_v3.0.py
-----------------------------------------------------------------------------
  "eod" = Earth-observation date (ONE Sentinel-2 acquisition date, ONE circular ROI).
  "sits" = satellite image time series (the table of all dates searched).

  1. SEARCH   COPERNICUS/S2_SR_HARMONIZED for every acquisition date that
              covers the ROI between START_DATE and END_DATE. For each date:
              number of tiles, scene cloud %, % of the ROI covered, % of the
              ROI clear (active cloud mask).
              -> sits-all_<sits-year>_lat<LAT>_lon<LON>.csv
                 (row, date, tiles_ct, scene_cloud_pct, roi_cover_pct,
                  roi_clear_pct, cloud_mask)        (same file as WF02a v3.0)
  2. PAUSE    The script asks for ONE date (date or row number) and the number
              of growing weeks per year (VIBEdex f). Set SELECTED_DATE and
              GROWING_WEEKS to skip the prompts.
  3. EXTRACT  Bands B2, B3, B4, B5, B6, B7, B8, B8A, B11 (all tiles of the date
              mosaicked, cloud mask, reflectance 0-1).
              Cloud mask: CLOUD_MASK_METHOD = "csplus" (Cloud Score+, cs_cdf) or "scl".
  4. PPSTATS  (per-pixel statistics)
              ndvi = (B8 - B4) / (B8 + B4)
              ndbi = (B11 - B8A) / (B11 + B8A)
              raoq = Rao's Q of NDVI: mean pairwise |ndvi_i - ndvi_j| over all
                     pixel pairs of a (2r+1) x (2r+1) moving window (3x3).
                     Raw NDVI, NO rescaling.
  5. ROISTATS (Region-of-Interest statistics, v3.0 schema A..R, see ROISTATS_V3_SCHEMA)
              i)   Rao's Q for the ROI          = mean of the raoq ppstat       (M)
              ii)  effective mesh size MESH     = sum(a_i^2) / A_total, m2       (P)
                   patches a_i = connected pixels with ndvi > MESH_NDVI_THRESHOLD
                   A_total = valid (unmasked) ROI area                          (C)
                   MESH relative (0-1) = P / C   (used by the VIBEdex d)
              iii) unbiased ROI NDVI = (mean B8 - mean B4)/(mean B8 + mean B4),
                   ONLY pixels with ndvi > NDVI_THRESHOLD                       (G)
              iv)  unbiased ROI NDBI = (mean B11 - mean B8A)/(mean B11 + mean B8A),
                   ONLY pixels with ndbi > NDBI_THRESHOLD                       (I)
              v)   VIBEdex = m * f^2 * (1/A)^exponent * d                       (R)
                   m = F, f = growing weeks / 52, A = G,
                   d = bilinear between D_CORNERS of MESH relative and Rao's Q,
                       both rescaled 0-1 between the D_LIMITS reference limits
  6. EXPORTS  (all into ONE folder on the Desktop)
        <DESKTOP_DIR>/eod_<date>_lat<LAT>_lon<LON>/
            sits-all_<sits-year>_lat<LAT>_lon<LON>.csv
            roistats_<date>_lat<LAT>_lon<LON>.csv          one row, columns A..R
            ppbands+ppstats_<date>_lat<LAT>_lon<LON>.csv   x, y (UTM m, pixel CENTRES),
                                                           B2..B8A, B11, ndvi, raoq, ndbi
            column-key_<date>_lat<LAT>_lon<LON>.csv        file, letter, column, description
            grid_check_<date>_lat<LAT>_lon<LON>.csv        value-based .tif vs CSV check
            map_<date>_lat<LAT>_lon<LON>.html              interactive map
            ndvi-hstgrm_<date>_lat<LAT>_lon<LON>.png       NDVI classes + histogram
            RGB_<date>_lat<LAT>_lon<LON>.png               true colour image
            ndvi_ / raoq_ / ndbi_<date>_lat<LAT>_lon<LON>.tif   (EXPORT_GEOTIFFS), noData -9999
            mesh_<date>_lat<LAT>_lon<LON>.tif              (EXPORT_MESH_TIF) 2 bands:
                                                           1 patch_id (1 = largest, 0 = no patch)
                                                           2 patch_area_m2
                                                           -9999 = outside ROI / cloud / no data
     <date> = YYYY-MM-DD, <sits-year> = year of START_DATE (or YYYY-YYYY)

V3.0 changes (vs V2.3)
  * SCHEMA  roistats restructured and renamed (A row ... R VIBEdex), identical to the
            per-date roistats of WF02a v3.0. raoq_normalized and mesh_total_area
            removed; MESH_TOTAL_AREA removed (A_total is ALWAYS the valid ROI area).
  * VIBEdex computed here (column R): GROWING_WEEKS prompt, shared VIBE block.
            d reference limits come from the in-code table D_LIMITS (keyed by the
            run-settings tag); the JSON file machinery and the legacy d
            (d_legacy_split, D_CORNERS_V20, HIGH_LOW_SPLIT, high_low) are removed.
  * NAMES   all outputs renamed (<product>_<date>_lat<LAT>_lon<LON>.<ext>), folder
            eod_<date>_lat<LAT>_lon<LON>. Bucket files go to gs://<bucket>/WF01a/<tag>/.
            The raw GEE roistats table is read into memory (not saved locally).
  * SITS    sits-all CSV restructured (tiles_ct, cloud_mask), same as WF02a v3.0.

Method notes
  * B5, B6, B7, B8A, B11 are native 20 m, resampled to the 10 m grid (nearest by
    default). NDVI (and so Rao's Q) uses only native 10 m bands (B4, B8).
  * Rao's Q input (NDVI) is reprojected to the 10 m grid BEFORE the window.
    Pixels whose window contains a masked pixel are masked.
  * MESH uses reduceToVectors; patches are cut at the ROI boundary.
  * NDVI classes: class i holds EDGES[i] < ndvi <= EDGES[i+1], i.e. (a, b].
  * roistats NODATA (-9999, e.g. no pixel above a threshold) is kept as -9999.

  NB
    * The script PAUSES after the date search (set SELECTED_DATE, GROWING_WEEKS).
    * Raise TILE_SCALE if exports fail with "User memory limit exceeded".
    * To redraw the PNG / redo the grid check / recompute VIBEdex from existing files:
      set SELECTED_DATE, RUN_EXPORT = False and RUN_DOWNLOAD = False.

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

  3. Paste the frozen d reference limits into D_LIMITS (same table in WF01a, WF01b, WF02a).

  4. Run:  python3 RL_WF01a_v3.0.py   (or cell by cell in Spyder)

  5. Clean the bucket (WF01a writes into gs://<bucket>/WF01a/...):
 <<< bash
     gcloud storage ls -l --recursive gs://ag-remote-bucket01/

     gcloud storage rm --recursive gs://ag-remote-bucket01/WF01a/
>>>

"""
# %%
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch, Circle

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

LIST_ROI_CLEAR = True        # also compute ROI coverage / clear % per date (server-side)
LIST_STATS_SCALE = 60        # metres; coarse scale is enough for the date table

# ---- Date selection / growing season -----------------------------------------
SELECTED_DATE = None         # None = ask at run time; or e.g. "2022-01-04"
GROWING_WEEKS = None         # None = ask (1-52); VIBEdex f = GROWING_WEEKS / WEEKS_PER_YEAR
WEEKS_PER_YEAR = 52

# ---- Bands, cloud mask, export grid ------------------------------------------
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11"]
APPLY_CLOUD_MASK = True

CLOUD_MASK_METHOD = "csplus"    # "csplus" = Cloud Score+ (recommended) | "scl" = legacy

# -- Cloud Score+ (option "csplus")
CS_PLUS_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CS_PLUS_BAND = "cs_cdf"      # "cs_cdf" (recommended) or "cs"
CS_PLUS_THRESHOLD = 0.60     # keep pixels with cs_cdf >= threshold (usual range 0.50-0.65)
CSPLUS_SCENE_CLOUD_MAX = 100 # 100 = NO scene-level filter (every tile of the date is used)

RESAMPLE_20M = None          # None (nearest) | "bilinear" | "bicubic"

EXPORT_CRS = "EPSG:32614"    # WGS 84 / UTM zone 14N (metres)
EXPORT_SCALE = 10            # metres
GEOTIFF_NODATA = -9999       # written for masked pixels in every exported GeoTIFF
TILE_SCALE = 8               # memory head-room for sample/reduceRegion/reduceToVectors

# -- legacy SCL option ("scl"): used only when CLOUD_MASK_METHOD = "scl"
# SCL classes REMOVED: 0 no data, 1 saturated/defective, 3 cloud shadow,
# 8 cloud medium prob, 9 cloud high prob, 10 thin cirrus, 11 snow/ice
MASK_SCL_CLASSES = [0, 1, 3, 8, 9, 10, 11]
LIST_CLOUD_MAX = 60          # scene CLOUDY_PIXEL_PERCENTAGE limit (scl mode: listing AND mosaic)

# ---- Per-pixel and ROI statistics (SHARED: WF01a v3.0 = WF02a v3.0) -----------
NDVI_THRESHOLD = 0.25        # pixels with ndvi <= threshold are excluded (m, A)
MESH_NDVI_THRESHOLD = 0.60   # MESH habitat = ndvi > this (patches for MESH only).
                             # Keep FIXED across dates / sites (D_LIMITS are keyed by it).
NDBI_BANDS = ("B11", "B8A")  # (SWIR-1, narrow NIR): ndbi = (B11 - B8A) / (B11 + B8A)
NDBI_THRESHOLD = 0.0         # ndbi unbiased mean uses ONLY pixels with ndbi > threshold
RAOQ_INPUT = "ndvi"          # Rao's Q is computed on RAW NDVI only (fixed)
RAOQ_RADIUS_PX = 1           # 1 -> 3x3 window (keep 1 for comparability)
MESH_EIGHT_CONNECTED = True  # True = 8-neighbour patches, False = 4-neighbour
                             # (A_total is ALWAYS the valid, unmasked ROI area)

# ---- VIBE Index (VIBEdex) -- SHARED v3.0 configuration (WF01a, WF01b, WF02a) ----
A_EXPONENT_BINS = [          # (lo, hi, exponent): lo <= A < hi; the last bin includes hi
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

# d reference limits (P5, P95) of MESH relative (= mesh_area-m2 / total_area-m2) and of
# Rao's Q (raoq_mean_roi), keyed by the run-settings tag
#   <raoq_spectral-input>-<raoq_px-ct-window>-<ndvi_threshold>-valid-<mesh_neighbors>-<mesh_habitat-threshold>
# ("valid" = A_total is the valid ROI area; fixed since v3.0 and kept in the tag so the
#  v2.x keys stay unchanged). KEEP FIXED across dates and sites.
# Replaces the v2.x file VIBE_d_reference_limits_<tag>.json: copy its "mesh" and "raoq"
# pairs here, or paste the entry printed by derive_d_limits() (DERIVE_D_LIMITS = True).
D_LIMITS = {
    # Reference limits (P5, P95) frozen on <date> from n = <n> roistats values.
    # "ndvi-1-0p25-valid-8-0p6": dict(mesh=(<lo>, <hi>), raoq=(<lo>, <hi>)),
}
D_LIMITS_FALLBACK = "provisional"   # tag not in D_LIMITS: "provisional" = warn and use
                                    # D_PROVISIONAL_LIMITS | "error" = stop (KeyError)
D_PROVISIONAL_LIMITS = {"mesh": (0.0, 1.0), "raoq": (0.0, 0.2)}

DERIVE_D_LIMITS = False      # True = print P5/P95 of all comparable roistats (nothing written)
D_REF_ROOT = None            # None = DESKTOP_DIR (WF01a, WF02a) / parent of DATA_DIR (WF01b)
D_REF_PCT = (5, 95)
D_REF_MIN_N = 10             # minimum pooled values before limits are derived
D_REF_GLOBS = (
    "eod_*/roistats_*.csv",                                     # WF01a v3.0
    "sits_processed-data_*/roistats_per-date/roistats_*.csv",   # WF02a v3.0
    "SENTINEL2_*/*_roistats.csv",                               # WF01a v2.x
    "sits_processed-data_*/roistats_per-date/*_roistats.csv",   # WF02a v1.0
)

# ---- Value-based grid check (pixel CSV vs every downloaded .tif) -------------
RUN_GRID_CHECK = True        # needs tifffile + imagecodecs (skipped with a message if missing)
GRID_CHECK_TOL = 1e-4        # |tif - csv| <= tol * max(1, |csv|)  (float32 vs CSV text)
GRID_CHECK_MIN_AGREE = 0.999 # share of CSV pixels that must agree at the nominal position

# ---- Graphics -----------------------------------------------------------------
SITE_NAME = "UMA"
LATLON_DECIMALS = 6          # lat<LAT>_lon<LON> in all file names (6 = exact ROI point)
LATLON_PREFIX = None         # None = lat<LAT>_lon<LON>; or any text

# Class i holds EDGES[i] < ndvi <= EDGES[i+1]  -> (a, b]; same in WF01b
EDGES = [-1.0, 0.25, 0.4, 0.6, 0.8, 1.0]
LABELS = [
    "<= 0.25  (bare / excluded)",
    "0.25 - 0.40  (sparse veg)",
    "0.40 - 0.60  (moderate veg)",
    "0.60 - 0.80  (dense veg)",
    "> 0.80  (very dense veg)",
]
COLORS = ["#d73027", "#fee08b", "#a6d96a", "#1a9641", "#00441b"]
HIST_BINS = 60
FIG_SIZE = (20, 10)          # SHARED with the WF01b *-hstgrm figures
FIG_DPI = 250
FIG_WIDTH_RATIOS = [1.7, 1]

RING_RADII = [100, 500, 1000, 2000]   # metres, centred on ROI_LON_LAT
RING_COLOR = "black"
RING_LW = 0.8
RING_LABELS = True

RGB_VIS = {"min": 0.0, "max": 0.3, "gamma": 1.4}
RGB_PNG_PIXELS = 1024
RGB_APPLY_CLOUD_MASK = False

NDBI_MAP_VIS = {"min": -0.4, "max": 0.3,
                "palette": ["1a9641", "a6d96a", "ffffbf", "fdae61", "d7191c"]}

# ---- Outputs -------------------------------------------------------------------
BUCKET_NAME = "ag-remote-bucket01"
BUCKET_ROOT = "WF01a"                    # gs://<bucket>/WF01a/<date>_lat<LAT>_lon<LON>/...
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "eod"                    # <DESKTOP_DIR>/eod_<date>_lat<LAT>_lon<LON>

EXPORT_GEOTIFFS = True       # ndvi, raoq, ndbi .tif
EXPORT_MESH_TIF = True       # mesh .tif
EXPORT_RGB = True
MAKE_MAP = True
RUN_EXPORT = True
RUN_DOWNLOAD = True
EXPORT_TIMEOUT_S = 45 * 60
POLL_EVERY_S = 15

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert {"B4", "B8"} <= set(BANDS), "BANDS must contain B4 and B8 for NDVI."
assert set(NDBI_BANDS) <= set(BANDS), "BANDS must contain B11 and B8A for NDBI."
assert RAOQ_INPUT == "ndvi", "Rao's Q is computed on NDVI only."
assert int(RAOQ_RADIUS_PX) >= 1, "RAOQ_RADIUS_PX must be >= 1 (1 = 3x3)."
assert len(LABELS) == len(COLORS) == len(EDGES) - 1, "EDGES / LABELS / COLORS mismatch."
assert NDVI_THRESHOLD in EDGES, "Put NDVI_THRESHOLD in EDGES so the map shows the excluded class."
assert -1.0 < MESH_NDVI_THRESHOLD < 1.0, "MESH_NDVI_THRESHOLD must be in (-1, 1)."
assert -1.0 <= NDBI_THRESHOLD < 1.0, "NDBI_THRESHOLD must be in [-1, 1)."
assert CLOUD_MASK_METHOD in ("csplus", "scl")
assert CS_PLUS_BAND in ("cs", "cs_cdf")
assert 0.0 < CS_PLUS_THRESHOLD < 1.0
assert 0.0 < GRID_CHECK_MIN_AGREE <= 1.0
assert GROWING_WEEKS is None or 1 <= int(GROWING_WEEKS) <= WEEKS_PER_YEAR

# One explicit 10 m grid: pixel edges on multiples of EXPORT_SCALE (centres at ...5 m)
CRS_TRANSFORM = [EXPORT_SCALE, 0, 0, 0, -EXPORT_SCALE, 0]

# Band descriptions for the pixel-CSV column key
BAND_INFO = {
    "B2": "blue, native 10 m", "B3": "green, native 10 m", "B4": "red, native 10 m",
    "B5": "red edge 1, native 20 m", "B6": "red edge 2, native 20 m",
    "B7": "red edge 3, native 20 m", "B8": "NIR, native 10 m",
    "B8A": "narrow NIR, native 20 m", "B11": "SWIR-1, native 20 m",
    "B12": "SWIR-2, native 20 m",
}


# %%
# =============================================================================
# SHARED v3.0 BLOCK  (identical in RL_WF01a_v3.0, RL_WF01b_v3.0, RL_WF02a_v3.0)
#   roistats v3.0 schema, run-settings tag, VIBE Index (VIBEdex), d reference limits
# =============================================================================
NODATA = -9999               # roistats "no value" code

ROISTATS_V3_SCHEMA = [   # (v3.0 column, internal name, description); letter = position
    ("row", None, "row number"),                                                    # A
    ("date", "date", "acquisition date (YYYY-MM-DD)"),                              # B
    ("total_area-m2", "area_total_m2",
     "A_total = valid (unmasked) ROI area, m2"),                                    # C
    ("total_px_ct", "n_px_total", "valid ROI pixels (ndvi not masked)"),            # D
    ("ndvi_threshold", "ndvi_threshold", "NDVI threshold T"),                       # E
    ("ndvi-px-ct_to_total-px-ct", "ndvi_ratio",
     "pixels with ndvi > T / total_px_ct  (VIBEdex m)"),                            # F
    ("ndvi_unbsed-mean_roi", "ndvi_unbiased",
     "unbiased ROI NDVI = (mean B8 - mean B4)/(mean B8 + mean B4) over ndvi > T "
     "(VIBEdex A)"),                                                                # G
    ("ndbi_threshold", "ndbi_threshold", "NDBI threshold T_ndbi"),                  # H
    ("ndbi_unbsed-mean_roi", "ndbi_unbiased",
     "unbiased ROI NDBI = (mean B11 - mean B8A)/(mean B11 + mean B8A) over "
     "ndbi > T_ndbi"),                                                              # I
    ("raoq_spectral-input", "raoq_input",
     "spectral input of Rao's Q (ndvi: d_ij = |ndvi_i - ndvi_j|)"),                 # J
    ("raoq_px-ct-window", "raoq_radius_px",
     "Rao's Q moving-window radius in pixels (1 = 3x3 window)"),                    # K
    ("raoq_px-ct", "n_px_raoq", "pixels with a valid Rao's Q"),                     # L
    ("raoq_mean_roi", "raoq_roi", "ROI mean of the moving-window Rao's Q of NDVI"), # M
    ("mesh_neighbors", "mesh_connectivity",
     "MESH patch connectivity (8 or 4 neighbours)"),                                # N
    ("mesh_habitat-threshold", "mesh_ndvi_threshold",
     "MESH habitat threshold T_mesh (patches = ndvi > T_mesh)"),                    # O
    ("mesh_area-m2", "mesh_raw_m2",
     "effective mesh size sum(a_i^2)/A_total, m2 (MESH relative = P / C)"),         # P
    ("mesh_patches_ct", "n_patches", "number of MESH patches (ndvi > T_mesh)"),     # Q
    ("VIBEdex", "VIBEdex", "VIBE Index = m * f^2 * (1/A)^exponent * d"),            # R
]
VIBEDEX_FLAG_SPEC = ("VIBEdex_flag", "VIBEdex_flag",
                     "MAX / MIN VIBEdex of the selected dates (WF02a)")             # S
ROISTATS_V3_COLUMNS = [c for c, _, _ in ROISTATS_V3_SCHEMA]
V3_TO_INTERNAL = {v3: i for v3, i, _ in ROISTATS_V3_SCHEMA + [VIBEDEX_FLAG_SPEC] if i}
V3_LETTER = {c: None for c in []}
V3_LETTER = {}
V3_TEXT = {"date", "raoq_input", "VIBEdex_flag"}
V3_INT = {"n_px_total", "raoq_radius_px", "n_px_raoq", "mesh_connectivity", "n_patches"}
_INTERNAL_SKIP_NUMERIC = V3_TEXT | {"row", "cloud_mask", "mesh_total_area", "raoq_normalized"}


def col_letter(i):
    """0 -> A, 25 -> Z, 26 -> AA (spreadsheet column letter of position i)."""
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


V3_LETTER = {c: col_letter(i) for i, (c, _, _) in
             enumerate(ROISTATS_V3_SCHEMA + [VIBEDEX_FLAG_SPEC])}


def thr_tag(v):
    """0.25 -> '0p25', 0.0 -> '0', -0.1 -> 'm0p1' (safe in names)."""
    return f"{v:g}".replace("-", "m").replace(".", "p")


def _norm_setting(v):
    """Comparable text of a setting: 0.25 -> '0p25', 1.0 -> '1', 'Valid' -> 'valid'."""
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


def settings_tag(raoq_input, raoq_radius_px, ndvi_threshold, mesh_neighbors,
                 mesh_threshold, total_area="valid"):
    """Run-settings tag = key of D_LIMITS, e.g. 'ndvi-1-0p25-valid-8-0p6'."""
    return "-".join(_norm_setting(v) for v in (raoq_input, raoq_radius_px, ndvi_threshold,
                                               total_area, mesh_neighbors, mesh_threshold))


def row_settings_tag(r):
    """Settings tag of ONE internal roistats row (dict or pandas Series)."""
    return settings_tag(r.get("raoq_input"), r.get("raoq_radius_px"), r.get("ndvi_threshold"),
                        r.get("mesh_connectivity"), r.get("mesh_ndvi_threshold"),
                        r.get("mesh_total_area", "valid"))


def _num(v):
    """float, or NaN for missing / non-numeric / NODATA."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return np.nan
    return f if np.isfinite(f) and f != NODATA else np.nan


def roistats_internal(df):
    """
    roistats table (v3.0 names, GEE internal names, or v2.x / v1.0 names) -> internal
    names. NODATA -> NaN in numeric columns; mesh_relative = mesh_raw_m2 / area_total_m2.
    """
    out = df.rename(columns=V3_TO_INTERNAL)
    if "ndvi_ratio" not in out.columns:
        hits = [c for c in out.columns if re.fullmatch(r"ratio_gt_.+_to_total", str(c))]
        if len(hits) == 1:
            out = out.rename(columns={hits[0]: "ndvi_ratio"})
    out = out.copy()
    if "mesh_total_area" not in out.columns:
        out["mesh_total_area"] = "valid"
    for c in out.columns:
        if c in _INTERNAL_SKIP_NUMERIC:
            continue
        num = pd.to_numeric(out[c], errors="coerce")
        if num.notna().sum() == out[c].notna().sum():          # a numeric column
            out[c] = num.where(num != NODATA)
    if {"mesh_raw_m2", "area_total_m2"} <= set(out.columns):
        a = out["area_total_m2"]
        out["mesh_relative"] = (out["mesh_raw_m2"] / a).where(a > 0)
    if "date" in out.columns:
        out["date"] = out["date"].astype(str)
    return out


def roistats_v3(df_int, rows=None, flag=False, blank_nodata=False):
    """
    Internal-name table -> v3.0 roistats table (A..R, plus S VIBEdex_flag if flag).
    blank_nodata=False: missing numbers are written as NODATA (-9999); True: empty.
    """
    schema = ROISTATS_V3_SCHEMA + ([VIBEDEX_FLAG_SPEC] if flag else [])
    n = len(df_int)
    cols = {}
    for v3, internal, _ in schema:
        if internal is None:
            cols[v3] = list(rows) if rows is not None else list(range(1, n + 1))
            continue
        if internal in df_int.columns:
            vals = df_int[internal].reset_index(drop=True)
        else:
            vals = pd.Series([np.nan] * n)
        if internal in V3_TEXT:
            cols[v3] = vals.where(vals.notna(), "") if internal == "VIBEdex_flag" else vals
            continue
        num = pd.to_numeric(vals, errors="coerce").astype(float)
        num = num.where(num != NODATA)
        if internal == "VIBEdex":
            num = num.round(6)
        if not blank_nodata:
            num = num.fillna(NODATA)
        if internal in V3_INT:
            num = num.round().astype("Int64")
        cols[v3] = num
    return pd.DataFrame(cols)


def a_exponent(a):
    for k, (lo, hi, ex) in enumerate(A_EXPONENT_BINS):
        last = k == len(A_EXPONENT_BINS) - 1
        if lo <= a < hi or (last and a == hi):
            return ex
    return np.nan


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


def _chk_lim(name, lim):
    lo, hi = float(lim[0]), float(lim[1])
    if not (np.isfinite(lo) and np.isfinite(hi) and hi > lo):
        raise ValueError(f"{name} limits invalid: {lim}")
    return lo, hi


def get_d_limits(tag):
    """d reference limits (P5, P95) for the settings tag, from the in-code D_LIMITS table."""
    if tag in D_LIMITS:
        lim = D_LIMITS[tag]
        return dict(mesh=_chk_lim("MESH", lim["mesh"]), raoq=_chk_lim("RAOQ", lim["raoq"]),
                    source=f"D_LIMITS[{tag!r}]", settings=tag)
    msg = (f"No d reference limits for settings {tag}; derive them first "
           "(DERIVE_D_LIMITS = True / derive_d_limits()) and add them to D_LIMITS.")
    if D_LIMITS_FALLBACK != "provisional":
        raise KeyError(msg)
    print(f"WARNING: {msg} Using PROVISIONAL limits {D_PROVISIONAL_LIMITS}.")
    return dict(mesh=_chk_lim("MESH", D_PROVISIONAL_LIMITS["mesh"]),
                raoq=_chk_lim("RAOQ", D_PROVISIONAL_LIMITS["raoq"]),
                source="PROVISIONAL (D_PROVISIONAL_LIMITS)", settings=tag)


VIBE_COMPONENT_SCHEMA = [   # (column, description) -> letter from position
    ("date", "acquisition date (roistats B)"),
    ("Lat", "ROI centre latitude (ROI_LON_LAT)"),
    ("Lon", "ROI centre longitude (ROI_LON_LAT)"),
    ("m", "ndvi-px-ct_to_total-px-ct (roistats F)"),
    ("growing_weeks", "active growing weeks"),
    ("f", "growing_weeks / WEEKS_PER_YEAR"),
    ("A", "ndvi_unbsed-mean_roi (roistats G)"),
    ("exponent", "A exponent from A_EXPONENT_BINS"),
    ("inv_A", "1 / A"),
    ("inv_A_pow", "(1 / A) ^ exponent"),
    ("mesh_relative", "MESH relative = mesh_area-m2 / total_area-m2 (roistats P / C)"),
    ("raoq_roi", "raoq_mean_roi (roistats M)"),
    ("mesh_lo", "MESH reference lower limit (P5)"),
    ("mesh_hi", "MESH reference upper limit (P95)"),
    ("raoq_lo", "Rao's Q reference lower limit (P5)"),
    ("raoq_hi", "Rao's Q reference upper limit (P95)"),
    ("mesh_scaled", "MESH rescaled 0-1 between the limits"),
    ("raoq_scaled", "Rao's Q rescaled 0-1 between the limits"),
    ("d", "continuous d (bilinear between D_CORNERS, monotonic)"),
    ("d_limits_source", "where the reference limits came from"),
    ("VIBEdex", "m * f^2 * (1/A)^exponent * d"),
    ("d_ref_settings", "run-settings tag (key of D_LIMITS)"),
]
VIBE_COMPONENT_COLUMNS = [c for c, _ in VIBE_COMPONENT_SCHEMA]


def vibe_components(r, weeks, lims, lat, lon):
    """VIBEdex = m * f^2 * (1/A)^exponent * d for ONE internal roistats row -> dict."""
    f_val = weeks / WEEKS_PER_YEAR
    mm, A, mesh, rao = (_num(r.get(c)) for c in
                        ("ndvi_ratio", "ndvi_unbiased", "mesh_relative", "raoq_roi"))
    ex = a_exponent(A) if np.isfinite(A) else np.nan
    d = mesh_s = rao_s = inv_A_pow = vibe = np.nan
    missing = [n for n, v in (("m", mm), ("A", A), ("MESH", mesh), ("RaoQ", rao))
               if not np.isfinite(v)]
    if missing:
        print(f"WARNING {r.get('date')}: no value for {missing}; VIBEdex set to NaN.")
    else:
        d, mesh_s, rao_s = d_continuous(mesh, rao, lims["mesh"], lims["raoq"])
        if np.isnan(ex):
            print(f"WARNING {r.get('date')}: A = {A:.4f} is outside every A bin "
                  "(0.2-1.0); VIBEdex set to NaN.")
        else:
            inv_A_pow = (1.0 / A) ** ex
            vibe = mm * f_val ** 2 * inv_A_pow * d
    return {
        "date": str(r.get("date")), "Lat": float(lat), "Lon": float(lon), "m": mm,
        "growing_weeks": int(weeks), "f": f_val, "A": A, "exponent": ex,
        "inv_A": (1.0 / A) if np.isfinite(A) and A != 0 else np.nan, "inv_A_pow": inv_A_pow,
        "mesh_relative": mesh, "raoq_roi": rao,
        "mesh_lo": lims["mesh"][0], "mesh_hi": lims["mesh"][1],
        "raoq_lo": lims["raoq"][0], "raoq_hi": lims["raoq"][1],
        "mesh_scaled": mesh_s, "raoq_scaled": rao_s, "d": d,
        "d_limits_source": lims["source"], "VIBEdex": vibe, "d_ref_settings": lims["settings"],
    }


def vibe_line(c):
    return (f"{c['date']}: m {c['m']:.4f} | A {c['A']:.4f} (exp {c['exponent']}) | MESH "
            f"{c['mesh_relative']:.4f} -> {c['mesh_scaled']:.3f} | RaoQ {c['raoq_roi']:.4f} -> "
            f"{c['raoq_scaled']:.3f} | d {c['d']:.4f} | VIBEdex {c['VIBEdex']:.6f}")


def derive_d_limits(tag, root):
    """
    P5/P95 (D_REF_PCT) of MESH relative and Rao's Q over every comparable roistats
    file under `root` (D_REF_GLOBS: WF01a / WF02a, v3.0 and older). Duplicates are
    removed by resolved path and file content; only rows whose settings tag equals
    `tag` are pooled. NOTHING is written: the D_LIMITS entry is printed for pasting.
    """
    root = Path(root).expanduser()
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
            df = roistats_internal(pd.read_csv(p))
        except (ValueError, OSError, KeyError, pd.errors.ParserError):
            n_bad += 1
            continue
        if df.empty or not {"mesh_relative", "raoq_roi"} <= set(df.columns):
            n_bad += 1
            continue
        keep = np.array([row_settings_tag(r) == tag for _, r in df.iterrows()], dtype=bool)
        if not keep.any():
            n_other += 1
            continue
        mesh_l.extend(df.loc[keep, "mesh_relative"].tolist())
        raoq_l.extend(df.loc[keep, "raoq_roi"].tolist())
        used.append(p)
    mesh_v = np.array([_num(v) for v in mesh_l], dtype=float)
    raoq_v = np.array([_num(v) for v in raoq_l], dtype=float)
    mesh_v, raoq_v = mesh_v[np.isfinite(mesh_v)], raoq_v[np.isfinite(raoq_v)]
    n_val = int(min(mesh_v.size, raoq_v.size))
    print(f"d reference pool under {root}: {len(found)} file(s) found, {n_dup} duplicate(s) "
          f"removed, {n_other} with other settings, {n_bad} unusable, {len(used)} used "
          f"({n_val} values) for settings {tag}")
    if n_val < D_REF_MIN_N:
        print(f"  only {n_val} comparable values (need {D_REF_MIN_N}) - no limits derived.")
        return None
    lo_p, hi_p = D_REF_PCT
    mesh_lim = tuple(float(v) for v in np.percentile(mesh_v, [lo_p, hi_p]))
    raoq_lim = tuple(float(v) for v in np.percentile(raoq_v, [lo_p, hi_p]))
    if not (mesh_lim[1] > mesh_lim[0] and raoq_lim[1] > raoq_lim[0]):
        print(f"  degenerate limits (MESH {mesh_lim}, RaoQ {raoq_lim}) - not usable.")
        return None
    stamp = datetime.now().strftime("%d %b %Y")
    print("  Paste into D_LIMITS (identical in WF01a, WF01b, WF02a):")
    print(f"    # Reference limits (P{lo_p}, P{hi_p}) frozen on {stamp} from n = {n_val} "
          f"roistats values ({len(used)} files).")
    print(f'    "{tag}": dict(mesh=({mesh_lim[0]:.6g}, {mesh_lim[1]:.6g}), '
          f'raoq=({raoq_lim[0]:.6g}, {raoq_lim[1]:.6g})),')
    return dict(mesh=mesh_lim, raoq=raoq_lim, n=n_val, files=used)


_c = D_CORNERS
assert (_c[("Low", "High")] >= _c[("Low", "Low")] and _c[("High", "High")] >= _c[("High", "Low")]
        and _c[("High", "Low")] >= _c[("Low", "Low")]
        and _c[("High", "High")] >= _c[("Low", "High")]), \
    "D_CORNERS must make d non-decreasing in both MESH and Rao's Q."
assert D_LIMITS_FALLBACK in ("provisional", "error")
# ============================ end of SHARED v3.0 BLOCK ===========================

# Settings tag of THIS run (key of D_LIMITS) - checked BEFORE any GEE work
THIS_RUN_TAG = settings_tag(RAOQ_INPUT, RAOQ_RADIUS_PX, NDVI_THRESHOLD,
                            8 if MESH_EIGHT_CONNECTED else 4, MESH_NDVI_THRESHOLD)
if THIS_RUN_TAG in D_LIMITS:
    print(f"d reference limits: D_LIMITS[{THIS_RUN_TAG!r}]")
elif D_LIMITS_FALLBACK == "error":
    sys.exit(f"No d reference limits for settings {THIS_RUN_TAG} in D_LIMITS "
             "(D_LIMITS_FALLBACK = 'error'). Add them before running.")
else:
    print(f"NOTE: no D_LIMITS entry for settings {THIS_RUN_TAG}: VIBEdex will use the "
          "PROVISIONAL limits.")

# Lat/lon and year tags (file names)
_lon, _lat = ROI_LON_LAT
_dd = LATLON_DECIMALS
LATLON_TAG = LATLON_PREFIX or f"lat{_lat:.{_dd}f}_lon{_lon:.{_dd}f}"
LATLON_LABEL = f"lat {_lat:.{_dd}f}, lon {_lon:.{_dd}f}"
_y0 = pd.Timestamp(START_DATE).strftime("%Y")
_y1 = (pd.Timestamp(END_DATE) - pd.Timedelta(days=1)).strftime("%Y")
YEAR_TAG = _y0 if _y0 == _y1 else f"{_y0}-{_y1}"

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
aoi_box = area_of_interest.bounds()          # square: RGB image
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
# SHARED GEE ROISTATS GRAPH  (identical in RL_WF01a_v3.0 and RL_WF02a_v3.0)
# =============================================================================
NDBI_SWIR, NDBI_NIR = NDBI_BANDS
T, TM, TB = NDVI_THRESHOLD, MESH_NDVI_THRESHOLD, NDBI_THRESHOLD
MESH_NEIGHBORS = 8 if MESH_EIGHT_CONNECTED else 4

GEE_COLUMNS = [   # raw GEE roistats (internal names; the local files use the v3.0 names)
    "date", "cloud_mask", "area_total_m2", "n_px_total", "ndvi_threshold", "ndvi_ratio",
    "ndvi_unbiased", "ndvi_mean_gt", "ndbi_threshold", "ndbi_unbiased", "ndbi_mean_gt",
    "raoq_input", "raoq_radius_px", "n_px_raoq", "raoq_roi", "mesh_connectivity",
    "mesh_ndvi_threshold", "mesh_raw_m2", "n_patches",
]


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


def compute_ppstats(bands_img):
    """Per-pixel statistics (lazy): ndvi, veg (ndvi > T), habitat (ndvi > T_mesh),
    ndbi, built (ndbi > T_ndbi), raoq (Rao's Q of NDVI on the fixed 10 m grid)."""
    ndvi = bands_img.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndbi = bands_img.normalizedDifference([NDBI_SWIR, NDBI_NIR]).rename("ndbi")
    return SimpleNamespace(
        ndvi=ndvi, veg=ndvi.gt(T), habitat=ndvi.gt(TM), ndbi=ndbi, built=ndbi.gt(TB),
        # Fix the grid BEFORE the window so radius = 10 m pixels
        raoq=compute_raos_q(ndvi.reproject(export_proj), ["ndvi"], RAOQ_RADIUS_PX))


def roistats_values(sel_date, bands_img, pp):
    """GEE roistats of ONE date (lazy) -> ({GEE_COLUMNS: ee value}, MESH patch image)."""
    counts = ee.Image.cat([
        pp.ndvi.updateMask(pp.veg.Not()).rename("n_low"),
        pp.ndvi.updateMask(pp.veg).rename("n_high"),
        pp.ndbi.updateMask(pp.built).rename("n_ndbi_high"),
    ]).reduceRegion(reducer=ee.Reducer.count(), **RR)
    n_low = ee.Number(counts.get("n_low"))
    n_high = ee.Number(counts.get("n_high"))
    n_ndbi_high = ee.Number(counts.get("n_ndbi_high"))
    n_total = n_low.add(n_high)

    # unbiased NDVI: ratio of the band means over ndvi > T
    veg_means = (
        ee.Image.cat([bands_img.select(["B8", "B4"]), pp.ndvi])
        .updateMask(pp.veg)
        .reduceRegion(reducer=ee.Reducer.mean().unweighted(), **RR)
    )
    nir_bar = ee.Number(veg_means.get("B8"))
    red_bar = ee.Number(veg_means.get("B4"))
    ndvi_unbiased = ee.Number(ee.Algorithms.If(
        n_high.gt(0), nir_bar.subtract(red_bar).divide(nir_bar.add(red_bar)), NODATA))
    ndvi_mean_gt = ee.Number(ee.Algorithms.If(n_high.gt(0), veg_means.get("ndvi"), NODATA))

    # unbiased NDBI: SAME method, ratio of the band means over ndbi > T_ndbi
    built_means = (
        ee.Image.cat([bands_img.select([NDBI_SWIR, NDBI_NIR]), pp.ndbi])
        .updateMask(pp.built)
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
    raoq_stats = pp.raoq.reduceRegion(
        reducer=ee.Reducer.mean().unweighted().combine(ee.Reducer.count(), sharedInputs=True),
        **RR)
    n_raoq = ee.Number(raoq_stats.get("raoq_count"))
    raoq_roi = ee.Number(ee.Algorithms.If(n_raoq.gt(0), raoq_stats.get("raoq_mean"), NODATA))

    # MESH: patches = connected pixels with ndvi > MESH_NDVI_THRESHOLD (habitat)
    patch_img = (
        pp.habitat.selfMask().toInt().rename("veg")
        .addBands(ee.Image.pixelArea().rename("area"))
        .clip(area_of_interest)
    )
    patches = patch_img.reduceToVectors(
        reducer=ee.Reducer.sum(), geometry=area_of_interest, crs=EXPORT_CRS,
        scale=EXPORT_SCALE, geometryType="centroid", eightConnected=MESH_EIGHT_CONNECTED,
        labelProperty="veg", maxPixels=1e13, tileScale=TILE_SCALE,
    )
    patches = patches.map(lambda f: f.set("a2", ee.Number(f.get("sum")).pow(2)))
    sum_a2 = ee.Number(patches.aggregate_sum("a2"))
    n_patches = patches.size()

    # A_total = valid (unmasked) ROI area (fixed since v3.0)
    area_total = ee.Number(
        ee.Image.pixelArea().updateMask(pp.ndvi.mask())
        .reduceRegion(reducer=ee.Reducer.sum().unweighted(), **RR).get("area"))
    mesh_raw_m2 = sum_a2.divide(area_total)

    values = {
        "date": sel_date, "cloud_mask": CLOUD_MASK_VALUE,
        "area_total_m2": area_total, "n_px_total": n_total,
        "ndvi_threshold": T, "ndvi_ratio": n_high.divide(n_total.max(1)),
        "ndvi_unbiased": ndvi_unbiased, "ndvi_mean_gt": ndvi_mean_gt,
        "ndbi_threshold": TB, "ndbi_unbiased": ndbi_unbiased, "ndbi_mean_gt": ndbi_mean_gt,
        "raoq_input": RAOQ_INPUT, "raoq_radius_px": RAOQ_RADIUS_PX,
        "n_px_raoq": n_raoq, "raoq_roi": raoq_roi,
        "mesh_connectivity": MESH_NEIGHBORS, "mesh_ndvi_threshold": TM,
        "mesh_raw_m2": mesh_raw_m2, "n_patches": n_patches,
    }
    assert set(values) == set(GEE_COLUMNS)
    return values, patch_img


SITS_ALL_SCHEMA = [   # sits-all CSV (identical in WF01a v3.0 and WF02a v3.0)
    ("row", "row number"),
    ("date", "acquisition date"),
    ("tiles_ct", "number of Sentinel-2 (MGRS) tiles of the date"),
    ("scene_cloud_pct", "mean scene CLOUDY_PIXEL_PERCENTAGE of the tiles"),
    ("roi_cover_pct", "% of the ROI with data"),
    ("roi_clear_pct", "% of the ROI clear (active cloud mask)"),
    ("cloud_mask", "cloud mask applied to the roistats (csplus:..., scl, none)"),
]


def write_sits_all(df, path):
    t = df.rename(columns={"n_tiles": "tiles_ct"}).assign(cloud_mask=CLOUD_MASK_VALUE)
    t[[c for c, _ in SITS_ALL_SCHEMA[1:] if c in t.columns]].to_csv(path, index_label="row")


_w = 2 * RAOQ_RADIUS_PX + 1
_n = _w * _w
print(f"Rao's Q: input = raw NDVI (no rescale), window {_w}x{_w}, distance |ndvi_i - ndvi_j|, "
      f"range 0 .. {2 * 2 * (_n // 2) * (_n - _n // 2) / _n ** 2:.3f} (full NDVI range -1..1)")

# %%
# =============================================================================
# SEARCH: AVAILABLE DATES FOR THE ROI (one row per date, computed server-side)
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

with pd.option_context("display.max_rows", None, "display.width", 120,
                       "display.float_format", "{:.1f}".format):
    print(dates_df)
print(f"(roi_clear_pct uses the {MASK_TXT} mask)")

# %%
# =============================================================================
# PAUSE: USER SELECTS ONE DATE + GROWING WEEKS
# =============================================================================
available = dates_df["date"].tolist()
QUIT_WORDS = ("q", "quit", "exit")


def safe_input(prompt):
    try:
        return input(prompt)
    except EOFError:
        sys.exit("No interactive input available. Set SELECTED_DATE and GROWING_WEEKS "
                 "in the configuration.")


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


if SELECTED_DATE is None:
    print("\nPick ONE date (a high roi_clear_pct is best).")
    while True:
        entry = safe_input("Enter a date (YYYY-MM-DD) or row number, or q to quit: ").strip()
        if entry.lower() in QUIT_WORDS:
            sys.exit("Stopped by user.")
        if entry.isdigit() and 1 <= int(entry) <= len(available):
            SELECTED_DATE = available[int(entry) - 1]
            break
        if entry in available:
            SELECTED_DATE = entry
            break
        print(f"  '{entry}' is not in the list, try again.")
elif SELECTED_DATE not in available:
    sys.exit(f"SELECTED_DATE {SELECTED_DATE} is not in the date list.")

print("\nSelected date:", SELECTED_DATE)
print(dates_df[dates_df["date"] == SELECTED_DATE].to_string())

GROWING_WEEKS_USED = int(GROWING_WEEKS) if GROWING_WEEKS is not None else ask_growing_weeks()
F_VAL = GROWING_WEEKS_USED / WEEKS_PER_YEAR
print(f"growing weeks = {GROWING_WEEKS_USED}  ->  f = {GROWING_WEEKS_USED}/{WEEKS_PER_YEAR} "
      f"= {F_VAL:.4f}")

# %%
# =============================================================================
# OUTPUT FOLDER  (single folder for ALL local outputs and downloads)
# =============================================================================
RUN_TAG = f"{SELECTED_DATE}_{LATLON_TAG}"            # <date>_lat<LAT>_lon<LON>
OUTPUT_DIR = DESKTOP_DIR / f"{FOLDER_PREFIX}_{RUN_TAG}"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
BUCKET_DIR = f"{BUCKET_ROOT}/{RUN_TAG}"

SITS_ALL_CSV = OUTPUT_DIR / f"sits-all_{YEAR_TAG}_{LATLON_TAG}.csv"
ROISTATS_CSV = OUTPUT_DIR / f"roistats_{RUN_TAG}.csv"
PIXELS_CSV = OUTPUT_DIR / f"ppbands+ppstats_{RUN_TAG}.csv"
COLUMN_KEY_CSV = OUTPUT_DIR / f"column-key_{RUN_TAG}.csv"
GRID_CHECK_CSV = OUTPUT_DIR / f"grid_check_{RUN_TAG}.csv"
MAP_HTML = OUTPUT_DIR / f"map_{RUN_TAG}.html"
PLOT_PNG = OUTPUT_DIR / f"ndvi-hstgrm_{RUN_TAG}.png"
RGB_PNG = OUTPUT_DIR / f"RGB_{RUN_TAG}.png"

PRODUCTS = {   # product: (bucket file stem, local file stem)
    "roistats": ("roistats-gee", None),          # raw GEE roistats: read into memory only
    "pixels": ("ppbands-ppstats", "ppbands+ppstats"),
    "ndvi": ("ndvi", "ndvi"),
    "raoq": ("raoq", "raoq"),
    "ndbi": ("ndbi", "ndbi"),
    "mesh": ("mesh", "mesh"),
}


def blob_prefix(product):
    return f"{BUCKET_DIR}/{PRODUCTS[product][0]}_{RUN_TAG}"


def local_file(product, blob_name):
    bucket_stem, local_stem = PRODUCTS[product]
    return OUTPUT_DIR / Path(blob_name).name.replace(f"{bucket_stem}_", f"{local_stem}_", 1)


def task_description(product):
    return re.sub(r"[^A-Za-z0-9.,:;_-]", "_", f"WF01a_{product}_{RUN_TAG}")[:100]


write_sits_all(dates_df, SITS_ALL_CSV)
print("Output folder:", OUTPUT_DIR)
print("Saved:", SITS_ALL_CSV)

# %%
# =============================================================================
# EXTRACT: BANDS B2..B8A, B11 FOR THE SELECTED DATE (all tiles of the day mosaicked)
# =============================================================================
d0 = ee.Date(SELECTED_DATE)
day_collection = listing.filterDate(d0, d0.advance(1, "day"))
day_all = s2_roi_all.filterDate(d0, d0.advance(1, "day"))
tiles_used = day_collection.aggregate_array("MGRS_TILE").getInfo()
n_all_tiles = day_all.size().getInfo()
print("Tiles on this date (used):", tiles_used)
if n_all_tiles > len(tiles_used):
    print(f"  WARNING: {n_all_tiles - len(tiles_used)} tile(s) of this date were dropped by "
          f"the scene cloud filter (< {SCENE_CLOUD_MAX}%). Use CLOUD_MASK_METHOD = 'csplus' "
          "with CSPLUS_SCENE_CLOUD_MAX = 100 to keep them.")

bands_img = (
    day_collection.map(lambda im: scale_bands(im, APPLY_CLOUD_MASK))
    .mosaic()
    .select(BANDS)
)
rgb_src = day_collection.map(lambda im: scale_bands(im, RGB_APPLY_CLOUD_MASK)).mosaic()

# %%
# =============================================================================
# PPSTATS (NDVI, NDBI, Rao's Q of NDVI) + ROISTATS GRAPH (shared with WF02a)
# =============================================================================
pp = compute_ppstats(bands_img)
ndvi, veg, habitat = pp.ndvi, pp.veg, pp.habitat
ndbi, built, raoq = pp.ndbi, pp.built, pp.raoq

roistat_values, patch_img = roistats_values(SELECTED_DATE, bands_img, pp)
roistats_fc = ee.FeatureCollection([ee.Feature(None, roistat_values)])

# MESH patch raster: band 1 patch_id (1 = largest), band 2 patch_area_m2.
# 0 = valid pixel inside the ROI, not in a patch (ndvi <= T_mesh).
# Cloud-masked / no-data pixels AND the area outside the ROI -> GEOTIFF_NODATA (-9999).
valid_px = ndvi.mask().gt(0)             # 1 = ndvi valid (not cloud, has data)
mesh_patches_img = None
if EXPORT_MESH_TIF:
    patches_poly = patch_img.reduceToVectors(
        reducer=ee.Reducer.sum(), geometry=area_of_interest, crs=EXPORT_CRS,
        scale=EXPORT_SCALE, geometryType="polygon",
        eightConnected=MESH_EIGHT_CONNECTED, labelProperty="veg",
        maxPixels=1e13, tileScale=TILE_SCALE,
    ).sort("sum", False)
    _plist = patches_poly.toList(patches_poly.size())
    patches_poly = ee.FeatureCollection(
        ee.List.sequence(0, patches_poly.size().subtract(1)).map(
            lambda i: ee.Feature(_plist.get(i)).set("patch_id", ee.Number(i).add(1))))
    # a nested patch (inside a hole of a bigger patch) is always smaller -> higher id
    # and smaller area: max(id) / min(area) pick the innermost polygon; filled holes
    # (non-habitat pixels) are forced to 0.
    _pid = patches_poly.reduceToImage(["patch_id"], ee.Reducer.max()).rename("patch_id")
    _parea = patches_poly.reduceToImage(["sum"], ee.Reducer.min()).rename("patch_area_m2")
    mesh_patches_img = (ee.Image.cat([_pid, _parea]).unmask(0)
                        .multiply(habitat)             # ndvi <= T_mesh -> 0
                        .updateMask(valid_px)          # clouds / no data -> -9999
                        .toFloat()
                        .clip(area_of_interest))      # outside ROI -> -9999

# %%
# =============================================================================
# PIXEL TABLE: x, y (10 m PIXEL CENTRES, UTM m), B2..B8A, B11, ndvi, raoq, ndbi
# =============================================================================
PIXEL_SCHEMA = (
    [("x", f"easting of the 10 m pixel CENTRE (m, {EXPORT_CRS})"),
     ("y", f"northing of the 10 m pixel CENTRE (m, {EXPORT_CRS})")]
    + [(b, f"{b} surface reflectance 0-1 ({BAND_INFO.get(b, 'S2 band')}"
           f"{', resampled to 10 m' if '20 m' in BAND_INFO.get(b, '') else ''})")
       for b in BANDS]
    + [("ndvi", "(B8 - B4)/(B8 + B4)"),
       ("raoq", f"moving-window Rao's Q of NDVI, {_w}x{_w} (empty = window not complete)"),
       ("ndbi", f"({NDBI_SWIR} - {NDBI_NIR})/({NDBI_SWIR} + {NDBI_NIR})")]
)
PIXEL_CSV_COLUMNS = [c for c, _ in PIXEL_SCHEMA]

# Sample the 1 m coordinate at the 10 m sample point, then snap it to the
# 10 m pixel centre: floor(c / S) * S + S/2 (same grid as the GeoTIFF exports).
S = EXPORT_SCALE
xy = (ee.Image.pixelCoordinates(metre_proj)
      .divide(S).floor().multiply(S).add(S / 2).rename(["x", "y"]))
pixel_image = ee.Image.cat([xy, bands_img, ndvi, raoq, ndbi]).clip(area_of_interest)

pixels_fc = pixel_image.sample(
    region=area_of_interest,
    projection=export_proj,
    geometries=False,
    dropNulls=False,
    tileScale=TILE_SCALE,
).filter(ee.Filter.notNull(["ndvi"]))

# --- column key (letters = spreadsheet column positions), written locally
key_rows = []
for fname, schema in ((ROISTATS_CSV.name, [(c, d) for c, _, d in ROISTATS_V3_SCHEMA]),
                      (PIXELS_CSV.name, PIXEL_SCHEMA),
                      (SITS_ALL_CSV.name, SITS_ALL_SCHEMA)):
    for i, (c, desc) in enumerate(schema):
        key_rows.append(dict(file=fname, letter=col_letter(i), column=c, description=desc))
pd.DataFrame(key_rows).to_csv(COLUMN_KEY_CSV, index=False)
print("Column key saved:", COLUMN_KEY_CSV)
print("  ppbands+ppstats columns: " + ", ".join(
    f"{col_letter(i)}={c}" for i, c in enumerate(PIXEL_CSV_COLUMNS)))

# %%
# =============================================================================
# LOCAL PNG OF THE TRUE-COLOUR IMAGE (no bucket needed)
# =============================================================================
if EXPORT_RGB:
    try:
        rgb_8bit = rgb_src.visualize(bands=["B4", "B3", "B2"], **RGB_VIS)
        url = rgb_8bit.getThumbURL({
            "region": aoi_box,
            "dimensions": RGB_PNG_PIXELS,
            "crs": EXPORT_CRS,
            "format": "png",
        })
        urllib.request.urlretrieve(url, str(RGB_PNG))
        print("RGB PNG saved:", RGB_PNG)
    except Exception as exc:
        print("RGB PNG step skipped:", exc)

# %%
# =============================================================================
# EXPORTS -> Google Cloud Storage  gs://<bucket>/WF01a/<tag>/  (started together,
# polled together; a failed task is reported and the others keep running)
# =============================================================================
def start_export(image, product, region):
    task = ee.batch.Export.image.toCloudStorage(
        image=image,
        description=task_description(product),
        bucket=BUCKET_NAME,
        fileNamePrefix=blob_prefix(product),
        region=region,
        crs=EXPORT_CRS,
        crsTransform=CRS_TRANSFORM,            # same 10 m grid as the pixel CSV
        maxPixels=1e13,
        fileFormat="GeoTIFF",
        formatOptions={"noData": GEOTIFF_NODATA},   # -> GDAL_NODATA tag
    )
    task.start()
    print(f"Export started: {product} -> gs://{BUCKET_NAME}/{blob_prefix(product)}  "
          f"(task id {task.id})")
    return task


def start_table_export(fc, product, selectors):
    task = ee.batch.Export.table.toCloudStorage(
        collection=fc,
        description=task_description(product),
        bucket=BUCKET_NAME,
        fileNamePrefix=blob_prefix(product),
        fileFormat="CSV",
        selectors=selectors,
    )
    task.start()
    print(f"Export started: {product} -> gs://{BUCKET_NAME}/{blob_prefix(product)}  "
          f"(task id {task.id})")
    return task


export_completed, export_failed, export_unfinished = [], {}, {}
if RUN_EXPORT:
    jobs = [
        ("roistats", lambda: start_table_export(roistats_fc, "roistats", GEE_COLUMNS)),
        ("pixels", lambda: start_table_export(pixels_fc, "pixels", PIXEL_CSV_COLUMNS)),
    ]
    if EXPORT_GEOTIFFS:
        jobs += [
            ("ndvi", lambda: start_export(ndvi.clip(area_of_interest).toFloat(),
                                          "ndvi", area_of_interest)),
            ("raoq", lambda: start_export(raoq.clip(area_of_interest).toFloat(),
                                          "raoq", area_of_interest)),
            ("ndbi", lambda: start_export(ndbi.clip(area_of_interest).toFloat(),
                                          "ndbi", area_of_interest)),
        ]
    if EXPORT_MESH_TIF and mesh_patches_img is not None:
        jobs.append(("mesh", lambda: start_export(mesh_patches_img, "mesh", area_of_interest)))

    tasks = {}
    for product, starter in jobs:
        try:
            tasks[product] = starter()
        except Exception as exc:
            export_failed[product] = f"could not start: {exc}"
            print(f"  !! {product}: could not start ({exc}) - other exports continue")

    t0 = time.time()
    pending = dict(tasks)
    while pending:
        for p, t in list(pending.items()):
            try:
                status = t.status()
            except Exception as exc:
                print(f"  status check failed for {p} ({exc}); will retry")
                continue
            state = status.get("state")
            if state == "COMPLETED":
                print(f"  [{int(time.time() - t0):>4}s] {p}: COMPLETED")
                export_completed.append(p)
                del pending[p]
            elif state in ("FAILED", "CANCELLED", "CANCEL_REQUESTED"):
                export_failed[p] = f"{state}: {status.get('error_message')}"
                print(f"  [{int(time.time() - t0):>4}s] !! {p}: {export_failed[p]}"
                      "  (other exports continue)")
                del pending[p]
        if not pending:
            break
        if time.time() - t0 > EXPORT_TIMEOUT_S:
            export_unfinished = {p: t.id for p, t in pending.items()}
            print(f"  Timed out after {EXPORT_TIMEOUT_S} s; still running on GEE:")
            for p, tid in export_unfinished.items():
                print(f"    {p}  (task id {tid}; check ee.data.getTaskStatus('{tid}'))")
            break
        print(f"  [{int(time.time() - t0):>4}s] waiting on {len(pending)} export(s)...")
        time.sleep(POLL_EVERY_S)

    print("\nExport summary:")
    print(f"  completed  : {len(export_completed)}  {export_completed}")
    print(f"  failed     : {len(export_failed)}")
    for p, msg in export_failed.items():
        print(f"     - {p}: {msg}")
    print(f"  unfinished : {len(export_unfinished)}  {list(export_unfinished)}")
    if export_unfinished:
        print("  Download them later with RUN_EXPORT = False, RUN_DOWNLOAD = True.")

# %%
# =============================================================================
# DOWNLOAD FROM BUCKET  -> OUTPUT_DIR (renamed .tif / .csv); raw roistats -> memory
# =============================================================================
raw_roistats_df = None
if RUN_DOWNLOAD:
    client = storage.Client(project=project_id)
    bucket = client.bucket(BUCKET_NAME)

    # Only completed exports; without RUN_EXPORT: every product of this run tag
    products = export_completed if RUN_EXPORT else list(PRODUCTS)
    downloaded = []
    for prod in products:
        blobs = [b for b in client.list_blobs(bucket, prefix=blob_prefix(prod))
                 if b.name.endswith((".tif", ".csv"))]
        if prod == "roistats":
            csvs = [b for b in blobs if b.name.endswith(".csv")]
            if csvs:
                newest = max(csvs, key=lambda b: b.updated.timestamp() if b.updated else 0.0)
                raw_roistats_df = pd.read_csv(io.StringIO(newest.download_as_text()))
                print("Read into memory:", newest.name)
            continue
        for blob in blobs:
            dest = local_file(prod, blob.name)
            blob.download_to_filename(str(dest))
            downloaded.append(dest)
            print("Downloaded", blob.name, "->", dest.name)

    if not downloaded and raw_roistats_df is None:
        print(f"Nothing downloaded from gs://{BUCKET_NAME}/{BUCKET_DIR}/ for {products}.")

for _prod in ("pixels", "ndvi", "raoq", "ndbi", "mesh"):
    _local = sorted(OUTPUT_DIR.glob(f"{PRODUCTS[_prod][1]}_{RUN_TAG}*.*"))
    _local = [x for x in _local if x.suffix in (".csv", ".tif")]
    if (_prod in export_failed or _prod in export_unfinished) and _local:
        print(f"WARNING: {_prod} did not complete in this run; the local "
              f"{', '.join(x.name for x in _local)} is from an EARLIER run.")

# %%
# =============================================================================
# ROISTATS v3.0 (A..R) + VIBEdex  -> roistats_<date>_lat<LAT>_lon<LON>.csv
# =============================================================================
roistats = {}            # internal names (for the report, graphic and map)
rs_int = None
if raw_roistats_df is not None and not raw_roistats_df.empty:
    rs_int = roistats_internal(raw_roistats_df)
    rs_source = "GEE export of this run"
elif ROISTATS_CSV.is_file():
    rs_int = roistats_internal(pd.read_csv(ROISTATS_CSV))
    rs_source = f"existing local {ROISTATS_CSV.name}"
    if "roistats" in export_failed or "roistats" in export_unfinished:
        print(f"WARNING: roistats did not complete in this run; using {rs_source} "
              "(EARLIER run).")

if rs_int is None or rs_int.empty:
    print("ROI statistics not available (no GEE result, no local roistats file).")
else:
    rs_int = rs_int.iloc[[0]].copy()
    _row0 = rs_int.iloc[0]
    print(f"\nVIBE INDEX  (roistats from {rs_source})")
    _tag = row_settings_tag(_row0)
    if _tag != THIS_RUN_TAG:
        print(f"NOTE: roistats settings {_tag} differ from this configuration {THIS_RUN_TAG}.")
    lims = get_d_limits(_tag)
    print(f"d reference limits ({lims['source']}): MESH {lims['mesh'][0]:.5f} - "
          f"{lims['mesh'][1]:.5f} | RaoQ {lims['raoq'][0]:.5f} - {lims['raoq'][1]:.5f}")
    vibe_comp = vibe_components(_row0, GROWING_WEEKS_USED, lims, _lat, _lon)
    print("  " + vibe_line(vibe_comp))
    rs_int["VIBEdex"] = vibe_comp["VIBEdex"]
    roistats_v3(rs_int).to_csv(ROISTATS_CSV, index=False)
    print("Saved:", ROISTATS_CSV)
    roistats = rs_int.iloc[0].to_dict()
    _m = _num(roistats.get("mesh_raw_m2"))
    roistats["mesh_raw_ha"] = _m / 1e4 if np.isfinite(_m) else np.nan

# %%
# =============================================================================
# GRID CHECK: VALUE-BASED PIXEL ALIGNMENT  (pixel CSV vs every downloaded .tif)
#   For each .tif, the pixel-CSV value at (x, y) must equal the .tif value of
#   the pixel whose centre is (x, y). Every whole-pixel shift of +-1 is also
#   tested, so half-pixel AND whole-pixel offsets are detected. All .tif files
#   must share the same pixel centres.
# =============================================================================
def read_geotiff(path):
    """Bands-first float array (GDAL_NODATA / non-finite -> NaN) + upper-left CORNER."""
    import tifffile
    with tifffile.TiffFile(path) as tif:
        page = tif.pages[0]
        raw = tif.asarray().astype("float64")
        meta = tif.geotiff_metadata
        spp = page.samplesperpixel
        contig = page.planarconfig == tifffile.PLANARCONFIG.CONTIG
        tag = page.tags.get("GDAL_NODATA")
    nodata = None
    if tag is not None:
        try:
            nodata = float(str(tag.value).strip("\x00 "))
        except ValueError:
            nodata = None
    raw = np.squeeze(raw)
    if raw.ndim == 2:
        bands = raw[np.newaxis]
    elif contig and raw.shape[-1] == spp:
        bands = np.moveaxis(raw, -1, 0)
    else:
        bands = raw
    if nodata is not None:
        bands[bands == nodata] = np.nan
    bands[~np.isfinite(bands)] = np.nan
    sx, sy = meta["ModelPixelScale"][:2]
    tp = meta["ModelTiepoint"]
    x0 = tp[3] - tp[0] * sx
    y0 = tp[4] + tp[1] * sy
    rt = meta.get("GTRasterTypeGeoKey")
    try:
        is_point = int(getattr(rt, "value", rt)) == 2
    except (TypeError, ValueError):
        is_point = "point" in str(rt).lower()
    if is_point:                       # tiepoint refers to the pixel centre
        x0 -= sx / 2
        y0 += sy / 2
    return SimpleNamespace(bands=bands, x0=float(x0), y0=float(y0),
                           sx=float(sx), sy=float(sy), nodata=nodata)


def grid_value_check(x, y, ref, grid, x0, y0, sx, sy, tol=1e-4, min_agree=0.999,
                     max_shift=1):
    """
    Value-based alignment of pixel-CSV values `ref` (NaN = empty) with a raster
    `grid` (NaN = nodata). x, y = pixel-CSV pixel centres; (x0, y0) = upper-left
    corner of the raster. A CSV pixel 'agrees' if both values are equal within
    tol, or both are empty. The agreement is computed at the nominal position
    and at every whole-pixel shift up to max_shift.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    ref, grid = np.asarray(ref, float), np.asarray(grid, float)
    nr, nc = grid.shape
    fc = (x - x0) / sx - 0.5            # integer at a pixel centre
    fr = (y0 - y) / sy - 0.5
    col = np.rint(fc).astype(np.int64)
    row = np.rint(fr).astype(np.int64)
    sub = (float(max(np.abs(fc - col).max(), np.abs(fr - row).max()))
           if x.size else float("nan"))
    fin_r = np.isfinite(ref)

    def compare(dr, dc):
        r, c = row + dr, col + dc
        inside = (r >= 0) & (r < nr) & (c >= 0) & (c < nc)
        g = np.full(ref.shape, np.nan)
        g[inside] = grid[r[inside], c[inside]]
        fin_g = np.isfinite(g)
        both = fin_r & fin_g
        close = np.zeros(ref.shape, bool)
        close[both] = np.abs(g[both] - ref[both]) <= tol * np.maximum(1.0, np.abs(ref[both]))
        return close | (~fin_r & ~fin_g), inside, fin_g

    scores = {}
    for dr in range(-max_shift, max_shift + 1):
        for dc in range(-max_shift, max_shift + 1):
            scores[(dr, dc)] = float(compare(dr, dc)[0].mean()) if ref.size else float("nan")
    best = max(scores, key=lambda s: (scores[s], s == (0, 0)))
    match, inside, fin_g = compare(0, 0)
    hit = np.zeros(grid.shape, bool)
    hit[row[inside], col[inside]] = True
    res = SimpleNamespace(
        n=int(ref.size), sub_px=sub, agree=scores[(0, 0)],
        best_shift=best, best_agree=scores[best],
        n_mismatch=int((~match).sum()),
        n_csv_only=int((fin_r & ~fin_g).sum()),      # CSV value, tif nodata / outside
        n_tif_only=int((~fin_r & fin_g).sum()),      # tif value, CSV empty
        n_outside=int((~inside).sum()),
        n_tif_valid=int(np.isfinite(grid).sum()),
        n_tif_not_in_csv=int((np.isfinite(grid) & ~hit).sum()),
    )
    res.passed = bool(np.isfinite(sub) and sub < 0.01 and res.agree >= min_agree
                      and best == (0, 0))
    return res


def grid_check_text(res):
    return (f"sub-pixel offset {res.sub_px:.3f} px | agreement {res.agree * 100:.3f} % of "
            f"{res.n:,} CSV pixels | best shift (row, col) {res.best_shift} "
            f"({res.best_agree * 100:.3f} %) | CSV value / tif nodata {res.n_csv_only:,} | "
            f"tif value / CSV empty {res.n_tif_only:,} | tif pixels not in CSV "
            f"{res.n_tif_not_in_csv:,} of {res.n_tif_valid:,}")


grid_check_rows = []
grid_check_ok = None
_tifffile_ok = False
if RUN_GRID_CHECK:
    try:
        import tifffile  # noqa: F401
        import imagecodecs  # noqa: F401  (LZW / Deflate codecs for tifffile)
        _tifffile_ok = True
    except ImportError as exc:
        print("Grid check skipped (pip install tifffile imagecodecs):", exc)

if RUN_GRID_CHECK and _tifffile_ok:
    print("\nGRID CHECK (value-based, ppbands+ppstats CSV vs every .tif)")
    if not PIXELS_CSV.is_file():
        print("  skipped: pixel CSV not found:", PIXELS_CSV)
    else:
        _hdr = set(pd.read_csv(PIXELS_CSV, nrows=0).columns)
        _px = pd.read_csv(PIXELS_CSV, usecols=[c for c in ("x", "y", "ndvi", "raoq", "ndbi")
                                                if c in _hdr])
        _x, _y = _px["x"].to_numpy(float), _px["y"].to_numpy(float)
        _ndvi = _px["ndvi"].to_numpy(float)
        with np.errstate(invalid="ignore"):
            _veg_ref = np.where(np.isfinite(_ndvi), (_ndvi > TM).astype(float), np.nan)

        def _band0(b):
            return b[0]

        def _in_patch(b):
            with np.errstate(invalid="ignore"):
                return np.where(np.isfinite(b[0]), (b[0] > 0).astype(float), np.nan)

        _checks = [
            ("ndvi", "ndvi", _band0, _ndvi),
            ("raoq", "raoq", _band0, _px["raoq"].to_numpy(float) if "raoq" in _px else None),
            ("ndbi", "ndbi", _band0, _px["ndbi"].to_numpy(float) if "ndbi" in _px else None),
            ("mesh", f"ndvi > {TM:g}  <->  patch_id > 0", _in_patch, _veg_ref),
        ]
        _ref_geo = None
        for product, compared, to_grid, ref in _checks:
            tifs = sorted(OUTPUT_DIR.glob(f"{PRODUCTS[product][1]}_{RUN_TAG}*.tif"))
            if not tifs:
                print(f"  [{product}] no .tif in the output folder - skipped")
                continue
            if len(tifs) > 1:
                print(f"  [{product}] {len(tifs)} .tif tiles (split export) - skipped")
                continue
            if ref is None:
                print(f"  [{product}] pixel CSV has no matching column - skipped")
                continue
            g = read_geotiff(tifs[0])
            res = grid_value_check(_x, _y, ref, to_grid(g.bands), g.x0, g.y0, g.sx, g.sy,
                                   tol=GRID_CHECK_TOL, min_agree=GRID_CHECK_MIN_AGREE)
            if _ref_geo is None:
                _ref_geo = (product, g)
            rp, rg = _ref_geo
            dxp = (g.x0 - rg.x0) / rg.sx
            dyp = (rg.y0 - g.y0) / rg.sy
            same_centres = bool(np.isclose(g.sx, rg.sx) and np.isclose(g.sy, rg.sy)
                                and abs(dxp - round(dxp)) < 1e-6
                                and abs(dyp - round(dyp)) < 1e-6)
            ok = res.passed and same_centres
            print(f"  [{product}] {compared}: {grid_check_text(res)}")
            print(f"      grid: corner ({g.x0:.1f}, {g.y0:.1f}), {g.bands.shape[1]} x "
                  f"{g.bands.shape[2]} px, pixel centres "
                  f"{'= ' + rp if same_centres else 'DIFFER from ' + rp}  ->  "
                  f"{'OK' if ok else 'WARNING'}")
            if res.n_tif_not_in_csv > 0.001 * max(res.n_tif_valid, 1):
                print(f"      NOTE: {res.n_tif_not_in_csv:,} valid .tif pixels have no row "
                      "in the pixel CSV.")
            grid_check_rows.append(dict(
                product=product, tif=tifs[0].name, compared=compared,
                sub_pixel_offset_px=round(res.sub_px, 6),
                n_csv_pixels=res.n, agree_pct=round(res.agree * 100, 4),
                best_shift_row=res.best_shift[0], best_shift_col=res.best_shift[1],
                best_agree_pct=round(res.best_agree * 100, 4),
                n_mismatch=res.n_mismatch, n_csv_value_tif_nodata=res.n_csv_only,
                n_tif_value_csv_empty=res.n_tif_only, n_outside_tif=res.n_outside,
                n_tif_valid=res.n_tif_valid, n_tif_not_in_csv=res.n_tif_not_in_csv,
                x0=g.x0, y0=g.y0, nrows=g.bands.shape[1], ncols=g.bands.shape[2],
                same_pixel_centres=same_centres, result="OK" if ok else "WARNING"))
        if grid_check_rows:
            pd.DataFrame(grid_check_rows).to_csv(GRID_CHECK_CSV, index=False)
            grid_check_ok = all(r["result"] == "OK" for r in grid_check_rows)
            print(f"  Saved: {GRID_CHECK_CSV}")
            print(f"  GRID CHECK {'OK' if grid_check_ok else 'WARNING'}: "
                  f"{sum(r['result'] == 'OK' for r in grid_check_rows)} of "
                  f"{len(grid_check_rows)} .tif file(s) agree with the pixel CSV at the "
                  "same x/y and share its pixel centres.")
            if not grid_check_ok:
                print("  -> do NOT join the CSVs on x/y before the offset is understood "
                      "(see best_shift_row / best_shift_col).")

# %%
# =============================================================================
# REPORT ROISTATS (v3.0 file, letters A..R)
# =============================================================================
if ROISTATS_CSV.is_file() and roistats:
    _rs_file = pd.read_csv(ROISTATS_CSV).iloc[0].to_dict()
    print(f"\nROI statistics - {SITE_NAME} {SELECTED_DATE}  ({ROISTATS_CSV.name})")
    for k in ROISTATS_V3_COLUMNS:
        print(f"  {V3_LETTER[k]:>2}  {k:<28} {_rs_file.get(k)}")
else:
    print("ROI statistics CSV not available:", ROISTATS_CSV)

for _name, _ucol, _mcol, _thr in (("NDVI", "ndvi_unbiased", "ndvi_mean_gt", T),
                                  ("NDBI", "ndbi_unbiased", "ndbi_mean_gt", TB)):
    _u, _m = _num(roistats.get(_ucol)), _num(roistats.get(_mcol))
    if np.isfinite(_u) and np.isfinite(_m):
        _rel = f"  ({(_u - _m) / _u * 100:+.2f} % of unbiased)" if _u != 0 else ""
        print(f"{_name} bias check (> {_thr}): unbiased {_u:.5f} - mean-of-pixels {_m:.5f} = "
              f"{_u - _m:+.5f}{_rel}")
    else:
        print(f"{_name} bias check: n/a (needs the GEE roistats of this run / pixels above "
              "the threshold)")


def rs(key, fmt="{:.4f}"):
    """Formatted roistat value (internal name), or 'n/a'."""
    v = _num(roistats.get(key))
    return "n/a" if not np.isfinite(v) else fmt.format(v)

# %%
# =============================================================================
# GRAPHIC: BINNED NDVI MAP + HISTOGRAM -> ndvi-hstgrm_<date>_lat<LAT>_lon<LON>.png
# =============================================================================
def csv_xy_to_metres(x, y, scale):
    """CSV pixel coordinates in metres (V1.0-V1.2 CSVs held 10 m pixel indices)."""
    ux = np.unique(np.round(x, 3))
    steps = np.diff(ux)
    steps = steps[steps > 1e-6]
    step = float(np.median(steps)) if steps.size else float(scale)
    factor = float(round(scale / step)) if scale / step > 1.5 else 1.0
    if factor != 1.0:
        print(f"  Pixel CSV x/y are in {step:g}-unit pixel indices "
              f"(pre-V1.3 CSV) -> multiplied by {factor:g} to get metres.")
    return x * factor, y * factor


if PIXELS_CSV.is_file():
    px = pd.read_csv(PIXELS_CSV)
    S = EXPORT_SCALE
    n_valid = _num(roistats.get("n_px_total"))
    print(f"Pixel CSV rows: {len(px):,}  |  valid ROI pixels (roistats D): "
          f"{'n/a' if not np.isfinite(n_valid) else f'{n_valid:,.0f}'}")
    if np.isfinite(n_valid) and n_valid and abs(len(px) - n_valid) / n_valid > 0.01:
        print("  WARNING: pixel CSV and roistats differ by > 1 % - the map will have gaps.")
    _missing_cols = [c for c in PIXEL_CSV_COLUMNS if c not in px.columns]
    if _missing_cols:
        print(f"  NOTE: pixel CSV has no column(s) {_missing_cols} (earlier version).")

    x_m, y_m = csv_xy_to_metres(px["x"].to_numpy(float), px["y"].to_numpy(float), S)
    frac = np.mod(x_m[:5000], S) / S
    print(f"  Pixel-centre check: x mod {S} = {np.median(frac) * S:.1f} m "
          f"(expected {S / 2:g} m for pixel centres; whole-pixel shifts: see GRID CHECK)")
    span_x, span_y = np.ptp(x_m), np.ptp(y_m)
    print(f"  Map span: {span_x:,.0f} m x {span_y:,.0f} m "
          f"(expected ~{2 * BUFFER_M:,} m for BUFFER_M = {BUFFER_M} m)")
    if not (0.9 * 2 * BUFFER_M <= max(span_x, span_y) <= 1.1 * 2 * BUFFER_M):
        print("  WARNING: map span does not match the ROI diameter - check x/y units.")

    col = np.rint((x_m - x_m.min()) / S).astype(int)
    row = np.rint((y_m.max() - y_m) / S).astype(int)
    n_rows, n_cols = row.max() + 1, col.max() + 1
    n_cells = np.unique(row * n_cols + col).size
    print(f"  Grid: {n_rows} rows x {n_cols} cols, {n_cells:,} filled cells")
    if n_cells < len(px):
        print(f"  WARNING: {len(px) - n_cells:,} pixels share a cell with another "
              "pixel (grid step mismatch) - the map is coarser than the data.")
    grid = np.full((n_rows, n_cols), np.nan)
    grid[row, col] = px["ndvi"].to_numpy()
    extent = [x_m.min() - S / 2, x_m.max() + S / 2,
              y_m.min() - S / 2, y_m.max() + S / 2]

    # classes (a, b]: EDGES[i] < ndvi <= EDGES[i+1]  (same rule as WF01b)
    inner = EDGES[1:-1]
    n_cls = len(COLORS)
    cls_grid = np.ma.masked_where(
        np.isnan(grid), np.digitize(np.nan_to_num(grid, nan=-9.0), inner, right=True))
    cmap_cls = ListedColormap(COLORS)
    cmap_cls.set_bad("lightgrey")
    norm_cls = BoundaryNorm(np.arange(-0.5, n_cls + 0.5), n_cls)

    def draw_rings(axis):
        """Thin dashed reference circles (RING_RADII, metres) around the ROI point."""
        xlim, ylim = axis.get_xlim(), axis.get_ylim()
        if not (min(xlim) <= roi_x <= max(xlim) and min(ylim) <= roi_y <= max(ylim)):
            print("  WARNING: ROI centre is outside the map extent - rings not drawn.")
            return
        for r in RING_RADII:
            axis.add_patch(Circle((roi_x, roi_y), r, fill=False, edgecolor=RING_COLOR,
                                  linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5))
            if RING_LABELS:
                d = r / np.sqrt(2)
                axis.text(roi_x + d, roi_y + d, f"{r} m", fontsize=7, ha="left",
                          va="bottom", zorder=6, clip_on=True,
                          bbox=dict(facecolor="white", alpha=0.7, edgecolor="none", pad=1))
        axis.set_xlim(xlim)
        axis.set_ylim(ylim)

    plt.close("all")
    fig, ax = plt.subplots(1, 2, figsize=FIG_SIZE,
                           gridspec_kw={"width_ratios": FIG_WIDTH_RATIOS})

    ax[0].imshow(cls_grid, cmap=cmap_cls, norm=norm_cls, extent=extent,
                 interpolation="nearest", origin="upper")
    draw_rings(ax[0])
    ax[0].ticklabel_format(style="plain", useOffset=False)
    ax[0].set_title(f"NDVI classes - {SITE_NAME} {SELECTED_DATE} (Sentinel-2, 10 m)")
    ax[0].set_xlabel(f"Easting (m, {EXPORT_CRS})")
    ax[0].set_ylabel(f"Northing (m, {EXPORT_CRS})")

    vals = px["ndvi"].to_numpy()
    _, bin_edges, bars = ax[1].hist(vals, bins=HIST_BINS, edgecolor="k", linewidth=0.4)
    centres = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    for c, b in zip(np.digitize(centres, inner, right=True), bars):
        b.set_facecolor(COLORS[c])
    ax[1].axvline(T, color="k", linestyle="--", linewidth=1)
    ax[1].text(T, ax[1].get_ylim()[1] * 0.97, f"  threshold {T}", fontsize=8, va="top")
    ax[1].set_title("NDVI distribution")
    ax[1].set_xlabel("NDVI")
    ax[1].set_ylabel("Pixel count")
    ax[1].legend(
        handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(COLORS, LABELS)],
        loc="upper left", title="NDVI class", fontsize=8, title_fontsize=9,
    )

    stats_txt = (
        f"Valid pixels (D): {rs('n_px_total', '{:,.0f}')}   |   "
        f"NDVI > {T} px / total px (F): {rs('ndvi_ratio', '{:.3f}')}   |   "
        f"cloud mask: {CLOUD_MASK_VALUE}   |   "
        f"VIBEdex (R): {rs('VIBEdex', '{:.4f}')} (growing weeks {GROWING_WEEKS_USED})\n"
        f"Unbiased ROI NDVI (G): {rs('ndvi_unbiased', '{:.3f}')}   |   "
        f"Unbiased ROI NDBI (> {TB:g}) (I): {rs('ndbi_unbiased', '{:.3f}')}   |   "
        f"Rao's Q of NDVI (ROI mean, {_w}x{_w}) (M): {rs('raoq_roi')}   |   "
        f"MESH (NDVI > {TM:g}) (P): {rs('mesh_raw_ha', '{:,.1f}')} ha   |   "
        f"MESH relative (P/C): {rs('mesh_relative')}   |   "
        f"patches (Q): {rs('n_patches', '{:,.0f}')}"
    )

    fig.tight_layout(rect=(0, 0.10, 1, 1))
    fig.text(0.5, 0.02, stats_txt, ha="center", va="bottom", fontsize=9,
             bbox=dict(facecolor="white", edgecolor="grey", pad=6))

    fig.savefig(PLOT_PNG, dpi=FIG_DPI)
    print("Graphic saved:", PLOT_PNG)
    try:
        plt.show()
    except Exception as exc:
        print("On-screen display skipped:", exc)

    cls_vals = np.digitize(vals, inner, right=True)
    for i, lab in enumerate(LABELS):
        print(f"  {lab:<30} {(cls_vals == i).mean() * 100:5.1f}%")

    if "ndbi" in px.columns:
        nb = px["ndbi"].to_numpy(float)
        nb = nb[np.isfinite(nb)]
        if nb.size:
            print(f"  NDBI (pixel CSV): mean {nb.mean():.3f}, median {np.median(nb):.3f}, "
                  f"> {TB:g}: {(nb > TB).mean() * 100:.1f}% of pixels")

    plt.close(fig)
    del grid, cls_grid
else:
    print("Pixel CSV not found, graphic skipped:", PIXELS_CSV)

# %%
# =============================================================================
# INTERACTIVE MAP -> map_<date>_lat<LAT>_lon<LON>.html
# =============================================================================
if MAKE_MAP:
    try:
        import geemap

        palette = [c.lstrip("#") for c in COLORS]
        ndvi_cls = ee.Image(0)
        for e in EDGES[1:-1]:
            ndvi_cls = ndvi_cls.add(ndvi.gt(e))          # 0..n-1, (a, b] rule as the PNG
        ndvi_cls = ndvi_cls.updateMask(ndvi.mask()).clip(area_of_interest)

        rq = _num(roistats.get("raoq_roi"))
        rq_max = 2 * rq if np.isfinite(rq) and rq > 0 else 0.15
        outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(area_of_interest)]), 1, 2)

        m = geemap.Map(center=[ROI_LON_LAT[1], ROI_LON_LAT[0]], zoom=13)
        m.addLayer(rgb_src.clip(aoi_box),
                   {"bands": ["B4", "B3", "B2"], **RGB_VIS}, f"RGB {SELECTED_DATE}")
        m.addLayer(ndvi.clip(area_of_interest),
                   {"min": 0.0, "max": 0.9, "palette": ["d73027", "fee08b", "1a9850"]},
                   "NDVI (continuous)", shown=False)
        m.addLayer(ndvi_cls, {"min": 0, "max": len(palette) - 1, "palette": palette},
                   "NDVI classes")
        m.addLayer(ndbi.clip(area_of_interest), NDBI_MAP_VIS,
                   "NDBI (continuous)", shown=False)
        m.addLayer(built.selfMask().clip(area_of_interest), {"palette": ["b2182b"]},
                   f"NDBI > {TB:g} (built-up / bare)", shown=False)
        m.addLayer(habitat.selfMask().clip(area_of_interest), {"palette": ["006400"]},
                   f"MESH habitat (NDVI > {TM:g})", shown=False)
        m.addLayer(raoq.clip(area_of_interest),
                   {"min": 0.0, "max": rq_max, "palette": ["440154", "21918c", "fde725"]},
                   f"Rao's Q of NDVI ({_w}x{_w})", shown=False)
        m.addLayer(outline, {"palette": ["000000"]}, "ROI")
        m.to_html(str(MAP_HTML))
        print("Map saved:", MAP_HTML)
    except Exception as exc:
        print("Map step skipped:", exc)

# %%
# =============================================================================
# DONE (+ optional derivation of the d reference limits; nothing is written)
# =============================================================================
if DERIVE_D_LIMITS:
    print("\nDERIVE d REFERENCE LIMITS")
    derive_d_limits(THIS_RUN_TAG, D_REF_ROOT or DESKTOP_DIR)

print("\nAll outputs in:", OUTPUT_DIR)
if export_failed or export_unfinished:
    print(f"NOTE: {len(export_failed)} export(s) failed, {len(export_unfinished)} unfinished "
          "(see the export summary above).")
if grid_check_ok is False:
    print(f"NOTE: the grid check found an offset or mismatch - see {GRID_CHECK_CSV.name}.")
elif grid_check_ok:
    print("Grid check: every .tif agrees with the pixel CSV at the same x/y.")
print("Done.")
