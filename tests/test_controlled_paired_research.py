"""Run bounded synthetic controlled and paired checks in the root suite."""
from pathlib import Path
import subprocess
import sys
import unittest


class ControlledPairedResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = [
            "test_paired_yoked_bounds", "test_controlled_equivalence_probe",
            "test_sdt_missingness_bounds", "test_sensor_drive_equivalence",
        ]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
