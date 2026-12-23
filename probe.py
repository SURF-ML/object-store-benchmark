#!/usr/bin/env python3
"""Can this node reach the object store, and how fast is it?

  python probe.py s3://<bucket>/<object of a few GB> [--out results/x.json]

1. reachability: DNS + TCP connect to the endpoint, or to the proxy if https_proxy is set
2. latency:      50 sequential 4 KiB ranged GETs at random offsets
3. request rate: random 16 KiB GETs, back to back for --seconds per concurrency level;
                 every request slower than 1 s is logged with its time (UTC) and server address
4. bandwidth:    64 MiB ranged GETs at the same concurrency levels (--bandwidth-gb per level)

Read-only: nothing is written to the store or to local disk except the result JSON.
Needs only boto3. Keys and endpoint come from the AWS_* environment variables (see env.sh).
"""
import argparse
import json
import os
import random
import socket
import threading
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import boto3
from botocore.config import Config

STORES = {"objectstore.surf.nl": "surf", "lumidata.eu": "lumio"}

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("url", help="s3://bucket/key of an object of at least --bandwidth-gb")
p.add_argument("--concurrency", default="1,8,32,128")
p.add_argument("--seconds", type=float, default=30, help="duration of each request-rate step")
p.add_argument("--bandwidth-gb", type=float, default=4.0, help="bytes to download per bandwidth step")
p.add_argument("--seed", type=int, default=int(os.environ.get("SLURM_JOB_ID") or time.time()),
               help="picks the read offsets; differs per run by default, so a rerun does not hit the store's cache")
p.add_argument("--out", help="default: results/<site>_<store>[_proxy]_<seed>.json")
a = p.parse_args()
conc = [int(c) for c in a.concurrency.split(",")]

endpoint = os.environ.get("AWS_ENDPOINT_URL", "https://s3.amazonaws.com")
proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or None
ep = urlparse(endpoint)
site = os.environ.get("SITE") or socket.gethostname().split(".")[0]
store = STORES.get(ep.hostname, ep.hostname)
out = a.out or f"results/{site}_{store}{'_proxy' if proxy else ''}_{a.seed}.json"
res = {"host": socket.gethostname(), "site": site, "store": store, "url": a.url, "endpoint": endpoint,
       "proxy": proxy, "seed": a.seed, "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q / 100 * len(xs)))]


# 1. reachability: the first hop is the proxy when there is one ---------------------------
hop = urlparse(proxy) if proxy else ep
port = hop.port or (443 if hop.scheme == "https" else 80)
try:
    t = time.perf_counter()
    addr = socket.getaddrinfo(hop.hostname, port, proto=socket.IPPROTO_TCP)[0][4][0]
    t_dns = time.perf_counter() - t
    t = time.perf_counter()
    socket.create_connection((hop.hostname, port), timeout=5).close()
    t_tcp = time.perf_counter() - t
except OSError as e:
    print(f"BLOCKED: cannot reach {hop.hostname}:{port} from {res['host']}: {e}")
    raise SystemExit(2)
res["reach"] = {"addr": addr, "dns_ms": t_dns * 1e3, "tcp_connect_ms": t_tcp * 1e3}
print(f"reachable: {hop.hostname} ({addr}){' [proxy]' if proxy else ''} "
      f"dns {t_dns*1e3:.1f} ms, tcp connect {t_tcp*1e3:.1f} ms")

# boto3 picks up https_proxy itself
s3 = boto3.client("s3", config=Config(max_pool_connections=max(conc), retries={"mode": "standard", "max_attempts": 10}))
u = urlparse(a.url)
bucket, key = u.netloc, u.path.lstrip("/")
size = s3.head_object(Bucket=bucket, Key=key)["ContentLength"]
res["object_bytes"] = size
print(f"object: {a.url} {size/1e9:.2f} GB")
rnd = random.Random(a.seed)


slow, by_ip, lock = [], {}, threading.Lock()


def peer(r):
    """Address of the server that answered: the store's gateway, or the proxy if there is one."""
    try:
        return r["Body"]._raw_stream._connection.sock.getpeername()[0]
    except Exception:  # noqa: BLE001 - internals of urllib3; logging only
        return None


def get(off, n, retries=None, step=None):
    """One ranged GET; the bytes are counted and dropped. With step set, it is logged per gateway."""
    t_wall, t = time.time(), time.perf_counter()
    r = s3.get_object(Bucket=bucket, Key=key, Range=f"bytes={off}-{off+n-1}")
    ip = peer(r)
    got = 0
    while chunk := r["Body"].read(8 * 2**20):
        got += len(chunk)
    assert got == n, (got, n)
    if retries is not None:
        retries.append(r["ResponseMetadata"].get("RetryAttempts", 0))
    dt = time.perf_counter() - t
    if step is not None:
        with lock:
            g = by_ip.setdefault(ip, {"requests": 0, "slow_gt_1s": 0})
            g["requests"] += 1
            if dt > 1:
                g["slow_gt_1s"] += 1
                slow.append({"utc": datetime.fromtimestamp(t_wall, timezone.utc).isoformat(timespec="milliseconds"),
                             "ms": round(dt * 1e3), "ip": ip, "step": step})
    return dt


def closed_loop(c, seconds, n):
    """c threads issue random n-byte GETs back to back until the deadline."""
    lat, retries, errors = [], [], []
    deadline = time.perf_counter() + seconds

    def worker(i):
        r = random.Random(f"{a.seed}-{c}-{i}")  # fresh offsets per run, step and thread
        while time.perf_counter() < deadline:
            try:
                lat.append(get(r.randrange(size - n), n, retries, step=f"{n // 1024} KiB x{c}") * 1e3)
            except Exception as e:  # noqa: BLE001 - count it, keep going
                errors.append(type(e).__name__)

    t = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(c)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    return lat, retries, errors, time.perf_counter() - t


# 2. latency --------------------------------------------------------------------------------
lat = [get(rnd.randrange(size - 4096), 4096, step="4 KiB x1") * 1e3 for _ in range(50)]
res["latency_ms"] = {"p50": pct(lat, 50), "p90": pct(lat, 90), "p99": pct(lat, 99), "max": max(lat)}
print("latency 4 KiB GET (ms): p50 {p50:.1f}  p90 {p90:.1f}  p99 {p99:.1f}  max {max:.1f}".format(**res["latency_ms"]))

# 3. request rate ---------------------------------------------------------------------------
res["small_reads"] = []
print(f"random 16 KiB GETs, {a.seconds:.0f} s per step:")
for c in conc:
    lat, retries, errors, wall = closed_loop(c, a.seconds, 16384)
    r = {"concurrency": c, "requests": len(lat), "req_per_s": len(lat) / wall, "p50_ms": pct(lat, 50),
         "p90_ms": pct(lat, 90), "p99_ms": pct(lat, 99), "max_ms": max(lat),
         "slow_gt_1s_pct": 100 * sum(x > 1000 for x in lat) / len(lat),
         "retried_pct": 100 * sum(x > 0 for x in retries) / len(retries), "errors": len(errors),
         "error_types": sorted(set(errors))}
    res["small_reads"].append(r)
    print("  concurrency {concurrency:4d}: {req_per_s:6.0f} req/s  p50 {p50_ms:5.1f}  p90 {p90_ms:6.1f}  "
          "p99 {p99_ms:7.1f}  max {max_ms:7.0f} ms   >1s {slow_gt_1s_pct:4.1f}%  retried {retried_pct:4.1f}%  "
          "errors {errors} {error_types}".format(**r))

# slow requests per gateway -----------------------------------------------------------------
res["by_ip"] = by_ip
res["slow_requests"] = sorted(slow, key=lambda x: x["utc"])
print("per server" + (" (the proxy hides the gateway)" if proxy else "") + ":")
for ip, g in sorted(by_ip.items(), key=lambda kv: str(kv[0])):
    print(f"  {ip}: {g['requests']} requests, {g['slow_gt_1s']} slower than 1 s")
for x in res["slow_requests"][:20]:
    print(f"  slow: {x['utc']}  {x['ms']:5d} ms  {x['ip']}  {x['step']}")
if len(slow) > 20:
    print(f"  ... {len(slow) - 20} more in the JSON")

# 4. bandwidth ------------------------------------------------------------------------------
part = 64 * 2**20
n_parts = max(1, min(size // part, int(a.bandwidth_gb * 1e9) // part))
if size // part < int(a.bandwidth_gb * 1e9) // part:
    print(f"note: object is only {size/1e9:.2f} GB, so each bandwidth step reads {n_parts} parts; numbers are rough")
res["bandwidth"] = []
print(f"bandwidth, {n_parts} x 64 MiB ranges:")
for c in conc:
    offs = rnd.sample(range(size // part), n_parts)
    with ThreadPoolExecutor(c) as ex:
        t = time.perf_counter()
        list(ex.map(lambda i: get(i * part, part), offs))
        wall = time.perf_counter() - t
    r = {"concurrency": c, "parts": n_parts, "GB_per_s": n_parts * part / wall / 1e9}
    res["bandwidth"].append(r)
    print("  concurrency {concurrency:4d}: {GB_per_s:6.2f} GB/s".format(**r))

res["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
Path(out).parent.mkdir(parents=True, exist_ok=True)
Path(out).write_text(json.dumps(res, indent=1))
print("wrote", out)
