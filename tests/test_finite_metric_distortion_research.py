"""Run the isolated research diagnostic in the root suite without import collisions."""
from pathlib import Path
import subprocess
import sys
import unittest


class FiniteMetricResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", "test_finite_metric_distortion"],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Ran 5 tests", result.stderr)
