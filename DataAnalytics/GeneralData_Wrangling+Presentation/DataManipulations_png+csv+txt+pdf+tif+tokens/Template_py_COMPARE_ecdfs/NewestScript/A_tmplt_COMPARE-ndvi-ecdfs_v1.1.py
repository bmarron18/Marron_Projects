#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Created: 01 Dec 2026
Modified: v1.1 - Spyder/IPython USER SETTINGS block; all outputs written to an
          OUTPUTS folder (figure, summary .txt, metrics .csv, shift-function .csv,
          bootstrap .csv). CLI still works.

@author: bruce-vdb, claude


---------------------------------------------------------------------------
A_tmplt_COMPARE-ndvi-ecdfs_v1.1.py
----------------------------------------------------------------------------
Compare two NDVI (or any continuous) samples read from CSV columns.
See folder, "EXPLANATION_stat-metrics" interpretation of results


-------
OUTPUTS  (all written to the OUTPUTS folder)
-------
  - <prefix>_ecdf.png             ECDF overlay, KS gap marked, Wasserstein W in legend
  - <prefix>_summary.txt          full console summary + run settings
  - <prefix>_metrics.csv          one-row table of all metrics (easy to stack runs)
  - <prefix>_shift-function.csv   quantile shift function (B - A)
  - <prefix>_bootstrap-W.csv      bootstrap replicates of W (only if bootstrap run)

  - Optional paired analysis (PAIRED / --paired): pixel-wise differences, Spearman, Wilcoxon
  - Optional spatial block bootstrap CI for W (XY_COLS + BLOCK_SIZE)

-----------------
QUICK START
-----------------
A) SPYDER / IPython
   1. Edit the "USER SETTINGS" block below (file paths, OUTPUTS folder, column names).
   2. Press F5 (Run file).  Figure shows in the Plots pane; `results` dict
      appears in the Variable Explorer; files are written to OUTPUTS.

B) TERMINAL (command-line arguments override the USER SETTINGS entirely)

   Two columns in the same CSV:
    python A_tmplt_COMPARE-ndvi-ecdfs_v1.1.py data.csv --col-a ndvi_t1 --col-b ndvi_t2 \
        --outputs ~/Desktop/COMPARE__ecdfs

   Two files sharing the same column name:
    python A_tmplt_COMPARE-ndvi-ecdfs_v1.1.py roi_a.csv --file-b roi_b.csv --col-a ndvi \
        --label-a "ROI A" --label-b "ROI B" --outputs ~/Desktop/COMPARE__ecdfs

   Same pixels at two dates (paired) + spatial block bootstrap:
    python A_tmplt_COMPARE-ndvi-ecdfs_v1.1.py data.csv --col-a ndvi_t1 --col-b ndvi_t2 --paired \
        --xy-cols x y --block-size 300 --outputs ~/Desktop/COMPARE__ecdfs
"""
# %% Imports
import argparse
import sys
import warnings
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


# %% ==========================================================================
# USER SETTINGS  (used when the script is run in Spyder / IPython with no CLI args)
# =============================================================================
ndvi_A  = "/home/bruce-vdb/Desktop/Test/UMA_S2_20220106_ndvi.csv"
ndvi_B  = "/home/bruce-vdb/Desktop/Test/UMA_S2_20220106_pixels.csv"
OUTPUTS = "/home/bruce-vdb/Desktop/COMPARE__ecdfs"

COL_A   = "ndvi"      # column name in ndvi_A
COL_B   = None        # column name in ndvi_B  (None = same as COL_A)
LABEL_A = None        # legend label for A     (None = automatic)
LABEL_B = None        # legend label for B     (None = automatic)

PAIRED     = False    # True only if rows are the SAME pixels in A and B
XY_COLS    = None     # e.g. ("x", "y") - needed for the block bootstrap
BLOCK_SIZE = None     # e.g. 300 (coordinate units, e.g. metres)
N_BOOT     = 500
SEED       = 0

XLABEL     = "NDVI"
DPI        = 200
OUT_PREFIX = None     # None = built from file / column names
SHOW_PLOT  = True     # show figure in Spyder's Plots pane
# =============================================================================


# %% Helpers
class CompareError(Exception):
    """Input / configuration problem (raised instead of sys.exit, Spyder-friendly)."""


class Report:
    """Print to console AND keep a copy for the summary .txt file."""

    def __init__(self):
        self.lines = []

    def __call__(self, msg=""):
        print(msg)
        self.lines.append(str(msg))

    def save(self, path):
        Path(path).write_text("\n".join(self.lines) + "\n", encoding="utf-8")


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


def load_csv(path, col):
    path = Path(path)
    if not path.is_file():
        raise CompareError(f"File not found: {path}")
    df = pd.read_csv(path)
    if col not in df.columns:
        raise CompareError(f"Column '{col}' not found in {path}.\n"
                           f"Available columns: {list(df.columns)}")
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
        inv = inv.ravel()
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


# %% Core analysis
def run_comparison(file_a, col_a, file_b=None, col_b=None,
                   label_a=None, label_b=None, paired=False,
                   xy_cols=None, block_size=None, n_boot=500, seed=0,
                   xlabel="NDVI", outputs=".", out_prefix=None,
                   dpi=200, show_plot=False):
    """Run the full comparison. Returns a dict of results; writes files to `outputs`."""
    rep = Report()

    # ---- Paths, columns, labels ----
    file_a = Path(file_a).expanduser()
    file_b = Path(file_b).expanduser() if file_b else file_a
    col_b = col_b or col_a
    same_file = file_a.resolve() == file_b.resolve()
    if same_file and col_b == col_a:
        raise CompareError("A and B point to the same column; set COL_B / --col-b "
                           "or a different file B.")

    if same_file:
        label_a = label_a or col_a
        label_b = label_b or col_b
        prefix = out_prefix or f"{file_a.stem}__{col_a}__vs__{col_b}"
    else:
        label_a = label_a or (file_a.stem if col_a == col_b else f"{col_a} ({file_a.stem})")
        label_b = label_b or (file_b.stem if col_a == col_b else f"{col_b} ({file_b.stem})")
        prefix = out_prefix or f"{file_a.stem}__vs__{file_b.stem}"

    out_dir = Path(outputs).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    f_png = out_dir / f"{prefix}_ecdf.png"
    f_txt = out_dir / f"{prefix}_summary.txt"
    f_metrics = out_dir / f"{prefix}_metrics.csv"
    f_shift = out_dir / f"{prefix}_shift-function.csv"
    f_boot = out_dir / f"{prefix}_bootstrap-W.csv"

    # ---- Load ----
    df_a = load_csv(file_a, col_a)
    df_b = df_a if same_file else load_csv(file_b, col_b)
    if col_b not in df_b.columns:
        raise CompareError(f"Column '{col_b}' not found in {file_b}.\n"
                           f"Available columns: {list(df_b.columns)}")

    a_all = pd.to_numeric(df_a[col_a], errors="coerce").to_numpy(float)
    b_all = pd.to_numeric(df_b[col_b], errors="coerce").to_numpy(float)

    # Paired mode: keep only rows valid in both (rows must align)
    if paired:
        if a_all.size != b_all.size:
            raise CompareError(f"PAIRED needs equal row counts (rows = same pixels); "
                               f"got {a_all.size} vs {b_all.size}.")
        ok = np.isfinite(a_all) & np.isfinite(b_all)
        a_pair, b_pair = a_all[ok], b_all[ok]

    a = a_all[np.isfinite(a_all)]
    b = b_all[np.isfinite(b_all)]
    if a.size < 2 or b.size < 2:
        raise CompareError("Not enough finite values in one of the samples.")

    # ---- Header ----
    rep("=" * 70)
    rep(f"ECDF comparison   run: {datetime.now():%Y-%m-%d %H:%M:%S}")
    rep(f"  A: {file_a}  [col '{col_a}']")
    rep(f"  B: {file_b}  [col '{col_b}']")
    rep(f"  paired = {paired}, xy_cols = {xy_cols}, block_size = {block_size}, "
        f"n_boot = {n_boot}, seed = {seed}")
    rep(f"  outputs -> {out_dir}")
    rep("=" * 70)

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
    qa, qb = np.quantile(a, q), np.quantile(b, q)
    shift = qb - qa

    rep(f"\nSample A  '{label_a}': n = {a.size}, mean = {a.mean():.4f}, "
        f"median = {np.median(a):.4f}, sd = {a.std(ddof=1):.4f}")
    rep(f"Sample B  '{label_b}': n = {b.size}, mean = {b.mean():.4f}, "
        f"median = {np.median(b):.4f}, sd = {b.std(ddof=1):.4f}")
    rep(f"\nKS D            = {D:.4f}   (at x = {x_star:.4f}; "
        f"F_A = {Fa:.3f}, F_B = {Fb:.3f})")
    rep(f"KS p-value      = {ks_p:.3g}   (overconfident if pixels are spatially autocorrelated)")
    rep(f"Wasserstein W   = {W:.4f}   (same units as the variable)")
    rep(f"Anderson-Darling k-sample statistic = {ad_stat:.3f}")
    rep("\nShift function (B - A quantiles):")
    for qi, si in zip(q, shift):
        rep(f"  q = {qi:.2f}   {si:+.4f}")

    metrics = {
        "file_a": str(file_a), "col_a": col_a, "label_a": label_a,
        "file_b": str(file_b), "col_b": col_b, "label_b": label_b,
        "n_a": a.size, "mean_a": a.mean(), "median_a": np.median(a), "sd_a": a.std(ddof=1),
        "n_b": b.size, "mean_b": b.mean(), "median_b": np.median(b), "sd_b": b.std(ddof=1),
        "ks_D": D, "ks_x": x_star, "ks_Fa": Fa, "ks_Fb": Fb, "ks_p": ks_p,
        "wasserstein_W": W, "anderson_darling": ad_stat,
    }

    pd.DataFrame({"quantile": q, "q_A": qa, "q_B": qb, "shift_B_minus_A": shift}
                 ).to_csv(f_shift, index=False)

    # ---- Paired statistics ----
    if paired:
        d = b_pair - a_pair
        rho = stats.spearmanr(a_pair, b_pair)[0]
        wil_p = stats.wilcoxon(d).pvalue if np.any(d != 0) else np.nan
        dq = np.quantile(d, [.05, .25, .5, .75, .95])
        rep(f"\nPaired analysis on {a_pair.size} pixels valid in both:")
        rep(f"  mean diff (B - A) = {d.mean():+.4f}, median = {np.median(d):+.4f}, "
            f"sd = {d.std(ddof=1):.4f}")
        rep(f"  diff quantiles 5/25/50/75/95 = {np.round(dq, 4)}")
        rep(f"  Spearman rho (A vs B) = {rho:.3f}")
        if np.isfinite(wil_p):
            rep(f"  Wilcoxon signed-rank p = {wil_p:.3g}")
        metrics.update({
            "n_paired": a_pair.size, "diff_mean": d.mean(), "diff_median": np.median(d),
            "diff_sd": d.std(ddof=1), "diff_q05": dq[0], "diff_q25": dq[1],
            "diff_q75": dq[3], "diff_q95": dq[4], "spearman_rho": rho,
            "wilcoxon_p": wil_p,
        })

    # ---- Optional block bootstrap CI for W ----
    if xy_cols and block_size:
        xc, yc = xy_cols
        for df, name in ((df_a, file_a), (df_b, file_b)):
            for c in (xc, yc):
                if c not in df.columns:
                    raise CompareError(f"Coordinate column '{c}' not found in {name}.")

        def clean(df, col):
            v = pd.to_numeric(df[col], errors="coerce").to_numpy(float)
            x = pd.to_numeric(df[xc], errors="coerce").to_numpy(float)
            y = pd.to_numeric(df[yc], errors="coerce").to_numpy(float)
            m = np.isfinite(v) & np.isfinite(x) & np.isfinite(y)
            return v[m], x[m], y[m]

        va, xa, ya = clean(df_a, col_a)
        vb, xb, yb = clean(df_b, col_b)
        wb, na_blk, nb_blk = block_bootstrap_w(va, xa, ya, vb, xb, yb,
                                               block_size, n_boot, seed)
        lo, hi = np.percentile(wb, [2.5, 97.5])
        rep(f"\nBlock bootstrap of W ({n_boot} reps, block = {block_size:g}; "
            f"{na_blk} / {nb_blk} blocks in A / B):")
        rep(f"  W = {W:.4f}, 95% CI [{lo:.4f}, {hi:.4f}]")
        rep("  Note: this resamples A and B independently. For paired data the CI is "
            "conservative; a paired block bootstrap (same blocks for both dates) is tighter.")
        pd.DataFrame({"W_boot": wb}).to_csv(f_boot, index=False)
        metrics.update({"boot_n": n_boot, "boot_block": block_size,
                        "boot_blocks_a": na_blk, "boot_blocks_b": nb_blk,
                        "W_ci_lo": lo, "W_ci_hi": hi})
    elif xy_cols or block_size:
        rep("\nSkipping bootstrap: give both XY_COLS and BLOCK_SIZE.")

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

    ax.set(xlabel=xlabel, ylabel="F(x)", ylim=(-0.02, 1.02),
           title="ECDF comparison")
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    fig.savefig(f_png, dpi=dpi)

    # ---- Write files ----
    pd.DataFrame([metrics]).to_csv(f_metrics, index=False)
    rep("\nFiles written:")
    rep(f"  {f_png}")
    rep(f"  {f_txt}")
    rep(f"  {f_metrics}")
    rep(f"  {f_shift}")
    if xy_cols and block_size:
        rep(f"  {f_boot}")
    rep.save(f_txt)

    if show_plot:
        plt.show()
    else:
        plt.close(fig)

    return {"metrics": metrics,
            "shift": pd.read_csv(f_shift),
            "a": a, "b": b,
            "out_dir": out_dir}


# %% Command-line entry point
def main_cli():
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
    p.add_argument("--outputs", default=".",
                   help="output folder (created if missing)")
    p.add_argument("--prefix", default=None, help="prefix for output file names")
    p.add_argument("--dpi", type=int, default=200)
    p.add_argument("--show", action="store_true", help="also display the figure")
    args = p.parse_args()

    try:
        run_comparison(args.file_a, args.col_a, file_b=args.file_b, col_b=args.col_b,
                       label_a=args.label_a, label_b=args.label_b, paired=args.paired,
                       xy_cols=args.xy_cols, block_size=args.block_size,
                       n_boot=args.n_boot, seed=args.seed, xlabel=args.xlabel,
                       outputs=args.outputs, out_prefix=args.prefix,
                       dpi=args.dpi, show_plot=args.show)
    except CompareError as e:
        sys.exit(f"ERROR: {e}")


# %% Run
if __name__ == "__main__":
    if len(sys.argv) > 1:          # terminal with arguments
        main_cli()
    else:                          # Spyder / IPython: use USER SETTINGS
        try:
            results = run_comparison(
                ndvi_A, COL_A, file_b=ndvi_B, col_b=COL_B,
                label_a=LABEL_A, label_b=LABEL_B, paired=PAIRED,
                xy_cols=XY_COLS, block_size=BLOCK_SIZE, n_boot=N_BOOT, seed=SEED,
                xlabel=XLABEL, outputs=OUTPUTS, out_prefix=OUT_PREFIX,
                dpi=DPI, show_plot=SHOW_PLOT)
        except CompareError as e:
            print(f"\nERROR: {e}")