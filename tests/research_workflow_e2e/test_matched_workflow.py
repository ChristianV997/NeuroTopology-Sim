"""Synthetic integration checks; requires the coordinated workflow runner."""
import unittest
import numpy as np

from tools.research_workflow import run_matched


class MatchedWorkflowTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(20261231)
        self.x = rng.normal(size=(24, 4, 256))
        self.y = np.tile([0, 1], 12)
        self.ids = [f"p{i // 4}" for i in range(24)]
        self.kw = dict(channel_ids=["a", "b", "c", "d"], reference="synthetic",
                       units="arbitrary", sfreq=128.,
                       held_out={"a": ["p0", "p1", "p2"], "b": ["p3", "p4", "p5"]})

    def test_end_to_end(self):
        result = run_matched(self.x, self.y, self.ids, **self.kw)
        self.assertIs(result["scientific_pass"], False)
        self.assertIn("matched", result)
        self.assertIn("provenance", result)

    def test_reject_nonfinite(self):
        self.x[0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            run_matched(self.x, self.y, self.ids, **self.kw)

    def test_reject_leaking_folds(self):
        self.kw["held_out"]["b"].append("p0")
        with self.assertRaises(ValueError):
            run_matched(self.x, self.y, self.ids, **self.kw)

    def test_reject_mismatched_channels(self):
        self.kw["channel_ids"] = ["a", "b"]
        with self.assertRaises(ValueError):
            run_matched(self.x, self.y, self.ids, **self.kw)


if __name__ == "__main__":
    unittest.main()
