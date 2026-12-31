#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vibe_shared_v4_0.py  -  SHARED v4.0 module of RL_WF02a, RL_WF02a_FROZEN, RL_WF01a,
RL_WF01b and RL_WF00 (absolute calibration). Keep it in the SAME FOLDER as the scripts.

It holds everything that must be identical in all scripts: index settings, D_LIMITS,
ABS_SCALE, table schemas, the VIBEdex mathematics and the Earth Engine graph.

VIBEdex v4.0
  E_t          = mean over ALL valid pixels of max(NDVI - X0, 0)^2            (per date)
  E_yr         = mean of E_t interpolated to every day of the year
  C            = sum(a_i^2) / (sum a_i)^2, patches of the ANNUAL habitat mask
                 (P90 of NDVI over the clear dates >= MESH_NDVI_THRESHOLD)    (per year)
  Q            = multi-band Rao's Q of the annual median image, vegetation only (per year)
  d_rel        = bilinear(C, Q) between the site's frozen D_LIMITS
  d_abs        = bilinear(C, Q) between the universal ABS_SCALE limits
  VIBEdex      = E_t * d_rel     (date)      V = E_yr * d_rel   (year)
  VIBEdex_rel  = 100 * VIBEdex / V_ref       H = 100 * V / V_ref  (100 = normal, YEAR value)
  VIBEdex_abs  = 100 * E * d_abs / ABS_SCALE["ref"]   (100 = what is possible)
The time-weighted mean of the per-date VIBEdex equals V.
"""
import hashlib
import json
import os
import re
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

try:
    import ee
except ImportError:          # RL_WF01b does not need Earth Engine
    ee = None

VERSION = "4.0"
NODATA = -9999               # "no value" code in the per-date files

# =============================================================================
# D_LIMITS  (PASTE HERE, ONCE: the entry printed by RL_WF02a_v4.0.py)
#   v3.3 entries are NOT valid in v4.0 (other variables, other key).
# =============================================================================
D_LIMITS = {
    # "lat19.190335_lon-100.088829_r3000m_32614_10m_v4-...":
    #     dict(coh=(<lo>, <hi>), raoq=(<lo>, <hi>), v_ref=<V of the baseline>),
}

# =============================================================================
# ABS_SCALE  (universal scale of VIBEdex_abs; replace with the RL_WF00 output)
#   The provisional ref is a theoretical ceiling: NDVI 0.85 on every pixel all year
#   and the best structure: (0.85 - 0.10)^2 * 1.3 = 0.731. It is NOT a measurement.
# =============================================================================
ABS_SCALE = dict(coh=(0.0, 1.0), raoq=(0.0, 0.6), ref=0.731,
                 status="PROVISIONAL-theoretical", tag=None)

# =============================================================================
# INDEX SETTINGS (keep FIXED across dates, years and sites)
# =============================================================================
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11"]
EXPORT_SCALE = 10            # metres
TILE_SCALE = 8               # memory head-room; raise if "User memory limit exceeded"
LIST_STATS_SCALE = 60        # metres; coarse scale is enough for the date table
RESAMPLE_20M = None          # None (nearest) | "bilinear" | "bicubic"

# ---- masks -------------------------------------------------------------------
APPLY_CLOUD_MASK = True
CLOUD_MASK_METHOD = "csplus"    # "csplus" = Cloud Score+ (recommended) | "scl" = legacy
CS_PLUS_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CS_PLUS_BAND = "cs_cdf"         # "cs_cdf" (recommended) or "cs"
CS_PLUS_THRESHOLD = 0.60        # keep pixels with cs_cdf >= threshold
CSPLUS_SCENE_CLOUD_MAX = 100    # 100 = NO scene-level filter
MASK_SCL_CLASSES = [0, 1, 3, 8, 9, 10, 11]   # legacy "scl" mode
LIST_CLOUD_MAX = 60             # scl mode: scene CLOUDY_PIXEL_PERCENTAGE limit
MASK_SNOW = True                # remove SCL class 11 (snow / ice) in csplus mode too
MASK_WATER = True               # permanent water is NOT part of the landscape (A_total)
WATER_OCCURRENCE_PCT = 80       # JRC Global Surface Water occurrence >= this = permanent
WATER_ASSET = "JRC/GSW1_4/GlobalSurfaceWater"

# ---- activity, thresholds ----------------------------------------------------
X0 = 0.10                    # bare-soil NDVI
NDVI_THRESHOLD = 0.25        # vegetation = ndvi > this (Rao's Q mask; columns F, G)
MESH_NDVI_THRESHOLD = 0.45   # habitat = ndvi >= this
NDBI_BANDS = ("B11", "B8A")  # ndbi = (B11 - B8A) / (B11 + B8A)
NDBI_THRESHOLD = 0.0         # ndbi mean uses ONLY pixels with ndbi > threshold
MESH_EIGHT_CONNECTED = False # True = 8-neighbour patches, False = 4-neighbour

# ---- Rao's Q: several bands, standardised with FIXED constants (mean, SD) ------
# z = (reflectance - mean) / SD. The distance is divided by sqrt(number of bands), so Q
# is in SD units. The mean cancels in the distances; the SD sets the band weight.
RAOQ_STD = {
    "B3": (0.07, 0.02),      # green, native 10 m
    "B5": (0.11, 0.03),      # red edge 1, native 20 m
    "B8": (0.30, 0.07),      # NIR, native 10 m
    "B11": (0.20, 0.05),     # SWIR-1, native 20 m
}
RAOQ_RADIUS_PX = 1           # 1 -> 3x3 window

# ---- annual structure (C and Q, once per year) ---------------------------------
STRUCT_NDVI_PCT = 90         # habitat mask = this percentile of NDVI over the year
STRUCT_CLEAR_MIN = 0.90      # use dates with roi_clear_pct >= 90 %
STRUCT_MIN_DATES = 6         # fewer clear dates: use the 6 clearest dates instead
STRUCT_MAX_DATES = 40        # more: an evenly spaced subset
STRUCT_MONTHS = None         # None = whole year; or growing-season months, e.g. [6, 7, 8, 9]

# ---- d: corner values and limits -------------------------------------------------
# Coherence changes d by a factor of about 2 (fragmentation is the stronger effect),
# diversity by about 1.3-1.4; the full range is 2.6x.
D_CORNERS = {   # (coherence class, Rao's Q class): d ; non-decreasing in both inputs
    ("Low", "Low"): 0.5,
    ("Low", "High"): 0.7,
    ("High", "Low"): 1.0,
    ("High", "High"): 1.3,
}
D_REF_PCT = (5, 95)          # percentiles of the baseline year(s)
D_MIN_WIDTH_COH = 0.40       # minimum width of the coherence range
D_MIN_WIDTH_RAOQ_REL = 1.0   # minimum width of the Rao's Q range = this * baseline median

# ---- annual series ------------------------------------------------------------------
SMOOTH_DAYS = 31             # odd; circular moving mean for the timing vital signs
SEASON_FRAC = 0.5            # season = smoothed E above min + 0.5 * (max - min)
EVERGREEN_AMP = 0.2          # amplitude < 0.2 * max: no season dates (evergreen)
MIN_DATES_WARN = 10
MAX_GAP_WARN = 90            # days

# ---- checks and settings tag --------------------------------------------------------
RAOQ_BANDS = list(RAOQ_STD)
RAOQ_INPUT = "+".join(RAOQ_BANDS)
NDBI_SWIR, NDBI_NIR = NDBI_BANDS
T, TM, TB = NDVI_THRESHOLD, MESH_NDVI_THRESHOLD, NDBI_THRESHOLD
MESH_NEIGHBORS = 8 if MESH_EIGHT_CONNECTED else 4

assert {"B4", "B8"} <= set(BANDS) and set(NDBI_BANDS) <= set(BANDS)
assert set(RAOQ_BANDS) <= set(BANDS), "BANDS must contain every Rao's Q band."
assert all(sd > 0 for _, sd in RAOQ_STD.values())
assert CLOUD_MASK_METHOD in ("csplus", "scl") and CS_PLUS_BAND in ("cs", "cs_cdf")
assert int(RAOQ_RADIUS_PX) >= 1 and SMOOTH_DAYS % 2 == 1
assert -1.0 < X0 < 1.0 and -1.0 < TM < 1.0 and -1.0 <= TB < 1.0
_c = D_CORNERS
assert (_c[("Low", "High")] >= _c[("Low", "Low")]
        and _c[("High", "High")] >= _c[("High", "Low")]
        and _c[("High", "Low")] >= _c[("Low", "Low")]
        and _c[("High", "High")] >= _c[("Low", "High")]), \
    "D_CORNERS must make d non-decreasing in both coherence and Rao's Q."


def thr_tag(v):
    """0.25 -> '0p25', 0.0 -> '0', -0.1 -> 'm0p1' (safe in names)."""
    return f"{v:g}".replace("-", "m").replace(".", "p")


def _mask_text():
    if CLOUD_MASK_METHOD == "csplus":
        s = f"csplus:{CS_PLUS_BAND}>={CS_PLUS_THRESHOLD:g}" + ("+snow" if MASK_SNOW else "")
    else:
        s = "scl"
    return s


MASK_TXT = _mask_text()
CLOUD_MASK_VALUE = ((MASK_TXT if APPLY_CLOUD_MASK else "none")
                    + (f"+water{WATER_OCCURRENCE_PCT:g}" if MASK_WATER else ""))
SCENE_CLOUD_MAX = CSPLUS_SCENE_CLOUD_MAX if CLOUD_MASK_METHOD == "csplus" else LIST_CLOUD_MAX

# The hash covers EVERY setting that changes a value: a change gives new caches and keys.
_ALL_SETTINGS = [BANDS, EXPORT_SCALE, RESAMPLE_20M, CLOUD_MASK_VALUE, CS_PLUS_COLLECTION,
                 MASK_SCL_CLASSES, SCENE_CLOUD_MAX, WATER_ASSET, X0, T, TM, NDBI_BANDS, TB,
                 MESH_NEIGHBORS, sorted(RAOQ_STD.items()), RAOQ_RADIUS_PX, STRUCT_NDVI_PCT,
                 STRUCT_CLEAR_MIN, STRUCT_MIN_DATES, STRUCT_MAX_DATES, STRUCT_MONTHS,
                 sorted(D_CORNERS.items())]
SETTINGS_TAG = (f"v4-t{thr_tag(T)}-tm{thr_tag(TM)}-n{MESH_NEIGHBORS}-"
                + hashlib.md5(repr(_ALL_SETTINGS).encode()).hexdigest()[:6])


def make_run_id(buffer_m, crs):
    """ROI radius, projection, scale and settings: used in folders, tables and D_LIMITS."""
    return f"r{buffer_m:g}m_{str(crs).split(':')[-1]}_{EXPORT_SCALE:g}m_{SETTINGS_TAG}"


def limits_key(lat, lon, run_id):
    """Key of D_LIMITS."""
    return f"lat{lat:.6f}_lon{lon:.6f}_{run_id}"


def utm_epsg(lon, lat):
    """EPSG code of the standard UTM zone of a point (WGS 84)."""
    zone = min(int((lon + 180) // 6) + 1, 60)
    return (32600 if lat >= 0 else 32700) + zone


def check_utm(lon, lat, crs):
    """Stop if EXPORT_CRS is a UTM zone far from the ROI; warn if it is not the standard."""
    want, have = utm_epsg(lon, lat), int(str(crs).split(":")[-1])
    if have == want:
        return
    if have // 100 in (326, 327):
        off = abs(lon - (-183 + 6 * (have % 100)))
        if off > 6:
            sys.exit(f"EXPORT_CRS {crs} is {off:.1f} degrees from its central meridian at "
                     f"this ROI. Use EPSG:{want}.")
    print(f"WARNING: EXPORT_CRS {crs} is not the standard UTM zone of this ROI (EPSG:{want}).")


# =============================================================================
# TABLE SCHEMAS   (A..S keep the v3.x names and positions; T.. are new in v4.0)
# =============================================================================
ROISTATS_SCHEMA = [   # (column, internal name, description); letter = position
    ("row", None, "row number"),
    ("date", "date", "acquisition date (YYYY-MM-DD)"),
    ("total_area-m2", "area_total_m2", "A_total = valid ROI area (no cloud, snow, water), m2"),
    ("total_px_ct", "n_px_total", "valid ROI pixels (ndvi not masked)"),
    ("ndvi_threshold", "ndvi_threshold", "NDVI threshold T (vegetation = ndvi > T)"),
    ("ndvi-px-ct_to_total-px-ct", "ndvi_ratio",
     "pixels with ndvi > T / total_px_ct (information only since v4.0)"),
    ("ndvi_unbsed-mean_roi", "ndvi_unbiased",
     "AGGREGATE NDVI = (mean B8 - mean B4)/(mean B8 + mean B4) over ndvi > T "
     "(brightness-weighted; information only since v4.0)"),
    ("ndbi_threshold", "ndbi_threshold", "NDBI threshold T_ndbi"),
    ("ndbi_unbsed-mean_roi", "ndbi_unbiased",
     "aggregate NDBI = (mean B11 - mean B8A)/(mean B11 + mean B8A) over ndbi > T_ndbi"),
    ("raoq_spectral-input", "raoq_input", "bands of Rao's Q (standardised, fixed constants)"),
    ("raoq_px-ct-window", "raoq_radius_px", "Rao's Q window radius in pixels (1 = 3x3)"),
    ("raoq_px-ct", "n_px_raoq", "pixels with a valid Rao's Q on this date"),
    ("raoq_mean_roi", "raoq_roi",
     "ROI mean of Rao's Q on this date, vegetation-only windows, SD units (diagnostic)"),
    ("mesh_neighbors", "mesh_connectivity", "patch connectivity (8 or 4 neighbours)"),
    ("mesh_habitat-threshold", "mesh_ndvi_threshold", "T_mesh (habitat = ndvi >= T_mesh)"),
    ("mesh_area-m2", "mesh_raw_m2",
     "effective mesh size sum(a_i^2)/A_total on this date, m2 (diagnostic)"),
    ("mesh_patches_ct", "n_patches", "number of patches on this date (diagnostic)"),
    ("VIBEdex", "VIBEdex", "VIBEdex of the date = E_t * d_rel"),
    ("VIBEdex_flag", "VIBEdex_flag", "MAX / MIN VIBEdex of the selected dates (WF02a)"),
    ("activity_Et", "activity", "E_t = mean of max(ndvi - X0, 0)^2 over ALL valid pixels"),
    ("ndvi_mean-all-px", "ndvi_mean_all", "plain mean NDVI over all valid pixels"),
    ("evi2_mean_roi", "evi2_roi", "mean EVI2 = 2.5(B8-B4)/(B8+2.4B4+1), all valid pixels"),
    ("nirv_mean_roi", "nirv_roi", "mean NIRv = NDVI * B8, all valid pixels"),
    ("coherence_yr", "coherence_yr", "habitat coherence C of the year"),
    ("raoq_yr", "raoq_yr", "vegetation-only Rao's Q of the year (SD units)"),
    ("d_rel", "d_rel", "structure factor, frozen site limits"),
    ("d_abs", "d_abs", "structure factor, universal limits"),
    ("VIBEdex_rel", "VIBEdex_rel", "100 * VIBEdex / V_ref (follows the season on one date)"),
    ("VIBEdex_abs", "VIBEdex_abs", "100 * E_t * d_abs / abs_ref (comparable between sites)"),
    ("coh_lo", "coh_lo", "coherence limit, lower"),
    ("coh_hi", "coh_hi", "coherence limit, upper"),
    ("raoq_lo", "raoq_lo", "Rao's Q limit, lower"),
    ("raoq_hi", "raoq_hi", "Rao's Q limit, upper"),
    ("V_ref", "v_ref", "annual V of the baseline (relative = 100)"),
    ("abs_ref", "abs_ref", "reference value of the absolute scale"),
    ("abs_status", "abs_status", "calibration status of the absolute scale"),
    ("cloud_mask", "cloud_mask", "cloud / snow / water mask"),
    ("run_id", "run_id", "ROI radius, EPSG, scale and settings tag"),
]
ROISTATS_COLUMNS = [c for c, _, _ in ROISTATS_SCHEMA]
TO_INTERNAL = {c: i for c, i, _ in ROISTATS_SCHEMA if i}
TEXT_COLS = {"date", "raoq_input", "VIBEdex_flag", "abs_status", "cloud_mask", "run_id"}
INT_COLS = {"n_px_total", "raoq_radius_px", "n_px_raoq", "mesh_connectivity", "n_patches"}

GEE_COLUMNS = [   # raw GEE roistats of one date (internal names)
    "date", "run_id", "cloud_mask", "area_total_m2", "n_px_total", "activity",
    "ndvi_mean_all", "evi2_roi", "nirv_roi", "ndvi_threshold", "ndvi_ratio",
    "ndvi_unbiased", "ndvi_mean_gt", "ndbi_threshold", "ndbi_unbiased", "ndbi_mean_gt",
    "raoq_input", "raoq_radius_px", "n_px_raoq", "raoq_roi", "mesh_connectivity",
    "mesh_ndvi_threshold", "mesh_raw_m2", "n_patches",
]
STRUCT_COLUMNS = [   # raw GEE annual structure (one row per year)
    "year", "run_id", "struct_dates", "n_struct_dates", "struct_clear_min",
    "area_valid_m2", "habitat_share", "coherence", "n_patches_yr", "raoq", "n_px_raoq_yr",
]
SITS_ALL_SCHEMA = [
    ("row", "row number"),
    ("date", "acquisition date"),
    ("tiles_ct", "number of Sentinel-2 (MGRS) tiles of the date"),
    ("scene_cloud_pct", "mean scene CLOUDY_PIXEL_PERCENTAGE of the tiles"),
    ("roi_cover_pct", "% of the ROI with data"),
    ("roi_clear_pct", "% of the ROI clear (active cloud / snow mask)"),
    ("cloud_mask", "mask applied to the roistats"),
]
ANNUAL_SCHEMA = [
    ("year", "sits year"), ("start", "first day"), ("end", "end day (exclusive)"),
    ("Lat", "ROI centre latitude"), ("Lon", "ROI centre longitude"),
    ("n_dates", "dates with an activity value"),
    ("longest_gap_days", "longest gap between dates (bridged by a straight line)"),
    ("E_yr", "VITAL SIGN activity: mean of E_t over all days"),
    ("coherence", "VITAL SIGN coherence C"),
    ("raoq", "VITAL SIGN diversity Q (SD units)"),
    ("greenup_doy", "VITAL SIGN timing: start of season (day of year)"),
    ("peak_doy", "VITAL SIGN timing: peak (day of year)"),
    ("senescence_doy", "VITAL SIGN timing: end of season (day of year)"),
    ("growing_weeks", "measured season length, weeks (52 = evergreen)"),
    ("d_rel", "structure factor, site limits"),
    ("V", "annual VIBEdex = E_yr * d_rel"),
    ("H", "RELATIVE VIBEdex = 100 * V / V_ref (100 = normal for this site)"),
    ("d_abs", "structure factor, universal limits"),
    ("VIBEdex_abs", "ABSOLUTE VIBEdex = 100 * E_yr * d_abs / abs_ref"),
    ("VIBEdex_median", "median of the per-date VIBEdex"),
    ("ndvi_yr", "time-weighted annual mean NDVI (benchmark)"),
    ("evi2_yr", "time-weighted annual mean EVI2"),
    ("nirv_yr", "time-weighted annual mean NIRv"),
    ("habitat_share", "habitat area / valid area"),
    ("n_patches_yr", "patches of the annual habitat mask"),
    ("n_struct_dates", "dates in the annual structure images"),
    ("struct_clear_min", "lowest roi_clear_pct of those dates"),
    ("coh_lo", "limit"), ("coh_hi", "limit"), ("raoq_lo", "limit"), ("raoq_hi", "limit"),
    ("V_ref", "baseline V"), ("abs_ref", "absolute reference"),
    ("abs_status", "calibration status"), ("d_limits_source", "origin of the limits"),
    ("run_id", "run id"),
]


def col_letter(i):
    """0 -> A, 25 -> Z, 26 -> AA."""
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


LETTER = {c: col_letter(i) for i, c in enumerate(ROISTATS_COLUMNS)}


def _num(v):
    """float, or NaN for missing / non-numeric / NODATA."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return np.nan
    return f if np.isfinite(f) and f != NODATA else np.nan


def roistats_internal(df):
    """roistats table (file names or GEE names) -> internal names, NODATA -> NaN."""
    out = df.rename(columns=TO_INTERNAL).copy()
    for c in out.columns:
        if c in TEXT_COLS or c == "row":
            continue
        num = pd.to_numeric(out[c], errors="coerce")
        out[c] = num.where(num != NODATA)
    if {"mesh_raw_m2", "area_total_m2"} <= set(out.columns):
        a = out["area_total_m2"]
        out["mesh_relative"] = (out["mesh_raw_m2"] / a).where(a > 0)
    if "date" in out.columns:
        out["date"] = out["date"].astype(str)
    return out


def roistats_table(df_int, rows=None, blank_nodata=False):
    """Internal table -> roistats file table. Missing numbers: -9999, or empty."""
    n, cols = len(df_int), {}
    for col, internal, _ in ROISTATS_SCHEMA:
        if internal is None:
            cols[col] = list(rows) if rows is not None else list(range(1, n + 1))
            continue
        if internal in df_int.columns:
            vals = df_int[internal].reset_index(drop=True)
        else:
            vals = pd.Series([np.nan] * n)
        if internal in TEXT_COLS:
            cols[col] = vals.astype(object).where(vals.notna(), "")
            continue
        num = pd.to_numeric(vals, errors="coerce").astype(float)
        num = num.where(num != NODATA)
        if internal in ("VIBEdex", "VIBEdex_rel", "VIBEdex_abs"):
            num = num.round(6)
        if not blank_nodata:
            num = num.fillna(NODATA)
        if internal in INT_COLS:
            num = num.round().astype("Int64")
        cols[col] = num
    return pd.DataFrame(cols)


def write_sits_all(df, path):
    t = df.rename(columns={"n_tiles": "tiles_ct"}).assign(cloud_mask=CLOUD_MASK_VALUE)
    t[[c for c, _ in SITS_ALL_SCHEMA[1:] if c in t.columns]].to_csv(path, index_label="row")


# =============================================================================
# VIBEdex MATHEMATICS
# =============================================================================
def rescale(x, lo, hi):
    """Linear 0-1 rescale between fixed limits, clipped."""
    if hi <= lo:
        raise ValueError("hi must exceed lo")
    return float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))


def d_continuous(coh, rao, coh_lim, rao_lim):
    """Bilinear interpolation between the four D_CORNERS values."""
    c, q, k = rescale(coh, *coh_lim), rescale(rao, *rao_lim), D_CORNERS
    d = (k[("Low", "Low")] * (1 - c) * (1 - q) + k[("Low", "High")] * (1 - c) * q
         + k[("High", "Low")] * c * (1 - q) + k[("High", "High")] * c * q)
    return d, c, q


def _chk_lim(name, lim):
    lo, hi = float(lim[0]), float(lim[1])
    if not (np.isfinite(lo) and np.isfinite(hi) and hi > lo):
        raise ValueError(f"{name} limits invalid: {lim}")
    return lo, hi


def make_limits(values, min_width, floor=0.0, ceil=None):
    """P5-P95 of the baseline value(s), widened to min_width and kept inside the range."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if not v.size:
        raise ValueError("no baseline value for the d limits.")
    lo, hi = (float(p) for p in np.percentile(v, D_REF_PCT))
    if hi - lo < min_width:
        mid = (lo + hi) / 2
        lo, hi = mid - min_width / 2, mid + min_width / 2
    if lo < floor:
        lo, hi = floor, max(hi, floor + min_width)
    if ceil is not None and hi > ceil:
        lo, hi = max(floor, min(lo, ceil - min_width)), ceil
    return lo, hi


def derive_limits(coh, rao, act):
    """Limits and V_ref from the annual C, Q and E_yr of the baseline year(s)."""
    lim = dict(coh=make_limits(coh, D_MIN_WIDTH_COH, 0.0, 1.0),
               raoq=make_limits(rao, max(D_MIN_WIDTH_RAOQ_REL * float(np.nanmedian(rao)), 1e-3)))
    v = [e * d_continuous(c, q, lim["coh"], lim["raoq"])[0] for c, q, e in zip(coh, rao, act)]
    lim["v_ref"] = float(np.nanmedian(v))
    return lim


def get_d_limits(key):
    """Frozen limits of this ROI + settings, from D_LIMITS."""
    if key not in D_LIMITS:
        raise KeyError(f"D_LIMITS has no entry {key!r}; paste the one printed by "
                       "RL_WF02a_v4.0.py into vibe_shared_v4_0.py.")
    lim = D_LIMITS[key]
    v_ref = float(lim["v_ref"])
    if not v_ref > 0:
        raise ValueError(f"v_ref must be > 0 in D_LIMITS[{key!r}]")
    return dict(coh=_chk_lim("coherence", lim["coh"]), raoq=_chk_lim("Rao's Q", lim["raoq"]),
                v_ref=v_ref, source=f"frozen D_LIMITS[{key!r}]", frozen=True)


def limits_entry_text(key, lim, comment):
    """Text of a D_LIMITS entry, ready to paste."""
    return (f"    # {comment}\n    \"{key}\":\n"
            f"        dict(coh=({lim['coh'][0]!r}, {lim['coh'][1]!r}), "
            f"raoq=({lim['raoq'][0]!r}, {lim['raoq'][1]!r}), v_ref={lim['v_ref']!r}),")


def abs_scale_note():
    if ABS_SCALE["tag"] not in (None, SETTINGS_TAG):
        print(f"WARNING: ABS_SCALE was calibrated with settings {ABS_SCALE['tag']}, not "
              f"{SETTINGS_TAG}: run RL_WF00 again.")
    if str(ABS_SCALE["status"]).startswith("PROVISIONAL"):
        print("NOTE: VIBEdex_abs uses the PROVISIONAL theoretical scale (run RL_WF00 to "
              "calibrate it).")


def vibe_value(E, coh, rao, lims):
    """Relative and absolute VIBEdex of an activity value (date or year)."""
    d_rel, cs, qs = d_continuous(coh, rao, lims["coh"], lims["raoq"])
    d_abs = d_continuous(coh, rao, ABS_SCALE["coh"], ABS_SCALE["raoq"])[0]
    v = E * d_rel
    return dict(coh_scaled=cs, raoq_scaled=qs, d_rel=d_rel, d_abs=d_abs, VIBEdex=v,
                VIBEdex_rel=100 * v / lims["v_ref"] if lims["v_ref"] > 0 else np.nan,
                VIBEdex_abs=100 * E * d_abs / ABS_SCALE["ref"])


VIBE_COMPONENT_SCHEMA = [
    ("date", "acquisition date"), ("Lat", "ROI centre latitude"),
    ("Lon", "ROI centre longitude"), ("activity", "E_t"),
    ("coherence_yr", "annual coherence C"), ("raoq_yr", "annual Rao's Q"),
    ("coh_lo", "coherence limit, lower"), ("coh_hi", "coherence limit, upper"),
    ("raoq_lo", "Rao's Q limit, lower"), ("raoq_hi", "Rao's Q limit, upper"),
    ("coh_scaled", "C rescaled 0-1"), ("raoq_scaled", "Q rescaled 0-1"),
    ("d_rel", "structure factor, site limits"), ("VIBEdex", "E_t * d_rel"),
    ("v_ref", "annual V of the baseline"), ("VIBEdex_rel", "100 * VIBEdex / v_ref"),
    ("d_abs", "structure factor, universal limits"), ("abs_ref", "absolute reference"),
    ("abs_status", "calibration status"), ("VIBEdex_abs", "100 * E_t * d_abs / abs_ref"),
    ("d_limits_source", "origin of the limits"), ("run_id", "run id"),
]
VIBE_COMPONENT_COLUMNS = [c for c, _ in VIBE_COMPONENT_SCHEMA]


def vibe_components(r, lims, lat, lon):
    """All VIBEdex components of ONE internal roistats row -> dict."""
    E, coh, rao = (_num(r.get(c)) for c in ("activity", "coherence_yr", "raoq_yr"))
    out = dict.fromkeys(("coh_scaled", "raoq_scaled", "d_rel", "d_abs", "VIBEdex",
                         "VIBEdex_rel", "VIBEdex_abs"), np.nan)
    missing = [n for n, v in (("E_t", E), ("coherence", coh), ("Rao's Q", rao))
               if not np.isfinite(v)]
    if missing:
        print(f"WARNING {r.get('date')}: no value for {missing}; VIBEdex set to NaN.")
    else:
        out.update(vibe_value(E, coh, rao, lims))
    out.update(date=str(r.get("date")), Lat=float(lat), Lon=float(lon), activity=E,
               coherence_yr=coh, raoq_yr=rao, coh_lo=lims["coh"][0], coh_hi=lims["coh"][1],
               raoq_lo=lims["raoq"][0], raoq_hi=lims["raoq"][1], v_ref=lims["v_ref"],
               abs_ref=ABS_SCALE["ref"], abs_status=ABS_SCALE["status"],
               d_limits_source=lims["source"], run_id=r.get("run_id"))
    return out


def add_vibe(df_int, lims, lat, lon):
    """Internal roistats table -> (same table with the VIBEdex columns, component table)."""
    comps = pd.DataFrame([vibe_components(r, lims, lat, lon) for _, r in df_int.iterrows()])
    out = df_int.reset_index(drop=True).copy()
    for c in ("coh_lo", "coh_hi", "raoq_lo", "raoq_hi", "v_ref", "abs_ref", "abs_status",
              "d_rel", "d_abs", "VIBEdex", "VIBEdex_rel", "VIBEdex_abs"):
        out[c] = comps[c].to_numpy()
    return out, comps[VIBE_COMPONENT_COLUMNS]


def vibe_line(c):
    return (f"{c['date']}: E_t {c['activity']:.4f} | C {c['coherence_yr']:.4f} -> "
            f"{c['coh_scaled']:.3f} | Q {c['raoq_yr']:.4f} -> {c['raoq_scaled']:.3f} | d "
            f"{c['d_rel']:.4f} | VIBEdex {c['VIBEdex']:.6f} | rel {c['VIBEdex_rel']:.1f} | "
            f"abs {c['VIBEdex_abs']:.1f}")


# ---- annual series ------------------------------------------------------------
def daily_series(dates, values):
    """Irregular dates -> 365 daily values (periodic linear interpolation)."""
    t = pd.to_datetime(pd.Series(list(dates))).dt.dayofyear.to_numpy(float)
    v = np.asarray(values, dtype=float)
    ok = np.isfinite(v)
    if not ok.any():
        return np.full(365, np.nan)
    return np.interp(np.arange(1, 366), t[ok], v[ok], period=365)


def longest_gap(dates):
    """Longest gap in days, including the gap across the year end."""
    t = np.sort(pd.to_datetime(pd.Series(list(dates))).dt.dayofyear.to_numpy(float))
    if t.size < 2:
        return 365
    return int(max(np.diff(t).max(), t[0] + 365 - t[-1]))


def season_timing(daily):
    """Green-up, peak, senescence (day of year) and season length of the smoothed series."""
    nan = dict(greenup_doy=np.nan, peak_doy=np.nan, senescence_doy=np.nan,
               growing_weeks=np.nan)
    if not np.isfinite(daily).all():
        return nan
    p = SMOOTH_DAYS // 2
    s = np.convolve(np.r_[daily[-p:], daily, daily[:p]], np.ones(SMOOTH_DAYS) / SMOOTH_DAYS,
                    mode="valid")
    peak, amp = int(np.argmax(s)), float(s.max() - s.min())
    if s.max() <= 0:
        return nan
    if amp < EVERGREEN_AMP * s.max():
        return dict(nan, peak_doy=peak + 1, growing_weeks=52.0)
    up = s >= s.min() + SEASON_FRAC * amp
    a = b = 0
    while a < 364 and up[(peak - a - 1) % 365]:
        a += 1
    while b < 364 and up[(peak + b + 1) % 365]:
        b += 1
    return dict(greenup_doy=(peak - a) % 365 + 1, peak_doy=peak + 1,
                senescence_doy=(peak + b) % 365 + 1,
                growing_weeks=round(min(a + b + 1, 365) / 7, 1))


def annual_row(df_int, struct, lims, lat, lon, year, start, end):
    """One row of ANNUAL_SCHEMA from the per-date table and the annual structure."""
    ok = df_int[pd.to_numeric(df_int["activity"], errors="coerce").notna()]
    daily = daily_series(ok["date"], ok["activity"])
    E = float(daily.mean())
    coh, rao = _num(struct["coherence"]), _num(struct["raoq"])
    v = vibe_value(E, coh, rao, lims)
    row = dict(year=year, start=start, end=end, Lat=lat, Lon=lon, n_dates=len(ok),
               longest_gap_days=longest_gap(ok["date"]), E_yr=E, coherence=coh, raoq=rao,
               d_rel=v["d_rel"], V=v["VIBEdex"], H=v["VIBEdex_rel"], d_abs=v["d_abs"],
               VIBEdex_abs=v["VIBEdex_abs"], VIBEdex_median=float(ok["VIBEdex"].median()),
               coh_lo=lims["coh"][0], coh_hi=lims["coh"][1], raoq_lo=lims["raoq"][0],
               raoq_hi=lims["raoq"][1], V_ref=lims["v_ref"], abs_ref=ABS_SCALE["ref"],
               abs_status=ABS_SCALE["status"], d_limits_source=lims["source"])
    row.update(season_timing(daily))
    for c, k in (("ndvi_yr", "ndvi_mean_all"), ("evi2_yr", "evi2_roi"), ("nirv_yr", "nirv_roi")):
        row[c] = float(daily_series(ok["date"], ok[k]).mean())
    for c in ("habitat_share", "n_patches_yr", "n_struct_dates", "struct_clear_min", "run_id"):
        row[c] = struct[c]
    return {c: row[c] for c, _ in ANNUAL_SCHEMA}


# =============================================================================
# EARTH ENGINE GRAPH
# =============================================================================
def gee_init():
    """Service-account login -> project id."""
    path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not path or not os.path.isfile(path):
        sys.exit("GOOGLE_APPLICATION_CREDENTIALS is not set or points to a missing file.")
    with open(path) as f:
        gac = json.load(f)
    ee.Initialize(ee.ServiceAccountCredentials(gac["client_email"], path),
                  project=gac["project_id"])
    assert ee.Number(1).add(1).getInfo() == 2, "Earth Engine basic call failed"
    return gac["project_id"]


def make_context(lon, lat, buffer_m, crs, start, end):
    """ROI, 10 m grid and image listing used by every GEE function."""
    check_utm(lon, lat, crs)
    roi = ee.Geometry.Point([lon, lat])
    aoi = roi.buffer(buffer_m)
    s2_all = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
              .filterBounds(aoi).filterDate(start, end))
    s2 = s2_all
    if CLOUD_MASK_METHOD == "csplus":
        s2 = s2.linkCollection(ee.ImageCollection(CS_PLUS_COLLECTION), ["cs", "cs_cdf"])
    listing = (s2.filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", SCENE_CLOUD_MAX))
               if SCENE_CLOUD_MAX < 100 else s2)
    transform = [EXPORT_SCALE, 0, 0, 0, -EXPORT_SCALE, 0]   # pixel edges on multiples of 10 m
    return SimpleNamespace(
        roi=roi, aoi=aoi, crs=crs, transform=transform, proj=ee.Projection(crs, transform),
        all=s2_all, listing=listing, run_id=make_run_id(buffer_m, crs),
        RR=dict(geometry=aoi, crs=crs, scale=EXPORT_SCALE, maxPixels=1e13,
                tileScale=TILE_SCALE))


def clear_mask(img):
    """Per-image clear mask (1 = keep)."""
    if CLOUD_MASK_METHOD == "csplus":
        ok = img.select(CS_PLUS_BAND).gte(CS_PLUS_THRESHOLD)
        if MASK_SNOW:
            ok = ok.And(img.select("SCL").neq(11))
        return ok.rename("clear")
    return (img.select("SCL").remap(MASK_SCL_CLASSES, [0] * len(MASK_SCL_CLASSES), 1)
            .rename("clear"))


def scale_bands(img, apply_mask):
    """Select BANDS, DN -> reflectance 0-1, optional resampling + cloud mask."""
    optical = img.select(BANDS).multiply(0.0001)
    if RESAMPLE_20M:
        optical = optical.resample(RESAMPLE_20M)
    if apply_mask:
        optical = optical.updateMask(clear_mask(img))
    return ee.Image(optical.copyProperties(img, ["system:time_start"]))


def day_image(ctx, ds):
    """All tiles of one date mosaicked; cloud, snow and permanent water masked."""
    d0 = ee.Date(ds)
    img = (ctx.listing.filterDate(d0, d0.advance(1, "day"))
           .map(lambda im: scale_bands(im, APPLY_CLOUD_MASK)).mosaic().select(BANDS))
    if MASK_WATER:
        occ = ee.Image(WATER_ASSET).select("occurrence").unmask(0)
        img = img.updateMask(occ.lt(WATER_OCCURRENCE_PCT))
    return img


def date_table(ctx):
    """One row per acquisition date (computed server-side) -> DataFrame, index 1..n."""
    n = ctx.listing.size().getInfo()
    print(f"Scenes found: {n}")
    if n == 0:
        sys.exit("No scenes matched; widen the dates or the scene cloud limit.")
    dates = (ctx.listing.aggregate_array("system:time_start")
             .map(lambda t: ee.Date(t).format("YYYY-MM-dd")).distinct().sort())

    def summary(ds):
        ds = ee.String(ds)
        d0 = ee.Date.parse("YYYY-MM-dd", ds)
        day = ctx.listing.filterDate(d0, d0.advance(1, "day"))
        has_data = day.select("SCL").mosaic().gt(0).unmask(0)
        clear = day.map(clear_mask).mosaic().unmask(0).And(has_data)
        frac = ee.Image.cat([has_data.rename("cover"), clear.rename("clear")]).reduceRegion(
            reducer=ee.Reducer.mean(), geometry=ctx.aoi, crs=ctx.crs,
            scale=LIST_STATS_SCALE, maxPixels=1e9)
        return ee.Feature(None, {
            "date": ds, "n_tiles": day.size(),
            "tiles": day.aggregate_array("MGRS_TILE").distinct().join(","),
            "scene_cloud_pct": day.aggregate_mean("CLOUDY_PIXEL_PERCENTAGE"),
            "roi_cover_pct": ee.Number(frac.get("cover")).multiply(100),
            "roi_clear_pct": ee.Number(frac.get("clear")).multiply(100),
        })

    info = ee.FeatureCollection(dates.map(summary)).getInfo()
    df = pd.DataFrame([f["properties"] for f in info["features"]])
    cols = ["date", "n_tiles", "tiles", "scene_cloud_pct", "roi_cover_pct", "roi_clear_pct"]
    df = df[[c for c in cols if c in df.columns]]
    df.index = np.arange(1, len(df) + 1)
    return df


def compute_raos_q(image, band_names, radius_px):
    """
    Rao's Q per pixel = mean of all N^2 pairwise Euclidean distances between the band
    vectors of the N = (2r+1)^2 pixels of a square window. `image` must be on a fixed
    projection. Pixels whose window contains a masked pixel are masked.
    """
    n_side = 2 * radius_px + 1
    n = n_side * n_side
    nb = len(band_names)
    kernel = ee.Kernel.square(radius_px, "pixels")

    nbh = image.neighborhoodToArray(kernel)
    columns = [nbh.select(b).arrayReshape(ee.Image(ee.Array([n, 1])), 2) for b in band_names]
    pixels = columns[0]
    for c in columns[1:]:
        pixels = pixels.arrayCat(c, 1)                       # [n, nb]

    p1 = pixels.arrayReshape(ee.Image(ee.Array([n, 1, nb])), 3).arrayRepeat(1, n)
    p2 = pixels.arrayReshape(ee.Image(ee.Array([1, n, nb])), 3).arrayRepeat(0, n)
    dist = p1.subtract(p2).pow(2).arrayReduce(ee.Reducer.sum(), [2]).sqrt()  # [n, n, 1]
    q = dist.arrayReduce(ee.Reducer.mean(), [0, 1]).arrayGet([0, 0, 0]).rename("raoq")
    complete = (image.mask().reduce(ee.Reducer.min())
                .reduceNeighborhood(ee.Reducer.min(), kernel))
    return q.updateMask(complete.gt(0))


def raoq_vegetation(ctx, bands_img, veg):
    """Multi-band Rao's Q (SD units) of windows that contain vegetation only."""
    mean = ee.Image.constant([RAOQ_STD[b][0] for b in RAOQ_BANDS])
    sd = ee.Image.constant([RAOQ_STD[b][1] for b in RAOQ_BANDS])
    z = (bands_img.select(RAOQ_BANDS).subtract(mean).divide(sd)
         .divide(float(np.sqrt(len(RAOQ_BANDS)))))
    # Fix the grid BEFORE the window so radius = 10 m pixels
    return compute_raos_q(z.updateMask(veg).reproject(ctx.proj), RAOQ_BANDS, RAOQ_RADIUS_PX)


def compute_ppstats(ctx, bands_img):
    """Per-pixel statistics of one date (lazy)."""
    ndvi = bands_img.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndbi = bands_img.normalizedDifference([NDBI_SWIR, NDBI_NIR]).rename("ndbi")
    evi2 = bands_img.expression(
        "2.5 * (N - R) / (N + 2.4 * R + 1)",
        {"N": bands_img.select("B8"), "R": bands_img.select("B4")}).rename("evi2")
    nirv = ndvi.multiply(bands_img.select("B8")).rename("nirv")
    veg = ndvi.gt(T)
    return SimpleNamespace(
        ndvi=ndvi, ndbi=ndbi, evi2=evi2, nirv=nirv, veg=veg, habitat=ndvi.gte(TM),
        built=ndbi.gt(TB), excess2=ndvi.subtract(X0).max(0).pow(2).rename("activity"),
        raoq=raoq_vegetation(ctx, bands_img, veg))


def mesh_patches(ctx, habitat):
    """Patches of a habitat mask -> (patch image, sum a, sum a^2, number)."""
    patch_img = (habitat.selfMask().toInt().rename("veg")
                 .addBands(ee.Image.pixelArea().rename("area")).clip(ctx.aoi))
    patches = patch_img.reduceToVectors(
        reducer=ee.Reducer.sum(), geometry=ctx.aoi, crs=ctx.crs, scale=EXPORT_SCALE,
        geometryType="centroid", eightConnected=MESH_EIGHT_CONNECTED, labelProperty="veg",
        maxPixels=1e13, tileScale=TILE_SCALE)
    patches = patches.map(lambda f: f.set("a2", ee.Number(f.get("sum")).pow(2)))
    return (patch_img, ee.Number(patches.aggregate_sum("sum")),
            ee.Number(patches.aggregate_sum("a2")), patches.size())


def valid_area(ctx, img):
    return ee.Number(ee.Image.pixelArea().updateMask(img.mask())
                     .reduceRegion(reducer=ee.Reducer.sum().unweighted(), **ctx.RR).get("area"))


def raoq_mean(ctx, raoq, empty):
    """(ROI mean, pixel count) of a Rao's Q image; `empty` if there is no valid window."""
    s = raoq.reduceRegion(reducer=ee.Reducer.mean().unweighted().combine(
        ee.Reducer.count(), sharedInputs=True), **ctx.RR)
    n = ee.Number(s.get("raoq_count"))
    return ee.Number(ee.Algorithms.If(n.gt(0), s.get("raoq_mean"), empty)), n


def aggregate_nd(ctx, bands_img, nd, mask, n, b1, b2):
    """Ratio of the band means over `mask`, and the mean of the pixel values."""
    name = nd.bandNames().get(0)
    m = (ee.Image.cat([bands_img.select([b1, b2]), nd]).updateMask(mask)
         .reduceRegion(reducer=ee.Reducer.mean().unweighted(), **ctx.RR))
    x, y = ee.Number(m.get(b1)), ee.Number(m.get(b2))
    agg = ee.Number(ee.Algorithms.If(n.gt(0), x.subtract(y).divide(x.add(y)), NODATA))
    return agg, ee.Number(ee.Algorithms.If(n.gt(0), m.get(name), NODATA))


def roistats_values(ctx, ds, bands_img, pp):
    """GEE roistats of ONE date (lazy) -> ({GEE_COLUMNS: value}, patch image)."""
    counts = ee.Image.cat([
        pp.ndvi.updateMask(pp.veg.Not()).rename("n_low"),
        pp.ndvi.updateMask(pp.veg).rename("n_high"),
        pp.ndbi.updateMask(pp.built).rename("n_ndbi_high"),
    ]).reduceRegion(reducer=ee.Reducer.count(), **ctx.RR)
    n_high = ee.Number(counts.get("n_high"))
    n_total = ee.Number(counts.get("n_low")).add(n_high)

    # over ALL valid pixels: no selection effect
    means = ee.Image.cat([pp.excess2, pp.ndvi, pp.evi2, pp.nirv]).reduceRegion(
        reducer=ee.Reducer.mean().unweighted(), **ctx.RR)

    ndvi_agg, ndvi_gt = aggregate_nd(ctx, bands_img, pp.ndvi, pp.veg, n_high, "B8", "B4")
    ndbi_agg, ndbi_gt = aggregate_nd(ctx, bands_img, pp.ndbi, pp.built,
                                     ee.Number(counts.get("n_ndbi_high")), NDBI_SWIR, NDBI_NIR)
    raoq_roi, n_raoq = raoq_mean(ctx, pp.raoq, NODATA)
    patch_img, _, sum_a2, n_patches = mesh_patches(ctx, pp.habitat)
    area_total = valid_area(ctx, pp.ndvi)

    values = {
        "date": ds, "run_id": ctx.run_id, "cloud_mask": CLOUD_MASK_VALUE,
        "area_total_m2": area_total, "n_px_total": n_total,
        "activity": means.get("activity"), "ndvi_mean_all": means.get("ndvi"),
        "evi2_roi": means.get("evi2"), "nirv_roi": means.get("nirv"),
        "ndvi_threshold": T, "ndvi_ratio": n_high.divide(n_total.max(1)),
        "ndvi_unbiased": ndvi_agg, "ndvi_mean_gt": ndvi_gt,
        "ndbi_threshold": TB, "ndbi_unbiased": ndbi_agg, "ndbi_mean_gt": ndbi_gt,
        "raoq_input": RAOQ_INPUT, "raoq_radius_px": RAOQ_RADIUS_PX,
        "n_px_raoq": n_raoq, "raoq_roi": raoq_roi,
        "mesh_connectivity": MESH_NEIGHBORS, "mesh_ndvi_threshold": TM,
        "mesh_raw_m2": sum_a2.divide(area_total), "n_patches": n_patches,
    }
    assert set(values) == set(GEE_COLUMNS)
    return values, patch_img


def structure_dates(dates_df):
    """Dates of the annual structure images: automatic, so WF02a and WF01a agree."""
    df = dates_df.copy()
    df["pct"] = pd.to_numeric(df["roi_clear_pct"], errors="coerce")
    df = df[df["pct"] > 0]
    if STRUCT_MONTHS:
        df = df[pd.to_datetime(df["date"]).dt.month.isin(STRUCT_MONTHS)]
    if df.empty:
        sys.exit("No clear date for the annual structure (check STRUCT_MONTHS).")
    hit = df[df["pct"] >= 100 * STRUCT_CLEAR_MIN - 1e-9]
    if len(hit) < STRUCT_MIN_DATES:
        print(f"NOTE: only {len(hit)} date(s) with roi_clear_pct >= "
              f"{100 * STRUCT_CLEAR_MIN:g} %; the {STRUCT_MIN_DATES} clearest dates are "
              "used for the annual structure.")
        hit = df.nlargest(STRUCT_MIN_DATES, "pct")
    hit = hit.sort_values("date")
    if len(hit) > STRUCT_MAX_DATES:
        hit = hit.iloc[np.unique(np.linspace(0, len(hit) - 1, STRUCT_MAX_DATES).round()
                                 .astype(int))]
    print(f"Annual structure: {len(hit)} dates, lowest roi_clear_pct {hit['pct'].min():.1f} %")
    return hit["date"].tolist(), float(hit["pct"].min())


def annual_structure(ctx, dates, clear_min, year):
    """Coherence C and vegetation-only Rao's Q of one year (lazy) -> ee.Feature."""
    imgs = []
    for ds in dates:
        b = day_image(ctx, ds)
        imgs.append(b.select(RAOQ_BANDS)
                    .addBands(b.normalizedDifference(["B8", "B4"]).rename("ndvi")))
    coll = ee.ImageCollection(imgs)
    peak = (coll.select("ndvi").reduce(ee.Reducer.percentile([STRUCT_NDVI_PCT]))
            .rename("ndvi"))
    _, sum_a, sum_a2, n_patches = mesh_patches(ctx, peak.gte(TM))
    area = valid_area(ctx, peak)
    raoq = raoq_vegetation(ctx, coll.select(RAOQ_BANDS).median(), peak.gt(T))
    q, n_q = raoq_mean(ctx, raoq, 0)
    values = {
        "year": str(year), "run_id": ctx.run_id, "struct_dates": " ".join(dates),
        "n_struct_dates": len(dates), "struct_clear_min": clear_min,
        "area_valid_m2": area, "habitat_share": sum_a.divide(area),
        # no habitat at all = the worst structure (0), not a missing value
        "coherence": ee.Algorithms.If(sum_a.gt(0), sum_a2.divide(sum_a.pow(2).max(1)), 0),
        "n_patches_yr": n_patches, "raoq": q, "n_px_raoq_yr": n_q,
    }
    assert set(values) == set(STRUCT_COLUMNS)
    return ee.Feature(None, values)
