import unittest
import numpy as np
from tools.research_input_bundle import build_bundle


class BundleTests(unittest.TestCase):
    def fixture(self):
        return (np.zeros((2, 2, 4)), np.array([0, 1]), ["p1", "p2"]), dict(
            channel_ids=["C1", "C2"], reference="average", units="uV", sfreq=100.,
            dataset_id="synthetic", valid=np.array([True, True]),
            windows=[dict(clock="native", recording=p, start=0, stop=4) for p in ("r1", "r2")])

    def test_valid(self):
        args, kw = self.fixture()
        bundle = build_bundle(*args, **kw)
        self.assertEqual(bundle.runner_args()[1]["dataset_id"], "synthetic")

    def test_invalid(self):
        for change in (dict(valid=np.array([True, False])), dict(channel_ids=["C1", "C1"]),
                       dict(sfreq=float("nan")), dict(windows=[])):
            args, kw = self.fixture()
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_bundle(*args, **dict(kw, **change))

    def test_recording_cannot_cross_participants(self):
        args, kw = self.fixture()
        kw["windows"][1].update(recording="r1", start=2, stop=6)
        with self.assertRaises(ValueError):
            build_bundle(*args, **kw)

    def test_manifest_is_immutable_and_detached(self):
        args, kw = self.fixture()
        bundle = build_bundle(*args, **kw)
        kw["windows"][0]["start"] = 99
        self.assertEqual(bundle.manifest()[0]["start"], 0)
        self.assertEqual(bundle.manifest()[0]["participant"], "p1")
        with self.assertRaises(TypeError):
            bundle.manifest()[0]["start"] = 99

    def test_masked_participants_rejected(self):
        args, kw = self.fixture()
        with self.assertRaises(ValueError):
            build_bundle(args[0], args[1], np.ma.array(args[2], mask=[False, True]), **kw)

    def test_arrays_cannot_mutate_manifest_aligned_data(self):
        args, kw = self.fixture()
        bundle = build_bundle(*args, **kw)
        args[0][0, 0, 0] = 7
        self.assertEqual(bundle.X[0, 0, 0], 0)
        for array in (bundle.X, bundle.y):
            with self.assertRaises(ValueError):
                array.setflags(write=True)

    def test_duplicate_window(self):
        args, kw = self.fixture()
        kw["windows"][1] = kw["windows"][0]
        with self.assertRaises(ValueError):
            build_bundle(*args, **kw)
