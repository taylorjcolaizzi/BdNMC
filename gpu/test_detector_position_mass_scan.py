import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

GPU_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GPU_ROOT))

import detector_position_mass_scan as scan  # noqa: E402


class DetectorPositionMassScanTests(unittest.TestCase):
    def test_scan_points_group_masses_by_detector_position(self):
        points = scan.scan_points((20, 40))

        self.assertEqual(len(points), 64)
        self.assertEqual(points[:2], [(20, 0.0), (40, 0.0)])
        self.assertEqual(points[2:4], [(20, 1.0), (40, 1.0)])
        self.assertEqual(points[-2:], [(20, 30.5), (40, 30.5)])

    def test_write_card_updates_mass_ratio_and_position(self):
        with tempfile.TemporaryDirectory() as directory:
            card_path = Path(directory) / "point.dat"
            scan.write_card(scan.TEMPLATE, 30, 2.5, card_path)
            card = parse_parameters(card_path)

        self.assertEqual(float(card["dark_photon_mass"]), 0.03)
        self.assertEqual(float(card["dark_matter_mass"]), 0.01)
        self.assertEqual(float(card["x-position"]), 2.5)

    def test_record_result_replaces_a_completed_point(self):
        with tempfile.TemporaryDirectory() as directory:
            result_path = Path(directory) / "position_mass_scan.csv"
            row = {field: "1" for field in scan.RESULT_FIELDS}
            row.update(
                mass_dp_mev="30",
                x_position_m="2.0",
                predicted_events="12",
            )
            scan.record_result(result_path, row)
            updated = {**row, "predicted_events": "13"}
            scan.record_result(result_path, updated)

            with result_path.open(newline="", encoding="utf-8") as csv_file:
                rows = list(csv.DictReader(csv_file))

        self.assertEqual(rows, [updated])

    def test_main_records_one_point_and_run_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory)

            def fake_run(card_path, n_trials, **kwargs):
                card = parse_parameters(card_path)
                self.assertEqual(float(card["dark_photon_mass"]), 0.03)
                self.assertEqual(float(card["dark_matter_mass"]), 0.01)
                self.assertEqual(card["x-position"], "2")
                self.assertEqual(n_trials, 123)
                return {
                    "se": 12.5,
                    "se_weighted": 13.0,
                    "trials": n_trials,
                    "n_hits": 9,
                    "accepted": 5,
                    "cap": 1024,
                    "pmax": 0.25,
                }

            def fake_load_port():
                pipeline = SimpleNamespace(
                    PARENT_SAMPLERS=("stock", "envelope"),
                    run=fake_run,
                )
                jax = SimpleNamespace(
                    __version__="test",
                    default_backend=lambda: "cpu",
                    devices=lambda: [SimpleNamespace(device_kind="test CPU")],
                )
                return (
                    jax,
                    SimpleNamespace(PRECISION="float32"),
                    None,
                    pipeline,
                    SimpleNamespace(BLOCK=65536),
                    [],
                )

            with (
                patch(
                    "sys.argv",
                    [
                        "detector_position_mass_scan.py",
                        "--point",
                        "30",
                        "2",
                        "--trials",
                        "123",
                        "--output-dir",
                        str(output_dir),
                    ],
                ),
                patch.object(scan, "load_port", side_effect=fake_load_port),
            ):
                scan.main()

            with (output_dir / "position_mass_scan.csv").open(
                newline="", encoding="utf-8"
            ) as csv_file:
                rows = list(csv.DictReader(csv_file))
            metadata = json.loads(
                (output_dir / "position_mass_scan.json").read_text(
                    encoding="utf-8"
                )
            )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["predicted_events"], "12.5")
        self.assertEqual(rows[0]["weighted_predicted_events"], "13")
        self.assertEqual(rows[0]["x_position_m"], "2.0")
        self.assertEqual(metadata["n_points"], 1)
        self.assertEqual(metadata["backend"], "cpu")


def parse_parameters(path):
    return {
        fields[0]: fields[1]
        for line in path.read_text(encoding="utf-8").splitlines()
        if (fields := line.split(None, 1)) and not fields[0].startswith("#")
        and len(fields) == 2
    }


if __name__ == "__main__":
    unittest.main()
