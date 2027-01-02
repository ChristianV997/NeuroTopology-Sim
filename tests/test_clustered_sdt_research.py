"""Register clustered and crossed SDT bounds in the root test suite."""
from pathlib import Path
import subprocess
import sys
import unittest


class ClusteredSDTResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v",
             "test_clustered_sdt_bounds", "test_crossed_sdt_bounds"],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
