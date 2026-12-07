#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 28 Nov 2026
Modified: 05 Dec 2028  
Authors : bruce-vdb, claude

-----------------------------------------------------------------------------
RL_WF01a_v2.3.py  <== short name
RL_WF01a_PULL-sentinel2_SELECT-date_CALC-ndvi+ndbi+vbstats_BUILD-csv+png+html_v2.3.py
-----------------------------------------------------------------------------
  1. SEARCH   COPERNICUS/S2_SR_HARMONIZED for every acquisition date that
              covers the ROI between START_DATE and END_DATE. For each date
              the table shows: number of tiles, scene cloud %, % of the ROI
              covered, and % of the ROI that is clear (active cloud mask).
  2. PAUSE    The script stops and asks for ONE date (type the date or its
              row number). Set SELECTED_DATE in the configuration to skip
              the prompt.
  3. EXTRACT  Bands B2, B3, B4, B5, B6, B7, B8, B8A, B11 for that date (all
              tiles of that date mosaicked, cloud mask, reflectance 0-1).
              Cloud mask: CLOUD_MASK_METHOD = "csplus" (Cloud Score+, cs_cdf)
              or "scl" (legacy SCL classes, V1.3 behaviour).
  4. PPSTATS  (per-pixel statistics)
              ndvi = (B8 - B4) / (B8 + B4)
              ndbi = (B11 - B8A) / (B11 + B8A)     (Normalized Difference Built-up Index)
              raoq = Rao's Q of NDVI: mean pairwise distance |ndvi_i - ndvi_j|
                     over all pixel pairs of a (2r+1) x (2r+1) moving window
                     (3x3 by default). Raw NDVI, NO rescaling, so the values are
                     comparable across dates, sites and other studies.
  5. ROISTATS (Region-of-Interest statistics)
              i)   Rao's Q for the ROI           = mean of the raoq ppstat
              ii)  RAW effective mesh size       = sum(a_i^2) / A_total   (m2, ha)
              iii) RELATIVE effective mesh size  = MESH_raw / A_total     (0-1)
                   patches a_i = connected pixels with ndvi > MESH_NDVI_THRESHOLD
                   (v2.3: own MESH habitat threshold, default 0.60)
              iv)  Unbiased (true) ROI NDVI      = (mean NIR - mean Red) /
                   (mean NIR + mean Red) using ONLY pixels with
                   ndvi > NDVI_THRESHOLD
              v)   Unbiased (true) ROI NDBI      = (mean B11 - mean B8A) /
                   (mean B11 + mean B8A) using ONLY pixels with
                   ndbi > NDBI_THRESHOLD   (same method as iv)
  6. EXPORTS  (all into ONE folder on the Desktop)
        <prefix>_ndvi_classes+histogram.png  binned NDVI map + histogram
        <prefix>_RGB.png                     true colour image of the ROI
        <prefix>_pixels.csv                  x, y (UTM metres, PIXEL CENTRES),
                                             B2..B8A, B11, ndvi, raoq, ndbi
                                             letters: A x, B y, C-K B2..B11,
                                             L ndvi, M raoq, N ndbi
        <prefix>_roistats.csv                one row, columns A..AA (see ROISTATS_SCHEMA)
        <prefix>_csv_column_key.csv          file, letter, column, description
        <prefix>_grid_check.csv              value-based alignment of every .tif
                                             with the pixel CSV (RUN_GRID_CHECK)
        <prefix>_map.html                    interactive map
        <prefix>_ndvi.tif, <prefix>_raoq.tif, <prefix>_ndbi.tif
                                             (optional, EXPORT_GEOTIFFS), noData = -9999
        <prefix>_mesh_patches.tif            (optional, EXPORT_MESH_TIF) 2 bands:
                                             1 = patch_id (1 = largest patch, 0 = no patch)
                                             2 = patch_area_m2
                                             0     = valid pixel inside the ROI, not in a patch
                                                     (ndvi <= MESH_NDVI_THRESHOLD)
                                             -9999 = outside the ROI OR masked
                                                     (cloud / no data)  (GDAL_NODATA)
        dates_available_<start>_<end>.csv    the search table

     Folder:  <DESKTOP_DIR>/SENTINEL2_<LON,LAT>_<DATE>
     Prefix:  <EXPORT_PREFIX_BASE>_<YYYYMMDD>   e.g. UMA_S2_20220104

V2.3 changes (vs V2.2)
  * MESH    own habitat threshold MESH_NDVI_THRESHOLD (default 0.60):
            patches = connected pixels with ndvi > MESH_NDVI_THRESHOLD.
            NDVI_THRESHOLD (0.25) still drives m (G), A (H), the classes and
            the counts. With 0.25, ~97 % of the valid ROI was "habitat" and
            formed ONE 8-connected patch -> MESH_rel ~ (habitat share)^2,
            i.e. no fragmentation signal (MESH saturated).
  * MESH    mesh_patches.tif rasterisation fixed: polygon holes were filled
            (non-habitat pixels inside a patch painted with that patch id) and
            nested patches could take the id of the enclosing patch. Now
            patch_id = max id (innermost = smaller polygon), patch_area_m2 =
            min area (same polygon), and every non-habitat pixel is forced to
            0. The tif now agrees with the roistats MESH and the pixel CSV.
  * ROISTATS one column APPENDED (A..Z unchanged): AA mesh_ndvi_threshold.
            J, P, Q, R refer to the MESH habitat (ndvi > AA).
  * CHECK   grid check of mesh_patches: ndvi > MESH_NDVI_THRESHOLD <-> patch_id > 0.

V2.2 changes (vs V2.1)
  * RAOQ    Rao's Q is computed from NDVI ONLY (single band, d_ij = |ndvi_i -
            ndvi_j|), 3x3 moving window kept (RAOQ_RADIUS_PX = 1). No 0-1
            rescale, so no scene-dependent scaling: values are comparable
            across runs. RAOQ_BANDS, RAOQ_NORMALIZE, RAOQ_NORM_MODE, RAOQ_PCT*,
            RAOQ_LIMITS_CSV, RAOQ_FIXED_LIMITS and <prefix>_raoq_norm_limits.csv
            are removed. ROISTATS O (raoq_normalized) is kept for stable
            letters and is always "False".
  * MESH    cloud-masked (and no-data) pixels inside the ROI are written as
            -9999 in mesh_patches.tif (was 0 = "not in a patch").
  * ROISTATS two columns APPENDED (A..X unchanged): Y raoq_input ("ndvi"),
            Z mesh_connectivity (8 or 4). WF01b v2.3 uses them to pool only
            comparable runs for its d reference limits.
  * CHECK   value-based grid check (RUN_GRID_CHECK): the pixel-CSV values are
            compared with every downloaded .tif at the same x/y (ndvi, raoq,
            ndbi; mesh_patches as ndvi > T <-> patch_id > 0), including all
            whole-pixel shifts of +-1, so half-pixel AND whole-pixel offsets
            are detected; all .tif files must share the same pixel centres.
  * DOCS    pixel-CSV letters corrected (see V2.1 note below).

V2.1 changes (vs V2.0)
  * B11     B11 (SWIR-1, native 20 m) is extracted (BANDS) and written to
            <prefix>_pixels.csv; column descriptions give each band's native
            resolution.
  * NDBI    new ppstat ndbi = (B11 - B8A) / (B11 + B8A) (B8A and B11 are both
            native 20 m). Written as the LAST column of <prefix>_pixels.csv
            and exported as <prefix>_ndbi.tif (same 10 m grid, noData -9999).
            NDBI layer added to the HTML map.
            NB: the pixel-CSV letters DID change in V2.1: B11 is inserted after
            B8A, so (vs V2.0) ndvi moved from K to L and raoq from L to M; ndbi
            is N. WF01b reads columns by NAME, so nothing breaks. The ROISTATS
            letters A..T are unchanged.
  * ROISTATS four columns APPENDED after T (A..T unchanged):
            U ndbi_unbiased, V ndbi_threshold, W n_px_ndbi_gt_<T>,
            X ndbi_mean_gt_<T>. ndbi_unbiased is computed exactly like
            ndvi_unbiased: ratio of unweighted band means over the pixels
            above the threshold (NDBI_THRESHOLD, default 0.0).
  * (V2.1 used a 9-band Rao's Q incl. B11; superseded by the NDVI Rao's Q of V2.2.)

V2.0 changes (vs V1.3)  -- review action items
  * NODATA  all GeoTIFF exports use formatOptions {"noData": GEOTIFF_NODATA}
            (-9999), written as the GDAL_NODATA tag.
  * GRID    one explicit 10 m grid (crsTransform [10,0,0,0,-10,0], edges on
            multiples of 10 m) for sample(), the Rao's Q reprojection and
            every export. Pixel-CSV x/y are snapped server-side to the 10 m
            PIXEL CENTRE: floor(coord / 10) * 10 + 5.
  * CLOUDS  CLOUD_MASK_METHOD = "csplus" links Cloud Score+
            (GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED, bands cs and cs_cdf)
            and keeps pixels with cs_cdf >= CS_PLUS_THRESHOLD (0.60).
  * POLLING a failed / cancelled export no longer stops the script.
  * LETTERS one ROISTATS_SCHEMA: letter = spreadsheet column position in
            <prefix>_roistats.csv. A column key file is written.

Method notes
  * B5, B6, B7, B8A, B11 are native 20 m and are resampled to the 10 m grid
    (nearest neighbour by default; RESAMPLE_20M = "bilinear" for smooth).
    NDVI (and so Rao's Q) uses only native 10 m bands (B4, B8).
  * Rao's Q input (NDVI) is reprojected to the 10 m grid BEFORE the moving
    window. Pixels whose window contains a masked pixel are masked (empty
    raoq cell). Range for a 3x3 window: 0 .. 80/81 (about 0.99).
  * MESH uses reduceToVectors (no patch-size limit). Patches are cut at the
    ROI boundary. A_total = valid ROI area (MESH_TOTAL_AREA = "roi" -> circle).
    MESH habitat = ndvi > MESH_NDVI_THRESHOLD (keep it FIXED across dates and
    sites; if one patch holds > 90 % of A_total, MESH is saturated).
  * NDVI classes: class i holds EDGES[i] < ndvi <= EDGES[i+1], i.e. (a, b],
    the same rule as ndvi.gt(threshold) and as WF01b.
  * NDBI: high values = built-up OR bare soil / rock (SWIR > NIR); the
    threshold selects those pixels the same way NDVI_THRESHOLD selects
    vegetation.

  NB
    * The script PAUSES after the date search (set SELECTED_DATE to skip).
    * Raise TILE_SCALE if exports fail with "User memory limit exceeded".
    * To redraw the PNG / redo the grid check from existing files without
      re-exporting: set SELECTED_DATE, RUN_EXPORT = False and RUN_DOWNLOAD = False.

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

  3. Run:  python3 RL_WF01a_v2.3.py   (or cell by cell in Spyder)

  4. Clean the bucket:
 <<< bash
     gcloud storage ls -l --recursive gs://ag-remote-bucket01/

     gcloud storage rm gs://ag-remote-bucket01/*.tif &&
     gcloud storage rm gs://ag-remote-bucket01/*.csv
>>>

"""
# %%
import json
import os
import sys
import time
import urllib.request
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

# ---- Date selection ---------------------------------------------------------
SELECTED_DATE = None         # None = ask at run time; or e.g. "2022-01-04"

# ---- Bands, cloud mask, export grid ------------------------------------------
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11"]
APPLY_CLOUD_MASK = True

CLOUD_MASK_METHOD = "csplus"    # "csplus" = Cloud Score+ (recommended) vs "scl" = legacy

# -- legacy SCL option ("scl"): used only when CLOUD_MASK_METHOD = "scl"
# SCL classes REMOVED: 0 no data, 1 saturated/defective, 3 cloud shadow,
# 8 cloud medium prob, 9 cloud high prob, 10 thin cirrus, 11 snow/ice
MASK_SCL_CLASSES = [0, 1, 3, 8, 9, 10, 11]
LIST_CLOUD_MAX = 60          # scene CLOUDY_PIXEL_PERCENTAGE limit (scl mode: listing AND mosaic)

# -- Cloud Score+ option ("csplus")
CS_PLUS_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CS_PLUS_BAND = "cs_cdf"      # "cs_cdf" (recommended) or "cs"
CS_PLUS_THRESHOLD = 0.60     # keep pixels with cs_cdf >= threshold (usual range 0.50-0.65)
CSPLUS_SCENE_CLOUD_MAX = 100 # 100 = NO scene-level filter (every tile of the date is used)

RESAMPLE_20M = None          # None (nearest) | "bilinear" | "bicubic"

EXPORT_CRS = "EPSG:32614"    # WGS 84 / UTM zone 14N (metres)
EXPORT_SCALE = 10            # metres
GEOTIFF_NODATA = -9999       # written for masked pixels in every exported GeoTIFF
TILE_SCALE = 8               # memory head-room for sample/reduceRegion/reduceToVectors

# ---- Per-pixel and ROI statistics --------------------------------------------
NDVI_THRESHOLD = 0.25        # pixels with ndvi <= threshold are excluded / non-habitat
                             # (m, A, classes, counts)
MESH_NDVI_THRESHOLD = 0.60   # v2.3: MESH habitat = ndvi > this (patches for MESH only).
                             # Keep FIXED across dates / sites (WF01b pools d limits by it).
                             # 0.25 made ~97 % of the ROI one patch (MESH saturated).
NDBI_BANDS = ("B11", "B8A")  # (SWIR-1, narrow NIR): ndbi = (B11 - B8A) / (B11 + B8A)
NDBI_THRESHOLD = 0.0         # ndbi_unbiased uses ONLY pixels with ndbi > threshold
                             # (built-up / bare); -1.0 = all valid pixels
RAOQ_INPUT = "ndvi"          # Rao's Q is computed on raw NDVI only (fixed; roistats Y)
RAOQ_RADIUS_PX = 1           # 1 -> 3x3 window (keep 1 for comparability)
MESH_EIGHT_CONNECTED = True  # True = 8-neighbour patches, False = 4-neighbour
MESH_TOTAL_AREA = "valid"    # "valid" = unmasked ROI area | "roi" = circle area

# ---- Value-based grid check (pixel CSV vs every downloaded .tif) -------------
RUN_GRID_CHECK = True        # needs tifffile + imagecodecs (skipped with a message if missing)
GRID_CHECK_TOL = 1e-4        # |tif - csv| <= tol * max(1, |csv|)  (float32 vs CSV text)
GRID_CHECK_MIN_AGREE = 0.999 # share of CSV pixels that must agree at the nominal position

# ---- Graphics -----------------------------------------------------------------
SITE_NAME = "UMA"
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
FIG_SIZE = (20, 10)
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
EXPORT_PREFIX_BASE = "UMA_S2"
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "SENTINEL2"

EXPORT_GEOTIFFS = True       # ndvi.tif, raoq.tif, ndbi.tif
EXPORT_MESH_TIF = True
EXPORT_RGB = True
MAKE_MAP = True
RUN_EXPORT = True
RUN_DOWNLOAD = True
EXPORT_TIMEOUT_S = 45 * 60
POLL_EVERY_S = 15

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert {"B4", "B8"} <= set(BANDS), "BANDS must contain B4 and B8 for NDVI."
assert set(NDBI_BANDS) <= set(BANDS), "BANDS must contain B11 and B8A for NDBI."
assert RAOQ_INPUT == "ndvi", "v2.2 computes Rao's Q on NDVI only."
assert int(RAOQ_RADIUS_PX) >= 1, "RAOQ_RADIUS_PX must be >= 1 (1 = 3x3)."
assert len(LABELS) == len(COLORS) == len(EDGES) - 1, "EDGES / LABELS / COLORS mismatch."
assert NDVI_THRESHOLD in EDGES, "Put NDVI_THRESHOLD in EDGES so the map shows the excluded class."
assert -1.0 < MESH_NDVI_THRESHOLD < 1.0, "MESH_NDVI_THRESHOLD must be in (-1, 1)."
assert -1.0 <= NDBI_THRESHOLD < 1.0, "NDBI_THRESHOLD must be in [-1, 1)."
assert MESH_TOTAL_AREA in ("valid", "roi")
assert CLOUD_MASK_METHOD in ("csplus", "scl")
assert CS_PLUS_BAND in ("cs", "cs_cdf")
assert 0.0 < CS_PLUS_THRESHOLD < 1.0
assert 0.0 < GRID_CHECK_MIN_AGREE <= 1.0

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
# PAUSE: USER SELECTS ONE DATE
# =============================================================================
available = dates_df["date"].tolist()

if SELECTED_DATE is None:
    print("\nPick ONE date (a high roi_clear_pct is best).")
    while True:
        entry = input("Enter a date (YYYY-MM-DD) or row number, or q to quit: ").strip()
        if entry.lower() in ("q", "quit", "exit"):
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

# %%
# =============================================================================
# OUTPUT FOLDER  (single folder for ALL local outputs and downloads)
# =============================================================================
EXPORT_PREFIX = f"{EXPORT_PREFIX_BASE}_{SELECTED_DATE.replace('-', '')}"
folder_name = f"{FOLDER_PREFIX}_{ROI_LON_LAT[0]},{ROI_LON_LAT[1]}_{SELECTED_DATE}"
OUTPUT_DIR = DESKTOP_DIR / folder_name
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MAP_HTML = OUTPUT_DIR / f"{EXPORT_PREFIX}_map.html"
PLOT_PNG = OUTPUT_DIR / f"{EXPORT_PREFIX}_ndvi_classes+histogram.png"
RGB_PNG = OUTPUT_DIR / f"{EXPORT_PREFIX}_RGB.png"
PIXELS_CSV = OUTPUT_DIR / f"{EXPORT_PREFIX}_pixels.csv"
ROISTATS_CSV = OUTPUT_DIR / f"{EXPORT_PREFIX}_roistats.csv"
COLUMN_KEY_CSV = OUTPUT_DIR / f"{EXPORT_PREFIX}_csv_column_key.csv"
GRID_CHECK_CSV = OUTPUT_DIR / f"{EXPORT_PREFIX}_grid_check.csv"

dates_df.to_csv(OUTPUT_DIR / f"dates_available_{START_DATE}_{END_DATE}.csv", index_label="row")
print("Output folder:", OUTPUT_DIR)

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
# PPSTAT 1: NDVI
# =============================================================================
ndvi = bands_img.normalizedDifference(["B8", "B4"]).rename("ndvi")
veg = ndvi.gt(NDVI_THRESHOLD)            # 1 = kept (ndvi > T), 0 = excluded (ndvi <= T)
habitat = ndvi.gt(MESH_NDVI_THRESHOLD)   # v2.3: MESH habitat (ndvi > T_mesh)

# %%
# =============================================================================
# PPSTAT 2: NDBI  (Normalized Difference Built-up Index, B11 & B8A)
# =============================================================================
NDBI_SWIR, NDBI_NIR = NDBI_BANDS
ndbi = bands_img.normalizedDifference([NDBI_SWIR, NDBI_NIR]).rename("ndbi")
built = ndbi.gt(NDBI_THRESHOLD)          # 1 = built-up / bare (ndbi > T_ndbi), 0 = not

# %%
# =============================================================================
# PPSTAT 3: RAO'S Q OF NDVI (moving window, |ndvi_i - ndvi_j|)
# =============================================================================
def compute_raos_q(image, band_names, radius_px):
    """
    Rao's Q per pixel = mean of all N^2 pairwise Euclidean distances between
    the band vectors of the N = (2r+1)^2 pixels in a square window.
    v2.2 calls it with ONE band (NDVI), so d_ij = |ndvi_i - ndvi_j|.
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
print(f"Rao's Q: input = raw NDVI (no rescale), window {_w}x{_w}, "
      f"distance |ndvi_i - ndvi_j|, range 0 .. {(_w * _w - 1) / (_w * _w) * (2 if _w == 3 else 1):.3f}"
      if _w == 3 else
      f"Rao's Q: input = raw NDVI (no rescale), window {_w}x{_w}, distance |ndvi_i - ndvi_j|")

# Fix the grid BEFORE the window so radius = 10 m pixels; clip only afterwards
raoq = compute_raos_q(ndvi.reproject(export_proj), ["ndvi"], RAOQ_RADIUS_PX)

# %%
# =============================================================================
# ROISTATS: counts, unbiased NDVI + NDBI, Rao's Q (ROI), raw + relative MESH
# =============================================================================
T = NDVI_THRESHOLD
TM = MESH_NDVI_THRESHOLD
TB = NDBI_THRESHOLD
NODATA = -9999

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

# --- unbiased NDVI: ratio of the band means over ndvi > T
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

# --- unbiased NDBI: SAME method, ratio of the band means over ndbi > T_ndbi
built_means = (
    ee.Image.cat([bands_img.select([NDBI_SWIR, NDBI_NIR]), ndbi])
    .updateMask(built)
    .reduceRegion(reducer=ee.Reducer.mean().unweighted(), **RR)
)
swir_bar = ee.Number(built_means.get(NDBI_SWIR))
nir8a_bar = ee.Number(built_means.get(NDBI_NIR))
ndbi_unbiased = ee.Number(ee.Algorithms.If(
    n_ndbi_high.gt(0), swir_bar.subtract(nir8a_bar).divide(swir_bar.add(nir8a_bar)), NODATA))
ndbi_mean_gt = ee.Number(ee.Algorithms.If(n_ndbi_high.gt(0), built_means.get("ndbi"), NODATA))

raoq_stats = raoq.reduceRegion(
    reducer=ee.Reducer.mean().unweighted().combine(ee.Reducer.count(), sharedInputs=True),
    **RR)
n_raoq = ee.Number(raoq_stats.get("raoq_count"))
raoq_roi = ee.Number(ee.Algorithms.If(n_raoq.gt(0), raoq_stats.get("raoq_mean"), NODATA))

# v2.3: MESH patches = connected pixels with ndvi > MESH_NDVI_THRESHOLD (habitat)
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

# MESH patch raster: band 1 patch_id (1 = largest), band 2 patch_area_m2.
# 0 = valid pixel inside the ROI, not in a patch (ndvi <= T_mesh).
# Cloud-masked / no-data pixels (ndvi masked) AND the area outside the ROI are
# masked -> GEOTIFF_NODATA (-9999) on export.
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
    # v2.3 rasterisation fix: a nested patch (inside a hole of a bigger patch)
    # is always smaller -> higher id and smaller area. max(id) / min(area) pick
    # the innermost polygon; filled holes (non-habitat pixels) are forced to 0.
    _pid = patches_poly.reduceToImage(["patch_id"], ee.Reducer.max()).rename("patch_id")
    _parea = patches_poly.reduceToImage(["sum"], ee.Reducer.min()).rename("patch_area_m2")
    mesh_patches_img = (ee.Image.cat([_pid, _parea]).unmask(0)
                        .multiply(habitat)             # ndvi <= T_mesh -> 0 (no hole filling)
                        .updateMask(valid_px)          # clouds / no data -> -9999
                        .toFloat()
                        .clip(area_of_interest))      # outside ROI -> -9999

area_valid = ee.Number(
    ee.Image.pixelArea().updateMask(ndvi.mask())
    .reduceRegion(reducer=ee.Reducer.sum().unweighted(), **RR).get("area"))
area_roi = area_of_interest.area(maxError=1)
area_total = area_valid if MESH_TOTAL_AREA == "valid" else area_roi

mesh_raw_m2 = sum_a2.divide(area_total)
mesh_relative = mesh_raw_m2.divide(area_total)

# --- one-row table. ONE schema: letter = spreadsheet column position in the CSV.
thr = thr_tag(T)                              # 0.25 -> "0p25"
thr_b = thr_tag(TB)                           # 0.0  -> "0"
COL_N_LOW = f"n_px_ndvi_le_{thr}"
COL_N_HIGH = f"n_px_ndvi_gt_{thr}"
COL_RATIO = f"ratio_gt_{thr}_to_total"
COL_NDVI_MEAN_GT = f"ndvi_mean_gt_{thr}"
COL_NDBI_N_HIGH = f"n_px_ndbi_gt_{thr_b}"
COL_NDBI_MEAN_GT = f"ndbi_mean_gt_{thr_b}"

ROISTATS_SCHEMA = [            # (column, description) -> letter from position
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
     "input rescaled 0-1 before Rao's Q (v2.2: always False, raw NDVI)"),      # O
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
ROISTAT_LETTERS = {c: col_letter(i) for i, c in enumerate(ROISTAT_COLUMNS)}

ROISTAT_VALUES = {
    "date": SELECTED_DATE,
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
assert len(ROISTAT_COLUMNS) == 27 and set(ROISTAT_COLUMNS) == set(ROISTAT_VALUES)
roistats_fc = ee.FeatureCollection([ee.Feature(None, ROISTAT_VALUES)])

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
       ("raoq", f"moving-window Rao's Q of NDVI, {2 * RAOQ_RADIUS_PX + 1}x"
                f"{2 * RAOQ_RADIUS_PX + 1} (empty = window not complete)"),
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
for fname, schema in ((ROISTATS_CSV.name, ROISTATS_SCHEMA), (PIXELS_CSV.name, PIXEL_SCHEMA)):
    for i, (c, desc) in enumerate(schema):
        key_rows.append(dict(file=fname, letter=col_letter(i), column=c, description=desc))
pd.DataFrame(key_rows).to_csv(COLUMN_KEY_CSV, index=False)
print("Column key saved:", COLUMN_KEY_CSV)
print("  pixels.csv columns: " + ", ".join(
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
# EXPORTS -> Google Cloud Storage (started together, polled together; a failed
# task is reported and the others keep running)
# =============================================================================
def start_export(image, product, region):
    prefix = f"{EXPORT_PREFIX}_{product}"
    task = ee.batch.Export.image.toCloudStorage(
        image=image,
        description=prefix[:100],
        bucket=BUCKET_NAME,
        fileNamePrefix=prefix,
        region=region,
        crs=EXPORT_CRS,
        crsTransform=CRS_TRANSFORM,            # same 10 m grid as the pixel CSV
        maxPixels=1e13,
        fileFormat="GeoTIFF",
        formatOptions={"noData": GEOTIFF_NODATA},   # -> GDAL_NODATA tag
    )
    task.start()
    print(f"Export started: {prefix}  (task id {task.id})")
    return prefix, task


def start_table_export(fc, product, selectors):
    prefix = f"{EXPORT_PREFIX}_{product}"
    task = ee.batch.Export.table.toCloudStorage(
        collection=fc,
        description=prefix[:100],
        bucket=BUCKET_NAME,
        fileNamePrefix=prefix,
        fileFormat="CSV",
        selectors=selectors,
    )
    task.start()
    print(f"Export started: {prefix}  (task id {task.id})")
    return prefix, task


export_completed, export_failed, export_unfinished = [], {}, {}
if RUN_EXPORT:
    jobs = [
        ("roistats", lambda: start_table_export(roistats_fc, "roistats", ROISTAT_COLUMNS)),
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
        jobs.append(("mesh_patches", lambda: start_export(mesh_patches_img, "mesh_patches",
                                                          area_of_interest)))

    tasks = {}
    for product, starter in jobs:
        try:
            p, t = starter()
            tasks[p] = t
        except Exception as exc:
            p = f"{EXPORT_PREFIX}_{product}"
            export_failed[p] = f"could not start: {exc}"
            print(f"  !! {p}: could not start ({exc}) - other exports continue")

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
# DOWNLOAD FROM BUCKET  -> OUTPUT_DIR   (.csv tables and .tif images)
# =============================================================================
if RUN_DOWNLOAD:
    client = storage.Client(project=project_id)
    bucket = client.bucket(BUCKET_NAME)

    # Only completed exports; without RUN_EXPORT: everything with this date's prefix
    prefixes = export_completed if RUN_EXPORT else [EXPORT_PREFIX]
    downloaded = []
    for pfx in prefixes:
        for blob in client.list_blobs(bucket, prefix=pfx):
            if blob.name.endswith((".tif", ".csv")):
                dest = OUTPUT_DIR / Path(blob.name).name
                blob.download_to_filename(str(dest))
                downloaded.append(dest)
                print("Downloaded", blob.name, "->", dest)

    if not downloaded:
        print(f"No .tif/.csv downloaded from gs://{BUCKET_NAME}/ for prefixes {prefixes}.")

for _prod in ("roistats", "pixels", "ndvi", "raoq", "ndbi", "mesh_patches"):
    _p = f"{EXPORT_PREFIX}_{_prod}"
    _local = sorted(OUTPUT_DIR.glob(f"{_p}.*"))
    if (_p in export_failed or _p in export_unfinished) and _local:
        print(f"WARNING: {_p} did not complete in this run; the local "
              f"{', '.join(x.name for x in _local)} is from an EARLIER run.")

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
    print("\nGRID CHECK (value-based, pixel CSV vs every .tif)")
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
            ("mesh_patches", f"ndvi > {TM:g}  <->  patch_id > 0", _in_patch, _veg_ref),
        ]
        _ref_geo = None
        for product, compared, to_grid, ref in _checks:
            tifs = sorted(OUTPUT_DIR.glob(f"{EXPORT_PREFIX}_{product}*.tif"))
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
# REPORT ROISTATS
# =============================================================================
roistats = {}
if ROISTATS_CSV.is_file():
    roistats = pd.read_csv(ROISTATS_CSV).iloc[0].to_dict()
    print(f"\nROI statistics - {SITE_NAME} {SELECTED_DATE}")
    for k in ROISTAT_COLUMNS:
        print(f"  {ROISTAT_LETTERS[k]:>2}  {k:<26} {roistats.get(k)}")
else:
    print("ROI statistics CSV not found:", ROISTATS_CSV)


def _num_ok(v):
    return isinstance(v, (int, float)) and v != NODATA and not np.isnan(v)


for _name, _ucol, _mcol, _thr in (("NDVI", "ndvi_unbiased", COL_NDVI_MEAN_GT, T),
                                  ("NDBI", "ndbi_unbiased", COL_NDBI_MEAN_GT, TB)):
    _u, _m = roistats.get(_ucol), roistats.get(_mcol)
    if _num_ok(_u) and _num_ok(_m):
        _rel = f"  ({(_u - _m) / _u * 100:+.2f} % of unbiased)" if _u != 0 else ""
        print(f"{_name} bias check (> {_thr}): unbiased {_u:.5f} - mean-of-pixels {_m:.5f} = "
              f"{_u - _m:+.5f}{_rel}")
    else:
        print(f"{_name} bias check: n/a (no pixels above the threshold or roistats "
              "CSV / column missing)")


def rs(key, fmt="{:.4f}"):
    """Formatted roistat value, or 'n/a'."""
    v = roistats.get(key)
    if v is None or (isinstance(v, float) and np.isnan(v)) or v == NODATA:
        return "n/a"
    return fmt.format(v)

# %%
# =============================================================================
# GRAPHIC: BINNED NDVI MAP + HISTOGRAM  (from the downloaded pixel CSV)
# =============================================================================
def csv_xy_to_metres(x, y, scale):
    """
    CSV pixel coordinates in metres. V1.3+ CSVs hold UTM metres; V1.0-V1.2
    CSVs hold 10 m pixel indices (multiplied by scale here).
    """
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
    n_valid = roistats.get("n_px_total")
    print(f"Pixel CSV rows: {len(px):,}  |  valid ROI pixels (roistats): "
          f"{n_valid if n_valid is None else f'{n_valid:,.0f}'}")
    if n_valid and abs(len(px) - n_valid) / n_valid > 0.01:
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
        f"Valid pixels: {rs('n_px_total', '{:,.0f}')}   |   "
        f"NDVI <= {T}: {rs(COL_N_LOW, '{:,.0f}')}   |   "
        f"NDVI > {T}: {rs(COL_N_HIGH, '{:,.0f}')} "
        f"(ratio {rs(COL_RATIO, '{:.3f}')})   |   cloud mask: {CLOUD_MASK_VALUE}\n"
        f"Unbiased ROI NDVI: {rs('ndvi_unbiased', '{:.3f}')}   |   "
        f"Unbiased ROI NDBI (> {TB:g}): {rs('ndbi_unbiased', '{:.3f}')}   |   "
        f"Rao's Q of NDVI (ROI, {2 * RAOQ_RADIUS_PX + 1}x{2 * RAOQ_RADIUS_PX + 1}): "
        f"{rs('raoq_roi')}   |   "
        f"MESH (NDVI > {TM:g}) raw: {rs('mesh_raw_ha', '{:,.1f}')} ha   |   "
        f"MESH relative: {rs('mesh_relative')}"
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
# INTERACTIVE MAP -> .html
# =============================================================================
if MAKE_MAP:
    try:
        import geemap

        palette = [c.lstrip("#") for c in COLORS]
        ndvi_cls = ee.Image(0)
        for e in EDGES[1:-1]:
            ndvi_cls = ndvi_cls.add(ndvi.gt(e))          # 0..n-1, (a, b] rule as the PNG
        ndvi_cls = ndvi_cls.updateMask(ndvi.mask()).clip(area_of_interest)

        rq = roistats.get("raoq_roi")
        rq_max = 2 * rq if isinstance(rq, (int, float)) and rq > 0 else 0.15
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
                   f"Rao's Q of NDVI ({2 * RAOQ_RADIUS_PX + 1}x{2 * RAOQ_RADIUS_PX + 1})",
                   shown=False)
        m.addLayer(outline, {"palette": ["000000"]}, "ROI")
        m.to_html(str(MAP_HTML))
        print("Map saved:", MAP_HTML)
    except Exception as exc:
        print("Map step skipped:", exc)

# %%
print("All outputs in:", OUTPUT_DIR)
if export_failed or export_unfinished:
    print(f"NOTE: {len(export_failed)} export(s) failed, {len(export_unfinished)} unfinished "
          "(see the export summary above).")
if grid_check_ok is False:
    print(f"NOTE: the grid check found an offset or mismatch - see {GRID_CHECK_CSV.name}.")
elif grid_check_ok:
    print("Grid check: every .tif agrees with the pixel CSV at the same x/y.")
print("Done.")
