#!/usr/bin/env python3
"""

Created : 19 Dec 2026
Modified: 19 Dec 2026  (v1.1: data entry block at top of script;
                        v1.2: plot is exported to the Desktop by default)
Authors : bruce-vdb, claude


power_regimes.py -- apply different exponent "regimes" to delimited sets of values.


Workflow
--------
1. Enter a sequence of values            e.g.  1 2 3 4 5 6 7 8 9 10 11 12
2. Delimit sets of values by position    e.g.  1-4, 5-8, 9-12   (1-based, inclusive)
3. Enter one or more exponent regimes    e.g.  2, 1, 0.5        (one exponent per set)
   (a single exponent is applied to every set)
4. The script computes value ** exponent for every set in every regime
5. It prints a results table, optionally saves a CSV, and plots y vs. x for each regime

Steps 1-3 are entered in the USER INPUT block just below this docstring:
edit it, save, and run.  (Use  --interactive  to be prompted instead.)

Values that are not in any set are left unchanged (exponent 1).
Negative bases with non-integer exponents give NaN (shown as a gap in the plot).

Usage
-----
    python power_regimes_v1.2.py                  # uses the USER INPUT block
    python power_regimes_v1.2.py --interactive    # prompts for steps 1-3
    python power_regimes_v1.2.py --no-show --save plot.png --csv results.csv

The plot is saved to SAVE_PLOT (default: /home/bruce-vdb/Desktop/power_regimes.png);
--save FILE overrides it for one run.

Requires: numpy, matplotlib
"""

import argparse
import csv
import os
import re
import sys

import numpy as np
import matplotlib.pyplot as plt


# =========================================================================== #
#                              USER INPUT  (edit me)                          #
# =========================================================================== #

# 1. Sequence of values  (spaces and/or commas)
VALUES = "0.2, 0.3, 0.4, 0.5, 0.6,. 0.7, 0.8, 0.9, 1.0"

# 2. Sets of values, delimited by POSITION in the sequence above
#    (1-based, inclusive; separate sets with commas; a single position is OK, e.g. "1-4, 6, 8-12")
#    Leave "" for one set containing every value.
SETS = "1-2, 3-4, 5-9"

# 3. Exponent regimes: one line per regime, one exponent per set
#    (or a single exponent, which is applied to every set).
#    Add / delete lines freely.
REGIMES = [
    "1, 1, 1",
    "2, 2.5, 3.0",
    "3, 2.5, 2",
]

# Plot / output options
XAXIS     = "value"   # "value" = plot against the original values; "index" = plot against position
LOGX      = False
LOGY      = False     # try True when exponents differ a lot
TITLE     = "Values under different exponent regimes"
SAVE_PLOT = "/home/bruce-vdb/Desktop/power_regimes.png"   # None = don't save; overwritten on each run
SAVE_CSV  = None      # e.g. "power_regimes.csv"   (None = don't save)
SHOW_PLOT = True

# =========================================================================== #
#                         END OF USER INPUT                                   #
# =========================================================================== #


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
def parse_numbers(text):
    """Parse numbers from a string (commas / whitespace / semicolons) or from a list."""
    if isinstance(text, (list, tuple, np.ndarray)):
        tokens = [str(t) for t in text]
    else:
        tokens = [t for t in re.split(r"[,\s;]+", str(text).strip()) if t]
    if not tokens:
        raise ValueError("No numbers were entered.")
    try:
        return [float(t) for t in tokens]
    except ValueError as exc:
        raise ValueError(f"Could not parse a number: {exc}") from None


def parse_sets(text, n_values):
    """
    Parse set definitions such as '1-4, 6, 8-10' into a list of index lists.
    Commas separate sets; a set may be a range (a-b) or a single index.
    Indices are 1-based and inclusive. Sets may not overlap.
    An empty string gives one set containing every value.
    """
    text = str(text).strip()
    if not text:
        return [list(range(n_values))]

    sets, used = [], set()
    for token in [t for t in re.split(r"[,;]+", text) if t.strip()]:
        token = token.strip()
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
        elif re.fullmatch(r"\d+", token):
            a = b = int(token)
        else:
            raise ValueError(f"Bad set definition '{token}'. Use e.g. 1-4, 5-8, 10.")
        if a > b:
            raise ValueError(f"Range '{token}' runs backwards.")
        if a < 1 or b > n_values:
            raise ValueError(f"Range '{token}' is outside 1..{n_values}.")
        idx = list(range(a - 1, b))
        if used.intersection(idx):
            raise ValueError(f"Set '{token}' overlaps an earlier set.")
        used.update(idx)
        sets.append(idx)
    return sets


def parse_exponents(text, n_sets):
    """Parse one regime: either a single exponent (broadcast) or one per set."""
    exps = parse_numbers(text)
    if len(exps) == 1:
        exps = exps * n_sets
    if len(exps) != n_sets:
        raise ValueError(f"Expected 1 or {n_sets} exponents, got {len(exps)}.")
    return exps


# --------------------------------------------------------------------------- #
# Data entry: from the USER INPUT block, or interactively
# --------------------------------------------------------------------------- #
def input_from_block():
    """Read steps 1-3 from the USER INPUT block at the top of this file."""
    values = parse_numbers(VALUES)
    sets = parse_sets(SETS, len(values))
    regimes = []
    for i, line in enumerate(REGIMES, 1):
        try:
            regimes.append(parse_exponents(line, len(sets)))
        except ValueError as err:
            raise ValueError(f"REGIMES line {i} ({line!r}): {err}") from None
    if not regimes:
        raise ValueError("REGIMES is empty: enter at least one regime.")
    return values, sets, regimes


def ask(prompt, parser, *args):
    """Keep asking until the parser accepts the input."""
    while True:
        try:
            return parser(input(prompt), *args)
        except ValueError as err:
            print(f"  ! {err}")


def input_interactive():
    print("\n(1) Enter your sequence of values (spaces or commas), e.g.  1 2 3 4 5 6 7 8 9 10 11 12")
    values = ask("    values > ", parse_numbers)
    n = len(values)
    print(f"    -> {n} values entered.")

    print("\n(2) Delimit sets by position (1-based, inclusive), e.g.  1-4, 5-8, 9-12")
    print("    Press Enter for a single set containing all values.")
    sets = ask("    sets > ", parse_sets, n)
    for i, s in enumerate(sets, 1):
        print(f"    set {i}: positions {s[0] + 1}..{s[-1] + 1}  ({len(s)} values)")

    k = len(sets)
    print(f"\n(3) Enter exponent regimes. Give {k} exponent(s) per regime (one per set),")
    print("    or a single exponent to use for all sets. Empty line to finish.")
    regimes = []
    while True:
        line = input(f"    regime {len(regimes) + 1} > ").strip()
        if not line:
            if regimes:
                break
            print("  ! Enter at least one regime.")
            continue
        try:
            regimes.append(parse_exponents(line, k))
        except ValueError as err:
            print(f"  ! {err}")
    return values, sets, regimes


# --------------------------------------------------------------------------- #
# Calculation
# --------------------------------------------------------------------------- #
def compute(values, sets, regimes):
    """
    Return an array of shape (n_regimes, n_values) holding value ** exponent,
    where the exponent depends on which set the value belongs to.
    Values outside every set use exponent 1.
    """
    x = np.asarray(values, dtype=float)
    results = np.empty((len(regimes), len(x)))
    for r, exps in enumerate(regimes):
        exp_per_value = np.ones(len(x))
        for idx, e in zip(sets, exps):
            exp_per_value[idx] = e
        with np.errstate(invalid="ignore", divide="ignore"):
            results[r] = np.power(x, exp_per_value)
    return results


def set_labels(n_values, sets):
    """Return, for each value, the 1-based set number (0 = not in any set)."""
    lab = np.zeros(n_values, dtype=int)
    for i, idx in enumerate(sets, 1):
        lab[idx] = i
    return lab


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def print_table(values, sets, regimes, results):
    lab = set_labels(len(values), sets)
    header = ["#", "set", "x"] + [f"R{r + 1}" for r in range(len(regimes))]
    print("\nRegimes:")
    for r, exps in enumerate(regimes, 1):
        print(f"  R{r}: exponents per set = {exps}")
    print()
    print("  ".join(f"{h:>12}" for h in header))
    for i, v in enumerate(values):
        row = [f"{i + 1}", f"{lab[i] or '-'}", f"{v:.6g}"] + [f"{results[r, i]:.6g}" for r in range(len(regimes))]
        print("  ".join(f"{c:>12}" for c in row))
    if np.isnan(results).any():
        print("\n  Note: NaN = negative base with a non-integer exponent (undefined in the reals).")


def save_csv(path, values, sets, regimes, results):
    lab = set_labels(len(values), sets)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["index", "set", "x"] + [f"R{r + 1} exps={regimes[r]}" for r in range(len(regimes))])
        for i, v in enumerate(values):
            w.writerow([i + 1, lab[i] or "", v] + [results[r, i] for r in range(len(regimes))])
    print(f"CSV saved to {path}")


def make_plot(values, sets, regimes, results, xaxis="value", logx=False, logy=False, title=""):
    """
    One line per regime. Marker shape shows which set a point belongs to.
    xaxis='value' -> x is the original value;  xaxis='index' -> x is the position.
    """
    x_orig = np.asarray(values, dtype=float)
    x = x_orig if xaxis == "value" else np.arange(1, len(x_orig) + 1)
    order = np.argsort(x, kind="stable")
    lab = set_labels(len(x), sets)

    markers = ["o", "s", "^", "D", "v", "P", "X", "*", "<", ">"]
    colors = plt.cm.tab10.colors

    fig, ax = plt.subplots(figsize=(9, 6))

    for r in range(len(regimes)):
        c = colors[r % len(colors)]
        ax.plot(x[order], results[r][order], "-", color=c, alpha=0.55, linewidth=1.4,
                label=f"R{r + 1}: exps = {regimes[r]}")
        for s in range(0, len(sets) + 1):
            sel = lab == s
            if not sel.any():
                continue
            ax.plot(x[sel], results[r][sel], linestyle="none", color=c,
                    marker=markers[(s - 1) % len(markers)] if s else ".", markersize=7)

    # Shade the x-extent of each set (only meaningful when x is the position)
    if xaxis == "index":
        for i, idx in enumerate(sets, 1):
            ax.axvspan(idx[0] + 0.5, idx[-1] + 1.5, color="grey", alpha=0.06 if i % 2 else 0.12)

    # Legend for regimes (colour) + sets (marker)
    leg1 = ax.legend(loc="upper left", title="Exponent regimes", fontsize=8)
    ax.add_artist(leg1)
    handles = [plt.Line2D([], [], color="k", linestyle="none", marker=markers[(i - 1) % len(markers)],
                          label=f"set {i}") for i in range(1, len(sets) + 1)]
    if len(sets) > 1:
        ax.legend(handles=handles, loc="lower right", title="Sets", fontsize=8)

    ax.set_xlabel("x (original value)" if xaxis == "value" else "position in sequence")
    ax.set_ylabel("y = x ** exponent")
    ax.set_title(title)
    if logx:
        ax.set_xscale("log")
    if logy:
        ax.set_yscale("log")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--interactive", action="store_true",
                    help="prompt for values, sets and regimes instead of using the USER INPUT block")
    ap.add_argument("--xaxis", choices=["value", "index"], default=None,
                    help="override XAXIS in the USER INPUT block")
    ap.add_argument("--logx", action="store_true", help="log-scale x axis (overrides LOGX)")
    ap.add_argument("--logy", action="store_true", help="log-scale y axis (overrides LOGY)")
    ap.add_argument("--save", metavar="FILE", help="save the plot to FILE (overrides SAVE_PLOT)")
    ap.add_argument("--csv", metavar="FILE", help="save the results table to FILE (overrides SAVE_CSV)")
    ap.add_argument("--no-show", action="store_true", help="do not open a plot window")
    args = ap.parse_args()

    try:
        values, sets, regimes = input_interactive() if args.interactive else input_from_block()
    except ValueError as err:
        sys.exit(f"Input error: {err}")

    print(f"{len(values)} values, {len(sets)} set(s), {len(regimes)} regime(s).")

    results = compute(values, sets, regimes)
    print_table(values, sets, regimes, results)

    csv_path = args.csv or SAVE_CSV
    if csv_path:
        save_csv(csv_path, values, sets, regimes, results)

    fig = make_plot(values, sets, regimes, results,
                    xaxis=args.xaxis or XAXIS,
                    logx=args.logx or LOGX,
                    logy=args.logy or LOGY,
                    title=TITLE)

    plot_path = args.save or SAVE_PLOT
    if plot_path:
        plot_path = os.path.expanduser(plot_path)
        os.makedirs(os.path.dirname(os.path.abspath(plot_path)), exist_ok=True)
        fig.savefig(plot_path, dpi=150)
        print(f"Plot saved to {plot_path}")
    if SHOW_PLOT and not args.no_show:
        plt.show()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        sys.exit(1)
