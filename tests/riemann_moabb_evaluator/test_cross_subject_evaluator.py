"""Synthetic-only tests for the cross-subject pyRiemann/MOABB evaluator."""

import importlib.util
import json
import sys
import unittest
from unittest.mock import patch

import numpy as np

from tools.riemann_moabb_evaluator import evaluate_cross_subject
from tools.riemann_moabb_evaluator.evaluator import _cross_subject_folds, _splitter_class

HAS_BACKENDS = all(importlib.util.find_spec(name) is not None for name in ("pyriemann", "moabb"))
CHANNELS = ["C1", "C2", "C3", "C4"]


def synthetic_epochs(seed, *, n_participants=4, trials_per_class=30, n_channels=4, n_times=64,
                     log_power_ratio=1.5):
    """A class effect on one latent channel, mixed by a near-identity participant-specific matrix."""
    rng = np.random.default_rng(seed)
    X, y, participants = [], [], []
    for index in range(n_participants):
        mixing = np.eye(n_channels) + 0.1 * rng.standard_normal((n_channels, n_channels))
        for label in (0, 1):
            scale = np.ones(n_channels)
            if label == 1:
                scale[0] = np.exp(log_power_ratio)
            latent = rng.standard_normal((trials_per_class, n_channels, n_times))
            latent *= np.sqrt(scale)[None, :, None]
            X.append(np.einsum("ij,tjk->tik", mixing, latent))
            y.extend([label] * trials_per_class)
            participants.extend([f"P{index:02d}"] * trials_per_class)
    return np.concatenate(X), np.asarray(y), participants


def fake_splitter(held_out_order):
    """Return a MOABB-shaped splitter whose held-out participants follow ``held_out_order``."""

    class FakeSplit:
        def __init__(self, cv_class, groups):
            pass

        def split(self, labels, metadata):
            ids = metadata["subject"].to_numpy()
            for participant in held_out_order(sorted(set(ids))):
                yield np.flatnonzero(ids != participant), np.flatnonzero(ids == participant)

    return FakeSplit


class SplitTests(unittest.TestCase):
    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_moabb_folds_hold_out_one_participant_and_cover_every_trial_once(self):
        _, y, participants = synthetic_epochs(0, n_participants=5, trials_per_class=6)
        folds = list(_cross_subject_folds(_splitter_class(), y, participants))
        self.assertEqual(len(folds), 5)
        covered = np.concatenate([test for _, test in folds])
        self.assertEqual(sorted(covered.tolist()), list(range(len(y))))
        ids = np.asarray(participants)
        for train, test in folds:
            self.assertEqual(len(set(ids[test])), 1)
            self.assertTrue(set(ids[train]).isdisjoint(set(ids[test])))


class EvaluationTests(unittest.TestCase):
    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_separable_synthetic_effect_is_decoded_across_participants(self):
        X, y, participants = synthetic_epochs(1)
        result = evaluate_cross_subject(X, y, participants, CHANNELS)
        self.assertEqual(len(result["folds"]), 4)
        self.assertGreater(result["mean_balanced_accuracy"], 0.8)

    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_labels_shuffled_within_each_participant_stay_near_chance(self):
        X, y, participants = synthetic_epochs(2)
        rng = np.random.default_rng(3)
        ids = np.asarray(participants)
        shuffled = y.copy()
        for participant in sorted(set(participants)):
            where = np.flatnonzero(ids == participant)
            shuffled[where] = rng.permutation(shuffled[where])
        result = evaluate_cross_subject(X, shuffled, participants, CHANNELS)
        self.assertGreater(result["mean_balanced_accuracy"], 0.3)
        self.assertLess(result["mean_balanced_accuracy"], 0.7)

    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_accuracy_grows_with_the_injected_effect(self):
        # The strong effect is at ceiling, so the sensitivity check is the weak effect:
        # it must beat no effect by a clear margin, and the strong effect must beat it.
        scores = {}
        for ratio in (0.0, 0.3, 1.5):
            X, y, participants = synthetic_epochs(12, log_power_ratio=ratio)
            scores[ratio] = evaluate_cross_subject(X, y, participants, CHANNELS)["mean_balanced_accuracy"]
        self.assertGreater(scores[0.3], scores[0.0] + 0.05)
        self.assertGreater(scores[1.5], scores[0.3])

    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_result_is_deterministic_and_leaves_the_inputs_unchanged(self):
        X, y, participants = synthetic_epochs(4, trials_per_class=10)
        X_before, y_before = X.copy(), y.copy()
        first = evaluate_cross_subject(X, y, participants, CHANNELS)
        second = evaluate_cross_subject(X, y, participants, CHANNELS)
        self.assertEqual(first, second)
        np.testing.assert_array_equal(X, X_before)
        np.testing.assert_array_equal(y, y_before)

    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_result_makes_no_scientific_claim_and_reports_balanced_metrics_only(self):
        X, y, participants = synthetic_epochs(5, trials_per_class=10)
        result = evaluate_cross_subject(X, y, participants, CHANNELS, provenance="synthetic")
        self.assertIs(result["scientific_pass"], False)
        self.assertNotIn("pooled_accuracy", result)
        self.assertNotIn("accuracy", result["folds"][0])
        json.dumps(result)  # raises if a numpy scalar slipped through

    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_provenance_is_recorded_as_declared_and_defaults_to_undeclared(self):
        X, y, participants = synthetic_epochs(10, n_participants=2, trials_per_class=6)
        self.assertEqual(evaluate_cross_subject(X, y, participants, CHANNELS)["provenance"], "undeclared")
        declared = evaluate_cross_subject(X, y, participants, CHANNELS, provenance="synthetic")
        self.assertEqual(declared["provenance"], "synthetic")

    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_chance_level_follows_the_number_of_classes(self):
        X, y, participants = synthetic_epochs(6, trials_per_class=10)
        three_classes = y.copy()
        three_classes[::3] = 2
        result = evaluate_cross_subject(X, three_classes, participants, CHANNELS)
        self.assertEqual(result["classes"], [0, 1, 2])
        self.assertAlmostEqual(result["chance_balanced_accuracy"], 1 / 3)


class CoverageTests(unittest.TestCase):
    @unittest.skipUnless(HAS_BACKENDS, "pyriemann and moabb are optional")
    def test_split_that_skips_or_repeats_a_participant_is_refused(self):
        X, y, participants = synthetic_epochs(14, n_participants=4, trials_per_class=8)
        cases = {
            "skipped participant": lambda subjects: subjects[:-1],
            "repeated participant": lambda subjects: subjects + [subjects[0]],
        }
        for name, order in cases.items():
            with self.subTest(name), patch(
                "tools.riemann_moabb_evaluator.evaluator._splitter_class",
                return_value=fake_splitter(order),
            ), self.assertRaisesRegex(RuntimeError, "exactly once"):
                evaluate_cross_subject(X, y, participants, CHANNELS)


class RefusalTests(unittest.TestCase):
    def test_invalid_inputs_are_refused_before_any_backend_is_needed(self):
        X, y, participants = synthetic_epochs(7, n_participants=2, trials_per_class=4)
        non_finite = X.copy()
        non_finite[0, 0, 0] = np.nan
        cases = {
            "ragged participant list": (X, y, participants[:-1], CHANNELS),
            "duplicate channels": (X, y, participants, ["C1", "C1", "C3", "C4"]),
            "non-finite epochs": (non_finite, y, participants, CHANNELS),
            "one class": (X, np.zeros_like(y), participants, CHANNELS),
            "one participant": (X, y, ["P00"] * len(y), CHANNELS),
            "blank participant": (X, y, [""] + participants[1:], CHANNELS),
            "wrong number of channel names": (X, y, participants, CHANNELS[:3]),
        }
        for name, (X_case, y_case, participant_case, channel_case) in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                evaluate_cross_subject(X_case, y_case, participant_case, channel_case)

    def test_shrinkage_outside_the_open_interval_is_refused(self):
        X, y, participants = synthetic_epochs(8, n_participants=2, trials_per_class=4)
        for shrinkage in (0, 1, -0.1, True):
            with self.subTest(shrinkage=shrinkage), self.assertRaises(ValueError):
                evaluate_cross_subject(X, y, participants, CHANNELS, shrinkage=shrinkage)

    def test_unknown_provenance_is_refused(self):
        X, y, participants = synthetic_epochs(13, n_participants=2, trials_per_class=4)
        for provenance in ("synthetic_protocol_check", "Synthetic", "", None):
            with self.subTest(provenance=provenance), self.assertRaises(ValueError):
                evaluate_cross_subject(X, y, participants, CHANNELS, provenance=provenance)

    def test_missing_optional_package_is_named_in_the_error(self):
        X, y, participants = synthetic_epochs(9, n_participants=2, trials_per_class=4)
        for package in ("moabb", "pyriemann"):
            with self.subTest(package=package):
                with patch.dict(sys.modules, {package: None}), self.assertRaisesRegex(ImportError, package):
                    evaluate_cross_subject(X, y, participants, CHANNELS)


if __name__ == "__main__":
    unittest.main()
