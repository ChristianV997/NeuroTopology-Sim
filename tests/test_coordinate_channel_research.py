"""Run the bounded coordinate and channel research fixtures."""
from pathlib import Path
import subprocess
import sys
import unittest


class CoordinateChannelResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = ["test_diagonal_gap_diagnostic", "test_kk_rotation_diagnostic", "test_shear_coordinate_diagnostic", "test_amplitude_damping_diagnostic"]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
