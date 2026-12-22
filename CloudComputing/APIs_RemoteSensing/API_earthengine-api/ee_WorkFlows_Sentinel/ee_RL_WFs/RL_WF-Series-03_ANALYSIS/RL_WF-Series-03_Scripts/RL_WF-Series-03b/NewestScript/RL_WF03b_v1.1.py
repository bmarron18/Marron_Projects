#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 21 Dec 2026
Revised : 21 Dec 2026 (v1.1: outputs go to a year-labelled folder on Desktop)
Authors : bruce-vdb, claude-sonnet-5-6

-------------------------------------------------
RL_WF03b_v1.1.py
-------------------------------------------------

Trend analysis of the seasonal VIBEdex medians written by RL_WF03a.

  1) Seasonal Kendall test (Hirsch, Slack & Smith 1982): each season is
     compared only with the same season of other years; S is summed.
  2) Seasonal Sen slope (VIBEdex units per year): median of all within-season
     pairwise slopes.
  3) Permutation p-value: WHOLE years are shuffled, so the four seasons of a
     year stay together. All n! orderings are enumerated (7 years -> 5040);
     Monte Carlo is used only above MAX_EXACT.

Input  : VBdx-medians_*.csv  (Year, four seasonal medians, annual average)
Output : <input name>_trend-summary.csv
         <input name>_trend.png
         in <Desktop>/Kendal+permutation-p_VBdx-medians_<START>-<END>/
         (created if needed) unless --outdir is given

Usage
-----
  python3 RL_WF03b_v1.1.py                      # uses INPUT_CSV below
  python3 RL_WF03b_v1.1.py path/to/file.csv [--outdir DIR] [--no-plot]

Requirements: Python 3.8+, matplotlib (only for the plot).
"""

import argparse
import csv
import itertools
import math
import os
import random
import sys
from statistics import NormalDist, median

# =============================================================================
# USER CONFIGURATION
# =============================================================================
INPUT_CSV = ("/home/bruce-vdb/Desktop/VBdx-medians_lat19.190335_lon-100.088829_2019-2025.csv")
OUTPUT_BASE = "/home/bruce-vdb/Desktop"
OUTPUT_FOLDER = "Kendal+permutation-p_VBdx-medians_{start}-{end}"
ALPHA = 0.05             # significance level; CI level is 1 - ALPHA
MAX_EXACT = 3_628_800    # 10!  -> enumerate every ordering up to 10 years
N_MONTE_CARLO = 100_000  # random orderings if n! > MAX_EXACT
SEED = 12345
PLOT_DPI = 200
# =============================================================================

SEASONS = ["Jan-Mar", "Apr-Jun", "Jul-Sept", "Oct-Dec"]


def read_table(path):
    """Return (years, rows); rows[i][s] is a float or None."""
    table = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = [h.strip() for h in next(reader)]
        try:
            y_col = header.index("Year")
            cols = [header.index(f"{s} (VBdx med)") for s in SEASONS]
        except ValueError as exc:
            sys.exit(f"ERROR: unexpected header in {path}: {exc}")
        for row in reader:
            if not row or not row[y_col].strip():
                continue
            year = int(row[y_col])
            if year in table:
                sys.exit(f"ERROR: year {year} appears twice")
            vals = []
            for c in cols:
                text = row[c].strip()
                v = float(text) if text else None
                if v is not None and not math.isfinite(v):
                    v = None
                vals.append(v)
            table[year] = vals
    years = sorted(table)
    return years, [table[y] for y in years]


def sign(x):
    return (x > 0) - (x < 0)


def kendall_s(values):
    """Mann-Kendall S for a time-ordered list (None = missing)."""
    v = [x for x in values if x is not None]
    return sum(sign(b - a) for a, b in itertools.combinations(v, 2))


def kendall_var(values):
    """Variance of S under independence, with tie correction."""
    v = [x for x in values if x is not None]
    n = len(v)
    ties = sum(t * (t - 1) * (2 * t + 5) for t in (v.count(u) for u in set(v)))
    return (n * (n - 1) * (2 * n + 5) - ties) / 18.0


def pair_slopes(years, values):
    pts = [(y, v) for y, v in zip(years, values) if v is not None]
    return [(b - a) / (yb - ya)
            for (ya, a), (yb, b) in itertools.combinations(pts, 2)]


def sen_ci(slopes, var_s, alpha):
    """Rank-based confidence limits for a Sen slope (Gilbert 1987)."""
    q = sorted(slopes)
    n = len(q)
    c = NormalDist().inv_cdf(1 - alpha / 2) * math.sqrt(var_s)

    def at_rank(r):  # 1-based, linear interpolation
        r = min(max(r, 1), n)
        lo = int(math.floor(r))
        hi = min(lo + 1, n)
        return q[lo - 1] + (r - lo) * (q[hi - 1] - q[lo - 1])

    return at_rank((n - c) / 2), at_rank((n + c) / 2 + 1)


def normal_p(s, var_s):
    """Two-sided normal-approximation p with continuity correction."""
    if var_s <= 0:
        return 1.0
    z = (s - sign(s)) / math.sqrt(var_s)
    return 2 * (1 - NormalDist().cdf(abs(z)))


def permutation_test(series_list):
    """
    series_list: list of seasonal series, all of length n (one entry per year).
    The SAME year ordering is applied to every series.
    Returns (two-sided p, number of orderings, exact?).
    """
    n = len(series_list[0])
    # sg[g][i][j] = sign(value of year j - value of year i)
    sg = [[[0 if a is None or b is None else sign(b - a) for b in s] for a in s]
          for s in series_list]
    # pooled over seasons, so each ordering needs only one sum
    m = [[sum(g[i][j] for g in sg) for j in range(n)] for i in range(n)]
    pairs = list(itertools.combinations(range(n), 2))

    def stat(order):
        return sum(m[order[a]][order[b]] for a, b in pairs)

    observed = abs(stat(range(n)))
    total = math.factorial(n)
    if total <= MAX_EXACT:
        hits = sum(abs(stat(p)) >= observed for p in itertools.permutations(range(n)))
        return hits / total, total, True
    rng = random.Random(SEED)
    order = list(range(n))
    hits = 0
    for _ in range(N_MONTE_CARLO):
        rng.shuffle(order)
        hits += abs(stat(order)) >= observed
    return (hits + 1) / (N_MONTE_CARLO + 1), N_MONTE_CARLO, False


def holm(pvals):
    """Holm step-down adjusted p-values."""
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    adj, running = [0.0] * len(pvals), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvals) - rank) * pvals[i]))
        adj[i] = running
    return adj


def analyse(years, rows):
    series = [[r[s] for r in rows] for s in range(4)]
    out = []
    for name, v in zip(SEASONS, series):
        n = sum(x is not None for x in v)
        if n < 3:
            sys.exit(f"ERROR: fewer than 3 years of data for {name}")
        s, var, sl = kendall_s(v), kendall_var(v), pair_slopes(years, v)
        lo, hi = sen_ci(sl, var, ALPHA)
        out.append(dict(name=name, n=n, S=s, var=var, tau=s / len(sl),
                        slope=median(sl), lo=lo, hi=hi,
                        p_norm=normal_p(s, var),
                        p_perm=permutation_test([v])[0]))
    for r, p in zip(out, holm([r["p_perm"] for r in out])):
        r["p_holm"] = p

    all_slopes = [x for v in series for x in pair_slopes(years, v)]
    s_tot = sum(r["S"] for r in out)
    var_tot = sum(r["var"] for r in out)  # assumes independent seasons
    lo, hi = sen_ci(all_slopes, var_tot, ALPHA)
    p_perm, n_perm, exact = permutation_test(series)
    out.append(dict(name="SEASONAL (all)", n=sum(r["n"] for r in out), S=s_tot,
                    var=var_tot, tau=s_tot / len(all_slopes),
                    slope=median(all_slopes), lo=lo, hi=hi,
                    p_norm=normal_p(s_tot, var_tot), p_perm=p_perm, p_holm=None))
    return out, n_perm, exact


def write_summary(results, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Series", "n values", "Kendall S", "tau",
                    "Sen slope (VBdx/yr)", "CI low (approx)", "CI high (approx)",
                    "p normal (approx)", "p permutation", "p permutation Holm"])
        for r in results:
            w.writerow([r["name"], r["n"], r["S"], f"{r['tau']:.4f}",
                        f"{r['slope']:.6f}", f"{r['lo']:.6f}", f"{r['hi']:.6f}",
                        f"{r['p_norm']:.4f}", f"{r['p_perm']:.4f}",
                        "" if r["p_holm"] is None else f"{r['p_holm']:.4f}"])


def make_plot(years, rows, results, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("WARNING: matplotlib not installed; plot skipped", file=sys.stderr)
        return
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5), sharex=True, sharey=True)
    for s, ax in enumerate(axes.flat):
        r = results[s]
        pts = [(y, row[s]) for y, row in zip(years, rows) if row[s] is not None]
        x, v = zip(*pts)
        ax.plot(x, v, "o-", color="#1f77b4", label="seasonal median")
        b0 = median(vi - r["slope"] * xi for xi, vi in pts)
        ax.plot(x, [b0 + r["slope"] * xi for xi in x], "k--",
                label="Sen line")
        ax.set_title(f"{r['name']}: slope {r['slope']:+.4f}/yr, "
                     f"p = {r['p_perm']:.3f}", fontsize=10)
        ax.set_xticks(years)
        ax.grid(alpha=0.3)
    axes[0, 0].legend(fontsize=8)
    for ax in axes[:, 0]:
        ax.set_ylabel("Median VIBEdex")
    t = results[-1]
    fig.suptitle(f"Seasonal Kendall: S = {t['S']}, seasonal Sen slope "
                 f"{t['slope']:+.4f}/yr, permutation p = {t['p_perm']:.4f}")
    fig.tight_layout()
    fig.savefig(path, dpi=PLOT_DPI)
    plt.close(fig)
    print(f"Plot written    : {path}")


def main():
    ap = argparse.ArgumentParser(description="Seasonal Kendall trend analysis.")
    ap.add_argument("csv", nargs="?", default=INPUT_CSV)
    ap.add_argument("--outdir", help="exact output folder (default: year-labelled folder on Desktop)")
    ap.add_argument("--no-plot", action="store_true")
    a = ap.parse_args()

    path = os.path.abspath(os.path.expanduser(a.csv))
    if not os.path.isfile(path):
        sys.exit(f"ERROR: file not found: {path}")
    years, rows = read_table(path)
    if len(years) < 4:
        sys.exit("ERROR: at least 4 years are needed")
    results, n_perm, exact = analyse(years, rows)

    # start/end years are taken from the data in the input file
    outdir = os.path.expanduser(a.outdir or os.path.join(
        OUTPUT_BASE, OUTPUT_FOLDER.format(start=years[0], end=years[-1])))
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.join(outdir, os.path.splitext(os.path.basename(path))[0])

    print(f"Years {years[0]}-{years[-1]} ({len(years)}); "
          f"{'exact' if exact else 'Monte Carlo'}, {n_perm} orderings\n")
    print(f"{'Series':<16}{'S':>5}{'tau':>8}{'slope/yr':>11}"
          f"{'p_perm':>9}{'p_Holm':>9}{'p_norm':>9}")
    for r in results:
        h = "-" if r["p_holm"] is None else f"{r['p_holm']:.4f}"
        print(f"{r['name']:<16}{r['S']:>5}{r['tau']:>8.3f}{r['slope']:>+11.6f}"
              f"{r['p_perm']:>9.4f}{h:>9}{r['p_norm']:>9.4f}")
    t = results[-1]
    print(f"\nApprox. {100 * (1 - ALPHA):.0f}% CI for the seasonal Sen slope: "
          f"{t['lo']:+.6f} to {t['hi']:+.6f} per year")
    verdict = "evidence" if t["p_perm"] < ALPHA else "no clear evidence"
    print(f"At alpha = {ALPHA}: {verdict} of a monotonic trend.\n")

    write_summary(results, stem + "_trend-summary.csv")
    print(f"Summary written : {stem}_trend-summary.csv")
    if not a.no_plot:
        make_plot(years, rows, results, stem + "_trend.png")


if __name__ == "__main__":
    main()
