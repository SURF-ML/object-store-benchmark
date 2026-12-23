#!/bin/bash
#SBATCH --partition=small
#SBATCH --cpus-per-task=16
#SBATCH --mem=16G
#SBATCH --job-name=osb-probe
#SBATCH --ntasks=1
#SBATCH --export=ALL
#SBATCH --time=00:20:00
#SBATCH --output=slurm-probe-%j.out
# Usage (from the repo root, in the shell that holds the keys, see INSTALL.md):
#   (python must have boto3, e.g. an activated venv)
#   sbatch -A project_<id> slurm/lumi.sbatch s3://<bucket>/<object>
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
URL=${1:?usage: sbatch slurm/<site>.sbatch s3://<bucket>/<object> [probe.py options]}
source env.sh
export SITE=${SITE:-lumi}
python probe.py "$URL" "${@:2}"   # extra arguments go to probe.py
