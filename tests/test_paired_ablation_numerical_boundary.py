"""Synthetic regressions for offset, numerical rank and paired-loss boundaries."""

import unittest
from unittest.mock import patch

import numpy as np

from tools.paired_feature_ablation import evaluate
from tools.paired_feature_ablation.benchmark import (
    _residualize_against_base,
    _summarize_redundancy,
)


def participants(n):
    return np.repeat([str(i) for i in range(8)], n // 8)


class PairedAblationNumericalBoundaryTests(unittest.TestCase):
    def assert_unresolved_or_rejected(self, base_tr, base_te, candidate_tr, candidate_te,
                                      *, unidentifiable=False):
        try:
            _, _, info = _residualize_against_base(base_tr, base_te, candidate_tr, candidate_te)
        except ValueError as exc:
            self.assertRegex(str(exc).lower(), r"rank|constant|holdout|unresolved|ambiguous")
            return
        self.assertEqual(info["verified_redundant_columns"], 0)
        count_key = "unidentifiable_columns" if unidentifiable else "ambiguous_columns"
        status = "TRAINING_UNIDENTIFIABLE" if unidentifiable else "UNRESOLVED_RANK"
        self.assertEqual(info[count_key], 1)
        self.assertEqual(info["status"], status)
        summary = _summarize_redundancy([info])
        self.assertEqual(summary["min_verified_redundant_columns"], 0)
        self.assertEqual(summary[f"max_{count_key}"], 1)
        self.assertEqual(summary["status"], status)
        # A verified copy in another fold cannot certify this fold's rank.
        _, _, copy_info = _residualize_against_base(base_tr, base_te, base_tr, base_te)
        self.assertEqual(copy_info["verified_redundant_columns"], 1)
        mixed = _summarize_redundancy([copy_info, info])
        self.assertEqual(mixed["min_verified_redundant_columns"], 0)
        self.assertEqual(mixed[f"max_{count_key}"], 1)
        self.assertNotEqual(mixed["status"], "REDUNDANT")

    def test_training_constant_varying_on_holdout_is_not_verified_redundant(self):
        base_tr = np.arange(40, dtype=float)[:, None]
        base_te = np.array([[41.], [42.]])
        candidate_tr = np.full((40, 1), 7.)
        candidate_te = np.array([[7.], [8.]])
        self.assert_unresolved_or_rejected(base_tr, base_te, candidate_tr, candidate_te,
                                           unidentifiable=True)

    def test_near_dependent_column_is_not_a_verified_copy(self):
        x = np.tile([-2., -1., 1., 2.], 10)[:, None]
        z = np.tile([1., -1., -1., 1.], 10)[:, None]
        base_te = np.array([[-3.], [3.]])
        candidate_tr = x + 1e-8 * z
        candidate_te = base_te + 1e-8 * np.array([[1.], [-1.]])
        self.assertFalse(np.array_equal(candidate_tr, x))
        self.assert_unresolved_or_rejected(x, base_te, candidate_tr, candidate_te)

    def test_unresolved_columns_do_not_become_verified_gains_in_report(self):
        rng = np.random.default_rng(73)
        n = 160
        x, z = rng.normal(size=(2, n))
        people = participants(n)
        train_constant = np.zeros(n)
        train_constant[people == "0"] = np.arange(20) + 1.
        lagged = rng.normal(size=(n, 1))
        labels = (x + z > 0).astype(int)
        for candidate, status, reason in (
            (train_constant, "PARTIAL_TRAINING_UNIDENTIFIABLE", "TRAINING_UNIDENTIFIABLE"),
            (x + 1e-8 * z, "UNRESOLVED_RANK", "UNRESOLVED_RANK_WITH_BASELINE"),
        ):
            with self.subTest(status=status):
                result = evaluate(x[:, None], np.ones((n, 1)), candidate[:, None],
                                  lagged, labels, people)
                report = result["redundancy"]["topology_vs_baseline"]
                self.assertEqual(report["status"], status)
                self.assertEqual(report["min_verified_redundant_columns"], 0)
                gain = result["paired_gains"]["M0_minus_M1"]
                self.assertEqual(gain["status"], "ABSTAIN")
                self.assertEqual(gain["reason"], reason)
                self.assertFalse(gain["redundant"])
                self.assertEqual(result["status"], "ABSTAIN")

    def test_asymmetric_residuals_do_not_copy_m2_predictions_into_m3(self):
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from tools.paired_feature_ablation.benchmark import _logits

        rng = np.random.default_rng(81)
        n = 160
        x, z, w = rng.normal(size=(3, n))
        people = participants(n)
        y = (w > 0).astype(int)
        topology = x + 1e-3 * z
        lagged = z + 1e-4 * w

        # Independent train-only least-squares oracle: project topology off
        # x, then lagged off [x, topology]. Do not use benchmark helpers.
        def scale(tr, te):
            mean, std = tr.mean(axis=0), tr.std(axis=0)
            return (tr - mean) / std, (te - mean) / std

        def residual(tr, te, base_tr, base_te):
            design_tr = np.column_stack([np.ones(len(tr)), base_tr])
            design_te = np.column_stack([np.ones(len(te)), base_te])
            coef = np.linalg.lstsq(design_tr, tr, rcond=None)[0]
            return tr - design_tr @ coef, te - design_te @ coef

        reference = np.empty(n)
        for group in sorted(set(people)):
            te = people == group
            tr = ~te
            bx, bx_te = scale(x[tr, None], x[te, None])
            top, top_te = scale(topology[tr, None], topology[te, None])
            top, top_te = residual(top, top_te, bx, bx_te)
            m1, m1_te = np.column_stack([bx, top]), np.column_stack([bx_te, top_te])
            lag, lag_te = scale(lagged[tr, None], lagged[te, None])
            lag, lag_te = residual(lag, lag_te, m1, m1_te)
            model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, solver="lbfgs"))
            model.fit(np.column_stack([m1, lag]), y[tr])
            reference[te] = model.decision_function(np.column_stack([m1_te, lag_te]))

        # Capture full-design logits as well as checking the public report.
        full_logits = []

        def capture(train, labels, test):
            logits = _logits(train, labels, test)
            if train.shape[1] == 4:  # x, constant nuisance, topology, lag
                full_logits.append(logits.copy())
            return logits

        with patch("tools.paired_feature_ablation.benchmark._logits", side_effect=capture):
            result = evaluate(x[:, None], np.ones((n, 1)), topology[:, None],
                              lagged[:, None], y, people)
        self.assertEqual(len(full_logits), 8)
        for logits, group in zip(full_logits, sorted(set(people))):
            np.testing.assert_allclose(logits, reference[people == group], rtol=2e-5, atol=2e-5)

        self.assertEqual(result["redundancy"]["lagged_vs_M1"]["min_retained_columns"], 1)
        self.assertEqual(result["redundancy"]["lagged_vs_M1"]["status"], "INDEPENDENT")
        self.assertEqual(result["redundancy"]["topology_vs_M2"]["status"], "UNRESOLVED_RANK")
        self.assertEqual(result["paired_gains"]["M1_minus_M3"]["status"], "DESCRIPTIVE_ONLY")
        self.assertGreater(result["paired_gains"]["M1_minus_M3"]["mean_log_loss_gain"], .3)
        reverse = result["paired_gains"]["M2_minus_M3"]
        self.assertEqual(reverse["status"], "ABSTAIN")
        self.assertFalse(reverse["redundant"])
        self.assertEqual(reverse["reason"], "UNRESOLVED_RANK_WITH_BASELINE")
        loss = np.logaddexp(0., (1 - 2 * y) * reference)
        for group in sorted(set(people)):
            self.assertAlmostEqual(result["models"]["M3"]["by_participant"][group]["log_loss"],
                                   float(loss[people == group].mean()), places=6)
        self.assertGreater(reverse["mean_log_loss_gain"], .3)

    def evaluate_or_reject_ambiguous_rank(self, *args):
        try:
            return evaluate(*args)
        except ValueError as exc:
            # An explicit numerical-rank rejection is safe; unrelated errors
            # must not make these tests pass.
            self.assertRegex(str(exc).lower(), r"rank|precision|collinear|unreliable")
            return None

    def test_representable_offset_copy_cannot_be_new_information(self):
        rng = np.random.default_rng(4)
        n = 160
        x = rng.integers(-100, 101, n).astype(float)
        lagged = rng.normal(size=(n, 1))
        shifted = 1e15 + x
        # This is an exact affine copy in float64, not a quantization example.
        np.testing.assert_array_equal(shifted - 1e15, x)
        for base, candidate in ((x, shifted), (shifted, x)):
            with self.subTest(base_offset=float(base[0] - x[0])):
                result = self.evaluate_or_reject_ambiguous_rank(
                    base[:, None], np.ones((n, 1)), candidate[:, None],
                    lagged, (x > 0).astype(int), participants(n))
                if result is None:
                    continue
                status = result["redundancy"]["topology_vs_baseline"]["status"]
                self.assertIn(status, ("REDUNDANT", "UNRESOLVED_RANK"))
                gain = result["paired_gains"]["M0_minus_M1"]
                self.assertEqual(gain["status"], "ABSTAIN")
                self.assertEqual(gain["redundant"], status == "REDUNDANT")
                self.assertEqual(gain["mean_log_loss_gain"], 0.0)

    def test_subresolution_baseline_direction_cannot_be_credited_to_candidate(self):
        rng = np.random.default_rng(91)
        n = 160
        x = rng.choice([-1., 1.], n)
        z = rng.choice([-1., 1.], n)
        lagged = rng.normal(size=(n, 1))
        for exponent in (35, 43, 45, 47, 49, 50):
            with self.subTest(exponent=exponent):
                epsilon = 2. ** -exponent
                x2 = x + epsilon * z
                recovered = (x2 - x) / epsilon
                # z is exactly in the supplied baseline span, even here.
                np.testing.assert_array_equal(recovered, z)
                result = self.evaluate_or_reject_ambiguous_rank(
                    np.column_stack([x, x2]), np.ones((n, 1)), recovered[:, None],
                    lagged, (z > 0).astype(int), participants(n))
                if result is None:
                    continue
                self.assertEqual(result["redundancy"]["topology_vs_baseline"]["status"],
                                 "REDUNDANT")
                gain = result["paired_gains"]["M0_minus_M1"]
                self.assertEqual(gain["status"], "ABSTAIN")
                self.assertTrue(gain["redundant"])
                self.assertEqual(gain["mean_log_loss_gain"], 0.0)

    def test_shared_design_rejects_inconsistent_holdout_affine_mapping(self):
        rng = np.random.default_rng(37)
        n = 160
        x = rng.integers(-20, 21, n).astype(float)
        ordinary = rng.normal(size=(n, 1))
        people = participants(n)
        labels = (x > 0).astype(int)
        topology = x[:, None]
        lagged = (-3 * x + 9)[:, None]
        nuisance = np.ones((n, 1))

        # The exact mapping is valid on every fold in the control.
        control = evaluate(ordinary, nuisance, topology, lagged, labels, people)
        self.assertEqual(control["models"]["M1"], control["models"]["M2"])

        # Participant "0" is the first holdout. Its changed row is absent
        # from that fold's training set, which still selects y = -3*x + 9.
        inconsistent = lagged.copy()
        inconsistent[0, 0] += 1
        train = people != "0"
        np.testing.assert_array_equal(inconsistent[train], lagged[train])
        with self.assertRaisesRegex(ValueError, r"inconsistent holdout mapping"):
            evaluate(ordinary, nuisance, topology, inconsistent, labels, people)

    def test_equivalent_spans_do_not_hide_different_model_losses(self):
        rng = np.random.default_rng(120)
        n = 160
        x, z = rng.normal(size=(2, n))
        y = (x + .6 * z + rng.normal(0, .7, n) > 0).astype(int)
        ordinary = rng.normal(size=(n, 1))
        result = self.evaluate_or_reject_ambiguous_rank(
            ordinary, np.ones((n, 1)), np.column_stack([x, z]),
            np.column_stack([x, x + z]), y, participants(n))
        if result is None:
            self.skipTest("equivalent span rejected; paired-loss reporting not exercised")
        # The two blocks span the same space. A ridge fit may still differ
        # by basis; a redundant contrast must not silently report a false zero.
        for a, b in (("M0", "M1"), ("M0", "M2"), ("M1", "M3"), ("M2", "M3")):
            with self.subTest(contrast=f"{a}_minus_{b}"):
                gain = result["paired_gains"][f"{a}_minus_{b}"]
                if gain["mean_log_loss_gain"] is None:
                    self.assertEqual(gain["status"], "ABSTAIN")
                    self.assertTrue(gain["reason"])
                    self.assertTrue(gain["by_participant"] is None or
                                    all(v is None for v in gain["by_participant"].values()))
                    continue
                losses_a = result["models"][a]["by_participant"]
                losses_b = result["models"][b]["by_participant"]
                expected = {p: losses_a[p]["log_loss"] - losses_b[p]["log_loss"]
                            for p in losses_a}
                self.assertEqual(set(gain["by_participant"]), set(expected))
                for p, difference in expected.items():
                    self.assertAlmostEqual(gain["by_participant"][p], difference, places=10)
                self.assertAlmostEqual(gain["mean_log_loss_gain"],
                                       float(np.mean(list(expected.values()))), places=10)

    def test_redundant_contrast_reports_actual_different_losses(self):
        # Isolate reporting from rank detection: simulate a projector that
        # certifies the two equivalent spans, even if the real one abstains.
        # The real classifier still fits both parameterizations separately.
        def project(base_tr, base_te, add_tr, add_te, **kwargs):
            total = add_tr.shape[1]
            redundant = base_tr.shape[1] > 2
            kept = 0 if redundant else total
            info = {"total_columns": total, "retained_columns": kept,
                    "redundant_columns": total - kept,
                    "ambiguous_columns": 0,
                    "min_residual_ratio": 0. if redundant else 1.,
                    "max_r2": 1. if redundant else 0.,
                    "status": "REDUNDANT" if redundant else "INDEPENDENT"}
            return add_tr[:, :kept], add_te[:, :kept], info

        rng = np.random.default_rng(120)
        n = 160
        x, z = rng.normal(size=(2, n))
        y = (x + .6 * z + rng.normal(0, .7, n) > 0).astype(int)
        ordinary = rng.normal(size=(n, 1))
        with patch("tools.paired_feature_ablation.benchmark._residualize_against_base",
                   side_effect=project):
            result = evaluate(ordinary, np.ones((n, 1)), np.column_stack([x, z]),
                              np.column_stack([x, x + z]), y, participants(n))

        m2 = result["models"]["M2"]["by_participant"]
        m3 = result["models"]["M3"]["by_participant"]
        expected = {p: m2[p]["log_loss"] - m3[p]["log_loss"] for p in m2}
        mean = float(np.mean(list(expected.values())))
        self.assertGreater(abs(mean), 1e-6)  # Exercise a genuinely unequal fit.
        gain = result["paired_gains"]["M2_minus_M3"]
        self.assertEqual(gain["status"], "ABSTAIN")
        self.assertTrue(gain["redundant"])
        self.assertEqual(set(gain["by_participant"]), set(expected))
        for p, difference in expected.items():
            self.assertAlmostEqual(gain["by_participant"][p], difference, places=10)
        self.assertAlmostEqual(gain["mean_log_loss_gain"], mean, places=10)


if __name__ == "__main__":
    unittest.main()
