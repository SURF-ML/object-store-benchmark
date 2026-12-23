#!/usr/bin/env python3
"""Plot probe results and print them as a markdown table.

  python plot.py                         # all results/*.json -> plots/probe.png
  python plot.py results/frontier*.json --out plots/frontier.png
"""
import argparse
import glob
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6c5ce7", "#d63031"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
INK, INK2, GRID = "#1f1f1f", "#666666", "#e7e7e7"
STORE_NAMES = {"surf": "SURF", "lumio": "LUMI-O"}

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("files", nargs="*", help="probe JSON files (default: results/*.json)")
p.add_argument("--out", default="plots/probe.png")
a = p.parse_args()

runs = [json.loads(Path(f).read_text()) for f in sorted(a.files or glob.glob("results/*.json"))]
if not runs:
    raise SystemExit("no results found")
usual_size = max({r["object_bytes"] for r in runs}, key=[r["object_bytes"] for r in runs].count)


def label(r):
    s = f"{r['site']} → {STORE_NAMES.get(r['store'], r['store'])}" + (" (proxy)" if r.get("proxy") else "")
    if r["object_bytes"] != usual_size:  # mark runs on another object than most
        s += f" ({r['object_bytes']/1e9:.0f} GB object)"
    return s


runs.sort(key=label)

# markdown table ----------------------------------------------------------------------------
levels = sorted({s["concurrency"] for r in runs for s in r["small_reads"]})
print(f"| Run | 4 KiB GET p50 | 16 KiB req/s at {' / '.join(map(str, levels))} in flight | Best bandwidth |")
print("|---|---|---|---|")
for r in runs:
    rps = {s["concurrency"]: s["req_per_s"] for s in r["small_reads"]}
    best = max(b["GB_per_s"] for b in r["bandwidth"])
    rough = " *" if r["object_bytes"] < 4e9 else ""
    print(f"| {label(r)} | {r['latency_ms']['p50']:.0f} ms | "
          f"{' / '.join(f'{rps[c]:.0f}' if c in rps else '–' for c in levels)} | {best:.2f} GB/s{rough} |")
if any(r["object_bytes"] < 4e9 for r in runs):
    print("\n\\* object smaller than 4 GB: few bandwidth reads, rough number")

# plot: three panels sharing the concurrency axis ------------------------------------------
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "text.color": INK})
fig, axes = plt.subplots(1, 3, figsize=(14, 4.4), constrained_layout=True)
panels = [("Requests per second (16 KiB GETs)", "req/s", "small_reads", "req_per_s"),
          ("Median latency (16 KiB GETs)", "ms", "small_reads", "p50_ms"),
          ("Bandwidth (64 MiB GETs)", "GB/s", "bandwidth", "GB_per_s")]
for ax, (title, unit, part, field) in zip(axes, panels):
    for i, r in enumerate(runs):
        xs = [s["concurrency"] for s in r[part]]
        ys = [s[field] for s in r[part]]
        ax.plot(xs, ys, color=COLORS[i % len(COLORS)], marker=MARKERS[i % len(MARKERS)], lw=2, ms=8,
                markeredgecolor="white", markeredgewidth=1.5, label=label(r), zorder=10 - i)
    ax.set_xscale("log", base=2)
    ax.set_xticks(levels, [str(c) for c in levels])
    ax.set_xlabel("requests in flight")
    ax.set_ylabel(unit)
    ax.set_ylim(bottom=0)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="outside lower center", ncol=min(len(runs), 5), frameon=False)
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
fig.savefig(a.out, dpi=150)
print(f"\nwrote {a.out}")
