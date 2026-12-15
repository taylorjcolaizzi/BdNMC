#!/bin/bash

#SBATCH --time=12:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --job-name=BDNMCPosMassGPU
#SBATCH --output=BDNMCPosMassGPU_%j.out
#SBATCH --error=BDNMCPosMassGPU_%j.err

set -euo pipefail

GPU_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$GPU_DIR"

if [[ ! -x .venv/bin/python ]]; then
    echo "gpu/.venv/bin/python is missing; install the GPU port environment first." >&2
    exit 1
fi

exec .venv/bin/python detector_position_mass_scan.py --require-gpu "$@"
