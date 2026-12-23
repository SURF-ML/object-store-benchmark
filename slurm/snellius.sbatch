#!/bin/bash
#SBATCH --partition=genoa
#SBATCH --cpus-per-task=24
#SBATCH --job-name=osb-probe
#SBATCH --ntasks=1
#SBATCH --export=ALL
#SBATCH --time=00:20:00
#SBATCH --output=slurm-probe-%j.out
# Usage (from the repo root, in the shell that holds the keys, see INSTALL.md):
#   (python must have boto3, e.g. an activated venv)
#   sbatch slurm/snellius.sbatch s3://<bucket>/<object>
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
URL=${1:?usage: sbatch slurm/<site>.sbatch s3://<bucket>/<object> [probe.py options]}
source env.sh
export SITE=${SITE:-snellius}
python probe.py "$URL" "${@:2}"   # extra arguments go to probe.py
