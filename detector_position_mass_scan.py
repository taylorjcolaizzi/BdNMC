#!/usr/bin/env python3

import argparse
import csv
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

from Parameter_Card_Generator import update_param


ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "parameter_template_dune_ndlar.dat"
X_POSITIONS_M = tuple(float(x) for x in range(31)) + (30.5,)
DEFAULT_MASSES_MEV = tuple(range(10, 131, 10))
PI0_MASS_MEV = 134.9766
RESULT_FIELDS = (
    "mass_dp_mev",
    "mass_dm_mev",
    "x_position_m",
    "predicted_events",
)


def record_point_result(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerow(row)
        csv_file.flush()


def merge_point_results(output_root, results_path):
    rows = []
    for point_result in output_root.rglob("result.csv"):
        with point_result.open(newline="", encoding="utf-8") as csv_file:
            reader = csv.DictReader(csv_file)
            if reader.fieldnames != list(RESULT_FIELDS):
                raise ValueError(
                    f"{point_result} has an unexpected CSV header."
                )
            rows.extend(reader)

    rows.sort(
        key=lambda result: (
            float(result["mass_dp_mev"]),
            float(result["x_position_m"]),
        )
    )
    with results_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def parse_predicted_events(output):
    match = re.search(
        r"^Predicted number of signal events =\s*([^\s]+)",
        output,
        re.MULTILINE,
    )
    if match is None:
        raise ValueError("Simulation output did not include a predicted event count.")
    return float(match.group(1))


def mass_tag(mass_dp_mev):
    return f"mDP_{format(mass_dp_mev, '.12g')}MeV".replace(".", "p")


def position_tag(x_position):
    return f"x_{x_position:.1f}".replace(".", "p") + "m"


def run_point(mass_dp_mev, x_position, output_root, executable):
    mass_dp_gev = mass_dp_mev / 1000.0
    mass_dm_gev = mass_dp_gev / 3.0
    point_dir = output_root / mass_tag(mass_dp_mev) / position_tag(x_position)
    point_dir.mkdir(parents=True, exist_ok=True)

    replacements = {
        "dark_photon_mass": mass_dp_gev,
        "dark_matter_mass": mass_dm_gev,
        "x-position": x_position,
        "output_file": str(point_dir / "events.dat"),
        "summary_file": str(point_dir / "summary.dat"),
    }
    with TEMPLATE.open(encoding="utf-8") as template_file:
        lines = update_param(template_file.readlines(), replacements)

    required_parameters = {
        "dark_photon_mass",
        "dark_matter_mass",
        "x-position",
    }
    present_parameters = {line.split()[0] for line in lines if line.split()}
    missing_parameters = required_parameters - present_parameters
    if missing_parameters:
        raise ValueError(
            f"{TEMPLATE} is missing parameters: {', '.join(sorted(missing_parameters))}"
        )

    card_directory = ROOT / "Cards"
    card_directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".dat",
        prefix=f".detector_mass_{mass_tag(mass_dp_mev)}_{position_tag(x_position)}_",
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
            universal_newlines=True,
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            f"Simulation failed at mDP={mass_dp_mev:g} MeV, "
            f"x={x_position:g} m:\n{error.stdout}{error.stderr}"
        ) from error
    finally:
        try:
            card_path.unlink()
        except FileNotFoundError:
            pass

    return {
        "mass_dp_mev": format(mass_dp_mev, ".12g"),
        "mass_dm_mev": format(mass_dp_mev / 3.0, ".12g"),
        "x_position_m": format(x_position, ".1f"),
        "predicted_events": format(parse_predicted_events(process.stdout), ".12g"),
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Scan DUNE ND-LAr detector positions and dark-photon masses "
            "using mDM = mDP / 3."
        )
    )
    parser.add_argument(
        "--masses-mev",
        type=float,
        nargs="+",
        default=DEFAULT_MASSES_MEV,
        help=(
            "Dark-photon masses in MeV (default: 10–130 in 10 MeV steps; "
            "the template uses pi0_decay)."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "Events" / "detector_position_mass_scan",
        help="Directory for per-point event files, summaries, and CSV results.",
    )
    parser.add_argument(
        "--executable",
        type=Path,
        default=Path(os.environ.get("BDNMC_EXECUTABLE", str(ROOT / "bin" / "BDNMC"))),
        help="BdNMC executable (default: BDNMC_EXECUTABLE or bin/BDNMC).",
    )
    run_mode = parser.add_mutually_exclusive_group()
    run_mode.add_argument(
        "--point",
        type=float,
        nargs=2,
        metavar=("MASS_MEV", "X_POSITION_M"),
        help="Run one mass/position point (for use by the Slurm array launcher).",
    )
    run_mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the planned mass and position grid without running simulations.",
    )
    parser.add_argument(
        "--merge-results",
        action="store_true",
        help="Merge per-point result.csv files without running simulations.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    if not TEMPLATE.is_file():
        raise FileNotFoundError(f"Detector template not found: {TEMPLATE}")

    masses = (
        [args.point[0]]
        if args.point is not None
        else sorted(set(args.masses_mev))
    )
    if any(not math.isfinite(mass) or mass <= 0 for mass in masses):
        raise ValueError("All dark-photon masses must be finite and positive.")
    if any(mass >= PI0_MASS_MEV for mass in masses):
        raise ValueError(
            "The detector template uses pi0_decay, so dark-photon masses must "
            f"be below {PI0_MASS_MEV:g} MeV."
        )

    if args.point is not None:
        mass_dp_mev, x_position = args.point
        if not math.isfinite(x_position) or x_position not in X_POSITIONS_M:
            raise ValueError(
                "The x position must be one of the configured detector scan positions."
            )

    if args.dry_run:
        print(
            f"Planned {len(masses)} masses x {len(X_POSITIONS_M)} positions "
            f"= {len(masses) * len(X_POSITIONS_M)} simulations."
        )
        print("Dark-photon masses (MeV): " + ", ".join(map(str, masses)))
        print(
            "Detector x positions (m): "
            + ", ".join(format(x, ".1f") for x in X_POSITIONS_M)
        )
        print("Dark-matter mass: mDP / 3")
        return

    output_root = args.output_dir.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    results_path = output_root / "position_mass_scan.csv"
    if args.merge_results:
        count = merge_point_results(output_root, results_path)
        print(f"Merged {count} point results into {results_path}")
        return

    executable = args.executable
    if not executable.is_absolute():
        executable = (ROOT / executable).resolve()
    if not executable.is_file():
        raise FileNotFoundError(f"BdNMC executable not found: {executable}")
    if not os.access(executable, os.X_OK):
        raise PermissionError(f"BdNMC executable is not executable: {executable}")

    if args.point is not None:
        mass_dp_mev, x_position = args.point
        row = run_point(mass_dp_mev, x_position, output_root, executable)
        point_dir = (
            output_root
            / mass_tag(mass_dp_mev)
            / position_tag(x_position)
        )
        record_point_result(point_dir / "result.csv", row)
        print(
            f"mDP={mass_dp_mev:g} MeV, x={x_position:g} m: "
            f"{row['predicted_events']} predicted events"
        )
        print(f"Point results written to {point_dir / 'result.csv'}")
        return

    total = len(masses) * len(X_POSITIONS_M)
    with results_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for index, (mass_dp_mev, x_position) in enumerate(
            ((mass, x) for mass in masses for x in X_POSITIONS_M),
            start=1,
        ):
            row = run_point(mass_dp_mev, x_position, output_root, executable)
            writer.writerow(row)
            csv_file.flush()
            print(
                f"[{index}/{total}] mDP={mass_dp_mev:g} MeV, x={x_position:g} m: "
                f"{row['predicted_events']} predicted events"
            )

    print(f"Scan results written to {results_path}")


if __name__ == "__main__":
    main()
