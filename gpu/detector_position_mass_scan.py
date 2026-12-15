#!/usr/bin/env python3
"""Batch the DUNE ND-LAr detector-position and dark-photon-mass scan on the JAX port.

Usage: python detector_position_mass_scan.py [--trials N] [--batch N] [--masses-mev ...]
       [--point MASS_MEV X_POSITION_M] [--write-hdf5] [--dry-run]
"""
import argparse
import csv
import fcntl
import json
import math
import re
import sys
import tempfile
import time
from pathlib import Path

T_START = time.perf_counter()
ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "parameter_template_dune_ndlar.dat"
X_POSITIONS_M = tuple(float(x) for x in range(31)) + (30.5,)
DEFAULT_MASSES_MEV = tuple(range(10, 131, 10))
PI0_MASS_MEV = 134.9766
PARENT_SAMPLERS = ("stock", "envelope")
RESULT_FIELDS = (
    "mass_dp_mev",
    "mass_dm_mev",
    "x_position_m",
    "predicted_events",
    "weighted_predicted_events",
    "trials",
    "hits",
    "accepted",
    "cap",
    "pmax",
    "wall_s",
    "compiles",
    "compile_s",
)

sys.path.insert(0, str(ROOT / "src"))


def scan_points(masses, point=None):
    if point is not None:
        return [(point[0], point[1])]
    # Keep one detector geometry active while varying runtime mass inputs to reuse its compiled kernel.
    return [(mass, x_position) for x_position in X_POSITIONS_M for mass in masses]


def write_card(template, mass_dp_mev, x_position, path):
    replacements = {
        "dark_photon_mass": format(mass_dp_mev / 1000.0, ".12g"),
        "dark_matter_mass": format(mass_dp_mev / 3000.0, ".12g"),
        "x-position": format(x_position, ".12g"),
    }
    counts = {key: 0 for key in replacements}
    lines = []
    for line in template.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        key = stripped.split(None, 1)[0]
        if key not in replacements:
            lines.append(line)
            continue
        match = re.match(r"^(\s*)" + re.escape(key) + r"(\s+)\S+(.*)$", line)
        if match is None:
            raise ValueError(f"Malformed {key} parameter in {template}")
        indent, separator, suffix = match.groups()
        lines.append(f"{indent}{key}{separator}{replacements[key]}{suffix}")
        counts[key] += 1

    invalid = [key for key, count in counts.items() if count != 1]
    if invalid:
        raise ValueError(
            f"{template} must contain each scan parameter exactly once: "
            + ", ".join(invalid)
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def load_port():
    import jax
    import bdnmc_jax
    from bdnmc_jax import output, pipeline, rng

    compiles = []
    jax.monitoring.register_event_duration_secs_listener(
        lambda event, secs, **kw: compiles.append(secs)
        if event == "/jax/core/compile/backend_compile_duration"
        else None
    )
    return jax, bdnmc_jax, output, pipeline, rng, compiles


def record_result(path, row):
    with path.open("a+", newline="", encoding="utf-8") as csv_file:
        fcntl.flock(csv_file.fileno(), fcntl.LOCK_EX)
        csv_file.seek(0)
        reader = csv.DictReader(csv_file)
        if reader.fieldnames not in (None, list(RESULT_FIELDS)):
            raise ValueError(f"{path} has an unexpected CSV header.")
        rows = list(reader)
        point_key = (row["mass_dp_mev"], row["x_position_m"])
        rows = [
            existing
            for existing in rows
            if (existing["mass_dp_mev"], existing["x_position_m"]) != point_key
        ]
        rows.append(row)
        rows.sort(
            key=lambda result: (
                float(result["mass_dp_mev"]),
                float(result["x_position_m"]),
            )
        )
        csv_file.seek(0)
        csv_file.truncate()
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
        csv_file.flush()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--masses-mev",
        type=float,
        nargs="+",
        default=DEFAULT_MASSES_MEV,
        help="Dark-photon masses in MeV (default: 10–130 in 10 MeV steps).",
    )
    parser.add_argument(
        "--trials",
        type=int,
        default=1 << 20,
        help="Fixed production trials per mass/position point (default: 1048576).",
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=64,
        help="JAX blocks per device call (default: 64).",
    )
    parser.add_argument(
        "--cap",
        type=int,
        default=1024,
        help="Starting candidate rows per block; doubled automatically if needed.",
    )
    parser.add_argument(
        "--parent-sampler",
        choices=PARENT_SAMPLERS,
        default="stock",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "validation" / "out" / "detector_position_mass_scan",
        help="Directory for CSV results, metadata, and optional HDF5 files.",
    )
    run_mode = parser.add_mutually_exclusive_group()
    run_mode.add_argument(
        "--point",
        type=float,
        nargs=2,
        metavar=("MASS_MEV", "X_POSITION_M"),
        help="Run one point, for a quick smoke test.",
    )
    run_mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the planned grid without running simulations.",
    )
    parser.add_argument(
        "--write-hdf5",
        action="store_true",
        help="Write accepted events for each point to HDF5 (requires h5py).",
    )
    parser.add_argument(
        "--require-gpu",
        action="store_true",
        help="Fail unless JAX selected a GPU backend.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    if not TEMPLATE.is_file():
        raise FileNotFoundError(f"Detector template not found: {TEMPLATE}")
    if args.trials <= 0 or args.batch <= 0 or args.cap <= 0:
        raise ValueError("--trials, --batch, and --cap must be positive.")

    masses = sorted(set(args.masses_mev))
    if args.point is not None:
        mass, x_position = args.point
        masses = [mass]
        if not math.isfinite(x_position) or x_position not in X_POSITIONS_M:
            raise ValueError(
                "The x position must be one of the configured detector scan positions."
            )
    if any(not math.isfinite(mass) or mass <= 0 for mass in masses):
        raise ValueError("All dark-photon masses must be finite and positive.")
    if any(mass >= PI0_MASS_MEV for mass in masses):
        raise ValueError(
            "The detector template uses pi0_decay, so dark-photon masses must "
            f"be below {PI0_MASS_MEV:g} MeV."
        )
    points = scan_points(masses, args.point)
    if args.dry_run:
        print(
            f"Planned {len(masses)} masses x "
            f"{1 if args.point is not None else len(X_POSITIONS_M)} positions "
            f"= {len(points)} simulations."
        )
        print("Dark-photon masses (MeV): " + ", ".join(map(str, masses)))
        if args.point is None:
            print(
                "Detector x positions (m): "
                + ", ".join(format(x, ".1f") for x in X_POSITIONS_M)
            )
        print("Dark-matter mass: mDP / 3")
        return
    jax, bdnmc_jax, output, pipeline, rng, compiles = load_port()
    if args.require_gpu and jax.default_backend() != "gpu":
        raise RuntimeError(
            f"--require-gpu was set, but JAX selected {jax.default_backend()!r}."
        )
    batch = min(args.batch, math.ceil(args.trials / rng.BLOCK))

    output_root = args.output_dir.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    results_path = output_root / "position_mass_scan.csv"
    point_results = []
    with tempfile.TemporaryDirectory(prefix=".scan-cards-", dir=output_root) as card_dir:
        card_dir = Path(card_dir)
        for index, (mass_dp_mev, x_position) in enumerate(points, start=1):
            mass_dir = f"mDP_{format(mass_dp_mev, '.12g').replace('.', 'p')}MeV"
            position_dir = f"x_{x_position:.1f}".replace(".", "p") + "m"
            point_dir = output_root / mass_dir / position_dir
            card_path = card_dir / f"point_{index:04d}.dat"
            write_card(TEMPLATE, mass_dp_mev, x_position, card_path)
            t0, c0 = time.perf_counter(), len(compiles)
            if args.write_hdf5:
                point_dir.mkdir(parents=True, exist_ok=True)
                res = pipeline.events(
                    card_path,
                    args.trials,
                    batch=batch,
                    cap=args.cap,
                    parent_sampler=args.parent_sampler,
                    stream=True,
                )
                output.write_hdf5(
                    res,
                    point_dir / "accepted.h5",
                    extra_attrs={
                        "mass_dp_MeV": mass_dp_mev,
                        "x_position_m": x_position,
                    },
                )
            else:
                res = pipeline.run(
                    card_path,
                    args.trials,
                    batch=batch,
                    cap=args.cap,
                    parent_sampler=args.parent_sampler,
                )
            wall_s = time.perf_counter() - t0
            row = {
                "mass_dp_mev": format(mass_dp_mev, ".12g"),
                "mass_dm_mev": format(mass_dp_mev / 3.0, ".12g"),
                "x_position_m": format(x_position, ".1f"),
                "predicted_events": format(res["se"], ".12g"),
                "weighted_predicted_events": format(res["se_weighted"], ".12g"),
                "trials": str(res["trials"]),
                "hits": str(res["n_hits"]),
                "accepted": str(res["accepted"]),
                "cap": str(res["cap"]),
                "pmax": format(res["pmax"], ".12g"),
                "wall_s": format(wall_s, ".6g"),
                "compiles": str(len(compiles) - c0),
                "compile_s": format(sum(compiles[c0:]), ".6g"),
            }
            record_result(results_path, row)
            point_results.append(row)
            print(
                f"[{index}/{len(points)}] mDP={mass_dp_mev:g} MeV, "
                f"x={x_position:g} m: {row['predicted_events']} predicted events; "
                f"{wall_s:.2f} s, {row['compiles']} compiles",
                flush=True,
            )

    metadata = {
        "backend": jax.default_backend(),
        "device": jax.devices()[0].device_kind,
        "jax": jax.__version__,
        "precision": bdnmc_jax.PRECISION,
        "parent_sampler": args.parent_sampler,
        "trials": args.trials,
        "requested_batch": args.batch,
        "batch": batch,
        "starting_cap": args.cap,
        "n_points": len(points),
        "total_wall_s": time.perf_counter() - T_START,
        "compiles": len(compiles),
        "compile_s": sum(compiles),
        "results_csv": str(results_path),
        "points": point_results,
    }
    metadata_path = output_root / "position_mass_scan.json"
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(
        f"Scan complete: {len(points)} points in {metadata['total_wall_s']:.1f} s "
        f"({metadata['backend']}, {metadata['device']}, {metadata['precision']}); "
        f"{metadata['compiles']} compiles ({metadata['compile_s']:.1f} s)."
    )
    print(f"Results written to {results_path} and {metadata_path}")


if __name__ == "__main__":
    main()
