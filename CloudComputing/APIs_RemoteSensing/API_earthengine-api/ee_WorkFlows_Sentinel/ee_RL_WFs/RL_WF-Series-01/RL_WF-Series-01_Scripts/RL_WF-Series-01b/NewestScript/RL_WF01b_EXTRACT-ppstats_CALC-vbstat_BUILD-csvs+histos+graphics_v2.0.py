#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 31 14:55:18 2026
v2.0: 2026 (merge of A_Template ... _V1.9 and RL_WF01b_CALC-vbstat_BUILD-tif-pngs_v1.1)

@author: bruce-vdb, claude

---------------------------------------------------------------------------
RL_WF01b_EXTRACT-ppstats_CALC-vbstat_BUILD-csvs+histos+graphics_v2.0.py
---------------------------------------------------------------------------
ONE script that does the work of:
  (i)  A_Template_GEOTIFF-1_EXTRACT-ppstat_BUILD-csv+histo+graphics_V1.9.py
       (per-pixel statistics: NDVI, RAOQ, ...)
  (ii) RL_WF01b_CALC-vbstat_BUILD-tif-pngs_v1.1.py
       (MESH graphics + VIBE Index)

  PART A  PER-PIXEL STATISTICS (one run per entry in PPSTAT_JOBS)
    For each GeoTIFF (e.g. NDVI, RAOQ):
      1) tags / GeoTIFF metadata -> .txt
      2) continuous map + histogram -> .png
      3) classified map -> .png   (class scheme from CLASS_SCHEMES, or the
         quantile DEFAULT_SCHEME for any PPSTAT without an entry)
      4) x, y, <ppstat>-in-tif table -> .csv
    Output folder: <tif folder>/GeospatialDisplays+Data_<PPSTAT>

  PART B  MESH GRAPHICS (newest *_mesh_patches.tif in DATA_DIR, or FILE_PREFIX)
      1) tags .txt, 2) patch-area map + patch-size distribution .png,
      3) patch-ID ("classes") map .png, 4) x, y, patch_id, patch_area_m2 .csv
    Output folder: <DATA_DIR>/GeospatialDisplays+Data_MESH

  PART C  VIBE INDEX (from the matching *_roistats.csv)
        VIBE Index = m * f^2 * (1/A)^exponent * d
          m = ratio_gt_0p25_to_total (G), f = growing weeks / 52,
          A = ndvi_unbiased (H); exponent chosen by comparing A (not 1/A):
              [0.2,0.4) -> 2.0 | [0.4,0.6) -> 2.5 | [0.6,1.0] -> 3.0
          d = from mesh_relative (J) and raoq_roi (I), High > 0.5 >= Low:
              MESH High & RaoQ Low -> 0.8 | MESH High & RaoQ High -> 1.3
              MESH Low  & RaoQ Low -> 0.7 | MESH Low  & RaoQ High -> 0.6
      -> <prefix>_VIBE-Index.csv (date, Lat, Lon, VIBE-Index)
      -> <prefix>_VIBE-Index_components.csv (audit trail)
    Output folder: <DATA_DIR>/GeospatialDisplays+Data_MESH
    The script PAUSES here and asks for the number of growing weeks (1-52),
    unless GROWING_WEEKS is set.

Outputs (identical to the two separate scripts)
  GeospatialDisplays+Data_<PPSTAT>   (one folder per PPSTAT job, e.g. NDVI, RAOQ)
    <tif stem>_tags.txt
    <tif stem>_<PPSTAT>_<site>_map.png
    <tif stem>_<PPSTAT>_<site>_classes.png
    <tif stem>.csv
  GeospatialDisplays+Data_MESH
    <tif stem>_tags.txt
    <tif stem>_MESH_<site>_map.png
    <tif stem>_MESH_<site>_patches.png
    <tif stem>.csv
    <prefix>_VIBE-Index.csv
    <prefix>_VIBE-Index_components.csv
  (<site> = lat..._lon... when SITE_NAME = "LatLon", else SITE_NAME)

Notes kept from the source scripts
  * PART A: nodata comes from tifffile's page.nodata (as in V1.9).
  * PART B: tifffile reports nodata = 0 when there is NO GDAL_NODATA tag.
    For MESH, 0 is a real value (non-patch pixel), so nodata is only applied
    when the GDAL_NODATA tag is present. The MESH file is read as
    (rows, cols, bands), so the bands are moved first before use.
  * Quantile class breaks (DEFAULT_SCHEME) differ from scene to scene; use
    mode="fixed" in CLASS_SCHEMES to compare dates or sites on one scale.

Cells are marked with "# %%" so they run individually in Spyder:
  run the IMPORTS, PARAMETERS and all FUNCTION cells first, then the RUN cells.

---------------------------------------------------------------------------
  QUICK START
---------------------------------------------------------------------------
  1. Packages (in the ai-apis venv):
   <<< bash
          cd ~/spyder-6/envs && source ./ai-apis/bin/activate
          pip install --upgrade numpy pandas matplotlib tifffile imagecodecs pyproj
          deactivate
   >>>
   NB. Restart the Spyder kernel after package updates.

  2. Edit DATA_DIR, PPSTAT_JOBS (file names) and, if needed, FILE_PREFIX,
     SITE_NAME, PPSTAT_YEAR, MESH_YEAR, GROWING_WEEKS.

  3. Run:  python3 RL_WF01b_EXTRACT-ppstats_CALC-vbstat_BUILD-csvs+histos+graphics_v2.0.py
     (or cell by cell in Spyder).
"""

# %%
#=================================================
# IMPORTS
#=================================================
from pathlib import Path
from types import SimpleNamespace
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
RUN_PPSTATS = True      # PART A  (NDVI, RAOQ, ... per-pixel statistics)
RUN_MESH_VIBE = True    # PART B + C (MESH graphics, then VIBE Index)

# ---- Common ------------------------------------------------------------------
DATA_DIR = "/home/bruce-vdb/Desktop/SENTINEL2_-100.088829,19.190335_2022-01-06"   # folder holding all input files

SITE_NAME = "LatLon"   # "LatLon" = use the ROI centre coordinates; or any text, e.g. "UMA"
LATLON_DECIMALS = 5    # decimals for latitude / longitude (5 = ~1 m)

# Optional: exact ROI centre [lon, lat] for the rings and the LatLon label.
# None = centre of the raster (or CENTER_X / CENTER_Y below if set)
CENTER_LON_LAT = None            # e.g. [-100.088829, 19.190335]
CENTER_X, CENTER_Y = None, None  # None = centre of the raster; or UTM easting / northing

# True: .png names carry <PPSTAT>_<site>; False: old names <tif stem>_map.png etc.
PNG_NAME_WITH_SITE = True

FALLBACK_EPSG = 32614  # CRS used if the GeoTIFF has no EPSG key (WGS 84 / UTM 14N)
MAX_LEN = 500          # truncate very long tag values in the .txt (e.g. strip offsets)

# Reference circles (radius in metres, same units as the UTM coordinates)
RING_RADII = [100, 500, 1000, 2000]
RING_COLOR = "black"
RING_LW = 0.8                     # thin line
RING_LABELS = True                # print distance label next to each circle

# ---- PART A: per-pixel statistics ---------------------------------------------
# One entry per GeoTIFF. Required keys: PPSTAT, TIF_NAME.
# Optional keys: TIF_DIR (default DATA_DIR), YEAR (default PPSTAT_YEAR),
#                MAP_TITLE_OVERRIDE, CLASS_TITLE_OVERRIDE (default None).
PPSTAT_JOBS = [
    dict(PPSTAT="NDVI", TIF_NAME="UMA_S2_20220106_ndvi.tif"),
    dict(PPSTAT="RAOQ", TIF_NAME="UMA_S2_20220106_raoq.tif"),
]
PPSTAT_YEAR = "2022"   # text, so a range such as "2021-2022" also works

BAND = 0        # only used if the file has more than one band
SCALE = 1.0     # set to 10000 if values look like -10000..10000 (scaled integers)

# Continuous map colour scale
AUTO_SCALE = True          # True: vmin/vmax from percentiles of this file's data
PCT_LOW, PCT_HIGH = 2, 98  # percentiles used when AUTO_SCALE is True
VMIN_FIXED, VMAX_FIXED = 0.1, 0.85   # used when AUTO_SCALE is False (NDVI-scale values)

HIST_BINS = 60   # histogram bins, same for every PPSTAT

# Class schemes, one entry per PPSTAT (matched case-insensitively)
# mode="fixed"    : edges / labels / colors used as given. len(edges) must be
#                   len(labels) + 1 and len(colors) == len(labels).
# mode="quantile" : edges are the quantiles of THIS scene's valid pixels.
# cmap = continuous-map colormap, hist_color = histogram bar colour.
CLASS_SCHEMES = {
    "NDVI": dict(
        mode="fixed",
        edges=[-1.0, 0.2, 0.4, 0.6, 0.8, 1.0],
        labels=[
            "< 0.2  (bare / very sparse)",
            "0.2 - 0.4  (sparse veg)",
            "0.4 - 0.6  (moderate veg)",
            "0.6 - 0.8  (dense veg)",
            ">= 0.8  (very dense veg)",
        ],
        colors=["#d73027", "#fee08b", "#a6d96a", "#1a9641", "#00441b"],
        cmap="RdYlGn",
        hist_color="seagreen",
    ),
    # Example of fixed breaks for Rao's Q (set the numbers from your own data):
    # "RaoQ": dict(
    #     mode="fixed",
    #     edges=[0.0, 0.05, 0.10, 0.15, 0.20, 1.0],
    #     labels=["< 0.05  (very low)", "0.05 - 0.10  (low)", "0.10 - 0.15  (moderate)",
    #             "0.15 - 0.20  (high)", ">= 0.20  (very high)"],
    #     colors=["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"],
    #     cmap="viridis", hist_color="steelblue",
    # ),
}

# Used for any PPSTAT that has no entry above (e.g. "RAOQ")
DEFAULT_SCHEME = dict(
    mode="quantile",
    n_classes=5,
    names=["very low", "low", "moderate", "high", "very high"],
    cmap="viridis",
    hist_color="steelblue",
)

# ---- PART B: MESH --------------------------------------------------------------
FILE_PREFIX = None                      # None = newest *_mesh_patches.tif; or e.g. "UMA_S2_20220106"
MESH_SUFFIX = "_mesh_patches.tif"
ROISTATS_SUFFIX = "_roistats.csv"

MESH_PPSTAT = "MESH"   # used in titles, file names and the output folder name
MESH_YEAR = None       # None = year taken from the roistats date; or text, e.g. "2022"
MESH_MAP_TITLE_OVERRIDE = None
MESH_CLASS_TITLE_OVERRIDE = None

# Band names (GDAL band descriptions) inside *_mesh_patches.tif
BAND_ID_NAME = "patch_id"
BAND_AREA_NAME = "patch_area_m2"

SCALEBAR_M = None      # None = chosen automatically, about 1/5 of the map width

AREA_CMAP = "viridis"              # continuous patch-area map (log scale, ha)
PATCH_CMAP = "tab20"               # patch-ID map, one colour per patch
NONPATCH_COLOR = "#d9c7a7"         # pixels inside the ROI that are not in a patch
OUTSIDE_COLOR = "white"            # outside the ROI (NaN)
MESH_HIST_COLOR = "steelblue"

# ---- PART C: VIBE Index ---------------------------------------------------------
GROWING_WEEKS = None   # None = PAUSE and ask the user (1-52); or a number for batch runs
WEEKS_PER_YEAR = 52

NDVI_THRESHOLD_COL = "ratio_gt_0p25_to_total"   # m  (column G)
A_COL = "ndvi_unbiased"                          # A  (column H)
RAOQ_COL = "raoq_roi"                            # Rao Q for d (column I)
MESH_COL = "mesh_relative"                       # MESH for d (column J)

# A-exponent bins: (lower, upper, exponent). Lower edge inclusive, upper edge
# exclusive, except the last bin, which includes 1.0.
A_EXPONENT_BINS = [
    (0.2, 0.4, 2.0),
    (0.4, 0.6, 2.5),
    (0.6, 1.0, 3.0),
]

# d-factor table. High = value > HIGH_LOW_SPLIT, Low = value <= HIGH_LOW_SPLIT
HIGH_LOW_SPLIT = 0.5
D_FACTOR = {   # (MESH class, RaoQ class): d
    ("High", "Low"): 0.8,
    ("High", "High"): 1.3,
    ("Low", "Low"): 0.7,
    ("Low", "High"): 0.6,
}


# %%
#=================================================
# SHARED HELPERS (folders, tags, georeferencing, centre, labels, map decorations)
#=================================================
def banner(text):
    line = "=" * max(60, len(text) + 4)
    print(f"\n{line}\n  {text}\n{line}")


def make_out_dir(base_dir, ppstat):
    """<base_dir>/GeospatialDisplays+Data_<PPSTAT> (spaces -> '-'), created if missing."""
    out_dir = Path(base_dir) / f"GeospatialDisplays+Data_{ppstat.replace(' ', '-')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def write_tags(tif_path, out_dir):
    """Write TIFF tags / GeoTIFF metadata to <stem>_tags.txt (file name as header)."""
    txt_path = out_dir / f"{tif_path.stem}_tags.txt"
    with tifffile.TiffFile(tif_path) as tif, open(txt_path, "w", encoding="utf-8") as f:
        title = f"TIFF FILE: {tif_path.name}"
        f.write("=" * len(title) + "\n")
        f.write(title + "\n")
        f.write(f"Path: {tif_path}\n")
        f.write(f"Pages: {len(tif.pages)}\n")
        f.write("=" * len(title) + "\n\n")

        for i, page in enumerate(tif.pages):
            f.write(f"--- Page {i} ---\n")
            f.write(f"shape: {page.shape}, dtype: {page.dtype}, "
                    f"compression: {page.compression.name}\n")
            data = page.asarray().astype("float64")
            f.write(f"min: {np.nanmin(data)}, max: {np.nanmax(data)}, "
                    f"mean: {np.nanmean(data):.4f}\n")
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
    """Pixel -> coordinate mapping (top-left origin) and imshow extent."""
    sx, sy = meta["ModelPixelScale"][:2]
    x0, y0 = meta["ModelTiepoint"][3:5]
    nrows, ncols = shape
    extent = [x0, x0 + ncols * sx, y0 - nrows * sy, y0]   # left, right, bottom, top
    return SimpleNamespace(sx=sx, sy=sy, x0=x0, y0=y0,
                           nrows=nrows, ncols=ncols, extent=extent)


def resolve_epsg(meta, coerce_int):
    """EPSG code from the GeoTIFF keys.
    coerce_int=False : PART A rule (V1.9)  - fallback unless already an int
    coerce_int=True  : PART B rule (v1.1)  - try int(), fallback on failure
    """
    epsg = meta.get("ProjectedCSTypeGeoKey") or FALLBACK_EPSG
    if coerce_int:
        try:
            epsg = int(epsg)
        except (TypeError, ValueError):
            epsg = FALLBACK_EPSG
    elif not isinstance(epsg, int):
        epsg = FALLBACK_EPSG
    return epsg


def make_transformers(epsg):
    to_wgs84 = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
    to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    return to_wgs84, to_utm


def roi_centre(extent, to_wgs84, to_utm):
    """Ring / label centre: CENTER_LON_LAT, else CENTER_X/Y, else raster centre.
    Returns cx, cy (UTM) and center_lon, center_lat. Globals are not modified."""
    cx_set, cy_set = CENTER_X, CENTER_Y
    if CENTER_LON_LAT is not None:
        cx_set, cy_set = to_utm.transform(*CENTER_LON_LAT)
    cx = cx_set if cx_set is not None else (extent[0] + extent[1]) / 2
    cy = cy_set if cy_set is not None else (extent[2] + extent[3]) / 2
    center_lon, center_lat = to_wgs84.transform(cx, cy)
    return cx, cy, center_lon, center_lat


def site_strings(center_lat, center_lon):
    """(label for titles, tag for file names)."""
    d = LATLON_DECIMALS
    if SITE_NAME == "LatLon":
        return (f"lat {center_lat:.{d}f}, lon {center_lon:.{d}f}",
                f"lat{center_lat:.{d}f}_lon{center_lon:.{d}f}")
    return SITE_NAME, SITE_NAME.replace(" ", "-")


def png_paths(out_dir, stem, ppstat, site_tag, second_name):
    """(<..>_map.png, <..>_<second_name>.png)  second_name = 'classes' or 'patches'."""
    ppstat_tag = ppstat.replace(" ", "-")
    if PNG_NAME_WITH_SITE:
        return (out_dir / f"{stem}_{ppstat_tag}_{site_tag}_map.png",
                out_dir / f"{stem}_{ppstat_tag}_{site_tag}_{second_name}.png")
    return (out_dir / f"{stem}_map.png",
            out_dir / f"{stem}_{second_name}.png")


def draw_rings(axis, cx, cy):
    """Thin black dashed circles (RING_RADII, metres) around (cx, cy)."""
    xlim, ylim = axis.get_xlim(), axis.get_ylim()   # keep the map extent unchanged
    for r in RING_RADII:
        axis.add_patch(Circle((cx, cy), r, fill=False, edgecolor=RING_COLOR,
                              linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5))
        if RING_LABELS:
            dd = r / np.sqrt(2)                       # label at 45 degrees, upper right
            axis.text(cx + dd, cy + dd, f"{r} m", fontsize=7, ha="left", va="bottom",
                      zorder=6, bbox=dict(facecolor="white", alpha=0.7,
                                          edgecolor="none", pad=1))
    axis.set_xlim(xlim)
    axis.set_ylim(ylim)


def _nice_length(width_m):
    """Round scale-bar length (1, 2, 5 x 10^n m) close to 1/5 of the map width."""
    target = width_m / 5
    p = 10 ** np.floor(np.log10(target))
    return max(s * p for s in (1, 2, 5) if s * p <= target)


def draw_scalebar(axis, length_m=None):
    """Black/white metric scale bar in the lower-left corner of the map."""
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


def ppstat_tif_path(job):
    """TIF_DIR (or DATA_DIR) / TIF_NAME for a PART A job."""
    tif_dir = job.get("TIF_DIR") or DATA_DIR
    return Path(tif_dir).expanduser() / job["TIF_NAME"]


def preflight():
    """Check all inputs BEFORE any processing, so a missing file stops the run early."""
    problems = []
    data_path = Path(DATA_DIR).expanduser()
    if not data_path.is_dir():
        problems.append(f"DATA_DIR is not a folder: {data_path}")
    if RUN_PPSTATS:
        for job in PPSTAT_JOBS:
            p = ppstat_tif_path(job)
            if not p.is_file():
                problems.append(f"[{job['PPSTAT']}] no .tif found at: {p} "
                                f"(check TIF_NAME / TIF_DIR in PPSTAT_JOBS)")
    if RUN_MESH_VIBE and data_path.is_dir():
        if not list(data_path.glob(f"*{MESH_SUFFIX}")):
            problems.append(f"No *{MESH_SUFFIX} found in {data_path}")
        if not list(data_path.glob(f"*{ROISTATS_SUFFIX}")):
            problems.append(f"No *{ROISTATS_SUFFIX} found in {data_path}")
        if GROWING_WEEKS is not None and not 1 <= int(GROWING_WEEKS) <= WEEKS_PER_YEAR:
            problems.append(f"GROWING_WEEKS must be 1-{WEEKS_PER_YEAR}, got {GROWING_WEEKS}")
    if problems:
        raise FileNotFoundError("Preflight check failed:\n  - " + "\n  - ".join(problems))
    print("Preflight check OK: all input files found.")


# %%
#=================================================
# PART A FUNCTIONS: PER-PIXEL STATISTIC (NDVI, RAOQ, ...)
#=================================================
def load_ppstat_raster(tif_path):
    """Read the PPSTAT band, mask nodata / non-finite values, apply SCALE."""
    with tifffile.TiffFile(tif_path) as tif:
        data = tif.asarray().astype("float64")
        meta = tif.geotiff_metadata
        nodata = getattr(tif.pages[0], "nodata", None)

    print("raw shape:", data.shape)
    data = np.squeeze(data)
    if data.ndim == 3:                       # multi-band file: pick one band
        data = data[BAND]
    if nodata is not None:
        data[data == nodata] = np.nan
    data[~np.isfinite(data)] = np.nan
    return np.ma.masked_invalid(data / SCALE), meta


def build_class_scheme(ppstat, data):
    """Fixed breaks from CLASS_SCHEMES, or quantile classes of this scene."""
    key = next((k for k in CLASS_SCHEMES if k.lower() == ppstat.lower()), None)
    scheme = CLASS_SCHEMES[key] if key else DEFAULT_SCHEME
    cmap_name = scheme["cmap"]

    if scheme["mode"] == "fixed":
        edges = list(scheme["edges"])
        labels = list(scheme["labels"])
        colors = list(scheme["colors"])
    else:                                            # quantile classes of this scene
        vals = data.compressed()
        e = np.unique(np.quantile(vals, np.linspace(0, 1, scheme["n_classes"] + 1)))
        if e.size < 3:
            raise ValueError(f"{ppstat}: too few distinct values for quantile classes.")
        e[0] -= 1e-9                                 # keep min / max inside the outer classes
        e[-1] += 1e-9
        edges = [float(x) for x in e]
        n = len(edges) - 1
        names = scheme.get("names") or []
        if len(names) != n:
            names = [f"Q{i + 1}" for i in range(n)]
        labels = [f"{edges[i]:.3f} - {edges[i + 1]:.3f}  ({names[i]})" for i in range(n)]
        colors = [to_hex(c) for c in plt.get_cmap(cmap_name)(np.linspace(0.05, 0.95, n))]

    assert len(labels) == len(colors) == len(edges) - 1, "EDGES / LABELS / COLORS mismatch."
    print(f"Class scheme for {ppstat}: {scheme['mode']}"
          f"{'' if key else ' (default scheme: no CLASS_SCHEMES entry)'}, {len(colors)} classes")
    return SimpleNamespace(cmap_name=cmap_name, hist_color=scheme["hist_color"],
                           edges=edges, labels=labels, colors=colors)


def build_ppstat_context(job, tif_path, out_dir):
    """Load data and build everything the plots / exports need."""
    ppstat = job["PPSTAT"]
    data, meta = load_ppstat_raster(tif_path)
    cs = build_class_scheme(ppstat, data)
    geo = georef(meta, data.shape)

    # Colour scale limits for the continuous map
    if AUTO_SCALE:
        vmin, vmax = np.percentile(data.compressed(), [PCT_LOW, PCT_HIGH])
    else:
        vmin, vmax = VMIN_FIXED, VMAX_FIXED
    print(f"continuous colour scale: vmin {vmin:.3f}, vmax {vmax:.3f}")

    # CRS, centre, labels
    epsg = resolve_epsg(meta, coerce_int=False)
    print(f"CRS: EPSG:{epsg}")
    to_wgs84, to_utm = make_transformers(epsg)
    cx, cy, center_lon, center_lat = roi_centre(geo.extent, to_wgs84, to_utm)
    print(f"ring centre: E {cx:.1f}, N {cy:.1f}")
    print(f"ROI centre lat/lon: {center_lat:.{LATLON_DECIMALS}f}, "
          f"{center_lon:.{LATLON_DECIMALS}f}")

    site_label, site_tag = site_strings(center_lat, center_lon)
    year = job.get("YEAR", PPSTAT_YEAR)
    map_title = job.get("MAP_TITLE_OVERRIDE") or f"{ppstat} - {site_label} {year}"
    class_title = (job.get("CLASS_TITLE_OVERRIDE")
                   or f"{ppstat} classes - {site_label} {year}")
    map_png, class_png = png_paths(out_dir, tif_path.stem, ppstat, site_tag, "classes")
    print("Map title:  ", map_title)
    print("Class title:", class_title)

    return SimpleNamespace(
        ppstat=ppstat, tif_path=tif_path, stem=tif_path.stem, out_dir=out_dir,
        data=data, geo=geo, cs=cs, vmin=vmin, vmax=vmax, cx=cx, cy=cy,
        center_lat=center_lat, center_lon=center_lon,
        map_title=map_title, class_title=class_title,
        map_png=map_png, class_png=class_png,
    )


def plot_ppstat_map(c):
    """Continuous map + histogram."""
    fig1, ax = plt.subplots(1, 2, figsize=(14, 6))

    cmap_cont = plt.get_cmap(c.cs.cmap_name).copy()
    cmap_cont.set_bad("lightgrey")           # masked pixels shown grey

    im = ax[0].imshow(c.data, cmap=cmap_cont, vmin=c.vmin, vmax=c.vmax,
                      extent=c.geo.extent, interpolation="nearest")
    draw_rings(ax[0], c.cx, c.cy)
    ax[0].set_title(c.map_title)
    ax[0].set_xlabel("Easting (m)")
    ax[0].set_ylabel("Northing (m)")
    fig1.colorbar(im, ax=ax[0], label=c.ppstat, shrink=0.8)

    ax[1].hist(c.data.compressed(), bins=HIST_BINS, color=c.cs.hist_color, edgecolor="k")
    ax[1].set_title(f"{c.ppstat} distribution")
    ax[1].set_xlabel(c.ppstat)
    ax[1].set_ylabel("Pixel count")

    fig1.tight_layout()
    fig1.savefig(c.map_png, dpi=200, bbox_inches="tight")  # save before show()
    print("Saved:", c.map_png)
    plt.show()


def plot_ppstat_classes(c):
    """Classified map."""
    cmap_cls = ListedColormap(c.cs.colors)
    cmap_cls.set_bad("white")
    norm = BoundaryNorm(c.cs.edges, cmap_cls.N)

    fig2, ax2 = plt.subplots(figsize=(9, 7))
    ax2.imshow(c.data, cmap=cmap_cls, norm=norm, extent=c.geo.extent,
               interpolation="nearest")
    draw_rings(ax2, c.cx, c.cy)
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
    plt.show()


def print_ppstat_summary(c):
    """Summary stats + class percentages (console)."""
    vals = c.data.compressed()
    print(f"{c.ppstat}: valid pixels: {vals.size:,} of {c.data.size:,}")
    print(f"min {vals.min():.3f} | max {vals.max():.3f} | "
          f"mean {vals.mean():.3f} | median {np.median(vals):.3f} | std {vals.std():.3f}")
    cls = np.digitize(vals, c.cs.edges[1:-1])
    for i, lab in enumerate(c.cs.labels):
        print(f"{lab}: {(cls == i).mean() * 100:.1f}%")


def export_ppstat_csv(c):
    """x, y, <ppstat>-in-tif table (valid pixels only)."""
    value_col = f"{c.ppstat.lower().replace(' ', '-')}-in-tif"
    g = c.geo
    cols, rows = np.meshgrid(np.arange(g.ncols), np.arange(g.nrows))
    df = pd.DataFrame({
        "x": (g.x0 + (cols + 0.5) * g.sx).ravel(),      # pixel centres
        "y": (g.y0 - (rows + 0.5) * g.sy).ravel(),
        value_col: np.ma.filled(c.data, np.nan).ravel(),
    }).dropna()

    print(df.head())
    print(f"rows: {len(df):,}")
    csv_path = c.out_dir / f"{c.stem}.csv"
    df.to_csv(csv_path, index=False)
    print(f"Saved table to {csv_path}")
    print("All outputs in:", c.out_dir)
    return csv_path


def run_ppstat_job(job):
    """PART A, one GeoTIFF: tags .txt, map .png, classes .png, .csv."""
    banner(f"PART A  |  {job['PPSTAT']}  |  {job['TIF_NAME']}")
    tif_path = ppstat_tif_path(job)
    if not tif_path.is_file():
        raise FileNotFoundError(f"No .tif found at: {tif_path}\nCheck TIF_DIR and TIF_NAME.")
    out_dir = make_out_dir(tif_path.parent, job["PPSTAT"])

    write_tags(tif_path, out_dir)
    c = build_ppstat_context(job, tif_path, out_dir)
    plot_ppstat_map(c)
    plot_ppstat_classes(c)
    print_ppstat_summary(c)
    export_ppstat_csv(c)
    return c


# %%
#=================================================
# PART B FUNCTIONS: MESH GRAPHICS
#=================================================
def _newest(paths):
    return max(paths, key=lambda p: p.stat().st_mtime)


def find_mesh_inputs():
    """Current *_mesh_patches.tif and the matching (or newest) *_roistats.csv."""
    data_path = Path(DATA_DIR).expanduser()
    if not data_path.is_dir():
        raise FileNotFoundError(f"DATA_DIR is not a folder: {data_path}")

    mesh_files = sorted(data_path.glob(f"*{MESH_SUFFIX}"))
    if FILE_PREFIX:
        mesh_files = [p for p in mesh_files if p.name == f"{FILE_PREFIX}{MESH_SUFFIX}"]
    if not mesh_files:
        raise FileNotFoundError(
            f"No *{MESH_SUFFIX} found in {data_path}"
            + (f" with prefix '{FILE_PREFIX}'" if FILE_PREFIX else ""))
    tif_path = _newest(mesh_files)
    if len(mesh_files) > 1:
        print(f"{len(mesh_files)} *{MESH_SUFFIX} files found; using the newest:")
        for p in mesh_files:
            print("   ", "->" if p == tif_path else "  ", p.name)

    prefix = tif_path.name[: -len(MESH_SUFFIX)]       # e.g. UMA_S2_20220106

    csv_match = data_path / f"{prefix}{ROISTATS_SUFFIX}"
    if csv_match.is_file():
        roistats_path = csv_match
    else:
        roistats_files = sorted(data_path.glob(f"*{ROISTATS_SUFFIX}"))
        if not roistats_files:
            raise FileNotFoundError(f"No *{ROISTATS_SUFFIX} found in {data_path}")
        roistats_path = _newest(roistats_files)
        print(f"WARNING: no {csv_match.name}; using the newest roistats file instead: "
              f"{roistats_path.name}")

    print("MESH GeoTIFF :", tif_path)
    print("ROI stats    :", roistats_path)
    return data_path, tif_path, prefix, roistats_path


def load_roistats(roistats_path):
    """Read *_roistats.csv, check the needed columns, get YEAR."""
    roistats = pd.read_csv(roistats_path)
    needed = ["date", NDVI_THRESHOLD_COL, A_COL, RAOQ_COL, MESH_COL]
    missing = [c for c in needed if c not in roistats.columns]
    if missing:
        raise KeyError(f"{roistats_path.name} is missing column(s): {missing}")
    print(f"roistats rows: {len(roistats)}")

    year = MESH_YEAR
    if year is None:
        yrs = sorted(pd.to_datetime(roistats["date"]).dt.year.astype(str).unique())
        year = yrs[0] if len(yrs) == 1 else f"{yrs[0]}-{yrs[-1]}"
    return roistats, year


def load_mesh_bands(tif_path):
    """patch_id and patch_area_m2 bands (bands-first), real nodata only, + metadata."""
    with tifffile.TiffFile(tif_path) as tif:
        page = tif.pages[0]
        raw = tif.asarray().astype("float64")
        meta = tif.geotiff_metadata
        spp = page.samplesperpixel
        contig = page.planarconfig == tifffile.PLANARCONFIG.CONTIG
        t = page.tags.get("GDAL_NODATA")
        gdal_nodata = t.value if t is not None else None
        t = page.tags.get("GDAL_METADATA")
        gdal_meta = t.value if t is not None else None

    print("raw shape:", raw.shape)
    raw = np.squeeze(raw)
    if raw.ndim != 3:
        raise ValueError(f"Expected a 2-band MESH GeoTIFF, got shape {raw.shape}")
    bands = np.moveaxis(raw, -1, 0) if (contig and raw.shape[-1] == spp) else raw

    # Band order from the GDAL band descriptions, if present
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

    if gdal_nodata is not None:              # only a REAL nodata tag (see header note)
        nd = float(str(gdal_nodata).strip("\x00 "))
        patch_id[patch_id == nd] = np.nan
        patch_area[patch_area == nd] = np.nan
    return patch_id, patch_area, meta


def build_mesh_context(tif_path, prefix, out_dir, roistats, year):
    """Patches, georeferencing, centre, titles, MESH check."""
    patch_id, patch_area, meta = load_mesh_bands(tif_path)

    outside = ~np.isfinite(patch_id) | ~np.isfinite(patch_area)
    patch_id[outside] = np.nan
    patch_area[outside] = np.nan
    inpatch = np.isfinite(patch_id) & (patch_id > 0)

    ids = np.unique(patch_id[inpatch]).astype(int)
    n_patches = ids.size
    patch_area_m2 = np.array([np.nanmax(patch_area[patch_id == k]) for k in ids])
    area_ha = np.ma.masked_where(~inpatch, patch_area / 1e4)   # continuous map, ha

    geo = georef(meta, patch_id.shape)

    epsg = resolve_epsg(meta, coerce_int=True)
    print(f"CRS: EPSG:{epsg}")
    to_wgs84, to_utm = make_transformers(epsg)
    cx, cy, center_lon, center_lat = roi_centre(geo.extent, to_wgs84, to_utm)
    print(f"ROI centre lat/lon: {center_lat:.{LATLON_DECIMALS}f}, "
          f"{center_lon:.{LATLON_DECIMALS}f}")

    site_label, site_tag = site_strings(center_lat, center_lon)
    map_title = MESH_MAP_TITLE_OVERRIDE or f"{MESH_PPSTAT} patch area - {site_label} {year}"
    class_title = MESH_CLASS_TITLE_OVERRIDE or f"{MESH_PPSTAT} patches - {site_label} {year}"
    map_png, class_png = png_paths(out_dir, tif_path.stem, MESH_PPSTAT, site_tag, "patches")

    # MESH check: MESH = sum(a_i^2) / A_total (Jaeger 2000); relative = MESH / A_total
    row0 = roistats.iloc[0]
    if "area_total_m2" in roistats.columns:
        roi_area_m2 = float(row0["area_total_m2"])
    else:
        roi_area_m2 = float((~outside).sum() * geo.sx * geo.sy)
    mesh_raster_m2 = float((patch_area_m2 ** 2).sum() / roi_area_m2)
    mesh_rel_raster = mesh_raster_m2 / roi_area_m2
    print(f"patches: {n_patches} (roistats: {row0.get('n_patches', 'n/a')})")
    print(f"MESH from raster: {mesh_raster_m2 / 1e4:,.2f} ha, relative {mesh_rel_raster:.4f} "
          f"| roistats: {row0.get('mesh_raw_ha', float('nan')):,.2f} ha, "
          f"relative {row0[MESH_COL]:.4f}")

    return SimpleNamespace(
        tif_path=tif_path, stem=tif_path.stem, prefix=prefix, out_dir=out_dir,
        roistats=roistats, row0=row0, year=year,
        patch_id=patch_id, patch_area=patch_area, outside=outside, inpatch=inpatch,
        ids=ids, n_patches=n_patches, patch_area_m2=patch_area_m2,
        total_patch=patch_area_m2.sum(), area_ha=area_ha,
        roi_area_m2=roi_area_m2, mesh_raster_m2=mesh_raster_m2,
        geo=geo, cx=cx, cy=cy, center_lat=center_lat, center_lon=center_lon,
        map_title=map_title, class_title=class_title,
        map_png=map_png, class_png=class_png,
    )


def plot_mesh_map(m):
    """Patch-area map (log scale) + patch-size distribution."""
    extent = m.geo.extent
    fig1, ax = plt.subplots(1, 2, figsize=(14, 6))

    cmap_cont = plt.get_cmap(AREA_CMAP).copy()
    cmap_cont.set_bad(NONPATCH_COLOR)      # masked = not in a patch

    # background: outside ROI white, inside ROI but not in a patch = NONPATCH_COLOR
    bg = np.where(m.outside, np.nan, 0.0)
    ax[0].imshow(bg, cmap=ListedColormap([NONPATCH_COLOR]), extent=extent,
                 interpolation="nearest")
    a_min = float(m.patch_area_m2.min() / 1e4)
    a_max = float(m.patch_area_m2.max() / 1e4)
    if a_max <= a_min:
        a_max = a_min * 10
    im = ax[0].imshow(m.area_ha, cmap=cmap_cont, norm=LogNorm(vmin=a_min, vmax=a_max),
                      extent=extent, interpolation="nearest")
    draw_rings(ax[0], m.cx, m.cy)
    draw_scalebar(ax[0], SCALEBAR_M)
    ax[0].set_title(m.map_title)
    ax[0].set_xlabel("Easting (m)")
    ax[0].set_ylabel("Northing (m)")
    fig1.colorbar(im, ax=ax[0], label="Patch area (ha, log scale)", shrink=0.8)
    ax[0].legend(handles=[Patch(facecolor=NONPATCH_COLOR, edgecolor="k",
                                label="Not in a patch")],
                 loc="upper right", fontsize=7, framealpha=0.85)

    # Right panel: area of every patch (sorted), log x-axis
    order = np.argsort(m.patch_area_m2)
    y = np.arange(m.n_patches)
    ax[1].barh(y, m.patch_area_m2[order] / 1e4, color=MESH_HIST_COLOR, edgecolor="k")
    ax[1].set_yticks(y)
    ax[1].set_yticklabels([f"Patch {k}" for k in m.ids[order]], fontsize=8)
    ax[1].set_xscale("log")
    ax[1].set_xlabel("Patch area (ha, log scale)")
    ax[1].set_title(f"{MESH_PPSTAT}: patch-size distribution ({m.n_patches} patches)")
    txt = (f"MESH = {m.row0.get('mesh_raw_ha', m.mesh_raster_m2 / 1e4):,.1f} ha\n"
           f"MESH relative = {m.row0[MESH_COL]:.3f}\n"
           f"ROI area = {m.roi_area_m2 / 1e4:,.1f} ha")
    ax[1].text(0.97, 0.03, txt, transform=ax[1].transAxes, ha="right", va="bottom",
               fontsize=9, bbox=dict(facecolor="white", alpha=0.9, edgecolor="grey"))

    fig1.tight_layout()
    fig1.savefig(m.map_png, dpi=200, bbox_inches="tight")
    print("Saved:", m.map_png)
    plt.show()


def plot_mesh_patches(m):
    """Patch-ID ("classes") map."""
    base = plt.get_cmap(PATCH_CMAP)
    pc = [to_hex(base(i % base.N)) for i in range(m.n_patches)]
    colors = [NONPATCH_COLOR] + pc                # class 0 = not in a patch
    edges = [-0.5] + [k + 0.5 for k in range(m.n_patches + 1)]
    labels = ["Not in a patch"] + [
        f"Patch {k}: {a / 1e4:,.2f} ha ({a / m.total_patch * 100:.1f}%)"
        for k, a in zip(m.ids, m.patch_area_m2)
    ]

    # Re-number patches 1..N in case the IDs are not consecutive
    rank = np.full(m.patch_id.shape, np.nan)
    rank[~m.outside] = 0
    for j, k in enumerate(m.ids, start=1):
        rank[m.patch_id == k] = j

    cmap_cls = ListedColormap(colors)
    cmap_cls.set_bad(OUTSIDE_COLOR)
    norm = BoundaryNorm(edges, cmap_cls.N)

    fig2, ax2 = plt.subplots(figsize=(9, 7))
    ax2.imshow(np.ma.masked_invalid(rank), cmap=cmap_cls, norm=norm,
               extent=m.geo.extent, interpolation="nearest")
    draw_rings(ax2, m.cx, m.cy)
    draw_scalebar(ax2, SCALEBAR_M)
    ax2.set_title(m.class_title)
    ax2.set_xlabel("Easting (m)")
    ax2.set_ylabel("Northing (m)")
    ax2.legend(
        handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(colors, labels)],
        loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8,
        title=f"{MESH_PPSTAT} patch (area, % of patch area)",
        title_fontsize=8,
    )

    fig2.tight_layout()
    fig2.savefig(m.class_png, dpi=200, bbox_inches="tight")
    print("Saved:", m.class_png)
    plt.show()


def print_mesh_summary(m):
    """Pixel counts and per-patch areas (console)."""
    n_valid = int((~m.outside).sum())
    print(f"{MESH_PPSTAT}: pixels inside ROI: {n_valid:,} of {m.patch_id.size:,}; "
          f"in a patch: {int(m.inpatch.sum()):,} ({m.inpatch.sum() / n_valid * 100:.1f}%)")
    for k, a in zip(m.ids, m.patch_area_m2):
        print(f"  patch {k:>3}: {a / 1e4:12,.3f} ha  ({a / m.total_patch * 100:5.1f}%)")


def export_mesh_csv(m):
    """x, y, patch_id, patch_area_m2 (pixels inside the ROI)."""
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


def run_mesh_part():
    """PART B: find inputs, tags .txt, map .png, patches .png, .csv."""
    banner(f"PART B  |  {MESH_PPSTAT}")
    data_path, tif_path, prefix, roistats_path = find_mesh_inputs()
    out_dir = make_out_dir(data_path, MESH_PPSTAT)
    roistats, year = load_roistats(roistats_path)

    write_tags(tif_path, out_dir)
    m = build_mesh_context(tif_path, prefix, out_dir, roistats, year)
    plot_mesh_map(m)
    plot_mesh_patches(m)
    print_mesh_summary(m)
    export_mesh_csv(m)
    return m


# %%
#=================================================
# PART C FUNCTIONS: VIBE INDEX = m * f^2 * (1/A)^exponent * d
#=================================================
def ask_growing_weeks():
    """PAUSE and ask for the number of active growing weeks (whole number 1-52)."""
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
    """Exponent for A from A_EXPONENT_BINS (lower edge inclusive). NaN if no bin."""
    for k, (lo, hi, ex) in enumerate(A_EXPONENT_BINS):
        last = k == len(A_EXPONENT_BINS) - 1
        if lo <= a < hi or (last and a == hi):
            return ex
    return np.nan


def high_low(v):
    return "High" if v > HIGH_LOW_SPLIT else "Low"


def run_vibe(m):
    """PART C: VIBE Index per roistats row -> VIBE-Index.csv + components .csv.
    Uses the MESH context m (roistats, ROI centre, prefix, output folder)."""
    banner("PART C  |  VIBE INDEX")
    roistats = m.roistats

    if GROWING_WEEKS is None:
        weeks = ask_growing_weeks()
    else:
        weeks = int(GROWING_WEEKS)
        if not 1 <= weeks <= WEEKS_PER_YEAR:
            raise ValueError(f"GROWING_WEEKS must be 1-{WEEKS_PER_YEAR}, got {weeks}")
    f_val = weeks / WEEKS_PER_YEAR
    print(f"growing weeks = {weeks}  ->  f = {weeks}/{WEEKS_PER_YEAR} = {f_val:.4f}")

    records = []
    for _, r in roistats.iterrows():
        mm = float(r[NDVI_THRESHOLD_COL])
        A = float(r[A_COL])
        ex = a_exponent(A)
        mesh_cls, raoq_cls = high_low(float(r[MESH_COL])), high_low(float(r[RAOQ_COL]))
        d = D_FACTOR[(mesh_cls, raoq_cls)]
        inv_A_pow = np.nan
        if np.isnan(ex):
            print(f"WARNING {r['date']}: {A_COL} = {A:.4f} is outside every A bin "
                  f"(0.2-1.0); VIBE-Index set to NaN.")
            vibe = np.nan
        else:
            inv_A_pow = (1.0 / A) ** ex          # (1/A)^exponent
            vibe = mm * f_val ** 2 * inv_A_pow * d
        if "mesh_total_area" in roistats.columns and str(r["mesh_total_area"]).lower() != "valid":
            print(f"WARNING {r['date']}: mesh_total_area = '{r['mesh_total_area']}'")
        records.append(dict(
            date=r["date"], Lat=round(m.center_lat, LATLON_DECIMALS),
            Lon=round(m.center_lon, LATLON_DECIMALS), m=mm, growing_weeks=weeks, f=f_val,
            A=A, exponent=ex, inv_A=(1.0 / A) if A != 0 else np.nan, inv_A_pow=inv_A_pow,
            mesh_relative=float(r[MESH_COL]), mesh_class=mesh_cls,
            raoq_roi=float(r[RAOQ_COL]), raoq_class=raoq_cls, d=d,
            **{"VIBE-Index": vibe},
        ))
        print(f"\n{r['date']}:\n"
              f"  m = {mm:.4f}   f = {f_val:.4f} (f^2 = {f_val ** 2:.4f})\n"
              f"  A = {A:.4f}  exponent = {ex}  1/A = "
              f"{(1.0 / A) if A != 0 else float('nan'):.4f}  "
              f"(1/A)^exponent = {inv_A_pow:.4f}\n"
              f"  MESH {float(r[MESH_COL]):.4f} ({mesh_cls}), RaoQ {float(r[RAOQ_COL]):.4f} "
              f"({raoq_cls})  ->  d = {d}\n"
              f"  VIBE Index = {vibe:.6f}")

    vibe_all = pd.DataFrame(records)
    vibe_df = vibe_all[["date", "Lat", "Lon", "VIBE-Index"]].copy()
    vibe_df["VIBE-Index"] = vibe_df["VIBE-Index"].round(6)

    vibe_csv = m.out_dir / f"{m.prefix}_VIBE-Index.csv"
    vibe_df.to_csv(vibe_csv, index=False)
    comp_csv = m.out_dir / f"{m.prefix}_VIBE-Index_components.csv"
    vibe_all.to_csv(comp_csv, index=False)
    print(f"\n{vibe_df.to_string(index=False)}")
    print(f"\nSaved VIBE Index to {vibe_csv}")
    print(f"Saved components to {comp_csv}")
    print("All outputs in:", m.out_dir)
    return vibe_df


# %%
#=================================================
# RUN 0: PREFLIGHT (check all inputs before processing)
#=================================================
preflight()


# %%
#=================================================
# RUN A: PER-PIXEL STATISTICS (NDVI, RAOQ, ...)
#   -> GeospatialDisplays+Data_<PPSTAT>
#=================================================
ppstat_results = {}
if RUN_PPSTATS:
    for _job in PPSTAT_JOBS:
        ppstat_results[_job["PPSTAT"]] = run_ppstat_job(_job)


# %%
#=================================================
# RUN B: MESH GRAPHICS  -> GeospatialDisplays+Data_MESH
#=================================================
mesh_ctx = run_mesh_part() if RUN_MESH_VIBE else None


# %%
#=================================================
# RUN C: VIBE INDEX  -> GeospatialDisplays+Data_MESH
#=================================================
vibe_result = run_vibe(mesh_ctx) if RUN_MESH_VIBE else None


# %%
#=================================================
# DONE: list the output folders
#=================================================
banner("DONE")
for _name, _c in ppstat_results.items():
    print(f"{_name:>6}: {_c.out_dir}")
if mesh_ctx is not None:
    print(f"{MESH_PPSTAT:>6}: {mesh_ctx.out_dir}  (incl. VIBE-Index .csv files)")

