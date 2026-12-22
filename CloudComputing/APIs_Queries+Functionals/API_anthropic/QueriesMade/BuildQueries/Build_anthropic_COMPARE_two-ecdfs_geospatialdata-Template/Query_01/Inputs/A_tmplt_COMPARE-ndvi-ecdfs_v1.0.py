#!/usr/bin/env python3
"""
Created: 01 Dec 2026
Modified: 

@author: bruce-vdb, claude


---------------------------------------------------------------------------
A_tmplt_COMPARE-ndvi-ecdfs_v1.0.py
----------------------------------------------------------------------------
Compare two NDVI (or any continuous) samples read from CSV columns.
See folder, "EXPLANATION_stat-metrics" interpretation of results


-------
OUTPUTS
-------
  - ECDF overlay with the KS statistic marked (location of the largest gap)
    and the Wasserstein distance shown in the legend
  - Console summary: KS D, Wasserstein W, quantile shift function, Anderson-Darling
  
  - Optional paired analysis (--paired): pixel-wise differences, Spearman, Wilcoxon
  - Optional spatial block bootstrap CI for W (--xy-cols X Y --block-size B)

-----------------
QUICK START
-----------------
1. Place a copy of the script in the folder containing the .csv file(s)


2. IFF the data are in two columns in the same CSV, run:
    
    python A_tmplt_COMPARE-ndvi-ecdfs_v1.0.py data.csv --col-a ndvi_t1 --col-b ndvi_t2

3. IFF the data are in two files AND share same column name, run:
    
    python A_tmplt_COMPARE-ndvi-ecdfs_v1.0.py roi_a.csv --file-b roi_b.csv --col-a ndvi \
    --label-a "ROI A" --label-b "ROI B"


  Example:

<<< IPython in Spyder
    ndvi_A = "/home/bruce-vdb/Desktop/Test/UMA_S2_20220106_ndvi.csv"
    ndvi_B = "/home/bruce-vdb/Desktop/Test/UMA_S2_20220106_pixels.csv"
    OUTPUTS = "/home/bruce-vdb/Desktop/COMPARE__ecdfs
>>>
    
    
    

4. IFF the data have the exact same pixels but at two separate dates (paired), can use a block bootstrap CI,
and obtain pixel-wise differences (Spearman, Wilcoxon) run:

    python A_tmplt_COMPARE-ndvi-ecdfs_v1.0.py data.csv --col-a ndvi_t1 --col-b ndvi_t2 --paired \
    --xy-cols x y --block-size 300

"""
# %%


import argparse
import sys
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


# ----------------------------------------------------------------------------
# Core functions
# ----------------------------------------------------------------------------
def ecdf_xy(x):
    """Sorted values and ECDF heights, padded so the curve starts at 0."""
    x = np.sort(np.asarray(x, dtype=float))
    y = np.arange(1, x.size + 1) / x.size
    return np.r_[x[0], x], np.r_[0.0, y]


def ks_details(a, b):
    """Two-sample KS statistic D, the x where it occurs, and both ECDF values there.

    Evaluates both ECDFs on the pooled sample with searchsorted(side='right'),
    which handles ties correctly.
    """
    a_s, b_s = np.sort(a), np.sort(b)
    pooled = np.unique(np.concatenate([a_s, b_s]))
    fa = np.searchsorted(a_s, pooled, side="right") / a_s.size
    fb = np.searchsorted(b_s, pooled, side="right") / b_s.size
    i = int(np.argmax(np.abs(fa - fb)))
    return float(np.abs(fa[i] - fb[i])), float(pooled[i]), float(fa[i]), float(fb[i])


def load_column(path, col):
    df = pd.read_csv(path)
    if col not in df.columns:
        sys.exit(f"Column '{col}' not found in {path}. Available: {list(df.columns)}")
    return df


def block_bootstrap_w(vals, xs, ys, vals2, xs2, ys2, block, n_boot, seed):
    """Spatial block bootstrap of the Wasserstein distance (independent samples).

    Each sample is tiled into square blocks of side `block` (in coordinate
    units); blocks are resampled with replacement within each sample.
    """
    rng = np.random.default_rng(seed)

    def make_blocks(v, x, y):
        bx = np.floor((x - x.min()) / block).astype(np.int64)
        by = np.floor((y - y.min()) / block).astype(np.int64)
        key = bx * (by.max() + 1) + by
        _, inv = np.unique(key, return_inverse=True)
        order = np.argsort(inv, kind="stable")
        counts = np.bincount(inv)
        return np.split(v[order], np.cumsum(counts)[:-1])

    blocks_a = make_blocks(vals, xs, ys)
    blocks_b = make_blocks(vals2, xs2, ys2)
    w = np.empty(n_boot)
    for k in range(n_boot):
        ia = rng.integers(0, len(blocks_a), len(blocks_a))
        ib = rng.integers(0, len(blocks_b), len(blocks_b))
        sa = np.concatenate([blocks_a[i] for i in ia])
        sb = np.concatenate([blocks_b[i] for i in ib])
        w[k] = stats.wasserstein_distance(sa, sb)
    return w, len(blocks_a), len(blocks_b)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file_a", help="CSV file for sample A")
    p.add_argument("--col-a", required=True, help="column name for sample A")
    p.add_argument("--file-b", default=None,
                   help="CSV file for sample B (default: same file as A)")
    p.add_argument("--col-b", default=None,
                   help="column name for sample B (default: same as --col-a)")
    p.add_argument("--label-a", default=None)
    p.add_argument("--label-b", default=None)
    p.add_argument("--paired", action="store_true",
                   help="rows are the same pixels in A and B; add paired statistics")
    p.add_argument("--xy-cols", nargs=2, metavar=("X", "Y"), default=None,
                   help="coordinate columns (needed for block bootstrap)")
    p.add_argument("--block-size", type=float, default=None,
                   help="block side length in coordinate units (e.g. metres)")
    p.add_argument("--n-boot", type=int, default=500)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--xlabel", default="NDVI")
    p.add_argument("--out", default="ecdf_comparison.png")
    p.add_argument("--dpi", type=int, default=200)
    args = p.parse_args()

    file_b = args.file_b or args.file_a
    col_b = args.col_b or args.col_a
    if file_b == args.file_a and col_b == args.col_a:
        sys.exit("A and B point to the same column; give --col-b or --file-b.")
    label_a = args.label_a or args.col_a
    label_b = args.label_b or (col_b if file_b == args.file_a else f"{col_b} ({file_b})")

    df_a = load_column(args.file_a, args.col_a)
    df_b = df_a if file_b == args.file_a else load_column(file_b, col_b)
    if col_b not in df_b.columns:
        sys.exit(f"Column '{col_b}' not found in {file_b}. Available: {list(df_b.columns)}")

    a_all = pd.to_numeric(df_a[args.col_a], errors="coerce").to_numpy(float)
    b_all = pd.to_numeric(df_b[col_b], errors="coerce").to_numpy(float)

    # Paired mode: keep only rows valid in both (rows must align)
    if args.paired:
        if a_all.size != b_all.size:
            sys.exit("--paired needs equal row counts (rows = same pixels).")
        ok = np.isfinite(a_all) & np.isfinite(b_all)
        a_pair, b_pair = a_all[ok], b_all[ok]

    a = a_all[np.isfinite(a_all)]
    b = b_all[np.isfinite(b_all)]
    if a.size < 2 or b.size < 2:
        sys.exit("Not enough finite values in one of the samples.")

    # ---- Statistics ----
    D, x_star, Fa, Fb = ks_details(a, b)
    ks_p = stats.ks_2samp(a, b).pvalue
    W = stats.wasserstein_distance(a, b)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # SciPy version-dependent AD warnings
            ad_stat = stats.anderson_ksamp([a, b]).statistic
    except Exception:
        ad_stat = np.nan

    q = np.linspace(0.05, 0.95, 19)
    shift = np.quantile(b, q) - np.quantile(a, q)

    print(f"\nSample A  '{label_a}': n = {a.size}, mean = {a.mean():.4f}, "
          f"median = {np.median(a):.4f}, sd = {a.std(ddof=1):.4f}")
    print(f"Sample B  '{label_b}': n = {b.size}, mean = {b.mean():.4f}, "
          f"median = {np.median(b):.4f}, sd = {b.std(ddof=1):.4f}")
    print(f"\nKS D            = {D:.4f}   (at x = {x_star:.4f}; "
          f"F_A = {Fa:.3f}, F_B = {Fb:.3f})")
    print(f"KS p-value      = {ks_p:.3g}   (overconfident if pixels are spatially autocorrelated)")
    print(f"Wasserstein W   = {W:.4f}   (same units as the variable)")
    print(f"Anderson-Darling k-sample statistic = {ad_stat:.3f}")
    print("\nShift function (B - A quantiles):")
    for qi, si in zip(q, shift):
        print(f"  q = {qi:.2f}   {si:+.4f}")

    # ---- Paired statistics ----
    if args.paired:
        d = b_pair - a_pair
        rho = stats.spearmanr(a_pair, b_pair).statistic
        print(f"\nPaired analysis on {a_pair.size} pixels valid in both:")
        print(f"  mean diff (B - A) = {d.mean():+.4f}, median = {np.median(d):+.4f}, "
              f"sd = {d.std(ddof=1):.4f}")
        print(f"  diff quantiles 5/25/50/75/95 = "
              f"{np.round(np.quantile(d, [.05, .25, .5, .75, .95]), 4)}")
        print(f"  Spearman rho (A vs B) = {rho:.3f}")
        if np.any(d != 0):
            print(f"  Wilcoxon signed-rank p = {stats.wilcoxon(d).pvalue:.3g}")

    # ---- Optional block bootstrap CI for W ----
    if args.xy_cols and args.block_size:
        xc, yc = args.xy_cols
        for df, name in ((df_a, args.file_a), (df_b, file_b)):
            for c in (xc, yc):
                if c not in df.columns:
                    sys.exit(f"Coordinate column '{c}' not found in {name}.")

        def clean(df, col):
            v = pd.to_numeric(df[col], errors="coerce").to_numpy(float)
            x = pd.to_numeric(df[xc], errors="coerce").to_numpy(float)
            y = pd.to_numeric(df[yc], errors="coerce").to_numpy(float)
            m = np.isfinite(v) & np.isfinite(x) & np.isfinite(y)
            return v[m], x[m], y[m]

        va, xa, ya = clean(df_a, args.col_a)
        vb, xb, yb = clean(df_b, col_b)
        wb, na_blk, nb_blk = block_bootstrap_w(va, xa, ya, vb, xb, yb,
                                               args.block_size, args.n_boot, args.seed)
        lo, hi = np.percentile(wb, [2.5, 97.5])
        print(f"\nBlock bootstrap of W ({args.n_boot} reps, block = {args.block_size:g}; "
              f"{na_blk} / {nb_blk} blocks in A / B):")
        print(f"  W = {W:.4f}, 95% CI [{lo:.4f}, {hi:.4f}]")
        print("  Note: this resamples A and B independently. For paired data the CI is "
              "conservative; a paired block bootstrap (same blocks for both dates) is tighter.")
    elif args.xy_cols or args.block_size:
        print("\nSkipping bootstrap: give both --xy-cols and --block-size.")

    # ---- Plot ----
    fig, ax = plt.subplots(figsize=(7, 4.8))
    xa_, ya_ = ecdf_xy(a)
    xb_, yb_ = ecdf_xy(b)
    ax.step(xa_, ya_, where="post", lw=1.8, label=f"{label_a} (n={a.size})")
    ax.step(xb_, yb_, where="post", lw=1.8, label=f"{label_b} (n={b.size})")

    ax.vlines(x_star, min(Fa, Fb), max(Fa, Fb), color="k", ls="--", lw=1.4,
              label=f"KS D = {D:.3f} at x = {x_star:.3f}")
    ax.plot([x_star, x_star], [Fa, Fb], "ko", ms=4)
    ax.plot([], [], " ", label=f"Wasserstein W = {W:.4f}")  # legend-only entry

    ax.set(xlabel=args.xlabel, ylabel="F(x)", ylim=(-0.02, 1.02),
           title="ECDF comparison")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    fig.savefig(args.out, dpi=args.dpi)
    print(f"\nFigure saved to {args.out}")


if __name__ == "__main__":
    main()
