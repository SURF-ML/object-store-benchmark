#!/bin/bash
#SBATCH --partition=batch
#SBATCH --nodes=1
#SBATCH --job-name=osb-probe
#SBATCH --ntasks=1
#SBATCH --export=ALL
#SBATCH --time=00:20:00
#SBATCH --output=slurm-probe-%j.out
# Usage (from the repo root, in the shell that holds the keys, see INSTALL.md):
#   (python must have boto3, e.g. an activated venv)
#   sbatch -A <proj> slurm/frontier.sbatch s3://<bucket>/<object>
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
URL=${1:?usage: sbatch slurm/<site>.sbatch s3://<bucket>/<object> [probe.py options]}
source env.sh
# Frontier compute nodes reach the internet only through the OLCF proxy
export https_proxy=http://proxy.ccs.ornl.gov:3128/ http_proxy=http://proxy.ccs.ornl.gov:3128/
export no_proxy=localhost,127.0.0.0/8,*.ccs.ornl.gov
export SITE=${SITE:-frontier}
python probe.py "$URL" "${@:2}"   # extra arguments go to probe.py
