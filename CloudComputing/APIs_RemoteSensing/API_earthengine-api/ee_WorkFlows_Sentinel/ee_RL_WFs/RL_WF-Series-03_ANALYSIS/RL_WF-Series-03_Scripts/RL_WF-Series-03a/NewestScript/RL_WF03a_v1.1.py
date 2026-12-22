#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 21 Dec 2026
Revised: 21 Dec 2026 (v1.1: outputs go to a year-labelled folder on Desktop)
Authors : bruce-vdb, claude-opus-5-5

-------------------------------------------------
RL_WF03a_v1.1.py
-------------------------------------------------

Seasonal VIBEdex medians per year from yearly "roistats_sits-selected" CSV files.

For every yearly CSV file:
  * Column B ("date")    -> scene date -> year + seasonal bin
  * Column R ("VIBEdex") -> VIBEdex value of that scene
  * Seasonal bins: Jan-Mar, Apr-Jun, Jul-Sept, Oct-Dec
  * Median VIBEdex of every seasonal bin
  * Average of the (available) seasonal medians for the year


Output  (in <Desktop>/VBdx-medians_<START>-<END>/, created if needed)
------
  VBdx-medians_lat<LAT>_lon<LON>_<START>-<END>.csv
      Year | Jan-Mar (VBdx med) | Apr-Jun (VBdx med) | Jul-Sept (VBdx med) |
      Oct-Dec (VBdx med) | Av. VBdx Medians
  VBdx-medians_lat<LAT>_lon<LON>_<START>-<END>.png
      (a) seasonal median VIBEdex profile, one line per year
      (b) seasonal medians and annual average versus year

Numerical notes
---------------
  * VIBEdex values are read as text and converted to Python Decimal, so the
    medians and averages are exact (no binary floating-point noise). Results
    are rounded only when written (DECIMALS places, ROUND_HALF_UP).
  * The annual average is computed from the UNROUNDED seasonal medians.
  * Even number of scenes in a bin -> median = mean of the two middle values.
  * A bin with no scenes is left blank. The annual average then uses only the
    available bins, and a warning is printed.
  * Rows with an empty or non-numeric VIBEdex value are skipped with a warning.

Usage
-----
  1) Edit the USER CONFIGURATION block below and run:
        
  2) Or override any setting on the command line, e.g.:
         python3 RL_WF03a_v1.1.py --lat 19.190335 --lon -100.088829 \
             --start 2019 --end 2025 --dir /home/bruce-vdb/Desktop
  3) Or answer prompts:
         python3 RL_WF03a_v1.1.py --interactive

Requirements: Python 3.8+, matplotlib (only for the plot).
"""

import argparse
import csv
import glob
import os
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from statistics import median

# =============================================================================
# USER CONFIGURATION  (edit these values, or override them on the command line)
# =============================================================================

# i) ROI coordinates. Keep them as TEXT so the file names keep the exact digits.
LAT = "19.190335"
LON = "-100.088829"

# ii) First and last year to process (inclusive).
START_YEAR = 2019
END_YEAR = 2025

# iii) Location of the yearly CSV files, and (optionally) an explicit list.
INPUT_DIR = "/home/bruce-vdb/Desktop"

############
# FIND FILES
##############
# If CSV_FILES is empty, the files are found automatically in INPUT_DIR
# using FILE_PATTERN (and a looser search as a fallback).
# File names may be bare names (looked up in INPUT_DIR) or full paths.
CSV_FILES = [
    # "roistats_sits-selected_2019_lat19.190335_lon-100.088829.csv",
    # "roistats_sits-selected_2020_lat19.190335_lon-100.088829.csv",
]
FILE_PATTERN = "roistats_sits-selected_{year}_lat{lat}_lon{lon}.csv"

# Output location. The script creates the folder
#   VBdx-medians_<START>-<END>
# inside OUTPUT_BASE. Set OUTPUT_DIR (or use --outdir) to write to an exact
# folder instead.
OUTPUT_BASE = "/home/bruce-vdb/Desktop"
OUTPUT_DIR = None

# Decimal places written to the output CSV.
DECIMALS = 6

# Append scene-count columns (n per season) after column F?  (default: off)
INCLUDE_SCENE_COUNTS = False

# Plot options.
MAKE_PLOT = True
SHOW_PLOT = False      # True -> also open an interactive window
PLOT_DPI = 200

# Column identification (names first; positional fallback B=1, R=17).
DATE_COLUMN_NAME = "date"
VBDX_COLUMN_NAME = "VIBEdex"
DATE_COLUMN_INDEX = 1     # column B
VBDX_COLUMN_INDEX = 17    # column R

# =============================================================================
# END OF USER CONFIGURATION
# =============================================================================

SEASON_LABELS = ["Jan-Mar", "Apr-Jun", "Jul-Sept", "Oct-Dec"]
OUT_HEADER = [
    "Year",
    "Jan-Mar (VBdx med)",
    "Apr-Jun (VBdx med)",
    "Jul-Sept (VBdx med)",
    "Oct-Dec (VBdx med)",
    "Av. VBdx Medians",
]
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%Y%m%d")


def warn(msg):
    print(f"WARNING: {msg}", file=sys.stderr)


def season_index(month):
    """1-3 -> 0, 4-6 -> 1, 7-9 -> 2, 10-12 -> 3"""
    return (month - 1) // 3


def parse_date(text):
    text = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text[:10] if fmt.count("%") == 3 and "-" in fmt else text, fmt)
        except ValueError:
            continue
    # last attempt: ISO strings with a time component
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def to_decimal(text):
    try:
        d = Decimal(str(text).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def fmt_dec(d, decimals=DECIMALS):
    if d is None:
        return ""
    q = Decimal(1).scaleb(-decimals)          # e.g. 1E-6
    return str(d.quantize(q, rounding=ROUND_HALF_UP))


# -----------------------------------------------------------------------------
# File discovery
# -----------------------------------------------------------------------------
def resolve_files(input_dir, csv_files, lat, lon, start, end):
    """Return a sorted list of existing CSV paths to process."""
    paths = []
    if csv_files:
        for f in csv_files:
            p = f if os.path.isabs(f) else os.path.join(input_dir, f)
            p = os.path.expanduser(p)
            if os.path.isfile(p):
                paths.append(p)
            else:
                warn(f"listed file not found, skipped: {p}")
    else:
        for year in range(start, end + 1):
            p = os.path.join(input_dir, FILE_PATTERN.format(year=year, lat=lat, lon=lon))
            if os.path.isfile(p):
                paths.append(p)
                continue
            hits = sorted(glob.glob(os.path.join(input_dir, f"*{year}*lat{lat}*lon{lon}*.csv")))
            hits = [h for h in hits if "VBdx-medians" not in os.path.basename(h)]
            if hits:
                if len(hits) > 1:
                    warn(f"several candidate files for {year}; using all of them: {hits}")
                paths.extend(hits)
            else:
                warn(f"no CSV file found for year {year} in {input_dir}")
    # de-duplicate, keep order
    seen, unique = set(), []
    for p in paths:
        ap = os.path.abspath(p)
        if ap not in seen:
            seen.add(ap)
            unique.append(ap)
    return unique


# -----------------------------------------------------------------------------
# Reading
# -----------------------------------------------------------------------------
def read_scenes(path):
    """Yield (datetime, Decimal VIBEdex) for every usable row of one CSV."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            warn(f"empty file: {path}")
            return
        norm = [h.strip().lower() for h in header]
        d_idx = norm.index(DATE_COLUMN_NAME.lower()) if DATE_COLUMN_NAME.lower() in norm else DATE_COLUMN_INDEX
        v_idx = norm.index(VBDX_COLUMN_NAME.lower()) if VBDX_COLUMN_NAME.lower() in norm else VBDX_COLUMN_INDEX
        if DATE_COLUMN_NAME.lower() not in norm or VBDX_COLUMN_NAME.lower() not in norm:
            warn(f"{os.path.basename(path)}: header names not found, using columns "
                 f"{d_idx + 1} (date) and {v_idx + 1} (VIBEdex)")

        for line_no, row in enumerate(reader, start=2):
            if not row or all(not c.strip() for c in row):
                continue
            if len(row) <= max(d_idx, v_idx):
                warn(f"{os.path.basename(path)} line {line_no}: too few columns, skipped")
                continue
            dt = parse_date(row[d_idx])
            if dt is None:
                warn(f"{os.path.basename(path)} line {line_no}: bad date '{row[d_idx]}', skipped")
                continue
            val = to_decimal(row[v_idx])
            if val is None:
                warn(f"{os.path.basename(path)} line {line_no}: no valid VIBEdex "
                     f"('{row[v_idx]}'), skipped")
                continue
            yield dt, val


# -----------------------------------------------------------------------------
# Computation
# -----------------------------------------------------------------------------
def compute(paths, start, end):
    """
    Returns dict: year -> {"medians": [Decimal|None]*4, "counts": [int]*4,
                           "average": Decimal|None}
    """
    bins = {}  # year -> list of 4 lists
    file_of_year = {}
    for p in paths:
        n_used = 0
        for dt, val in read_scenes(p):
            y = dt.year
            if y < start or y > end:
                warn(f"{os.path.basename(p)}: scene {dt.date()} outside {start}-{end}, skipped")
                continue
            if y in file_of_year and file_of_year[y] != p:
                warn(f"year {y} appears in more than one file "
                     f"({os.path.basename(file_of_year[y])}, {os.path.basename(p)}); merging")
            file_of_year.setdefault(y, p)
            bins.setdefault(y, [[], [], [], []])[season_index(dt.month)].append(val)
            n_used += 1
        print(f"  read {n_used:4d} scenes from {os.path.basename(p)}")

    results = {}
    for y in sorted(bins):
        meds, counts = [], []
        for s, vals in enumerate(bins[y]):
            counts.append(len(vals))
            if vals:
                meds.append(median(vals))  # exact with Decimal
            else:
                meds.append(None)
                warn(f"{y}: no scenes in {SEASON_LABELS[s]}, cell left blank")
        avail = [m for m in meds if m is not None]
        avg = (sum(avail, Decimal(0)) / Decimal(len(avail))) if avail else None
        if 0 < len(avail) < 4:
            warn(f"{y}: annual average based on {len(avail)} season(s) only")
        for s, c in enumerate(counts):
            if c == 1:
                warn(f"{y}: {SEASON_LABELS[s]} contains a single scene; median = that value")
        results[y] = {"medians": meds, "counts": counts, "average": avg}
    return results


# -----------------------------------------------------------------------------
# Output
# -----------------------------------------------------------------------------
def write_csv(results, out_path):
    header = list(OUT_HEADER)
    if INCLUDE_SCENE_COUNTS:
        header += [f"n {s}" for s in SEASON_LABELS]
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for y in sorted(results):
            r = results[y]
            row = [y] + [fmt_dec(m) for m in r["medians"]] + [fmt_dec(r["average"])]
            if INCLUDE_SCENE_COUNTS:
                row += r["counts"]
            w.writerow(row)


def print_table(results):
    print()
    print(f"{'Year':<6}" + "".join(f"{s:>12}" for s in SEASON_LABELS) + f"{'Average':>12}")
    for y in sorted(results):
        r = results[y]
        cells = [fmt_dec(m) or "-" for m in r["medians"]] + [fmt_dec(r["average"]) or "-"]
        print(f"{y:<6}" + "".join(f"{c:>12}" for c in cells))
        print(f"{'  n':<6}" + "".join(f"{c:>12}" for c in r["counts"]))
    print()


def make_plot(results, lat, lon, start, end, out_path, show=False):
    try:
        import matplotlib
        if not show:
            matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        warn("matplotlib not installed; plot skipped (pip install matplotlib)")
        return

    nan = float("nan")
    years = sorted(results)
    med = {y: [float(m) if m is not None else nan for m in results[y]["medians"]] for y in years}
    avg = {y: float(results[y]["average"]) if results[y]["average"] is not None else nan for y in years}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2))
    cmap = plt.get_cmap("viridis")
    n = len(years)

    # (a) seasonal profile, one line per year
    x = list(range(4))
    for i, y in enumerate(years):
        color = cmap(i / (n - 1)) if n > 1 else cmap(0.0)
        ax1.plot(x, med[y], marker="o", lw=1.8, ms=5, color=color, label=str(y))
    ax1.set_xticks(x)
    ax1.set_xticklabels(SEASON_LABELS)
    ax1.set_xlabel("Season")
    ax1.set_ylabel("Median VIBEdex")
    ax1.set_title("(a) Seasonal median VIBEdex, one line per year")
    ax1.grid(True, alpha=0.3)
    ax1.legend(title="Year", fontsize=8, ncol=1 if n <= 10 else 2, loc="best")

    # (b) seasonal medians and annual average versus year
    season_colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"]
    markers = ["o", "s", "^", "D"]
    for s in range(4):
        ax2.plot(years, [med[y][s] for y in years], marker=markers[s], lw=1.4, ms=5,
                 color=season_colors[s], label=SEASON_LABELS[s])
    ax2.plot(years, [avg[y] for y in years], "k--", lw=2.4, marker="*", ms=10,
             label="Av. VBdx Medians")
    ax2.set_xticks(years)
    if n > 12:
        plt.setp(ax2.get_xticklabels(), rotation=45, ha="right")
    ax2.set_xlabel("Year")
    ax2.set_ylabel("Median VIBEdex")
    ax2.set_title("(b) Seasonal medians and annual average by year")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8, loc="best")

    ymax = max([v for y in years for v in med[y] if v == v] + [0.0])
    for ax in (ax1, ax2):
        ax.set_ylim(0, max(0.05, ymax * 1.15))

    fig.suptitle(f"VIBEdex seasonal medians  |  ROI lat {lat}, lon {lon}  |  {start}-{end}",
                 fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out_path, dpi=PLOT_DPI)
    print(f"Plot written : {out_path}")
    if show:
        plt.show()
    plt.close(fig)


# -----------------------------------------------------------------------------
# Command line / interactive input
# -----------------------------------------------------------------------------
def ask(prompt, default):
    ans = input(f"{prompt} [{default}]: ").strip()
    return ans if ans else default


def get_settings():
    ap = argparse.ArgumentParser(description="Seasonal VIBEdex medians per year.")
    ap.add_argument("--lat", default=LAT, help="ROI latitude (text, e.g. 19.190335)")
    ap.add_argument("--lon", default=LON, help="ROI longitude (text, e.g. -100.088829)")
    ap.add_argument("--start", type=int, default=START_YEAR, help="first year")
    ap.add_argument("--end", type=int, default=END_YEAR, help="last year")
    ap.add_argument("--dir", default=INPUT_DIR, help="folder with the yearly CSV files")
    ap.add_argument("--files", nargs="+", default=CSV_FILES,
                    help="explicit list of CSV files (names in --dir or full paths)")
    ap.add_argument("--outdir", default=OUTPUT_DIR, help="exact output folder (default: Desktop/VBdx-medians_<start>-<end>)")
    ap.add_argument("--no-plot", action="store_true", help="do not create the plot")
    ap.add_argument("--show", action="store_true", default=SHOW_PLOT, help="show the plot window")
    ap.add_argument("--interactive", action="store_true", help="prompt for all inputs")
    a = ap.parse_args()

    if a.interactive:
        a.lat = ask("ROI latitude", a.lat)
        a.lon = ask("ROI longitude", a.lon)
        a.start = int(ask("Start year", a.start))
        a.end = int(ask("End year", a.end))
        a.dir = ask("Folder with CSV files", a.dir)
        f = ask("CSV files, comma separated (blank = find automatically)", "")
        a.files = [s.strip() for s in f.split(",") if s.strip()] if f else []

    a.dir = os.path.expanduser(a.dir)
    # built here so that --start/--end and --interactive values are used
    if not a.outdir:
        a.outdir = os.path.join(OUTPUT_BASE, f"VBdx-medians_{a.start}-{a.end}")
    a.outdir = os.path.expanduser(a.outdir)
    if a.start > a.end:
        sys.exit(f"ERROR: start year {a.start} is after end year {a.end}")
    return a


def main():
    a = get_settings()
    lat, lon = str(a.lat).strip(), str(a.lon).strip()

    print(f"ROI          : lat {lat}, lon {lon}")
    print(f"Years        : {a.start}-{a.end}")
    print(f"Input folder : {a.dir}")
    print(f"Output folder: {a.outdir}")

    paths = resolve_files(a.dir, a.files, lat, lon, a.start, a.end)
    if not paths:
        sys.exit("ERROR: no input CSV files found - check folder, file names, lat/lon and years.")
    print(f"Files        : {len(paths)}")

    results = compute(paths, a.start, a.end)
    if not results:
        sys.exit("ERROR: no usable scenes found in the selected years.")

    os.makedirs(a.outdir, exist_ok=True)
    stem = f"VBdx-medians_lat{lat}_lon{lon}_{a.start}-{a.end}"
    out_csv = os.path.join(a.outdir, stem + ".csv")
    write_csv(results, out_csv)
    print_table(results)
    print(f"CSV written  : {out_csv}")

    missing = [y for y in range(a.start, a.end + 1) if y not in results]
    if missing:
        warn(f"no data for year(s): {missing}")

    if MAKE_PLOT and not a.no_plot:
        make_plot(results, lat, lon, a.start, a.end,
                  os.path.join(a.outdir, stem + ".png"), show=a.show)


if __name__ == "__main__":
    main()
