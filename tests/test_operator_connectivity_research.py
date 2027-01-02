"""Register bounded finite operator and connectivity checks."""
from pathlib import Path
import subprocess
import sys
import unittest


class OperatorConnectivityResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = ["test_finite_percolation_fixture", "test_noncommuting_word_fixture", "test_finite_maximal_tv", "test_paving_energy_fixture", "test_resolvent_density_fixture", "test_fock_gap_fixture"]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
