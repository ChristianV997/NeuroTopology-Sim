import unittest
from unittest.mock import patch

import numpy as np

from tools.paired_feature_ablation import evaluate


class PairedFeatureAblationTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(48)
        self.people = np.repeat([f"p{i}" for i in range(6)], 12)
        self.sites = np.repeat([f"s{i // 2}" for i in range(6)], 12)
        self.y = np.tile([0, 1], 36)
        self.ordinary = rng.normal(size=(72, 2))
        self.nuisance = rng.normal(size=(72, 1))
        self.topology = (2 * self.y - 1)[:, None] + rng.normal(0, .1, (72, 1))
        self.lagged = rng.normal(size=(72, 1))

    def run_eval(self, **kw):
        return evaluate(self.ordinary, self.nuisance, self.topology, self.lagged,
                        self.y, self.people, **kw)

    def test_matched_planted_signal_and_no_inference(self):
        result = self.run_eval()
        self.assertEqual(len(result["folds"]), 6)
        self.assertGreater(result["paired_gains"]["M0_minus_M1"]["mean_log_loss_gain"], .2)
        self.assertEqual(result["inference"]["status"], "ABSTAIN")
        self.assertIsNone(result["inference"]["p_value"])
        self.assertFalse(result["scientific_pass"])
        for model in result["models"].values():
            self.assertEqual(set(model["by_participant"]), set(self.people))

    def test_site_holdout_and_row_permutation(self):
        result = self.run_eval(sites=self.sites, holdout="site")
        self.assertEqual(len(result["folds"]), 3)
        order = np.random.default_rng(4).permutation(len(self.y))
        perm = evaluate(*(a[order] for a in (self.ordinary, self.nuisance, self.topology,
                                             self.lagged, self.y, self.people)),
                        sites=self.sites[order], holdout="site")
        for name in result["models"]:
            self.assertAlmostEqual(result["models"][name]["participant_mean"]["log_loss"],
                                   perm["models"][name]["participant_mean"]["log_loss"], places=8)

    def test_bad_splits_and_masks_fail(self):
        with self.assertRaises(ValueError):
            self.run_eval(holdout="site")
        sites = self.sites.copy()
        sites[0] = "other"
        with self.assertRaisesRegex(ValueError, "spans sites"):
            self.run_eval(sites=sites)
        for block in (np.ma.array(self.topology, mask=False),
                      [np.ma.array(self.topology[0]), *self.topology[1:]],
                      np.full_like(self.topology, np.nan)):
            with self.assertRaises(ValueError):
                evaluate(self.ordinary, self.nuisance, block, self.lagged, self.y, self.people)

    def test_training_fold_requires_both_classes(self):
        labels = (self.people == "p0").astype(int)
        with self.assertRaisesRegex(ValueError, "training fold"):
            evaluate(self.ordinary, self.nuisance, self.topology, self.lagged, labels, self.people)

    def test_participant_mean_not_pooled(self):
        keep = np.arange(len(self.y)) >= 8
        result = evaluate(*(a[keep] for a in (self.ordinary, self.nuisance, self.topology,
                                              self.lagged, self.y, self.people)))
        model = result["models"]["M0"]
        expected = np.mean([p["log_loss"] for p in model["by_participant"].values()])
        self.assertAlmostEqual(model["participant_mean"]["log_loss"], expected)

    def test_confident_errors_are_not_clipped(self):
        def wrong(train, labels, test):
            return np.full(len(test), 100.)
        with patch("tools.paired_feature_ablation.benchmark._logits", side_effect=wrong):
            result = self.run_eval()
        self.assertAlmostEqual(result["models"]["M0"]["participant_mean"]["log_loss"], 50.)

    def test_missing_classifier_abstains(self):
        with patch("tools.paired_feature_ablation.benchmark._logits", side_effect=ImportError):
            result = self.run_eval()
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertFalse(result["scientific_pass"])

    def test_overflowing_training_scale_rejected(self):
        from tools.paired_feature_ablation.benchmark import _logits
        with self.assertRaisesRegex(ValueError, "unreliable|nonfinite"):
            _logits(np.array([[1e155], [1e155], [-1.], [1.]]),
                    np.array([0, 0, 0, 1]), np.array([[-1.], [1.]]))

    def test_copy_of_an_ordinary_column_is_refused_not_scored_as_topology(self):
        copy = self.ordinary[:, :1].copy()
        with self.assertRaisesRegex(ValueError, "adds no independent"):
            evaluate(self.ordinary, self.nuisance, copy, self.lagged, self.y, self.people)

    def test_affine_copy_of_an_ordinary_column_is_refused_as_lagged(self):
        affine = 2 * self.ordinary[:, :1] + 3
        with self.assertRaisesRegex(ValueError, "adds no independent"):
            evaluate(self.ordinary, self.nuisance, self.topology, affine, self.y, self.people)


if __name__ == "__main__":
    unittest.main()
