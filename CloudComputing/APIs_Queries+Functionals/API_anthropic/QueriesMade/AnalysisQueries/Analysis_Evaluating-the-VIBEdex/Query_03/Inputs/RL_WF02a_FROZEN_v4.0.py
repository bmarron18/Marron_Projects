#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RL_WF02a_FROZEN_v4.0.py      (Authors: bruce-vdb, claude)

Runs RL_WF02a_v4.0.py with D_LIMITS_MODE = "frozen" for every year in YEARS. The code of
RL_WF02a_v4.0.py is executed as it is, so the baseline and frozen runs cannot differ.

BEFORE RUNNING
  1. Run RL_WF02a_v4.0.py for the baseline year.
  2. Paste the D_LIMITS entry it prints into vibe_shared_v4_0.py.
  3. ROI, radius and EXPORT_CRS are taken from RL_WF02a_v4.0.py (edit them there).
  4. Set YEARS below. The date review is interactive for each year unless
     CLEAR_THRESHOLD is set and AUTO_APPROVE = True.

OUTPUTS
  * the normal RL_WF02a output folder of every year
  * <DESKTOP_DIR>/sits_multi-year_lat<LAT>_lon<LON>/
        vibedex-annual_<years>_...csv       one row per year (vital signs, V, H, absolute)
        vibedex-all-dates_<years>_...csv    all per-date rows (for the trend scripts)
  * printed: alarm limits for H and an optional multi-year D_LIMITS entry
"""
# %%
import runpy
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.insert(0, str(HERE))

# =============================================================================
# CONFIGURATION
# =============================================================================
YEARS = list(range(2019, 2026))      # calendar years, 2019 .. 2025
REF_YEARS = None                     # "normal" years for the alarm limits and the multi-year
                                     # D_LIMITS entry; None = every year of this run
CLEAR_THRESHOLD = None               # None = ask for every year; or 0-1
AUTO_APPROVE = False                 # True + CLEAR_THRESHOLD = no prompts
WF02A_SCRIPT = HERE / "RL_WF02a_v4.0.py"

# %%
# =============================================================================
# RUN RL_WF02a FOR EVERY YEAR
# =============================================================================
annual, per_date, failed, last = [], [], {}, None
for year in YEARS:
    print(f"\n{'#' * 78}\n#  FROZEN RUN {year}\n{'#' * 78}")
    overrides = dict(D_LIMITS_MODE="frozen", START_DATE=f"{year}-01-01",
                     END_DATE=f"{year + 1}-01-01", SELECTED_DATES=None,
                     CLEAR_THRESHOLD=CLEAR_THRESHOLD, AUTO_APPROVE=AUTO_APPROVE)
    try:
        last = runpy.run_path(str(WF02A_SCRIPT), init_globals={"WF02A_OVERRIDES": overrides},
                              run_name="__main__")
    except SystemExit as exc:
        failed[year] = str(exc)
        print(f"!! {year}: {exc}")
        if "Stopped by user" in str(exc) or "D_LIMITS" in str(exc):
            break
        continue
    except Exception as exc:
        failed[year] = f"{type(exc).__name__}: {exc}"
        print(f"!! {year}: {failed[year]}  (other years continue)")
        continue
    annual.append(last["ANNUAL_ROW"])
    per_date.append(last["final_df"].assign(year=year))

if not annual:
    sys.exit(f"No year was completed: {failed}")

# %%
# =============================================================================
# MULTI-YEAR TABLES
# =============================================================================
from vibe_shared_v4_0 import derive_limits, limits_entry_text     # noqa: E402

ann = pd.DataFrame(annual)
span = f"{ann['year'].iloc[0]}-{ann['year'].iloc[-1]}"
out_dir = last["DESKTOP_DIR"] / f"sits_multi-year_{last['LATLON_TAG']}"
out_dir.mkdir(parents=True, exist_ok=True)
annual_csv = out_dir / f"vibedex-annual_{span}_{last['LATLON_TAG']}.csv"
dates_csv = out_dir / f"vibedex-all-dates_{span}_{last['LATLON_TAG']}.csv"
ann.to_csv(annual_csv, index=False)
pd.concat(per_date, ignore_index=True).to_csv(dates_csv, index=False)

print(f"\n{'=' * 78}\nMULTI-YEAR SUMMARY\n{'=' * 78}")
cols = ["year", "n_dates", "longest_gap_days", "E_yr", "coherence", "raoq", "peak_doy",
        "growing_weeks", "V", "H", "VIBEdex_abs", "ndvi_yr"]
print(ann[cols].to_string(index=False, float_format="{:.4f}".format))
print("Saved:", annual_csv)
print("Saved:", dates_csv)

ref = ann if REF_YEARS is None else ann[ann["year"].astype(str).isin(map(str, REF_YEARS))]
if len(ref) >= 3:
    med = float(ref["H"].median())
    mad = 1.4826 * float((ref["H"] - med).abs().median())
    print(f"\nNormal variation of H ({len(ref)} years): median {med:.1f}, robust SD {mad:.1f}\n"
          f"  suggested alarm limits (median +- 2 SD): {med - 2 * mad:.1f} to "
          f"{med + 2 * mad:.1f}")
    lim = derive_limits(ref["coherence"].to_numpy(float), ref["raoq"].to_numpy(float),
                        ref["E_yr"].to_numpy(float))
    print("\nOPTIONAL multi-year D_LIMITS entry (steadier than one baseline year). If you "
          "adopt it,\nreplace the entry in vibe_shared_v4_0.py and re-run ALL years; the "
          "GEE results are reused.\n"
          + limits_entry_text(last["D_KEY"], lim,
                              f"{datetime.now():%d %b %Y}, years {', '.join(ref['year'])}"))
else:
    print("\nAt least 3 reference years are needed for alarm limits.")
if failed:
    print(f"\nNOT completed: {failed}")
print("Done.")
