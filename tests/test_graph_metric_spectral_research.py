"""Register the finite graph, metric and spectral research checks."""
from pathlib import Path
import subprocess
import sys
import unittest


class GraphMetricSpectralResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = [
            "test_wl_graph_diagnostic", "test_metric_diagnostic",
            "test_reversible_resolvent_diagnostic", "test_koopman_gram_diagnostic",
            "test_spectral_scale_probe",
        ]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
