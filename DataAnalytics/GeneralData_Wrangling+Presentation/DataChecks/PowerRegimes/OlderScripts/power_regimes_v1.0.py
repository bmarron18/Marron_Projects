#!/usr/bin/env python3
"""

Created : 19 Dec 2026
Modified: 
Authors : bruce-vdb, claude



power_regimes.py -- apply different exponent "regimes" to delimited sets of values.



Workflow
--------
1. Enter a sequence of values            e.g.  1 2 3 4 5 6 7 8 9 10 11 12
2. Delimit sets of values by position    e.g.  1-4, 5-8, 9-12   (1-based, inclusive)
3. Enter one or more exponent regimes    e.g.  2, 1, 0.5        (one exponent per set)
   (a single exponent is applied to every set; press Enter on an empty line to finish)
4. The script computes value ** exponent for every set in every regime
5. It prints a results table, optionally saves a CSV, and plots y vs. x for each regime

Values that are not in any set are left unchanged (exponent 1).
Negative bases with non-integer exponents give NaN (shown as a gap in the plot).

Usage
-----
    python power_regimes.py                 # interactive
    python power_regimes.py --demo          # run with built-in example data
    python power_regimes.py --demo --save plot.png --csv results.csv --no-show

Requires: numpy, matplotlib
"""

import argparse
import csv
import re
import sys

import numpy as np
import matplotlib.pyplot as plt


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #
def parse_numbers(text):
    """Parse numbers separated by commas and/or whitespace."""
    tokens = [t for t in re.split(r"[,\s;]+", text.strip()) if t]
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
    text = text.strip()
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
# Interactive input
# --------------------------------------------------------------------------- #
def ask(prompt, parser, *args):
    """Keep asking until the parser accepts the input."""
    while True:
        try:
            return parser(input(prompt), *args)
        except ValueError as err:
            print(f"  ! {err}")


def interactive_input():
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


def make_plot(values, sets, regimes, results, xaxis="value", logx=False, logy=False):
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
    ax.set_title("Values under different exponent regimes")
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
    ap.add_argument("--demo", action="store_true", help="use built-in example data instead of prompting")
    ap.add_argument("--xaxis", choices=["value", "index"], default=None,
                    help="x-axis: original value (default) or position in the sequence")
    ap.add_argument("--logx", action="store_true", help="log-scale x axis")
    ap.add_argument("--logy", action="store_true", help="log-scale y axis")
    ap.add_argument("--save", metavar="FILE", help="save the plot to FILE (png, pdf, svg, ...)")
    ap.add_argument("--csv", metavar="FILE", help="save the results table to FILE")
    ap.add_argument("--no-show", action="store_true", help="do not open a plot window")
    args = ap.parse_args()

    if args.demo:
        values = [float(v) for v in range(1, 13)]
        sets = [list(range(0, 4)), list(range(4, 8)), list(range(8, 12))]
        regimes = [[1, 1, 1], [2, 1, 0.5], [0.5, 2, 3], [-1, 0.5, 1]]
        print("Demo: values 1..12, sets 1-4 / 5-8 / 9-12, four regimes.")
    else:
        values, sets, regimes = interactive_input()

    results = compute(values, sets, regimes)
    print_table(values, sets, regimes, results)

    if args.csv:
        save_csv(args.csv, values, sets, regimes, results)

    xaxis = args.xaxis
    if xaxis is None:
        if args.demo or args.no_show:
            xaxis = "value"
        else:
            ans = input("\nPlot against (v)alue or (i)ndex? [v] > ").strip().lower()
            xaxis = "index" if ans.startswith("i") else "value"

    fig = make_plot(values, sets, regimes, results, xaxis=xaxis, logx=args.logx, logy=args.logy)

    if args.save:
        fig.savefig(args.save, dpi=150)
        print(f"Plot saved to {args.save}")
    if not args.no_show:
        plt.show()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        sys.exit(1)
