"""Real optional backends on artificial signals only."""
import importlib.util
import os
import unittest

import numpy as np


def present(name):
    return importlib.util.find_spec(name) is not None


def optional_or_required(*names):
    return os.environ.get("NTS_REQUIRE_OPTIONAL_BACKENDS") == "1" or all(map(present, names))


class OptionalBackendTests(unittest.TestCase):
    @unittest.skipUnless(optional_or_required("neurokit2"), "NeuroKit2 unavailable")
    def test_neurokit_synthetic_body(self):
        import neurokit2 as nk
        from shared.data_loaders.physiology_types import PhysiologyChunk
        from tools.neurotech_benchmark.body_features import body_features
        fs, seconds = 250, 30
        signal = np.asarray(nk.ecg_simulate(duration=seconds, sampling_rate=fs,
                                            heart_rate=70, random_state=7))
        n = len(signal)
        chunk = PhysiologyChunk(
            chunk_index=0, start_sample=0, end_sample=n, start_time_s=0., end_time_s=n/fs,
            timestamps=(np.arange(n)/fs).tolist(), channel_names=["ECG"],
            channel_types=["ECG"], units={"ECG": "V"}, sample_rate_hz=fs,
            data=signal[None, :], finite_status=True, bad_channel_flags={},
            source_checksum="synthetic-fixture", provenance_origin="synthetic",
            is_synthetic=True)
        arrays, summary = body_features([chunk], {"ECG": "V"}, seconds)
        self.assertEqual(summary["windows_kept"], 1)
        self.assertTrue(summary["is_synthetic"])
        self.assertTrue(np.isfinite(arrays["body"]).all())

    @unittest.skipUnless(optional_or_required("moabb", "pyriemann"), "MOABB/pyRiemann unavailable")
    def test_moabb_subject_split(self):
        from tools.research_workflow.lanes import run_moabb_synthetic
        from tools.research_workflow.synthetic import make_demo
        args, kw = make_demo()
        result = run_moabb_synthetic(*args, kw["channel_ids"], data_is_synthetic=True)
        self.assertFalse(result["scientific_pass"])
