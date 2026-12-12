#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sun Dec  6 11:34:29 2026
@author: bruce-vdb, claude

---------------------------------------------
A_tmplt_SLIM+SHRINK_csv-png-tif_API-prompt_v1.0.py
---------------------------------------------
Shrink and slim files for API upload

API ERROR: Error code: 400 - 
{'type': 'error', 'error': {'type': 'invalid_request_error', 
'message': 'too many total text bytes: 58842253 > 32000000'}, 
'request_id': 'req_011ChkraUdG8p4wktCt677yr'}

This error means a single request is carrying about 58.8 MB of text, and the API caps the total at 32 MB. 
Even under the cap you'd hit a second wall: 32 MB of text is roughly 8 million tokens, far beyond 
any model's context window (hundreds of thousands to about a million tokens). 


====================
QUICK START
===================
1. Check file sizes

<<< bash
    ls -lh RL_WF01a_v2.2.py RL_WF01b_v2.3.py UMA_*
>>>

Example
--------
    $ ls -lh RL_WF01a_v2.2.py RL_WF01b_v2.3.py UMA_*
    
    -rw-rw-r-- 1 bruce-vdb bruce-vdb  64K Dec  5 19:09 RL_WF01a_v2.2.py
    -rw-rw-r-- 1 bruce-vdb bruce-vdb  77K Dec  5 19:17 RL_WF01b_v2.3.py
    -rw-rw-r-- 1 bruce-vdb bruce-vdb  774 Dec  5 19:11 UMA_grid_check.csv
    -rw-rw-r-- 1 bruce-vdb bruce-vdb 8.6M Dec  5 19:20 UMA_mesh_patches.csv
    -rw-rw-r-- 1 bruce-vdb bruce-vdb 208K Dec  5 19:20 UMA_mesh_patches_map.png
    -rw-rw-r-- 1 bruce-vdb bruce-vdb 195K Dec  5 19:20 UMA_mesh_patches.png
    -rw-rw-r-- 1 bruce-vdb bruce-vdb 1.8K Dec  5 19:20 UMA_mesh_patches_tags.txt
    -rw-rw-r-- 1 bruce-vdb bruce-vdb  44K Dec  5 19:11 UMA_mesh_patches.tif
    -rw-rw-r-- 1 bruce-vdb bruce-vdb 430K Dec  5 19:20 UMA_ndbi_map.png
    -rw-rw-r-- 1 bruce-vdb bruce-vdb  48M Dec  5 19:10 UMA_pixels.csv
    -rw-rw-r-- 1 bruce-vdb bruce-vdb 944K Dec  5 19:20 UMA_raoq_map.png

Problem files:
    8.6M UMA_mesh_patches.csv
    48M UMA_pixels.csv
    430K UMA_ndbi_map.png
    944K UMA_raoq_map.png

"""
# %%

#===========
# Slim CSVs
#==========


import pandas as pd, rasterio, numpy as np
from pathlib import Path
from PIL import Image


desktop = Path("/home/bruce-vdb/Desktop")

df = pd.read_csv(desktop / "UMA_mesh_patches.csv")
sample_out = desktop / "UMA_mesh_patches_sample.csv"
describe_out = desktop / "UMA_mesh_patches_describe.txt"

df.sample(50, random_state=0).to_csv(sample_out, index=False)

with open(describe_out, "w") as f:
    f.write(f"Shape: {df.shape}\n\n")
    f.write(df.describe(include="all").T.to_string())
    f.write("\n\nNull counts per column:\n")
    f.write(df.isna().sum().to_string())

print(f"Saved to {sample_out}")
print(f"Saved to {describe_out}")


# %%
#=================
# Slim TIFs
#===================
   
import numpy as np
import rasterio
from pathlib import Path

desktop = Path("/home/bruce-vdb/Desktop")
tif_path = desktop / "UMA_mesh_patches.tif"   # change if the .tif is elsewhere
out = desktop / "UMA_mesh_patches_tif_summary.txt"

with rasterio.open(tif_path) as src:
    a = src.read(1)
    profile = src.profile
    nodata = src.nodata

vals, counts = np.unique(a, return_counts=True)

with open(out, "w") as f:
    f.write(f"Profile:\n{profile}\n\n")
    f.write(f"Nodata value: {nodata}\n")
    f.write(f"Array shape: {a.shape}, total pixels: {a.size}\n")
    f.write(f"Unique values: {len(vals)}\n\n")
    f.write("First 30 unique values and pixel counts:\n")
    f.write(str(dict(zip(vals[:30].tolist(), counts[:30].tolist()))))
    f.write("\n\nTop 10 values by pixel count:\n")
    top = np.argsort(counts)[::-1][:10]
    f.write(str(dict(zip(vals[top].tolist(), counts[top].tolist()))))
    if nodata is not None:
        f.write(f"\n\nNodata share: {np.sum(a == nodata) / a.size:.2%}")
    elif np.issubdtype(a.dtype, np.floating):
        f.write(f"\n\nNaN share: {np.isnan(a).mean():.2%}")

print(f"Saved to {out}")



# %%

#========================
# Shrink PNGs
#==========================
  
    
from pathlib import Path
from PIL import Image

desktop = Path("/home/bruce-vdb/Desktop")
names = [
    "UMA_mesh_patches_map.png",
    "UMA_mesh_patches.png",
    "UMA_ndbi_map.png",
    "UMA_raoq_map.png",
]

for name in names:
    src = desktop / name                      # change if the PNGs are elsewhere
    if not src.exists():
        print(f"Skipped (not found): {src}")
        continue
    out = desktop / name.replace(".png", "_small.png")
    with Image.open(src) as im:
        im.thumbnail((1200, 1200))            # keeps aspect ratio, max 1200 px
        im.save(out, optimize=True)
    print(f"Saved to {out}")
    
    
    