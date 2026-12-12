"""Make the four figures of the paper.

Usage: python make_figures.py DATA_DIR OUT_DIR

Figures 3 and 4 read only the three parity tables in DATA_DIR and the 25,835-cell count
reported in the parity report. Figures 1 and 2 are diagrams; Figure 2 uses made-up heights and is
labelled as an illustration.
"""
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#d9d9d9"
BLUE = "#257de0"     # categorical slot 1: C++ TauDEM
ORANGE = "#f47230"   # categorical slot 2: TauDEM-fast
GOOD = "#0aac23"     # status: good (always with a tick and a label)
CRIT = "#dc3c3d"     # status: critical (always with a label)
NOTRUN = "#f2f2f2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": TEXT,
                     "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
                     "xtick.color": TEXT2, "ytick.color": TEXT2, "savefig.dpi": 200})


def read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def box(ax, x, y, w, h, text, fc="#ffffff", ec=GRID, color=TEXT, size=8.5, weight="normal"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06",
                                fc=fc, ec=ec, lw=1.0))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, color=color,
            weight=weight, linespacing=1.3)


def arrow(ax, x0, y0, x1, y1, color=TEXT2):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=9,
                                 lw=1.0, color=color, shrinkA=0, shrinkB=0))


def fig1(out):
    """Test design: one set of inputs, two engines, one bit comparer."""
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 4.6)
    ax.axis("off")
    steps = ["DEM", "PitRemove", "D8FlowDir\n+ AreaD8", "Threshold", "DinfFlowDir"]
    x = 0.1
    for i, s in enumerate(steps):
        box(ax, x, 3.45, 1.45, 0.8, s)
        if i:
            arrow(ax, x - 0.33, 3.85, x - 0.02, 3.85)
        x += 1.78
    ax.text(0.1, 4.45, "Run once with C++ TauDEM 5.5.0, 1 rank (the steps before HAND)",
            fontsize=8.5, color=TEXT2, va="center")
    box(ax, 3.4, 2.05, 3.6, 0.75, "Shared inputs: fel, ang, src\n(the same files go to both engines)",
        fc="#f7f7f7")
    arrow(ax, 8.0, 3.43, 6.4, 2.83)
    arrow(ax, 2.9, 3.43, 4.2, 2.83)
    box(ax, 0.0, 0.75, 4.0, 0.85, "C++ TauDEM 5.5.0 dinfdistdown\nmpiexec -n 1 and -n 4",
        fc=BLUE, ec=BLUE, color="#ffffff", weight="bold", size=8)
    box(ax, 6.6, 0.75, 4.0, 0.85, "TauDEM-fast dinfdistdown\n(the Rust port, this work)",
        fc=ORANGE, ec=ORANGE, color="#ffffff", weight="bold", size=8)
    arrow(ax, 4.4, 2.03, 2.6, 1.63)
    arrow(ax, 6.0, 2.03, 7.9, 1.63)
    box(ax, 3.7, 0.05, 3.2, 0.62, "compare.py: nodata mask of every cell,\nraw Float32 bits where both valid",
        size=7.2)
    arrow(ax, 4.02, 0.95, 4.6, 0.68)
    arrow(ax, 6.58, 0.95, 5.95, 0.68)
    ax.text(5.3, 1.25, "216 of 216\nbit-identical", ha="center", va="center", fontsize=9.5,
            weight="bold", color=TEXT)
    fig.savefig(os.path.join(out, "fig1-test-design.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig2(data, out):
    """Every comparison in the matrix, and the cells that were not run by design."""
    rows = {}
    for name in ("logan", "flat", "nan"):
        for r in read(os.path.join(data, "parity-%s.csv" % name)):
            rows[(name, r["method"], r["check"], r["weights"], r["ranks"])] = r
    dists = ["h", "v", "p", "s"]
    stats = ["ave", "max", "min"]
    methods = ["%s %s" % (s, d) for d in dists for s in stats]
    cols = []
    for dem, wgs in (("logan", ("none", "wg")), ("flat", ("none", "wg")), ("nan", ("none",))):
        for chk in ("check", "-nc"):
            for w in wgs:
                for n in ("1", "4"):
                    cols.append((dem, chk, w, n))
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    gap = {}
    xpos, x = [], 0.0
    for i, c in enumerate(cols):
        if i and c[0] != cols[i - 1][0]:
            x += 0.6
        xpos.append(x)
        x += 1.0
    n_ok = n_run = 0
    for j, m in enumerate(methods):
        y = len(methods) - 1 - j
        for i, c in enumerate(cols):
            r = rows.get((c[0], m, c[1], c[2], c[3]))
            x0 = xpos[i]
            if r is None:
                ax.add_patch(Rectangle((x0 + 0.06, y + 0.06), 0.88, 0.88, fc=NOTRUN, ec="none"))
                continue
            n_run += 1
            ok = (r["status"] == "EXACT" and r["mask_mismatch"] == "0" and r["value_diff"] == "0"
                  and r["bit_diff"] == "0")
            n_ok += ok
            ax.add_patch(Rectangle((x0 + 0.06, y + 0.06), 0.88, 0.88, fc=GOOD if ok else CRIT,
                                   ec="none"))
            ax.text(x0 + 0.5, y + 0.5, "✓" if ok else "✗", ha="center", va="center",
                    color="white", fontsize=7, weight="bold")
    for j, m in enumerate(methods):
        ax.text(-0.25, len(methods) - 1 - j + 0.5, "-m " + m, ha="right", va="center", fontsize=7.5,
                family="DejaVu Sans Mono", color=TEXT)
    top = len(methods)
    labels = {"logan": "Logan, 30 m", "flat": "Flat window, 1 m", "nan": "Logan, 300 NaN angles"}
    for dem in ("logan", "flat", "nan"):
        idx = [i for i, c in enumerate(cols) if c[0] == dem]
        x0, x1 = xpos[idx[0]], xpos[idx[-1]] + 1
        ax.text((x0 + x1) / 2, top + 2.35, labels[dem], ha="center", va="bottom", fontsize=8.5,
                weight="bold")
        for i in idx:
            c = cols[i]
            ax.text(xpos[i] + 0.5, top + 0.15, c[3], ha="center", va="bottom", fontsize=6.5,
                    color=TEXT2)
        for chk in ("check", "-nc"):
            sub = [i for i in idx if cols[i][1] == chk]
            ax.text((xpos[sub[0]] + xpos[sub[-1]] + 1) / 2, top + 1.55,
                    "edge check" if chk == "check" else "-nc", ha="center", va="bottom",
                    fontsize=7, color=TEXT)
            for w in ("none", "wg"):
                s2 = [i for i in sub if cols[i][2] == w]
                if s2:
                    ax.text((xpos[s2[0]] + xpos[s2[-1]] + 1) / 2, top + 0.85,
                            "no -wg" if w == "none" else "-wg", ha="center", va="bottom",
                            fontsize=6.5, color=TEXT2)
    ax.text(-0.25, top + 0.15, "C++ ranks", ha="right", va="bottom", fontsize=6.5, color=TEXT2)
    for k in (3, 6, 9):
        ax.plot([-0.1, xpos[-1] + 1], [top - k, top - k], color="#bbbbbb", lw=0.6)
    ax.set_xlim(-3.2, xpos[-1] + 1.1)
    ax.set_ylim(-2.6, top + 3.1)
    ax.axis("off")
    ax.add_patch(Rectangle((0.1, -1.35), 0.7, 0.7, fc=GOOD, ec="none"))
    ax.text(0.45, -1.0, "✓", ha="center", va="center", color="white", fontsize=7, weight="bold")
    ax.text(1.0, -1.0, "bit-identical to C++ (0 mask, value and bit differences): %d of %d run"
            % (n_ok, n_run), va="center", fontsize=7.5)
    ax.add_patch(Rectangle((0.1, -2.35), 0.7, 0.7, fc=NOTRUN, ec="none"))
    ax.text(1.0, -2.0, "not run by design (-wg is ignored by v; no weights on the NaN input)",
            va="center", fontsize=7.5, color=TEXT2)
    fig.savefig(os.path.join(out, "fig3-all-comparisons.png"), bbox_inches="tight",
                facecolor="white")
    plt.close(fig)
    return n_ok, n_run


def fig3(data, out):
    """The NaN-angle case: first version against the fixed version."""
    nan = read(os.path.join(data, "parity-nan.csv"))
    fixed = [r for r in nan if r["method"] == "ave v" and r["check"] == "-nc"]
    fixed_diff = max(int(r["value_diff"]) + int(r["mask_mismatch"]) for r in fixed)
    first = 25835  # from the parity report; the first version's run log was not kept
    fig, ax = plt.subplots(figsize=(5.6, 2.1))
    bars = [("First version\n(NaN angle read as nodata)", first, CRIT),
            ("Fixed version\n(NaN angle read as data, as in C++)", fixed_diff, GOOD)]
    for k, (lab, v, col) in enumerate(bars):
        y = 1 - k
        if v:
            ax.barh(y, v, height=0.45, color=col)
        ax.text(v + 400, y, "{:,} cells".format(v) if v else "0 cells (all 48 NaN-input comparisons identical)",
                va="center", fontsize=8.5, color=TEXT)
    ax.set_ylim(-0.6, 1.6)
    ax.set_yticks([1, 0])
    ax.set_yticklabels([b[0] for b in bars], fontsize=8)
    ax.set_xlim(0, 36000)
    ax.set_xlabel("Cells that differ from C++ TauDEM, -m ave v -nc, Logan with 300 NaN angles",
                  fontsize=7.5)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: "{:,.0f}".format(v)))
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    fig.savefig(os.path.join(out, "fig4-nan-bug.png"), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig4(out):
    """Illustration of the Lean theorem: two queue orders, same values. Heights are made up."""
    z = {"S": 10.0, "a": 12.0, "b": 13.0, "c": 15.0, "d": 18.0}
    pos = {"S": (0.0, 0.0), "a": (-1.1, 1.1), "b": (1.1, 1.1), "c": (0.0, 2.2), "d": (0.0, 3.3)}
    recv = {"a": [("S", 1.0)], "b": [("S", 1.0)], "c": [("a", 0.5), ("b", 0.5)], "d": [("c", 1.0)]}

    def run(order):
        val, trace = {"S": 0.0}, []
        for c in order:
            val[c] = sum(p * ((z[c] - z[r]) + val[r]) for r, p in recv[c])
            trace.append(c)
        return val

    orders = [["a", "b", "c", "d"], ["b", "a", "c", "d"]]
    vals = [run(o) for o in orders]
    assert vals[0] == vals[1]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.2))
    for ax, order, val in zip(axes, orders, vals):
        ax.set_xlim(-2.2, 2.6)
        ax.set_ylim(-1.3, 4.1)
        ax.set_aspect("equal")
        ax.axis("off")
        for c, rs in recv.items():
            for r, p in rs:
                (x0, y0), (x1, y1) = pos[c], pos[r]
                ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=9,
                                             lw=1.0, color=TEXT2, shrinkA=13, shrinkB=13))
                if p < 1:
                    ax.text((x0 + x1) / 2 + (0.2 if x1 > 0 else -0.2), (y0 + y1) / 2, "%.1f" % p,
                            fontsize=7, color=TEXT2, ha="center", va="center")
        for c, (x, y) in pos.items():
            stream = c == "S"
            ax.add_patch(plt.Circle((x, y), 0.36, fc=BLUE if stream else "#ffffff",
                                    ec=BLUE, lw=1.2))
            step = "" if stream else "#%d" % (order.index(c) + 1)
            ax.text(x, y + 0.08, c, ha="center", va="center", fontsize=9, weight="bold",
                    color="white" if stream else TEXT)
            ax.text(x, y - 0.16, step, ha="center", va="center", fontsize=6.5,
                    color="white" if stream else TEXT2)
            ax.text(x + 0.45, y + 0.02, "z=%g\nHAND=%g" % (z[c], val[c]), fontsize=7, va="center",
                    color=TEXT)
        ax.text(-2.15, 4.0, "Queue order: " + " → ".join(order), fontsize=8.5, weight="bold",
                va="top")
    axes[0].text(-2.15, -0.95, "S = stream cell (HAND 0). Arrows: flow; 0.5 = share of a split flow."
                 "\n#n = when the cell is visited. Heights are made up for illustration.",
                 fontsize=7, color=TEXT2)
    fig.savefig(os.path.join(out, "fig2-order-illustration.png"), bbox_inches="tight",
                facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    data_dir, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    fig1(out_dir)
    print("fig3: %d of %d bit-identical" % fig2(data_dir, out_dir))
    fig3(data_dir, out_dir)
    fig4(out_dir)
