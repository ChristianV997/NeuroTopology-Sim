from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from tools.research_workflow.lanes import (
    audit_reconstruction, audit_replay, audit_spd_decisions, extract_local_physiology, join_physiology,
    audit_waveform_decisions, predict_sleep_local, run_eegnet_fold, run_local_bids, score_sleep,
)


class LaneTests(unittest.TestCase):
    def test_spd_same_split(self):
        from tools.spd_matched_benchmark.benchmark import synthetic_benchmark
        result = synthetic_benchmark()
        self.assertFalse(result["scientific_pass"])
        self.assertIn("sheaf", result["models"])

    def test_site_transfer(self):
        from tools.research_workflow.lanes import run_spd_site_transfer
        from tools.research_workflow.synthetic import make_demo
        args, kw = make_demo()
        x, y, people = args
        sites = ["site-a" if int(p[-2:]) < 3 else "site-b" for p in people]
        result = run_spd_site_transfer(x, y.astype(str).tolist(), people, sites,
                                       channel_ids=kw["channel_ids"], reference=kw["reference"],
                                       unit=kw["units"], shrinkage=0.1,
                                       edges=(((0, 1), (1, 2)),))
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertFalse(result["scientific_pass"])

    def test_sleep_aligned(self):
        from tools.neurotech_benchmark.sleep_scoring import SleepEpoch
        keys = [SleepEpoch("r", i * 3000, 100) for i in range(2)]
        result = score_sleep(["WAKE", "N2"], ["WAKE", "N2"], reference_epoch_ids=keys,
                             prediction_epoch_ids=keys, reference_source_id="truth",
                             prediction_source_id="prediction")
        self.assertEqual(result["accuracy"], 1)
        self.assertFalse(result["scientific_pass"])

    def test_reconstruction_mask(self):
        from tools.neurotech_benchmark.reconstruction import ReconstructionProvenance
        from tools.neurotech_benchmark.zuna_mask_plan import plan_zuna_mask
        x = np.arange(128, dtype=float).reshape(2, 64)
        observed = np.ones_like(x, dtype=bool)
        requested = np.zeros_like(observed)
        requested[0, 0] = True
        plan = plan_zuna_mask(observed, requested, sfreq_hz=256)
        report = audit_reconstruction(
            x, x.copy(), observed_mask=observed, requested_mask=requested,
            model_input_mask=observed & ~plan.expanded_mask,
            measured_channel_ids=("a", "b"), reconstruction_channel_ids=("a", "b"),
            sfreq_hz=256, reference="synthetic", units="arbitrary",
            provenance=ReconstructionProvenance("measurement", "prediction", "synthetic", 1))
        self.assertEqual(report["requested_measured"]["count"], 1)
        self.assertEqual(report["collateral_measured"]["count"], 31)

    def test_frozen_spd_decoder(self):
        rng = np.random.default_rng(3)
        z = rng.normal(size=(8, 3, 3))
        cov = z @ z.swapaxes(1, 2) + np.eye(3)
        report = audit_spd_decisions(
            cov[:4], ["a", "b", "a", "b"], ["p1", "p1", "p2", "p2"],
            cov[4:], cov[4:].copy(), ["a", "b", "a", "b"], ["p3", "p3", "p4", "p4"],
            decoder_id="synthetic-decoder", channel_ids=("a", "b", "c"),
            measured_channel_ids=("a", "b", "c"), reconstructed_channel_ids=("a", "b", "c"),
            reference="synthetic", covariance_units="arbitrary",
            measured_row_ids=("r4", "r5", "r6", "r7"),
            reconstructed_row_ids=("r4", "r5", "r6", "r7"), reconstruction_id="copy")
        self.assertFalse(report["scientific_pass"])

    def test_waveform_decision_bridge(self):
        from tools.neurotech_benchmark.reconstruction import ReconstructionProvenance
        rng = np.random.default_rng(9)
        train = rng.normal(size=(4, 2, 32))
        train[0::2, 0] += 2
        train[1::2, 1] += 2
        measured = train.copy()
        predicted = measured.copy()
        rows = ("e1", "e2", "e3", "e4")
        t = ("t1", "t2", "t3", "t4")
        observed = np.zeros((4, 2), dtype=bool)
        observed[:, 0] = True
        report = audit_waveform_decisions(
            train, ["a", "b", "a", "b"], ["p1"] * 4, measured, predicted,
            ["a", "b", "a", "b"], ["p2"] * 4,
            training_bindings={k: t for k in ("signal", "label", "participant")},
            evaluation_bindings={k: rows for k in
                                 ("measured", "reconstruction", "label", "participant",
                                  "measured_mask", "masked_mask")},
            decoder_id="test", channel_ids=("a", "b"), measured_channel_ids=("a", "b"), reconstructed_channel_ids=("a", "b"),
            reference="synthetic", units="arbitrary", sfreq_hz=128,
            measured_mask=observed, masked_mask=~observed,
            provenance=ReconstructionProvenance("source", "copy", "synthetic"))
        self.assertFalse(report["scientific_pass"])
        self.assertEqual(report["training_alignment"], "DECLARED_ROW_IDS_MATCH")
        self.assertEqual(report["equal_participant_mean"]["flip_rate"], 0)

    def test_replay_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            report = audit_replay(np.arange(256, dtype=float), work_dir=tmp, chunk_size=32,
                                  interrupt_after_windows=2)
            self.assertTrue(report["equivalence"]["clean_vs_resumed"])
            with self.assertRaisesRegex(ValueError, "empty"):
                audit_replay(np.arange(256), work_dir=tmp, chunk_size=32,
                             interrupt_after_windows=2)

    def test_replay_requires_actual_interruption_and_resume(self):
        with TemporaryDirectory() as tmp:
            for count in (-1, 0, True, 4, 5):
                with self.subTest(count=count), self.assertRaises(ValueError):
                    audit_replay(np.arange(64.), work_dir=tmp, chunk_size=16,
                                 interrupt_after_windows=count)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_replay_rejects_complex_and_empty_signals(self):
        with TemporaryDirectory() as tmp:
            for signal in (np.ones((64, 2), dtype=complex) * 1j, np.empty((64, 0))):
                with self.subTest(shape=signal.shape), self.assertRaisesRegex(ValueError, "real numeric"):
                    audit_replay(signal, work_dir=tmp, chunk_size=16, interrupt_after_windows=2)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_stream_clock_gap(self):
        from tools.research_workflow.lanes import audit_stream_batch
        report = audit_stream_batch("synthetic", [(0, 0.), (1, .01), (3, .03)],
                                    clock_correction_s=0., arrival_time_s=.04,
                                    nominal_sfreq_hz=100.)
        self.assertEqual(report["missing_count"], 1)

    def test_training_requires_authorization(self):
        with self.assertRaisesRegex(ValueError, "authorization"):
            run_eegnet_fold(None, None, None, None, None, None, sfreq=128,
                            train_layout=None, test_layout=None)

    def test_sleep_requires_trusted_model_and_data(self):
        with self.assertRaisesRegex(ValueError, "authorization"):
            predict_sleep_local(None)

    def test_bids_requires_authorization(self):
        with self.assertRaisesRegex(ValueError, "authorization"):
            run_local_bids(".", "ds003969")
        with TemporaryDirectory() as tmp:
            from unittest.mock import patch
            with patch("tools.neurotech_benchmark.bids_matched.run", return_value={"fixture": True}) as run:
                self.assertEqual(run_local_bids(tmp, "ds003969", authorize_local_data=True), {"fixture": True})
                run.assert_called_once_with(tmp, "ds003969", n_folds=5, seed=0)

    def test_physiology_requires_authorization(self):
        with self.assertRaisesRegex(ValueError, "authorization"):
            extract_local_physiology("not-a-recording", {})
        with self.assertRaises(ValueError):
            join_physiology([])
