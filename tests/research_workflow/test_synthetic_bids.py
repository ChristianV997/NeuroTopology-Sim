"""Local synthetic BIDS round trip; never fetch recordings or weights."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np


def backend_required_or_available():
    return (os.environ.get("NTS_REQUIRE_BIDS_BACKEND") == "1" or
            all(importlib.util.find_spec(x) is not None for x in ("mne", "mne_bids", "pyriemann")))


@unittest.skipUnless(backend_required_or_available(), "MNE-BIDS/pyRiemann unavailable")
class SyntheticBidsTests(unittest.TestCase):
    def test_registered_local_roundtrip(self):
        import mne
        from mne_bids import BIDSPath, write_raw_bids
        from tools.research_workflow.lanes import run_local_bids

        rng = np.random.default_rng(20261231)
        sfreq = 128
        names = ["C1", "C2", "C3", "C4"]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for participant in range(1, 5):
                for task, frequency in (("med1breath", 10), ("think1", 18)):
                    time = np.arange(6 * sfreq) / sfreq
                    signal = rng.normal(0, 0.2e-6, (4, len(time)))
                    signal[0] += 2e-6 * np.sin(2 * np.pi * frequency * time)
                    raw = mne.io.RawArray(signal, mne.create_info(names, sfreq, "eeg"),
                                          verbose="ERROR")
                    path = BIDSPath(subject=str(participant), task=task, root=root,
                                    datatype="eeg")
                    write_raw_bids(raw, path, format="BrainVision", allow_preload=True,
                                   overwrite=False, verbose="ERROR")
            result = run_local_bids(root, "ds003969", authorize_local_data=True,
                                    n_folds=2, seed=7, l_freq=None, h_freq=None,
                                    resample_hz=None, window_seconds=2,
                                    start_seconds=0, windows_per_recording=2)
            self.assertEqual(result["n_participants"], 4)
            self.assertEqual(result["n_epochs"], 16)
            self.assertEqual(result["label_names"], ["meditation", "thinking"])
            self.assertFalse(result["scientific_pass"])
            self.assertEqual(set(result["result"]["mean_accuracy"]),
                             {"spectral", "pyriemann", "nts_level_t_proxy"})


if __name__ == "__main__":
    unittest.main()
