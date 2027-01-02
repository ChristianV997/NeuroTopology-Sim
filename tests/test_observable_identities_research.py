"""Register bounded research diagnostics without colliding with root modules."""
from pathlib import Path
import subprocess
import sys
import unittest


class ObservableIdentityResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = [
            "test_chart_distortion_diagnostic",
            "test_entropy_coboundary_diagnostic",
            "test_exchangeable_variance_diagnostic",
            "test_fluctuation_covariance_diagnostic",
            "test_moment_nonuniqueness_diagnostic",
        ]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
