#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 28 Nov 2026
Modified: v4.0
Authors : bruce-vdb, claude

-----------------------------------------------------------------------------
RL_WF01a_v4.0.py  <== short name
RL_WF01a_PULL-sentinel2_SELECT-date_CALC-ppstats+roistats+VIBEdex_BUILD-csv+png+html_v4.0.py
-----------------------------------------------------------------------------
  "eod" = Earth-observation date (ONE Sentinel-2 acquisition date, ONE circular ROI).
  Drills down into ONE date (e.g. MAX or MIN VIBEdex from RL_WF02a) and writes the .tif
  and .csv files for RL_WF01b_v4.0.py. Index settings, D_LIMITS and formulas:
  vibe_shared_v4_0.py (same folder).

====================
Functionality
====================
  1. SEARCH   every acquisition date between START_DATE and END_DATE -> sits-all_<...>.csv
              The window must be the FULL sits year: the annual structure (coherence C,
              Rao's Q) is computed from it, exactly as in RL_WF02a.
  2. PAUSE    the script asks for ONE date. Set SELECTED_DATE to skip the prompt.
  3. EXTRACT  bands (tiles mosaicked; cloud, snow and permanent water masked; 0-1)
  4. PPSTATS  ndvi = (B8 - B4)/(B8 + B4)      ndbi = (B11 - B8A)/(B11 + B8A)
              evi2 = 2.5(B8 - B4)/(B8 + 2.4 B4 + 1)      nirv = ndvi * B8
              raoq = multi-band Rao's Q (standardised bands), vegetation-only 3x3 windows
  5. ROISTATS one row, same columns as RL_WF02a, incl. VIBEdex = E_t * d_rel,
              VIBEdex_rel and VIBEdex_abs
  6. EXPORTS  <DESKTOP_DIR>/eod_<date>_lat<LAT>_lon<LON>/
            sits-all_<sits-year>_lat<LAT>_lon<LON>.csv
            roistats_<tag>.csv
            ppbands+ppstats_<tag>.csv      x, y (UTM m, pixel CENTRES), bands, ppstats
            column-key_<tag>.csv, grid_check_<tag>.csv
            map_<tag>.html, ndvi-hstgrm_<tag>.png, RGB_<tag>.png
            ndvi_ / evi2_ / nirv_ / raoq_ / ndbi_<tag>.tif       noData -9999
            mesh_<tag>.tif                 patches of THIS DATE (diagnostic):
                                           1 patch_id (1 = largest, 0 = no patch)
                                           2 patch_area_m2
     <tag> = <date>_lat<LAT>_lon<LON>

===============
Versions
===============
V4.0 changes (vs V3.3)
  * VIBEdex v4.0 (see vibe_shared_v4_0.py); no growing weeks; relative + absolute value.
  * EVI2 and NIRv added; Rao's Q multi-band, vegetation only; habitat = ndvi >= 0.45.
  * Snow and permanent water masked; EXPORT_CRS checked; bucket folder per run id.

=============
Method notes
=============
  * 20 m bands are resampled to the 10 m grid (nearest by default).
  * MESH patches are cut at the ROI boundary: do not compare different radii.
  * NDVI classes: class i holds EDGES[i] < ndvi <= EDGES[i+1], i.e. (a, b].

---------------------------------------------------------------------------
QUICK START
---------------------------------------------------------------------------
  1. Packages and credentials: see RL_WF02a_v4.0.py.
  2. The D_LIMITS entry printed by RL_WF02a must be in vibe_shared_v4_0.py.
  3. Check ROI_LON_LAT, BUFFER_M, START_DATE / END_DATE, EXPORT_CRS, SITE_NAME below.
     The full year that contains the date of interest must be in the window.
  4. To redraw from existing files: set SELECTED_DATE, RUN_EXPORT = False and
     RUN_DOWNLOAD = False.
  5. Clean the bucket: gcloud storage rm --recursive gs://ag-remote-bucket01/WF01a/
"""
# %%
import importlib
import io
import re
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

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.insert(0, str(HERE))
import vibe_shared_v4_0 as VS                      # noqa: E402
importlib.reload(VS)                               # picks up a newly pasted D_LIMITS entry
from vibe_shared_v4_0 import *                     # noqa: E402,F401,F403
from vibe_shared_v4_0 import _num                  # noqa: E402

# =============================================================================
# CONFIGURATION
# =============================================================================
    # ---- Region of interest and search window ----------------------------------
    # Universidad del Medio Ambiente (UMA), 4, Calle Del Pino,
    # San Mateo Acatitlán, Valle de Bravo, Estado de México, 51200, México

ROI_LON_LAT = [-100.088829, 19.190335]   # Longitude, Latitude

BUFFER_M = 3000                          # circular ROI radius, metres

START_DATE = "2019-01-01"                # the FULL sits year
END_DATE = "2020-01-01"                  # end exclusive

EXPORT_CRS = 'EPSG:32614'                # WGS 84 / UTM zone 14N
GEOTIFF_NODATA = -9999                   # masked pixels in every exported GeoTIFF

# ---- Date selection -------------------------------------------------------------
SELECTED_DATE = None         # None = ask at run time; or e.g. "2019-01-04"

# ---- Value-based grid check (pixel CSV vs every downloaded .tif) -------------
RUN_GRID_CHECK = True        # needs tifffile + imagecodecs (skipped with a message if missing)
GRID_CHECK_TOL = 1e-4        # |tif - csv| <= tol * max(1, |csv|)  (float32 vs CSV text)
GRID_CHECK_MIN_AGREE = 0.999 # share of CSV pixels that must agree at the nominal position

# ---- Graphics -----------------------------------------------------------------
SITE_NAME = "Mexico_Location-01"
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
BUCKET_ROOT = "WF01a"                    # gs://<bucket>/WF01a/<run id>/<tag>/...
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "eod"                    # <DESKTOP_DIR>/eod_<date>_lat<LAT>_lon<LON>

EXPORT_GEOTIFFS = True       # ndvi, evi2, nirv, raoq, ndbi .tif
EXPORT_MESH_TIF = True       # mesh .tif
EXPORT_RGB = True
MAKE_MAP = True
RUN_EXPORT = True
RUN_DOWNLOAD = True
EXPORT_TIMEOUT_S = 45 * 60
POLL_EVERY_S = 15

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert len(LABELS) == len(COLORS) == len(EDGES) - 1, "EDGES / LABELS / COLORS mismatch."
assert NDVI_THRESHOLD in EDGES, "Put NDVI_THRESHOLD in EDGES so the map shows the excluded class."
assert 0.0 < GRID_CHECK_MIN_AGREE <= 1.0
_ndays = (pd.Timestamp(END_DATE) - pd.Timestamp(START_DATE)).days
if _ndays not in (365, 366):
    print(f"WARNING: the search window has {_ndays} days; the annual structure needs the "
          "full sits year (as in RL_WF02a).")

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
# KEYS, TAGS AND D_LIMITS CHECK (before any GEE work)
# =============================================================================
_lon, _lat = ROI_LON_LAT
_dd = LATLON_DECIMALS
LATLON_TAG = LATLON_PREFIX or f"lat{_lat:.{_dd}f}_lon{_lon:.{_dd}f}"
RUN_ID = make_run_id(BUFFER_M, EXPORT_CRS)
D_KEY = limits_key(_lat, _lon, RUN_ID)
if D_KEY not in D_LIMITS:
    sys.exit(f"D_LIMITS has no entry {D_KEY!r}.\nRun RL_WF02a_v4.0.py for this ROI and paste "
             "the entry it prints into vibe_shared_v4_0.py.")
_y0 = pd.Timestamp(START_DATE).strftime("%Y")
_y1 = (pd.Timestamp(END_DATE) - pd.Timedelta(days=1)).strftime("%Y")
YEAR_TAG = _y0 if _y0 == _y1 else f"{_y0}-{_y1}"

# %%
# =============================================================================
# CREDENTIALS, REGION OF INTEREST (ROI), GRID, COLLECTION
# =============================================================================
project_id = gee_init()
ctx = make_context(_lon, _lat, BUFFER_M, EXPORT_CRS, START_DATE, END_DATE)
area_of_interest = ctx.aoi                   # circle: all statistics and CSVs
aoi_box = area_of_interest.bounds()          # square: RGB image
export_proj = ctx.proj                       # 10 m grid, edges on multiples of 10 m
metre_proj = ee.Projection(EXPORT_CRS)       # 1 unit = 1 m (coordinates)
CRS_TRANSFORM = ctx.transform

roi_x, roi_y = ctx.roi.transform(EXPORT_CRS, 0.01).coordinates().getInfo()
print(f"ROI centre: E {roi_x:.1f}, N {roi_y:.1f}  ({EXPORT_CRS})")
print(f"Run id: {RUN_ID}")
print(f"Mask: {CLOUD_MASK_VALUE}")
_w = 2 * RAOQ_RADIUS_PX + 1
print(f"Rao's Q: bands {RAOQ_INPUT}, standardised, vegetation only, window {_w}x{_w}")

# %%
# =============================================================================
# SEARCH: AVAILABLE DATES FOR THE ROI (one row per date, computed server-side)
# =============================================================================
dates_df = date_table(ctx)
with pd.option_context("display.max_rows", None, "display.width", 120,
                       "display.float_format", "{:.1f}".format):
    print(dates_df)
print(f"(roi_clear_pct uses the {MASK_TXT} mask)")

# %%
# =============================================================================
# PAUSE: USER SELECTS ONE DATE
# =============================================================================
available = dates_df["date"].tolist()
QUIT_WORDS = ("q", "quit", "exit")


def safe_input(prompt):
    try:
        return input(prompt)
    except EOFError:
        sys.exit("No interactive input available. Set SELECTED_DATE in the configuration.")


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

# %%
# =============================================================================
# OUTPUT FOLDER  (single folder for ALL local outputs and downloads)
# =============================================================================
RUN_TAG = f"{SELECTED_DATE}_{LATLON_TAG}"            # <date>_lat<LAT>_lon<LON>
OUTPUT_DIR = DESKTOP_DIR / f"{FOLDER_PREFIX}_{RUN_TAG}"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
BUCKET_DIR = f"{BUCKET_ROOT}/{RUN_ID}/{RUN_TAG}"

SITS_ALL_CSV = OUTPUT_DIR / f"sits-all_{YEAR_TAG}_{LATLON_TAG}.csv"
ROISTATS_CSV = OUTPUT_DIR / f"roistats_{RUN_TAG}.csv"
PIXELS_CSV = OUTPUT_DIR / f"ppbands+ppstats_{RUN_TAG}.csv"
COLUMN_KEY_CSV = OUTPUT_DIR / f"column-key_{RUN_TAG}.csv"
GRID_CHECK_CSV = OUTPUT_DIR / f"grid_check_{RUN_TAG}.csv"
MAP_HTML = OUTPUT_DIR / f"map_{RUN_TAG}.html"
PLOT_PNG = OUTPUT_DIR / f"ndvi-hstgrm_{RUN_TAG}.png"
RGB_PNG = OUTPUT_DIR / f"RGB_{RUN_TAG}.png"

PRODUCTS = {   # product: (bucket file stem, local file stem)
    "roistats": ("roistats-gee", None),          # raw GEE tables: read into memory only
    "structure": ("structure-gee", None),
    "pixels": ("ppbands-ppstats", "ppbands+ppstats"),
    "ndvi": ("ndvi", "ndvi"),
    "evi2": ("evi2", "evi2"),
    "nirv": ("nirv", "nirv"),
    "raoq": ("raoq", "raoq"),
    "ndbi": ("ndbi", "ndbi"),
    "mesh": ("mesh", "mesh"),
}
MEMORY_PRODUCTS = ("roistats", "structure")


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
# EXTRACT: BANDS FOR THE SELECTED DATE (all tiles of the day mosaicked)
# =============================================================================
d0 = ee.Date(SELECTED_DATE)
day_collection = ctx.listing.filterDate(d0, d0.advance(1, "day"))
day_all = ctx.all.filterDate(d0, d0.advance(1, "day"))
tiles_used = day_collection.aggregate_array("MGRS_TILE").getInfo()
n_all_tiles = day_all.size().getInfo()
print("Tiles on this date (used):", tiles_used)
if n_all_tiles > len(tiles_used):
    print(f"  WARNING: {n_all_tiles - len(tiles_used)} tile(s) of this date were dropped by "
          f"the scene cloud filter (< {SCENE_CLOUD_MAX}%). Use CLOUD_MASK_METHOD = 'csplus' "
          "with CSPLUS_SCENE_CLOUD_MAX = 100 to keep them.")

bands_img = day_image(ctx, SELECTED_DATE)
rgb_src = day_collection.map(lambda im: scale_bands(im, RGB_APPLY_CLOUD_MASK)).mosaic()

# %%
# =============================================================================
# PPSTATS + ROISTATS GRAPH + ANNUAL STRUCTURE (shared with WF02a)
# =============================================================================
pp = compute_ppstats(ctx, bands_img)
ndvi, habitat, ndbi, built, raoq = pp.ndvi, pp.habitat, pp.ndbi, pp.built, pp.raoq

roistat_values, patch_img = roistats_values(ctx, SELECTED_DATE, bands_img, pp)
roistats_fc = ee.FeatureCollection([ee.Feature(None, roistat_values)])

STRUCT_DATES, STRUCT_CLEAR = structure_dates(dates_df)
structure_fc = ee.FeatureCollection(
    [annual_structure(ctx, STRUCT_DATES, STRUCT_CLEAR, YEAR_TAG)])

# MESH patch raster of this date: band 1 patch_id (1 = largest), band 2 patch_area_m2.
# 0 = valid pixel inside the ROI, not in a patch (ndvi < T_mesh).
# Masked pixels AND the area outside the ROI -> GEOTIFF_NODATA (-9999).
valid_px = ndvi.mask().gt(0)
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
                        .multiply(habitat)             # ndvi < T_mesh -> 0
                        .updateMask(valid_px)          # masked / no data -> -9999
                        .toFloat()
                        .clip(area_of_interest))       # outside ROI -> -9999

# %%
# =============================================================================
# PIXEL TABLE: x, y (10 m PIXEL CENTRES, UTM m), bands, ndvi, raoq, ndbi, evi2, nirv
# =============================================================================
PIXEL_SCHEMA = (
    [("x", f"easting of the 10 m pixel CENTRE (m, {EXPORT_CRS})"),
     ("y", f"northing of the 10 m pixel CENTRE (m, {EXPORT_CRS})")]
    + [(b, f"{b} surface reflectance 0-1 ({BAND_INFO.get(b, 'S2 band')}"
           f"{', resampled to 10 m' if '20 m' in BAND_INFO.get(b, '') else ''})")
       for b in BANDS]
    + [("ndvi", "(B8 - B4)/(B8 + B4)"),
       ("raoq", f"Rao's Q of {RAOQ_INPUT}, standardised, {_w}x{_w} "
                "(empty = window not complete or not all vegetation)"),
       ("ndbi", f"({NDBI_SWIR} - {NDBI_NIR})/({NDBI_SWIR} + {NDBI_NIR})"),
       ("evi2", "2.5(B8 - B4)/(B8 + 2.4 B4 + 1)"),
       ("nirv", "ndvi * B8")]
)
PIXEL_CSV_COLUMNS = [c for c, _ in PIXEL_SCHEMA]

# Sample the 1 m coordinate at the 10 m sample point, then snap it to the
# 10 m pixel centre: floor(c / S) * S + S/2 (same grid as the GeoTIFF exports).
S = EXPORT_SCALE
xy = (ee.Image.pixelCoordinates(metre_proj)
      .divide(S).floor().multiply(S).add(S / 2).rename(["x", "y"]))
pixel_image = (ee.Image.cat([xy, bands_img, ndvi, raoq, ndbi, pp.evi2, pp.nirv])
               .clip(area_of_interest))

pixels_fc = pixel_image.sample(
    region=area_of_interest,
    projection=export_proj,
    geometries=False,
    dropNulls=False,
    tileScale=TILE_SCALE,
).filter(ee.Filter.notNull(["ndvi"]))

# --- column key (letters = spreadsheet column positions), written locally
key_rows = []
for fname, schema in ((ROISTATS_CSV.name, [(c, d) for c, _, d in ROISTATS_SCHEMA]),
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
# EXPORTS -> Google Cloud Storage  (started together, polled together; a failed task is
# reported and the others keep running)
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
        ("structure", lambda: start_table_export(structure_fc, "structure", STRUCT_COLUMNS)),
        ("pixels", lambda: start_table_export(pixels_fc, "pixels", PIXEL_CSV_COLUMNS)),
    ]
    if EXPORT_GEOTIFFS:
        for _p, _img in (("ndvi", ndvi), ("evi2", pp.evi2), ("nirv", pp.nirv),
                         ("raoq", raoq), ("ndbi", ndbi)):
            jobs.append((_p, lambda p=_p, im=_img: start_export(
                im.clip(area_of_interest).toFloat(), p, area_of_interest)))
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
# DOWNLOAD FROM BUCKET  -> OUTPUT_DIR (renamed .tif / .csv); raw tables -> memory
# =============================================================================
raw_tables = {}
if RUN_DOWNLOAD:
    client = storage.Client(project=project_id)
    bucket = client.bucket(BUCKET_NAME)

    # Only completed exports; without RUN_EXPORT: every product of this run tag
    products = export_completed if RUN_EXPORT else list(PRODUCTS)
    downloaded = []
    for prod in products:
        blobs = [b for b in client.list_blobs(bucket, prefix=blob_prefix(prod))
                 if b.name.endswith((".tif", ".csv"))]
        if prod in MEMORY_PRODUCTS:
            csvs = [b for b in blobs if b.name.endswith(".csv")]
            if csvs:
                newest = max(csvs, key=lambda b: b.updated.timestamp() if b.updated else 0.0)
                raw_tables[prod] = pd.read_csv(io.StringIO(newest.download_as_text()))
                print("Read into memory:", newest.name)
            continue
        for blob in blobs:
            dest = local_file(prod, blob.name)
            blob.download_to_filename(str(dest))
            downloaded.append(dest)
            print("Downloaded", blob.name, "->", dest.name)

    if not downloaded and not raw_tables:
        print(f"Nothing downloaded from gs://{BUCKET_NAME}/{BUCKET_DIR}/ for {products}.")

for _prod in [p for p in PRODUCTS if p not in MEMORY_PRODUCTS]:
    _local = sorted(OUTPUT_DIR.glob(f"{PRODUCTS[_prod][1]}_{RUN_TAG}*.*"))
    _local = [x for x in _local if x.suffix in (".csv", ".tif")]
    if (_prod in export_failed or _prod in export_unfinished) and _local:
        print(f"WARNING: {_prod} did not complete in this run; the local "
              f"{', '.join(x.name for x in _local)} is from an EARLIER run.")

# %%
# =============================================================================
# ROISTATS + VIBEdex  -> roistats_<date>_lat<LAT>_lon<LON>.csv
# =============================================================================
roistats = {}            # internal names (for the report, graphic and map)
rs_int = None
if set(MEMORY_PRODUCTS) <= set(raw_tables) and not raw_tables["roistats"].empty:
    rs_int = roistats_internal(raw_tables["roistats"])
    _st = raw_tables["structure"].iloc[0]
    rs_int["coherence_yr"] = _num(_st["coherence"])
    rs_int["raoq_yr"] = _num(_st["raoq"])
    rs_source = "GEE export of this run"
elif ROISTATS_CSV.is_file():
    _old = pd.read_csv(ROISTATS_CSV)
    if "run_id" in _old.columns:
        rs_int = roistats_internal(_old)
        rs_source = f"existing local {ROISTATS_CSV.name}"
        if any(p in export_failed or p in export_unfinished for p in MEMORY_PRODUCTS):
            print(f"WARNING: roistats / structure did not complete in this run; using "
                  f"{rs_source} (EARLIER run).")
    else:
        print(f"NOTE: {ROISTATS_CSV.name} is from an earlier version (no run_id) - not used.")

if rs_int is None or rs_int.empty:
    print("ROI statistics not available (no GEE result, no usable local roistats file).")
else:
    rs_int = rs_int.iloc[[0]].copy()
    _rid = str(rs_int.iloc[0]["run_id"])
    print(f"\nVIBE INDEX v4.0  (roistats from {rs_source})")
    abs_scale_note()
    if _rid != RUN_ID:
        print(f"NOTE: roistats run id {_rid} differs from this configuration {RUN_ID}.")
    try:
        lims = get_d_limits(limits_key(_lat, _lon, _rid))
    except (KeyError, ValueError) as exc:
        sys.exit(str(exc.args[0]))
    print(f"d reference limits ({lims['source']}): coherence {lims['coh'][0]:.4f} - "
          f"{lims['coh'][1]:.4f} | Rao's Q {lims['raoq'][0]:.4f} - {lims['raoq'][1]:.4f} | "
          f"V_ref {lims['v_ref']:.6f}")
    rs_int, vibe_comp = add_vibe(rs_int, lims, _lat, _lon)
    print("  " + vibe_line(vibe_comp.iloc[0]))
    print("  (VIBEdex_rel of ONE date follows the season; 100 = normal applies to the "
          "annual H of RL_WF02a)")
    roistats_table(rs_int).to_csv(ROISTATS_CSV, index=False)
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
        _px = pd.read_csv(PIXELS_CSV, usecols=[
            c for c in ("x", "y", "ndvi", "evi2", "nirv", "raoq", "ndbi") if c in _hdr])
        _x, _y = _px["x"].to_numpy(float), _px["y"].to_numpy(float)
        _ndvi = _px["ndvi"].to_numpy(float)
        with np.errstate(invalid="ignore"):
            _hab_ref = np.where(np.isfinite(_ndvi), (_ndvi >= TM).astype(float), np.nan)

        def _band0(b):
            return b[0]

        def _in_patch(b):
            with np.errstate(invalid="ignore"):
                return np.where(np.isfinite(b[0]), (b[0] > 0).astype(float), np.nan)

        _checks = [(c, c, _band0, _px[c].to_numpy(float) if c in _px else None)
                   for c in ("ndvi", "evi2", "nirv", "raoq", "ndbi")]
        _checks.append(("mesh", f"ndvi >= {TM:g}  <->  patch_id > 0", _in_patch, _hab_ref))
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
# REPORT ROISTATS
# =============================================================================
if ROISTATS_CSV.is_file() and roistats:
    _rs_file = pd.read_csv(ROISTATS_CSV).iloc[0].to_dict()
    print(f"\nROI statistics - {SITE_NAME} {SELECTED_DATE}  ({ROISTATS_CSV.name})")
    for k in ROISTATS_COLUMNS:
        print(f"  {LETTER[k]:>2}  {k:<28} {_rs_file.get(k)}")
else:
    print("ROI statistics CSV not available:", ROISTATS_CSV)

for _name, _ucol, _mcol, _thr in (("NDVI", "ndvi_unbiased", "ndvi_mean_gt", T),
                                  ("NDBI", "ndbi_unbiased", "ndbi_mean_gt", TB)):
    _u, _m = _num(roistats.get(_ucol)), _num(roistats.get(_mcol))
    if np.isfinite(_u) and np.isfinite(_m):
        _rel = f"  ({(_u - _m) / _u * 100:+.2f} % of aggregate)" if _u != 0 else ""
        print(f"{_name} (> {_thr}): aggregate {_u:.5f} - mean-of-pixels {_m:.5f} = "
              f"{_u - _m:+.5f}{_rel}")
    else:
        print(f"{_name} aggregate vs mean-of-pixels: n/a (needs the GEE roistats of this run "
              "/ pixels above the threshold)")


def rs(key, fmt="{:.4f}"):
    """Formatted roistat value (internal name), or 'n/a'."""
    v = _num(roistats.get(key))
    return "n/a" if not np.isfinite(v) else fmt.format(v)

# %%
# =============================================================================
# GRAPHIC: BINNED NDVI MAP + HISTOGRAM -> ndvi-hstgrm_<date>_lat<LAT>_lon<LON>.png
# =============================================================================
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

    x_m, y_m = px["x"].to_numpy(float), px["y"].to_numpy(float)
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
    for _t, _lab in ((T, "T"), (TM, "T_mesh")):
        ax[1].axvline(_t, color="k", linestyle="--", linewidth=1)
        ax[1].text(_t, ax[1].get_ylim()[1] * 0.97, f"  {_lab} {_t:g}", fontsize=8, va="top")
    ax[1].set_title("NDVI distribution")
    ax[1].set_xlabel("NDVI")
    ax[1].set_ylabel("Pixel count")
    ax[1].legend(
        handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(COLORS, LABELS)],
        loc="upper left", title="NDVI class", fontsize=8, title_fontsize=9,
    )

    stats_txt = (
        f"VIBEdex: {rs('VIBEdex')}   |   relative: {rs('VIBEdex_rel', '{:.1f}')}   |   "
        f"absolute: {rs('VIBEdex_abs', '{:.1f}')} ({ABS_SCALE['status']})   |   "
        f"E_t: {rs('activity')}   |   d: {rs('d_rel', '{:.3f}')}   |   "
        f"C (year): {rs('coherence_yr', '{:.3f}')}   |   Q (year): {rs('raoq_yr', '{:.3f}')}"
        f"   |   valid pixels: {rs('n_px_total', '{:,.0f}')}   |   mask: {CLOUD_MASK_VALUE}\n"
        f"Mean NDVI: {rs('ndvi_mean_all', '{:.3f}')}   |   EVI2: {rs('evi2_roi', '{:.3f}')}"
        f"   |   NIRv: {rs('nirv_roi', '{:.3f}')}   |   "
        f"aggregate NDBI (> {TB:g}): {rs('ndbi_unbiased', '{:.3f}')}   |   "
        f"this date: Rao's Q {rs('raoq_roi', '{:.3f}')}, "
        f"MESH (NDVI >= {TM:g}) {rs('mesh_raw_ha', '{:,.1f}')} ha, "
        f"patches {rs('n_patches', '{:,.0f}')}"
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
    print(f"  NDVI within +-0.05 of T_mesh ({TM:g}): "
          f"{(np.abs(vals - TM) <= 0.05).mean() * 100:.1f}% of pixels "
          "(a high share = MESH is sensitive to the threshold)")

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
        rq_max = 2 * rq if np.isfinite(rq) and rq > 0 else 1.0
        outline = ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(area_of_interest)]), 1, 2)
        green = ["d73027", "fee08b", "1a9850"]

        m = geemap.Map(center=[ROI_LON_LAT[1], ROI_LON_LAT[0]], zoom=13)
        m.addLayer(rgb_src.clip(aoi_box),
                   {"bands": ["B4", "B3", "B2"], **RGB_VIS}, f"RGB {SELECTED_DATE}")
        m.addLayer(ndvi.clip(area_of_interest), {"min": 0.0, "max": 0.9, "palette": green},
                   "NDVI (continuous)", shown=False)
        m.addLayer(ndvi_cls, {"min": 0, "max": len(palette) - 1, "palette": palette},
                   "NDVI classes")
        m.addLayer(pp.evi2.clip(area_of_interest), {"min": 0.0, "max": 0.7, "palette": green},
                   "EVI2", shown=False)
        m.addLayer(pp.nirv.clip(area_of_interest), {"min": 0.0, "max": 0.35, "palette": green},
                   "NIRv", shown=False)
        m.addLayer(ndbi.clip(area_of_interest), NDBI_MAP_VIS,
                   "NDBI (continuous)", shown=False)
        m.addLayer(built.selfMask().clip(area_of_interest), {"palette": ["b2182b"]},
                   f"NDBI > {TB:g} (built-up / bare)", shown=False)
        m.addLayer(habitat.selfMask().clip(area_of_interest), {"palette": ["006400"]},
                   f"MESH habitat of the date (NDVI >= {TM:g})", shown=False)
        m.addLayer(raoq.clip(area_of_interest),
                   {"min": 0.0, "max": rq_max, "palette": ["440154", "21918c", "fde725"]},
                   f"Rao's Q, vegetation only ({_w}x{_w})", shown=False)
        m.addLayer(outline, {"palette": ["000000"]}, "ROI")
        m.to_html(str(MAP_HTML))
        print("Map saved:", MAP_HTML)
    except Exception as exc:
        print("Map step skipped:", exc)

# %%
# =============================================================================
# DONE
# =============================================================================
print("\nAll outputs in:", OUTPUT_DIR)
if export_failed or export_unfinished:
    print(f"NOTE: {len(export_failed)} export(s) failed, {len(export_unfinished)} unfinished "
          "(see the export summary above).")
if grid_check_ok is False:
    print(f"NOTE: the grid check found an offset or mismatch - see {GRID_CHECK_CSV.name}.")
elif grid_check_ok:
    print("Grid check: every .tif agrees with the pixel CSV at the same x/y.")
print("Done.")
