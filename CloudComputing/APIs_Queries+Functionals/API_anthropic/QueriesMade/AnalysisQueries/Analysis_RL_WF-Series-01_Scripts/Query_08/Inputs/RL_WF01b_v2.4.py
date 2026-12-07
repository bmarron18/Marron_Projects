#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 31 14:55:18 2026
Modified: 05 Dec 2026
@author: bruce-vdb, claude

---------------------------------------------------------------------------
RL_WF01b_v2.4.py       <== short name
RL_WF01b_EXTRACT-ppstats_CALC-vbstat_BUILD-csvs+histos+graphics_v2.4
---------------------------------------------------------------------------
  ONE RUN PREFIX (e.g. UMA_S2_20220106) drives all parts: FILE_PREFIX, or
  the newest *_roistats.csv in DATA_DIR. File names and the year are derived
  from it, so Parts A, B and C always use the same date.

  PART A  PER-PIXEL STATISTICS (one run per entry in PPSTAT_JOBS: NDVI, RAOQ, NDBI)
    Input: <prefix>_<PRODUCT>.tif (e.g. _ndvi.tif, _raoq.tif, _ndbi.tif);
           if the .tif is missing (SOURCE = "auto"), the raw per-pixel data
           in <prefix>_pixels.csv are used instead (column, or a normalized
           difference of two band columns, e.g. NDBI = (B11 - B8A)/(B11 + B8A)).
      1) tags / GeoTIFF metadata (or CSV source info) -> <prefix>_<product>_tags.txt
      2) continuous map + histogram -> ..._<PPSTAT>_lat*_lon*_map.png
      3) classified map              -> ..._<PPSTAT>_lat*_lon*_classes.png
         (classes (a, b], same rule as WF01a)
      4) x, y (pixel centres), <ppstat>-in-tif table -> <prefix>_<product>.csv
      5) value-based grid check (GeoTIFF sources): pixel-CSV value vs .tif value
         at the same x/y, incl. all +-1 pixel shifts
    Output folder: <DATA_DIR>/GeospatialDisplays+Data_<PPSTAT>

  PART B  MESH GRAPHICS (<prefix>_mesh_patches.tif)
      1) tags .txt, 2) patch-area map + patch-size distribution .png
      (top MESH_TOP_K patches + "other"), 3) patch map .png (top k + other),
      4) x, y, patch_id, patch_area_m2 .csv,
      5) value-based grid check: pixel-CSV ndvi > T_mesh  <->  patch_id > 0
         (T_mesh = roistats AA mesh_ndvi_threshold; D for WF01a <= v2.2 files)
    -9999 in the MESH file = outside the ROI OR cloud / no data (WF01a v2.2).
    A WARNING is printed when the largest patch covers > MESH_SATURATION_WARN
    of A_total (MESH saturated, no fragmentation signal).
    Output folder: <DATA_DIR>/GeospatialDisplays+Data_MESH

  PART C  VIBE INDEX (from <prefix>_roistats.csv)
        VIBE Index = m * f^2 * (1/A)^exponent * d
          m = ratio_gt_<T>_to_total (G), f = growing weeks / 52,
          A = ndvi_unbiased (H); exponent: [0.2,0.4) 2.0 | [0.4,0.6) 2.5 | [0.6,1.0] 3.0
          d = CONTINUOUS: MESH (J) and Rao's Q of NDVI (I) rescaled 0-1 between
              reference percentiles (P5, P95), then bilinear between the
              four corner values (v2.3: d increases with BOTH inputs):
                MESH Low  & RaoQ Low  -> 0.6 | MESH Low  & RaoQ High -> 0.7
                MESH High & RaoQ Low  -> 0.8 | MESH High & RaoQ High -> 1.3
      -> <prefix>_VIBE-Index.csv (date, Lat, Lon, VIBE-Index)
      -> <prefix>_VIBE-Index_components.csv (audit trail)
      -> <prefix>_VIBE-Index_column_key.csv
    Output folder: <DATA_DIR>/VIBE-Index
    The script PAUSES and asks for the growing weeks (1-52) unless GROWING_WEEKS is set.

  Column letters: roistats letters are the spreadsheet column positions of
  <prefix>_roistats.csv written by WF01a v2.3 (A = date ... T =
  mesh_total_area, U = ndbi_unbiased ... X = ndbi_mean_gt_<Tb>,
  Y = raoq_input, Z = mesh_connectivity, AA = mesh_ndvi_threshold;
  G = ratio, H = ndvi_unbiased, I = raoq_roi, J = mesh_relative).
  Threshold-dependent names (E, F, G, L, W, X) are BUILT from the thresholds
  in columns D and V of each file, so any NDVI / NDBI threshold works.
  Letters are checked against the CSV header; columns are always read by NAME.

v2.4 changes (vs v2.3)  -- for WF01a v2.3 (own MESH habitat threshold)
  * LETTERS AA mesh_ndvi_threshold added (optional: absent in WF01a <= v2.2 files).
  * D REF   mesh_ndvi_threshold added to D_REF_MATCH_COLUMNS: runs with a
            different MESH habitat definition are never pooled for d limits.
  * CHECK   MESH grid check uses AA (falls back to D for older files).
  * MESH    saturation warning (largest patch > MESH_SATURATION_WARN of
            A_total); habitat threshold shown in the MESH figure.

v2.3 changes (vs v2.2)
  * NAMES   no hard-coded "0p25" / "0": the threshold-dependent roistats
            names are built from D (ndvi_threshold) and V (ndbi_threshold),
            with a pattern search as fallback.
  * D REF   the pooled d reference: (i) duplicates removed by resolved full
            path and file content (not by file name); (ii) only runs with the
            SAME settings as this run are pooled (D_REF_MATCH_COLUMNS:
            raoq_input, raoq_radius_px, ndvi_threshold, mesh_total_area,
            mesh_connectivity); (iii) limits are frozen ONLY when
            D_REF_FREEZE = True (deliberate); the JSON file name carries the
            settings, e.g. VIBE_d_reference_limits_ndvi-1-0p25-valid-8.json.
  * D       corners Low/Low and Low/High swapped (0.6 and 0.7) so that d is
            non-decreasing in BOTH scaled MESH and scaled Rao's Q (Rao's Q of
            NDVI, WF01a v2.2): dd/dQ = 0.1 + 0.4 M, dd/dM = 0.2 + 0.4 Q. An
            assertion checks any edited corner values. The v2.0 corners are
            kept only for the d_legacy_split audit column.
  * CHECK   value-based grid check (pixel CSV vs every GeoTIFF read, incl. the
            MESH raster) replaces the fraction-only pixel-centre check; it
            detects half-pixel AND whole-pixel shifts.
  * DOCS    the CSV_ND NDBI fallback needs B11, which is NEW in WF01a v2.1:
            v2.0 folders have no B11, so the NDBI job is skipped there
            (OPTIONAL). Quick-start pip line lists tifffile, imagecodecs, pyproj.

v2.2 changes (vs v2.1)
  * NDBI    new PART A job (PPSTAT = "NDBI", PRODUCT = "ndbi") with a fixed
            class scheme (edges -1, -0.2, 0, 0.1, 0.2, 0.3, 1).
  * SOURCE  every PART A job can read the GeoTIFF or, as a fallback, the
            WF01a pixel CSV (SOURCE = "auto" | "tif" | "csv"). CSV_COLUMN =
            column to read; CSV_ND = (band1, band2) computes the normalized
            difference when the column is missing (WF01a v2.1+ folders: B11
            first appears in WF01a v2.1).
  * OPTIONAL a job with OPTIONAL=True is skipped (not a preflight failure)
            when no input is found (e.g. WF01a v2.0 folders without B11).
  * LETTERS roistats letters U-X (NDBI) added.

v2.1 changes (vs v2.0)
  * Ring fix, MESH top-k, (a, b] classes, single prefix, continuous VIBE d
    with P5/P95 reference limits, GDAL_NODATA handling, pixel-centre check.

Cells are marked with "# %%" so they run individually in Spyder:
  run IMPORTS, PARAMETERS and all FUNCTION cells first, then RUN 0, then A/B/C.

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
     (this script needs numpy, pandas, matplotlib, tifffile, imagecodecs, pyproj;
      earthengine-api, geemap and google-cloud-storage are for WF01a)

  2. Set DATA_DIR (below) to the output folder created by RL_WF01a_v2.3.py
  [for example, DATA_DIR = "/home/bruce-vdb/Desktop/SENTINEL2_-100.088829,19.190335_2022-01-06"]

  3. Run:
      python3 RL_WF01b_v2.4.py   (or cell by cell in Spyder)

  4. When the reference set of dates / sites is complete, set D_REF_FREEZE = True
     once to freeze the d limits (or set D_MESH_LIMITS / D_RAOQ_LIMITS).

"""

# %%
#=================================================
# IMPORTS
#=================================================
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
import hashlib
import json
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
DATA_DIR = "/home/bruce-vdb/Desktop/SENTINEL2_-100.088829,19.190335_2022-01-06"

# Run prefix shared by ALL parts. None = newest *_roistats.csv in DATA_DIR.
FILE_PREFIX = None      # e.g. "UMA_S2_20220106"

SITE_NAME = "LatLon"    # "LatLon" = ROI centre coordinates; or any text, e.g. "UMA"
LATLON_DECIMALS = 6     # 6 decimals keeps the exact ROI point (-100.088829, 19.190335)

#-------- SET THIS!! Exact ROI centre [lon, lat]
#-------- (same as ROI_LON_LAT in WF01a) for rings, labels, VIBE Lat/Lon
CENTER_LON_LAT = [-100.088829, 19.190335]
CENTER_X, CENTER_Y = None, None  # only used if CENTER_LON_LAT is None (UTM easting / northing)

PNG_NAME_WITH_SITE = True
FALLBACK_EPSG = 32614
MAX_LEN = 500
NODATA = -9999          # roistats "no value" code (WF01a)

RING_RADII = [100, 500, 1000, 2000]
RING_COLOR = "black"
RING_LW = 0.8
RING_LABELS = True

# ---- Value-based grid check (pixel CSV vs GeoTIFF at the same x/y) ------------
GRID_CHECK = True
GRID_CHECK_TOL = 1e-4        # |tif - csv| <= tol * max(1, |csv|)
GRID_CHECK_MIN_AGREE = 0.999 # share of CSV pixels that must agree at the nominal position

# ---- PART A: per-pixel statistics ---------------------------------------------
# Input = <DATA_DIR or TIF_DIR>/<prefix>_<PRODUCT>.tif, or (fallback) the WF01a
# pixel CSV <DATA_DIR>/<prefix>_pixels.csv.
# Keys: PPSTAT, PRODUCT (required); optional:
#   SOURCE      "auto" (tif, else pixel CSV) | "tif" | "csv"
#   CSV_COLUMN  pixel-CSV column to read (default = PRODUCT)
#   CSV_ND      (band1, band2): (b1 - b2)/(b1 + b2) from the pixel CSV when
#               CSV_COLUMN is missing
#   OPTIONAL    True = skip this job (no preflight failure) if no input is found
#   TIF_DIR, TIF_NAME (explicit override, not recommended), YEAR,
#   MAP_TITLE_OVERRIDE, CLASS_TITLE_OVERRIDE
PPSTAT_JOBS = [
    dict(PPSTAT="NDVI", PRODUCT="ndvi", SOURCE="auto", CSV_COLUMN="ndvi",
         CSV_ND=("B8", "B4")),
    dict(PPSTAT="RAOQ", PRODUCT="raoq", SOURCE="auto", CSV_COLUMN="raoq"),
    dict(PPSTAT="NDBI", PRODUCT="ndbi", SOURCE="auto", CSV_COLUMN="ndbi",
         CSV_ND=("B11", "B8A"), OPTIONAL=True),   # B11 exists from WF01a v2.1 on
]
PPSTAT_YEAR = None      # None = year from the prefix (_YYYYMMDD); or text, e.g. "2021-2022"

PIXELS_SUFFIX = "_pixels.csv"   # WF01a pixel table (x, y = 10 m pixel centres, UTM m)
PIXEL_CSV_SCALE = 10            # metres, grid step of the pixel CSV (WF01a EXPORT_SCALE)
PIXEL_CSV_EPSG = None           # None = FALLBACK_EPSG (WF01a EXPORT_CRS)

# GeoTIFFs from WF01a <= V1.3 have no GDAL_NODATA tag; GEE wrote masked pixels as 0.
ZERO_IS_NODATA_WITHOUT_TAG = True

BAND = 0
SCALE = 1.0

AUTO_SCALE = True
PCT_LOW, PCT_HIGH = 2, 98
VMIN_FIXED, VMAX_FIXED = 0.1, 0.85

HIST_BINS = 60

# Class rule (both scripts): class i holds edges[i] < value <= edges[i+1]  -> (a, b]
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
        cmap="RdYlGn",
        hist_color="seagreen",
    ),
    "NDBI": dict(          # 0.0 = NDBI_THRESHOLD in WF01a (ndbi_unbiased uses ndbi > 0)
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
        cmap="RdYlGn_r",
        hist_color="indianred",
    ),
}

DEFAULT_SCHEME = dict(
    mode="quantile",
    n_classes=5,
    names=["very low", "low", "moderate", "high", "very high"],
    cmap="viridis",
    hist_color="steelblue",
)

# ---- PART B: MESH --------------------------------------------------------------
MESH_SUFFIX = "_mesh_patches.tif"
ROISTATS_SUFFIX = "_roistats.csv"

MESH_PPSTAT = "MESH"
MESH_YEAR = None       # None = year from the prefix
MESH_MAP_TITLE_OVERRIDE = None
MESH_CLASS_TITLE_OVERRIDE = None

BAND_ID_NAME = "patch_id"
BAND_AREA_NAME = "patch_area_m2"

MESH_TOP_K = 20        # show the k largest patches, group the rest as "other" (None = all)
MESH_SATURATION_WARN = 0.90   # warn if the largest patch covers > this share of A_total

SCALEBAR_M = None

AREA_CMAP = "viridis"
PATCH_CMAP = "tab20"
NONPATCH_COLOR = "#d9c7a7"
OTHER_PATCH_COLOR = "#7f7f7f"       # all patches outside the top k
OUTSIDE_COLOR = "white"             # outside the ROI OR cloud / no data
MESH_HIST_COLOR = "steelblue"

# ---- PART C: VIBE Index ---------------------------------------------------------
GROWING_WEEKS = None
WEEKS_PER_YEAR = 52
VIBE_DIR_NAME = "VIBE-Index"        # <DATA_DIR>/VIBE-Index

# Standard roistats letters = column position in <prefix>_roistats.csv (WF01a v2.3).
# {t} / {tb} = threshold tags built from D (ndvi_threshold) / V (ndbi_threshold)
# of EACH file (0.25 -> "0p25", 0.0 -> "0"), so nothing is hard-coded.
ROISTATS_TEMPLATE = {
    "A": "date", "B": "cloud_mask", "C": "n_px_total", "D": "ndvi_threshold",
    "E": "n_px_ndvi_le_{t}", "F": "n_px_ndvi_gt_{t}",
    "G": "ratio_gt_{t}_to_total", "H": "ndvi_unbiased", "I": "raoq_roi",
    "J": "mesh_relative", "K": "ndvi_mean_all", "L": "ndvi_mean_gt_{t}",
    "M": "n_px_raoq", "N": "raoq_radius_px", "O": "raoq_normalized",
    "P": "mesh_raw_m2", "Q": "mesh_raw_ha", "R": "n_patches",
    "S": "area_total_m2", "T": "mesh_total_area",
    "U": "ndbi_unbiased", "V": "ndbi_threshold",
    "W": "n_px_ndbi_gt_{tb}", "X": "ndbi_mean_gt_{tb}",
    "Y": "raoq_input", "Z": "mesh_connectivity",
    "AA": "mesh_ndvi_threshold",
}
ROISTATS_OPTIONAL = {"AA"}                    # new in WF01a v2.3; skipped if absent
A_COL = ROISTATS_TEMPLATE["H"]                # A
RAOQ_COL = ROISTATS_TEMPLATE["I"]             # Rao's Q for d
MESH_COL = ROISTATS_TEMPLATE["J"]             # MESH for d
MESH_THR_COL = ROISTATS_TEMPLATE["AA"]        # MESH habitat threshold (WF01a v2.3)
# m = column G, name built per file (letters["G"])

A_EXPONENT_BINS = [
    (0.2, 0.4, 2.0),
    (0.4, 0.6, 2.5),
    (0.6, 1.0, 3.0),
]

# Continuous d: corner values, bilinear in between. v2.3: d must be
# non-decreasing in BOTH scaled MESH and scaled Rao's Q (Rao's Q of NDVI).
D_CORNERS = {   # (MESH class, RaoQ class): d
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
# Reference limits for the 0-1 rescale (KEEP FIXED across dates and sites).
D_REF_PCT = (5, 95)
D_MESH_LIMITS = None          # e.g. (0.02, 0.45); set both to override everything else
D_RAOQ_LIMITS = None          # e.g. (0.02, 0.12)
D_REF_ROOT = None             # None = parent folder of DATA_DIR (e.g. the Desktop)
D_REF_GLOB = "SENTINEL2_*/*_roistats.csv"   # pooled reference roistats under D_REF_ROOT
D_REF_LIMITS_FILE = None      # None = <D_REF_ROOT>/VIBE_d_reference_limits_<settings>.json
# Only runs whose values in these roistats columns equal THIS run's values are
# pooled (a column missing in both counts as equal -> old runs pool with old runs).
D_REF_MATCH_COLUMNS = ["raoq_input", "raoq_radius_px", "ndvi_threshold",
                       "mesh_total_area", "mesh_connectivity", "mesh_ndvi_threshold"]
D_REF_MIN_N = 10              # minimum pooled values before pooled limits are used
D_REF_FREEZE = False          # True = write the pooled limits to the JSON file (do this
                              # ONCE, on purpose, when the reference set is complete)
D_PROVISIONAL_LIMITS = {"mesh": (0.0, 1.0), "raoq": (0.0, 0.2)}   # NOT frozen, warning
HIGH_LOW_SPLIT = 0.5          # only for the d_legacy_split audit column

# ---- Sanity checks (no edits needed) ---------------------------------------------
_c = D_CORNERS
assert (_c[("Low", "High")] >= _c[("Low", "Low")] and _c[("High", "High")] >= _c[("High", "Low")]
        and _c[("High", "Low")] >= _c[("Low", "Low")]
        and _c[("High", "High")] >= _c[("Low", "High")]), \
    "D_CORNERS must make d non-decreasing in both MESH and Rao's Q."
assert set(D_CORNERS) == set(D_CORNERS_V20)


# %%
#=================================================
# SHARED HELPERS
#=================================================
def banner(text):
    line = "=" * max(60, len(text) + 4)
    print(f"\n{line}\n  {text}\n{line}")


def col_letter(i):
    """0 -> A, 25 -> Z, 26 -> AA."""
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def letter_index(letter):
    n = 0
    for ch in letter:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def thr_tag(v):
    """0.25 -> '0p25', 0.0 -> '0', -0.1 -> 'm0p1' (same rule as WF01a)."""
    return f"{v:g}".replace("-", "m").replace(".", "p")


def _threshold_tag(cols, row0, value_col, template, regex):
    """Tag of a threshold: from its value column (checked), else a unique pattern hit."""
    if value_col in cols:
        try:
            tag = thr_tag(float(row0[value_col]))
            if template.format(t=tag) in cols:
                return tag
        except (TypeError, ValueError):
            pass
    hits = [mt.group(1) for mt in (re.match(regex, c) for c in cols) if mt]
    return hits[0] if len(hits) == 1 else None


def roistats_letters(cols, row0):
    """
    Standard letter -> column name for THIS roistats file. Threshold-dependent
    names (E, F, G, L, W, X) are built from D / V (no hard-coded 0p25 / 0).
    Returns (letters, ndvi_tag, ndbi_tag); NDBI letters are left out if absent,
    optional letters (ROISTATS_OPTIONAL) are left out if the column is absent.
    """
    cols = list(cols)
    t = _threshold_tag(cols, row0, "ndvi_threshold", "ratio_gt_{t}_to_total",
                       r"^ratio_gt_(.+)_to_total$")
    if t is None:
        raise KeyError("roistats: cannot find the ratio column G (ratio_gt_<T>_to_total).")
    tb = _threshold_tag(cols, row0, "ndbi_threshold", "n_px_ndbi_gt_{t}",
                        r"^n_px_ndbi_gt_(.+)$")
    letters = {}
    for L, name in ROISTATS_TEMPLATE.items():
        if "{tb}" in name and tb is None:
            continue
        name = name.format(t=t, tb=tb)
        if L in ROISTATS_OPTIONAL and name not in cols:
            continue
        letters[L] = name
    return letters, t, tb


def _newest(paths):
    return max(paths, key=lambda p: p.stat().st_mtime)


def data_dir():
    return Path(DATA_DIR).expanduser()


def make_out_dir(base_dir, name):
    """<base_dir>/GeospatialDisplays+Data_<name> (spaces -> '-')."""
    out_dir = Path(base_dir) / f"GeospatialDisplays+Data_{name.replace(' ', '-')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def year_from_prefix(prefix):
    """'UMA_S2_20220106' -> '2022' (None if there is no _YYYYMMDD at the end)."""
    mt = re.search(r"_(\d{4})(\d{2})(\d{2})$", prefix)
    return mt.group(1) if mt else None


def resolve_prefix():
    """FILE_PREFIX, else the prefix of the newest *_roistats.csv in DATA_DIR."""
    dp = data_dir()
    if not dp.is_dir():
        raise FileNotFoundError(f"DATA_DIR is not a folder: {dp}")
    if FILE_PREFIX:
        return FILE_PREFIX
    cands = sorted(dp.glob(f"*{ROISTATS_SUFFIX}"))
    if not cands:
        raise FileNotFoundError(f"No *{ROISTATS_SUFFIX} in {dp}; set FILE_PREFIX.")
    newest = _newest(cands)
    if len(cands) > 1:
        print(f"{len(cands)} *{ROISTATS_SUFFIX} files found; using the newest:")
        for p in cands:
            print("   ", "->" if p == newest else "  ", p.name)
    return newest.name[: -len(ROISTATS_SUFFIX)]


def read_gdal_nodata(page):
    """Float value of the GDAL_NODATA tag, or None when there is no tag."""
    t = page.tags.get("GDAL_NODATA")
    if t is None:
        return None
    try:
        return float(str(t.value).strip("\x00 "))
    except ValueError:
        return None


def write_tags(tif_path, out_dir):
    """TIFF tags / GeoTIFF metadata -> <stem>_tags.txt (stats exclude GDAL_NODATA)."""
    txt_path = out_dir / f"{tif_path.stem}_tags.txt"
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
    """CENTER_LON_LAT (exact), else CENTER_X/Y, else raster centre."""
    if CENTER_LON_LAT is not None:
        cx, cy = to_utm.transform(*CENTER_LON_LAT)
        return cx, cy, float(CENTER_LON_LAT[0]), float(CENTER_LON_LAT[1])
    cx = CENTER_X if CENTER_X is not None else (extent[0] + extent[1]) / 2
    cy = CENTER_Y if CENTER_Y is not None else (extent[2] + extent[3]) / 2
    center_lon, center_lat = to_wgs84.transform(cx, cy)
    return cx, cy, center_lon, center_lat


def site_strings(center_lat, center_lon):
    d = LATLON_DECIMALS
    if SITE_NAME == "LatLon":
        return (f"lat {center_lat:.{d}f}, lon {center_lon:.{d}f}",
                f"lat{center_lat:.{d}f}_lon{center_lon:.{d}f}")
    return SITE_NAME, SITE_NAME.replace(" ", "-")


def png_paths(out_dir, stem, ppstat, site_tag, second_name):
    ppstat_tag = ppstat.replace(" ", "-")
    if PNG_NAME_WITH_SITE:
        return (out_dir / f"{stem}_{ppstat_tag}_{site_tag}_map.png",
                out_dir / f"{stem}_{ppstat_tag}_{site_tag}_{second_name}.png")
    return (out_dir / f"{stem}_map.png",
            out_dir / f"{stem}_{second_name}.png")


def draw_rings(axis, cx, cy):
    """Rings only if the centre is inside the axes; labels clipped."""
    xlim, ylim = axis.get_xlim(), axis.get_ylim()
    if not (min(xlim) <= cx <= max(xlim) and min(ylim) <= cy <= max(ylim)):
        print("  WARNING: ring centre is outside the map extent - rings not drawn "
              "(check CENTER_LON_LAT / CENTER_X / CENTER_Y units).")
        return
    for r in RING_RADII:
        axis.add_patch(Circle((cx, cy), r, fill=False, edgecolor=RING_COLOR,
                              linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5))
        if RING_LABELS:
            dd = r / np.sqrt(2)
            axis.text(cx + dd, cy + dd, f"{r} m", fontsize=7, ha="left", va="bottom",
                      zorder=6, clip_on=True,              # never outside the axes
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
              "understood (pre-v2.0 files may hold corners / 0 as nodata).")


def ppstat_tif_path(job, prefix):
    """<TIF_DIR or DATA_DIR>/<prefix>_<PRODUCT>.tif (TIF_NAME only as explicit override)."""
    tif_dir = Path(job.get("TIF_DIR") or DATA_DIR).expanduser()
    name = job.get("TIF_NAME") or f"{prefix}_{job['PRODUCT']}.tif"
    return tif_dir / name


def pixels_csv_path(prefix):
    return data_dir() / f"{prefix}{PIXELS_SUFFIX}"


def ppstat_source(job, prefix):
    """
    Input for a PART A job:
      SimpleNamespace(kind="tif", path=<.tif>, how=None), or
      SimpleNamespace(kind="csv", path=<pixels.csv>, how=("column", col) | ("nd", (b1, b2))),
      or None when nothing usable is found.
    """
    mode = str(job.get("SOURCE", "auto")).lower()
    if mode not in ("auto", "tif", "csv"):
        raise ValueError(f"[{job['PPSTAT']}] SOURCE must be auto, tif or csv, got {mode}")
    tif = ppstat_tif_path(job, prefix)
    if mode in ("auto", "tif") and tif.is_file():
        return SimpleNamespace(kind="tif", path=tif, how=None)
    csv = pixels_csv_path(prefix)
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


def preflight(prefix):
    """Check all inputs for this prefix BEFORE any processing."""
    problems = []
    dp = data_dir()
    if RUN_PPSTATS:
        for job in PPSTAT_JOBS:
            src = ppstat_source(job, prefix)
            if src is not None:
                print(f"  [{job['PPSTAT']}] input: {describe_source(src)}")
                continue
            msg = (f"[{job['PPSTAT']}] no input: {ppstat_tif_path(job, prefix).name} not "
                   f"found and {prefix}{PIXELS_SUFFIX} has no usable column "
                   f"({job.get('CSV_COLUMN', job['PRODUCT'])}"
                   f"{' or ' + '/'.join(job['CSV_ND']) if job.get('CSV_ND') else ''})")
            if job.get("OPTIONAL"):
                print(f"  NOTE: {msg} -> job skipped (OPTIONAL).")
            else:
                problems.append(msg)
    if RUN_MESH_VIBE:
        for suffix in (MESH_SUFFIX, ROISTATS_SUFFIX):
            if not (dp / f"{prefix}{suffix}").is_file():
                problems.append(f"missing {prefix}{suffix} in {dp}")
        if GROWING_WEEKS is not None and not 1 <= int(GROWING_WEEKS) <= WEEKS_PER_YEAR:
            problems.append(f"GROWING_WEEKS must be 1-{WEEKS_PER_YEAR}, got {GROWING_WEEKS}")
    if problems:
        raise FileNotFoundError("Preflight check failed:\n  - " + "\n  - ".join(problems))
    print(f"Preflight check OK: all required input files found for prefix {prefix}.")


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
              "pixel centres). WF01a <= V1.3 CSVs may hold corners or pixel indices; the "
              "map may be shifted by half a pixel.")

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
    """<stem>_tags.txt for a ppstat rebuilt from the pixel CSV (no TIFF tags exist)."""
    txt_path = c.out_dir / f"{c.stem}_tags.txt"
    vals = c.data.compressed()
    g = c.geo
    lines = [
        f"SOURCE: {c.source_path.name}   (no {c.stem}.tif found; rebuilt from the pixel CSV)",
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
    txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved source info to {txt_path}")
    return txt_path


def build_class_scheme(ppstat, data):
    """Fixed breaks from CLASS_SCHEMES, or quantile classes of this scene. Rule (a, b]."""
    key = next((k for k in CLASS_SCHEMES if k.lower() == ppstat.lower()), None)
    scheme = CLASS_SCHEMES[key] if key else DEFAULT_SCHEME
    cmap_name = scheme["cmap"]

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
        colors = [to_hex(c) for c in plt.get_cmap(cmap_name)(np.linspace(0.05, 0.95, n))]

    assert len(labels) == len(colors) == len(edges) - 1, "EDGES / LABELS / COLORS mismatch."
    print(f"Class scheme for {ppstat}: {scheme['mode']}, classes (a, b]"
          f"{'' if key else ' (default scheme: no CLASS_SCHEMES entry)'}, {len(colors)} classes")
    return SimpleNamespace(cmap_name=cmap_name, hist_color=scheme["hist_color"],
                           edges=edges, labels=labels, colors=colors)


def classify(values, edges):
    """Class index with the (a, b] rule used in both scripts."""
    return np.digitize(values, edges[1:-1], right=True)


def build_ppstat_context(job, src, prefix, out_dir, year):
    ppstat = job["PPSTAT"]
    if src.kind == "tif":
        data, meta = load_ppstat_raster(src.path)
        geo = georef(meta, data.shape)
        stem = src.path.stem
        desc = f"GeoTIFF {src.path.name}"
    else:
        data, geo, meta, desc = load_ppstat_from_pixels_csv(src)
        stem = f"{prefix}_{job['PRODUCT']}"        # same names as from the .tif
    if data.count() == 0:
        raise ValueError(f"{ppstat}: no valid pixels in {desc}.")
    cs = build_class_scheme(ppstat, data)

    if AUTO_SCALE:
        vmin, vmax = np.percentile(data.compressed(), [PCT_LOW, PCT_HIGH])
    else:
        vmin, vmax = VMIN_FIXED, VMAX_FIXED
    print(f"continuous colour scale: vmin {vmin:.3f}, vmax {vmax:.3f}")

    epsg = resolve_epsg(meta)
    print(f"CRS: EPSG:{epsg}")
    to_wgs84, to_utm = make_transformers(epsg)
    cx, cy, center_lon, center_lat = roi_centre(geo.extent, to_wgs84, to_utm)
    print(f"ring centre: E {cx:.1f}, N {cy:.1f}  |  lat/lon {center_lat:.{LATLON_DECIMALS}f}, "
          f"{center_lon:.{LATLON_DECIMALS}f}")

    site_label, site_tag = site_strings(center_lat, center_lon)
    map_title = job.get("MAP_TITLE_OVERRIDE") or f"{ppstat} - {site_label} {year}"
    class_title = (job.get("CLASS_TITLE_OVERRIDE")
                   or f"{ppstat} classes - {site_label} {year}")
    map_png, class_png = png_paths(out_dir, stem, ppstat, site_tag, "classes")

    return SimpleNamespace(
        ppstat=ppstat, tif_path=src.path, source_kind=src.kind, source_path=src.path,
        source_desc=desc, epsg=epsg, stem=stem, out_dir=out_dir,
        data=data, geo=geo, cs=cs, vmin=vmin, vmax=vmax, cx=cx, cy=cy,
        center_lat=center_lat, center_lon=center_lon,
        map_title=map_title, class_title=class_title,
        map_png=map_png, class_png=class_png, grid_check=None,
    )


def plot_ppstat_map(c):
    fig1, ax = plt.subplots(1, 2, figsize=(14, 6))
    cmap_cont = plt.get_cmap(c.cs.cmap_name).copy()
    cmap_cont.set_bad("lightgrey")

    im = ax[0].imshow(c.data, cmap=cmap_cont, vmin=c.vmin, vmax=c.vmax,
                      extent=c.geo.extent, interpolation="nearest")
    draw_rings(ax[0], c.cx, c.cy)
    ax[0].ticklabel_format(style="plain", useOffset=False)
    ax[0].set_title(c.map_title)
    ax[0].set_xlabel("Easting (m)")
    ax[0].set_ylabel("Northing (m)")
    fig1.colorbar(im, ax=ax[0], label=c.ppstat, shrink=0.8)

    ax[1].hist(c.data.compressed(), bins=HIST_BINS, color=c.cs.hist_color, edgecolor="k")
    ax[1].set_title(f"{c.ppstat} distribution")
    ax[1].set_xlabel(c.ppstat)
    ax[1].set_ylabel("Pixel count")

    fig1.tight_layout()
    fig1.savefig(c.map_png, dpi=200, bbox_inches="tight")
    print("Saved:", c.map_png)
    show_and_close(fig1)


def plot_ppstat_classes(c):
    """Classified map, (a, b] rule (identical to WF01a)."""
    n_cls = len(c.cs.colors)
    mask = np.ma.getmaskarray(c.data)
    cls = np.ma.masked_array(classify(np.ma.filled(c.data, -9.0), c.cs.edges), mask=mask)
    cmap_cls = ListedColormap(c.cs.colors)
    cmap_cls.set_bad("white")
    norm = BoundaryNorm(np.arange(-0.5, n_cls + 0.5), n_cls)

    fig2, ax2 = plt.subplots(figsize=(9, 7))
    ax2.imshow(cls, cmap=cmap_cls, norm=norm, extent=c.geo.extent, interpolation="nearest")
    draw_rings(ax2, c.cx, c.cy)
    ax2.ticklabel_format(style="plain", useOffset=False)
    ax2.set_title(c.class_title)
    ax2.set_xlabel("Easting (m)")
    ax2.set_ylabel("Northing (m)")
    ax2.legend(
        handles=[Patch(facecolor=col, edgecolor="k", label=lab)
                 for col, lab in zip(c.cs.colors, c.cs.labels)],
        loc="center left", bbox_to_anchor=(1.01, 0.5), title=f"{c.ppstat} class",
    )

    fig2.tight_layout()
    fig2.savefig(c.class_png, dpi=200, bbox_inches="tight")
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
    csv_path = c.out_dir / f"{c.stem}.csv"
    df.to_csv(csv_path, index=False)
    print(f"Saved table to {csv_path}")
    return csv_path


def check_alignment_ppstat(job, prefix, c):
    """
    Value-based grid check of a GeoTIFF-sourced ppstat: the pixel-CSV value
    (CSV_COLUMN, or CSV_ND computed from two band columns) must equal the
    GeoTIFF value at the same x/y. Detects half-pixel AND whole-pixel shifts.
    """
    p = pixels_csv_path(prefix)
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


def run_ppstat_job(job, prefix, year, src=None):
    banner(f"PART A  |  {job['PPSTAT']}  |  {prefix}")
    src = src or ppstat_source(job, prefix)
    if src is None:
        raise FileNotFoundError(f"[{job['PPSTAT']}] no .tif and no usable pixel-CSV column.")
    print("input:", describe_source(src))
    base = src.path.parent if src.kind == "tif" else data_dir()
    out_dir = make_out_dir(base, job["PPSTAT"])

    if src.kind == "tif":
        write_tags(src.path, out_dir)
    c = build_ppstat_context(job, src, prefix, out_dir, job.get("YEAR") or year)
    if src.kind == "csv":
        write_csv_source_info(c)
    if GRID_CHECK and src.kind == "tif":
        c.grid_check = check_alignment_ppstat(job, prefix, c)
    plot_ppstat_map(c)
    plot_ppstat_classes(c)
    print_ppstat_summary(c)
    export_ppstat_csv(c)
    print("All outputs in:", c.out_dir)
    return c


# %%
#=================================================
# PART B FUNCTIONS: MESH GRAPHICS
#=================================================
def find_mesh_inputs(prefix):
    """<prefix>_mesh_patches.tif and <prefix>_roistats.csv (same date, no fallback)."""
    dp = data_dir()
    tif_path = dp / f"{prefix}{MESH_SUFFIX}"
    roistats_path = dp / f"{prefix}{ROISTATS_SUFFIX}"
    for p in (tif_path, roistats_path):
        if not p.is_file():
            raise FileNotFoundError(f"Missing {p}")
    print("MESH GeoTIFF :", tif_path)
    print("ROI stats    :", roistats_path)
    return dp, tif_path, roistats_path


def mesh_threshold(roistats, row0):
    """MESH habitat threshold: AA (WF01a v2.3+), else D (older WF01a), else None."""
    for col in (MESH_THR_COL, "ndvi_threshold"):
        if col in roistats.columns:
            try:
                return float(row0[col]), col
            except (TypeError, ValueError):
                pass
    return None, None


def load_roistats(roistats_path, prefix_year):
    """Read roistats, build the threshold-dependent names, check letters, get YEAR."""
    roistats = pd.read_csv(roistats_path)
    letters, t_tag, tb_tag = roistats_letters(roistats.columns, roistats.iloc[0])
    print(f"threshold tags: NDVI '{t_tag}' (column D)"
          f"{f', NDBI {tb_tag!r} (column V)' if tb_tag is not None else ', NDBI: none'}")
    needed = ["date", letters["G"], A_COL, RAOQ_COL, MESH_COL]
    missing = [c for c in needed if c not in roistats.columns]
    if missing:
        raise KeyError(f"{roistats_path.name} is missing column(s): {missing}")
    cols = list(roistats.columns)
    bad = [(L, n) for L, n in letters.items()
           if letter_index(L) >= len(cols) or cols[letter_index(L)] != n]
    if bad:
        print(f"NOTE: {len(bad)} roistats column(s) are not at their standard letter "
              f"(e.g. {bad[0][0]} = {bad[0][1]}; older WF01a version?); columns are read "
              "by NAME, so results are unaffected.")
    else:
        print(f"roistats columns match the standard letters "
              f"A-{max(letters, key=letter_index)}.")
    print(f"roistats rows: {len(roistats)}")
    if "ndbi_unbiased" in roistats.columns:
        v = roistats["ndbi_unbiased"].iloc[0]
        print(f"ndbi_unbiased (U): {v if v != NODATA else 'n/a (no pixel above threshold)'}")
    if "raoq_input" in roistats.columns:
        print(f"raoq_input (Y): {roistats['raoq_input'].iloc[0]}")
    else:
        print("NOTE: no raoq_input column (WF01a <= v2.1): Rao's Q is multi-band, NOT the "
              "NDVI Rao's Q assumed by D_CORNERS.")
    if MESH_THR_COL in roistats.columns:
        print(f"MESH habitat threshold (AA): ndvi > {roistats[MESH_THR_COL].iloc[0]}")
    else:
        print("NOTE: no mesh_ndvi_threshold column (WF01a <= v2.2): MESH patches use the "
              "NDVI threshold D (often saturated: one patch ~ whole ROI).")

    year = MESH_YEAR or prefix_year
    if year is None:
        yrs = sorted(pd.to_datetime(roistats["date"]).dt.year.astype(str).unique())
        year = yrs[0] if len(yrs) == 1 else f"{yrs[0]}-{yrs[-1]}"
    return roistats, year, letters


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
        print("  NOTE: no GDAL_NODATA tag (WF01a <= V1.3 export): corners outside the ROI "
              "cannot be told apart from 'not in a patch'.")
    return patch_id, patch_area, meta


def build_mesh_context(tif_path, prefix, out_dir, roistats, year, letters):
    """Patch areas via np.unique (O(N log N)), top-k ranking, georef, MESH check."""
    patch_id, patch_area, meta = load_mesh_bands(tif_path)

    # outside = outside the ROI OR cloud / no data (-9999 since WF01a v2.2)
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

    site_label, site_tag = site_strings(center_lat, center_lon)
    map_title = MESH_MAP_TITLE_OVERRIDE or f"{MESH_PPSTAT} patch area - {site_label} {year}"
    class_title = MESH_CLASS_TITLE_OVERRIDE or f"{MESH_PPSTAT} patches - {site_label} {year}"
    map_png, class_png = png_paths(out_dir, tif_path.stem, MESH_PPSTAT, site_tag, "patches")

    row0 = roistats.iloc[0]
    mesh_thr, mesh_thr_col = mesh_threshold(roistats, row0)
    if "area_total_m2" in roistats.columns:
        roi_area_m2 = float(row0["area_total_m2"])
    else:
        roi_area_m2 = float((~outside).sum() * geo.sx * geo.sy)   # valid area (v2.2 files)
    mesh_raster_m2 = float((patch_area_m2 ** 2).sum() / roi_area_m2) if roi_area_m2 > 0 else np.nan
    mesh_rel_raster = mesh_raster_m2 / roi_area_m2 if roi_area_m2 > 0 else np.nan
    print(f"patches: {n_patches} (roistats: {row0.get('n_patches', 'n/a')}); "
          f"showing top {k_show}" + (f" + other ({n_patches - k_show})" if n_patches > k_show else ""))
    print(f"MESH from raster: {mesh_raster_m2 / 1e4:,.2f} ha, relative {mesh_rel_raster:.4f} "
          f"| roistats: {row0.get('mesh_raw_ha', float('nan')):,.2f} ha, "
          f"relative {row0[MESH_COL]:.4f}")

    return SimpleNamespace(
        tif_path=tif_path, stem=tif_path.stem, prefix=prefix, out_dir=out_dir,
        data_path=data_dir(), roistats=roistats, row0=row0, year=year, cols=letters,
        patch_id=patch_id, patch_area=patch_area, outside=outside, inpatch=inpatch,
        cls_img=cls_img, ids=ids, counts=counts, order=order, k_show=k_show,
        n_patches=n_patches, patch_area_m2=patch_area_m2,
        total_patch=float(patch_area_m2.sum()), area_ha=area_ha,
        roi_area_m2=roi_area_m2, mesh_raster_m2=mesh_raster_m2,
        mesh_thr=mesh_thr, mesh_thr_col=mesh_thr_col,
        geo=geo, cx=cx, cy=cy, center_lat=center_lat, center_lon=center_lon,
        map_title=map_title, class_title=class_title,
        map_png=map_png, class_png=class_png, grid_check=None,
    )


def check_alignment_mesh(prefix, m):
    """Value-based grid check of the MESH raster: pixel-CSV ndvi > T_mesh <-> patch_id > 0."""
    p = pixels_csv_path(prefix)
    if not p.is_file():
        print(f"MESH grid check skipped: {p.name} not found.")
        return None
    if m.mesh_thr is None:
        print("MESH grid check skipped: roistats has no mesh_ndvi_threshold (AA) or "
              "ndvi_threshold (D).")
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
    report_grid_check(f"MESH: patch_id > 0 vs ndvi > {T:g} ({m.mesh_thr_col})", res, p.name)
    return res


def _pct(a, total):
    return a / total * 100 if total > 0 else 0.0


def plot_mesh_map(m):
    """Patch-area map (log scale) + top-k patch-size bars (+ 'other'). K = 0 safe."""
    extent = m.geo.extent
    fig1, ax = plt.subplots(1, 2, figsize=(14, 6))

    bg = np.where(m.outside, np.nan, 0.0)
    ax[0].imshow(bg, cmap=ListedColormap([NONPATCH_COLOR]), extent=extent,
                 interpolation="nearest")
    if m.n_patches:
        cmap_cont = plt.get_cmap(AREA_CMAP).copy()
        cmap_cont.set_bad(NONPATCH_COLOR)
        a_min = float(m.patch_area_m2.min() / 1e4)
        a_max = float(m.patch_area_m2.max() / 1e4)
        if a_max <= a_min:
            a_max = a_min * 10
        im = ax[0].imshow(m.area_ha, cmap=cmap_cont, norm=LogNorm(vmin=a_min, vmax=a_max),
                          extent=extent, interpolation="nearest")
        fig1.colorbar(im, ax=ax[0], label="Patch area (ha, log scale)", shrink=0.8)
    else:
        ax[0].text(0.5, 0.5, "No patches in the ROI", transform=ax[0].transAxes,
                   ha="center", va="center", fontsize=11,
                   bbox=dict(facecolor="white", alpha=0.9, edgecolor="grey"))
    draw_rings(ax[0], m.cx, m.cy)
    draw_scalebar(ax[0], SCALEBAR_M)
    ax[0].ticklabel_format(style="plain", useOffset=False)
    ax[0].set_title(m.map_title)
    ax[0].set_xlabel("Easting (m)")
    ax[0].set_ylabel("Northing (m)")
    ax[0].legend(handles=[Patch(facecolor=NONPATCH_COLOR, edgecolor="k",
                                label="Not in a patch"),
                          Patch(facecolor=OUTSIDE_COLOR, edgecolor="k",
                                label="Outside ROI / cloud")],
                 loc="upper right", fontsize=7, framealpha=0.85)

    # Right panel: top-k patches + one "other" bar
    n_other = m.n_patches - m.k_show
    if m.n_patches:
        top = m.order[: m.k_show]
        names = [f"#{j + 1} (id {m.ids[i]})" for j, i in enumerate(top)]
        areas = list(m.patch_area_m2[top] / 1e4)
        colors = [MESH_HIST_COLOR] * len(top)
        if n_other:
            names.append(f"Other ({n_other} patches)")
            areas.append(float(m.patch_area_m2[m.order[m.k_show:]].sum() / 1e4))
            colors.append(OTHER_PATCH_COLOR)
        y = np.arange(len(names))[::-1]          # largest at the top, "other" at the bottom
        ax[1].barh(y, areas, color=colors, edgecolor="k")
        ax[1].set_yticks(y)
        ax[1].set_yticklabels(names, fontsize=8)
        ax[1].set_xscale("log")
        ax[1].set_xlabel("Patch area (ha, log scale)")
        ax[1].set_title(f"{MESH_PPSTAT}: largest {m.k_show} of {m.n_patches} patches")
    else:
        ax[1].text(0.5, 0.5, "No patches (no pixel above the MESH NDVI threshold)",
                   transform=ax[1].transAxes, ha="center", va="center")
        ax[1].set_axis_off()
    thr_line = (f"Habitat: NDVI > {m.mesh_thr:g}\n" if m.mesh_thr is not None else "")
    txt = (f"{thr_line}"
           f"MESH = {m.row0.get('mesh_raw_ha', m.mesh_raster_m2 / 1e4):,.1f} ha\n"
           f"MESH relative = {m.row0[MESH_COL]:.3f}\n"
           f"ROI area (A_total) = {m.roi_area_m2 / 1e4:,.1f} ha\n"
           f"Patches = {m.n_patches}")
    ax[1].text(0.97, 0.03, txt, transform=ax[1].transAxes, ha="right", va="bottom",
               fontsize=9, bbox=dict(facecolor="white", alpha=0.9, edgecolor="grey"))

    fig1.tight_layout()
    fig1.savefig(m.map_png, dpi=200, bbox_inches="tight")
    print("Saved:", m.map_png)
    show_and_close(fig1)


def plot_mesh_patches(m):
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

    fig2, ax2 = plt.subplots(figsize=(9, 7))
    ax2.imshow(np.ma.masked_invalid(m.cls_img), cmap=cmap_cls, norm=norm,
               extent=m.geo.extent, interpolation="nearest")
    draw_rings(ax2, m.cx, m.cy)
    draw_scalebar(ax2, SCALEBAR_M)
    ax2.ticklabel_format(style="plain", useOffset=False)
    ax2.set_title(m.class_title)
    ax2.set_xlabel("Easting (m)")
    ax2.set_ylabel("Northing (m)")
    ax2.legend(
        handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(colors, labels)]
        + [Patch(facecolor=OUTSIDE_COLOR, edgecolor="k", label="Outside ROI / cloud")],
        loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8,
        title=f"{MESH_PPSTAT} patch (area, % of patch area)", title_fontsize=8,
    )

    fig2.tight_layout()
    fig2.savefig(m.class_png, dpi=200, bbox_inches="tight")
    print("Saved:", m.class_png)
    show_and_close(fig2)


def print_mesh_summary(m):
    n_valid = int((~m.outside).sum())
    n_in = int(m.inpatch.sum())
    share = n_in / n_valid * 100 if n_valid else 0.0
    print(f"{MESH_PPSTAT}: valid pixels inside ROI (no cloud): {n_valid:,} of "
          f"{m.patch_id.size:,}; in a patch: {n_in:,} ({share:.1f}%)")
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
    csv_path = m.out_dir / f"{m.stem}.csv"
    df.to_csv(csv_path, index=False)
    print(f"rows: {len(df):,}  ->  saved table to {csv_path}")
    return csv_path


def run_mesh_part(prefix, prefix_year):
    banner(f"PART B  |  {MESH_PPSTAT}  |  {prefix}")
    dp, tif_path, roistats_path = find_mesh_inputs(prefix)
    out_dir = make_out_dir(dp, MESH_PPSTAT)
    roistats, year, letters = load_roistats(roistats_path, prefix_year)

    write_tags(tif_path, out_dir)
    m = build_mesh_context(tif_path, prefix, out_dir, roistats, year, letters)
    if GRID_CHECK:
        m.grid_check = check_alignment_mesh(prefix, m)
    plot_mesh_map(m)
    plot_mesh_patches(m)
    print_mesh_summary(m)
    export_mesh_csv(m)
    return m


# %%
#=================================================
# PART C FUNCTIONS: VIBE INDEX = m * f^2 * (1/A)^exponent * d   (continuous d)
#=================================================
def ask_growing_weeks():
    while True:
        try:
            s = input(f"\nEnter the number of active growing weeks (1-{WEEKS_PER_YEAR}): ")
        except EOFError:
            sys.exit("No input available. Set GROWING_WEEKS in the parameters cell.")
        try:
            w = int(s.strip())
        except ValueError:
            print(f"  '{s}' is not a whole number. Try again.")
            continue
        if 1 <= w <= WEEKS_PER_YEAR:
            return w
        print(f"  {w} is outside 1-{WEEKS_PER_YEAR}. Try again.")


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


def _norm_setting(v):
    """Comparable text of a roistats setting: 0.25 -> '0p25', 1.0 -> '1', 'Valid' -> 'valid'."""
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


def get_d_limits(row0, columns):
    """
    Reference limits (P5, P95) for MESH and Rao's Q, in this order:
      1) D_MESH_LIMITS + D_RAOQ_LIMITS (config)
      2) frozen JSON file for THIS run's settings
      3) pooled *_roistats.csv under D_REF_ROOT, only runs with the SAME settings,
         duplicates removed by resolved path and content; frozen to the JSON
         ONLY if D_REF_FREEZE = True
      4) D_PROVISIONAL_LIMITS (warning, not frozen)
    """
    settings = run_settings(row0, columns)
    tag = "-".join(settings[c] for c in D_REF_MATCH_COLUMNS)
    root = Path(D_REF_ROOT).expanduser() if D_REF_ROOT else data_dir().parent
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
                print(f"WARNING: frozen file {lim_file.name} has no settings record "
                      "(WF01b <= v2.2); used as given by D_REF_LIMITS_FILE.")
            return dict(mesh=chk("MESH", js["mesh"]), raoq=chk("RAOQ", js["raoq"]),
                        source=f"frozen file {lim_file}", settings=tag)

    # --- pool: dedupe by resolved full path, then by identical content
    found = sorted(root.glob(D_REF_GLOB))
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

    mesh_v, raoq_v, used, n_other, n_bad = [], [], [], 0, 0
    for p in files:
        try:
            df = pd.read_csv(p)
        except (ValueError, OSError, pd.errors.ParserError):
            n_bad += 1
            continue
        if MESH_COL not in df.columns or RAOQ_COL not in df.columns:
            n_bad += 1
            continue
        keep = np.array([run_settings(r, df.columns) == settings for _, r in df.iterrows()],
                        dtype=bool)
        if not keep.any():
            n_other += 1
            continue
        mesh_v.extend(df.loc[keep, MESH_COL].tolist())
        raoq_v.extend(df.loc[keep, RAOQ_COL].tolist())
        used.append(p)
    mesh_v, raoq_v = _valid(mesh_v), _valid(raoq_v)
    n_val = min(mesh_v.size, raoq_v.size)
    print(f"d reference pool {root / D_REF_GLOB}: {len(found)} file(s) found, {n_dup} "
          f"duplicate(s) removed, {n_other} with other settings, {n_bad} unusable, "
          f"{len(used)} used ({n_val} values)")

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
                    glob=str(root / D_REF_GLOB),
                    created=datetime.now().isoformat(timespec="seconds"),
                    files=[str(p) for p in used]), indent=2))
                src = (f"pooled P{lo_p}/P{hi_p} of {len(used)} roistats files, "
                       f"FROZEN to {lim_file}")
            else:
                src = (f"pooled P{lo_p}/P{hi_p} of {len(used)} roistats files "
                       "(NOT frozen; set D_REF_FREEZE = True once the set is complete)")
                print("NOTE: pooled d limits are not frozen and will change when dates / "
                      "sites are added.")
            return dict(mesh=mesh_lim, raoq=raoq_lim, source=src, settings=tag)

    print(f"WARNING: only {n_val} comparable reference values found under "
          f"{root / D_REF_GLOB} (need {D_REF_MIN_N}). Using PROVISIONAL limits "
          f"{D_PROVISIONAL_LIMITS} (not frozen). Set D_MESH_LIMITS / D_RAOQ_LIMITS or "
          "add more dates/sites with the same settings, then re-run.")
    return dict(mesh=chk("MESH", D_PROVISIONAL_LIMITS["mesh"]),
                raoq=chk("RAOQ", D_PROVISIONAL_LIMITS["raoq"]),
                source="PROVISIONAL (D_PROVISIONAL_LIMITS)", settings=tag)


VIBE_COMPONENT_SCHEMA = [   # (column, description) -> letter from position
    ("date", "acquisition date (roistats A)"),
    ("Lat", "ROI centre latitude (CENTER_LON_LAT)"),
    ("Lon", "ROI centre longitude (CENTER_LON_LAT)"),
    ("m", "ratio_gt_<T>_to_total (roistats G)"),
    ("growing_weeks", "active growing weeks"),
    ("f", "growing_weeks / 52"),
    ("A", "ndvi_unbiased (roistats H)"),
    ("exponent", "A exponent from A_EXPONENT_BINS"),
    ("inv_A", "1 / A"),
    ("inv_A_pow", "(1 / A) ^ exponent"),
    ("mesh_relative", "roistats J"),
    ("raoq_roi", "roistats I (Rao's Q of NDVI from WF01a v2.2)"),
    ("mesh_lo", "MESH reference lower limit (P5)"),
    ("mesh_hi", "MESH reference upper limit (P95)"),
    ("raoq_lo", "Rao's Q reference lower limit (P5)"),
    ("raoq_hi", "Rao's Q reference upper limit (P95)"),
    ("mesh_scaled", "MESH rescaled 0-1 between the limits"),
    ("raoq_scaled", "Rao's Q rescaled 0-1 between the limits"),
    ("d", "continuous d (bilinear between D_CORNERS, monotonic)"),
    ("d_legacy_split", "v2.0 d (v2.0 corners, 0.5 split; comparison only)"),
    ("d_limits_source", "where the reference limits came from"),
    ("VIBE-Index", "m * f^2 * (1/A)^exponent * d"),
    ("d_ref_settings", "run settings used to select the d reference pool"),
]


def run_vibe(m):
    """PART C -> <DATA_DIR>/VIBE-Index."""
    banner("PART C  |  VIBE INDEX")
    roistats = m.roistats
    m_col = m.cols["G"]
    vibe_dir = m.data_path / VIBE_DIR_NAME
    vibe_dir.mkdir(parents=True, exist_ok=True)

    weeks = ask_growing_weeks() if GROWING_WEEKS is None else int(GROWING_WEEKS)
    if not 1 <= weeks <= WEEKS_PER_YEAR:
        raise ValueError(f"GROWING_WEEKS must be 1-{WEEKS_PER_YEAR}, got {weeks}")
    f_val = weeks / WEEKS_PER_YEAR
    print(f"growing weeks = {weeks}  ->  f = {weeks}/{WEEKS_PER_YEAR} = {f_val:.4f}")
    print(f"m column (G): {m_col}")

    lims = get_d_limits(m.row0, roistats.columns)
    print(f"d reference limits ({lims['source']}):\n"
          f"  MESH  {lims['mesh'][0]:.5f} - {lims['mesh'][1]:.5f}\n"
          f"  RaoQ  {lims['raoq'][0]:.5f} - {lims['raoq'][1]:.5f}")

    lat = float(CENTER_LON_LAT[1]) if CENTER_LON_LAT is not None else round(m.center_lat, LATLON_DECIMALS)
    lon = float(CENTER_LON_LAT[0]) if CENTER_LON_LAT is not None else round(m.center_lon, LATLON_DECIMALS)

    records = []
    for _, r in roistats.iterrows():
        mm = float(r[m_col])
        A = float(r[A_COL])
        mesh = float(r[MESH_COL])
        rao = float(r[RAOQ_COL])
        ex = a_exponent(A)
        d_legacy = D_CORNERS_V20[(high_low(mesh), high_low(rao))]
        missing = [n for n, v in (("m", mm), ("A", A), ("MESH", mesh), ("RaoQ", rao))
                   if not np.isfinite(v) or v == NODATA]
        d, mesh_s, rao_s, inv_A_pow, vibe = (np.nan,) * 5
        if missing:
            print(f"WARNING {r['date']}: no value for {missing}; VIBE-Index set to NaN.")
        else:
            d, mesh_s, rao_s = d_continuous(mesh, rao, lims["mesh"], lims["raoq"])
            if np.isnan(ex):
                print(f"WARNING {r['date']}: {A_COL} = {A:.4f} is outside every A bin "
                      f"(0.2-1.0); VIBE-Index set to NaN.")
            else:
                inv_A_pow = (1.0 / A) ** ex
                vibe = mm * f_val ** 2 * inv_A_pow * d
        if "mesh_total_area" in roistats.columns and str(r["mesh_total_area"]).lower() != "valid":
            print(f"WARNING {r['date']}: mesh_total_area = '{r['mesh_total_area']}'")
        if "raoq_input" in roistats.columns and str(r["raoq_input"]).lower() != "ndvi":
            print(f"WARNING {r['date']}: raoq_input = '{r['raoq_input']}' (D_CORNERS assume "
                  "the NDVI Rao's Q).")
        inv_A = (1.0 / A) if A not in (0, NODATA) else np.nan
        records.append({
            "date": r["date"], "Lat": lat, "Lon": lon, "m": mm,
            "growing_weeks": weeks, "f": f_val, "A": A, "exponent": ex,
            "inv_A": inv_A, "inv_A_pow": inv_A_pow,
            "mesh_relative": mesh, "raoq_roi": rao,
            "mesh_lo": lims["mesh"][0], "mesh_hi": lims["mesh"][1],
            "raoq_lo": lims["raoq"][0], "raoq_hi": lims["raoq"][1],
            "mesh_scaled": mesh_s, "raoq_scaled": rao_s, "d": d,
            "d_legacy_split": d_legacy, "d_limits_source": lims["source"],
            "VIBE-Index": vibe, "d_ref_settings": lims["settings"],
        })
        print(f"\n{r['date']}:\n"
              f"  m = {mm:.4f}   f = {f_val:.4f} (f^2 = {f_val ** 2:.4f})\n"
              f"  A = {A:.4f}  exponent = {ex}  (1/A)^exponent = {inv_A_pow:.4f}\n"
              f"  MESH {mesh:.4f} -> {mesh_s:.3f}, RaoQ {rao:.4f} -> {rao_s:.3f}  ->  "
              f"d = {d:.4f}  (legacy split d = {d_legacy})\n"
              f"  VIBE Index = {vibe:.6f}")

    cols = [c for c, _ in VIBE_COMPONENT_SCHEMA]
    vibe_all = pd.DataFrame(records)[cols]
    vibe_df = vibe_all[["date", "Lat", "Lon", "VIBE-Index"]].copy()
    vibe_df["VIBE-Index"] = vibe_df["VIBE-Index"].round(6)

    vibe_csv = vibe_dir / f"{m.prefix}_VIBE-Index.csv"
    comp_csv = vibe_dir / f"{m.prefix}_VIBE-Index_components.csv"
    key_csv = vibe_dir / f"{m.prefix}_VIBE-Index_column_key.csv"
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
    print(f"\nSaved VIBE Index to {vibe_csv}")
    print(f"Saved components to {comp_csv}")
    print(f"Saved column key to {key_csv}")
    print("All outputs in:", vibe_dir)
    return vibe_df, vibe_dir


# %%
#=================================================
# RUN 0: RUN PREFIX + PREFLIGHT (run this cell before A, B, C)
#=================================================
PREFIX = resolve_prefix()
RUN_YEAR = PPSTAT_YEAR or year_from_prefix(PREFIX)
print(f"Run prefix: {PREFIX}   year: {RUN_YEAR}")
preflight(PREFIX)


# %%
#=================================================
# RUN A: PER-PIXEL STATISTICS  -> GeospatialDisplays+Data_<PPSTAT>
#=================================================
ppstat_results = {}
if RUN_PPSTATS:
    for _job in PPSTAT_JOBS:
        _src = ppstat_source(_job, PREFIX)
        if _src is None:
            print(f"\nSkipping {_job['PPSTAT']}: no input found (OPTIONAL job).")
            continue
        ppstat_results[_job["PPSTAT"]] = run_ppstat_job(_job, PREFIX, RUN_YEAR, src=_src)


# %%
#=================================================
# RUN B: MESH GRAPHICS  -> GeospatialDisplays+Data_MESH
#=================================================
mesh_ctx = run_mesh_part(PREFIX, year_from_prefix(PREFIX)) if RUN_MESH_VIBE else None


# %%
#=================================================
# RUN C: VIBE INDEX  -> VIBE-Index
#=================================================
vibe_result, vibe_dir = run_vibe(mesh_ctx) if RUN_MESH_VIBE else (None, None)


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
    print(f"{_name:>6}: {_c.out_dir}   (source: {_c.source_desc}; {_gc_txt(_c.grid_check)})")
if mesh_ctx is not None:
    print(f"{MESH_PPSTAT:>6}: {mesh_ctx.out_dir}   ({_gc_txt(mesh_ctx.grid_check)})")
if vibe_dir is not None:
    print(f"{'VIBE':>6}: {vibe_dir}")
