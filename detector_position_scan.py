#!/usr/bin/env python3

import argparse
import csv
import os
import re
import subprocess
import tempfile
from pathlib import Path

from Parameter_Card_Generator import update_param


ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "parameter_template_dune_ndlar.dat"
X_POSITIONS_M = tuple(float(x) for x in range(31)) + (30.5,)
RESULT_FIELDS = ("x_position_m", "predicted_events")


def parse_predicted_events(output):
    match = re.search(
        r"^Predicted number of signal events =\s*([^\s]+)",
        output,
        re.MULTILINE,
    )
    if match is None:
        raise ValueError("Simulation output did not include a predicted event count.")
    return float(match.group(1))


def position_tag(x_position):
    return f"x_{x_position:.1f}".replace(".", "p") + "m"


def run_position(x_position, output_root, executable):
    tag = position_tag(x_position)
    point_dir = output_root / tag
    point_dir.mkdir(parents=True, exist_ok=True)

    replacements = {
        "x-position": x_position,
        "output_file": str(point_dir / "events.dat"),
        "summary_file": str(point_dir / "summary.dat"),
    }
    with TEMPLATE.open(encoding="utf-8") as template_file:
        lines = update_param(template_file.readlines(), replacements)

    if not any(line.split()[:1] == ["x-position"] for line in lines):
        raise ValueError(f"{TEMPLATE} has no x-position parameter.")

    card_directory = ROOT / "Cards"
    card_directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".dat",
        prefix=f".detector_position_{tag}_",
        dir=card_directory,
        delete=False,
    ) as card_file:
        card_path = Path(card_file.name)
        card_file.writelines(lines)

    try:
        process = subprocess.run(
            [str(executable), str(card_path.relative_to(ROOT))],
            cwd=ROOT,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            f"Simulation failed at x={x_position:g} m:\n"
            f"{error.stdout}{error.stderr}"
        ) from error
    finally:
        card_path.unlink(missing_ok=True)

    return {
        "x_position_m": format(x_position, ".1f"),
        "predicted_events": format(parse_predicted_events(process.stdout), ".12g"),
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description="Scan DUNE ND-LAr positions from on-axis to 30.5 m off-axis."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "Events" / "detector_position_scan",
        help="Directory for per-position event files, summaries, and CSV results.",
    )
    parser.add_argument(
        "--executable",
        type=Path,
        default=Path(
            os.environ.get("BDNMC_EXECUTABLE", str(ROOT / "bin" / "BDNMC"))
        ),
        help="BdNMC executable (default: BDNMC_EXECUTABLE or bin/BDNMC).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List scan positions without running simulations.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    if not TEMPLATE.is_file():
        raise FileNotFoundError(f"Detector template not found: {TEMPLATE}")

    if args.dry_run:
        print(f"Planned {len(X_POSITIONS_M)} positions (m):")
        print(", ".join(format(x, ".1f") for x in X_POSITIONS_M))
        return

    executable = args.executable
    if not executable.is_absolute():
        executable = (ROOT / executable).resolve()
    if not executable.is_file():
        raise FileNotFoundError(f"BdNMC executable not found: {executable}")
    if not os.access(executable, os.X_OK):
        raise PermissionError(f"BdNMC executable is not executable: {executable}")

    output_root = args.output_dir.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    results_path = output_root / "position_scan.csv"
    with results_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for index, x_position in enumerate(X_POSITIONS_M, start=1):
            row = run_position(x_position, output_root, executable)
            writer.writerow(row)
            csv_file.flush()
            print(
                f"[{index}/{len(X_POSITIONS_M)}] x={x_position:g} m: "
                f"{row['predicted_events']} predicted events"
            )

    print(f"Scan results written to {results_path}")


if __name__ == "__main__":
    main()
