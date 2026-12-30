"""Synthetic site transfer, including missing classes and identity leakage."""

import unittest
from unittest.mock import patch

import numpy as np

from tools.spd_epoch_bridge import epoch_covariances
from tools.spd_site_transfer import compare_epoch_site_holdout, compare_site_holdout


class SiteTransferTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(45)
        self.x = rng.normal(size=(24, 4, 40))
        self.y = ["a", "b"] * 12
        self.people = [f"p{i // 4}" for i in range(24)]
        self.sites = [f"s{i // 8}" for i in range(24)]
        self.kw = dict(channel_ids=("C1", "C2", "P1", "P2"), reference="average",
                       unit="V", shrinkage=0.1)
        self.edges = (((0, 1, 2), (1, 2, 3)),)
        self.cov = epoch_covariances(self.x, **self.kw)

    def test_epoch_bridge_and_site_weighting(self):
        direct = compare_site_holdout(self.cov, self.y, self.people, self.sites, edges=self.edges)
        bridged = compare_epoch_site_holdout(self.x, self.y, self.people, self.sites,
                                             edges=self.edges, **self.kw)
        self.assertEqual(bridged["folds"], direct["folds"])
        self.assertFalse(bridged["input_declarations"]["provenance_verified"])
        self.assertFalse(direct["scientific_pass"])
        self.assertEqual(direct["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(direct["aggregation"], "equal_site_then_equal_participant")
        for fold in direct["folds"].values():
            self.assertEqual(len(fold["train_sites"]), 2)
        for kind, aggregate in direct["aggregate"].items():
            expected = np.mean([f["models"][kind]["mean_participant_accuracy"]
                                for f in direct["folds"].values()])
            self.assertAlmostEqual(aggregate["mean_site_accuracy"], expected)

    def test_cross_site_person_and_single_site_blocked(self):
        people = self.people.copy()
        people[-1] = people[0]
        with self.assertRaisesRegex(ValueError, "spans sites"):
            compare_site_holdout(self.cov, self.y, people, self.sites, edges=self.edges)
        with self.assertRaisesRegex(ValueError, "two declared sites"):
            compare_site_holdout(self.cov, self.y, self.people, ["s"] * 24, edges=self.edges)

    def test_failed_fold_withholds_aggregate(self):
        y = self.y.copy()
        y[0] = "unseen"
        result = compare_site_holdout(self.cov, y, self.people, self.sites, edges=self.edges)
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertIsNone(result["aggregate"])
        self.assertEqual(result["folds"]["s0"]["status"], "ABSTAIN")
        self.assertIn("reason", result["folds"]["s0"])

    def test_missing_heldout_class_abstains_even_when_training_has_all_classes(self):
        # Site s2 still supplies both classes to the training set for s0.
        y = self.y.copy()
        y[:8] = ["a"] * 8
        result = compare_site_holdout(self.cov, y, self.people, self.sites, edges=self.edges)
        self.assertEqual(result["status"], "ABSTAIN")
        self.assertIsNone(result["aggregate"])
        self.assertEqual(result["folds"]["s0"]["status"], "ABSTAIN")
        self.assertIn("class coverage", result["folds"]["s0"]["reason"])

    def test_equal_site_then_participant_not_pooled_rows(self):
        ix = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 13, 16, 17, 20, 21]
        result = compare_site_holdout(self.cov[ix], [self.y[i] for i in ix],
                                      [self.people[i] for i in ix],
                                      [self.sites[i] for i in ix], edges=self.edges)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        for kind in result["aggregate"]:
            expected = np.mean([np.mean([p["accuracy"] for p in f["models"][kind]["participants"].values()])
                                for f in result["folds"].values()])
            self.assertAlmostEqual(result["aggregate"][kind]["mean_site_accuracy"], expected)

    def test_masked_and_missing_ids_rejected(self):
        for sites in (np.ma.array(self.sites), self.sites[:-1], [""] * 24, "s"):
            with self.subTest(sites=type(sites)), self.assertRaises(ValueError):
                compare_site_holdout(self.cov, self.y, self.people, sites, edges=self.edges)
        with self.assertRaises(ValueError):
            compare_site_holdout(np.ma.array(self.cov), self.y, self.people, self.sites, edges=self.edges)

    def test_site_rows_do_not_train_their_own_fold(self):
        from tools.spd_matched_benchmark.benchmark import compare_fold

        with patch("tools.spd_site_transfer.transfer.compare_fold", wraps=compare_fold) as calls:
            original = compare_site_holdout(self.cov, self.y, self.people, self.sites, edges=self.edges)
        first_train = calls.call_args_list[0].args[0].copy()
        changed = self.cov.copy()
        changed[:8] *= 3
        with patch("tools.spd_site_transfer.transfer.compare_fold", wraps=compare_fold) as calls:
            result = compare_site_holdout(changed, self.y, self.people, self.sites, edges=self.edges)
        np.testing.assert_array_equal(first_train, calls.call_args_list[0].args[0])
        self.assertEqual(original["folds"]["s0"]["train_sites"], result["folds"]["s0"]["train_sites"])
        self.assertEqual(result["inference"], "NOT_AVAILABLE_DEPENDENT_FOLDS")


if __name__ == "__main__":
    unittest.main()
