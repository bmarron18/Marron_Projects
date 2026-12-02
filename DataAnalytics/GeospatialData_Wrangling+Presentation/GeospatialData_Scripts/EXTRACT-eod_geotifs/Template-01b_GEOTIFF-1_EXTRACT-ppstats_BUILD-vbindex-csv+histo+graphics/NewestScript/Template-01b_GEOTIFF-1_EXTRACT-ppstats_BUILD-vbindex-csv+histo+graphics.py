#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 31 14:55:18 2026
Revised: RL_WF01b_CALC-vbstat_BUILD-tif-pngs_v1.1
  v1.1: VIBE Index formula corrected: (1/A) is raised to the exponent,
        VIBE = m * f^2 * (1/A)^exponent * d   (v1.0 used A^exponent).
        The exponent is still chosen from the bins using A itself.

@author: bruce-vdb, claude

---------------------------------------------------------------------------
RL_WF01b_CALC-vbstat_BUILD-tif-pngs_v1.1.py
  (derived from A_Template_GEOTIFF-1_EXTRACT-ppstat_BUILD-csv+histo+graphics_V1.9)
---------------------------------------------------------------------------
Two jobs:

  PART A  MESH GRAPHICS
    Find the current *_mesh_patches.tif in DATA_DIR and build .png graphics
    that match the template's NDVI / RaoQ .pngs:
      1) a continuous map of patch area (ha, log colour scale) + a
         patch-size distribution panel, and
      2) a "classes" map where each pixel is coloured by its patch ID.
    Both maps get a colour scale (colourbar or legend), a metric scale bar
    and the dashed reference rings.

  PART B  VIBE INDEX (an ROI statistic)
    Find the current *_roistats.csv in DATA_DIR and compute
        VIBE Index = m * f^2 * (1/A)^exponent * d
          m  = ratio_gt_0p25_to_total                 (column G)
          f  = growing weeks (entered by user, 1-52) / 52
          A  = ndvi_unbiased                          (column H)
               (1/A) is taken first, then raised to the exponent;
               the exponent is chosen by comparing A (not 1/A) to the bins:
               exponent: 0.2-0.4 -> 2.0 | 0.4-0.6 -> 2.5 | 0.6-1.0 -> 3.0
          d  = d-factor from mesh_relative (column J) and raoq_roi (column I)
                 MESH High (>0.5) & RaoQ Low (<=0.5)  -> 0.8
                 MESH High (>0.5) & RaoQ High (>0.5)  -> 1.3
                 MESH Low (<=0.5) & RaoQ Low (<=0.5)  -> 0.7
                 MESH Low (<=0.5) & RaoQ High (>0.5)  -> 0.6
    and write  <prefix>_VIBE-Index.csv  with the columns
        date, Lat, Lon, VIBE-Index
    (Lat / Lon = ROI centre, from the GeoTIFF georeferencing.)

Finding the input files
  * Set DATA_DIR only. The script searches it for *_mesh_patches.tif and
    *_roistats.csv. It does not use fixed file names.
  * If there are several *_mesh_patches.tif files, the newest one (by
    modification time) is used, unless FILE_PREFIX is set
    (e.g. FILE_PREFIX = "UMA_S2_20220106").
  * The *_roistats.csv with the SAME prefix as the .tif is used first
    (UMA_S2_20220106_mesh_patches.tif -> UMA_S2_20220106_roistats.csv).
    If there is none, the newest *_roistats.csv is used, with a warning.

Bin edges (the VIBE-Index.png sheet does not say which side of a boundary
a value goes to):
  * A-exponent bins include the lower edge: [0.2, 0.4) -> 2.0,
    [0.4, 0.6) -> 2.5, [0.6, 1.0] -> 3.0. If ndvi_unbiased is below 0.2
    (no bin), VIBE-Index is written as NaN and a warning is printed.
  * High = value > 0.5 ; Low = value <= 0.5 (from the d-factor table).

About the *_mesh_patches.tif (2 bands, float32, LZW, EPSG:32614):
    band "patch_id"       0 = pixel inside the ROI but not part of any patch,
                          1..N = patch ID, NaN = outside the ROI
    band "patch_area_m2"  area (m2) of the patch the pixel belongs to
  The bands are found by their GDAL band description. If the descriptions
  are missing, band 0 = patch_id and band 1 = patch_area_m2.
  NB: tifffile returns this file as (rows, cols, bands); the template's
      ndvi[BAND] would have picked a ROW, so band handling was rewritten.
  NB: tifffile reports nodata = 0 when the file has NO GDAL_NODATA tag. For MESH
      0 is a real value (non-patch pixel), so nodata is only applied if
      the GDAL_NODATA tag is actually present.

Outputs (saved to OUT_DIR = <DATA_DIR>/GeospatialDisplays+Data_MESH):
  - <tif stem>_tags.txt                         TIFF tags / GeoTIFF metadata
  - <tif stem>_MESH_<site>_map.png              patch-area map + patch-size distribution
  - <tif stem>_MESH_<site>_patches.png          patch-ID ("classes") map
  - <tif stem>.csv                              x, y, patch_id, patch_area_m2 (valid pixels)
  - <prefix>_VIBE-Index.csv                     date, Lat, Lon, VIBE-Index
  - <prefix>_VIBE-Index_components.csv          m, f, A, exponent, d ... (audit trail)
    (<site> = lat..._lon... when SITE_NAME = "LatLon", else SITE_NAME)

Cells are marked with "# %%" so they run individually in Spyder.

---------------------------------------------------------------------------
  QUICK START
---------------------------------------------------------------------------
  1. Packages (in the ai-apis venv): numpy pandas matplotlib tifffile
     imagecodecs pyproj
   <<< bash
          cd ~/spyder-6/envs && source ./ai-apis/bin/activate
          pip install --upgrade numpy pandas matplotlib tifffile imagecodecs pyproj
          deactivate
   >>>
   NB. Restart the Spyder kernel after package updates.

  2. Edit DATA_DIR (and if needed FILE_PREFIX / SITE_NAME / YEAR).

  3. Run:  python3 RL_WF01b_CALC-vbstat_BUILD-tif-pngs_v1.1.py
     (or cell by cell in Spyder). The script PAUSES in the VIBE cell and
     asks for the number of growing weeks (1-52). To skip the prompt (batch
     runs), set GROWING_WEEKS to a number.
"""

# %%

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import tifffile
import imagecodecs  # noqa: F401  makes sure the LZW codec is available to tifffile
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm, LogNorm, to_hex
from matplotlib.patches import Patch, Circle, Rectangle
from pyproj import Transformer

#=========================
# INPUT FOLDER AND PARAMETERS (edit)
#=========================
DATA_DIR = "/home/bruce-vdb/Desktop/"   # folder holding *_mesh_patches.tif and *_roistats.csv
FILE_PREFIX = None                      # None = newest *_mesh_patches.tif; or e.g. "UMA_S2_20220106"

MESH_SUFFIX = "_mesh_patches.tif"
ROISTATS_SUFFIX = "_roistats.csv"

# Plot titles
PPSTAT = "MESH"        # used in titles, file names and the output folder name
SITE_NAME = "LatLon"   # "LatLon" = use the ROI centre coordinates; or any text, e.g. "UMA"
YEAR = None            # None = year taken from the roistats date; or text, e.g. "2022"
LATLON_DECIMALS = 5    # decimals for latitude / longitude (5 = ~1 m)

# Optional: exact ROI centre [lon, lat] for the rings and the Lat/Lon values
# None = centre of the raster (or CENTER_X / CENTER_Y below if set)
CENTER_LON_LAT = None            # e.g. [-100.088829, 19.190335]

MAP_TITLE_OVERRIDE = None
CLASS_TITLE_OVERRIDE = None
PNG_NAME_WITH_SITE = True

FALLBACK_EPSG = 32614  # CRS used if the GeoTIFF has no EPSG key (WGS 84 / UTM 14N)
MAX_LEN = 500          # truncate very long tag values in the .txt

# Band names (GDAL band descriptions) inside *_mesh_patches.tif
BAND_ID_NAME = "patch_id"
BAND_AREA_NAME = "patch_area_m2"

# Reference circles (radius in metres)
RING_RADII = [100, 500, 1000, 2000]
CENTER_X, CENTER_Y = None, None   # None = centre of the raster; or UTM easting / northing
RING_COLOR = "black"
RING_LW = 0.8
RING_LABELS = True

# Scale bar (None = chosen automatically, about 1/5 of the map width)
SCALEBAR_M = None

# MESH map colours
AREA_CMAP = "viridis"              # continuous patch-area map (log scale, ha)
PATCH_CMAP = "tab20"               # patch-ID map, one colour per patch
NONPATCH_COLOR = "#d9c7a7"         # pixels inside the ROI that are not in a patch
OUTSIDE_COLOR = "white"            # outside the ROI (NaN)
HIST_COLOR = "steelblue"

# ---- VIBE Index settings -----------------------------------------------------
GROWING_WEEKS = None   # None = PAUSE and ask the user (1-52); or a number for batch runs
WEEKS_PER_YEAR = 52

NDVI_THRESHOLD_COL = "ratio_gt_0p25_to_total"   # m  (column G)
A_COL = "ndvi_unbiased"                          # A  (column H)
RAOQ_COL = "raoq_roi"                            # Rao Q for d (column I)
MESH_COL = "mesh_relative"                       # MESH for d (column J)

# A-exponent bins: (lower, upper, exponent). Lower edge inclusive, upper
# edge exclusive, except the last bin, which includes 1.0.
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
#  FIND THE CURRENT *_mesh_patches.tif AND *_roistats.csv
#=================================================
DATA_PATH = Path(DATA_DIR).expanduser()
if not DATA_PATH.is_dir():
    raise FileNotFoundError(f"DATA_DIR is not a folder: {DATA_PATH}")


def _newest(paths):
    return max(paths, key=lambda p: p.stat().st_mtime)


mesh_files = sorted(DATA_PATH.glob(f"*{MESH_SUFFIX}"))
if FILE_PREFIX:
    mesh_files = [p for p in mesh_files if p.name == f"{FILE_PREFIX}{MESH_SUFFIX}"]
if not mesh_files:
    raise FileNotFoundError(
        f"No *{MESH_SUFFIX} found in {DATA_PATH}"
        + (f" with prefix '{FILE_PREFIX}'" if FILE_PREFIX else ""))
TIF_PATH = _newest(mesh_files)
if len(mesh_files) > 1:
    print(f"{len(mesh_files)} *{MESH_SUFFIX} files found; using the newest:")
    for p in mesh_files:
        print("   ", "->" if p == TIF_PATH else "  ", p.name)

PREFIX = TIF_PATH.name[: -len(MESH_SUFFIX)]       # e.g. UMA_S2_20220106

csv_match = DATA_PATH / f"{PREFIX}{ROISTATS_SUFFIX}"
if csv_match.is_file():
    ROISTATS_PATH = csv_match
else:
    roistats_files = sorted(DATA_PATH.glob(f"*{ROISTATS_SUFFIX}"))
    if not roistats_files:
        raise FileNotFoundError(f"No *{ROISTATS_SUFFIX} found in {DATA_PATH}")
    ROISTATS_PATH = _newest(roistats_files)
    print(f"WARNING: no {csv_match.name}; using the newest roistats file instead: "
          f"{ROISTATS_PATH.name}")

print("MESH GeoTIFF :", TIF_PATH)
print("ROI stats    :", ROISTATS_PATH)

OUT_DIR = DATA_PATH / f"GeospatialDisplays+Data_{PPSTAT.replace(' ', '-')}"
OUT_DIR.mkdir(parents=True, exist_ok=True)
STEM = TIF_PATH.stem

roistats = pd.read_csv(ROISTATS_PATH)
_needed = ["date", NDVI_THRESHOLD_COL, A_COL, RAOQ_COL, MESH_COL]
_missing = [c for c in _needed if c not in roistats.columns]
if _missing:
    raise KeyError(f"{ROISTATS_PATH.name} is missing column(s): {_missing}")
print(f"roistats rows: {len(roistats)}")

if YEAR is None:
    _yrs = sorted(pd.to_datetime(roistats["date"]).dt.year.astype(str).unique())
    YEAR = _yrs[0] if len(_yrs) == 1 else f"{_yrs[0]}-{_yrs[-1]}"


# %%
#=================================================
#  WRITE .tif TAGS/METADATA TO A .txt FILE
#=================================================
txt_path = OUT_DIR / f"{STEM}_tags.txt"

with tifffile.TiffFile(TIF_PATH) as tif, open(txt_path, "w", encoding="utf-8") as f:
    title = f"TIFF FILE: {TIF_PATH.name}"
    f.write("=" * len(title) + "\n")
    f.write(title + "\n")
    f.write(f"Path: {TIF_PATH}\n")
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


# %%
#=================================================
# LOAD MESH BANDS, MASK OUTSIDE-ROI PIXELS
# GEOREFERENCING, ROI CENTRE LAT/LON, TITLES AND FILE NAMES
#=================================================
with tifffile.TiffFile(TIF_PATH) as tif:
    page = tif.pages[0]
    raw = tif.asarray().astype("float64")
    meta = tif.geotiff_metadata
    spp = page.samplesperpixel
    contig = page.planarconfig == tifffile.PLANARCONFIG.CONTIG
    _t = page.tags.get("GDAL_NODATA")
    gdal_nodata = _t.value if _t is not None else None
    _t = page.tags.get("GDAL_METADATA")
    gdal_meta = _t.value if _t is not None else None

print("raw shape:", raw.shape)
raw = np.squeeze(raw)
if raw.ndim != 3:
    raise ValueError(f"Expected a 2-band MESH GeoTIFF, got shape {raw.shape}")
# Put bands first: (bands, rows, cols)
bands = np.moveaxis(raw, -1, 0) if (contig and raw.shape[-1] == spp) else raw

# Band order from the GDAL band descriptions, if present
band_names = {}
if gdal_meta is not None:
    import xml.etree.ElementTree as ET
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

outside = ~np.isfinite(patch_id) | ~np.isfinite(patch_area)
patch_id[outside] = np.nan
patch_area[outside] = np.nan
inpatch = np.isfinite(patch_id) & (patch_id > 0)

ids = np.unique(patch_id[inpatch]).astype(int)
n_patches = ids.size
patch_area_m2 = np.array([np.nanmax(patch_area[patch_id == k]) for k in ids])
roi_area_m2 = None   # total ROI area for MESH (from roistats if present)

area_ha = np.ma.masked_where(~inpatch, patch_area / 1e4)   # continuous map, ha

# Pixel -> coordinate mapping (top-left origin)
sx, sy = meta["ModelPixelScale"][:2]
x0, y0 = meta["ModelTiepoint"][3:5]
nrows, ncols = patch_id.shape
extent = [x0, x0 + ncols * sx, y0 - nrows * sy, y0]

# CRS and converters
epsg = meta.get("ProjectedCSTypeGeoKey") or FALLBACK_EPSG
try:
    epsg = int(epsg)
except (TypeError, ValueError):
    epsg = FALLBACK_EPSG
print(f"CRS: EPSG:{epsg}")
to_wgs84 = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)

if CENTER_LON_LAT is not None:
    CENTER_X, CENTER_Y = to_utm.transform(*CENTER_LON_LAT)
cx = CENTER_X if CENTER_X is not None else (extent[0] + extent[1]) / 2
cy = CENTER_Y if CENTER_Y is not None else (extent[2] + extent[3]) / 2
center_lon, center_lat = to_wgs84.transform(cx, cy)
print(f"ROI centre lat/lon: {center_lat:.{LATLON_DECIMALS}f}, {center_lon:.{LATLON_DECIMALS}f}")

_d = LATLON_DECIMALS
if SITE_NAME == "LatLon":
    site_label = f"lat {center_lat:.{_d}f}, lon {center_lon:.{_d}f}"
    site_tag = f"lat{center_lat:.{_d}f}_lon{center_lon:.{_d}f}"
else:
    site_label = SITE_NAME
    site_tag = SITE_NAME.replace(" ", "-")

MAP_TITLE = MAP_TITLE_OVERRIDE or f"{PPSTAT} patch area - {site_label} {YEAR}"
CLASS_TITLE = CLASS_TITLE_OVERRIDE or f"{PPSTAT} patches - {site_label} {YEAR}"

_ppstat_tag = PPSTAT.replace(" ", "-")
if PNG_NAME_WITH_SITE:
    MAP_PNG = OUT_DIR / f"{STEM}_{_ppstat_tag}_{site_tag}_map.png"
    CLASS_PNG = OUT_DIR / f"{STEM}_{_ppstat_tag}_{site_tag}_patches.png"
else:
    MAP_PNG = OUT_DIR / f"{STEM}_map.png"
    CLASS_PNG = OUT_DIR / f"{STEM}_patches.png"

# --- MESH check: recompute from the raster and compare with roistats
#     MESH = sum(a_i^2) / A_total   (Jaeger 2000);  relative = MESH / A_total
_row0 = roistats.iloc[0]
if "area_total_m2" in roistats.columns:
    roi_area_m2 = float(_row0["area_total_m2"])
else:
    roi_area_m2 = float((~outside).sum() * sx * sy)
mesh_raster_m2 = float((patch_area_m2 ** 2).sum() / roi_area_m2)
mesh_rel_raster = mesh_raster_m2 / roi_area_m2
print(f"patches: {n_patches} (roistats: {_row0.get('n_patches', 'n/a')})")
print(f"MESH from raster: {mesh_raster_m2 / 1e4:,.2f} ha, relative {mesh_rel_raster:.4f} "
      f"| roistats: {_row0.get('mesh_raw_ha', float('nan')):,.2f} ha, "
      f"relative {_row0[MESH_COL]:.4f}")


def draw_rings(axis):
    """Thin black dashed circles (RING_RADII, metres) around the centre."""
    xlim, ylim = axis.get_xlim(), axis.get_ylim()
    for r in RING_RADII:
        axis.add_patch(Circle((cx, cy), r, fill=False, edgecolor=RING_COLOR,
                              linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5))
        if RING_LABELS:
            dd = r / np.sqrt(2)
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


# %%
#=================================================
# MESH: PATCH-AREA MAP (log scale) + PATCH-SIZE DISTRIBUTION
#=================================================
fig1, ax = plt.subplots(1, 2, figsize=(14, 6))

cmap_cont = plt.get_cmap(AREA_CMAP).copy()
cmap_cont.set_bad(NONPATCH_COLOR)      # masked = not in a patch

# background: outside ROI white, inside ROI but not in a patch = NONPATCH_COLOR
bg = np.where(outside, np.nan, 0.0)
ax[0].imshow(bg, cmap=ListedColormap([NONPATCH_COLOR]), extent=extent,
             interpolation="nearest")
a_min = float(patch_area_m2.min() / 1e4)
a_max = float(patch_area_m2.max() / 1e4)
if a_max <= a_min:
    a_max = a_min * 10
im = ax[0].imshow(area_ha, cmap=cmap_cont, norm=LogNorm(vmin=a_min, vmax=a_max),
                  extent=extent, interpolation="nearest")
draw_rings(ax[0])
draw_scalebar(ax[0], SCALEBAR_M)
ax[0].set_title(MAP_TITLE)
ax[0].set_xlabel("Easting (m)")
ax[0].set_ylabel("Northing (m)")
fig1.colorbar(im, ax=ax[0], label="Patch area (ha, log scale)", shrink=0.8)
ax[0].legend(handles=[Patch(facecolor=NONPATCH_COLOR, edgecolor="k",
                            label="Not in a patch")],
             loc="upper right", fontsize=7, framealpha=0.85)

# Right panel: area of every patch (sorted), log x-axis
order = np.argsort(patch_area_m2)
y = np.arange(n_patches)
ax[1].barh(y, patch_area_m2[order] / 1e4, color=HIST_COLOR, edgecolor="k")
ax[1].set_yticks(y)
ax[1].set_yticklabels([f"Patch {k}" for k in ids[order]], fontsize=8)
ax[1].set_xscale("log")
ax[1].set_xlabel("Patch area (ha, log scale)")
ax[1].set_title(f"{PPSTAT}: patch-size distribution ({n_patches} patches)")
_txt = (f"MESH = {_row0.get('mesh_raw_ha', mesh_raster_m2 / 1e4):,.1f} ha\n"
        f"MESH relative = {_row0[MESH_COL]:.3f}\n"
        f"ROI area = {roi_area_m2 / 1e4:,.1f} ha")
ax[1].text(0.97, 0.03, _txt, transform=ax[1].transAxes, ha="right", va="bottom",
           fontsize=9, bbox=dict(facecolor="white", alpha=0.9, edgecolor="grey"))

fig1.tight_layout()
fig1.savefig(MAP_PNG, dpi=200, bbox_inches="tight")
print("Saved:", MAP_PNG)
plt.show()


# %%
#=================================================
# MESH: PATCH-ID ("CLASSES") MAP
#=================================================
_base = plt.get_cmap(PATCH_CMAP)
_pc = [to_hex(_base(i % _base.N)) for i in range(n_patches)]
COLORS = [NONPATCH_COLOR] + _pc                # class 0 = not in a patch
EDGES = [-0.5] + [k + 0.5 for k in range(n_patches + 1)]
total_patch = patch_area_m2.sum()
LABELS = ["Not in a patch"] + [
    f"Patch {k}: {a / 1e4:,.2f} ha ({a / total_patch * 100:.1f}%)"
    for k, a in zip(ids, patch_area_m2)
]

# Re-number patches 1..N in case the IDs are not consecutive
rank = np.full(patch_id.shape, np.nan)
rank[~outside] = 0
for j, k in enumerate(ids, start=1):
    rank[patch_id == k] = j

cmap_cls = ListedColormap(COLORS)
cmap_cls.set_bad(OUTSIDE_COLOR)
norm = BoundaryNorm(EDGES, cmap_cls.N)

fig2, ax2 = plt.subplots(figsize=(9, 7))
ax2.imshow(np.ma.masked_invalid(rank), cmap=cmap_cls, norm=norm, extent=extent,
           interpolation="nearest")
draw_rings(ax2)
draw_scalebar(ax2, SCALEBAR_M)
ax2.set_title(CLASS_TITLE)
ax2.set_xlabel("Easting (m)")
ax2.set_ylabel("Northing (m)")
ax2.legend(
    handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(COLORS, LABELS)],
    loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8,
    title=f"{PPSTAT} patch (area, % of patch area)",
    title_fontsize=8,
)

fig2.tight_layout()
fig2.savefig(CLASS_PNG, dpi=200, bbox_inches="tight")
print("Saved:", CLASS_PNG)
plt.show()


# %%
#=================================================
# SUMMARY STATS
#=================================================
n_valid = int((~outside).sum())
print(f"{PPSTAT}: pixels inside ROI: {n_valid:,} of {patch_id.size:,}; "
      f"in a patch: {int(inpatch.sum()):,} ({inpatch.sum() / n_valid * 100:.1f}%)")
for k, a in zip(ids, patch_area_m2):
    print(f"  patch {k:>3}: {a / 1e4:12,.3f} ha  ({a / total_patch * 100:5.1f}%)")


# %%
#=================================================
# EXPORT MESH PIXEL DATA TO .csv (x, y, patch_id, patch_area_m2)
#=================================================
cols, rows = np.meshgrid(np.arange(ncols), np.arange(nrows))
df = pd.DataFrame({
    "x": (x0 + (cols + 0.5) * sx).ravel(),
    "y": (y0 - (rows + 0.5) * sy).ravel(),
    "patch_id": patch_id.ravel(),
    "patch_area_m2": patch_area.ravel(),
}).dropna()
df["patch_id"] = df["patch_id"].astype(int)
csv_path = OUT_DIR / f"{STEM}.csv"
df.to_csv(csv_path, index=False)
print(f"rows: {len(df):,}  ->  saved table to {csv_path}")


# %%
#=================================================
# VIBE INDEX = m * f^2 * (1/A)^exponent * d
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
    m = float(r[NDVI_THRESHOLD_COL])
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
        vibe = m * f_val ** 2 * inv_A_pow * d
    if "mesh_total_area" in roistats.columns and str(r["mesh_total_area"]).lower() != "valid":
        print(f"WARNING {r['date']}: mesh_total_area = '{r['mesh_total_area']}'")
    records.append(dict(
        date=r["date"], Lat=round(center_lat, LATLON_DECIMALS),
        Lon=round(center_lon, LATLON_DECIMALS), m=m, growing_weeks=weeks, f=f_val,
        A=A, exponent=ex, inv_A=(1.0 / A) if A != 0 else np.nan, inv_A_pow=inv_A_pow,
        mesh_relative=float(r[MESH_COL]), mesh_class=mesh_cls,
        raoq_roi=float(r[RAOQ_COL]), raoq_class=raoq_cls, d=d,
        **{"VIBE-Index": vibe},
    ))
    print(f"\n{r['date']}:\n"
          f"  m = {m:.4f}   f = {f_val:.4f} (f^2 = {f_val ** 2:.4f})\n"
          f"  A = {A:.4f}  exponent = {ex}  1/A = {(1.0 / A) if A != 0 else float('nan'):.4f}  (1/A)^exponent = {inv_A_pow:.4f}\n"
          f"  MESH {float(r[MESH_COL]):.4f} ({mesh_cls}), RaoQ {float(r[RAOQ_COL]):.4f} "
          f"({raoq_cls})  ->  d = {d}\n"
          f"  VIBE Index = {vibe:.6f}")

vibe_all = pd.DataFrame(records)
vibe_df = vibe_all[["date", "Lat", "Lon", "VIBE-Index"]].copy()
vibe_df["VIBE-Index"] = vibe_df["VIBE-Index"].round(6)

vibe_csv = OUT_DIR / f"{PREFIX}_VIBE-Index.csv"
vibe_df.to_csv(vibe_csv, index=False)
comp_csv = OUT_DIR / f"{PREFIX}_VIBE-Index_components.csv"
vibe_all.to_csv(comp_csv, index=False)
print(f"\n{vibe_df.to_string(index=False)}")
print(f"\nSaved VIBE Index to {vibe_csv}")
print(f"Saved components to {comp_csv}")
print("All outputs in:", OUT_DIR)
