import unittest

import numpy as np

from tools.neurotech_benchmark.reconstruction import ReconstructionProvenance
from tools.reconstruction_decision_audit import audit_decisions, fit_bound_centroid, fit_centroid
from tools.reconstruction_decision_audit.audit import _mean_mse, _mean_square_error


def row_bindings(n):
    ids = tuple(f"epoch-{i}" for i in range(n))
    return {key: ids for key in ("measured_row_ids", "reconstruction_row_ids", "label_row_ids",
                                 "participant_row_ids", "measured_mask_row_ids", "masked_mask_row_ids")}


class DecisionAuditTests(unittest.TestCase):
    def setUp(self):
        self.wave = np.array([1., -1., 1., -1.]) * .001
        self.x = np.zeros((4, 2, 4))
        self.x[:, 1] = np.array([-1., 1., -1., 1.])[:, None] * self.wave
        self.labels = ("a", "b", "a", "b")
        self.meta = dict(channel_ids=("C1", "C2"), reference="common", units="V", sfreq_hz=100.)
        self.decoder = fit_centroid(self.x, self.labels, ("train1", "train1", "train2", "train2"),
                                    decoder_id="centroid-v1", **self.meta)

    def audit(self, y, **overrides):
        args = dict(measured_mask=np.tile([True, False], (4, 1)),
                    masked_mask=np.tile([False, True], (4, 1)),
                    measured_channel_ids=self.meta["channel_ids"],
                    reconstruction_channel_ids=self.meta["channel_ids"],
                    reference="common", units="V", sfreq_hz=100.,
                    provenance=ReconstructionProvenance("measure", "recon", "synthetic"),
                    **row_bindings(4))
        args.update(overrides)
        return audit_decisions(self.decoder, self.x, y, self.labels,
                               ("p1", "p1", "p1", "p2"), **args)

    def test_low_mse_can_flip_decisions(self):
        bad = self.x.copy()
        bad[:2, 1] *= -1
        good = self.x.copy()
        good[:, 1] += .1  # orthogonal to the discriminating waveform
        a, b = self.audit(bad), self.audit(good)
        self.assertLess(a.equal_participant_mean.withheld_mse, b.equal_participant_mean.withheld_mse)
        self.assertGreater(a.equal_participant_mean.flip_rate, b.equal_participant_mean.flip_rate)
        self.assertEqual(b.equal_participant_mean.flip_rate, 0.)
        self.assertEqual(a.by_participant["p1"].introduced_error_rate, 2 / 3)
        self.assertFalse(a.scientific_pass)

    def test_identity_and_equal_participant_weighting(self):
        y = self.x.copy()
        y[0, 1] *= -1
        result = self.audit(y)
        self.assertAlmostEqual(result.equal_participant_mean.flip_rate, 1 / 6)
        self.assertEqual(result.equal_participant_mean.epochs, 4)
        self.assertEqual(self.audit(self.x).equal_participant_mean.flip_rate, 0.)
        self.assertEqual(result.decoder_estimand_version, self.decoder.estimand_version)
        self.assertEqual(result.decoder_estimand_version, "unit_l2_epoch_centroid_chord_v2")

    def test_frozen_storage_and_training_identity(self):
        with self.assertRaises(ValueError):
            self.decoder.centroids[0, 0, 0] = 2
        with self.assertRaises(ValueError):
            self.decoder.centroids.setflags(write=True)
        args = dict(measured_mask=np.tile([True, False], (4, 1)),
                    masked_mask=np.tile([False, True], (4, 1)),
                    measured_channel_ids=("C1", "C2"), reconstruction_channel_ids=("C1", "C2"),
                    reference="common", units="V", sfreq_hz=100.,
                    provenance=ReconstructionProvenance("measure", "recon", "synthetic"),
                    **row_bindings(4))
        with self.assertRaisesRegex(ValueError, "overlap"):
            audit_decisions(self.decoder, self.x, self.x, self.labels, ["train1"] * 4, **args)

    def test_metadata_and_masks_fail_closed(self):
        for kw in (dict(units="uV"), dict(reference="other"), dict(sfreq_hz=99.),
                   dict(reconstruction_channel_ids=("C2", "C1")),
                   dict(measured_mask=np.ones((4, 2), dtype=bool)),
                   dict(masked_mask=np.ma.array(np.tile([False, True], (4, 1)), mask=False))):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.audit(self.x, **kw)

    def test_nonfinite_and_masked_signals_rejected(self):
        y = self.x.copy()
        y[0, 0, 0] = np.nan
        for a in (y, np.ma.array(self.x, mask=False)):
            with self.assertRaises(ValueError):
                self.audit(a)

    def test_nested_masks_and_observed_corruption_rejected(self):
        nested = [np.ma.array(self.x[0], mask=True), *self.x[1:]]
        with self.assertRaisesRegex(ValueError, "masked"):
            fit_centroid(nested, self.labels, ("t1", "t1", "t2", "t2"),
                         decoder_id="d", **self.meta)
        roles = [np.ma.array([True, False], mask=[True, False]),
                 *np.tile([True, False], (3, 1))]
        with self.assertRaisesRegex(ValueError, "masked"):
            self.audit(self.x, measured_mask=roles)
        altered = self.x.copy()
        altered[:, 0] += 1
        with self.assertRaisesRegex(ValueError, "observed channels changed"):
            self.audit(altered)

    def test_unaccounted_channel_rejected(self):
        x = np.zeros((2, 3, 4))
        x[:, 1] = np.array([-1., 1.])[:, None] * self.wave
        model = fit_centroid(x, ("a", "b"), ("t1", "t2"), decoder_id="d",
                             channel_ids=("C1", "C2", "C3"), reference="common",
                             units="V", sfreq_hz=100.)
        with self.assertRaisesRegex(ValueError, "measured or deliberately withheld"):
            audit_decisions(model, x, x, ("a", "b"), ("p1", "p2"),
                            measured_mask=np.tile([True, False, False], (2, 1)),
                            masked_mask=np.tile([False, True, False], (2, 1)),
                            measured_channel_ids=model.channel_ids,
                            reconstruction_channel_ids=model.channel_ids, reference="common",
                            units="V", sfreq_hz=100.,
                            provenance=ReconstructionProvenance("m", "r", "synthetic"),
                            **row_bindings(2))

    def test_extreme_independent_rescaling_preserves_waveform_decisions(self):
        scales = np.array([1e-250, 1e250, 1e250, 1e-250])[:, None, None]
        scaled = self.x * scales
        model = fit_centroid(scaled, self.labels, ("train1", "train1", "train2", "train2"),
                             decoder_id="scaled", **self.meta)
        self.assertEqual(model.predict(scaled), self.labels)
        self.assertEqual(model.predict(self.x), self.decoder.predict(self.x))
        self.assertEqual(self.decoder.predict(scaled), self.labels)
        with self.assertRaisesRegex(ValueError, "zero waveform"):
            model.predict(np.zeros_like(self.x))

    def test_relative_contrasts_preserve_near_tie(self):
        train = np.array([[[1., 0., 0., 0.]], [[1., 1e-8, 0., 0.]]])
        model = fit_centroid(train, ("a", "b"), ("t1", "t2"), decoder_id="d",
                             channel_ids=("C",), reference="r", units="V", sfreq_hz=100.)
        query = np.array([[[0., 1e-8, 1., 0.]]])
        # Both absolute squared distances round to 2; their contrast is negative.
        absolute = np.sum((query - model.centroids) ** 2, axis=(1, 2))
        np.testing.assert_array_equal(absolute, [2., 2.])
        relative = model.relative_distances(query)
        self.assertEqual(relative[0, 0], 0.)
        self.assertLess(relative[0, 1], 0.)
        self.assertEqual(model.predict(query), ("b",))

    def test_multiclass_local_contrast_preserves_nonreference_tie(self):
        train = np.array([[1., 0., 0., 0.], [0., 1., 0., 0.],
                          [0., 1., 1e-8, 0.]])[:, None, :]
        model = fit_centroid(train, ("a", "b", "c"), ("p", "q", "r"),
                             decoder_id="d", channel_ids=("C",), reference="r",
                             units="V", sfreq_hz=100.)
        self.assertEqual(model.predict(train[2:]), ("c",))

    def test_replaced_model_cannot_assert_checked_training_alignment(self):
        from dataclasses import replace
        self.decoder = replace(self.decoder, training_row_ids=("invented",))
        self.assertEqual(self.audit(self.x).training_alignment, "UNVERIFIED_POSITIONAL")

    def test_mse_numerical_range_and_stable_aggregation(self):
        for value in (1e-200, 1e200):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "MSE range"):
                _mean_square_error(np.array([value]))
        self.assertEqual(_mean_square_error(np.array([0., 0.])), 0.)
        # A raw square overflows, but its mean is representable.
        error = np.zeros(1000)
        error[0] = 1e155
        self.assertAlmostEqual(_mean_square_error(error) / 1e307, 1.)
        self.assertEqual(_mean_mse([1e308, 1e308]), 1e308)
        with self.assertRaisesRegex(ValueError, "aggregate MSE"):
            _mean_mse([np.nextafter(0., 1.), 0.])

    def test_audit_rejects_unrepresentable_mse(self):
        y = self.x.copy()
        y[0, 1] *= -1
        for scale in (1e-200, 1e200):
            args = dict(measured_mask=np.tile([True, False], (4, 1)),
                        masked_mask=np.tile([False, True], (4, 1)),
                        measured_channel_ids=self.meta["channel_ids"],
                        reconstruction_channel_ids=self.meta["channel_ids"],
                        reference="common", units="V", sfreq_hz=100.,
                        provenance=ReconstructionProvenance("measure", "recon", "synthetic"),
                        **row_bindings(4))
            with self.subTest(scale=scale), self.assertRaisesRegex(ValueError, "range"):
                audit_decisions(self.decoder, self.x * scale, y * scale, self.labels,
                                ("p1", "p1", "p1", "p2"), **args)

    def test_audit_rescaling_preserves_decisions_not_physical_mse(self):
        y = self.x.copy()
        y[0, 1] *= -1
        baseline = self.audit(y)
        for scale in (1e-70, 1e70):
            with self.subTest(scale=scale):
                args = dict(measured_mask=np.tile([True, False], (4, 1)),
                            masked_mask=np.tile([False, True], (4, 1)),
                            measured_channel_ids=self.meta["channel_ids"],
                            reconstruction_channel_ids=self.meta["channel_ids"],
                            reference="common", units="V", sfreq_hz=100.,
                            provenance=ReconstructionProvenance("measure", "recon", "synthetic"),
                            **row_bindings(4))
                result = audit_decisions(self.decoder, self.x * scale, y * scale, self.labels,
                                         ("p1", "p1", "p1", "p2"), **args)
                self.assertEqual(result.rows, baseline.rows)
                self.assertAlmostEqual(result.equal_participant_mean.withheld_mse / scale**2,
                                       baseline.equal_participant_mean.withheld_mse)

    def test_paired_inputs_require_independent_matching_unique_row_ids(self):
        ids = row_bindings(4)["measured_row_ids"]
        result = self.audit(self.x)
        self.assertEqual(tuple(row.row_id for row in result.rows), ids)
        for key in row_bindings(4):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "row IDs"):
                self.audit(self.x, **{key: ids[::-1]})
            with self.subTest(duplicate=key), self.assertRaisesRegex(ValueError, "row IDs"):
                self.audit(self.x, **{key: (ids[0],) * 4})

    def test_bound_training_checks_alignment_and_evaluation_overlap(self):
        ids = ("train-0", "train-1", "train-2", "train-3")
        kw = dict(signal_row_ids=ids, label_row_ids=ids, participant_row_ids=ids,
                  decoder_id="bound", **self.meta)
        people = ("train1", "train1", "train2", "train2")
        for key in ("signal_row_ids", "label_row_ids", "participant_row_ids"):
            for bad in (ids[::-1], (ids[0],) * 4):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    fit_bound_centroid(self.x, self.labels, people, **(kw | {key: bad}))
        self.decoder = fit_bound_centroid(self.x, self.labels, people, **kw)
        self.assertEqual(self.audit(self.x).training_alignment, "DECLARED_ROW_IDS_MATCH")
        with self.assertRaisesRegex(ValueError, "row IDs overlap"):
            self.audit(self.x, **{key: ids for key in row_bindings(4)})
        self.decoder = fit_centroid(self.x, self.labels, people, decoder_id="legacy", **self.meta)
        self.assertEqual(self.audit(self.x).training_alignment, "UNVERIFIED_POSITIONAL")

    def _scaled_audit(self, x, y, labels, participants):
        n = len(x)
        return audit_decisions(self.decoder, x, y, labels, participants,
                               measured_mask=np.tile([True, False], (n, 1)),
                               masked_mask=np.tile([False, True], (n, 1)),
                               measured_channel_ids=self.meta["channel_ids"],
                               reconstruction_channel_ids=self.meta["channel_ids"],
                               reference="common", units="V", sfreq_hz=100.,
                               provenance=ReconstructionProvenance("measure", "recon", "synthetic"),
                               **row_bindings(n))

    def test_unrepresentable_mse_is_rejected_not_reported_as_zero(self):
        y = self.x.copy()
        y[0, 1] *= -1
        people = ("p1", "p1", "p1", "p2")
        for scale in (1e-160, 1e-170, 1e-200):
            with self.subTest(scale=scale):
                # The decisions still differ, so "zero error" would be false.
                self.assertNotEqual(self.decoder.predict(self.x * scale),
                                    self.decoder.predict(y * scale))
                with self.assertRaisesRegex(ValueError, "MSE range"):
                    self._scaled_audit(self.x * scale, y * scale, self.labels, people)
            # Identical signals have an exact zero error at any scale.
            same = self._scaled_audit(self.x * scale, self.x * scale, self.labels, people)
            self.assertEqual(same.equal_participant_mean.withheld_mse, 0.)

    def test_large_mse_aggregate_does_not_overflow(self):
        x = np.tile(self.x[:2], (16, 1, 1)) * 2e156
        y = x.copy()
        y[:, 1] *= -1
        labels = ("a", "b") * 16
        expected = (2 * 2e153) ** 2  # every withheld sample differs by twice its size
        result = self._scaled_audit(x, y, labels, ("p1",) * 16 + ("p2",) * 16)
        for summary in (*result.by_participant.values(), result.equal_participant_mean):
            self.assertAlmostEqual(summary.withheld_mse / expected, 1.)

    def test_rounding_residue_of_cancelling_class_is_not_a_direction(self):
        t = np.arange(16) * 2 * np.pi / 16
        # Three phases 120 degrees apart cancel exactly, but not in floating point.
        a = [np.stack([np.sin(t + k * 2 * np.pi / 3), np.cos(t + k * 2 * np.pi / 3)])
             for k in range(3)]
        b = np.stack([np.sin(2 * t), np.cos(2 * t)])
        with self.assertRaisesRegex(ValueError, "cancel"):
            fit_centroid(np.stack([*a, b]), ("a", "a", "a", "b"), ("t",) * 4,
                         decoder_id="residue", **self.meta)
        # A small but real class average is still a direction.
        other = np.stack([np.sin(3 * t), np.cos(3 * t)])
        small = np.stack([a[0], -a[0] + 1e-3 * b, other])
        model = fit_centroid(small, ("a", "a", "b"), ("t",) * 3, decoder_id="small", **self.meta)
        self.assertEqual(model.predict(np.stack([b, other * 7])), ("a", "b"))

    def test_zero_or_cancelling_training_waveforms_abstain(self):
        with self.assertRaisesRegex(ValueError, "zero waveform"):
            fit_centroid(np.zeros_like(self.x), self.labels, ("t",) * 4,
                         decoder_id="zero", **self.meta)
        cancelling = self.x.copy()
        cancelling[2] *= -1  # class a cancels exactly
        with self.assertRaisesRegex(ValueError, "zero waveform"):
            fit_centroid(cancelling, self.labels, ("t",) * 4, decoder_id="cancel", **self.meta)
