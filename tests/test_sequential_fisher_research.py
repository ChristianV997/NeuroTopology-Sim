"""Register the finite sequential identification suite in root CI."""
from pathlib import Path
import subprocess
import sys
import unittest


class SequentialFisherResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = [
            "test_sequential_routing_model", "test_sequential_identification_probe",
            "test_sequential_design_information", "test_sequential_design_search",
            "test_target_estimability",
        ]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=90, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
