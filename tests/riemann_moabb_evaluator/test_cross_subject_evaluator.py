"""Synthetic-only tests for the cross-subject pyRiemann/MOABB evaluator."""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from tools.riemann_moabb_evaluator import EVIDENCE_CLASS, evaluate_cross_subject
from tools.riemann_moabb_evaluator.evaluator import _cross_subject_folds, _splitter_class

HAS_BACKENDS = all(importlib.util.find_spec(name) is not None for name in ("pyriemann", "moabb"))
# In the CI job that installs the backends a missing one must fail these tests, not skip them.
RUN_BACKEND_TESTS = HAS_BACKENDS or os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1"
ROOT = Path(__file__).resolve().parents[2]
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


class SplitTests(unittest.TestCase):
    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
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
    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
    def test_separable_synthetic_effect_is_decoded_across_participants(self):
        X, y, participants = synthetic_epochs(1)
        result = evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)
        self.assertEqual(len(result["folds"]), 4)
        self.assertGreater(result["mean_balanced_accuracy"], 0.8)

    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
    def test_labels_shuffled_within_each_participant_stay_near_chance(self):
        X, y, participants = synthetic_epochs(2)
        rng = np.random.default_rng(3)
        ids = np.asarray(participants)
        shuffled = y.copy()
        for participant in sorted(set(participants)):
            where = np.flatnonzero(ids == participant)
            shuffled[where] = rng.permutation(shuffled[where])
        result = evaluate_cross_subject(X, shuffled, participants, CHANNELS, data_is_synthetic=True)
        self.assertGreater(result["mean_balanced_accuracy"], 0.3)
        self.assertLess(result["mean_balanced_accuracy"], 0.7)

    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
    def test_accuracy_grows_with_the_injected_effect(self):
        # The strong effect is at ceiling, so the sensitivity check is the weak effect:
        # it must beat no effect by a clear margin, and the strong effect must beat it.
        scores = {}
        for ratio in (0.0, 0.3, 1.5):
            X, y, participants = synthetic_epochs(12, log_power_ratio=ratio)
            result = evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)
            scores[ratio] = result["mean_balanced_accuracy"]
        self.assertGreater(scores[0.3], scores[0.0] + 0.05)
        self.assertGreater(scores[1.5], scores[0.3])

    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
    def test_result_is_deterministic_and_leaves_the_inputs_unchanged(self):
        X, y, participants = synthetic_epochs(4, trials_per_class=10)
        X_before, y_before = X.copy(), y.copy()
        first = evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)
        second = evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)
        self.assertEqual(first, second)
        np.testing.assert_array_equal(X, X_before)
        np.testing.assert_array_equal(y, y_before)

    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
    def test_result_makes_no_scientific_claim_and_is_json_serialisable(self):
        X, y, participants = synthetic_epochs(5, trials_per_class=10)
        result = evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)
        self.assertEqual(result["evidence_class"], EVIDENCE_CLASS)
        self.assertIs(result["scientific_pass"], False)
        self.assertIs(result["synthetic_declared_by_caller"], True)
        self.assertNotIn("pooled_accuracy", result)
        self.assertNotIn("accuracy", result["folds"][0])
        json.dumps(result)  # raises if a numpy scalar slipped through

    @unittest.skipUnless(RUN_BACKEND_TESTS, "pyriemann and moabb are optional")
    def test_chance_level_follows_the_number_of_classes(self):
        X, y, participants = synthetic_epochs(6, trials_per_class=10)
        three_classes = y.copy()
        three_classes[::3] = 2
        result = evaluate_cross_subject(X, three_classes, participants, CHANNELS, data_is_synthetic=True)
        self.assertEqual(result["classes"], [0, 1, 2])
        self.assertAlmostEqual(result["chance_balanced_accuracy"], 1 / 3)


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
                evaluate_cross_subject(X_case, y_case, participant_case, channel_case, data_is_synthetic=True)

    def test_shrinkage_outside_the_open_interval_is_refused(self):
        X, y, participants = synthetic_epochs(8, n_participants=2, trials_per_class=4)
        for shrinkage in (0, 1, -0.1, True):
            with self.subTest(shrinkage=shrinkage), self.assertRaises(ValueError):
                evaluate_cross_subject(
                    X, y, participants, CHANNELS, shrinkage=shrinkage, data_is_synthetic=True
                )

    def test_data_not_declared_synthetic_is_refused(self):
        X, y, participants = synthetic_epochs(10, n_participants=2, trials_per_class=4)
        with self.assertRaisesRegex(ValueError, "synthetic"):
            evaluate_cross_subject(X, y, participants, CHANNELS)
        for declaration in (False, None, 1, "yes", np.True_):
            with self.subTest(declaration=declaration), self.assertRaisesRegex(ValueError, "synthetic"):
                evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=declaration)

    def test_participant_missing_a_class_is_refused(self):
        X, y, participants = synthetic_epochs(11, log_power_ratio=0.0, trials_per_class=10)
        one_class = y.copy()
        one_class[np.asarray(participants) == "P03"] = 0
        two_of_three = y.copy()
        two_of_three[np.flatnonzero(np.asarray(participants) != "P03")[::3]] = 2
        for name, labels in (("one of two", one_class), ("two of three", two_of_three)):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "P03"):
                evaluate_cross_subject(X, labels, participants, CHANNELS, data_is_synthetic=True)

    def test_missing_optional_package_is_named_in_the_error(self):
        X, y, participants = synthetic_epochs(9, n_participants=2, trials_per_class=4)
        for package in ("moabb", "pyriemann"):
            with self.subTest(package=package):
                with patch.dict(sys.modules, {package: None}), self.assertRaisesRegex(ImportError, package):
                    evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)


class FoldCoverageTests(unittest.TestCase):
    """A splitter that does not hold out every participant exactly once is refused before any fit."""

    def run_with_folds(self, change):
        X, y, participants = synthetic_epochs(13, trials_per_class=4)
        ids = np.asarray(participants)
        folds = [(np.flatnonzero(ids != p), np.flatnonzero(ids == p)) for p in sorted(set(participants))]

        class Splitter:
            def __init__(self, **kwargs):
                pass

            def split(self, labels, metadata):
                return iter(change(folds))

        target = "tools.riemann_moabb_evaluator.evaluator"
        with patch(f"{target}._splitter_class", return_value=Splitter), \
                patch(f"{target}.PyRiemannTangentBaseline.fit", side_effect=AssertionError("fit reached")):
            evaluate_cross_subject(X, y, participants, CHANNELS, data_is_synthetic=True)

    def test_incomplete_or_repeated_folds_are_refused(self):
        def merged(folds):
            pair = np.concatenate([folds[0][1], folds[1][1]])
            rest = np.concatenate([folds[2][1], folds[3][1]])
            return [(rest, pair), folds[2], folds[3]]

        cases = {
            "no folds": lambda f: [],
            "two of four folds": lambda f: f[:2],
            "one participant twice": lambda f: f + f[:1],
            "one repeated, one missing": lambda f: f[:3] + f[:1],
            "two participants in one fold": merged,
            "some test trials dropped": lambda f: [(f[0][0], f[0][1][1:])] + f[1:],
            "a test trial repeated": lambda f: [(f[0][0], np.append(f[0][1], f[0][1][0]))] + f[1:],
            "some training trials dropped": lambda f: [(f[0][0][1:], f[0][1])] + f[1:],
            "participant on both sides": lambda f: [(np.append(f[0][0], f[0][1][0]), f[0][1])] + f[1:],
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(RuntimeError):
                self.run_with_folds(change)

    def test_complete_folds_reach_the_fit(self):
        with self.assertRaisesRegex(AssertionError, "fit reached"):
            self.run_with_folds(lambda folds: folds)


class ContinuousIntegrationTests(unittest.TestCase):
    def test_the_job_that_installs_the_backends_runs_this_folder(self):
        workflow = (ROOT / ".github/workflows/required-checks.yml").read_text(encoding="utf-8")
        job = workflow.split("\n  neurotech-backends:\n", 1)[1].split("\n  neurotech-neural:\n", 1)[0]
        self.assertIn("-r requirements-neurotech.txt", job)
        command = job.split("python -m pytest -q", 1)[1]
        self.assertIn("tests/riemann_moabb_evaluator", command.split())


if __name__ == "__main__":
    unittest.main()
