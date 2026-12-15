import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from detector_position_mass_scan import (
    RESULT_FIELDS,
    main,
    record_result,
    run_point,
)


class DetectorPositionMassScanTests(unittest.TestCase):
    def test_single_point_validates_mass_limit_and_position(self):
        for point in (("135", "0"), ("30", "1.5")):
            with self.subTest(point=point), patch(
                "sys.argv",
                ["detector_position_mass_scan.py", "--point", *point],
            ):
                with self.assertRaises(ValueError):
                    main()

    def test_record_result_upserts_points_and_sorts_rows(self):
        with tempfile.TemporaryDirectory() as output_dir:
            result_path = Path(output_dir) / "position_mass_scan.csv"
            first_row = dict(zip(RESULT_FIELDS, ("30", "10", "2.0", "12.5")))
            second_row = dict(zip(RESULT_FIELDS, ("40", "13.333", "3.0", "8")))

            record_result(result_path, second_row)
            record_result(result_path, first_row)
            updated_first_row = {
                **first_row,
                "predicted_events": "13",
            }
            record_result(result_path, updated_first_row)

            with result_path.open(newline="", encoding="utf-8") as csv_file:
                rows = list(csv.DictReader(csv_file))

        self.assertEqual(rows, [updated_first_row, second_row])

    def test_run_point_sets_mass_ratio_and_detector_position(self):
        with tempfile.TemporaryDirectory() as output_dir:
            def simulate(command, cwd, **kwargs):
                card = (Path(cwd) / command[1]).read_text(encoding="utf-8")
                self.assertIn("dark_photon_mass 0.03\n", card)
                self.assertIn("dark_matter_mass 0.01\n", card)
                self.assertIn("x-position 2\n", card)
                self.assertIn(
                    f"output_file {output_dir}/mDP_30MeV/x_2p0m/events.dat\n",
                    card,
                )
                return subprocess.CompletedProcess(
                    command,
                    0,
                    stdout="Predicted number of signal events = 12.5\n",
                    stderr="",
                )

            with patch(
                "detector_position_mass_scan.subprocess.run",
                side_effect=simulate,
            ):
                result = run_point(
                    30,
                    2,
                    Path(output_dir),
                    Path("mock-bdnmc"),
                )

        self.assertEqual(
            result,
            {
                "mass_dp_mev": "30",
                "mass_dm_mev": "10",
                "x_position_m": "2.0",
                "predicted_events": "12.5",
            },
        )


if __name__ == "__main__":
    unittest.main()
