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

## Results so far

![probe results](plots/probe.png)

| Run | 4 KiB GET p50 | 16 KiB req/s at 1 / 8 / 32 / 128 in flight | Best bandwidth |
|---|---|---|---|
| Snellius → SURF | 18 ms | 47 / 364 / 622 / 650 | 1.79 GB/s |
| Snellius → LUMI-O | 60 ms | 17 / 155 / 621 / 673 | 0.70 GB/s * |
| Frontier login → LUMI-O | 163 ms | 6 / 53 / 215 / 424 | 0.09 GB/s * |
| Frontier data transfer node → LUMI-O | 167 ms | 6 / 48 / 202 / 796 | 0.85 GB/s * |
| Frontier compute → LUMI-O (via OLCF proxy) | 166 ms | 6 / 47 / 203 / – | 0.11 GB/s * |

\* 1 GB object, so only 15 bandwidth reads: rough number. One node per run, December 2026.

- Latency follows distance: ~30 ms round trip Snellius → Kajaani, ~140 ms across the Atlantic. The store adds ~20 ms.
- Request rate grows with requests in flight on every path; one client gets up to ~650–800 req/s.
- Frontier compute nodes have no direct internet access, only the
  [OLCF proxy](https://docs.olcf.ornl.gov/software/analytics/pytorch_frontier.html#proxy-settings).

## Files

| File | Purpose |
|---|---|
| `probe.py` | the benchmark |
| `env.sh` | checks the S3 keys in the shell and sets the options Ceph-based stores need |
| `slurm/<site>.sbatch` | runs the probe on one compute node of Snellius, LUMI or Frontier |
| `plot.py` | plots results and prints a markdown table |
| `results/` | one JSON per run |
