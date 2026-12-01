#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 31 14:55:18 2026
Modified: 29 Nov 2026 (V1.9)

@author: bruce-vdb, claude


---------------------------------------------------------------------------
A_Template_GEOTIFF-1_EXTRACT-ppstat_BUILD-csv+histo+graphics_V1.9.py
----------------------------------------------------------------------------
Extract the per pixel statistic (ppstat) data from one (1) GeoTIFF and 
    1) send the statPP data to a .csv; 
    2) build a graphic that shows the vlue of all pixels in the Area of Interest along
    with a histogram of the entire data set; and
    3) buils a graphic that bins the statPP data into classes


Changes in V1.9:
  - Class breaks, labels, colours and the continuous colormap now depend on
    PPSTAT. They live in CLASS_SCHEMES (one entry per PPSTAT, matched
    case-insensitively). "NDVI" keeps the fixed vegetation classes.
    Any PPSTAT without an entry (e.g. "RaoQ") uses DEFAULT_SCHEME:
    5 QUANTILE classes of THIS scene's values (about equal pixel counts),
    labelled very low ... very high with the numeric range, viridis colours.
    Add an entry with mode="fixed" to use your own breaks, e.g. to compare
    dates or sites on the same scale (see the commented RaoQ example).
  - NB: quantile breaks differ from scene to scene, so the class maps of two
    dates are not directly comparable. Use fixed breaks for that.
  - HIST_BINS (60) is a single setting shared by all PPSTATs.

Changes in V1.8:
  - The output sub-folder name now carries the PPSTAT tag, e.g.
    <tif folder>/GeospatialDisplays+Data_NDVI (spaces in PPSTAT become "-")

Changes in V1.7:
  - The ROI centre latitude / longitude is computed from the GeoTIFF
    (EPSG code read from the GeoTIFF keys, UTM centre converted with pyproj).
    With SITE_NAME = "LatLon" the plot titles and the .png file names use
    these coordinates instead of a site name. Any other SITE_NAME text
    (e.g. "UMA") is used as typed.
  - New PPSTAT variable names the plotted per-pixel statistic (e.g. "NDVI",
    "RaoQ"). It is used in both titles, the colourbar, histogram axis,
    legend title, .png file names and the .csv value column.
  - New optional CENTER_LON_LAT = [lon, lat]: sets the ring / label centre
    to an exact ROI point (instead of the raster's geometric centre).
  - The titles are now built AFTER the GeoTIFF is read (they need the
    coordinates), so MAP_TITLE / CLASS_TITLE moved to the "LOAD" cell.
    They can be overridden with MAP_TITLE_OVERRIDE / CLASS_TITLE_OVERRIDE.
  - NB: the class EDGES / LABELS below are tuned for NDVI. Retune them if
    PPSTAT is a different statistic.

Changes in V1.6:
  - The plot titles are no longer typed into the plotting code. Edit SITE_NAME
    and YEAR in the parameters cell and both map titles update automatically
    (MAP_TITLE and CLASS_TITLE are built from them; they can also be
    overridden directly)

Changes in V1.5:
  - The input file is now defined by TWO simple variables:
        TIF_DIR   the folder that holds the .tif (e.g. a folder on the Desktop)
        TIF_NAME  the file name of the .tif (including the .tif extension)
    Python joins them into TIF_PATH (TIF_PATH = TIF_DIR / TIF_NAME), so the
    user only edits TIF_DIR and TIF_NAME. Everything else is unchanged.
  - A "~" in TIF_DIR is expanded to the home folder, and the script stops
    early with a clear message if the combined path does not point to a file

Changes in V1.4:
  - All outputs (.png, .csv, .txt) are written to a new sub-folder
    "GeospatialDisplays+Data" created INSIDE the folder that holds the .tif
    (OUT_DIR = TIF_PATH.parent / "GeospatialDisplays+Data"; created if missing)

Changes in V1.3:
  - Reference circles drawn on both maps as thin black dashed lines, centred
    on the middle of the raster (or on CENTER_X / CENTER_Y if set)

Changes in V1.2:
  - Class breaks and labels retuned to this scene (NDVI about 0.15 to 0.85)
  - Continuous map colour scale (vmin/vmax) can adapt to each file using the
    2nd and 98th percentiles (AUTO_SCALE = True)
  - interpolation="nearest" on both maps so pixels are drawn as crisp blocks
  - Axis labels changed to Easting / Northing (m): the file is projected
    (EPSG:32614, WGS 84 / UTM zone 14N), so the units are metres, not degrees

Outputs (saved to OUT_DIR = <tif folder>/GeospatialDisplays+Data_<PPSTAT>):
  - <tif name>_tags.txt                       TIFF tags / GeoTIFF metadata with file name as header
  - <tif name>_<PPSTAT>_<site>_map.png        continuous map + histogram
  - <tif name>_<PPSTAT>_<site>_classes.png    classified map
  - <tif name>.csv                            x, y, <ppstat>-in-tif table (valid pixels only)
    (<site> = lat..._lon... when SITE_NAME = "LatLon", else SITE_NAME)

Cells are marked with "# %%" so they run individually in Spyder.

---------------------------------------------------------------------------
  QUICK START
  ---------------------------------------------------------------------------
  1. Packages (in the ai-apis venv):
   <<< bash
          cd ~/spyder-6/envs && source ./ai-apis/bin/activate

          python3 -m pip install --upgrade pip &&
          pip install --upgrade earthengine-api geemap google-cloud-storage &&
          pip list &&
          deactivate
   >>>
   NB. Restart the Spyder kernel after package updates.


  2. Service Account credentials: set GOOGLE_APPLICATION_CREDENTIALS in
     ~/.bashrc to the path of the Service-Account.json file.
<<< bash
      echo 'export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"' >> ~/.bashrc
      subl ~/.bashrc
      source ~/.bashrc
>>>


3. Run:  python3 this_script.py   (or run cell by cell in Spyder)

  NB
    * The Earth Engine Python API is stateless: ee.Initialize() stores the
      credentials/project in memory; each .getInfo() or export is an
      independent HTTPS request. Nothing needs to be closed at the end.
    * The map (.html) is optional; set MAKE_MAP = False to skip it.
    * The band-stats CSV is optional; set EXPORT_BAND_CSV = False to skip it.

4. Generate Geospatial Analytics
       Run "A_Template_Extract-NDVI-Data_Mult-GEOtif-Files_data+graphics+stats_V1.2.py"
       (point it at the output folder created by this script)
       
5. Clean GCP bucket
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





"""

# %% 

from pathlib import Path

import numpy as np
import pandas as pd
import tifffile
import imagecodecs  # makes sure the LZW codec is available to tifffile
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm, to_hex
from matplotlib.patches import Patch, Circle
from pyproj import Transformer

#=========================
# GEOTIFF FILE TO PROCESS AND PARAMETERS (edit)
#==============================)
TIF_DIR = "/home/bruce-vdb/Desktop/"   # folder holding the .tif
TIF_NAME = "UMA_S2_20220106_raoq.tif"                                     # file name (with .tif)

# Python combines the two entries above; no need to edit these two lines
TIF_PATH = Path(TIF_DIR).expanduser() / TIF_NAME
if not TIF_PATH.is_file():
    raise FileNotFoundError(f"No .tif found at: {TIF_PATH}\nCheck TIF_DIR and TIF_NAME.")

# Plot titles: edit PPSTAT, SITE_NAME and YEAR
PPSTAT = "RAOQ"        # name of the plotted per-pixel statistic (e.g. "NDVI", "RaoQ")
SITE_NAME = "LatLon"   # "LatLon" = use the ROI centre coordinates; or any text, e.g. "UMA"
YEAR = "2022"          # text, so a range such as "2021-2022" also works
LATLON_DECIMALS = 5    # decimals shown for latitude / longitude (5 = ~1 m)

# Optional: exact ROI centre [lon, lat] for the rings and the LatLon label.
# None = centre of the raster (or CENTER_X / CENTER_Y below if set)
CENTER_LON_LAT = None            # e.g. [-100.088829, 19.190335]

# Optional title overrides (None = built automatically in the LOAD cell)
MAP_TITLE_OVERRIDE = None
CLASS_TITLE_OVERRIDE = None

# True: .png names are <tif stem>_<PPSTAT>_<site>_map.png / _classes.png
# False: the old names <tif stem>_map.png / _classes.png
PNG_NAME_WITH_SITE = True

# CRS used if the GeoTIFF has no EPSG key (WGS 84 / UTM zone 14N)
FALLBACK_EPSG = 32614

# Outputs go in a sub-folder next to the .tif (i.e. inside the .tif's folder)
# The folder name carries the PPSTAT tag: GeospatialDisplays+Data_NDVI
OUT_DIR = TIF_PATH.parent / f"GeospatialDisplays+Data_{PPSTAT.replace(' ', '-')}"
OUT_DIR.mkdir(parents=True, exist_ok=True)
STEM = TIF_PATH.stem

MAX_LEN = 500   # truncate very long tag values in the .txt (e.g. strip offsets)
BAND = 0        # only used if the file has more than one band
SCALE = 1.0     # set to 10000 if values look like -10000..10000 (scaled integers)

# Continuous map colour scale
AUTO_SCALE = True          # True: vmin/vmax from percentiles of this file's data
PCT_LOW, PCT_HIGH = 2, 98  # percentiles used when AUTO_SCALE is True
VMIN_FIXED, VMAX_FIXED = 0.1, 0.85   # used when AUTO_SCALE is False (NDVI-scale values; retune for other PPSTAT)

# Reference circles (radius in metres, same units as the UTM coordinates)
RING_RADII = [100, 500, 1000, 2000]
CENTER_X, CENTER_Y = None, None   # None = centre of the raster; or set UTM easting / northing
RING_COLOR = "black"
RING_LW = 0.8                     # thin line
RING_LABELS = True                # print distance label next to each circle

HIST_BINS = 60   # histogram bins, same for every PPSTAT

# --- Class schemes, one entry per PPSTAT (matched case-insensitively) ---------
# mode="fixed"    : edges / labels / colors are used as given. len(edges) must be
#                   len(labels) + 1 and len(colors) == len(labels).
# mode="quantile" : edges are the quantiles of THIS scene's valid pixels
#                   (n_classes classes, about equal pixel counts).
# cmap = continuous-map colormap, hist_color = histogram bar colour.
CLASS_SCHEMES = {
    # Class breaks tuned to this scene (range about 0.15 to 0.85, median about 0.55)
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

# Used for any PPSTAT that has no entry above (e.g. "RaoQ")
DEFAULT_SCHEME = dict(
    mode="quantile",
    n_classes=5,
    names=["very low", "low", "moderate", "high", "very high"],
    cmap="viridis",
    hist_color="steelblue",
)


# %% 

#=================================================
#  WRITE .tIf TAGS/METADATA TO A .txt FILE
#======================================================
txt_path = OUT_DIR / f"{STEM}_tags.txt"

with tifffile.TiffFile(TIF_PATH) as tif, open(txt_path, "w", encoding="utf-8") as f:
    title = f"TIFF FILE: {TIF_PATH.name}"  #  (file name as header)
    f.write("=" * len(title) + "\n")
    f.write(title + "\n")
    f.write(f"Path: {TIF_PATH}\n")
    f.write(f"Pages: {len(tif.pages)}\n")
    f.write("=" * len(title) + "\n\n")

    for i, page in enumerate(tif.pages):
        f.write(f"--- Page {i} ---\n")
        f.write(
            f"shape: {page.shape}, dtype: {page.dtype}, "
            f"compression: {page.compression.name}\n"
        )

        data = page.asarray().astype("float64")
        f.write(
            f"min: {np.nanmin(data)}, max: {np.nanmax(data)}, "
            f"mean: {np.nanmean(data):.4f}\n"
        )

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
#=================================
# LOAD PPSTAT, MASK NODATA
# GET GEOREFERENCING, ROI CENTRE LAT/LON, TITLES AND FILE NAMES
#===================================
with tifffile.TiffFile(TIF_PATH) as tif:
    ndvi = tif.asarray().astype("float64")   # name kept; holds the PPSTAT values
    meta = tif.geotiff_metadata
    nodata = getattr(tif.pages[0], "nodata", None)

print("raw shape:", ndvi.shape)
ndvi = np.squeeze(ndvi)
if ndvi.ndim == 3:                       # multi-band file: pick one band
    ndvi = ndvi[BAND]

if nodata is not None:
    ndvi[ndvi == nodata] = np.nan
ndvi[~np.isfinite(ndvi)] = np.nan
ndvi = np.ma.masked_invalid(ndvi / SCALE)

# --- Class scheme for this PPSTAT (fixed breaks, or quantiles of this scene)
_key = next((k for k in CLASS_SCHEMES if k.lower() == PPSTAT.lower()), None)
SCHEME = CLASS_SCHEMES[_key] if _key else DEFAULT_SCHEME
CMAP_NAME = SCHEME["cmap"]
HIST_COLOR = SCHEME["hist_color"]

if SCHEME["mode"] == "fixed":
    EDGES = list(SCHEME["edges"])
    LABELS = list(SCHEME["labels"])
    COLORS = list(SCHEME["colors"])
else:                                            # quantile classes of this scene
    _vals = ndvi.compressed()
    _e = np.unique(np.quantile(_vals, np.linspace(0, 1, SCHEME["n_classes"] + 1)))
    if _e.size < 3:
        raise ValueError(f"{PPSTAT}: too few distinct values for quantile classes.")
    _e[0] -= 1e-9                                # keep min / max inside the outer classes
    _e[-1] += 1e-9
    EDGES = [float(x) for x in _e]
    _n = len(EDGES) - 1
    _names = SCHEME.get("names") or []
    if len(_names) != _n:
        _names = [f"Q{i + 1}" for i in range(_n)]
    LABELS = [f"{EDGES[i]:.3f} - {EDGES[i + 1]:.3f}  ({_names[i]})" for i in range(_n)]
    COLORS = [to_hex(c) for c in plt.get_cmap(CMAP_NAME)(np.linspace(0.05, 0.95, _n))]

assert len(LABELS) == len(COLORS) == len(EDGES) - 1, "EDGES / LABELS / COLORS mismatch."
print(f"Class scheme for {PPSTAT}: {SCHEME['mode']}"
      f"{'' if _key else ' (default scheme: no CLASS_SCHEMES entry)'}, {len(COLORS)} classes")

# Pixel -> coordinate mapping (top-left origin)
sx, sy = meta["ModelPixelScale"][:2]
x0, y0 = meta["ModelTiepoint"][3:5]
nrows, ncols = ndvi.shape
extent = [x0, x0 + ncols * sx, y0 - nrows * sy, y0]   # left, right, bottom, top

# Colour scale limits for the continuous map
if AUTO_SCALE:
    vmin, vmax = np.percentile(ndvi.compressed(), [PCT_LOW, PCT_HIGH])
else:
    vmin, vmax = VMIN_FIXED, VMAX_FIXED
print(f"continuous colour scale: vmin {vmin:.3f}, vmax {vmax:.3f}")

# --- CRS of the file and UTM <-> lat/lon converters
epsg = meta.get("ProjectedCSTypeGeoKey") or FALLBACK_EPSG
if not isinstance(epsg, int):
    epsg = FALLBACK_EPSG
print(f"CRS: EPSG:{epsg}")
to_wgs84 = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)

# Centre for the reference circles (and for the LatLon label)
if CENTER_LON_LAT is not None:
    CENTER_X, CENTER_Y = to_utm.transform(*CENTER_LON_LAT)
cx = CENTER_X if CENTER_X is not None else (extent[0] + extent[1]) / 2
cy = CENTER_Y if CENTER_Y is not None else (extent[2] + extent[3]) / 2
print(f"ring centre: E {cx:.1f}, N {cy:.1f}")

center_lon, center_lat = to_wgs84.transform(cx, cy)
print(f"ROI centre lat/lon: {center_lat:.{LATLON_DECIMALS}f}, {center_lon:.{LATLON_DECIMALS}f}")

# --- Titles and file names
_d = LATLON_DECIMALS
if SITE_NAME == "LatLon":
    site_label = f"lat {center_lat:.{_d}f}, lon {center_lon:.{_d}f}"
    site_tag = f"lat{center_lat:.{_d}f}_lon{center_lon:.{_d}f}"
else:
    site_label = SITE_NAME
    site_tag = SITE_NAME.replace(" ", "-")

MAP_TITLE = MAP_TITLE_OVERRIDE or f"{PPSTAT} - {site_label} {YEAR}"            # continuous map (left panel)
CLASS_TITLE = CLASS_TITLE_OVERRIDE or f"{PPSTAT} classes - {site_label} {YEAR}"  # classified map

_ppstat_tag = PPSTAT.replace(" ", "-")
if PNG_NAME_WITH_SITE:
    MAP_PNG = OUT_DIR / f"{STEM}_{_ppstat_tag}_{site_tag}_map.png"
    CLASS_PNG = OUT_DIR / f"{STEM}_{_ppstat_tag}_{site_tag}_classes.png"
else:
    MAP_PNG = OUT_DIR / f"{STEM}_map.png"
    CLASS_PNG = OUT_DIR / f"{STEM}_classes.png"
print("Map title:  ", MAP_TITLE)
print("Class title:", CLASS_TITLE)


def draw_rings(axis):
    """Add thin black dashed circles (RING_RADII, metres) around the centre."""
    xlim, ylim = axis.get_xlim(), axis.get_ylim()   # keep the map extent unchanged
    for r in RING_RADII:
        axis.add_patch(Circle(
            (cx, cy), r, fill=False, edgecolor=RING_COLOR,
            linewidth=RING_LW, linestyle=(0, (5, 3)), zorder=5,
        ))
        if RING_LABELS:
            d = r / np.sqrt(2)                       # label at 45 degrees, upper right
            axis.text(
                cx + d, cy + d, f"{r} m", fontsize=7, ha="left", va="bottom",
                zorder=6,
                bbox=dict(facecolor="white", alpha=0.7, edgecolor="none", pad=1),
            )
    axis.set_xlim(xlim)
    axis.set_ylim(ylim)


# %% 
#============================
# GENERATE CONTINUOUS MAP + HISTOGRAM
#==========================================
fig1, ax = plt.subplots(1, 2, figsize=(14, 6))

cmap_cont = plt.get_cmap(CMAP_NAME).copy()
cmap_cont.set_bad("lightgrey")           # masked pixels shown grey

im = ax[0].imshow(
    ndvi, cmap=cmap_cont, vmin=vmin, vmax=vmax,
    extent=extent, interpolation="nearest",
)
draw_rings(ax[0])
ax[0].set_title(MAP_TITLE)
ax[0].set_xlabel("Easting (m)")
ax[0].set_ylabel("Northing (m)")
fig1.colorbar(im, ax=ax[0], label=PPSTAT, shrink=0.8)

ax[1].hist(ndvi.compressed(), bins=HIST_BINS, color=HIST_COLOR, edgecolor="k")
ax[1].set_title(f"{PPSTAT} distribution")
ax[1].set_xlabel(PPSTAT)
ax[1].set_ylabel("Pixel count")

fig1.tight_layout()
fig1.savefig(MAP_PNG, dpi=200, bbox_inches="tight")  # save before show()
print("Saved:", MAP_PNG)
plt.show()


# %% 
#======================================
# GENERATE CLASSIFIED MAP W/ TUNED THRESHOLDS
#==============================================
cmap_cls = ListedColormap(COLORS)
cmap_cls.set_bad("white")
norm = BoundaryNorm(EDGES, cmap_cls.N)

fig2, ax2 = plt.subplots(figsize=(9, 7))
ax2.imshow(ndvi, cmap=cmap_cls, norm=norm, extent=extent, interpolation="nearest")
draw_rings(ax2)
ax2.set_title(CLASS_TITLE)
ax2.set_xlabel("Easting (m)")
ax2.set_ylabel("Northing (m)")
ax2.legend(
    handles=[Patch(facecolor=c, edgecolor="k", label=l) for c, l in zip(COLORS, LABELS)],
    loc="center left", bbox_to_anchor=(1.01, 0.5), title=f"{PPSTAT} class",
)

fig2.tight_layout()
fig2.savefig(CLASS_PNG, dpi=200, bbox_inches="tight")
print("Saved:", CLASS_PNG)
plt.show()


# %% 
#==================================
# SUMMARY STATS + CLASS PERCENTAGES
#==================================
vals = ndvi.compressed()
print(f"{PPSTAT}: valid pixels: {vals.size:,} of {ndvi.size:,}")
print(
    f"min {vals.min():.3f} | max {vals.max():.3f} | "
    f"mean {vals.mean():.3f} | median {np.median(vals):.3f} | std {vals.std():.3f}"
)

cls = np.digitize(vals, EDGES[1:-1])     # 0..4
for i, lab in enumerate(LABELS):
    print(f"{lab}: {(cls == i).mean() * 100:.1f}%")


# %% 
#============================================
# EXPORT PPSTAT DATA TO .csv (x, y, <ppstat>-in-tif)
#==========================================
# Column name is "<ppstat lower case>-in-tif": "ndvi-in-tif" for PPSTAT = "NDVI"
value_col = f"{PPSTAT.lower().replace(' ', '-')}-in-tif"

cols, rows = np.meshgrid(np.arange(ncols), np.arange(nrows))
df = pd.DataFrame({
    "x": (x0 + (cols + 0.5) * sx).ravel(),      # pixel centres, flattened to 1D
    "y": (y0 - (rows + 0.5) * sy).ravel(),
    value_col: np.ma.filled(ndvi, np.nan).ravel(),
}).dropna()

print(df.head())
print(f"rows: {len(df):,}")
csv_path = OUT_DIR / f"{STEM}.csv"
df.to_csv(csv_path, index=False)
print(f"Saved table to {csv_path}")
print("All outputs in:", OUT_DIR)
