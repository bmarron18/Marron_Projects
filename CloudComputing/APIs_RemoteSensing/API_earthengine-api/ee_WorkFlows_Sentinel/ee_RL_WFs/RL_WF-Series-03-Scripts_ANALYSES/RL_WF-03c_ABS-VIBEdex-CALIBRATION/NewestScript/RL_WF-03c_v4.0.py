#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Authors: bruce-vdb, claude
Date: 30 Dec 2026

--------------------
RL_WF-03c_v4.0.py      
--------------------
Calibrates the ABSOLUTE VIBEdex against highly productive and biodiverse reference sites.


RL_WF-02a_v4.0.py is run for every site (dates selected automatically). Then
    Rao's Q upper limit = P90 of the annual Rao's Q of the sites
    ref                 = P90 of E_yr * d_abs of the sites      -> VIBEdex_abs = 100
The printed ABS_SCALE replaces the provisional one in the shared module, RL_WF-00b_v4_0.py.
Run it once, and again after any change of the index settings.

The coordinates are approximate: check each ROI on a map before use (closed natural
vegetation, no clearings, little open water). The UTM zone is computed automatically.
"""
# %%
import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.insert(0, str(HERE))
from vibe_shared_v4_0 import SETTINGS_TAG, d_continuous, utm_epsg     # noqa: E402

# =============================================================================
# CONFIGURATION
# =============================================================================
SITES = [   # (name, longitude, latitude)
    ("Tiputini, Ecuador", -76.15, -0.64),
    ("Cocha Cashu / Manu, Peru", -71.41, -11.89),
    ("La Selva, Costa Rica", -84.01, 10.42),
    ("Barro Colorado, Panama", -79.85, 9.15),
    ("Korup, Cameroon", 8.85, 5.07),
    ("Danum Valley, Borneo", 117.80, 4.96),
    ("Daintree, Australia", 145.40, -16.17),
]
YEAR = 2022
CLEAR_THRESHOLD = 0.50       # lower than usual: these sites are cloudy
REF_PCT = 90                 # percentile of the reference sites that defines 100
MIN_SITES = 4
WF02A_SCRIPT = HERE / "RL_WF-02a_v4.0.py"

# %%
rows, failed, last = [], {}, None
for name, lon, lat in SITES:
    print(f"\n{'#' * 78}\n#  REFERENCE SITE: {name}\n{'#' * 78}")
    overrides = dict(ROI_LON_LAT=[lon, lat], EXPORT_CRS=f"EPSG:{utm_epsg(lon, lat)}",
                     START_DATE=f"{YEAR}-01-01", END_DATE=f"{YEAR + 1}-01-01",
                     D_LIMITS_MODE="derive", SELECTED_DATES=None, AUTO_APPROVE=True,
                     CLEAR_THRESHOLD=CLEAR_THRESHOLD, PLOT_SERIES=[],
                     FOLDER_PREFIX="abs-calibration")
    try:
        last = runpy.run_path(str(WF02A_SCRIPT), init_globals={"WF02A_OVERRIDES": overrides},
                              run_name="__main__")
        rows.append(dict(site=name, **last["ANNUAL_ROW"]))
    except (SystemExit, Exception) as exc:
        failed[name] = str(exc)
        print(f"!! {name}: {exc}  (other sites continue)")

# %%
if len(rows) < MIN_SITES:
    sys.exit(f"Only {len(rows)} site(s) completed; {MIN_SITES} are needed. Failed: {failed}")
df = pd.DataFrame(rows)
coh_lim = (0.0, 1.0)
raoq_lim = (0.0, float(np.percentile(df["raoq"], REF_PCT)))
if raoq_lim[1] <= 0:
    sys.exit("Rao's Q is 0 at every site: check the reference sites.")
df["V_abs_raw"] = [e * d_continuous(c, q, coh_lim, raoq_lim)[0]
                   for e, c, q in zip(df["E_yr"], df["coherence"], df["raoq"])]
ref = float(np.percentile(df["V_abs_raw"], REF_PCT))
df["VIBEdex_abs"] = 100 * df["V_abs_raw"] / ref

csv = last["DESKTOP_DIR"] / f"abs-calibration_{YEAR}_{SETTINGS_TAG}.csv"
df.to_csv(csv, index=False)
print(f"\n{'=' * 78}\nABSOLUTE CALIBRATION ({len(df)} sites, {YEAR})\n{'=' * 78}")
print(df[["site", "n_dates", "longest_gap_days", "E_yr", "coherence", "raoq", "V_abs_raw",
          "VIBEdex_abs"]].to_string(index=False, float_format="{:.4f}".format))
print("Saved:", csv)
print("\nCheck the table: low coherence or a long gap in closed forest means cloud or haze, "
      "not ecology.\nRemove such sites and run again. Then replace ABS_SCALE in the shared module"
      "RL_WF-00b_v4_0.py with:\n")
print(f"ABS_SCALE = dict(coh={coh_lim}, raoq={raoq_lim}, ref={ref!r},\n"
      f"                 status=\"calibrated-{YEAR}-n{len(df)}\", tag=\"{SETTINGS_TAG}\")")
if failed:
    print(f"\nNOT completed: {failed}")
