#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 11 Dec 2026
Modified: v4.0
Authors : bruce-vdb, claude

-----------------------------------------------------------------------------
RL_WF-02a_v4.0.py  <== short name
RL_WF-02a_PULL-sentinel2_SELECT-sits_CALC-roistats+VIBEdex_BUILD-csvs+pngs+txt_v4.0.py
-----------------------------------------------------------------------------
  "sits" = Satellite Image Time Series. One year (START_DATE .. END_DATE) of
  Sentinel-2 data for ONE circular ROI is searched, a set of dates is selected and
  approved by the user, and roistats and VIBEdex are computed for every approved date
  and for the year. Index settings and formulas: vibe_shared_v4_0.py (same folder).

====================
Functionality
====================
  1. SEARCH   every acquisition date covering the ROI  --> sits-all_<tag>.csv
  2. PAUSE    threshold on roi_clear_pct, review loop, final approval.
              Set CLEAR_THRESHOLD / SELECTED_DATES / AUTO_APPROVE to skip the prompts.
              (The growing weeks are no longer typed: they are measured.)
  3. CSV      roistats_sits-selected_<tag>.csv created (row, date), completed in step 5
  4. GEE      (a) roistats of every approved date
              (b) annual structure: coherence C and vegetation-only Rao's Q, once per
                  year, from the clearest dates of the year (automatic)
  5. VIBEdex  per date: VIBEdex = E_t * d_rel, VIBEdex_rel, VIBEdex_abs
              per year: vibedex-annual_<tag>.csv (vital signs, V, H, VIBEdex_abs)
  6. PLOTS    date_vs_<variable>_<tag>.png (VIBEdex, ndvi, evi2, nirv, ndbi, raoq, patches)
  7. FREQ     sits-selected_freq-dist-outputs.txt
  8. EXPORTS  <DESKTOP_DIR>/sits_processed-data_lat<LAT>_lon<LON>_<sits-year>/
                  roistats_per-date_<run id>/   (one folder per radius/grid/mask/settings)
                  audit/
  <tag> = <sits-year>_lat<LAT>_lon<LON>

===============
Versions
===============
V4.0 changes (vs V3.3)
  * VIBEdex = E_t * d. E_t is the mean squared NDVI excess over ALL valid pixels. The
    exponent bins, m * f^2 * A^e and the typed growing weeks are removed.
  * d uses annual coherence and vegetation-only, multi-band Rao's Q.
  * Relative (H, normal = 100) and absolute (VIBEdex_abs) values.
  * EVI2, NIRv, plain mean NDVI, timing vital signs, longest gap.
  * Snow and permanent water are masked. Habitat = ndvi >= 0.45.
  * Cached results are separated by radius, projection, scale, mask and settings.
  * EXPORT_CRS is checked against the UTM zone of the ROI.
  * Table columns A..S keep names and positions; new columns follow from T.

=============
Method notes
=============
  * COMPUTE_MODE = "export": GEE table exports (parallel). "getinfo": one after the other.
  * SKIP_EXISTING = True: a date is not recomputed if its local file has the same run id.
  * NODATA is -9999 in the per-date files and EMPTY in roistats_sits-selected.
  * Do not mix v4.0 VIBEdex values with earlier versions.

---------------------------------------------------------------------------
QUICK START
---------------------------------------------------------------------------
    1. Update packages (in the ai-apis venv):
<<< bash
     cd ~/spyder-6/envs && source ./ai-apis/bin/activate

     python3 -m pip install --upgrade pip

     pip install --upgrade spyder-kernels earthengine-api geemap google-cloud-storage \
         numpy pandas matplotlib tifffile imagecodecs pyproj

     deactivate            
>>> 
     (then re-start the kernel)

  
    2. Set the environment variable, GOOGLE_APPLICATION_CREDENTIALS, in local computer that points to the
        downloaded .json file
<<< bash
      echo 'export GOOGLE_APPLICATION_CREDENTIALS="/path/to/key.json"' >> ~/.bashrc
      subl ~/.bashrc
      source ~/.bashrc
>>>

  3. Recommended sequence
     (a) Run this script for the baseline year.
     (b) Paste the D_LIMITS entry it prints into the shared module, RL_WF-00b_v4_0.py (once, for all scripts).
     (c) Run RL_WF-02a_FROZEN_v4.0.py for the other years.
     (d) Run the RL_WF-Series-03-Scripts_ANALYSES on the VIBEdex column.
     (e) Run RL_WF-01a_v4.0.py and RL_WF-01b_v4.0.py for a single date.

  4. Before running, check ROI_LON_LAT, START_DATE / END_DATE and EXPORT_CRS below.

  5. D_LIMITS_MODE
       "auto"   : frozen D_LIMITS entry if there is one, otherwise derive from this year
       "derive" : always derive from this year
       "frozen" : require a D_LIMITS entry; stop before any GEE work if there is none

  6. Clean the bucket:
     gcloud storage ls -l --recursive gs://ag-remote-bucket01/
     gcloud storage rm --recursive gs://ag-remote-bucket01/WF02a/

"""
# %%
import importlib
import io
import re
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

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
# CONFIGURATION FOR THIS RUN
# =============================================================================
    # ---- Region of interest and search window ----------------------------------
    # Universidad del Medio Ambiente (UMA), 4, Calle Del Pino,
    # San Mateo Acatitlán, Valle de Bravo, Estado de México, 51200, México

ROI_LON_LAT = [-100.088829, 19.190335]   # Longitude, Latitude

BUFFER_M = 3000                          # circular ROI radius, metres

START_DATE = "2022-01-01"
END_DATE = "2023-01-01"                  # end exclusive

EXPORT_CRS = 'EPSG:32614'                # WGS 84 / UTM zone 14N

D_LIMITS_MODE = "derive"                   # "auto" | "derive" | "frozen"

# ---- Date selection (PAUSE-1) -------------------------------------------------
CLEAR_THRESHOLD = None       # None = ask; 0-1, selects roi_clear_pct >= 100 * threshold
AUTO_APPROVE = False         # True + CLEAR_THRESHOLD set = no review loop
SELECTED_DATES = None        # None = interactive; or a list, e.g. ["2022-01-06", "2022-02-15"]

# ---- Graphics / frequency tables ------------------------------------------------
LATLON_DECIMALS = 6          # lat<LAT>_lon<LON> in all file names (6 = exact ROI point)
LATLON_PREFIX = None         # None = lat<LAT>_lon<LON>; or any text

PLOT_FIG_SIZE = (14, 7)
PLOT_DPI = 200
PLOT_SERIES = [   # (sits-selected column, file label, y-axis label, line colour, number format)
    ("VIBEdex", "VIBEdex", "VIBEdex", "seagreen", "{:.4f}"),
    ("ndvi_unbsed-mean_roi", "ndvi", "Aggregate ROI NDVI", "forestgreen", "{:.4f}"),
    ("evi2_mean_roi", "evi2", "ROI mean EVI2", "olivedrab", "{:.4f}"),
    ("nirv_mean_roi", "nirv", "ROI mean NIRv", "darkgreen", "{:.4f}"),
    ("ndbi_unbsed-mean_roi", "ndbi", "Aggregate ROI NDBI", "indianred", "{:.4f}"),
    ("raoq_mean_roi", "raoq", "ROI mean Rao's Q (multi-band)", "purple", "{:.4f}"),
    ("mesh_patches_ct", "mesh-patches", "MESH patches (count)", "steelblue", "{:.0f}"),
]

FREQ_VARIABLES = ["total_px_ct", "activity_Et", "ndvi_unbsed-mean_roi", "evi2_mean_roi",
                  "nirv_mean_roi", "ndbi_unbsed-mean_roi", "raoq_mean_roi", "mesh_area-m2",
                  "mesh_patches_ct", "VIBEdex", "VIBEdex_abs"]
FREQ_N_CLASSES = None         # None = Sturges: ceil(log2(N) + 1); or an int
FREQ_DECIMALS = 4

# ---- Outputs -------------------------------------------------------------------
BUCKET_NAME = "ag-remote-bucket01"
BUCKET_ROOT = "WF02a"
DESKTOP_DIR = Path("/home/bruce-vdb/Desktop")
FOLDER_PREFIX = "sits_processed-data"

COMPUTE_MODE = "export"      # "export" (GEE batch tasks via the bucket) | "getinfo"
RUN_EXPORT = True            # export mode: start the GEE tasks
RUN_DOWNLOAD = True          # export mode: read the GEE tables
SKIP_EXISTING = True         # reuse local results with the same run id
WRITE_AUDIT_FILES = True     # audit/ sub-folder (VIBE components, column key)
EXPORT_TIMEOUT_S = 4 * 60 * 60
POLL_EVERY_S = 30

# Overrides from RL_WF02a_FROZEN / RL_WF00 (empty when this script is run directly)
globals().update(globals().get("WF02A_OVERRIDES", {}))

# ---- Sanity checks (no edits needed) ---------------------------------------------
assert CLEAR_THRESHOLD is None or 0.0 <= CLEAR_THRESHOLD <= 1.0, "CLEAR_THRESHOLD must be 0-1."
assert COMPUTE_MODE in ("export", "getinfo")
assert D_LIMITS_MODE in ("auto", "derive", "frozen")
_ndays = (pd.Timestamp(END_DATE) - pd.Timestamp(START_DATE)).days
if _ndays not in (365, 366):
    print(f"WARNING: the search window has {_ndays} days; the annual values assume one year.")

# %%
# =============================================================================
# KEYS, TAGS AND D_LIMITS CHECK (before any GEE work)
# =============================================================================
_lon, _lat = ROI_LON_LAT
_dd = LATLON_DECIMALS
LATLON_TAG = LATLON_PREFIX or f"lat{_lat:.{_dd}f}_lon{_lon:.{_dd}f}"
LATLON_LABEL = f"lat {_lat:.{_dd}f}, lon {_lon:.{_dd}f}"
RUN_ID = make_run_id(BUFFER_M, EXPORT_CRS)
D_KEY = limits_key(_lat, _lon, RUN_ID)
if D_LIMITS_MODE == "frozen" and D_KEY not in D_LIMITS:
    sys.exit(f"D_LIMITS_MODE = 'frozen' but D_LIMITS has no entry {D_KEY!r}.\n"
             "Run RL_WF02a_v4.0.py for the baseline year and paste the entry it prints "
             "into the shared module, RL_WF-00b_v4_0.py")
_y0 = pd.Timestamp(START_DATE).strftime("%Y")
_y1 = (pd.Timestamp(END_DATE) - pd.Timedelta(days=1)).strftime("%Y")
YEAR_TAG = _y0 if _y0 == _y1 else f"{_y0}-{_y1}"
SITS_TAG = f"{YEAR_TAG}_{LATLON_TAG}"

# %%
# =============================================================================
# CREDENTIALS, REGION OF INTEREST (ROI), GRID, COLLECTION
# =============================================================================
project_id = gee_init()
ctx = make_context(_lon, _lat, BUFFER_M, EXPORT_CRS, START_DATE, END_DATE)
roi_x, roi_y = ctx.roi.transform(EXPORT_CRS, 0.01).coordinates().getInfo()
print(f"ROI centre: E {roi_x:.1f}, N {roi_y:.1f}  ({EXPORT_CRS})")
print(f"Run id: {RUN_ID}")
print(f"Mask: {CLOUD_MASK_VALUE}; scene-level filter: "
      f"{'none' if SCENE_CLOUD_MAX >= 100 else f'CLOUDY_PIXEL_PERCENTAGE < {SCENE_CLOUD_MAX}'}")
print(f"Rao's Q: bands {RAOQ_INPUT}, standardised, vegetation only, radius {RAOQ_RADIUS_PX} px")

# %%
# =============================================================================
# OUTPUT FOLDER  (single Desktop folder for ALL local outputs)
# =============================================================================
OUTPUT_DIR = DESKTOP_DIR / f"{FOLDER_PREFIX}_{LATLON_TAG}_{YEAR_TAG}"
ROISTATS_DIR = OUTPUT_DIR / f"roistats_per-date_{RUN_ID}"
AUDIT_DIR = OUTPUT_DIR / "audit"
for _d in (OUTPUT_DIR, ROISTATS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
if WRITE_AUDIT_FILES:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

SITS_ALL_CSV = OUTPUT_DIR / f"sits-all_{SITS_TAG}.csv"
SITS_SELECTED_CSV = OUTPUT_DIR / f"roistats_sits-selected_{SITS_TAG}.csv"
ANNUAL_CSV = OUTPUT_DIR / f"vibedex-annual_{SITS_TAG}.csv"
STRUCT_CSV = ROISTATS_DIR / f"structure_{SITS_TAG}.csv"
FREQ_TXT = OUTPUT_DIR / "sits-selected_freq-dist-outputs.txt"
VIBE_COMP_CSV = AUDIT_DIR / f"sits-vibe-components_{SITS_TAG}.csv"
COLUMN_KEY_CSV = AUDIT_DIR / "sits_column_key.csv"
BUCKET_DIR = f"{BUCKET_ROOT}/{SITS_TAG}/{RUN_ID}"
STRUCT_JOB = "structure"         # job name of the annual structure (other jobs = dates)


def plot_png(label):
    return OUTPUT_DIR / f"date_vs_{label}_{SITS_TAG}.png"


def roistats_local_path(ds):
    return ROISTATS_DIR / f"roistats_{ds}_{LATLON_TAG}.csv"


def blob_prefix(job):
    return f"{BUCKET_DIR}/roistats-gee_{job}_{LATLON_TAG}"


print("Output folder:", OUTPUT_DIR)

# %%
# =============================================================================
# 1. SEARCH: AVAILABLE DATES FOR THE ROI (one row per date, computed server-side)
# =============================================================================
dates_df = date_table(ctx)
write_sits_all(dates_df, SITS_ALL_CSV)
print("Saved:", SITS_ALL_CSV)

# %%
# =============================================================================
# 2. PAUSE-1: THRESHOLD, REVIEW / ADJUST, FINAL APPROVAL
# =============================================================================
available = dates_df["date"].tolist()
QUIT_WORDS = ("q", "quit", "exit")


def safe_input(prompt):
    try:
        return input(prompt)
    except EOFError:
        sys.exit("No interactive input available. Set CLEAR_THRESHOLD + AUTO_APPROVE "
                 "(or SELECTED_DATES) in the configuration.")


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

# %%
# =============================================================================
# 3. CREATE CSV-1: roistats_sits-selected_<tag>.csv (row, date; completed in step 5)
# =============================================================================
pd.DataFrame({"row": np.arange(1, len(approved) + 1), "date": approved}) \
    .to_csv(SITS_SELECTED_CSV, index=False)
print("Created:", SITS_SELECTED_CSV)

# %%
# =============================================================================
# 4. GEE GRAPHS + LOCAL FILES (per date, and the annual structure)
# =============================================================================
STRUCT_DATES, STRUCT_CLEAR = structure_dates(dates_df)


def date_roistats(ds):
    """Lazy server-side graph for ONE date -> ee.Feature (GEE_COLUMNS)."""
    bands_img = day_image(ctx, ds)
    values, _ = roistats_values(ctx, ds, bands_img, compute_ppstats(ctx, bands_img))
    return ee.Feature(None, values)


def job_feature(job):
    if job == STRUCT_JOB:
        return annual_structure(ctx, STRUCT_DATES, STRUCT_CLEAR, YEAR_TAG), STRUCT_COLUMNS
    return date_roistats(job), GEE_COLUMNS


def read_csv_or_none(path):
    if not path.is_file():
        return None
    try:
        df = pd.read_csv(path)
    except (ValueError, OSError, pd.errors.ParserError):
        return None
    return None if df.empty else df


def load_local_roistats(ds):
    """Internal one-row table of date ds if the local file has THIS run id, else None."""
    df = read_csv_or_none(roistats_local_path(ds))
    if df is None or not {"date", "run_id", "activity_Et"} <= set(df.columns):
        return None
    r = roistats_internal(df).iloc[[0]].copy()
    ok = str(r.iloc[0]["date"]) == ds and str(r.iloc[0]["run_id"]) == RUN_ID
    return r if ok else None


def load_local_structure():
    """Annual structure row (dict) if it has THIS run id and the same dates, else None."""
    df = read_csv_or_none(STRUCT_CSV)
    if df is None or not set(STRUCT_COLUMNS) <= set(df.columns):
        return None
    r = df.iloc[0].to_dict()
    ok = str(r["run_id"]) == RUN_ID and str(r["struct_dates"]) == " ".join(STRUCT_DATES)
    return r if ok else None


def save_job(job, df_raw):
    """Raw GEE table -> local file (VIBEdex columns still empty)."""
    if job == STRUCT_JOB:
        df_raw[STRUCT_COLUMNS].to_csv(STRUCT_CSV, index=False)
        return
    r = roistats_internal(df_raw).iloc[[0]].copy()
    r["date"] = job
    roistats_table(r).to_csv(roistats_local_path(job), index=False)


# %%
# =============================================================================
# 4. COMPUTE ON GEE: one table export per job (or getInfo), polled together
# =============================================================================
todo = [d for d in approved if not (SKIP_EXISTING and load_local_roistats(d) is not None)]
print(f"\nApproved dates: {len(approved)} | already computed locally (same run id): "
      f"{len(approved) - len(todo)} | to compute now: {len(todo)}  (mode: {COMPUTE_MODE})")
if SKIP_EXISTING and load_local_structure() is not None:
    print("Annual structure: already computed locally.")
else:
    todo.append(STRUCT_JOB)
    print("Annual structure: to compute now.")

export_completed, export_failed, export_unfinished = [], {}, {}

if todo and COMPUTE_MODE == "export" and RUN_EXPORT:
    tasks = {}
    for job in todo:
        try:
            feat, selectors = job_feature(job)
            task = ee.batch.Export.table.toCloudStorage(
                collection=ee.FeatureCollection([feat]),
                description=re.sub(r"[^A-Za-z0-9.,:;_-]", "_",
                                   f"WF02a_roistats_{job}_{SITS_TAG}")[:100],
                bucket=BUCKET_NAME,
                fileNamePrefix=blob_prefix(job),
                fileFormat="CSV",
                selectors=selectors,
            )
            task.start()
            tasks[job] = task
        except Exception as exc:
            export_failed[job] = f"could not start: {exc}"
            print(f"  !! {job}: could not start ({exc}) - other jobs continue")
    print(f"Export tasks started: {len(tasks)}")

    t0 = time.time()
    pending = dict(tasks)
    while pending:
        for job, t in list(pending.items()):
            try:
                status = t.status()
            except Exception as exc:
                print(f"  status check failed for {job} ({exc}); will retry")
                continue
            state = status.get("state")
            if state == "COMPLETED":
                export_completed.append(job)
                del pending[job]
            elif state in ("FAILED", "CANCELLED", "CANCEL_REQUESTED"):
                export_failed[job] = f"{state}: {status.get('error_message')}"
                print(f"  [{int(time.time() - t0):>5}s] !! {job}: {export_failed[job]}")
                del pending[job]
        print(f"  [{int(time.time() - t0):>5}s] completed {len(export_completed)}, "
              f"failed {len(export_failed)}, pending {len(pending)}")
        if not pending:
            break
        if time.time() - t0 > EXPORT_TIMEOUT_S:
            export_unfinished = {job: t.id for job, t in pending.items()}
            print(f"  Timed out after {EXPORT_TIMEOUT_S} s; still running on GEE:")
            for job, tid in export_unfinished.items():
                print(f"    {job}  (task id {tid})")
            print("  Re-run later with RUN_EXPORT = False to download them.")
            break
        time.sleep(POLL_EVERY_S)

download_failed = {}
if todo and COMPUTE_MODE == "export" and RUN_DOWNLOAD:
    client = storage.Client(project=project_id)
    bucket = client.bucket(BUCKET_NAME)
    want = sorted(export_completed) if RUN_EXPORT else todo
    n_dl = 0
    for job in want:
        blobs = [b for b in client.list_blobs(bucket, prefix=blob_prefix(job))
                 if b.name.endswith(".csv")]
        if not blobs:
            print(f"  {job}: no CSV in gs://{BUCKET_NAME}/{blob_prefix(job)}*")
            continue
        newest = max(blobs, key=lambda b: b.updated.timestamp() if b.updated else 0.0)
        try:
            save_job(job, pd.read_csv(io.StringIO(newest.download_as_text())))
            n_dl += 1
        except Exception as exc:
            download_failed[job] = str(exc)
            print(f"  !! {job}: could not read {newest.name} ({exc})")
    print(f"Read {n_dl} GEE table(s) -> {ROISTATS_DIR.name}/")

getinfo_failed = {}
if todo and COMPUTE_MODE == "getinfo":
    for i, job in enumerate(todo, 1):
        t0 = time.time()
        try:
            feat, selectors = job_feature(job)
            props = feat.getInfo()["properties"]
            save_job(job, pd.DataFrame([{c: props.get(c) for c in selectors}]))
            print(f"  [{i}/{len(todo)}] {job}: done in {time.time() - t0:.0f} s")
        except Exception as exc:
            getinfo_failed[job] = str(exc)
            print(f"  [{i}/{len(todo)}] !! {job}: {exc}  (other jobs continue; "
                  "try COMPUTE_MODE = 'export')")

# %%
# =============================================================================
# 4. ASSEMBLE THE ROISTATS OF ALL APPROVED DATES + THE ANNUAL STRUCTURE
# =============================================================================
frames, missing_dates = [], []
for ds in approved:
    r = load_local_roistats(ds)
    if r is not None:
        frames.append(r)
    else:
        missing_dates.append(ds)

if not frames:
    sys.exit("No roistats available for any approved date (see the messages above).")
rs_int = pd.concat(frames, ignore_index=True)
print(f"\nroistats available for {len(rs_int)} of {len(approved)} approved date(s).")
if missing_dates:
    print(f"  missing ({len(missing_dates)}): {missing_dates}  -> empty rows in sits-selected")

struct = load_local_structure()
if struct is None:
    sys.exit("The annual structure (coherence, Rao's Q) is not available: VIBEdex cannot be "
             "computed. See the messages above and re-run; finished dates are reused.")
rs_int["coherence_yr"] = _num(struct["coherence"])
rs_int["raoq_yr"] = _num(struct["raoq"])

# %%
# =============================================================================
# 5. VIBEdex PER DATE AND PER YEAR
# =============================================================================
print("\nVIBE INDEX v4.0")
abs_scale_note()
E_YR = float(daily_series(rs_int["date"], rs_int["activity"]).mean())
if not np.isfinite(E_YR):
    sys.exit("No activity value on any approved date.")
try:
    if D_LIMITS_MODE != "derive" and D_KEY in D_LIMITS:
        lims = get_d_limits(D_KEY)
    else:
        lims = derive_limits([_num(struct["coherence"])], [_num(struct["raoq"])], [E_YR])
        lims.update(source=f"derived from the baseline year {YEAR_TAG} (not frozen)",
                    frozen=False)
except ValueError as exc:
    sys.exit(f"d reference limits: {exc}")
print(f"d reference limits ({lims['source']}):\n"
      f"  coherence {lims['coh'][0]:.4f} - {lims['coh'][1]:.4f}\n"
      f"  Rao's Q   {lims['raoq'][0]:.4f} - {lims['raoq'][1]:.4f}\n"
      f"  V_ref     {lims['v_ref']:.6f}")
if not lims["frozen"]:
    if missing_dates:
        print(f"WARNING: derived without {len(missing_dates)} approved date(s); "
              "re-run before freezing.")
    print("To FREEZE these values, paste into D_LIMITS in the shared module, RL_WF-00b_v4_0.py:\n"
          + limits_entry_text(D_KEY, lims, f"{datetime.now():%d %b %Y}, {START_DATE} to "
                                           f"{END_DATE}, mask {CLOUD_MASK_VALUE}"))

rs_int, vibe_all = add_vibe(rs_int, lims, _lat, _lon)
for _, _r in vibe_all.iterrows():
    print("  " + vibe_line(_r))

ANNUAL_ROW = annual_row(rs_int, struct, lims, _lat, _lon, YEAR_TAG, START_DATE, END_DATE)
pd.DataFrame([ANNUAL_ROW]).to_csv(ANNUAL_CSV, index=False)
print(f"\nVITAL SIGNS {YEAR_TAG}")
for _k in ("n_dates", "longest_gap_days", "E_yr", "coherence", "raoq", "greenup_doy",
           "peak_doy", "senescence_doy", "growing_weeks", "V", "H", "VIBEdex_abs",
           "ndvi_yr", "evi2_yr", "nirv_yr"):
    _x = ANNUAL_ROW[_k]
    print(f"  {_k:<18} {_x:.4f}" if isinstance(_x, float) else f"  {_k:<18} {_x}")
if ANNUAL_ROW["n_dates"] < MIN_DATES_WARN or ANNUAL_ROW["longest_gap_days"] > MAX_GAP_WARN:
    print("WARNING: few dates or a long gap: the annual values depend on interpolation.")
print("Saved:", ANNUAL_CSV)

final_int = pd.DataFrame({"date": approved}).merge(rs_int, on="date", how="left")
final_int["VIBEdex_flag"] = ""
_v = pd.to_numeric(final_int["VIBEdex"], errors="coerce").round(6)
if _v.notna().any():
    VIBE_MAX, VIBE_MIN, VIBE_MED = float(_v.max()), float(_v.min()), float(_v.median())
    final_int.loc[_v == VIBE_MIN, "VIBEdex_flag"] = "MIN"
    final_int.loc[_v == VIBE_MAX, "VIBEdex_flag"] = "MAX"   # MAX wins if all equal
    MAX_DATES = final_int.loc[_v == VIBE_MAX, "date"].tolist()
    MIN_DATES = final_int.loc[_v == VIBE_MIN, "date"].tolist()
else:
    VIBE_MAX = VIBE_MIN = VIBE_MED = np.nan
    MAX_DATES, MIN_DATES = [], []

final_df = roistats_table(final_int, blank_nodata=True)
final_df.to_csv(SITS_SELECTED_CSV, index=False)
print("\nSaved:", SITS_SELECTED_CSV)
print(f"  VIBEdex MAX = {VIBE_MAX:.6f} on {MAX_DATES}  (MAX / MIN mostly show the season)")
print(f"  VIBEdex MIN = {VIBE_MIN:.6f} on {MIN_DATES}")
print(f"  VIBEdex median = {VIBE_MED:.6f}  ({int(_v.notna().sum())} of {len(final_df)} dates)")

# per-date files: same columns, row = row in roistats_sits-selected, NODATA = -9999
_have = set(rs_int["date"])
n_pd = 0
for i, ds in enumerate(final_int["date"]):
    if ds in _have:
        roistats_table(final_int.iloc[[i]], rows=[i + 1]) \
            .to_csv(roistats_local_path(ds), index=False)
        n_pd += 1
print(f"Per-date roistats rewritten (with VIBEdex): {n_pd} file(s) in {ROISTATS_DIR.name}/")

if WRITE_AUDIT_FILES:
    vibe_all.to_csv(VIBE_COMP_CSV, index=False)
    _rs_schema = [(c, d) for c, _, d in ROISTATS_SCHEMA]
    key_rows = []
    for fname, schema in (
            (SITS_ALL_CSV.name, SITS_ALL_SCHEMA),
            (SITS_SELECTED_CSV.name, _rs_schema),
            (f"{ROISTATS_DIR.name}/roistats_<YYYY-MM-DD>_{LATLON_TAG}.csv", _rs_schema),
            (ANNUAL_CSV.name, ANNUAL_SCHEMA),
            (VIBE_COMP_CSV.name, VIBE_COMPONENT_SCHEMA)):
        for i, (c, desc) in enumerate(schema):
            key_rows.append(dict(file=fname, letter=col_letter(i), column=c, description=desc))
    pd.DataFrame(key_rows).to_csv(COLUMN_KEY_CSV, index=False)
    print(f"Audit files: {VIBE_COMP_CSV.name}, {COLUMN_KEY_CSV.name}  (in {AUDIT_DIR})")

# %%
# =============================================================================
# 6. X-Y PLOTS: ACQUISITION DATE vs each PLOT_SERIES column (max, min, median marked)
# =============================================================================
_thr_txt = f"{threshold_used:g}" if threshold_used is not None else "n/a (SELECTED_DATES)"
PLOT_INFO = (f"approved dates {len(final_df)} | clear threshold {_thr_txt} | mask "
             f"{CLOUD_MASK_VALUE} | X0 {X0:g}, T {T:g}, T_mesh {TM:g}, T_ndbi {TB:g} | year: "
             f"E_yr {ANNUAL_ROW['E_yr']:.4f}, C {ANNUAL_ROW['coherence']:.3f}, Q "
             f"{ANNUAL_ROW['raoq']:.3f}, H {ANNUAL_ROW['H']:.1f}, VIBEdex_abs "
             f"{ANNUAL_ROW['VIBEdex_abs']:.1f} ({ABS_SCALE['status']}) | d limits: "
             f"{'frozen' if lims['frozen'] else lims['source']}")


def plot_date_series(df, col, label, ylabel, color, fmt, png):
    """Date vs one sits-selected column."""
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
    fig.tight_layout(rect=(0, 0.07, 1, 1))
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
    "WF02a frequency distributions of selected roistats + VIBEdex (v4.0)",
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
    blocks += [freq_dist_text(final_df[var], f"{LETTER.get(var, '?')} {var}",
                              SITS_SELECTED_CSV.name, FREQ_N_CLASSES), "", ""]
FREQ_TXT.write_text("\n".join(blocks), encoding="utf-8")
print("Saved:", FREQ_TXT)

# %%
# =============================================================================
# 8. DONE: outputs in ONE Desktop folder
# =============================================================================
print("\nAll outputs in:", OUTPUT_DIR)
for p in ([SITS_ALL_CSV, SITS_SELECTED_CSV, ANNUAL_CSV]
          + [plot_png(s[1]) for s in PLOT_SERIES] + [FREQ_TXT]):
    print(f"  {'OK ' if p.is_file() else '-- '} {p.name}")
print(f"  per-date roistats: {len(list(ROISTATS_DIR.glob(f'roistats_*_{LATLON_TAG}.csv')))} "
      f"file(s) in {ROISTATS_DIR.name}/")
if export_failed or export_unfinished or getinfo_failed or download_failed or missing_dates:
    print(f"NOTE: failed {len(export_failed) + len(getinfo_failed) + len(download_failed)}, "
          f"unfinished {len(export_unfinished)}, dates without roistats {len(missing_dates)} "
          "(re-run: completed dates are reused with SKIP_EXISTING = True).")
print("Done.")
