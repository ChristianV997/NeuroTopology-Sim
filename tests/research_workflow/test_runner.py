import json
import unittest
from unittest.mock import patch

import numpy as np

from tools.research_workflow import capability_report, run_bundle, run_matched
from tools.research_workflow.synthetic import make_demo


class RunnerTests(unittest.TestCase):
    def test_discovery_not_scientific_validation(self):
        report = capability_report()
        self.assertEqual(report["status"], "DISCOVERY_ONLY")
        self.assertFalse(report["scientific_pass"])

    def test_missing_backend_abstains_without_substitution(self):
        report = capability_report()
        report["dependencies"]["matched"]["pyriemann"] = False
        with patch("tools.research_workflow.runner.capability_report", return_value=report):
            args, kw = make_demo()
            result = run_matched(*args, **kw)
        self.assertEqual(result["status"], "ABSTAIN_MISSING_DEPENDENCIES")
        self.assertIsNone(result["matched"])

    def test_broken_transitive_import_abstains(self):
        report = capability_report()
        for name in report["dependencies"]["matched"]:
            report["dependencies"]["matched"][name] = True
        with patch("tools.research_workflow.runner.capability_report", return_value=report), \
             patch("tools.research_workflow.runner.import_module",
                   side_effect=ModuleNotFoundError("missing", name="array_api_compat")):
            args, kw = make_demo()
            result = run_matched(*args, **kw)
        self.assertEqual(result["missing"], ["array_api_compat"])
        self.assertIsNone(result["matched"])

    def test_missing_backend_does_not_hide_invalid_inputs(self):
        report = capability_report()
        report["dependencies"]["matched"]["pyriemann"] = False
        with patch("tools.research_workflow.runner.capability_report", return_value=report):
            args, kw = make_demo()
            bad = args[0].copy()
            bad[0, 0, 0] = np.nan
            with self.assertRaisesRegex(ValueError, "finite"):
                run_matched(bad, *args[1:], **kw)
            with self.assertRaisesRegex(ValueError, "channels"):
                run_matched(*args, **{**kw, "channel_ids": ["a"]})
            folds = {**kw["held_out"], "fold-b": ("p00",)}
            with self.assertRaisesRegex(ValueError, "partition"):
                run_matched(*args, **{**kw, "held_out": folds})

    def test_preflight_checks_training_classes_and_accepts_mappings(self):
        from types import MappingProxyType

        report = capability_report()
        report["dependencies"]["matched"]["pyriemann"] = False
        with patch("tools.research_workflow.runner.capability_report", return_value=report):
            args, kw = make_demo()
            mapped = MappingProxyType(kw["held_out"])
            self.assertEqual(run_matched(*args, **{**kw, "held_out": mapped})["status"],
                             "ABSTAIN_MISSING_DEPENDENCIES")
            labels = np.array([0, 0, 1, 1])
            with self.assertRaisesRegex(ValueError, "training fold"):
                run_matched(args[0][:4], labels, ["a", "a", "b", "b"],
                            **{**kw, "held_out": MappingProxyType({"A": ["a"], "B": ["b"]})})

    def test_invalid_metadata_is_not_hidden_by_missing_backend(self):
        report = capability_report()
        report["dependencies"]["matched"]["pyriemann"] = False
        with patch("tools.research_workflow.runner.capability_report", return_value=report):
            args, kw = make_demo()
            for change in ({"sfreq": float("nan")}, {"sfreq": 10 ** 400},
                           {"units": ""}, {"reference": " "},
                           {"nuisance": np.zeros((len(args[1]), 1)), "nuisance_names": ["constant"]},
                           {"nuisance_names": ["motion"]}):
                with self.subTest(change=tuple(change)), self.assertRaises(ValueError):
                    run_matched(*args, **{**kw, **change})

    def test_mask_rejected(self):
        args, kw = make_demo()
        x = np.ma.array(args[0], mask=False)
        x.mask[0, 0, 0] = True
        with self.assertRaisesRegex(ValueError, "masked"):
            run_matched(x, *args[1:], **kw)

    def test_real_matched_baselines(self):
        if not capability_report()["dependencies"]["matched"]["pyriemann"]:
            self.skipTest("pyriemann unavailable")
        args, kw = make_demo()
        result = run_matched(*args, **kw)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertFalse(result["scientific_pass"])
        self.assertEqual(set(result["matched"]["participant_accuracy"]),
                         {"spectral", "pyriemann", "nts_level_t_proxy"})
        for scores in result["matched"]["participant_accuracy"].values():
            self.assertEqual(set(scores), set(args[2]))
        json.dumps(result, allow_nan=False)

    def test_duplicate_fold_is_rejected(self):
        if not capability_report()["dependencies"]["matched"]["pyriemann"]:
            self.skipTest("pyriemann unavailable")
        args, kw = make_demo()
        kw["held_out"]["fold-b"] += ("p00",)
        with self.assertRaisesRegex(ValueError, "partition"):
            run_matched(*args, **kw)

    def test_bundle_to_paired_report(self):
        from tools.research_input_bundle import build_bundle

        if not capability_report()["dependencies"]["matched"]["pyriemann"]:
            self.skipTest("pyriemann unavailable")
        args, kw = make_demo()
        folds = kw.pop("held_out")
        windows = [dict(clock="samples", recording=pid, start=i * 128, stop=(i + 1) * 128)
                   for i, pid in enumerate(args[2])]
        bundle = build_bundle(*args, **kw, windows=windows, valid=np.ones(len(args[1]), dtype=bool))
        result = run_bundle(bundle, held_out=folds, expected_participants=sorted(set(args[2])))
        self.assertEqual(set(result["paired_reports"]), {"pyriemann", "nts_level_t_proxy"})
        self.assertTrue(all(r["status"] == "DESCRIPTIVE_ONLY" for r in result["paired_reports"].values()))
        self.assertIn("window_declarations_sha256", result["provenance"])
        self.assertFalse(result["provenance"]["window_binding_verified"])
        with self.assertRaisesRegex(ValueError, "roster"):
            run_bundle(bundle, held_out=folds, expected_participants=["p00"])

    def test_forged_window_binding_rejected_before_execution(self):
        from dataclasses import replace
        from tools.research_input_bundle import build_bundle

        args, kw = make_demo()
        folds = kw.pop("held_out")
        windows = [dict(clock="samples", recording=pid, start=i * 128, stop=(i + 1) * 128)
                   for i, pid in enumerate(args[2])]
        bundle = build_bundle(*args, **kw, windows=windows, valid=np.ones(len(args[1]), dtype=bool))
        bad = [dict(w) for w in bundle.windows]
        bad[0]["participant"] = "other"
        with self.assertRaisesRegex(ValueError, "bindings"):
            run_bundle(replace(bundle, windows=tuple(bad)), held_out=folds,
                       expected_participants=sorted(set(args[2])))

    def test_swapped_signals_break_pinned_window_binding(self):
        from tools.research_input_bundle import build_bundle
        from tools.research_workflow.runner import bundle_binding_sha256

        args, kw = make_demo()
        folds = kw.pop("held_out")
        windows = [dict(clock="samples", recording=p, start=i * 128, stop=(i + 1) * 128)
                   for i, p in enumerate(args[2])]
        opts = dict(**kw, windows=windows, valid=np.ones(len(args[1]), dtype=bool))
        original = build_bundle(*args, **opts)
        swapped = args[0].copy()
        swapped[[0, 4]] = swapped[[4, 0]]
        altered = build_bundle(swapped, *args[1:], **opts)
        pin = bundle_binding_sha256(original)
        self.assertNotEqual(pin, bundle_binding_sha256(altered))
        with self.assertRaisesRegex(ValueError, "digest"):
            run_bundle(altered, held_out=folds, expected_participants=sorted(set(args[2])),
                       expected_bundle_sha256=pin)
