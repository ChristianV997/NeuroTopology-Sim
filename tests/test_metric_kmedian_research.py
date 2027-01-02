"""Register the finite metric certificate diagnostics in the root suite."""
from pathlib import Path
import subprocess
import sys
import unittest


class MetricKMedianResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v",
             "test_metric_anchor_diagnostic", "test_metric_kmedian_certificates"],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
