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

    def assert_reported_loss_difference(self, result, a, b):
        gain = result["paired_gains"][f"{a}_minus_{b}"]
        left = result["models"][a]["by_participant"]
        right = result["models"][b]["by_participant"]
        expected = {p: left[p]["log_loss"] - right[p]["log_loss"] for p in left}
        self.assertEqual(set(gain["by_participant"]), set(expected))
        for p, difference in expected.items():
            self.assertAlmostEqual(gain["by_participant"][p], difference, places=12)
        self.assertAlmostEqual(gain["mean_log_loss_gain"],
                               float(np.mean(list(expected.values()))), places=12)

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

    def test_exact_copy_of_ordinary_measure_yields_no_topology_gain(self):
        rng = np.random.default_rng(48)
        ordinary_sig = np.column_stack([
            (2 * self.y - 1) + rng.normal(0, 0.5, len(self.y)),
            rng.normal(size=len(self.y)),
        ])
        topology_copy = ordinary_sig[:, :1].copy()
        result = evaluate(ordinary_sig, self.nuisance, topology_copy, self.lagged,
                          self.y, self.people)
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertEqual(result["reason"], "REDUNDANT_FEATURE_BLOCK")
        self.assertFalse(result["scientific_pass"])
        for contrast in ("M0_minus_M1", "M2_minus_M3"):
            gain = result["paired_gains"][contrast]
            self.assertEqual(gain["status"], "ABSTAIN")
            self.assertTrue(gain["redundant"])
            self.assertEqual(gain["reason"], "REDUNDANT_WITH_BASELINE")
            a, b = contrast.split("_minus_")
            self.assert_reported_loss_difference(result, a, b)
            self.assertAlmostEqual(gain["mean_log_loss_gain"], 0.0, places=12)
            for value in gain["by_participant"].values():
                self.assertAlmostEqual(value, 0.0, places=12)
        self.assertEqual(result["redundancy"]["topology_vs_baseline"]["status"], "REDUNDANT")
        self.assertEqual(result["redundancy"]["topology_vs_M2"]["status"], "REDUNDANT")
        for key in ("topology_vs_baseline", "topology_vs_M2"):
            self.assertEqual(result["redundancy"][key]["min_verified_redundant_columns"], 1)
            self.assertEqual(result["redundancy"][key]["max_ambiguous_columns"], 0)

    def test_affine_scaled_shifted_and_lincomb_copies_yield_no_topology_gain(self):
        rng = np.random.default_rng(48)
        ordinary_sig = np.column_stack([
            (2 * self.y - 1) + rng.normal(0, 0.5, len(self.y)),
            rng.normal(size=len(self.y)),
        ])
        copies = {
            "scaled_shifted": 3.7 * ordinary_sig[:, :1] - 12.5,
            "negative_scaled": -0.25 * ordinary_sig[:, :1] + 100.0,
            "lincomb_ordinary_nuisance": (
                0.8 * ordinary_sig[:, 0] - 0.5 * ordinary_sig[:, 1]
                + 1.3 * self.nuisance[:, 0] + 4.2
            )[:, None],
            "constant_column": np.full((len(self.y), 1), 7.0),
            "multi_copy_plus_const": np.column_stack([
                2.5 * ordinary_sig[:, 0] + 1.0,
                -4.0 * ordinary_sig[:, 1] + 3.0,
                np.full(len(self.y), -5.0),
            ]),
            "tiny_jitter_1e-12": ordinary_sig[:, :1] + rng.normal(0, 1e-12, (len(self.y), 1)),
        }
        # Floating affine reconstructions and tiny jitter are not verified
        # exact copies. The constant is verified only because it is constant
        # on both splits; the mixed case also contains that constant.
        expectations = {
            "scaled_shifted": ("UNRESOLVED_RANK", 0, 1),
            "negative_scaled": ("UNRESOLVED_RANK", 0, 1),
            "lincomb_ordinary_nuisance": ("UNRESOLVED_RANK", 0, 1),
            "constant_column": ("REDUNDANT", 1, 0),
            "multi_copy_plus_const": ("UNRESOLVED_RANK", 1, 2),
            "tiny_jitter_1e-12": ("UNRESOLVED_RANK", 0, 1),
        }
        for label, topology_copy in copies.items():
            with self.subTest(case=label):
                result = evaluate(ordinary_sig, self.nuisance, topology_copy, self.lagged,
                                  self.y, self.people)
                status, verified, ambiguous = expectations[label]
                self.assertEqual(result["status"], "ABSTAIN")
                self.assertEqual(result["reason"], "REDUNDANT_FEATURE_BLOCK" if status == "REDUNDANT"
                                 else "UNRESOLVED_FEATURE_BLOCK")
                self.assertFalse(result["scientific_pass"])
                for key in ("topology_vs_baseline", "topology_vs_M2"):
                    info = result["redundancy"][key]
                    self.assertEqual(info["status"], status)
                    self.assertEqual(info["min_verified_redundant_columns"], verified)
                    self.assertEqual(info["max_ambiguous_columns"], ambiguous)
                for a, b in (("M0", "M1"), ("M2", "M3")):
                    contrast = f"{a}_minus_{b}"
                    gain = result["paired_gains"][contrast]
                    self.assertEqual(gain["status"], "ABSTAIN")
                    self.assertEqual(gain["redundant"], status == "REDUNDANT")
                    self.assertEqual(gain["reason"], "REDUNDANT_WITH_BASELINE" if status == "REDUNDANT"
                                     else "UNRESOLVED_RANK_WITH_BASELINE")
                    self.assert_reported_loss_difference(result, a, b)
                    self.assertAlmostEqual(gain["mean_log_loss_gain"], 0.0, places=12)
                    for value in gain["by_participant"].values():
                        self.assertAlmostEqual(value, 0.0, places=12)

    def test_training_constant_varying_on_holdout_is_unidentifiable(self):
        candidate = np.full((len(self.y), 1), 7.)
        candidate[self.people == "p0", 0] = 7. + np.arange(12)
        result = evaluate(self.ordinary, self.nuisance, candidate, self.lagged,
                          self.y, self.people)
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertEqual(result["reason"], "UNRESOLVED_FEATURE_BLOCK")
        self.assertFalse(result["scientific_pass"])
        for key in ("topology_vs_baseline", "topology_vs_M2"):
            info = result["redundancy"][key]
            self.assertEqual(info["status"], "PARTIAL_TRAINING_UNIDENTIFIABLE")
            self.assertEqual(info["max_unidentifiable_columns"], 1)
            self.assertEqual(info["min_verified_redundant_columns"], 0)
        for a, b in (("M0", "M1"), ("M2", "M3")):
            gain = result["paired_gains"][f"{a}_minus_{b}"]
            self.assertEqual(gain["status"], "ABSTAIN")
            self.assertEqual(gain["reason"], "TRAINING_UNIDENTIFIABLE")
            self.assertFalse(gain["redundant"])
            self.assertAlmostEqual(gain["by_participant"]["p0"], 0., places=12)
            self.assert_reported_loss_difference(result, a, b)

    def test_partial_copy_plus_noise_does_not_inflate_gain_via_l2_splitting(self):
        rng = np.random.default_rng(99)
        ordinary_sig = np.column_stack([
            (2 * self.y - 1) + rng.normal(0, 0.5, len(self.y)),
            rng.normal(size=len(self.y)),
        ])
        extra_noise = rng.normal(size=(len(self.y), 1))
        topology_partial = np.column_stack([5.0 * ordinary_sig[:, 0] - 2.0, extra_noise])
        result_partial = evaluate(ordinary_sig, self.nuisance, topology_partial, self.lagged,
                                  self.y, self.people)
        result_noise = evaluate(ordinary_sig, self.nuisance, extra_noise, self.lagged,
                                self.y, self.people)
        info = result_partial["redundancy"]["topology_vs_baseline"]
        self.assertEqual(info["status"], "PARTIAL_RANK_UNRESOLVED")
        self.assertEqual(info["min_verified_redundant_columns"], 0)
        self.assertEqual(info["max_ambiguous_columns"], 1)
        self.assertEqual(info["min_retained_columns"], 1)
        self.assertEqual(result_partial["status"], "ABSTAIN")
        self.assertEqual(result_partial["reason"], "UNRESOLVED_FEATURE_BLOCK")
        gain = result_partial["paired_gains"]["M0_minus_M1"]
        self.assertEqual(gain["status"], "ABSTAIN")
        self.assertEqual(gain["reason"], "UNRESOLVED_RANK_WITH_BASELINE")
        self.assertFalse(gain["redundant"])
        self.assert_reported_loss_difference(result_partial, "M0", "M1")
        self.assertAlmostEqual(
            result_partial["paired_gains"]["M0_minus_M1"]["mean_log_loss_gain"],
            result_noise["paired_gains"]["M0_minus_M1"]["mean_log_loss_gain"],
            places=10,
        )
        self.assertLessEqual(
            result_partial["paired_gains"]["M0_minus_M1"]["mean_log_loss_gain"], 0.0
        )

    def test_truncated_baseline_direction_cannot_be_credited_to_topology(self):
        rng = np.random.default_rng(4)
        n = 160
        x, z = rng.normal(size=(2, n))
        baseline = np.column_stack((x, x + 1e-9 * z))
        people = np.repeat([str(i) for i in range(8)], 20)
        with self.assertRaisesRegex(ValueError, "ambiguous baseline rank"):
            evaluate(baseline, np.ones((n, 1)), z[:, None],
                     rng.normal(size=(n, 1)), (z > 0).astype(int), people)

    def test_affine_topology_and_lagged_yields_no_incremental_m3_gain(self):
        lagged_copy = -3.0 * self.topology + 9.0
        result = evaluate(self.ordinary, self.nuisance, self.topology, lagged_copy,
                          self.y, self.people)
        self.assertGreater(result["paired_gains"]["M0_minus_M1"]["mean_log_loss_gain"], 0.2)
        for contrast in ("M1_minus_M3", "M2_minus_M3"):
            gain = result["paired_gains"][contrast]
            self.assertEqual(gain["status"], "ABSTAIN")
            self.assertEqual(gain["reason"], "UNRESOLVED_RANK_WITH_BASELINE")
            self.assertFalse(gain["redundant"])
            a, b = contrast.split("_minus_")
            self.assert_reported_loss_difference(result, a, b)
            self.assertAlmostEqual(gain["mean_log_loss_gain"], 0., places=12)

    def test_exact_topology_and_lagged_copy_is_verified(self):
        result = evaluate(self.ordinary, self.nuisance, self.topology, self.topology.copy(),
                          self.y, self.people)
        self.assertGreater(result["paired_gains"]["M0_minus_M1"]["mean_log_loss_gain"], 0.2)
        for key in ("lagged_vs_M1", "topology_vs_M2"):
            info = result["redundancy"][key]
            self.assertEqual(info["status"], "REDUNDANT")
            self.assertEqual(info["min_verified_redundant_columns"], 1)
            self.assertEqual(info["max_ambiguous_columns"], 0)
        for a, b in (("M1", "M3"), ("M2", "M3")):
            gain = result["paired_gains"][f"{a}_minus_{b}"]
            self.assertEqual(gain["status"], "ABSTAIN")
            self.assertTrue(gain["redundant"])
            self.assertEqual(gain["reason"], "REDUNDANT_WITH_BASELINE")
            self.assert_reported_loss_difference(result, a, b)
            self.assertAlmostEqual(gain["mean_log_loss_gain"], 0., places=12)


if __name__ == "__main__":
    unittest.main()
