#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sun Dec  6 11:34:29 2026
@author: bruce-vdb, claude

---------------------------------------------
A_tmplt_Transpose-csv-columns-rows_v1.0.py
---------------------------------------------
Transpose rows to columns in a .csv



====================
QUICK START
===================
1. Place .csv on Desktop



"""
# %%

#===========
# Transpose CSVs
#==========

   
import csv
from pathlib import Path

desktop = Path("/home/bruce-vdb/Desktop")
input_csv = desktop / "UMA_S2_20220106_VIBE-Index_components.csv"   # change if the .csv is elswhere
out = desktop / "transpose.csv"



with open(input_csv, 'r', newline='') as infile, open(out, 'w', newline='') as outfile:
    reader = csv.reader(infile)
    writer = csv.writer(outfile)
    # zip(*reader) transposes rows into columns
    writer.writerows(zip(*reader))

    
    
    