#!/bin/bash

#SBATCH --time=2:00:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=1
#SBATCH --partition=standard
#SBATCH --mem-per-cpu=1G
#SBATCH --job-name=DUNEMassPos
#SBATCH --output=%x_%A_%a.out
#SBATCH --error=%x_%A_%a.err
#SBATCH --account=ldmxuva
#SBATCH --array=0-415%16
#SBATCH --mail-user=zxk4gs@virginia.edu
#SBATCH --mail-type=ALL

set -euo pipefail

TASK_ID="${SLURM_ARRAY_TASK_ID:-0}"
if [[ ! "$TASK_ID" =~ ^[0-9]+$ ]] || (( TASK_ID >= 416 )); then
    echo "SLURM_ARRAY_TASK_ID must be between 0 and 415." >&2
    exit 1
fi

POSITIONS_PER_MASS=32
MASS_INDEX=$((TASK_ID / POSITIONS_PER_MASS))
POSITION_INDEX=$((TASK_ID % POSITIONS_PER_MASS))
MASS_MEV=$((10 + 10 * MASS_INDEX))
if (( POSITION_INDEX == 31 )); then
    X_POSITION_M=30.5
else
    X_POSITION_M="$POSITION_INDEX"
fi
OUTPUT_DIR="Events/detector_position_mass_array"

if [[ "${DRY_RUN:-0}" == "1" ]]; then
    printf 'task=%s mDP=%s MeV x=%s m output=%s\n' \
        "$TASK_ID" "$MASS_MEV" "$X_POSITION_M" "$OUTPUT_DIR"
    exit 0
fi

if [[ -z "${SLURM_SUBMIT_DIR:-}" ]]; then
    echo "Submit this script with sbatch from the repository root." >&2
    exit 1
fi

cd "$SLURM_SUBMIT_DIR"

if [[ -n "${PYTHON_MODULE:-}" ]]; then
    if ! command -v module >/dev/null 2>&1; then
        echo "PYTHON_MODULE was set, but 'module' is not available." >&2
        exit 1
    fi
    module load "$PYTHON_MODULE"
fi

if [[ ! -x build/main ]]; then
    echo "build/main is missing; build it once in a Rivanna compute session before submission." >&2
    exit 1
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "Python executable '$PYTHON_BIN' is not available in the job environment." >&2
    exit 1
fi

export BDNMC_EXECUTABLE="$PWD/build/main"
"$PYTHON_BIN" detector_position_mass_scan.py \
    --point "$MASS_MEV" "$X_POSITION_M" \
    --output-dir "$OUTPUT_DIR"
