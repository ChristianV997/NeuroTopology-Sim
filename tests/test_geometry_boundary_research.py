"""Register bounded geometry and boundary checks."""
from pathlib import Path
import subprocess
import sys
import unittest


class GeometryBoundaryResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = ["test_chart_distortion_diagnostic", "test_semiconcavity_diagnostic", "test_entropy_coboundary_diagnostic", "test_metric_conductivity_diagnostic", "test_scalar_conductivity_diagnostic"]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
