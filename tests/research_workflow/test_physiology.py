import unittest
from unittest.mock import patch

import numpy as np

from tools.research_workflow.physiology import run_joined
from tools.research_workflow.synthetic import make_demo


class PhysiologyBridgeTests(unittest.TestCase):
    def setUp(self):
        args, kw = make_demo()
        x, y, ids = args
        self.kw = {k: kw[k] for k in ("channel_ids", "reference", "units", "held_out")}
        self.joined = dict(epochs=x, labels=y, participants=ids, sfreq=kw["sfreq"],
                           epoch_start_s=np.arange(len(x)), body=np.arange(len(x))[:, None],
                           body_names=["pulse"], epochs_per_body_row=np.ones(len(x), dtype=int),
                           is_synthetic=np.asarray(True))

    @patch("tools.research_workflow.physiology.run_matched")
    def test_same_epochs_both_arms(self, run):
        run.return_value = {"status": "fixture"}
        result = run_joined(self.joined, **self.kw)
        self.assertEqual(run.call_count, 2)
        self.assertNotIn("nuisance", run.call_args_list[0].kwargs)
        self.assertEqual(run.call_args_list[1].kwargs["nuisance_names"], ("pulse",))
        self.assertFalse(result["body_adjustment_is_causal"])

    def test_refuse_shared_and_unknown(self):
        self.joined["epochs_per_body_row"][0] = 2
        with self.assertRaisesRegex(ValueError, "unique body"):
            run_joined(self.joined, **self.kw)
        self.joined["epochs_per_body_row"][0] = 1
        self.joined["is_synthetic"] = np.asarray("unknown")
        with self.assertRaisesRegex(ValueError, "declaration"):
            run_joined(self.joined, **self.kw)
