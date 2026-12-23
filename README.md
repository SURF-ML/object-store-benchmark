# object-store-benchmark

Can HPC compute nodes read training data straight from an S3 object store, instead of keeping a full copy
on every cluster? `probe.py` measures what a node gets from a store: latency, requests per second and
bandwidth. It is read-only and needs only `boto3`.

Stores tested so far: **SURF Object Store** and **LUMI-O**, read from **Snellius**, **LUMI** and **Frontier**.

## Quick start

See [INSTALL.md](INSTALL.md) for the store keys and the Python environment on each site.

```bash
srams3 --duration 12h && source env.sh             # keys for SURF (LUMI-O: see INSTALL.md)
sbatch slurm/snellius.sbatch s3://<bucket>/<object>   # or slurm/lumi.sbatch, slurm/frontier.sbatch
python plot.py                                    # all results/*.json -> plots/probe.png + a markdown table
```

The object should be at least 4 GB, so the bandwidth step reads enough data (a 1 GB object only gives 15 reads).
Each run writes `results/<site>_<store>[_proxy]_<jobid>.json`.

## What the probe measures

| Step | What | Reads |
|---|---|---|
| reachability | DNS lookup and TCP connect to the endpoint (or to the proxy, if `https_proxy` is set) | – |
| latency | 50 GETs one after another | 4 KiB at random offsets |
| request rate | GETs back to back for 30 s at 1 / 8 / 32 / 128 in flight | 16 KiB at random offsets |
| bandwidth | 4 GB per concurrency level | 64 MiB parts |

Each run uses new random offsets (seeded with the job id), so the store's cache does not flatter a rerun.
Requests slower than 1 s are logged with time and server address. `python stalls.py a.json b.json` finds stalls shared by runs made at the same time.

## Results so far

![probe results](plots/probe.png)

All runs read the same 1 GB token shard on both stores, except the last row.

| From | Store | 4 KiB GET p50 | 16 KiB req/s at 1 / 8 / 32 / 128 in flight | Best bandwidth* |
|---|---|---|---|---|
| Snellius compute | SURF | 16 ms | 47 / 572 / 728 / 735 | 1.92 GB/s |
| Snellius compute | LUMI-O | 60 ms | 17 / 155 / 621 / 673 | 0.70 GB/s |
| Frontier compute (via OLCF proxy) | SURF | 124 ms | 8 / 62 / 252 / – | 0.10 GB/s |
| Frontier compute (via OLCF proxy) | LUMI-O | 166 ms | 6 / 47 / 203 / – | 0.11 GB/s |
| Frontier data transfer node | SURF | 143 ms | 6 / 57 / 235 / 725 | 0.67 GB/s |
| Frontier data transfer node | LUMI-O | 167 ms | 6 / 48 / 202 / 796 | 0.85 GB/s |
| Frontier login | LUMI-O | 163 ms | 6 / 53 / 215 / 424 | 0.09 GB/s |
| Snellius compute, 571 GB object | SURF | 18 ms | 47 / 364 / 622 / 650 | 1.79 GB/s |

\* Rough on the 1 GB shard: only 15 reads of 64 MiB per step. One node per run, 17–23 December 2026.

- Latency follows distance: Snellius → Kajaani ~30 ms round trip, Frontier → Amsterdam ~125 ms, Frontier → Kajaani ~140 ms.
- Request rate grows with requests in flight on every path; one client gets up to ~650–800 req/s from either store.
- Frontier compute nodes have no direct internet access, only the
  [OLCF proxy](https://docs.olcf.ornl.gov/software/analytics/pytorch_frontier.html#proxy-settings).
  Requests pass through it fine, but it caps bandwidth at ~0.1 GB/s for both stores.
- SURF had occasional ~2.5 s requests (0.1–1%) on 23 December, from both Snellius and Frontier.

## Files

| File | Purpose |
|---|---|
| `probe.py` | the benchmark |
| `env.sh` | checks the S3 keys in the shell and sets the options Ceph-based stores need |
| `slurm/<site>.sbatch` | runs the probe on one compute node of Snellius, LUMI or Frontier |
| `plot.py` | plots results and prints a markdown table |
| `stalls.py` | lines up the slow requests of several runs and finds shared moments |
| `results/` | one JSON per run |
