"""Register finite projection, cancellation and progression fixtures."""
from pathlib import Path
import subprocess
import sys
import unittest


class ProjectionCancellationResearchTests(unittest.TestCase):
    def test_research_suite(self):
        root = Path(__file__).resolve().parents[1]
        modules = ["test_beta_residual_diagnostic", "test_projection_collision_diagnostic", "test_ergodic_progression_diagnostic", "test_trilinear_cancellation_diagnostic", "test_symplectic_joining_diagnostic"]
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-v", *modules],
            cwd=root / "research" / "consolidation_2026-12",
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"Ran [1-9][0-9]* tests?")
