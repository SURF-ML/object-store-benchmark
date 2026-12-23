#!/usr/bin/env python3
"""Line up the slow requests (>1 s) of several probe runs, e.g. two sites run at the same time.

  python stalls.py results/snellius_surf_123.json results/frontier-dtn_surf_456.json [--window 2]

Prints each run's slow requests per server, then every moment at which two or more runs stalled
within --window seconds of each other. Stalls at the same moment from different sites point to the
store's side; stalls at different moments point to each site's own network path.
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("files", nargs="+")
p.add_argument("--window", type=float, default=2.0, help="seconds between stalls that count as the same moment")
a = p.parse_args()

events = []
for f in a.files:
    r = json.loads(Path(f).read_text())
    name = f"{r['site']} -> {r['store']}" + (" (proxy)" if r.get("proxy") else "")
    slow = r.get("slow_requests")
    if slow is None:
        print(f"{name}: no slow-request log in {f} (made by an older probe.py)")
        continue
    print(f"{name}: {r.get('started_utc', '?')} to {r.get('finished_utc', '?')}, {len(slow)} slow requests")
    for ip, g in sorted(r.get("by_ip", {}).items()):
        print(f"  {ip}: {g['requests']} requests, {g['slow_gt_1s']} slower than 1 s")
    events += [(datetime.fromisoformat(x["utc"]).timestamp(), name, x) for x in slow]

events.sort(key=lambda e: e[0])
groups, current = [], []
for e in events:  # stalls closer than --window to the previous one form one moment
    if current and e[0] - current[-1][0] > a.window:
        groups.append(current)
        current = []
    current.append(e)
if current:
    groups.append(current)

shared = [g for g in groups if len({name for _, name, _ in g}) > 1]
print(f"\n{len(shared)} of {len(groups)} stall moments hit more than one run (window {a.window:g} s):")
for g in shared:
    print(f"  {g[0][2]['utc']}")
    for _, name, x in g:
        print(f"    {name:<28} {x['ms']:5d} ms  {x['ip']}  {x['step']}")
