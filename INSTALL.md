# Install

You need two things: **keys for a store** and **Python with boto3** on the site you test from.

```bash
git clone https://github.com/SURF-ML/object-store-benchmark.git && cd object-store-benchmark
```

## Stores

### SURF Object Store (via SRAM)

1. Get an account in [SRAM](https://sram.surf.nl) and a role in the collaboration that owns the bucket
   (ask the project admin).
2. Install the SURF client [sram-s3-cli](https://github.com/sara-nl/sram-s3-cli) once:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/sara-nl/sram-s3-cli/main/install.sh | bash
   source ~/.bashrc
   ```
3. Get keys (valid for at most 12 h; they live in this shell only):
   ```bash
   srams3 --duration 12h      # open the printed URL, log in with SRAM, pick your target
   source env.sh              # should print "credentials valid for ... minutes"
   ```

The member role is read-only, which is enough for the probe. Uploading a test object needs the `s3admin` role.
Endpoint: `https://objectstore.surf.nl`.

### LUMI-O

1. Create keys for your LUMI project at [auth.lumidata.eu](https://auth.lumidata.eu)
   ([LUMI-O docs](https://docs.lumi-supercomputer.eu/storage/lumio/)).
2. Put them in the shell:
   - **On LUMI:** `module load lumio && lumio-conf` makes an rclone remote, then
     ```bash
     export S3_RCLONE_REMOTE=lumi-<project>-private
     source env.sh
     ```
   - **Anywhere else:**
     ```bash
     export AWS_ENDPOINT_URL=https://lumidata.eu AWS_REGION=us-east-1
     export AWS_ACCESS_KEY_ID=<key> AWS_SECRET_ACCESS_KEY=<secret>
     source env.sh
     ```

Before switching stores, clear the old keys:
`unset S3_RCLONE_REMOTE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_ENDPOINT_URL AWS_REGION`.

### Test object

Use an object of at least 4 GB. To make one (needs write access):

```bash
head -c 8G /dev/urandom | rclone rcat objstore:<bucket>/probe/random-8g.bin   # objstore: is set up by env.sh
```

Check that you can read it (prints the size in bytes):

```bash
python -c "import boto3; print(boto3.client('s3').head_object(Bucket='<bucket>', Key='probe/random-8g.bin')['ContentLength'])"
```

## Python

The scripts run with plain `python`. It needs `boto3` (and `matplotlib` for `plot.py`):

```bash
python -c "import boto3, matplotlib"
```

If that fails, make a venv with [uv](https://docs.astral.sh/uv/) (install uv with
`curl -LsSf https://astral.sh/uv/install.sh | sh`):

```bash
uv venv && source .venv/bin/activate && uv pip install -r requirements.txt
```

Activate it (`source .venv/bin/activate`) in every new shell. Jobs use the `python` of the shell that runs `sbatch`.

## Sites

Get keys in the shell, then `sbatch` from the repo root. Slurm passes the keys and `python` from your shell to the job.

### Snellius (SURF)

```bash
sbatch slurm/snellius.sbatch s3://<bucket>/<object>
```

[Snellius docs](https://servicedesk.surf.nl/wiki/spaces/WIKI/pages/74227835/Generic+usage+guides)

### LUMI

```bash
sbatch -A project_<id> slurm/lumi.sbatch s3://<bucket>/<object>
```

[LUMI docs](https://docs.lumi-supercomputer.eu)

### Frontier (OLCF)

```bash
sbatch -A <proj> slurm/frontier.sbatch s3://<bucket>/<object>       # compute node, via the proxy
```

Compute nodes reach the internet only through the OLCF proxy, which `slurm/frontier.sbatch` sets
([OLCF docs](https://docs.olcf.ornl.gov/software/analytics/pytorch_frontier.html#proxy-settings)).
The login and [data transfer nodes](https://docs.olcf.ornl.gov/systems/dtn_user_guide.html) have direct access;
run the probe there without Slurm:

```bash
SITE=frontier-dtn python probe.py s3://<bucket>/<object>
```

[Frontier user guide](https://docs.olcf.ornl.gov/systems/frontier_user_guide.html)
