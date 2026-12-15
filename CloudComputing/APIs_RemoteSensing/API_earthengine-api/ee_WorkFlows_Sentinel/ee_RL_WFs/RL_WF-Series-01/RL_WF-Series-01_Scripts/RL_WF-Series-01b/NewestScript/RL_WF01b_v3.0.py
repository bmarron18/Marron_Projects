#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created:  31 Oct 2026
Modified: 12 Dec 2026
@author: bruce-vdb, claude

---------------------------------------------------------------------------
RL_WF01b_v3.0.py       <== short name
RL_WF01b_EXTRACT-ppstats_CALC-VIBEdex_BUILD-csvs+hstgrms+maps_v3.0
---------------------------------------------------------------------------
  Reads ONE output folder of RL_WF01a_v3.0.py:
      DATA_DIR = <DESKTOP_DIR>/eod_<date>_lat<LAT>_lon<LON>
  ONE run tag "<date>_lat<LAT>_lon<LON>" (RUN_TAG, or the newest roistats_*.csv in
  DATA_DIR) drives all parts, so Parts A, B and C always use the same date.

  Inputs (WF01a v3.0 names):
      ndvi_<tag>.tif, raoq_<tag>.tif, ndbi_<tag>.tif, mesh_<tag>.tif,
      ppbands+ppstats_<tag>.csv, roistats_<tag>.csv (v3.0 columns A..R)

  PART A  PER-PIXEL STATISTICS (one run per entry in PPSTAT_JOBS: NDVI, RAOQ, NDBI)
    Input: <product>_<tag>.tif; if missing (SOURCE = "auto"), the per-pixel data in
    ppbands+ppstats_<tag>.csv (column, or a normalized difference of two bands).
    Output folder <DATA_DIR>/<PPSTAT>  (NDVI, RAOQ, NDBI):
      <product>-tags_<tag>.txt       TIFF tags / GeoTIFF metadata (or CSV source info)
      <product>-hstgrm_<tag>.png     classified map + class-coloured histogram + stats
                                     box (same style as WF01a ndvi-hstgrm)
      <product>-class-map_<tag>.png  classified map (classes (a, b], as in WF01a)
      <product>-ppstat_<tag>.csv     x, y (pixel centres), <ppstat>-in-tif
    + value-based grid check (GeoTIFF sources): pixel-CSV value vs .tif value at
      the same x/y, incl. all +-1 pixel shifts

  PART B  MESH (mesh_<tag>.tif)        Output folder <DATA_DIR>/MESH:
      mesh-tags_<tag>.txt            TIFF tags / GeoTIFF metadata
      mesh-hstgrm_<tag>.png          patch-area map + patch-size histogram + stats box
                                     (WF01a ndvi-hstgrm style)
      mesh-map_<tag>.png             patch map (top MESH_TOP_K patches + "other")
      mesh-ppstat_<tag>.csv          x, y, patch_id, patch_area_m2
    + value-based grid check: pixel-CSV ndvi > T_mesh (roistats O) <-> patch_id > 0.
    -9999 in the MESH file = outside the ROI OR cloud / no data.

  PART C  VIBEdex (from roistats_<tag>.csv)   Output folder <DATA_DIR>/VIBEdex:
        VIBEdex = m * f^2 * (1/A)^exponent * d
          m = F (ndvi-px-ct_to_total-px-ct), f = growing weeks / 52,
          A = G (ndvi_unbsed-mean_roi); exponent [0.2,0.4) 2.0 | [0.4,0.6) 2.5 | [0.6,1.0] 3.0
          d = bilinear between D_CORNERS of MESH relative (P / C) and Rao's Q (M),
              both rescaled 0-1 between the D_LIMITS reference limits
      VIBEdex_<tag>.csv (date, Lat, Lon, VIBEdex), VIBEdex-components_<tag>.csv
      (audit trail), VIBEdex-column-key_<tag>.csv.
      The value is compared with roistats R (written by WF01a v3.0).
    The script PAUSES and asks for the growing weeks (1-52) unless GROWING_WEEKS is set.

v3.0 changes (vs v2.4)
  * GRAPHICS *-hstgrm figures in the style of the WF01a ndvi-hstgrm figure.
  * FOLDERS  MESH, NDBI, NDVI, RAOQ, VIBEdex (prefix "GeospatialDisplays+Data_"
             dropped; "VIBE-Index" -> "VIBEdex"); all files renamed
             (<product>-<kind>_<date>_lat<LAT>_lon<LON>.<ext>).
  * INPUTS   WF01a v3.0 names and the roistats v3.0 schema (A row .. R VIBEdex).
  * VIBEdex  shared v3.0 block (identical in WF01a, WF01b, WF02a); legacy d
             (d_legacy_split, D_CORNERS_V20, HIGH_LOW_SPLIT, high_low) and the JSON
             reference-limits file removed; in-code table D_LIMITS; the components
             column "VIBE-Index" is now "VIBEdex". CENTER_LON_LAT -> ROI_LON_LAT.

Cells are marked with "# %%" so they run individually in Spyder:
  run IMPORTS, PARAMETERS, SHARED BLOCK and all FUNCTION cells first, then RUN 0,
  then A/B/C.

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
     (this script needs numpy, pandas, matplotlib, tifffile, imagecodecs, pyproj)

  2. Set DATA_DIR (below) to the output folder created by RL_WF01a_v3.0.py
  [for example, DATA_DIR = "/home/bruce-vdb/Desktop/eod_2022-01-06_lat19.190335_lon-100.088829"]

  3. Paste the frozen d reference limits into D_LIMITS (same table in WF01a, WF01b, WF02a).

  4. Run:
      python3 RL_WF01b_v3.0.py   (or cell by cell in Spyder)

"""

# %%
#=================================================
# IMPORTS
#=================================================
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
import hashlib
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import tifffile
import imagecodecs  # noqa: F401  makes sure the LZW codec is available to tifffile
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm, LogNorm, to_hex
from matplotlib.patches import Patch, Circle, Rectangle
from pyproj import Transformer


# %%
#=================================================
# PARAMETERS (edit)
#=================================================

# ---- What to run -------------------------------------------------------------
RUN_PPSTATS = True      # PART A
RUN_MESH_VIBE = True    # PART B + C

# ---- SET THIS!!  ------------------------------------------------------------------
DATA_DIR = "/home/bruce-vdb/Desktop/eod_2022-01-06_lat19.190335_lon-100.088829"

# Run tag shared by ALL parts. None = tag of the newest roistats_*.csv in DATA_DIR.
RUN_TAG = None          # e.g. "2022-01-06_lat19.190335_lon-100.088829"

SITE_NAME = "LatLon"    # "LatLon" = ROI centre coordinates; or any text, e.g. "UMA"
LATLON_DECIMALS = 6     # 6 decimals keeps the exact ROI point (-100.088829, 19.190335)

#-------- Exact ROI centre [lon, lat] (same as ROI_LON_LAT in WF01a / WF02a) for rings,
#-------- labels, VIBEdex Lat/Lon. None = parsed from the run tag (lat<LAT>_lon<LON>).
ROI_LON_LAT = [-100.088829, 19.190335]
CENTER_X, CENTER_Y = None, None  # only used if no lon/lat is known (UTM easting / northing)

FALLBACK_EPSG = 32614
MAX_LEN = 500

RING_RADII = [100, 500, 1000, 2000]
RING_COLOR = "black"
RING_LW = 0.8
RING_LABELS = True

# ---- Value-based grid check (pixel CSV vs GeoTIFF at the same x/y) ------------
GRID_CHECK = True
GRID_CHECK_TOL = 1e-4        # |tif - csv| <= tol * max(1, |csv|)
GRID_CHECK_MIN_AGREE = 0.999 # share of CSV pixels that must agree at the nominal position

# ---- Graphics (SHARED with WF01a v3.0 ndvi-hstgrm) ---------------------------
FIG_SIZE = (20, 10)          # *-hstgrm figures
FIG_DPI = 250
FIG_WIDTH_RATIOS = [1.7, 1]
CLASS_MAP_FIG_SIZE = (9, 7)  # *-class-map / mesh-map figures
CLASS_MAP_DPI = 200
HIST_BINS = 60

# ---- PART A: per-pixel statistics ---------------------------------------------
# Input = <DATA_DIR or TIF_DIR>/<PRODUCT>_<tag>.tif, or (fallback) ppbands+ppstats_<tag>.csv.
# Keys: PPSTAT (= output folder), PRODUCT (= file prefix) (required); optional:
#   SOURCE        "auto" (tif, else pixel CSV) | "tif" | "csv"
#   CSV_COLUMN    pixel-CSV column to read (default = PRODUCT)
#   CSV_ND        (band1, band2): (b1 - b2)/(b1 + b2) when CSV_COLUMN is missing
#   OPTIONAL      True = skip this job (no preflight failure) if no input is found
#   THRESHOLD_COL roistats column drawn as a dashed threshold line on the histogram
#   ROI_COL       roistats column drawn as a dotted ROI-value line on the histogram
#   STATS_COLS    roistats columns listed in the stats box
#   TIF_DIR, MAP_TITLE_OVERRIDE, CLASS_TITLE_OVERRIDE
PPSTAT_JOBS = [
    dict(PPSTAT="NDVI", PRODUCT="ndvi", SOURCE="auto", CSV_COLUMN="ndvi",
         CSV_ND=("B8", "B4"), THRESHOLD_COL="ndvi_threshold",
         ROI_COL="ndvi_unbsed-mean_roi",
         STATS_COLS=["ndvi_threshold", "ndvi-px-ct_to_total-px-ct", "ndvi_unbsed-mean_roi"]),
    dict(PPSTAT="RAOQ", PRODUCT="raoq", SOURCE="auto", CSV_COLUMN="raoq",
         THRESHOLD_COL=None, ROI_COL="raoq_mean_roi",
         STATS_COLS=["raoq_spectral-input", "raoq_px-ct-window", "raoq_px-ct",
                     "raoq_mean_roi"]),
    dict(PPSTAT="NDBI", PRODUCT="ndbi", SOURCE="auto", CSV_COLUMN="ndbi",
         CSV_ND=("B11", "B8A"), OPTIONAL=True, THRESHOLD_COL="ndbi_threshold",
         ROI_COL="ndbi_unbsed-mean_roi",
         STATS_COLS=["ndbi_threshold", "ndbi_unbsed-mean_roi"]),
]

PIXELS_STEM = "ppbands+ppstats"  # WF01a pixel table (x, y = 10 m pixel centres, UTM m)
PIXEL_CSV_SCALE = 10            # metres, grid step of the pixel CSV (WF01a EXPORT_SCALE)
PIXEL_CSV_EPSG = None           # None = FALLBACK_EPSG (WF01a EXPORT_CRS)

# GeoTIFFs from WF01a <= V1.3 have no GDAL_NODATA tag; GEE wrote masked pixels as 0.
ZERO_IS_NODATA_WITHOUT_TAG = True

BAND = 0
SCALE = 1.0

# Class rule (all scripts): class i holds edges[i] < value <= edges[i+1]  -> (a, b]
CLASS_SCHEMES = {
    "NDVI": dict(          # identical to EDGES / LABELS / COLORS in WF01a
        mode="fixed",
        edges=[-1.0, 0.25, 0.4, 0.6, 0.8, 1.0],
        labels=[
            "<= 0.25  (bare / excluded)",
            "0.25 - 0.40  (sparse veg)",
            "0.40 - 0.60  (moderate veg)",
            "0.60 - 0.80  (dense veg)",
            "> 0.80  (very dense veg)",
        ],
        colors=["#d73027", "#fee08b", "#a6d96a", "#1a9641", "#00441b"],
    ),
    "NDBI": dict(          # 0.0 = NDBI_THRESHOLD in WF01a
        mode="fixed",
        edges=[-1.0, -0.2, 0.0, 0.1, 0.2, 0.3, 1.0],
        labels=[
            "<= -0.20  (dense veg / water)",
            "-0.20 - 0.00  (vegetated, non built-up)",
            "0.00 - 0.10  (low built-up / mixed)",
            "0.10 - 0.20  (moderate built-up / bare soil)",
            "0.20 - 0.30  (high built-up / bare soil)",
            "> 0.30  (very high built-up / bare rock)",
        ],
        colors=["#1a9641", "#a6d96a", "#ffffbf", "#fdae61", "#d7191c", "#67000d"],
    ),
}

DEFAULT_SCHEME = dict(     # e.g. RAOQ: quantile classes of this scene
    mode="quantile",
    n_classes=5,
    names=["very low", "low", "moderate", "high", "very high"],
    cmap="viridis",
)

# ---- PART B: MESH --------------------------------------------------------------
MESH_PPSTAT = "MESH"
MESH_PRODUCT = "mesh"
MESH_MAP_TITLE_OVERRIDE = None
MESH_CLASS_TITLE_OVERRIDE = None

BAND_ID_NAME = "patch_id"
BAND_AREA_NAME = "patch_area_m2"

MESH_TOP_K = 20        # mesh-map: k largest patches, the rest grouped as "other" (None = all)
MESH_SATURATION_WARN = 0.90   # warn if the largest patch covers > this share of A_total
MESH_HIST_BINS = 40           # log-spaced patch-area bins (mesh-hstgrm)

SCALEBAR_M = None

AREA_CMAP = "viridis"
PATCH_CMAP = "tab20"
NONPATCH_COLOR = "#d9c7a7"
OTHER_PATCH_COLOR = "#7f7f7f"       # all patches outside the top k
OUTSIDE_COLOR = "white"             # outside the ROI OR cloud / no data

# ---- PART C: VIBEdex -----------------------------------------------------------
GROWING_WEEKS = None
WEEKS_PER_YEAR = 52
VIBE_DIR_NAME = "VIBEdex"           # <DATA_DIR>/VIBEdex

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


# %%
#=================================================
# SHARED HELPERS (file names, run tag, georeferencing, drawing)
#=================================================
def banner(text):
    line = "=" * max(60, len(text) + 4)
    print(f"\n{line}\n  {text}\n{line}")


def data_dir():
    return Path(DATA_DIR).expanduser()


def make_out_dir(name):
    """<DATA_DIR>/<name>  (NDVI, RAOQ, NDBI, MESH, VIBEdex)."""
    out_dir = data_dir() / name.replace(" ", "-")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def out_name(product, kind, tag, ext):
    """e.g. ('ndvi', 'hstgrm', tag, 'png') -> 'ndvi-hstgrm_<tag>.png'."""
    return f"{product}-{kind}_{tag}.{ext}"


def roistats_path(tag):
    return data_dir() / f"roistats_{tag}.csv"


def pixels_csv_path(tag):
    return data_dir() / f"{PIXELS_STEM}_{tag}.csv"


def mesh_tif_path(tag):
    return data_dir() / f"{MESH_PRODUCT}_{tag}.tif"


def ppstat_tif_path(job, tag):
    """<TIF_DIR or DATA_DIR>/<PRODUCT>_<tag>.tif."""
    return Path(job.get("TIF_DIR") or DATA_DIR).expanduser() / f"{job['PRODUCT']}_{tag}.tif"


def resolve_run_tag():
    """RUN_TAG, else the tag of the newest roistats_*.csv in DATA_DIR."""
    dp = data_dir()
    if not dp.is_dir():
        raise FileNotFoundError(f"DATA_DIR is not a folder: {dp}")
    if RUN_TAG:
        return RUN_TAG
    cands = sorted(dp.glob("roistats_*.csv"))
    if not cands:
        raise FileNotFoundError(f"No roistats_*.csv in {dp}; set RUN_TAG (WF01a v3.0 folder?).")
    newest = max(cands, key=lambda p: p.stat().st_mtime)
    if len(cands) > 1:
        print(f"{len(cands)} roistats_*.csv files found; using the newest:")
        for p in cands:
            print("   ", "->" if p == newest else "  ", p.name)
    return newest.name[len("roistats_"):-len(".csv")]


def date_from_tag(tag):
    mt = re.match(r"^(\d{4}-\d{2}-\d{2})_", tag)
    return mt.group(1) if mt else tag


def lon_lat_from_tag(tag):
    mt = re.search(r"_lat(-?\d+(?:\.\d+)?)_lon(-?\d+(?:\.\d+)?)$", tag)
    return (float(mt.group(2)), float(mt.group(1))) if mt else None


def centre_lon_lat():
    """ROI_LON_LAT, else lon/lat parsed from the run tag, else None."""
    if ROI_LON_LAT is not None:
        return float(ROI_LON_LAT[0]), float(ROI_LON_LAT[1])
    return lon_lat_from_tag(TAG) if "TAG" in globals() else None


def fmt_value(v):
    """Formatted roistats value ('n/a' for NODATA / missing)."""
    if isinstance(v, str):
        return v
    f = _num(v)
    if not np.isfinite(f):
        return "n/a"
    return f"{f:,.0f}" if float(f).is_integer() else f"{f:.4f}"


def roistats_text(cols):
    """'E ndvi_threshold: 0.2500 | ...' from the v3.0 roistats row RS_V3."""
    if RS_V3 is None:
        return "roistats: n/a (no roistats file)"
    parts = [f"{V3_LETTER.get(c, '?')} {c}: {fmt_value(RS_V3[c])}"
             for c in cols if c in RS_V3.index]
    return "   |   ".join(parts) if parts else "roistats: n/a"


def read_gdal_nodata(page):
    """Float value of the GDAL_NODATA tag, or None when there is no tag."""
    t = page.tags.get("GDAL_NODATA")
    if t is None:
        return None
    try:
        return float(str(t.value).strip("\x00 "))
    except ValueError:
        return None


def write_tags(tif_path, txt_path):
    """TIFF tags / GeoTIFF metadata -> txt_path (stats exclude GDAL_NODATA)."""
    with tifffile.TiffFile(tif_path) as tif, open(txt_path, "w", encoding="utf-8") as f:
        title = f"TIFF FILE: {tif_path.name}"
        f.write("=" * len(title) + "\n")
        f.write(title + "\n")
        f.write(f"Path: {tif_path}\n")
        f.write(f"Pages: {len(tif.pages)}\n")
        f.write("=" * len(title) + "\n\n")

        for i, page in enumerate(tif.pages):
            nd = read_gdal_nodata(page)
            f.write(f"--- Page {i} ---\n")
            f.write(f"shape: {page.shape}, dtype: {page.dtype}, "
                    f"compression: {page.compression.name}\n")
            f.write(f"GDAL_NODATA: {nd if nd is not None else 'not set'}\n")
            data = page.asarray().astype("float64")
            if nd is not None:
                data[data == nd] = np.nan
            if np.isfinite(data).any():
                f.write(f"min: {np.nanmin(data)}, max: {np.nanmax(data)}, "
                        f"mean: {np.nanmean(data):.4f}  (nodata excluded)\n")
            for tag in page.tags.values():
                value = str(tag.value)
                if len(value) > MAX_LEN:
                    value = value[:MAX_LEN] + " ... [truncated]"
                f.write(f"{tag.name}: {value}\n")
            f.write("\n")

        if tif.is_geotiff:
            f.write("--- GeoTIFF metadata ---\n")
            for k, v in tif.geotiff_metadata.items():
                f.write(f"{k}: {v}\n")

    print(f"Saved tags to {txt_path}")
    return txt_path


def georef(meta, shape):
    """
    Upper-left CORNER (x0, y0) of pixel (0, 0) and imshow extent.
    Honours the tiepoint raster position (I, J) and RasterPixelIsPoint, so
    x0 + (col + 0.5) * sx is always the pixel CENTRE (same as WF01a).
    """
    sx, sy = meta["ModelPixelScale"][:2]
    tp = meta["ModelTiepoint"]
    i_r, j_r, x_t, y_t = tp[0], tp[1], tp[3], tp[4]
    x0 = x_t - i_r * sx
    y0 = y_t + j_r * sy
    rt = meta.get("GTRasterTypeGeoKey")
    try:
        is_point = int(getattr(rt, "value", rt)) == 2
    except (TypeError, ValueError):
        is_point = "point" in str(rt).lower()
    if is_point:                      # tiepoint refers to the pixel centre
        x0 -= sx / 2
        y0 += sy / 2
    nrows, ncols = shape
    extent = [x0, x0 + ncols * sx, y0 - nrows * sy, y0]
    return SimpleNamespace(sx=sx, sy=sy, x0=x0, y0=y0,
                           nrows=nrows, ncols=ncols, extent=extent)


def resolve_epsg(meta):
    epsg = meta.get("ProjectedCSTypeGeoKey") or FALLBACK_EPSG
    try:
        epsg = int(getattr(epsg, "value", epsg))
    except (TypeError, ValueError):
        epsg = FALLBACK_EPSG
    return epsg


def make_transformers(epsg):
    to_wgs84 = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
    to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    return to_wgs84, to_utm


def roi_centre(extent, to_wgs84, to_utm):
    """ROI_LON_LAT / run-tag lon,lat (exact), else CENTER_X/Y, else raster centre."""
    ll = centre_lon_lat()
    if ll is not None:
        cx, cy = to_utm.transform(*ll)
        return cx, cy, ll[0], ll[1]
    cx = CENTER_X if CENTER_X is not None else (extent[0] + extent[1]) / 2
    cy = CENTER_Y if CENTER_Y is not None else (extent[2] + extent[3]) / 2
    center_lon, center_lat = to_wgs84.transform(cx, cy)
    return cx, cy, center_lon, center_lat


def site_label(center_lat, center_lon):
    d = LATLON_DECIMALS
    if SITE_NAME == "LatLon":
        return f"lat {center_lat:.{d}f}, lon {center_lon:.{d}f}"
    return SITE_NAME


def draw_rings(axis, cx, cy):
    """Rings only if the centre is inside the axes; labels clipped."""
    xlim, ylim = axis.get_xlim(), axis.get_ylim()
    if not (min(xlim) <= cx <= max(xlim) and min(ylim) <= cy <= max(ylim)):
        print("  WARNING: ring centre is outside the map extent - rings not drawn "
              "(check ROI_LON_LAT / CENTER_X / CENTER_Y).")
        return
    for r in RING_RADII:
        axis.add_patch(Circle((cx, cy), r, fill=False, edgecolor=RING_COLOR,
                              linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5))
        if RING_LABELS:
            dd = r / np.sqrt(2)
            axis.text(cx + dd, cy + dd, f"{r} m", fontsize=7, ha="left", va="bottom",
                      zorder=6, clip_on=True,
                      bbox=dict(facecolor="white", alpha=0.7, edgecolor="none", pad=1))
    axis.set_xlim(xlim)
    axis.set_ylim(ylim)


def _nice_length(width_m):
    target = width_m / 5
    p = 10 ** np.floor(np.log10(target))
    return max(s * p for s in (1, 2, 5) if s * p <= target)


def draw_scalebar(axis, length_m=None):
    xmin, xmax = axis.get_xlim()
    ymin, ymax = axis.get_ylim()
    w, h = xmax - xmin, ymax - ymin
    L = length_m or _nice_length(w)
    bx, by, bh = xmin + 0.05 * w, ymin + 0.05 * h, 0.012 * h
    axis.add_patch(Rectangle((bx - 0.015 * w, by - 0.02 * h), L + 0.03 * w, 0.085 * h,
                             facecolor="white", alpha=0.8, edgecolor="none", zorder=7))
    half = L / 2
    axis.add_patch(Rectangle((bx, by), half, bh, facecolor="black",
                             edgecolor="black", lw=0.6, zorder=8))
    axis.add_patch(Rectangle((bx + half, by), half, bh, facecolor="white",
                             edgecolor="black", lw=0.6, zorder=8))
    lab = f"{L / 1000:g} km" if L >= 1000 else f"{L:g} m"
    axis.text(bx, by + bh * 1.6, "0", fontsize=7, ha="center", va="bottom", zorder=9)
    axis.text(bx + L, by + bh * 1.6, lab, fontsize=7, ha="center", va="bottom", zorder=9)


def stats_box(fig, text):
    """Bottom stats box (WF01a ndvi-hstgrm style)."""
    fig.tight_layout(rect=(0, 0.10, 1, 1))
    fig.text(0.5, 0.02, text, ha="center", va="bottom", fontsize=9,
             bbox=dict(facecolor="white", edgecolor="grey", pad=6))


def show_and_close(fig):
    try:
        plt.show()
    except Exception as exc:
        print("On-screen display skipped:", exc)
    plt.close(fig)


def grid_value_check(x, y, ref, grid, x0, y0, sx, sy, tol=1e-4, min_agree=0.999,
                     max_shift=1):
    """
    Value-based alignment of pixel-CSV values `ref` (NaN = empty) with a raster
    `grid` (NaN = nodata). x, y = pixel-CSV pixel centres; (x0, y0) = upper-left
    corner of the raster. A CSV pixel 'agrees' if both values are equal within
    tol, or both are empty. The agreement is computed at the nominal position
    and at every whole-pixel shift up to max_shift (same function as WF01a).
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
        n_csv_only=int((fin_r & ~fin_g).sum()),
        n_tif_only=int((~fin_r & fin_g).sum()),
        n_outside=int((~inside).sum()),
        n_tif_valid=int(np.isfinite(grid).sum()),
        n_tif_not_in_csv=int((np.isfinite(grid) & ~hit).sum()),
    )
    res.passed = bool(np.isfinite(sub) and sub < 0.01 and res.agree >= min_agree
                      and best == (0, 0))
    return res


def report_grid_check(name, res, csv_name):
    print(f"Grid check [{name}] vs {csv_name}: sub-pixel offset {res.sub_px:.3f} px | "
          f"agreement {res.agree * 100:.3f} % of {res.n:,} CSV pixels | best shift "
          f"(row, col) {res.best_shift} ({res.best_agree * 100:.3f} %) | CSV value / tif "
          f"nodata {res.n_csv_only:,} | tif value / CSV empty {res.n_tif_only:,} | tif "
          f"pixels not in CSV {res.n_tif_not_in_csv:,} of {res.n_tif_valid:,}")
    if res.passed:
        print("  -> OK: same pixel centres AND same values at the same x/y.")
    else:
        print("  -> WARNING: offset or value mismatch; do NOT join on x/y before it is "
              "understood.")


def ppstat_source(job, tag):
    """
    Input for a PART A job:
      SimpleNamespace(kind="tif", path=<.tif>, how=None), or
      SimpleNamespace(kind="csv", path=<pixels.csv>, how=("column", col) | ("nd", (b1, b2))),
      or None when nothing usable is found.
    """
    mode = str(job.get("SOURCE", "auto")).lower()
    if mode not in ("auto", "tif", "csv"):
        raise ValueError(f"[{job['PPSTAT']}] SOURCE must be auto, tif or csv, got {mode}")
    tif = ppstat_tif_path(job, tag)
    if mode in ("auto", "tif") and tif.is_file():
        return SimpleNamespace(kind="tif", path=tif, how=None)
    csv = pixels_csv_path(tag)
    if mode in ("auto", "csv") and csv.is_file():
        header = set(pd.read_csv(csv, nrows=0).columns)
        if not {"x", "y"} <= header:
            return None
        col = job.get("CSV_COLUMN", job["PRODUCT"])
        if col in header:
            return SimpleNamespace(kind="csv", path=csv, how=("column", col))
        nd = job.get("CSV_ND")
        if nd and set(nd) <= header:
            return SimpleNamespace(kind="csv", path=csv, how=("nd", tuple(nd)))
    return None


def describe_source(src):
    if src.kind == "tif":
        return f"GeoTIFF {src.path.name}"
    how, what = src.how
    if how == "column":
        return f"pixel CSV {src.path.name}, column '{what}'"
    return f"pixel CSV {src.path.name}, ({what[0]} - {what[1]}) / ({what[0]} + {what[1]})"


def preflight(tag):
    """Check all inputs for this run tag BEFORE any processing."""
    problems = []
    if RUN_PPSTATS:
        for job in PPSTAT_JOBS:
            src = ppstat_source(job, tag)
            if src is not None:
                print(f"  [{job['PPSTAT']}] input: {describe_source(src)}")
                continue
            msg = (f"[{job['PPSTAT']}] no input: {ppstat_tif_path(job, tag).name} not found "
                   f"and {pixels_csv_path(tag).name} has no usable column "
                   f"({job.get('CSV_COLUMN', job['PRODUCT'])}"
                   f"{' or ' + '/'.join(job['CSV_ND']) if job.get('CSV_ND') else ''})")
            if job.get("OPTIONAL"):
                print(f"  NOTE: {msg} -> job skipped (OPTIONAL).")
            else:
                problems.append(msg)
    if RUN_MESH_VIBE:
        for p in (mesh_tif_path(tag), roistats_path(tag)):
            if not p.is_file():
                problems.append(f"missing {p.name} in {data_dir()}")
        if GROWING_WEEKS is not None and not 1 <= int(GROWING_WEEKS) <= WEEKS_PER_YEAR:
            problems.append(f"GROWING_WEEKS must be 1-{WEEKS_PER_YEAR}, got {GROWING_WEEKS}")
    if problems:
        raise FileNotFoundError("Preflight check failed:\n  - " + "\n  - ".join(problems))
    print(f"Preflight check OK: all required input files found for {tag}.")


def load_roistats(tag):
    """roistats_<tag>.csv -> (v3.0 table, internal table); letters checked vs A..R."""
    p = roistats_path(tag)
    df = pd.read_csv(p)
    cols = list(df.columns)
    if cols[:len(ROISTATS_V3_COLUMNS)] == ROISTATS_V3_COLUMNS:
        print(f"{p.name}: columns match the v3.0 letters A-{col_letter(len(ROISTATS_V3_COLUMNS) - 1)}.")
    else:
        miss = [c for c in ROISTATS_V3_COLUMNS if c not in cols]
        print(f"NOTE: {p.name} does not follow the v3.0 schema (missing {miss}); columns "
              "are read by NAME (older WF01a version?).")
    rs_int = roistats_internal(df)
    need = ["date", "ndvi_ratio", "ndvi_unbiased", "raoq_roi", "mesh_relative"]
    missing = [c for c in need if c not in rs_int.columns]
    if missing:
        print(f"WARNING: {p.name} lacks the VIBEdex inputs {missing}.")
    return df, rs_int


# %%
#=================================================
# PART A FUNCTIONS: PER-PIXEL STATISTIC (NDVI, RAOQ, NDBI, ...)
#=================================================
def load_ppstat_raster(tif_path):
    """Read the band, mask GDAL_NODATA / non-finite values, apply SCALE."""
    with tifffile.TiffFile(tif_path) as tif:
        data = tif.asarray().astype("float64")
        meta = tif.geotiff_metadata
        nodata = read_gdal_nodata(tif.pages[0])

    if nodata is None and ZERO_IS_NODATA_WITHOUT_TAG:
        print("  NOTE: no GDAL_NODATA tag (WF01a <= V1.3 export) -> 0 treated as nodata.")
        nodata = 0.0
    print(f"raw shape: {data.shape}, nodata: {nodata}")
    data = np.squeeze(data)
    if data.ndim == 3:
        data = data[BAND]
    if nodata is not None:
        data[data == nodata] = np.nan
    data[~np.isfinite(data)] = np.nan
    return np.ma.masked_invalid(data / SCALE), meta


def load_ppstat_from_pixels_csv(src):
    """
    Rebuild a raster from the WF01a pixel CSV (x, y = 10 m pixel centres, UTM m).
    Returns (masked array, geo, meta, description).
    """
    how, what = src.how
    usecols = ["x", "y"] + ([what] if how == "column" else list(what))
    df = pd.read_csv(src.path, usecols=usecols)
    if df.empty:
        raise ValueError(f"{src.path.name} has no rows.")
    if how == "column":
        vals = df[what].to_numpy(float)
        desc = f"column '{what}' of {src.path.name}"
    else:
        a = df[what[0]].to_numpy(float)
        b = df[what[1]].to_numpy(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            vals = (a - b) / (a + b)
        desc = (f"({what[0]} - {what[1]}) / ({what[0]} + {what[1]}) computed from the "
                f"band columns of {src.path.name}")
    print(f"source: {desc}  ({len(df):,} rows)")

    x = df["x"].to_numpy(float)
    y = df["y"].to_numpy(float)
    S = float(PIXEL_CSV_SCALE)
    off = float(np.median(np.mod(x[:5000], S)))
    if abs(off - S / 2) > 0.01 * S:
        print(f"  WARNING: pixel CSV x mod {S:g} = {off:.2f} m (expected {S / 2:g} m for "
              "pixel centres); the map may be shifted by half a pixel.")

    col = np.rint((x - x.min()) / S).astype(int)
    row = np.rint((y.max() - y) / S).astype(int)
    nrows, ncols = int(row.max()) + 1, int(col.max()) + 1
    n_dup = len(x) - np.unique(row * ncols + col).size
    if n_dup:
        print(f"  WARNING: {n_dup:,} pixel(s) share a grid cell (grid step mismatch?).")
    grid = np.full((nrows, ncols), np.nan)
    grid[row, col] = vals
    grid[~np.isfinite(grid)] = np.nan

    x0 = x.min() - S / 2
    y0 = y.max() + S / 2
    geo = SimpleNamespace(sx=S, sy=S, x0=x0, y0=y0, nrows=nrows, ncols=ncols,
                          extent=[x0, x0 + ncols * S, y0 - nrows * S, y0])
    meta = {"ProjectedCSTypeGeoKey": PIXEL_CSV_EPSG or FALLBACK_EPSG}
    print(f"grid from CSV: {nrows} rows x {ncols} cols, step {S:g} m")
    return np.ma.masked_invalid(grid / SCALE), geo, meta, desc


def write_csv_source_info(c):
    """<product>-tags_<tag>.txt for a ppstat rebuilt from the pixel CSV (no TIFF tags)."""
    vals = c.data.compressed()
    g = c.geo
    lines = [
        f"SOURCE: {c.source_path.name}   (no {c.product}_{TAG}.tif found; rebuilt from the "
        "pixel CSV)",
        f"Path: {c.source_path}",
        f"Value: {c.source_desc}",
        f"CRS: EPSG:{c.epsg}",
        f"Grid: {g.nrows} rows x {g.ncols} cols, pixel size {g.sx:g} x {g.sy:g} m",
        f"Upper-left corner: x0 = {g.x0:.3f}, y0 = {g.y0:.3f}",
        f"Extent (xmin, xmax, ymin, ymax): {g.extent}",
        f"Valid pixels: {vals.size:,} of {c.data.size:,}",
    ]
    if vals.size:
        lines.append(f"min: {vals.min()}, max: {vals.max()}, mean: {vals.mean():.4f}")
    c.tags_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved source info to {c.tags_txt}")
    return c.tags_txt


def build_class_scheme(ppstat, data):
    """Fixed breaks from CLASS_SCHEMES, or quantile classes of this scene. Rule (a, b]."""
    key = next((k for k in CLASS_SCHEMES if k.lower() == ppstat.lower()), None)
    scheme = CLASS_SCHEMES[key] if key else DEFAULT_SCHEME

    if scheme["mode"] == "fixed":
        edges = list(scheme["edges"])
        labels = list(scheme["labels"])
        colors = list(scheme["colors"])
    else:
        vals = data.compressed()
        e = np.unique(np.quantile(vals, np.linspace(0, 1, scheme["n_classes"] + 1)))
        if e.size < 3:
            raise ValueError(f"{ppstat}: too few distinct values for quantile classes.")
        e[0] -= 1e-9
        e[-1] += 1e-9
        edges = [float(x) for x in e]
        n = len(edges) - 1
        names = scheme.get("names") or []
        if len(names) != n:
            names = [f"Q{i + 1}" for i in range(n)]
        labels = [f"{edges[i]:.3f} - {edges[i + 1]:.3f}  ({names[i]})" for i in range(n)]
        colors = [to_hex(c) for c in plt.get_cmap(scheme["cmap"])(np.linspace(0.05, 0.95, n))]

    assert len(labels) == len(colors) == len(edges) - 1, "EDGES / LABELS / COLORS mismatch."
    print(f"Class scheme for {ppstat}: {scheme['mode']}, classes (a, b]"
          f"{'' if key else ' (default scheme: no CLASS_SCHEMES entry)'}, {len(colors)} classes")
    return SimpleNamespace(edges=edges, labels=labels, colors=colors, mode=scheme["mode"])


def classify(values, edges):
    """Class index with the (a, b] rule used in all scripts."""
    return np.digitize(values, edges[1:-1], right=True)


def build_ppstat_context(job, src, tag, out_dir, date_txt):
    ppstat, product = job["PPSTAT"], job["PRODUCT"]
    if src.kind == "tif":
        data, meta = load_ppstat_raster(src.path)
        geo = georef(meta, data.shape)
        desc = f"GeoTIFF {src.path.name}"
    else:
        data, geo, meta, desc = load_ppstat_from_pixels_csv(src)
    if data.count() == 0:
        raise ValueError(f"{ppstat}: no valid pixels in {desc}.")
    cs = build_class_scheme(ppstat, data)

    epsg = resolve_epsg(meta)
    print(f"CRS: EPSG:{epsg}")
    to_wgs84, to_utm = make_transformers(epsg)
    cx, cy, center_lon, center_lat = roi_centre(geo.extent, to_wgs84, to_utm)
    print(f"ring centre: E {cx:.1f}, N {cy:.1f}  |  lat/lon {center_lat:.{LATLON_DECIMALS}f}, "
          f"{center_lon:.{LATLON_DECIMALS}f}")

    site = site_label(center_lat, center_lon)
    thr = (_num(RS_V3.get(job["THRESHOLD_COL"]))
           if RS_V3 is not None and job.get("THRESHOLD_COL") else np.nan)
    roi_v = (_num(RS_V3.get(job["ROI_COL"]))
             if RS_V3 is not None and job.get("ROI_COL") else np.nan)

    return SimpleNamespace(
        ppstat=ppstat, product=product, source_kind=src.kind, source_path=src.path,
        source_desc=desc, epsg=epsg, out_dir=out_dir,
        data=data, geo=geo, cs=cs, cx=cx, cy=cy,
        center_lat=center_lat, center_lon=center_lon, site=site, date=date_txt,
        threshold=thr if np.isfinite(thr) else None,
        threshold_col=job.get("THRESHOLD_COL"),
        roi_value=roi_v if np.isfinite(roi_v) else None, roi_col=job.get("ROI_COL"),
        stats_cols=job.get("STATS_COLS", []),
        map_title=(job.get("MAP_TITLE_OVERRIDE")
                   or f"{ppstat} classes - {site} {date_txt} (Sentinel-2, 10 m)"),
        class_title=(job.get("CLASS_TITLE_OVERRIDE")
                     or f"{ppstat} classes - {site} {date_txt}"),
        tags_txt=out_dir / out_name(product, "tags", tag, "txt"),
        hstgrm_png=out_dir / out_name(product, "hstgrm", tag, "png"),
        class_png=out_dir / out_name(product, "class-map", tag, "png"),
        csv_path=out_dir / out_name(product, "ppstat", tag, "csv"),
        grid_check=None,
    )


def _class_image(c):
    mask = np.ma.getmaskarray(c.data)
    cls = np.ma.masked_array(classify(np.ma.filled(c.data, -9.0), c.cs.edges), mask=mask)
    n_cls = len(c.cs.colors)
    return cls, BoundaryNorm(np.arange(-0.5, n_cls + 0.5), n_cls)


def plot_ppstat_hstgrm(c):
    """WF01a ndvi-hstgrm style: classified map (+ rings) | class-coloured histogram
    (+ threshold / ROI-value lines, class legend) | stats box at the bottom."""
    cls, norm = _class_image(c)
    cmap_cls = ListedColormap(c.cs.colors)
    cmap_cls.set_bad("lightgrey")

    plt.close("all")
    fig, ax = plt.subplots(1, 2, figsize=FIG_SIZE,
                           gridspec_kw={"width_ratios": FIG_WIDTH_RATIOS})

    ax[0].imshow(cls, cmap=cmap_cls, norm=norm, extent=c.geo.extent,
                 interpolation="nearest", origin="upper")
    draw_rings(ax[0], c.cx, c.cy)
    ax[0].ticklabel_format(style="plain", useOffset=False)
    ax[0].set_title(c.map_title)
    ax[0].set_xlabel(f"Easting (m, EPSG:{c.epsg})")
    ax[0].set_ylabel(f"Northing (m, EPSG:{c.epsg})")

    vals = c.data.compressed()
    _, bin_edges, bars = ax[1].hist(vals, bins=HIST_BINS, edgecolor="k", linewidth=0.4)
    centres = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    for k, b in zip(classify(centres, c.cs.edges), bars):
        b.set_facecolor(c.cs.colors[k])
    ytop = ax[1].get_ylim()[1]
    if c.threshold is not None:
        ax[1].axvline(c.threshold, color="k", linestyle="--", linewidth=1)
        ax[1].text(c.threshold, ytop * 0.97,
                   f"  threshold {c.threshold:g} ({V3_LETTER.get(c.threshold_col, '?')})",
                   fontsize=8, va="top")
    if c.roi_value is not None:
        ax[1].axvline(c.roi_value, color="blue", linestyle=":", linewidth=1.3)
        ax[1].text(c.roi_value, ytop * 0.90,
                   f"  ROI {c.roi_value:.3f} ({V3_LETTER.get(c.roi_col, '?')})",
                   fontsize=8, va="top", color="blue")
    ax[1].set_title(f"{c.ppstat} distribution")
    ax[1].set_xlabel(c.ppstat)
    ax[1].set_ylabel("Pixel count")
    ax[1].legend(
        handles=[Patch(facecolor=col, edgecolor="k", label=lab)
                 for col, lab in zip(c.cs.colors, c.cs.labels)],
        loc="best", title=f"{c.ppstat} class", fontsize=8, title_fontsize=9,
    )

    cls_v = classify(vals, c.cs.edges)
    shares = "   ".join(f"{(cls_v == i).mean() * 100:.1f} %" for i in range(len(c.cs.labels)))
    stats_txt = (
        f"Valid pixels: {vals.size:,}   |   min {vals.min():.3f}   |   max {vals.max():.3f}   |   "
        f"mean {vals.mean():.3f}   |   median {np.median(vals):.3f}   |   SD {vals.std():.3f}   |   "
        f"class shares: {shares}   |   source: {c.source_desc}\n"
        f"roistats: {roistats_text(c.stats_cols)}"
    )
    stats_box(fig, stats_txt)
    fig.savefig(c.hstgrm_png, dpi=FIG_DPI)
    print("Saved:", c.hstgrm_png)
    show_and_close(fig)


def plot_ppstat_classes(c):
    """Classified map, (a, b] rule (identical to WF01a)."""
    cls, norm = _class_image(c)
    cmap_cls = ListedColormap(c.cs.colors)
    cmap_cls.set_bad("white")

    fig2, ax2 = plt.subplots(figsize=CLASS_MAP_FIG_SIZE)
    ax2.imshow(cls, cmap=cmap_cls, norm=norm, extent=c.geo.extent, interpolation="nearest")
    draw_rings(ax2, c.cx, c.cy)
    ax2.ticklabel_format(style="plain", useOffset=False)
    ax2.set_title(c.class_title)
    ax2.set_xlabel(f"Easting (m, EPSG:{c.epsg})")
    ax2.set_ylabel(f"Northing (m, EPSG:{c.epsg})")
    ax2.legend(
        handles=[Patch(facecolor=col, edgecolor="k", label=lab)
                 for col, lab in zip(c.cs.colors, c.cs.labels)],
        loc="center left", bbox_to_anchor=(1.01, 0.5), title=f"{c.ppstat} class",
    )

    fig2.tight_layout()
    fig2.savefig(c.class_png, dpi=CLASS_MAP_DPI, bbox_inches="tight")
    print("Saved:", c.class_png)
    show_and_close(fig2)


def print_ppstat_summary(c):
    vals = c.data.compressed()
    print(f"{c.ppstat}: valid pixels: {vals.size:,} of {c.data.size:,}")
    print(f"min {vals.min():.3f} | max {vals.max():.3f} | "
          f"mean {vals.mean():.3f} | median {np.median(vals):.3f} | std {vals.std():.3f}")
    cls = classify(vals, c.cs.edges)
    for i, lab in enumerate(c.cs.labels):
        print(f"{lab}: {(cls == i).mean() * 100:.1f}%")


def export_ppstat_csv(c):
    """x, y (pixel CENTRES), <ppstat>-in-tif table (valid pixels only)."""
    value_col = f"{c.ppstat.lower().replace(' ', '-')}-in-tif"
    g = c.geo
    cols, rows = np.meshgrid(np.arange(g.ncols), np.arange(g.nrows))
    df = pd.DataFrame({
        "x": (g.x0 + (cols + 0.5) * g.sx).ravel(),
        "y": (g.y0 - (rows + 0.5) * g.sy).ravel(),
        value_col: np.ma.filled(c.data, np.nan).ravel(),
    }).dropna()

    print(df.head())
    print(f"rows: {len(df):,}")
    df.to_csv(c.csv_path, index=False)
    print(f"Saved table to {c.csv_path}")
    return c.csv_path


def check_alignment_ppstat(job, tag, c):
    """
    Value-based grid check of a GeoTIFF-sourced ppstat: the pixel-CSV value
    (CSV_COLUMN, or CSV_ND computed from two band columns) must equal the
    GeoTIFF value at the same x/y. Detects half-pixel AND whole-pixel shifts.
    """
    p = pixels_csv_path(tag)
    if not p.is_file():
        print(f"Grid check skipped: {p.name} not found.")
        return None
    header = set(pd.read_csv(p, nrows=0).columns)
    col = job.get("CSV_COLUMN", job["PRODUCT"])
    nd = job.get("CSV_ND")
    if not {"x", "y"} <= header:
        print(f"Grid check skipped: {p.name} has no x/y.")
        return None
    if col in header:
        df = pd.read_csv(p, usecols=["x", "y", col])
        ref = df[col].to_numpy(float)
        what = f"column '{col}'"
    elif nd and set(nd) <= header:
        df = pd.read_csv(p, usecols=["x", "y", *nd])
        a, b = df[nd[0]].to_numpy(float), df[nd[1]].to_numpy(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            ref = (a - b) / (a + b)
        ref[~np.isfinite(ref)] = np.nan
        what = f"({nd[0]} - {nd[1]}) / ({nd[0]} + {nd[1]})"
    else:
        print(f"Grid check skipped: {p.name} has no {col} column.")
        return None
    g = c.geo
    grid = np.ma.filled(c.data.astype(float), np.nan)
    res = grid_value_check(df["x"].to_numpy(float), df["y"].to_numpy(float), ref, grid,
                           g.x0, g.y0, g.sx, g.sy, tol=GRID_CHECK_TOL,
                           min_agree=GRID_CHECK_MIN_AGREE)
    report_grid_check(f"{c.ppstat}: {c.source_path.name} vs {what}", res, p.name)
    return res


def run_ppstat_job(job, tag, date_txt, src=None):
    banner(f"PART A  |  {job['PPSTAT']}  |  {tag}")
    src = src or ppstat_source(job, tag)
    if src is None:
        raise FileNotFoundError(f"[{job['PPSTAT']}] no .tif and no usable pixel-CSV column.")
    print("input:", describe_source(src))
    out_dir = make_out_dir(job["PPSTAT"])
    c = build_ppstat_context(job, src, tag, out_dir, date_txt)
    if src.kind == "tif":
        write_tags(src.path, c.tags_txt)
    else:
        write_csv_source_info(c)
    if GRID_CHECK and src.kind == "tif":
        c.grid_check = check_alignment_ppstat(job, tag, c)
    plot_ppstat_hstgrm(c)
    plot_ppstat_classes(c)
    print_ppstat_summary(c)
    export_ppstat_csv(c)
    print("All outputs in:", c.out_dir)
    return c


# %%
#=================================================
# PART B FUNCTIONS: MESH
#=================================================
def load_mesh_bands(tif_path):
    """patch_id and patch_area_m2 (bands-first); only a REAL GDAL_NODATA is masked."""
    with tifffile.TiffFile(tif_path) as tif:
        page = tif.pages[0]
        raw = tif.asarray().astype("float64")
        meta = tif.geotiff_metadata
        spp = page.samplesperpixel
        contig = page.planarconfig == tifffile.PLANARCONFIG.CONTIG
        nodata = read_gdal_nodata(page)
        t = page.tags.get("GDAL_METADATA")
        gdal_meta = t.value if t is not None else None

    print(f"raw shape: {raw.shape}, GDAL_NODATA: {nodata}")
    raw = np.squeeze(raw)
    if raw.ndim != 3:
        raise ValueError(f"Expected a 2-band MESH GeoTIFF, got shape {raw.shape}")
    bands = np.moveaxis(raw, -1, 0) if (contig and raw.shape[-1] == spp) else raw

    band_names = {}
    if gdal_meta is not None:
        try:
            for item in ET.fromstring(gdal_meta).iter("Item"):
                if item.get("role") == "description" and item.get("sample") is not None:
                    band_names[(item.text or "").strip()] = int(item.get("sample"))
        except ET.ParseError:
            pass
    i_id = band_names.get(BAND_ID_NAME, 0)
    i_area = band_names.get(BAND_AREA_NAME, 1)
    print(f"bands: {BAND_ID_NAME} = {i_id}, {BAND_AREA_NAME} = {i_area}")

    patch_id = bands[i_id].copy()
    patch_area = bands[i_area].copy()
    if nodata is not None:
        patch_id[patch_id == nodata] = np.nan
        patch_area[patch_area == nodata] = np.nan
    else:
        print("  NOTE: no GDAL_NODATA tag: corners outside the ROI cannot be told apart "
              "from 'not in a patch'.")
    return patch_id, patch_area, meta


def build_mesh_context(tif_path, tag, out_dir, rs_int, date_txt):
    """Patch areas via np.unique (O(N log N)), top-k ranking, georef, roistats values."""
    patch_id, patch_area, meta = load_mesh_bands(tif_path)

    # outside = outside the ROI OR cloud / no data (-9999)
    outside = ~np.isfinite(patch_id) | ~np.isfinite(patch_area)
    patch_id[outside] = np.nan
    patch_area[outside] = np.nan
    inpatch = np.isfinite(patch_id) & (patch_id > 0)

    geo = georef(meta, patch_id.shape)
    pid_in = patch_id[inpatch].astype(np.int64)
    if pid_in.size:
        # band 2 is constant within a patch -> one lookup per patch is enough
        ids, first, counts = np.unique(pid_in, return_index=True, return_counts=True)
        patch_area_m2 = patch_area[inpatch][first]
        ratio = counts * geo.sx * geo.sy / patch_area_m2
        print(f"pixel-count area / band-2 area: median {np.median(ratio):.4f} "
              f"(1 = identical; small deviations from pixelArea / rasterisation)")
    else:
        ids, counts = np.array([], dtype=np.int64), np.array([], dtype=np.int64)
        patch_area_m2 = np.array([], dtype=float)
    n_patches = ids.size
    order = np.argsort(-patch_area_m2, kind="stable")          # largest first
    k_show = n_patches if MESH_TOP_K is None else min(int(MESH_TOP_K), n_patches)

    # class image: 0 = not in a patch, 1..k = top-k patch rank, k+1 = other patches
    cls_img = np.full(patch_id.shape, np.nan)
    cls_img[~outside] = 0
    if n_patches:
        rank_of = np.empty(n_patches, dtype=np.int64)
        rank_of[order] = np.arange(1, n_patches + 1)
        r = rank_of[np.searchsorted(ids, pid_in)]
        r[r > k_show] = k_show + 1
        cls_img[inpatch] = r

    area_ha = np.ma.masked_where(~inpatch, patch_area / 1e4)

    epsg = resolve_epsg(meta)
    print(f"CRS: EPSG:{epsg}")
    to_wgs84, to_utm = make_transformers(epsg)
    cx, cy, center_lon, center_lat = roi_centre(geo.extent, to_wgs84, to_utm)
    site = site_label(center_lat, center_lon)

    row0 = rs_int.iloc[0] if rs_int is not None and len(rs_int) else pd.Series(dtype=object)
    mesh_thr = _num(row0.get("mesh_ndvi_threshold"))
    roi_area_m2 = _num(row0.get("area_total_m2"))
    if not np.isfinite(roi_area_m2):
        roi_area_m2 = float((~outside).sum() * geo.sx * geo.sy)   # valid area from the raster
    mesh_raster_m2 = float((patch_area_m2 ** 2).sum() / roi_area_m2) if roi_area_m2 > 0 else np.nan
    mesh_raw_m2 = _num(row0.get("mesh_raw_m2"))
    mesh_rel = _num(row0.get("mesh_relative"))
    print(f"patches: {n_patches} (roistats Q: {fmt_value(row0.get('n_patches'))}); "
          f"showing top {k_show}" + (f" + other ({n_patches - k_show})" if n_patches > k_show else ""))
    print(f"MESH from raster: {mesh_raster_m2 / 1e4:,.2f} ha, relative "
          f"{mesh_raster_m2 / roi_area_m2:.4f} | roistats P: {mesh_raw_m2 / 1e4:,.2f} ha, "
          f"relative (P/C) {mesh_rel:.4f}")

    return SimpleNamespace(
        tif_path=tif_path, tag=tag, out_dir=out_dir, date=date_txt, site=site, epsg=epsg,
        patch_id=patch_id, patch_area=patch_area, outside=outside, inpatch=inpatch,
        cls_img=cls_img, ids=ids, counts=counts, order=order, k_show=k_show,
        n_patches=n_patches, patch_area_m2=patch_area_m2,
        total_patch=float(patch_area_m2.sum()), area_ha=area_ha,
        roi_area_m2=roi_area_m2, mesh_raster_m2=mesh_raster_m2,
        mesh_raw_m2=mesh_raw_m2 if np.isfinite(mesh_raw_m2) else mesh_raster_m2,
        mesh_rel=mesh_rel if np.isfinite(mesh_rel) else mesh_raster_m2 / roi_area_m2,
        mesh_thr=mesh_thr if np.isfinite(mesh_thr) else None,
        geo=geo, cx=cx, cy=cy, center_lat=center_lat, center_lon=center_lon,
        map_title=(MESH_MAP_TITLE_OVERRIDE
                   or f"{MESH_PPSTAT} patch area - {site} {date_txt}"),
        class_title=(MESH_CLASS_TITLE_OVERRIDE
                     or f"{MESH_PPSTAT} patches - {site} {date_txt}"),
        tags_txt=out_dir / out_name(MESH_PRODUCT, "tags", tag, "txt"),
        hstgrm_png=out_dir / out_name(MESH_PRODUCT, "hstgrm", tag, "png"),
        map_png=out_dir / out_name(MESH_PRODUCT, "map", tag, "png"),
        csv_path=out_dir / out_name(MESH_PRODUCT, "ppstat", tag, "csv"),
        grid_check=None,
    )


def check_alignment_mesh(tag, m):
    """Value-based grid check of the MESH raster: pixel-CSV ndvi > T_mesh <-> patch_id > 0."""
    p = pixels_csv_path(tag)
    if not p.is_file():
        print(f"MESH grid check skipped: {p.name} not found.")
        return None
    if m.mesh_thr is None:
        print("MESH grid check skipped: roistats has no mesh_habitat-threshold (O).")
        return None
    T = m.mesh_thr
    if not {"x", "y", "ndvi"} <= set(pd.read_csv(p, nrows=0).columns):
        print(f"MESH grid check skipped: {p.name} has no x/y/ndvi.")
        return None
    df = pd.read_csv(p, usecols=["x", "y", "ndvi"])
    nd = df["ndvi"].to_numpy(float)
    with np.errstate(invalid="ignore"):
        ref = np.where(np.isfinite(nd), (nd > T).astype(float), np.nan)
        grid = np.where(np.isfinite(m.patch_id), (m.patch_id > 0).astype(float), np.nan)
    g = m.geo
    res = grid_value_check(df["x"].to_numpy(float), df["y"].to_numpy(float), ref, grid,
                           g.x0, g.y0, g.sx, g.sy, tol=GRID_CHECK_TOL,
                           min_agree=GRID_CHECK_MIN_AGREE)
    report_grid_check(f"MESH: patch_id > 0 vs ndvi > {T:g} (O)", res, p.name)
    return res


def _pct(a, total):
    return a / total * 100 if total > 0 else 0.0


def plot_mesh_hstgrm(m):
    """WF01a ndvi-hstgrm style: patch-area map (log colours, rings, scale bar) |
    patch-size histogram (log bins, same colours) | stats box at the bottom."""
    extent = m.geo.extent
    plt.close("all")
    fig, ax = plt.subplots(1, 2, figsize=FIG_SIZE,
                           gridspec_kw={"width_ratios": FIG_WIDTH_RATIOS})

    bg = np.where(m.outside, np.nan, 0.0)
    ax[0].imshow(bg, cmap=ListedColormap([NONPATCH_COLOR]), extent=extent,
                 interpolation="nearest", origin="upper")
    if m.n_patches:
        areas = m.patch_area_m2 / 1e4
        a_min, a_max = float(areas.min()), float(areas.max())
        norm_a = LogNorm(vmin=a_min, vmax=a_max if a_max > a_min else a_min * 10)
        cmap_a = plt.get_cmap(AREA_CMAP).copy()
        cmap_a.set_bad(NONPATCH_COLOR)
        im = ax[0].imshow(m.area_ha, cmap=cmap_a, norm=norm_a, extent=extent,
                          interpolation="nearest", origin="upper")
        fig.colorbar(im, ax=ax[0], label="Patch area (ha, log scale)", shrink=0.8)

        if a_max > a_min * 1.0001:
            bins = np.logspace(np.log10(a_min), np.log10(a_max), MESH_HIST_BINS + 1)
        else:
            bins = np.array([a_min / 1.5, a_min * 1.5])
        _, be, bars = ax[1].hist(areas, bins=bins, edgecolor="k", linewidth=0.4)
        for cc, b in zip(np.sqrt(be[:-1] * be[1:]), bars):
            b.set_facecolor(cmap_a(norm_a(cc)))
        ax[1].set_xscale("log")
        ax[1].set_yscale("log")
        ax[1].set_ylim(bottom=0.8)
        ax[1].axvline(a_max, color="red", linestyle="--", linewidth=1)
        ax[1].text(a_max, ax[1].get_ylim()[1] * 0.7,
                   f"largest patch {a_max:,.2f} ha  \n"
                   f"({_pct(a_max * 1e4, m.roi_area_m2):.1f} % of A_total)  ",
                   fontsize=8, va="top", ha="right", color="red")
        ax[1].set_title(f"{MESH_PPSTAT} patch-size distribution ({m.n_patches} patches)")
        ax[1].set_xlabel("Patch area (ha, log scale)")
        ax[1].set_ylabel("Patch count (log scale)")
    else:
        ax[0].text(0.5, 0.5, "No patches in the ROI", transform=ax[0].transAxes,
                   ha="center", va="center", fontsize=11,
                   bbox=dict(facecolor="white", alpha=0.9, edgecolor="grey"))
        ax[1].text(0.5, 0.5, "No patches (no pixel above the MESH habitat threshold)",
                   transform=ax[1].transAxes, ha="center", va="center")
        ax[1].set_axis_off()
    draw_rings(ax[0], m.cx, m.cy)
    draw_scalebar(ax[0], SCALEBAR_M)
    ax[0].ticklabel_format(style="plain", useOffset=False)
    ax[0].set_title(m.map_title)
    ax[0].set_xlabel(f"Easting (m, EPSG:{m.epsg})")
    ax[0].set_ylabel(f"Northing (m, EPSG:{m.epsg})")
    ax[0].legend(handles=[Patch(facecolor=NONPATCH_COLOR, edgecolor="k",
                                label="Not in a patch"),
                          Patch(facecolor=OUTSIDE_COLOR, edgecolor="k",
                                label="Outside ROI / cloud")],
                 loc="upper right", fontsize=8, framealpha=0.85)

    n_valid = int((~m.outside).sum())
    n_in = int(m.inpatch.sum())
    largest = float(m.patch_area_m2.max()) if m.n_patches else 0.0
    thr_txt = f"{m.mesh_thr:g}" if m.mesh_thr is not None else "n/a"
    stats_txt = (
        f"Habitat (O): NDVI > {thr_txt}   |   patches (Q): {m.n_patches:,}   |   in a patch: "
        f"{n_in:,} of {n_valid:,} valid pixels ({_pct(n_in, n_valid):.1f} %)   |   largest "
        f"patch: {largest / 1e4:,.2f} ha ({_pct(largest, m.roi_area_m2):.1f} % of A_total)\n"
        f"MESH (P): {m.mesh_raw_m2 / 1e4:,.2f} ha   |   MESH relative (P / C): {m.mesh_rel:.4f}"
        f"   |   A_total (C): {m.roi_area_m2 / 1e4:,.1f} ha   |   "
        f"VIBEdex (R): {fmt_value(RS_V3.get('VIBEdex')) if RS_V3 is not None else 'n/a'}"
    )
    stats_box(fig, stats_txt)
    fig.savefig(m.hstgrm_png, dpi=FIG_DPI)
    print("Saved:", m.hstgrm_png)
    show_and_close(fig)


def plot_mesh_map(m):
    """Patch map: top-k patches coloured, the rest one 'other' colour. K = 0 safe."""
    k = m.k_show
    n_other = m.n_patches - k
    base = plt.get_cmap(PATCH_CMAP)
    colors = [NONPATCH_COLOR] + [to_hex(base(i % base.N)) for i in range(k)]
    labels = ["Not in a patch"] + [
        f"#{j + 1} (id {m.ids[i]}): {m.patch_area_m2[i] / 1e4:,.2f} ha "
        f"({_pct(m.patch_area_m2[i], m.total_patch):.1f}%)"
        for j, i in enumerate(m.order[:k])
    ]
    if n_other:
        a_other = float(m.patch_area_m2[m.order[k:]].sum())
        colors.append(OTHER_PATCH_COLOR)
        labels.append(f"Other {n_other} patches: {a_other / 1e4:,.2f} ha "
                      f"({_pct(a_other, m.total_patch):.1f}%)")

    n_cls = len(colors)
    cmap_cls = ListedColormap(colors)
    cmap_cls.set_bad(OUTSIDE_COLOR)
    norm = BoundaryNorm(np.arange(-0.5, n_cls + 0.5), n_cls)

    fig2, ax2 = plt.subplots(figsize=CLASS_MAP_FIG_SIZE)
    ax2.imshow(np.ma.masked_invalid(m.cls_img), cmap=cmap_cls, norm=norm,
               extent=m.geo.extent, interpolation="nearest")
    draw_rings(ax2, m.cx, m.cy)
    draw_scalebar(ax2, SCALEBAR_M)
    ax2.ticklabel_format(style="plain", useOffset=False)
    ax2.set_title(m.class_title)
    ax2.set_xlabel(f"Easting (m, EPSG:{m.epsg})")
    ax2.set_ylabel(f"Northing (m, EPSG:{m.epsg})")
    ax2.legend(
        handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(colors, labels)]
        + [Patch(facecolor=OUTSIDE_COLOR, edgecolor="k", label="Outside ROI / cloud")],
        loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8,
        title=f"{MESH_PPSTAT} patch (area, % of patch area)", title_fontsize=8,
    )

    fig2.tight_layout()
    fig2.savefig(m.map_png, dpi=CLASS_MAP_DPI, bbox_inches="tight")
    print("Saved:", m.map_png)
    show_and_close(fig2)


def print_mesh_summary(m):
    n_valid = int((~m.outside).sum())
    n_in = int(m.inpatch.sum())
    print(f"{MESH_PPSTAT}: valid pixels inside ROI (no cloud): {n_valid:,} of "
          f"{m.patch_id.size:,}; in a patch: {n_in:,} ({_pct(n_in, n_valid):.1f}%)")
    for j, i in enumerate(m.order[: m.k_show]):
        a = m.patch_area_m2[i]
        print(f"  #{j + 1:>3} (id {m.ids[i]:>5}): {a / 1e4:12,.3f} ha  "
              f"({_pct(a, m.total_patch):5.1f}%)")
    n_other = m.n_patches - m.k_show
    if n_other:
        a = float(m.patch_area_m2[m.order[m.k_show:]].sum())
        print(f"  other {n_other} patches  : {a / 1e4:12,.3f} ha  "
              f"({_pct(a, m.total_patch):5.1f}%)")
    if m.n_patches and m.roi_area_m2 > 0:
        largest = float(m.patch_area_m2.max()) / m.roi_area_m2
        if largest > MESH_SATURATION_WARN:
            print(f"WARNING: MESH saturated: the largest patch covers {largest * 100:.1f} % of "
                  f"A_total -> MESH relative ~ {largest ** 2:.3f} only reflects the habitat "
                  f"share, not fragmentation. Raise MESH_NDVI_THRESHOLD in WF01a "
                  f"(now {m.mesh_thr if m.mesh_thr is not None else 'n/a'}) or use "
                  "4-neighbour patches (MESH_EIGHT_CONNECTED = False).")


def export_mesh_csv(m):
    """x, y (pixel centres), patch_id, patch_area_m2 (valid pixels inside the ROI)."""
    g = m.geo
    cols, rows = np.meshgrid(np.arange(g.ncols), np.arange(g.nrows))
    df = pd.DataFrame({
        "x": (g.x0 + (cols + 0.5) * g.sx).ravel(),
        "y": (g.y0 - (rows + 0.5) * g.sy).ravel(),
        "patch_id": m.patch_id.ravel(),
        "patch_area_m2": m.patch_area.ravel(),
    }).dropna()
    df["patch_id"] = df["patch_id"].astype(int)
    df.to_csv(m.csv_path, index=False)
    print(f"rows: {len(df):,}  ->  saved table to {m.csv_path}")
    return m.csv_path


def run_mesh_part(tag, date_txt):
    banner(f"PART B  |  {MESH_PPSTAT}  |  {tag}")
    tif_path = mesh_tif_path(tag)
    print("MESH GeoTIFF :", tif_path)
    print("ROI stats    :", roistats_path(tag))
    out_dir = make_out_dir(MESH_PPSTAT)
    m = build_mesh_context(tif_path, tag, out_dir, RS_INT, date_txt)
    write_tags(tif_path, m.tags_txt)
    if GRID_CHECK:
        m.grid_check = check_alignment_mesh(tag, m)
    plot_mesh_hstgrm(m)
    plot_mesh_map(m)
    print_mesh_summary(m)
    export_mesh_csv(m)
    return m


# %%
#=================================================
# PART C FUNCTIONS: VIBEdex = m * f^2 * (1/A)^exponent * d   (shared v3.0 block)
#=================================================
def ask_growing_weeks():
    while True:
        try:
            s = input(f"\nEnter the number of active growing weeks (1-{WEEKS_PER_YEAR}): ")
        except EOFError:
            sys.exit("No input available. Set GROWING_WEEKS in the parameters cell.")
        if s.strip().lower() in ("q", "quit", "exit"):
            sys.exit("Stopped by user.")
        try:
            w = int(s.strip())
        except ValueError:
            print(f"  '{s}' is not a whole number. Try again.")
            continue
        if 1 <= w <= WEEKS_PER_YEAR:
            return w
        print(f"  {w} is outside 1-{WEEKS_PER_YEAR}. Try again.")


def run_vibe(tag, rs_int):
    """PART C -> <DATA_DIR>/VIBEdex."""
    banner("PART C  |  VIBEdex")
    vibe_dir = make_out_dir(VIBE_DIR_NAME)

    weeks = ask_growing_weeks() if GROWING_WEEKS is None else int(GROWING_WEEKS)
    if not 1 <= weeks <= WEEKS_PER_YEAR:
        raise ValueError(f"GROWING_WEEKS must be 1-{WEEKS_PER_YEAR}, got {weeks}")
    print(f"growing weeks = {weeks}  ->  f = {weeks}/{WEEKS_PER_YEAR} = "
          f"{weeks / WEEKS_PER_YEAR:.4f}")

    st = row_settings_tag(rs_int.iloc[0])
    print(f"run-settings tag: {st}")
    lims = get_d_limits(st)
    print(f"d reference limits ({lims['source']}):\n"
          f"  MESH  {lims['mesh'][0]:.5f} - {lims['mesh'][1]:.5f}\n"
          f"  RaoQ  {lims['raoq'][0]:.5f} - {lims['raoq'][1]:.5f}")

    ll = centre_lon_lat()
    lon, lat = (ll if ll is not None else (np.nan, np.nan))

    records = []
    for _, r in rs_int.iterrows():
        comp = vibe_components(r, weeks, lims, lat, lon)
        records.append(comp)
        print("  " + vibe_line(comp))
        stored = _num(r.get("VIBEdex"))
        if np.isfinite(stored) and np.isfinite(comp["VIBEdex"]):
            if abs(stored - comp["VIBEdex"]) > 5e-6 * max(1.0, abs(stored)):
                print(f"  NOTE: roistats R VIBEdex = {stored:.6f} (WF01a) differs from "
                      f"{comp['VIBEdex']:.6f} (other growing weeks or D_LIMITS?).")
            else:
                print(f"  roistats R VIBEdex = {stored:.6f} (WF01a): identical.")
        if str(r.get("raoq_input")).lower() != "ndvi":
            print(f"WARNING {r.get('date')}: raoq_spectral-input = '{r.get('raoq_input')}' "
                  "(D_CORNERS assume the NDVI Rao's Q).")

    vibe_all = pd.DataFrame(records)[VIBE_COMPONENT_COLUMNS]
    vibe_df = vibe_all[["date", "Lat", "Lon", "VIBEdex"]].copy()
    vibe_df["VIBEdex"] = vibe_df["VIBEdex"].round(6)

    vibe_csv = vibe_dir / f"VIBEdex_{tag}.csv"
    comp_csv = vibe_dir / f"VIBEdex-components_{tag}.csv"
    key_csv = vibe_dir / f"VIBEdex-column-key_{tag}.csv"
    vibe_df.to_csv(vibe_csv, index=False)
    vibe_all.to_csv(comp_csv, index=False)
    key_rows = []
    for fname, schema in ((vibe_csv.name, [s for s in VIBE_COMPONENT_SCHEMA
                                           if s[0] in vibe_df.columns]),
                          (comp_csv.name, VIBE_COMPONENT_SCHEMA)):
        for i, (c, desc) in enumerate(schema):
            key_rows.append(dict(file=fname, letter=col_letter(i), column=c, description=desc))
    pd.DataFrame(key_rows).to_csv(key_csv, index=False)

    print(f"\n{vibe_df.to_string(index=False)}")
    print(f"\nSaved VIBEdex to {vibe_csv}")
    print(f"Saved components to {comp_csv}")
    print(f"Saved column key to {key_csv}")

    if DERIVE_D_LIMITS:
        print("\nDERIVE d REFERENCE LIMITS")
        derive_d_limits(st, D_REF_ROOT or data_dir().parent)
    print("All outputs in:", vibe_dir)
    return vibe_df, vibe_dir


# %%
#=================================================
# RUN 0: RUN TAG + PREFLIGHT + ROISTATS (run this cell before A, B, C)
#=================================================
TAG = resolve_run_tag()
RUN_DATE = date_from_tag(TAG)
print(f"Run tag: {TAG}   date: {RUN_DATE}")
preflight(TAG)

RS_DF, RS_INT, RS_V3 = None, None, None
if roistats_path(TAG).is_file():
    RS_DF, RS_INT = load_roistats(TAG)
    RS_V3 = RS_DF.iloc[0]
else:
    print(f"NOTE: {roistats_path(TAG).name} not found - stats boxes show no roistats.")


# %%
#=================================================
# RUN A: PER-PIXEL STATISTICS  -> NDVI, RAOQ, NDBI
#=================================================
ppstat_results = {}
if RUN_PPSTATS:
    for _job in PPSTAT_JOBS:
        _src = ppstat_source(_job, TAG)
        if _src is None:
            print(f"\nSkipping {_job['PPSTAT']}: no input found (OPTIONAL job).")
            continue
        ppstat_results[_job["PPSTAT"]] = run_ppstat_job(_job, TAG, RUN_DATE, src=_src)


# %%
#=================================================
# RUN B: MESH  -> MESH
#=================================================
mesh_ctx = run_mesh_part(TAG, RUN_DATE) if RUN_MESH_VIBE else None


# %%
#=================================================
# RUN C: VIBEdex  -> VIBEdex
#=================================================
vibe_result, vibe_dir = run_vibe(TAG, RS_INT) if RUN_MESH_VIBE else (None, None)


# %%
#=================================================
# DONE: list the output folders + grid-check results
#=================================================
banner("DONE")


def _gc_txt(res):
    if res is None:
        return "grid check: not run"
    return (f"grid check: {'OK' if res.passed else 'WARNING'} "
            f"({res.agree * 100:.2f} % agree, best shift {res.best_shift})")


for _name, _c in ppstat_results.items():
    print(f"{_name:>7}: {_c.out_dir}   (source: {_c.source_desc}; {_gc_txt(_c.grid_check)})")
if mesh_ctx is not None:
    print(f"{MESH_PPSTAT:>7}: {mesh_ctx.out_dir}   ({_gc_txt(mesh_ctx.grid_check)})")
if vibe_dir is not None:
    print(f"{'VIBEdex':>7}: {vibe_dir}")
