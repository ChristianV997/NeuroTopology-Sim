"""Synthetic integration tests for the coordinated bundle and runner."""
import importlib.util
import os
import unittest
from unittest.mock import patch
import numpy as np

from tools.research_input_bundle import build_bundle
from tools.research_workflow import run_bundle, run_matched
from tools.research_workflow.synthetic import make_demo


class BundleWorkflowTests(unittest.TestCase):
    def setUp(self):
        (self.x, self.y, self.ids), self.kw = make_demo()
        self.windows = [dict(clock="samples", recording=p, start=i * self.x.shape[2],
                             stop=(i + 1) * self.x.shape[2])
                        for i, p in enumerate(self.ids)]
        self.meta = {k: self.kw[k] for k in
                     ("channel_ids", "reference", "units", "sfreq", "dataset_id")}
        self.roster = sorted(set(self.ids))

    def bundle(self):
        return build_bundle(self.x, self.y, self.ids, **self.meta,
                            windows=self.windows, valid=np.ones(len(self.ids), dtype=bool))

    def test_missing_backend_abstains(self):
        with patch("tools.research_workflow.runner.find_spec", return_value=None):
            result = run_bundle(self.bundle(), held_out=self.kw["held_out"],
                                expected_participants=self.roster)
        self.assertEqual(result["status"], "ABSTAIN_MISSING_DEPENDENCIES")
        self.assertIsNone(result["matched"])
        self.assertFalse(result["scientific_pass"])

    def test_roster_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            run_bundle(self.bundle(), held_out=self.kw["held_out"],
                       expected_participants=self.roster[:-1])

    def test_recording_collision_rejected(self):
        self.windows[-1]["recording"] = self.windows[0]["recording"]
        with self.assertRaisesRegex(ValueError, "recording"):
            run_bundle(self.bundle(), held_out=self.kw["held_out"],
                       expected_participants=self.roster)

    @unittest.skipUnless(os.environ.get("NTS_REQUIRE_OPTIONAL_BACKENDS") == "1" or
                         importlib.util.find_spec("pyriemann") is not None,
                         "pyRiemann unavailable in base profile")
    def test_real_synthetic_execution(self):
        result = run_bundle(self.bundle(), held_out=self.kw["held_out"],
                            expected_participants=self.roster)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY",
                         msg="Approved matched dependencies required: " + str(result.get("missing")))
        self.assertFalse(result["scientific_pass"])
        self.assertFalse(result["provenance"]["window_binding_verified"])
        self.assertIn("spectral", result["matched"]["mean_accuracy"])
        self.assertTrue(result["paired_reports"])


if __name__ == "__main__":
    unittest.main()
