#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 11 Dec 2026
Modified: 19 Dec 2026
Authors : bruce-vdb, claude

FROZEN D_LIMITS!!! (from 2022 run)


-----------------------------------------------------------------------------
RL_WF02a_v3.2.py  <== short name
RL_WF02a_PULL-sentinel2_SELECT-sits_CALC-roistats+VIBEdex_BUILD-csvs+pngs+txt_v3.2.py
-----------------------------------------------------------------------------
  "sits" = Satellite Image Time Series. One year (START_DATE .. END_DATE) of
  Sentinel-2 data for ONE circular ROI is searched, a set of dates is selected
  and approved by the user, and for EVERY approved date the roistats and the
  VIBE Index (VIBEdex) are computed with the SAME code as WF01a v3.1 / WF01b v3.1.

====================
Functionality
===================

  1. SEARCH   every acquisition date covering the ROI (server-side table)
                --> sits-all_<sits-year>_lat<LAT>_lon<LON>.csv
                 (row, date, tiles_ct, scene_cloud_pct, roi_cover_pct,
                  roi_clear_pct, cloud_mask) (same file as in WF01a v3.1)
                 
  2. PAUSE    (a) all dates listed, 
              (b) user selects threshold 0-1 on roi_clear_pct / 100,
              (c) selected dates are now marked "*", 
              (d) a review loop is provided  (+ / - rows, ranges, dates), 
              (e) final approved dates are listed, 
              (f) user enters the no. growing weeks per year.
              
              Set CLEAR_THRESHOLD / SELECTED_DATES / AUTO_APPROVE / GROWING_WEEKS
              to skip the prompts.
              
  3. CSV      roistats_sits-selected_<sits-year>_lat<LAT>_lon<LON>.csv is created
              (row, date) and completed in step 5.
              
  4. PER DATE (lazy server-side GEE graph per approved date, shared with WF01a v3.1)
              bands selected: B2, B3, B4, B8, B8A, B11 (tiles mosaicked, cloud mask, 0-1),
              ppstats calculated: ndvi, ndbi, raoq (Rao's Q of raw NDVI, 3x3 window),
                                        
              roistats (v3.0 schema, see below):
                M raoq_mean_roi          = ROI mean of the raoq ppstat
                P mesh_area-m2           = sum(a_i^2) / A_total (patches ndvi > T_mesh)
                C total_area-m2          = A_total = valid (unmasked) ROI area
                G ndvi_unbsed-mean_roi   = (mean B8 - mean B4)/(sum) over ndvi > T
                I ndbi_unbsed-mean_roi   = (mean B11 - mean B8A)/(sum) over ndbi > T_ndbi
                  --> roistats_per-date/roistats_<date>_lat<LAT>_lon<LON>.csv (one per date)
                
              VIBEdex = m * f^2 * A^exponent * d
                m = F, 
                f = growing weeks / 52, 
                A = G, exponent [0.2,0.4) 3.0 | [0.4,0.6) 2.5 | [0.6,1.0] 2.0,
                d = bilinear between D_CORNERS of MESH relative (P / C) and Rao's Q (M),
                    both rescaled 0-1 between the d limits (frozen or ROI-derived)
                    
  5. CSV      roistats_sits-selected_... completed (columns A..S):
              row, date, total_area-m2, total_px_ct, ndvi_threshold,
              ndvi-px-ct_to_total-px-ct, ndvi_unbsed-mean_roi, ndbi_threshold,
              ndbi_unbsed-mean_roi, raoq_spectral-input, raoq_px-ct-window,
              raoq_px-ct, raoq_mean_roi, mesh_neighbors, mesh_habitat-threshold,
              mesh_area-m2, mesh_patches_ct, VIBEdex, VIBEdex_flag (MAX / MIN)
              
              The per-date roistats files are rewritten with the SAME columns.
              
  6. PLOTS    date_vs_VIBEdex_ / date_vs_ndvi_ / date_vs_ndbi_ / date_vs_raoq_ /
              date_vs_mesh-patches_<sits-year>_lat<LAT>_lon<LON>.png
              (ROI mean values; max, min and median marked)
              
  7. FREQ     sits-selected_freq-dist-outputs.txt (FREQ_VARIABLES)
  
  8. EXPORTS  All into ONE folder on the Desktop:
                --> <DESKTOP_DIR>/sits_processed-data_lat<LAT>_lon<LON>_<sits-year>/
                <date> = YYYY-MM-DD, 
                <sits-year> = year of START_DATE (or YYYY-YYYY)
                
            sits-all_<sits-year>_lat<LAT>_lon<LON>.csv
            roistats_sits-selected_<sits-year>_lat<LAT>_lon<LON>.csv
            date_vs_<variable>_<sits-year>_lat<LAT>_lon<LON>.png        (5 plots)
            sits-selected_freq-dist-outputs.txt
            roistats_per-date/roistats_<date>_lat<LAT>_lon<LON>.csv     (one per date)
            audit/sits-vibe-components_<sits-year>_lat<LAT>_lon<LON>.csv (VIBEdex audit)
            audit/sits_column_key.csv                                   (file, letter, column)

     
===============
Versions
===============
V3.2 changes (vs V3.1)
    * revamped VIBEdex calc

V3.1 changes (vs V3.0)
  * d limits are derived from the ROI's own approved dates, or taken from a frozen
    D_LIMITS entry keyed by ROI + settings (D_LIMITS_MODE). The provisional limits
    and the search through older roistats files are removed.
  * VIBEdex: the A factor is A^exponent (no inverse of A); new A_EXPONENT_BINS.
    VIBEdex = m * f^2 * A^exponent * d.

V3.0 changes (vs V1.0)
  * SCHEMA  per-date roistats and sits-selected restructured / renamed (A row ..
            S VIBEdex_flag); raoq_normalized and mesh_total_area removed;
            MESH_TOTAL_AREA removed (A_total is ALWAYS the valid ROI area);
            MESH relative = mesh_area-m2 / total_area-m2 (derived).
  * VIBEdex legacy d removed (d_legacy_split, D_CORNERS_V20, HIGH_LOW_SPLIT,
            high_low). The JSON limits file and the pooled / provisional chain are
            replaced by the in-code table D_LIMITS (keyed by the run-settings tag);
            derive_d_limits() prints a new entry on request (DERIVE_D_LIMITS).
  * NAMES   sits-all / sits-selected / per-date files / plot renamed; 4 new plots
            (ndvi, ndbi, raoq, mesh-patches). Audit "sits-roistats-full" removed
            (the per-date files now hold every roistat that is kept).
  * SHARED  identical v3.0 block and GEE roistats graph in WF01a / WF01b / WF02a.

=============
Method notes
==============
  * COMPUTE_MODE = "export": one GEE table export per date (parallel, polled
    together; a failed date does not stop the others). "getinfo": one date after
    the other with getInfo() (no bucket; may time out on large ROIs).
    
  * SKIP_EXISTING = True: a date whose per-date roistats file already exists AND
    was made with the same settings (J, K, E, N, O, H) is not recomputed.
    NB: the cloud mask is no longer stored in the per-date files (it is in
    sits-all): delete roistats_per-date/ after changing the cloud mask settings.
    
  * The raw GEE table is read into memory; a provisional per-date file (VIBEdex
    empty) is written at once, then rewritten with VIBEdex / flag at the end.
  
  * roistats NODATA is written as -9999 in the per-date files and as an EMPTY
    cell in roistats_sits-selected.

 

  ---------------------------------------------------------------------------
  QUICK START
  ---------------------------------------------------------------------------
  1. Packages (in the ai-apis venv):
   <<< bash
          cd ~/spyder-6/envs && source ./ai-apis/bin/activate
          python3 -m pip install --upgrade pip &&
          pip install --upgrade spyder-kernels earthengine-api geemap google-cloud-storage numpy pandas matplotlib tifffile imagecodecs pyproj &&
          deactivate
   >>>
       Re-start kernel!!


  2. Set the environment variable, GOOGLE_APPLICATION_CREDENTIALS, in local computer that points to the
  downloaded .json file
  <<< bash
      echo 'export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"' >> ~/.bashrc
      subl ~/.bashrc
      source ~/.bashrc
  >>>

  3. Set D_LIMITS_MODE switch (default =="auto")
d reference limits (P5, P95) of MESH relative (= mesh_area-m2 / total_area-m2) and of
Rao's Q (raoq_mean_roi). They rescale both variables 0-1 before d is interpolated.
d limits: D_LIMITS_MODE = "auto" derives them from this ROI; paste the printed
entry into D_LIMITS to freeze them.

      "auto":    use the frozen D_LIMITS entry of this ROI + settings if there is one,
                 otherwise derive them from this run's approved dates
                
      "derive":  always derive from this run's approved dates (ignore D_LIMITS)
      
     "frozen"   requires a D_LIMITS entry; stop before any GEE work if there is none

**Recommended Run Sequence*
     (i) Run `RL_WF02a_v3.1.py` for the ROI and the sits.
     (ii) Copy the `D_LIMITS` entry it prints into all three scripts for the same ROI
          and the same date(s) within the same sits.
     (iii) Run `WF01a`, then run `WF01b`.



  4. Before running, check/change:
      A. D_LIMITS switch
      B. LON, LAT + EPSG desiganation 
      C. ""
      D. ""
      E. MESH neighborhood
      F. Year
      
      SEE BELOW

  5.  NB
     * Raise TILE_SCALE if exports fail with "User memory limit exceeded".
     * To rebuild CSVs / PNGs / TXT from existing per-date roistats without any new
       GEE computation: keep SKIP_EXISTING = True (all dates are found locally).

  6. Clean the bucket (WF02a writes into gs://<bucket>/WF02a/...):
      
 <<< bash
     gcloud storage ls -l --recursive gs://ag-remote-bucket01/

     gcloud storage rm --recursive gs://ag-remote-bucket01/WF01a/ &&
     gcloud storage rm --recursive gs://ag-remote-bucket01/WF02a/
>>>


-------------------
DATA FOR THIS RUN
---------------------
    
A1. Set D_LIMITS_MODE switch to generate D_LIMITS table (default == "auto")
    D_LIMITS_MODE = "frozen"


A2. 
D_LIMITS = {
# 20 Dec 2026, 2022-01-01 to 2023-01-01, cloud mask csplus:cs_cdf>=0.6
"lat19.190335_lon-100.088829_r3000m|ndvi-1-0p25-valid-4-0p6":
    dict(mesh=(0.13489556139574005, 0.7060133086290428), raoq=(0.042440728875289775, 0.0638308110668878)),
}



B.   run "FIND_EPSG_UTMzone_location-on-worldmaps_v2.1.py"
    * LAT LON
    * EPSG CRS

C. check/change LON, LAT
    # ---- Region of interest and search window ----------------------------------
    # Universidad del Medio Ambiente (UMA), 4, Calle Del Pino, 
    # San Mateo Acatitlán, Valle de Bravo, Estado de México, 51200, México

    ROI_LON_LAT = [-100.088829, 19.190335]   # Longitude, Latitude


D.  check/change EPSG desiganation
    EXPORT_CRS = 'EPSG:32614'  # WGS 84 / UTM zone 14N


E. set MESH neighborhood
    MESH_EIGHT_CONNECTED = False  # True = 8-neighbour patches, False = 4-neighbour

F.  Set the year to obtain the eod

    START_DATE = "2025-01-01"
    END_DATE = "2026-01-01"                  # end exclusive
   
G. prep an "IPythonOutput_WF02a_FROZEN.txt" file on Desktop
    Title:          IPython Output
    Project:        Remote Sensing for Ag
    Investigation:  Mexico_lat19.190335_lon-100.088829_2025
    Author:         bmarron
    Created:        21 Dec 2026

H. image-selection threshold (0-1) for roi_clear_pct and growing weeks
    t       = 0.80
    wks     = 45

"""
# %%
import io
import json
import os
import re
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

import ee
from google.cloud import storage

# =============================================================================
# CONFIGURATION FOR THIS RUN
# =============================================================================
# ---- Region of interest and search window ----------------------------------
# Universidad del Medio Ambiente (UMA), 4, Calle Del Pino, 
# San Mateo Acatitlán, Valle de Bravo, Estado de México, 51200, México

ROI_LON_LAT = [-100.088829, 19.190335]   # Longitude, Latitude
BUFFER_M = 3000                          # circular ROI radius, metres

START_DATE = "2025-01-01"
END_DATE = "2026-01-01"                  # end exclusive

LIST_ROI_CLEAR = True        # compute ROI coverage / clear % per date (server-side; REQUIRED)
LIST_STATS_SCALE = 60        # metres; coarse scale is enough for the date table

# ---- Date selection (PAUSE-1) / growing season ------------------------------
CLEAR_THRESHOLD = None       # None = ask; 0-1, selects roi_clear_pct >= 100 * threshold
AUTO_APPROVE = False         # True + CLEAR_THRESHOLD set = no review loop
SELECTED_DATES = None        # None = interactive; or a list, e.g. ["2022-01-06", "2022-02-15"]
GROWING_WEEKS = None         # None = ask (1-52); VIBEdex f = GROWING_WEEKS / WEEKS_PER_YEAR
WEEKS_PER_YEAR = 52

# ---- Bands, cloud mask, export grid ------------------------------------------
BANDS = ["B2", "B3", "B4", "B8", "B8A", "B11"]
APPLY_CLOUD_MASK = True

CLOUD_MASK_METHOD = "csplus"    # "csplus" = Cloud Score+ (recommended) | "scl" = legacy

# -- Cloud Score+ (option "csplus")
CS_PLUS_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CS_PLUS_BAND = "cs_cdf"      # "cs_cdf" (recommended) or "cs"
CS_PLUS_THRESHOLD = 0.60     # keep pixels with cs_cdf >= threshold (usual range 0.50-0.65)
CSPLUS_SCENE_CLOUD_MAX = 100 # 100 = NO scene-level filter (every tile of the date is used)

RESAMPLE_20M = None          # None (nearest) | "bilinear" | "bicubic"

EXPORT_CRS = 'EPSG:32614'    # WGS 84 / UTM zone 14N
EXPORT_SCALE = 10            # metres
TILE_SCALE = 8               # memory head-room for reduceRegion/reduceToVectors

# -- legacy SCL option ("scl"): used only when CLOUD_MASK_METHOD = "scl"
# SCL classes REMOVED: 0 no data, 1 saturated/defective, 3 cloud shadow,
# 8 cloud medium prob, 9 cloud high prob, 10 thin cirrus, 11 snow/ice
MASK_SCL_CLASSES = [0, 1, 3, 8, 9, 10, 11]
LIST_CLOUD_MAX = 60          # scene CLOUDY_PIXEL_PERCENTAGE limit (scl mode: listing AND mosaic)

# ---- Per-pixel and ROI statistics (SHARED: WF01a v3.1 = WF02a v3.1) -----------
NDVI_THRESHOLD = 0.25        # pixels with ndvi <= threshold are excluded (m, A)
MESH_NDVI_THRESHOLD = 0.60   # MESH habitat = ndvi > this (patches for MESH only).
                             # Keep FIXED across dates / sites (D_LIMITS are keyed by it).
NDBI_BANDS = ("B11", "B8A")  # (SWIR-1, narrow NIR): ndbi = (B11 - B8A) / (B11 + B8A)
NDBI_THRESHOLD = 0.0         # ndbi unbiased mean uses ONLY pixels with ndbi > threshold
RAOQ_INPUT = "ndvi"          # Rao's Q is computed on RAW NDVI only (fixed)
RAOQ_RADIUS_PX = 1           # 1 -> 3x3 window (keep 1 for comparability)
MESH_EIGHT_CONNECTED = False  # True = 8-neighbour patches, False = 4-neighbour
                             # (A_total is ALWAYS the valid, unmasked ROI area)

# ---- VIBE Index (VIBEdex) -- SHARED v3.0 configuration (WF01a, WF01b, WF02a) ----
A_EXPONENT_BINS = [          # (lo, hi, exponent): lo <= A < hi; the last bin includes hi
    (0.2, 0.4, 3.0),
    (0.4, 0.6, 2.5),
    (0.6, 1.0, 2.0),
]

D_CORNERS = {   # (MESH class, RaoQ class): d ; non-decreasing in both inputs
    ("Low", "Low"): 0.6,
    ("Low", "High"): 0.7,
    ("High", "Low"): 0.8,
    ("High", "High"): 1.3,
}

###################
# D_LIMITS
####################
# d reference limits (P5, P95) of MESH relative (= mesh_area-m2 / total_area-m2) and of
# Rao's Q (raoq_mean_roi). They rescale both variables 0-1 before d is interpolated.
#   "auto"   : use the frozen D_LIMITS entry of this ROI + settings if there is one,
#              otherwise derive them from this run's approved dates
#   "derive" : always derive from this run's approved dates (ignores D_LIMITS)
#   "frozen" : require a D_LIMITS entry; stop before any GEE work if there is none

D_LIMITS_MODE = "frozen"

# To FREEZE: run once, then paste the entry the script prints into D_LIMITS.
D_LIMITS = {
# 20 Dec 2026, 2022-01-01 to 2023-01-01, cloud mask csplus:cs_cdf>=0.6
"lat19.190335_lon-100.088829_r3000m|ndvi-1-0p25-valid-4-0p6":
    dict(mesh=(0.13489556139574005, 0.7060133086290428), raoq=(0.042440728875289775, 0.0638308110668878)),
}

D_REF_PCT = (5, 95)
D_REF_MIN_N = 10             # minimum dates with values before limits are derived

# ---- Graphics / frequency tables -------------------------------------------------
LATLON_DECIMALS = 6          # lat<LAT>_lon<LON> in all file names (6 = exact ROI point)
LATLON_PREFIX = None         # None = lat<LAT>_lon<LON>; or any text

PLOT_FIG_SIZE = (14, 7)
PLOT_DPI = 200
PLOT_SERIES = [   # (sits-selected column, file label, y-axis label, line colour, number format)
    ("VIBEdex", "VIBEdex", "VIBEdex", "seagreen", "{:.4f}"),
    ("ndvi_unbsed-mean_roi", "ndvi", "Unbiased ROI mean NDVI", "forestgreen", "{:.4f}"),
    ("ndbi_unbsed-mean_roi", "ndbi", "Unbiased ROI mean NDBI", "indianred", "{:.4f}"),
    ("raoq_mean_roi", "raoq", "ROI mean Rao's Q of NDVI", "purple", "{:.4f}"),
    ("mesh_patches_ct", "mesh-patches", "MESH patches (count)", "steelblue", "{:.0f}"),
]

FREQ_VARIABLES = ["total_px_ct", "ndvi_unbsed-mean_roi", "ndbi_unbsed-mean_roi",
                  "raoq_mean_roi", "mesh_area-m2", "mesh_patches_ct", "VIBEdex"]
FREQ_N_CLASSES = None         # None = Sturges: ceil(log2(N) + 1); or an int
FREQ_DECIMALS = 4

# ---- Outputs -------------------------------------------------------------------
BUCKET_NAME = "ag-remote-bucket01"
BUCKET_ROOT = "WF02a"                    # gs://<bucket>/WF02a/<sits-year>_lat<LAT>_lon<LON>/
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "sits_processed-data"    # <DESKTOP_DIR>/sits_processed-data_<latlon>_<year>

COMPUTE_MODE = "export"      # "export" (GEE batch tasks via the bucket) | "getinfo"
RUN_EXPORT = True            # export mode: start the GEE tasks
RUN_DOWNLOAD = True          # export mode: read the per-date GEE tables
SKIP_EXISTING = True         # reuse per-date roistats already in roistats_per-date
WRITE_AUDIT_FILES = True     # audit/ sub-folder (VIBE components, column key)
EXPORT_TIMEOUT_S = 4 * 60 * 60
POLL_EVERY_S = 30

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert {"B4", "B8"} <= set(BANDS), "BANDS must contain B4 and B8 for NDVI."
assert set(NDBI_BANDS) <= set(BANDS), "BANDS must contain B11 and B8A for NDBI."
assert RAOQ_INPUT == "ndvi", "Rao's Q is computed on NDVI only."
assert int(RAOQ_RADIUS_PX) >= 1, "RAOQ_RADIUS_PX must be >= 1 (1 = 3x3)."
assert -1.0 < MESH_NDVI_THRESHOLD < 1.0, "MESH_NDVI_THRESHOLD must be in (-1, 1)."
assert -1.0 <= NDBI_THRESHOLD < 1.0, "NDBI_THRESHOLD must be in [-1, 1)."
assert CLOUD_MASK_METHOD in ("csplus", "scl")
assert CS_PLUS_BAND in ("cs", "cs_cdf")
assert 0.0 < CS_PLUS_THRESHOLD < 1.0
assert LIST_ROI_CLEAR, "WF02a selects dates by roi_clear_pct: LIST_ROI_CLEAR must be True."
assert CLEAR_THRESHOLD is None or 0.0 <= CLEAR_THRESHOLD <= 1.0, "CLEAR_THRESHOLD must be 0-1."
assert GROWING_WEEKS is None or 1 <= int(GROWING_WEEKS) <= WEEKS_PER_YEAR
assert COMPUTE_MODE in ("export", "getinfo")

# One explicit 10 m grid: pixel edges on multiples of EXPORT_SCALE (centres at ...5 m)
CRS_TRANSFORM = [EXPORT_SCALE, 0, 0, 0, -EXPORT_SCALE, 0]


# %%
# =============================================================================
# SHARED BLOCK  (identical in RL_WF01a_v3.1, RL_WF01b_v3.1, RL_WF02a_v3.1)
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
    ("VIBEdex", "VIBEdex", "VIBE Index = m * f^2 * A^exponent * d"),                # R
]
VIBEDEX_FLAG_SPEC = ("VIBEdex_flag", "VIBEdex_flag",
                     "MAX / MIN VIBEdex of the selected dates (WF02a)")             # S
ROISTATS_V3_COLUMNS = [c for c, _, _ in ROISTATS_V3_SCHEMA]
V3_TO_INTERNAL = {v3: i for v3, i, _ in ROISTATS_V3_SCHEMA + [VIBEDEX_FLAG_SPEC] if i}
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


def derive_d_limits(df):
    """P5/P95 (D_REF_PCT) of MESH relative and Rao's Q over the dates of THIS run."""
    v = df[["mesh_relative", "raoq_roi"]].apply(pd.to_numeric, errors="coerce")
    v = v.replace([np.inf, -np.inf], np.nan).dropna()
    if len(v) < D_REF_MIN_N:
        raise ValueError(f"only {len(v)} date(s) with MESH and Rao's Q values; "
                         f"{D_REF_MIN_N} are needed to derive the d limits.")
    mesh = _chk_lim("MESH", np.percentile(v["mesh_relative"], D_REF_PCT))
    raoq = _chk_lim("RAOQ", np.percentile(v["raoq_roi"], D_REF_PCT))
    return dict(mesh=mesh, raoq=raoq, n=len(v))


def get_d_limits(key, df):
    """d reference limits of this ROI + settings: frozen (D_LIMITS) or derived from df."""
    if D_LIMITS_MODE != "derive" and key in D_LIMITS:
        lim = D_LIMITS[key]
        return dict(mesh=_chk_lim("MESH", lim["mesh"]), raoq=_chk_lim("RAOQ", lim["raoq"]),
                    source=f"frozen D_LIMITS[{key!r}]", settings=key, frozen=True)
    lim = derive_d_limits(df)
    return dict(mesh=lim["mesh"], raoq=lim["raoq"], settings=key, frozen=False,
                source=f"derived from this ROI, P{D_REF_PCT[0]}-P{D_REF_PCT[1]} of "
                       f"n = {lim['n']} dates (not frozen)")


VIBE_COMPONENT_SCHEMA = [   # (column, description) -> letter from position
    ("date", "acquisition date (roistats B)"),
    ("Lat", "ROI centre latitude (ROI_LON_LAT)"),
    ("Lon", "ROI centre longitude (ROI_LON_LAT)"),
    ("m", "ndvi-px-ct_to_total-px-ct (roistats F)"),
    ("growing_weeks", "active growing weeks"),
    ("f", "growing_weeks / WEEKS_PER_YEAR"),
    ("A", "ndvi_unbsed-mean_roi (roistats G)"),
    ("exponent", "A exponent from A_EXPONENT_BINS"),
    ("A_pow", "A ^ exponent"),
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
    ("VIBEdex", "m * f^2 * A^exponent * d"),
    ("d_ref_settings", "run-settings tag (key of D_LIMITS)"),
]
VIBE_COMPONENT_COLUMNS = [c for c, _ in VIBE_COMPONENT_SCHEMA]


def vibe_components(r, weeks, lims, lat, lon):
    """VIBEdex = m * f^2 * A^exponent * d for ONE internal roistats row -> dict."""
    f_val = weeks / WEEKS_PER_YEAR
    mm, A, mesh, rao = (_num(r.get(c)) for c in
                        ("ndvi_ratio", "ndvi_unbiased", "mesh_relative", "raoq_roi"))
    ex = a_exponent(A) if np.isfinite(A) else np.nan
    d = mesh_s = rao_s = A_pow = vibe = np.nan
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
            A_pow = A ** ex
            vibe = mm * f_val ** 2 * A_pow * d
    return {
        "date": str(r.get("date")), "Lat": float(lat), "Lon": float(lon), "m": mm,
        "growing_weeks": int(weeks), "f": f_val, "A": A, "exponent": ex,
        "A_pow": A_pow,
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


_c = D_CORNERS
assert (_c[("Low", "High")] >= _c[("Low", "Low")] and _c[("High", "High")] >= _c[("High", "Low")]
        and _c[("High", "Low")] >= _c[("Low", "Low")]
        and _c[("High", "High")] >= _c[("Low", "High")]), \
    "D_CORNERS must make d non-decreasing in both MESH and Rao's Q."
assert D_LIMITS_MODE in ("auto", "derive", "frozen")
# ============================ end of SHARED v3.0 BLOCK ===========================

# Settings tag of THIS run

THIS_RUN_TAG = settings_tag(RAOQ_INPUT, RAOQ_RADIUS_PX, NDVI_THRESHOLD,
                            8 if MESH_EIGHT_CONNECTED else 4, MESH_NDVI_THRESHOLD)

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
area_of_interest = roi.buffer(BUFFER_M)      # circle: all statistics
export_proj = ee.Projection(EXPORT_CRS, CRS_TRANSFORM)   # 10 m grid, edges on multiples of 10 m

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
# OUTPUT FOLDER  (single Desktop folder for ALL local outputs)
# =============================================================================
_lon, _lat = ROI_LON_LAT
_dd = LATLON_DECIMALS
LATLON_TAG = LATLON_PREFIX or f"lat{_lat:.{_dd}f}_lon{_lon:.{_dd}f}"
LATLON_LABEL = f"lat {_lat:.{_dd}f}, lon {_lon:.{_dd}f}"

# Key of D_LIMITS: ROI (centre + radius) and run settings - checked BEFORE any GEE work
D_KEY = f"lat{_lat:.6f}_lon{_lon:.6f}_r{BUFFER_M:g}m|{THIS_RUN_TAG}"
if D_LIMITS_MODE == "frozen" and D_KEY not in D_LIMITS:
    sys.exit(f"D_LIMITS_MODE = 'frozen' but D_LIMITS has no entry {D_KEY!r}.")
_y0 = pd.Timestamp(START_DATE).strftime("%Y")
_y1 = (pd.Timestamp(END_DATE) - pd.Timedelta(days=1)).strftime("%Y")
YEAR_TAG = _y0 if _y0 == _y1 else f"{_y0}-{_y1}"
SITS_TAG = f"{YEAR_TAG}_{LATLON_TAG}"                  # <sits-year>_lat<LAT>_lon<LON>

OUTPUT_DIR = DESKTOP_DIR / f"{FOLDER_PREFIX}_{LATLON_TAG}_{YEAR_TAG}"
ROISTATS_DIR = OUTPUT_DIR / "roistats_per-date"
AUDIT_DIR = OUTPUT_DIR / "audit"
for _d in (OUTPUT_DIR, ROISTATS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
if WRITE_AUDIT_FILES:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

SITS_ALL_CSV = OUTPUT_DIR / f"sits-all_{SITS_TAG}.csv"
SITS_SELECTED_CSV = OUTPUT_DIR / f"roistats_sits-selected_{SITS_TAG}.csv"
FREQ_TXT = OUTPUT_DIR / "sits-selected_freq-dist-outputs.txt"
VIBE_COMP_CSV = AUDIT_DIR / f"sits-vibe-components_{SITS_TAG}.csv"
COLUMN_KEY_CSV = AUDIT_DIR / "sits_column_key.csv"
BUCKET_DIR = f"{BUCKET_ROOT}/{SITS_TAG}"           # bucket "folder" for the per-date exports


def plot_png(label):
    return OUTPUT_DIR / f"date_vs_{label}_{SITS_TAG}.png"


def roistats_local_path(ds):
    return ROISTATS_DIR / f"roistats_{ds}_{LATLON_TAG}.csv"


def roistats_blob_prefix(ds):
    return f"{BUCKET_DIR}/roistats-gee_{ds}_{LATLON_TAG}"


print("Output folder:", OUTPUT_DIR)

# %%
# =============================================================================
# 1. SEARCH: AVAILABLE DATES FOR THE ROI (one row per date, computed server-side)
#    -> sits-all_<sits-year>_lat<LAT>_lon<LON>.csv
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

write_sits_all(dates_df, SITS_ALL_CSV)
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


def flag_by_threshold(thr_):
    """Dates with roi_clear_pct >= 100 * thr (sorted)."""
    pct = pd.to_numeric(dates_df["roi_clear_pct"], errors="coerce")
    return sorted(dates_df.loc[pct >= thr_ * 100.0 - 1e-9, "date"].tolist())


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
# 3. CREATE CSV-1: roistats_sits-selected_<sits-year>_lat<LAT>_lon<LON>.csv
#    (row, date; completed in step 5)
# =============================================================================
pd.DataFrame({"row": np.arange(1, len(approved) + 1), "date": approved}) \
    .to_csv(SITS_SELECTED_CSV, index=False)
print("Created:", SITS_SELECTED_CSV)

# %%
# =============================================================================
# 4. PER-DATE GEE GRAPH + LOCAL PER-DATE ROISTATS FILES
# =============================================================================
def date_roistats(sel_date):
    """Lazy server-side graph for ONE date ("YYYY-MM-DD") -> ee.Feature (GEE_COLUMNS)."""
    d0 = ee.Date(sel_date)
    day_collection = listing.filterDate(d0, d0.advance(1, "day"))
    bands_img = (
        day_collection.map(lambda im: scale_bands(im, APPLY_CLOUD_MASK))
        .mosaic()
        .select(BANDS)
    )
    pp = compute_ppstats(bands_img)
    values, _ = roistats_values(sel_date, bands_img, pp)
    return ee.Feature(None, values)


def load_local_roistats(path, ds):
    """Internal-name one-row table from a v3.0 per-date roistats file made with THIS
    run's settings (J, K, E, N, O, H) for date ds; None otherwise."""
    if not path.is_file():
        return None
    try:
        df = pd.read_csv(path)
    except (ValueError, OSError, pd.errors.ParserError):
        return None
    need = [v3 for v3, i, _ in ROISTATS_V3_SCHEMA if i not in (None, "VIBEdex")]
    if df.empty or not set(need) <= set(df.columns):
        return None
    r = roistats_internal(df).iloc[[0]].copy()
    row = r.iloc[0]
    if (str(row["date"]) != ds or row_settings_tag(row) != THIS_RUN_TAG
            or _norm_setting(row["ndbi_threshold"]) != _norm_setting(TB)):
        return None
    return r


def save_gee_roistats(ds, df_raw):
    """Raw GEE table of one date -> provisional v3.0 per-date file (VIBEdex empty)."""
    r = roistats_internal(df_raw).iloc[[0]].copy()
    r["date"] = ds
    r["VIBEdex"] = np.nan
    roistats_v3(r).to_csv(roistats_local_path(ds), index=False)


# %%
# =============================================================================
# 4. COMPUTE ON GEE: one table export per date (or getInfo), polled together
# =============================================================================
todo = [d for d in approved
        if not (SKIP_EXISTING and load_local_roistats(roistats_local_path(d), d) is not None)]
print(f"\nApproved dates: {len(approved)} | already computed locally (same settings): "
      f"{len(approved) - len(todo)} | to compute now: {len(todo)}  (mode: {COMPUTE_MODE})")

export_completed, export_failed, export_unfinished = [], {}, {}

if todo and COMPUTE_MODE == "export" and RUN_EXPORT:
    tasks = {}
    for ds in todo:
        try:
            task = ee.batch.Export.table.toCloudStorage(
                collection=ee.FeatureCollection([date_roistats(ds)]),
                description=re.sub(r"[^A-Za-z0-9.,:;_-]", "_",
                                   f"WF02a_roistats_{ds}_{LATLON_TAG}")[:100],
                bucket=BUCKET_NAME,
                fileNamePrefix=roistats_blob_prefix(ds),
                fileFormat="CSV",
                selectors=GEE_COLUMNS,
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

download_failed = {}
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
        newest = max(blobs, key=lambda b: b.updated.timestamp() if b.updated else 0.0)
        try:
            save_gee_roistats(ds, pd.read_csv(io.StringIO(newest.download_as_text())))
            n_dl += 1
        except Exception as exc:
            download_failed[ds] = str(exc)
            print(f"  !! {ds}: could not read {newest.name} ({exc})")
    print(f"Read {n_dl} per-date GEE table(s) -> provisional files in {ROISTATS_DIR.name}/")

getinfo_failed = {}
if todo and COMPUTE_MODE == "getinfo":
    for i, ds in enumerate(todo, 1):
        t0 = time.time()
        try:
            props = date_roistats(ds).getInfo()["properties"]
            save_gee_roistats(ds, pd.DataFrame([{c: props.get(c) for c in GEE_COLUMNS}]))
            print(f"  [{i}/{len(todo)}] {ds}: done in {time.time() - t0:.0f} s")
        except Exception as exc:
            getinfo_failed[ds] = str(exc)
            print(f"  [{i}/{len(todo)}] !! {ds}: {exc}  (other dates continue; "
                  "try COMPUTE_MODE = 'export')")

# %%
# =============================================================================
# 4. ASSEMBLE THE ROISTATS OF ALL APPROVED DATES (internal names)
# =============================================================================
frames, missing_dates = [], []
for ds in approved:
    p = roistats_local_path(ds)
    r = load_local_roistats(p, ds)
    if r is not None:
        frames.append(r)
    else:
        missing_dates.append(ds)
        if p.is_file():
            print(f"  WARNING: {p.name} exists but was made with other settings - not used.")

if not frames:
    sys.exit("No roistats available for any approved date (see the messages above).")
rs_int = pd.concat(frames, ignore_index=True)
print(f"\nroistats available for {len(rs_int)} of {len(approved)} approved date(s).")
if missing_dates:
    print(f"  missing ({len(missing_dates)}): {missing_dates}  -> empty rows in sits-selected")

# %%
# =============================================================================
# 4(d) + 5. VIBEdex PER DATE -> roistats_sits-selected (A..S) + per-date files (A..S)
# =============================================================================
print("\nVIBE INDEX")
print(f"growing weeks = {GROWING_WEEKS_USED}  ->  f = {F_VAL:.4f}")
try:
    lims = get_d_limits(D_KEY, rs_int)
except ValueError as exc:
    sys.exit(f"d reference limits: {exc}")
print(f"d reference limits ({lims['source']}):\n"
      f"  MESH  {lims['mesh'][0]:.5f} - {lims['mesh'][1]:.5f}\n"
      f"  RaoQ  {lims['raoq'][0]:.5f} - {lims['raoq'][1]:.5f}")
if not lims["frozen"]:
    if missing_dates:
        print(f"WARNING: limits derived without {len(missing_dates)} approved date(s); "
              "re-run before freezing.")
    print("To FREEZE these values, paste into D_LIMITS:\n"
          f"    # {datetime.now():%d %b %Y}, {START_DATE} to {END_DATE}, "
          f"cloud mask {CLOUD_MASK_VALUE}\n"
          f'    "{D_KEY}":\n'
          f"        dict(mesh={lims['mesh']}, raoq={lims['raoq']}),")

records = []
for _, r in rs_int.iterrows():
    comp = vibe_components(r, GROWING_WEEKS_USED, lims, _lat, _lon)
    records.append(comp)
    print("  " + vibe_line(comp))
vibe_all = pd.DataFrame(records)[VIBE_COMPONENT_COLUMNS]
rs_int["VIBEdex"] = pd.to_numeric(vibe_all["VIBEdex"], errors="coerce").round(6).to_numpy()

final_int = pd.DataFrame({"date": approved}).merge(rs_int, on="date", how="left")
final_int["VIBEdex_flag"] = ""
_v = pd.to_numeric(final_int["VIBEdex"], errors="coerce")
if _v.notna().any():
    VIBE_MAX, VIBE_MIN, VIBE_MED = float(_v.max()), float(_v.min()), float(_v.median())
    final_int.loc[_v == VIBE_MIN, "VIBEdex_flag"] = "MIN"
    final_int.loc[_v == VIBE_MAX, "VIBEdex_flag"] = "MAX"   # MAX wins if all equal
    MAX_DATES = final_int.loc[_v == VIBE_MAX, "date"].tolist()
    MIN_DATES = final_int.loc[_v == VIBE_MIN, "date"].tolist()
else:
    VIBE_MAX = VIBE_MIN = VIBE_MED = np.nan
    MAX_DATES, MIN_DATES = [], []

final_df = roistats_v3(final_int, flag=True, blank_nodata=True)
final_df.to_csv(SITS_SELECTED_CSV, index=False)
print("\nSaved:", SITS_SELECTED_CSV)
print(f"  VIBEdex MAX = {VIBE_MAX:.6f} on {MAX_DATES}")
print(f"  VIBEdex MIN = {VIBE_MIN:.6f} on {MIN_DATES}")
print(f"  VIBEdex median = {VIBE_MED:.6f}  ({int(_v.notna().sum())} of {len(final_df)} dates)")

# per-date files: same columns A..S, row = row in roistats_sits-selected, NODATA = -9999
_have = set(rs_int["date"])
n_pd = 0
for i, ds in enumerate(final_int["date"]):
    if ds in _have:
        roistats_v3(final_int.iloc[[i]], rows=[i + 1], flag=True) \
            .to_csv(roistats_local_path(ds), index=False)
        n_pd += 1
print(f"Per-date roistats rewritten (A..S, with VIBEdex): {n_pd} file(s) in {ROISTATS_DIR.name}/")

ROISTATS_SELECTED_SCHEMA = [(c, d) for c, _, d in ROISTATS_V3_SCHEMA + [VIBEDEX_FLAG_SPEC]]
if WRITE_AUDIT_FILES:
    vibe_all.to_csv(VIBE_COMP_CSV, index=False)
    key_rows = []
    for fname, schema in (
            (SITS_ALL_CSV.name, SITS_ALL_SCHEMA),
            (SITS_SELECTED_CSV.name, ROISTATS_SELECTED_SCHEMA),
            (f"{ROISTATS_DIR.name}/roistats_<YYYY-MM-DD>_{LATLON_TAG}.csv",
             ROISTATS_SELECTED_SCHEMA),
            (VIBE_COMP_CSV.name, VIBE_COMPONENT_SCHEMA)):
        for i, (c, desc) in enumerate(schema):
            key_rows.append(dict(file=fname, letter=col_letter(i), column=c, description=desc))
    pd.DataFrame(key_rows).to_csv(COLUMN_KEY_CSV, index=False)
    print(f"Audit files: {VIBE_COMP_CSV.name}, {COLUMN_KEY_CSV.name}  (in {AUDIT_DIR})")

# %%
# =============================================================================
# 6. X-Y PLOTS: ACQUISITION DATE vs VIBEdex / NDVI / NDBI / RAOQ / MESH patches
#    (ROI mean values; max, min, median marked)
# =============================================================================
_thr_txt = f"{threshold_used:g}" if threshold_used is not None else "n/a (SELECTED_DATES)"
PLOT_INFO = (f"approved dates {len(final_df)} | clear threshold {_thr_txt} | growing weeks "
             f"{GROWING_WEEKS_USED} (f = {F_VAL:.3f}) | cloud mask {CLOUD_MASK_VALUE} | "
             f"T {T:g}, T_mesh {TM:g}, T_ndbi {TB:g} | d limits: {lims['source']}")


def plot_date_series(df, col, label, ylabel, color, fmt, png):
    """Date vs one sits-selected column (template = the VIBEdex plot)."""
    pdf = pd.DataFrame({"date": df["date"].astype(str),
                        "val": pd.to_numeric(df[col], errors="coerce").astype(float)})
    pdf["dt"] = pd.to_datetime(pdf["date"])
    ok = pdf[pdf["val"].notna()]
    if ok.empty:
        print(f"No {col} values - {png.name} skipped.")
        return False
    vmax, vmin, vmed = float(ok["val"].max()), float(ok["val"].min()), float(ok["val"].median())
    plt.close("all")
    fig, ax = plt.subplots(figsize=PLOT_FIG_SIZE)
    ax.plot(ok["dt"], ok["val"], "-o", color=color, ms=4, lw=1.2, label=label, zorder=3)
    ax.axhline(vmed, color="grey", ls="--", lw=1, label=f"median = {fmt.format(vmed)}", zorder=2)
    r_max = ok[ok["val"] == vmax]
    r_min = ok[ok["val"] == vmin]
    ax.scatter(r_max["dt"], r_max["val"], marker="^", s=150, c="red", edgecolors="k",
               zorder=5, label=f"max = {fmt.format(vmax)} ({', '.join(r_max['date'])})")
    ax.scatter(r_min["dt"], r_min["val"], marker="v", s=150, c="royalblue", edgecolors="k",
               zorder=5, label=f"min = {fmt.format(vmin)} ({', '.join(r_min['date'])})")
    for _, rr in r_max.iterrows():
        ax.annotate(f"MAX {fmt.format(rr['val'])}\n{rr['date']}", (rr["dt"], rr["val"]),
                    xytext=(0, 12), textcoords="offset points", ha="center", va="bottom",
                    fontsize=8, color="red")
    for _, rr in r_min.iterrows():
        ax.annotate(f"MIN {fmt.format(rr['val'])}\n{rr['date']}", (rr["dt"], rr["val"]),
                    xytext=(0, -14), textcoords="offset points", ha="center", va="top",
                    fontsize=8, color="royalblue")
    ax.text(ok["dt"].max(), vmed, f"  median {fmt.format(vmed)}", va="bottom", ha="right",
            fontsize=8, color="grey")
    nan_rows = pdf[pdf["val"].isna()]
    if not nan_rows.empty:
        ax.scatter(nan_rows["dt"], [0.02] * len(nan_rows), marker="x", c="grey",
                   transform=ax.get_xaxis_transform(), zorder=4,
                   label=f"no {label} ({len(nan_rows)} date(s))")
    ax.margins(y=0.15)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.set_title(f"{ylabel} by acquisition date - {LATLON_LABEL} - {YEAR_TAG}")
    ax.set_xlabel("Acquisition date")
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.3)
    ax.legend(loc="best", fontsize=8)
    info = f"{len(ok)} of {len(pdf)} dates with a value ({col}) | {PLOT_INFO}"
    fig.text(0.5, 0.01, "\n".join(textwrap.wrap(info, 170)), ha="center", va="bottom",
             fontsize=8)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(png, dpi=PLOT_DPI)
    print("Saved:", png)
    try:
        plt.show()
    except Exception as exc:
        print("On-screen display skipped:", exc)
    plt.close(fig)
    return True


PLOT_FILES = []
for _col, _label, _ylabel, _color, _fmt in PLOT_SERIES:
    if _col not in final_df.columns:
        print(f"Column {_col} not in {SITS_SELECTED_CSV.name} - plot skipped.")
        continue
    _png = plot_png(_label)
    if plot_date_series(final_df, _col, _label, _ylabel, _color, _fmt, _png):
        PLOT_FILES.append(_png)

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
    blocks += [freq_dist_text(final_df[var], f"{V3_LETTER.get(var, '?')} {var}",
                              SITS_SELECTED_CSV.name, FREQ_N_CLASSES), "", ""]
FREQ_TXT.write_text("\n".join(blocks), encoding="utf-8")
print("Saved:", FREQ_TXT)

# %%
# =============================================================================
# 8. DONE: outputs in ONE Desktop folder 
# =============================================================================
print("\nAll outputs in:", OUTPUT_DIR)
for p in [SITS_ALL_CSV, SITS_SELECTED_CSV] + [plot_png(s[1]) for s in PLOT_SERIES] + [FREQ_TXT]:
    print(f"  {'OK ' if p.is_file() else '-- '} {p.name}")
print(f"  per-date roistats: {len(list(ROISTATS_DIR.glob(f'roistats_*_{LATLON_TAG}.csv')))} "
      f"file(s) in {ROISTATS_DIR.name}/")
if export_failed or export_unfinished or getinfo_failed or download_failed or missing_dates:
    print(f"NOTE: failed {len(export_failed) + len(getinfo_failed) + len(download_failed)}, "
          f"unfinished {len(export_unfinished)}, dates without roistats {len(missing_dates)} "
          "(re-run: completed dates are reused with SKIP_EXISTING = True).")
print("Done.")
