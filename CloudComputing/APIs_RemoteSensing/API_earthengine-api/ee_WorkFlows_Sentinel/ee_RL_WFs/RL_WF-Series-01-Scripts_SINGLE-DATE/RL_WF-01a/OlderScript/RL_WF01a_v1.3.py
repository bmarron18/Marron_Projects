#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 28 Nov 2026
Authors : bruce-vdb, claude

-----------------------------------------------------------------------------
RL_WF01a_v1.3.py
RL_WF01a_PULL-sentinel2_SELECT-date_CALC-ndvi+vbstats_BUILD-csv+png+html_v1.3.py
-----------------------------------------------------------------------------
  1. SEARCH   COPERNICUS/S2_SR_HARMONIZED for every acquisition date that
              covers the ROI between START_DATE and END_DATE. For each date
              the table shows: number of tiles, scene cloud %, % of the ROI
              covered, and % of the ROI that is clear (SCL mask).
  2. PAUSE    The script stops and asks for ONE date (type the date or its
              row number). Set SELECTED_DATE in the configuration to skip
              the prompt.
  3. EXTRACT  Bands B2, B3, B4, B5, B6, B7, B8, B8A for that date (all tiles
              of that date mosaicked, SCL cloud mask, reflectance 0-1).
  4. PPSTATS  (per-pixel statistics)
              ndvi = (B8 - B4) / (B8 + B4)
              raoq = Rao's Q (mean pairwise Euclidean spectral distance in a
                     (2r+1) x (2r+1) moving window; bands normalised 0-1)
  5. ROISTATS (Region-of-Interest statistics)
              i)   Rao's Q for the ROI           = mean of the raoq ppstat
              ii)  RAW effective mesh size       = sum(a_i^2) / A_total   (m2, ha)
              iii) RELATIVE effective mesh size  = MESH_raw / A_total     (0-1)
                   patches a_i = connected pixels with ndvi > NDVI_THRESHOLD
              iv)  Unbiased (true) ROI NDVI      = (mean NIR - mean Red) /
                   (mean NIR + mean Red) using ONLY pixels with
                   ndvi > NDVI_THRESHOLD (pixels with ndvi <= 0.25 excluded)
  6. EXPORTS  (all into ONE folder on the Desktop)
        <prefix>_ndvi_classes+histogram.png  binned NDVI map + histogram
        <prefix>_RGB.png                     true colour image of the ROI
        <prefix>_pixels.csv                  x, y (UTM metres), B2..B8A, ndvi, raoq
        <prefix>_roistats.csv                counts, ratio, unbiased NDVI,
                                             Rao's Q (ROI), relative MESH (+ extras)
        <prefix>_map.html                    interactive map
        <prefix>_ndvi.tif, <prefix>_raoq.tif (optional, EXPORT_GEOTIFFS)
        <prefix>_mesh_patches.tif            (optional, EXPORT_MESH_TIF) 2 bands:
                                             1 = patch_id (1 = largest patch, 0 = no patch)
                                             2 = patch_area_m2 (area of the patch the pixel belongs to)
        dates_available_<start>_<end>.csv    the search table

     Folder:  <DESKTOP_DIR>/SENTINEL2_<LON,LAT>_<DATE>
     Prefix:  <EXPORT_PREFIX_BASE>_<YYYYMMDD>   e.g. UMA_S2_20220104

V1.3 changes (vs V1.2)
  * FIX  pixel CSV x/y are now UTM metres. V1.2 sampled
         ee.Image.pixelCoordinates(export_proj) with export_proj = 10 m scale,
         which returns 10 m PIXEL INDICES (easting/10, northing/10). The plot
         then divided by 10 again -> 600x600 grid collapsed to ~60x60, axes at
         1/10 scale, rings drawn ~350 km off the map, unclipped ring labels
         blew up tight_layout and the inline (bbox_inches="tight") render
         -> MemoryError std::bad_alloc.
  * FIX  the plot auto-detects the CSV coordinate unit (metres or pixel
         indices), so CSVs from V1.0-V1.2 also plot correctly.
  * FIX  ring labels are clipped to the axes; rings are only drawn when the
         ROI centre lies inside the map; plain metre tick labels (no offset);
         duplicate-cell and extent sanity checks; figure closed after use.

V1.2 changes (vs V1.1)
  * NEW  <prefix>_mesh_patches.tif: every pixel carries the id and area of the
         MESH patch it belongs to. Band 2 is a_i, so MESH_raw = sum(a_i^2) / A_total
         can be re-derived from the tif by squaring band 2 once per patch_id.
  * NEW  prints a one-line bias check: ndvi_unbiased (ratio of mean
         reflectances, eq. 2) minus ndvi_mean_gt_<thr> (mean of per-pixel NDVI,
         eq. 1), absolute and in % of ndvi_unbiased.
  * NEW  roistats.csv column order (V1.1 letters -> V1.2):
         G,T,H,I, A,B,C,D,E,F, J,K, Q,R,S, L,M,N,O,P
  * NEW  NDVI-class PNG: larger canvas (FIG_SIZE, FIG_DPI) with the map panel
         given most of the width, so every 10 m pixel is drawn several device
         pixels wide; prints a pixel-CSV vs valid-pixel-count check.

Method notes
  * B5, B6, B7, B8A are native 20 m. Everything is exported on the 10 m
    EXPORT_CRS grid, so the 20 m bands are resampled (nearest neighbour by
    default, which keeps the original values; set RESAMPLE_20M="bilinear"
    for smooth resampling).
  * mosaic() returns an image in a default 1-degree projection. The Rao's Q
    input is therefore reprojected to the 10 m export grid BEFORE the
    moving window is applied, so "radius in pixels" means 10 m pixels.
  * Rao's Q pixels whose window contains a masked pixel (cloud, tile gap)
    are masked. The ROI is clipped AFTER the window, so pixels on the ROI
    edge still get full windows. In the pixel CSV such pixels have an
    empty raoq cell.
  * MESH uses reduceToVectors (no patch-size limit), not connectedComponents
    (maxSize <= 1024 pixels = ~10 ha at 10 m, which would silently drop the
    large forest patches). Patches are cut at the ROI boundary
    ("cutting-out" method). A_total = valid (unmasked) area in the ROI by
    default (MESH_TOTAL_AREA = "roi" uses the circle area instead).
  * All ROI counts use unweighted reducers: a pixel counts once if its
    centre is in the ROI, so counts, ratio and MESH use the same pixel set.
  * Rao's Q in the ROI is the mean of the moving-window Rao's Q. A Rao's Q
    over ALL pixel pairs in the ROI (~280,000^2 pairs) cannot be computed in GEE.

  NB
    * The script PAUSES after the date search and waits for keyboard input
      (in Spyder: type in the IPython console). For unattended runs set
      SELECTED_DATE = "YYYY-MM-DD" in the configuration.
    * The Earth Engine Python API is stateless: ee.Initialize() stores the
      credentials/project in memory; each .getInfo() or export is an
      independent HTTPS request. Nothing needs to be closed at the end.
    * The map (.html) is optional; set MAKE_MAP = False to skip it.
    * The GeoTIFFs are optional; set EXPORT_GEOTIFFS = False to skip them
      (<prefix>_ndvi.tif can be fed straight into the GEOTIFF-1 template).
    * Rao's Q is memory hungry (N^2 pairs per pixel). Keep RAOQ_RADIUS_PX at
      1 (3x3) or 2 (5x5). If an export fails with "User memory limit
      exceeded", raise TILE_SCALE (8 -> 16) or lower the radius.
    * To redraw the PNG from an existing pixel CSV without re-exporting:
      set SELECTED_DATE, RUN_EXPORT = False and RUN_DOWNLOAD = False.


## Choices you may want to revisit

1. **Rao's Q for the ROI** is the mean of the 3×3 window values. An exact Rao's Q over all pixel pairs in the ROI
is computationally impossible in GEE.
   - Setting `RAOQ_RADIUS_PX = 2` (5×5) captures more spatial context.
   - Memory use rises about 7.7× with that setting, so raise `TILE_SCALE` if exports fail.

2. **MESH patches** are defined by the same rule as the NDVI threshold (ndvi > 0.25 = habitat). The total area A is
the valid (cloud-free) ROI area. Setting `MESH_TOTAL_AREA = "roi"` uses the full circle instead.

3. **The 20 m bands** (B5–B7, B8A) are resampled by nearest neighbour, which keeps the raw values but shows
as 2×2 blocks. Use `RESAMPLE_20M = "bilinear"` if you prefer smooth surfaces for Rao's Q.

4. **Threshold edge case:** the "≤ 0.25 excluded" rule is applied the same way in the counts, MESH, the
PNG classes and the HTML classes. A pixel at exactly 0.25 is therefore always excluded everywhere.

5. **RGB PNG** shows the unmasked image so you can see clouds and haze on the chosen date.
Set `RGB_APPLY_CLOUD_MASK = True` to mask them.

  ---------------------------------------------------------------------------
  QUICK START
  ---------------------------------------------------------------------------
  1. Packages (in the ai-apis venv):
   <<< bash
          cd ~/spyder-6/envs && source ./ai-apis/bin/activate

          python3 -m pip install --upgrade pip &&
          pip install --upgrade earthengine-api geemap google-cloud-storage numpy pandas matplotlib &&
          pip list &&
          deactivate
   >>>
   NB. Restart Spyder kernel after new package updates

  2. Service Account credentials: set GOOGLE_APPLICATION_CREDENTIALS in
     ~/.bashrc to the path of the Service-Account.json file.
<<< bash
      echo 'export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"' >> ~/.bashrc
      subl ~/.bashrc
      source ~/.bashrc
>>>


3. Run:  python3 this_script.py   (or run cell by cell in Spyder)


4. Clean GCP bucket
<<< bash
        # list buckets
    gcloud storage ls --project=agremotesensing

        # list files in a bucket
    gcloud storage ls -l --recursive gs://ag-remote-bucket01/

        # delete file(s) from bucket
    gcloud storage rm gs://ag-remote-bucket01/*.tif
    gcloud storage rm gs://ag-remote-bucket01/*.csv

        # check
    gcloud storage ls -l --recursive gs://ag-remote-bucket01/
>>>

"""
# %%
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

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

LIST_CLOUD_MAX = 60          # scene-level CLOUDY_PIXEL_PERCENTAGE limit for the date list
LIST_ROI_CLEAR = True        # also compute ROI coverage / clear % per date (server-side)
LIST_STATS_SCALE = 60        # metres; coarse scale is enough for the date table

# ---- Date selection ---------------------------------------------------------
SELECTED_DATE = None         # None = ask at run time; or e.g. "2022-01-04"

# ---- Bands, cloud mask, export grid ------------------------------------------
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A"]
APPLY_CLOUD_MASK = True
# SCL classes REMOVED: 0 no data, 1 saturated/defective, 3 cloud shadow,
# 8 cloud medium prob, 9 cloud high prob, 10 thin cirrus, 11 snow/ice
MASK_SCL_CLASSES = [0, 1, 3, 8, 9, 10, 11]
RESAMPLE_20M = None          # None (nearest) | "bilinear" | "bicubic"

EXPORT_CRS = "EPSG:32614"    # WGS 84 / UTM zone 14N (metres)
EXPORT_SCALE = 10            # metres
TILE_SCALE = 8               # memory head-room for sample/reduceRegion/reduceToVectors

# ---- Per-pixel and ROI statistics --------------------------------------------
NDVI_THRESHOLD = 0.25        # pixels with ndvi <= threshold are excluded / non-habitat
RAOQ_BANDS = BANDS           # bands used in the spectral distance
RAOQ_RADIUS_PX = 1           # 1 -> 3x3 window, 2 -> 5x5 (memory grows with N^2)
RAOQ_NORMALIZE = True        # rescale each band to 0-1 with ROI percentiles
RAOQ_PCT = (2, 98)           # percentiles used for the 0-1 rescale
MESH_EIGHT_CONNECTED = True  # True = 8-neighbour patches, False = 4-neighbour
MESH_TOTAL_AREA = "valid"    # "valid" = unmasked ROI area | "roi" = circle area

# ---- Graphics -----------------------------------------------------------------
SITE_NAME = "UMA"
# Class i holds EDGES[i] < ndvi <= EDGES[i+1] (first class: ndvi <= 0.25),
# the same rule as the server-side threshold (ndvi > 0.25 = kept).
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
FIG_SIZE = (20, 10)                   # inches; map panel gets most of the width
FIG_DPI = 250                         # 20x10 in @ 250 dpi = 5000x2500 px (~50 MB RAM)
FIG_WIDTH_RATIOS = [1.7, 1]           # [map, histogram]

RING_RADII = [100, 500, 1000, 2000]   # metres, centred on ROI_LON_LAT
RING_COLOR = "black"
RING_LW = 0.8
RING_LABELS = True

RGB_VIS = {"min": 0.0, "max": 0.3, "gamma": 1.4}
RGB_PNG_PIXELS = 1024                 # longest side of the RGB PNG
RGB_APPLY_CLOUD_MASK = False          # False: show clouds as they are in the RGB

# ---- Outputs -------------------------------------------------------------------
BUCKET_NAME = "ag-remote-bucket01"
EXPORT_PREFIX_BASE = "UMA_S2"         # files become <base>_<YYYYMMDD>_<product>
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "SENTINEL2"

EXPORT_GEOTIFFS = True                # <prefix>_ndvi.tif and <prefix>_raoq.tif
EXPORT_MESH_TIF = True                # <prefix>_mesh_patches.tif (patch_id, patch_area_m2)
EXPORT_RGB = True
MAKE_MAP = True
RUN_EXPORT = True
RUN_DOWNLOAD = True
EXPORT_TIMEOUT_S = 45 * 60
POLL_EVERY_S = 15

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert {"B4", "B8"} <= set(BANDS), "BANDS must contain B4 and B8 for NDVI."
assert set(RAOQ_BANDS) <= set(BANDS), "RAOQ_BANDS must be a subset of BANDS."
assert len(LABELS) == len(COLORS) == len(EDGES) - 1, "EDGES / LABELS / COLORS mismatch."
assert NDVI_THRESHOLD in EDGES, "Put NDVI_THRESHOLD in EDGES so the map shows the excluded class."
assert MESH_TOTAL_AREA in ("valid", "roi")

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
export_proj = ee.Projection(EXPORT_CRS).atScale(EXPORT_SCALE)   # 10 m sampling grid
metre_proj = ee.Projection(EXPORT_CRS)                          # 1 unit = 1 m (coordinates)

# ROI centre in UTM metres (centre of the reference circles on the plot)
roi_x, roi_y = roi.transform(EXPORT_CRS, 0.01).coordinates().getInfo()
print(f"ROI centre: E {roi_x:.1f}, N {roi_y:.1f}  ({EXPORT_CRS})")

# Shared reduceRegion arguments (unweighted reducers -> pixel centre in ROI counts once)
RR = dict(geometry=area_of_interest, crs=EXPORT_CRS, scale=EXPORT_SCALE,
          maxPixels=1e13, tileScale=TILE_SCALE)

# %%
# =============================================================================
# COLLECTION + HELPERS (SCL cloud mask, scale factor)
# =============================================================================
S2 = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")


def clear_mask(scl):
    """1 = clear, 0 = a class in MASK_SCL_CLASSES (masked where SCL is masked)."""
    return scl.remap(MASK_SCL_CLASSES, [0] * len(MASK_SCL_CLASSES), 1).rename("clear")


def scale_bands(img, apply_mask):
    """Select BANDS, scale DN -> reflectance 0-1, optional resampling + SCL mask."""
    optical = img.select(BANDS).multiply(0.0001)
    if RESAMPLE_20M:
        optical = optical.resample(RESAMPLE_20M)
    if apply_mask:
        optical = optical.updateMask(clear_mask(img.select("SCL")))
    return ee.Image(optical.copyProperties(img, ["system:time_start"]))


# Scene-level pre-filter used for the date list and for the selected date
listing = (
    S2.filterBounds(area_of_interest)
    .filterDate(START_DATE, END_DATE)
    .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", LIST_CLOUD_MAX))
)

# %%
# =============================================================================
# SEARCH: AVAILABLE DATES FOR THE ROI (one row per date, computed server-side)
# =============================================================================
n_scenes = listing.size().getInfo()
print(f"Scenes found ({START_DATE} to {END_DATE}, cloud < {LIST_CLOUD_MAX}%): {n_scenes}")
if n_scenes == 0:
    sys.exit("No scenes matched; widen the dates or LIST_CLOUD_MAX.")

date_list = (
    listing.aggregate_array("system:time_start")
    .map(lambda t: ee.Date(t).format("YYYY-MM-dd"))
    .distinct()
    .sort()
)


def date_summary(ds):
    ds = ee.String(ds)
    d0 = ee.Date.parse("YYYY-MM-dd", ds)
    day = listing.filterDate(d0, d0.advance(1, "day"))
    feat = ee.Feature(None, {
        "date": ds,
        "n_tiles": day.size(),
        "tiles": day.aggregate_array("MGRS_TILE").distinct().join(","),
        "scene_cloud_pct": day.aggregate_mean("CLOUDY_PIXEL_PERCENTAGE"),
    })
    if LIST_ROI_CLEAR:
        scl = day.select("SCL").mosaic()
        frac = ee.Image.cat([
            scl.gt(0).unmask(0).rename("cover"),         # ROI has data
            clear_mask(scl).unmask(0).rename("clear"),   # ROI has clear data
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

dates_df.to_csv(OUTPUT_DIR / f"dates_available_{START_DATE}_{END_DATE}.csv", index_label="row")
print("Output folder:", OUTPUT_DIR)

# %%
# =============================================================================
# EXTRACT: BANDS B2..B8A FOR THE SELECTED DATE (all tiles of the day mosaicked)
# =============================================================================
d0 = ee.Date(SELECTED_DATE)
day_collection = listing.filterDate(d0, d0.advance(1, "day"))
print("Tiles on this date:", day_collection.aggregate_array("MGRS_TILE").getInfo())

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

# %%
# =============================================================================
# PPSTAT 2: RAO'S Q (moving window, Euclidean spectral distance)
# =============================================================================
def compute_raos_q(image, band_names, radius_px):
    """
    Rao's Q per pixel = mean of all N^2 pairwise Euclidean distances between
    the band vectors of the N = (2r+1)^2 pixels in a square window
    (p_i = 1/N, d_ii = 0 included). `image` must already be on a fixed
    projection (reproject first). Pixels whose window contains a masked
    pixel are masked.
    """
    n_side = 2 * radius_px + 1
    n = n_side * n_side
    nb = len(band_names)
    kernel = ee.Kernel.square(radius_px, "pixels")

    # neighborhoodToArray works band by band: each band -> [n_side, n_side]
    nbh = image.neighborhoodToArray(kernel)
    columns = [
        nbh.select(b).arrayReshape(ee.Image(ee.Array([n, 1])), 2) for b in band_names
    ]
    pixels = columns[0]
    for c in columns[1:]:
        pixels = pixels.arrayCat(c, 1)                       # [n, nb]

    # all pairs by explicit repetition: [n, n, nb] - [n, n, nb]
    p1 = pixels.arrayReshape(ee.Image(ee.Array([n, 1, nb])), 3).arrayRepeat(1, n)
    p2 = pixels.arrayReshape(ee.Image(ee.Array([1, n, nb])), 3).arrayRepeat(0, n)
    dist = p1.subtract(p2).pow(2).arrayReduce(ee.Reducer.sum(), [2]).sqrt()  # [n, n, 1]

    q = dist.arrayReduce(ee.Reducer.mean(), [0, 1]).arrayGet([0, 0, 0]).rename("raoq")

    # keep only pixels whose whole window is valid
    complete = (
        image.mask().reduce(ee.Reducer.min())
        .reduceNeighborhood(ee.Reducer.min(), kernel)
    )
    return q.updateMask(complete.gt(0))


rq_src = bands_img.select(RAOQ_BANDS)
if RAOQ_NORMALIZE:
    lo, hi = RAOQ_PCT
    pct = rq_src.reduceRegion(
        reducer=ee.Reducer.percentile([lo, hi]), geometry=area_of_interest,
        crs=EXPORT_CRS, scale=EXPORT_SCALE, maxPixels=1e13,
        bestEffort=True, tileScale=TILE_SCALE,
    )
    lo_img = pct.toImage([f"{b}_p{lo}" for b in RAOQ_BANDS]).rename(RAOQ_BANDS)
    hi_img = pct.toImage([f"{b}_p{hi}" for b in RAOQ_BANDS]).rename(RAOQ_BANDS)
    rq_src = rq_src.subtract(lo_img).divide(hi_img.subtract(lo_img)).clamp(0, 1)

# Fix the grid BEFORE the window so radius = 10 m pixels; clip only afterwards
raoq = compute_raos_q(rq_src.reproject(export_proj), RAOQ_BANDS, RAOQ_RADIUS_PX)

# %%
# =============================================================================
# ROISTATS: counts, unbiased NDVI, Rao's Q (ROI), raw + relative MESH
# =============================================================================
T = NDVI_THRESHOLD
NODATA = -9999

# --- pixel counts (unweighted: pixel centre in ROI)
counts = ee.Image.cat([
    ndvi.updateMask(veg.Not()).rename("n_low"),
    ndvi.updateMask(veg).rename("n_high"),
]).reduceRegion(reducer=ee.Reducer.count(), **RR)
n_low = ee.Number(counts.get("n_low"))
n_high = ee.Number(counts.get("n_high"))
n_total = n_low.add(n_high)
ratio_high = n_high.divide(n_total.max(1))

# --- unbiased (true) ROI NDVI: ratio of mean bands over pixels with ndvi > T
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

# --- Rao's Q for the ROI = mean of the per-pixel Rao's Q
raoq_stats = raoq.reduceRegion(
    reducer=ee.Reducer.mean().unweighted().combine(ee.Reducer.count(), sharedInputs=True),
    **RR)
n_raoq = ee.Number(raoq_stats.get("raoq_count"))
raoq_roi = ee.Number(ee.Algorithms.If(n_raoq.gt(0), raoq_stats.get("raoq_mean"), NODATA))

# --- Effective mesh size: patches = connected pixels with ndvi > T
patch_img = (
    veg.selfMask().toInt().rename("veg")
    .addBands(ee.Image.pixelArea().rename("area"))
    .clip(area_of_interest)
)
patches = patch_img.reduceToVectors(
    reducer=ee.Reducer.sum(),            # sums the "area" band per patch -> "sum" (m2)
    geometry=area_of_interest,
    crs=EXPORT_CRS,
    scale=EXPORT_SCALE,
    geometryType="centroid",             # geometry not needed, only patch areas
    eightConnected=MESH_EIGHT_CONNECTED,
    labelProperty="veg",
    maxPixels=1e13,
    tileScale=TILE_SCALE,
)
patches = patches.map(lambda f: f.set("a2", ee.Number(f.get("sum")).pow(2)))
sum_a2 = ee.Number(patches.aggregate_sum("a2"))
n_patches = patches.size()

# --- MESH patch raster (only when EXPORT_MESH_TIF): polygons -> image.
# Band 1 patch_id (1 = largest patch), band 2 patch_area_m2; 0 = no patch.
# Polygons are rasterised on the export grid, so patch borders follow pixels.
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
    _pid = patches_poly.reduceToImage(["patch_id"], ee.Reducer.first()).rename("patch_id")
    _parea = patches_poly.reduceToImage(["sum"], ee.Reducer.first()).rename("patch_area_m2")
    mesh_patches_img = (ee.Image.cat([_pid, _parea]).unmask(0).toFloat()
                        .clip(area_of_interest))

area_valid = ee.Number(
    ee.Image.pixelArea().updateMask(ndvi.mask())
    .reduceRegion(reducer=ee.Reducer.sum().unweighted(), **RR).get("area"))
area_roi = area_of_interest.area(maxError=1)
area_total = area_valid if MESH_TOTAL_AREA == "valid" else area_roi

mesh_raw_m2 = sum_a2.divide(area_total)
mesh_relative = mesh_raw_m2.divide(area_total)

# --- one-row table. Column order (V1.1 letters in brackets):
#     G,T,H,I, A,B,C,D,E,F, J,K, Q,R,S, L,M,N,O,P
thr = f"{T:g}".replace(".", "p")             # 0.25 -> "0p25"
COL_N_LOW = f"n_px_ndvi_le_{thr}"             # A
COL_N_HIGH = f"n_px_ndvi_gt_{thr}"            # B
COL_RATIO = f"ratio_gt_{thr}_to_total"        # C
COL_NDVI_MEAN_GT = f"ndvi_mean_gt_{thr}"      # K

ROISTAT_VALUES = {
    COL_N_LOW: n_low,                         # A
    COL_N_HIGH: n_high,                       # B
    COL_RATIO: ratio_high,                    # C
    "ndvi_unbiased": ndvi_unbiased,           # D
    "raoq_roi": raoq_roi,                     # E
    "mesh_relative": mesh_relative,           # F
    "date": SELECTED_DATE,                    # G
    "n_px_total": n_total,                    # H
    "ndvi_threshold": T,                      # I
    "ndvi_mean_all": ndvi_mean_all,           # J
    COL_NDVI_MEAN_GT: ndvi_mean_gt,           # K
    "mesh_raw_m2": mesh_raw_m2,               # L
    "mesh_raw_ha": mesh_raw_m2.divide(1e4),   # M
    "n_patches": n_patches,                   # N
    "area_total_m2": area_total,              # O
    "mesh_total_area": MESH_TOTAL_AREA,       # P
    "n_px_raoq": n_raoq,                      # Q
    "raoq_radius_px": RAOQ_RADIUS_PX,         # R
    "raoq_normalized": str(RAOQ_NORMALIZE),   # S
    "cloud_mask": str(APPLY_CLOUD_MASK),      # T
}
ROISTAT_COLUMNS = [
    "date", "cloud_mask", "n_px_total", "ndvi_threshold",               # G,T,H,I
    COL_N_LOW, COL_N_HIGH, COL_RATIO, "ndvi_unbiased", "raoq_roi",      # A,B,C,D,E
    "mesh_relative",                                                    # F
    "ndvi_mean_all", COL_NDVI_MEAN_GT,                                  # J,K
    "n_px_raoq", "raoq_radius_px", "raoq_normalized",                   # Q,R,S
    "mesh_raw_m2", "mesh_raw_ha", "n_patches", "area_total_m2",         # L,M,N,O
    "mesh_total_area",                                                  # P
]
assert len(ROISTAT_COLUMNS) == 20 and set(ROISTAT_COLUMNS) == set(ROISTAT_VALUES)
roistats_fc = ee.FeatureCollection([ee.Feature(None, ROISTAT_VALUES)])

# %%
# =============================================================================
# PIXEL TABLE: x, y, B2..B8A, ndvi, raoq  (one row per valid pixel)
# =============================================================================
PIXEL_CSV_COLUMNS = ["x", "y"] + BANDS + ["ndvi", "raoq"]

# V1.3 FIX: coordinates in METRES. pixelCoordinates(export_proj) would return
# 10 m pixel indices (easting/10, northing/10). The 10 m sampling grid is
# still set by `projection=export_proj` in sample() below.
xy = ee.Image.pixelCoordinates(metre_proj)   # bands "x", "y": UTM metres
pixel_image = ee.Image.cat([xy, bands_img, ndvi, raoq]).clip(area_of_interest)

pixels_fc = pixel_image.sample(
    region=area_of_interest,
    projection=export_proj,
    geometries=False,
    dropNulls=False,            # keep pixels whose raoq is masked (empty cell) ...
    tileScale=TILE_SCALE,
).filter(ee.Filter.notNull(["ndvi"]))   # ... but drop pixels without NDVI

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
# EXPORTS -> Google Cloud Storage (all started together, then polled together)
# =============================================================================
def start_export(image, product, region):
    prefix = f"{EXPORT_PREFIX}_{product}"
    task = ee.batch.Export.image.toCloudStorage(
        image=image,
        description=prefix[:100],
        bucket=BUCKET_NAME,
        fileNamePrefix=prefix,
        scale=EXPORT_SCALE,
        region=region,
        crs=EXPORT_CRS,
        maxPixels=1e13,
        fileFormat="GeoTIFF",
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
        selectors=selectors,          # fixes column order, drops system:index/.geo
    )
    task.start()
    print(f"Export started: {prefix}  (task id {task.id})")
    return prefix, task


export_prefixes = []
if RUN_EXPORT:
    tasks = {}
    p, t = start_table_export(roistats_fc, "roistats", ROISTAT_COLUMNS)
    tasks[p] = t
    p, t = start_table_export(pixels_fc, "pixels", PIXEL_CSV_COLUMNS)
    tasks[p] = t
    if EXPORT_GEOTIFFS:
        p, t = start_export(ndvi.clip(area_of_interest).toFloat(), "ndvi", area_of_interest)
        tasks[p] = t
        p, t = start_export(raoq.clip(area_of_interest).toFloat(), "raoq", area_of_interest)
        tasks[p] = t
    if EXPORT_MESH_TIF and mesh_patches_img is not None:
        p, t = start_export(mesh_patches_img, "mesh_patches", area_of_interest)
        tasks[p] = t

    export_prefixes = list(tasks)
    t0 = time.time()
    pending = dict(tasks)
    while pending:
        for p, t in list(pending.items()):
            status = t.status()
            state = status["state"]
            if state == "COMPLETED":
                print(f"  [{int(time.time() - t0):>4}s] {p}: COMPLETED")
                del pending[p]
            elif state in ("FAILED", "CANCELLED", "CANCEL_REQUESTED"):
                sys.exit(f"{p} ended with state {state}: {status.get('error_message')}")
        if not pending:
            break
        if time.time() - t0 > EXPORT_TIMEOUT_S:
            sys.exit(f"Timed out; still pending: {list(pending)}. "
                     "Check later with ee.data.getTaskStatus(task_id).")
        print(f"  [{int(time.time() - t0):>4}s] waiting on {len(pending)} export(s)...")
        time.sleep(POLL_EVERY_S)

# %%
# =============================================================================
# DOWNLOAD FROM BUCKET  -> OUTPUT_DIR   (.csv tables and .tif images)
# =============================================================================
if RUN_DOWNLOAD:
    client = storage.Client(project=project_id)
    bucket = client.bucket(BUCKET_NAME)

    # If RUN_EXPORT was False, fall back to everything with this date's prefix.
    prefixes = export_prefixes or [EXPORT_PREFIX]
    downloaded = []
    for pfx in prefixes:
        for blob in client.list_blobs(bucket, prefix=pfx):
            if blob.name.endswith((".tif", ".csv")):
                dest = OUTPUT_DIR / Path(blob.name).name
                blob.download_to_filename(str(dest))
                downloaded.append(dest)
                print("Downloaded", blob.name, "->", dest)

    if not downloaded:
        print(f"No .tif/.csv found in gs://{BUCKET_NAME}/ for prefixes {prefixes}.")

# %%
# =============================================================================
# REPORT ROISTATS
# =============================================================================
roistats = {}
if ROISTATS_CSV.is_file():
    roistats = pd.read_csv(ROISTATS_CSV).iloc[0].to_dict()
    print(f"\nROI statistics - {SITE_NAME} {SELECTED_DATE}")
    for k in ROISTAT_COLUMNS:
        print(f"  {k:<26} {roistats.get(k)}")
else:
    print("ROI statistics CSV not found:", ROISTATS_CSV)


# One-line bias check: eq. 2 (ratio of mean reflectances) minus eq. 1 (mean of pixel NDVI)
_u, _m = roistats.get("ndvi_unbiased"), roistats.get(COL_NDVI_MEAN_GT)
if all(isinstance(v, (int, float)) and v != NODATA and not np.isnan(v) for v in (_u, _m)):
    print(f"NDVI bias check (> {T}): unbiased {_u:.5f} - mean-of-pixels {_m:.5f} = "
          f"{_u - _m:+.5f}  ({(_u - _m) / _u * 100:+.2f} % of unbiased)")
else:
    print("NDVI bias check: n/a (no pixels above the threshold or roistats CSV missing)")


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
    Return CSV pixel coordinates in metres.
    V1.3 CSVs hold UTM metres (grid step = scale). CSVs written by V1.0-V1.2
    hold 10 m pixel indices (grid step = 1) and are multiplied by scale.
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

    # --- coordinates in metres (works for V1.3 and older CSVs)
    x_m, y_m = csv_xy_to_metres(px["x"].to_numpy(float), px["y"].to_numpy(float), S)
    span_x, span_y = np.ptp(x_m), np.ptp(y_m)
    print(f"  Map span: {span_x:,.0f} m x {span_y:,.0f} m "
          f"(expected ~{2 * BUFFER_M:,} m for BUFFER_M = {BUFFER_M} m)")
    if not (0.9 * 2 * BUFFER_M <= max(span_x, span_y) <= 1.1 * 2 * BUFFER_M):
        print("  WARNING: map span does not match the ROI diameter - check x/y units.")

    # --- rebuild the raster from pixel centres (one CSV row -> one grid cell)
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

    # classes: EDGES[i] < ndvi <= EDGES[i+1]  (same rule as ndvi.gt(T) on the server)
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
        if not (xlim[0] <= roi_x <= xlim[1] and min(ylim) <= roi_y <= max(ylim)):
            print("  WARNING: ROI centre is outside the map extent - rings not drawn.")
            return
        for r in RING_RADII:
            axis.add_patch(Circle((roi_x, roi_y), r, fill=False, edgecolor=RING_COLOR,
                                  linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5))
            if RING_LABELS:
                d = r / np.sqrt(2)
                axis.text(roi_x + d, roi_y + d, f"{r} m", fontsize=7, ha="left",
                          va="bottom", zorder=6, clip_on=True,   # never outside the axes
                          bbox=dict(facecolor="white", alpha=0.7, edgecolor="none", pad=1))
        axis.set_xlim(xlim)
        axis.set_ylim(ylim)

    plt.close("all")
    fig, ax = plt.subplots(1, 2, figsize=FIG_SIZE,
                           gridspec_kw={"width_ratios": FIG_WIDTH_RATIOS})

    # --- left: binned map (UTM metres, 1 cell = 1 Sentinel-2 10 m pixel)
    ax[0].imshow(cls_grid, cmap=cmap_cls, norm=norm_cls, extent=extent,
                 interpolation="nearest", origin="upper")
    draw_rings(ax[0])
    ax[0].ticklabel_format(style="plain", useOffset=False)
    ax[0].set_title(f"NDVI classes - {SITE_NAME} {SELECTED_DATE} (Sentinel-2, 10 m)")
    ax[0].set_xlabel(f"Easting (m, {EXPORT_CRS})")
    ax[0].set_ylabel(f"Northing (m, {EXPORT_CRS})")

    # --- right: histogram, bars coloured by class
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

    # --- ROI statistics under the panels
    stats_txt = (
        f"Valid pixels: {rs('n_px_total', '{:,.0f}')}   |   "
        f"NDVI <= {T}: {rs(COL_N_LOW, '{:,.0f}')}   |   "
        f"NDVI > {T}: {rs(COL_N_HIGH, '{:,.0f}')} "
        f"(ratio {rs(COL_RATIO, '{:.3f}')})\n"
        f"Unbiased ROI NDVI: {rs('ndvi_unbiased', '{:.3f}')}   |   "
        f"Rao's Q (ROI, {2 * RAOQ_RADIUS_PX + 1}x{2 * RAOQ_RADIUS_PX + 1}): "
        f"{rs('raoq_roi')}   |   "
        f"MESH raw: {rs('mesh_raw_ha', '{:,.1f}')} ha   |   "
        f"MESH relative: {rs('mesh_relative')}"
    )

    fig.tight_layout(rect=(0, 0.10, 1, 1))        # leave the bottom 10% free
    fig.text(0.5, 0.02, stats_txt, ha="center", va="bottom", fontsize=9,
             bbox=dict(facecolor="white", edgecolor="grey", pad=6))

    fig.savefig(PLOT_PNG, dpi=FIG_DPI)            # no bbox_inches="tight"
    print("Graphic saved:", PLOT_PNG)
    try:
        plt.show()
    except Exception as exc:                      # display only; the PNG is already saved
        print("On-screen display skipped:", exc)

    # class shares (same rule as the map)
    cls_vals = np.digitize(vals, inner, right=True)
    for i, lab in enumerate(LABELS):
        print(f"  {lab:<30} {(cls_vals == i).mean() * 100:5.1f}%")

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
            ndvi_cls = ndvi_cls.add(ndvi.gt(e))          # 0..n-1, same rule as the PNG
        ndvi_cls = ndvi_cls.updateMask(ndvi.mask()).clip(area_of_interest)

        rq = roistats.get("raoq_roi")
        rq_max = 2 * rq if isinstance(rq, (int, float)) and rq > 0 else 0.3
        outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(area_of_interest)]), 1, 2)

        m = geemap.Map(center=[ROI_LON_LAT[1], ROI_LON_LAT[0]], zoom=13)
        m.addLayer(rgb_src.clip(aoi_box),
                   {"bands": ["B4", "B3", "B2"], **RGB_VIS}, f"RGB {SELECTED_DATE}")
        m.addLayer(ndvi.clip(area_of_interest),
                   {"min": 0.0, "max": 0.9, "palette": ["d73027", "fee08b", "1a9850"]},
                   "NDVI (continuous)", shown=False)
        m.addLayer(ndvi_cls, {"min": 0, "max": len(palette) - 1, "palette": palette},
                   "NDVI classes")
        m.addLayer(veg.selfMask().clip(area_of_interest), {"palette": ["006400"]},
                   f"MESH patches (NDVI > {T})", shown=False)
        m.addLayer(raoq.clip(area_of_interest),
                   {"min": 0.0, "max": rq_max, "palette": ["440154", "21918c", "fde725"]},
                   "Rao's Q", shown=False)
        m.addLayer(outline, {"palette": ["000000"]}, "ROI")
        m.to_html(str(MAP_HTML))
        print("Map saved:", MAP_HTML)
    except Exception as exc:
        print("Map step skipped:", exc)

# %%
print("All outputs in:", OUTPUT_DIR)
print("Done.")

