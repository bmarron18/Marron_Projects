#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sun Dec  6 11:34:29 2026
@author: bruce-vdb, claude

---------------------------------------------
A_tmplt_Histogram+FreqDistTable_csv-column_v1.0.py
---------------------------------------------
Build a histogram from data in  a .csv column



====================
QUICK START
===================
1. Place .csv on Desktop



"""
# %%

#===========
# Histogram + Frequency Distribution Table
#==========

   
import csv
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")  # no display needed, just save the PNG
import matplotlib.pyplot as plt

# ---------------- settings ----------------
desktop = Path("/home/bruce-vdb/Desktop")
input_csv = desktop / "UMA_S2_20220106_mesh_patches.csv"   # change if the .csv is elsewhere

COLUMN = "patch_id"     # column header name, OR a 0-based column number (e.g. 2)
BINS = None         # number of bins, or None to pick automatically (Sturges' rule)
HAS_HEADER = True   # False if the first row is data, not column names
# ------------------------------------------

# Read the chosen column
with open(input_csv, "r", newline="") as f:
    rows = list(csv.reader(f))

if HAS_HEADER:
    header, rows = rows[0], rows[1:]
else:
    header = [f"col{i}" for i in range(len(rows[0]))]

if isinstance(COLUMN, int):
    idx = COLUMN
else:
    if COLUMN not in header:
        raise SystemExit(f"Column '{COLUMN}' not found. Available columns: {header}")
    idx = header.index(COLUMN)
col_name = header[idx]

values, skipped = [], 0
for r in rows:
    try:
        values.append(float(r[idx]))
    except (ValueError, IndexError):
        skipped += 1   # blank or non-numeric cell

if not values:
    raise SystemExit(f"No numeric values found in column '{col_name}'.")

data = np.array(values)
n = len(data)
nbins = BINS or int(np.ceil(np.log2(n) + 1))   # Sturges' rule

counts, edges = np.histogram(data, bins=nbins)

# Output file names are based on the input file and column
safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(col_name))
out_txt = desktop / f"{input_csv.stem}_{safe}_freq_table.txt"
out_png = desktop / f"{input_csv.stem}_{safe}_histogram.png"

# Frequency distribution table (.txt)
with open(out_txt, "w") as f:
    f.write(f"Frequency distribution: {col_name}\n")
    f.write(f"Source: {input_csv.name}\n")
    f.write(f"N = {n}   (skipped blank/non-numeric: {skipped})\n")
    f.write(f"Min = {data.min():.4f}   Max = {data.max():.4f}   "
            f"Mean = {data.mean():.4f}   SD = {data.std(ddof=1) if n > 1 else 0:.4f}\n\n")
    f.write(f"{'Class interval':<28}{'Freq':>8}{'Rel. freq':>12}{'Cum. freq':>12}\n")
    f.write("-" * 60 + "\n")
    cum = 0
    for i, c in enumerate(counts):
        cum += c
        bracket = "]" if i == len(counts) - 1 else ")"   # last bin includes its upper edge
        label = f"[{edges[i]:.4f}, {edges[i+1]:.4f}{bracket}"
        f.write(f"{label:<28}{c:>8}{c/n:>12.3f}{cum:>12}\n")
    f.write("-" * 60 + "\n")
    f.write(f"{'Total':<28}{n:>8}{1.0:>12.3f}\n")

# Histogram (.png)
fig, ax = plt.subplots(figsize=(8, 5))
ax.hist(data, bins=edges, edgecolor="black", color="steelblue")
ax.set_xlabel(str(col_name))
ax.set_ylabel("Frequency")
ax.set_title(f"Histogram of {col_name} (N = {n})")
fig.tight_layout()
fig.savefig(out_png, dpi=200)
plt.close(fig)

print(f"Saved: {out_txt}")
print(f"Saved: {out_png}")


    
    
    