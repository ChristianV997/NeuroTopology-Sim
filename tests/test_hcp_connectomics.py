import json
import hashlib
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from tools.hcp_connectomics import (audit_records, plan_family_split, plan_site_holdout, pair_releases,
                                    fit_run_transfer, score_run_transfer, paired_release_sensitivity,
                                    external_compatibility, evaluate_frozen_pairs, evaluate_protocol_pairs)
from tools.hcp_connectomics.cortical import (cortical_spin_test, validate_spin_indices,
                                             synthetic_ring_calibration)
from tools.hcp_connectomics.transfer import epoch_features, covariance_digest
from tools.hcp_connectomics.preprocess import prepare_paired_timeseries
from tools.hcp_connectomics.protocol import load_protocol
from tools.hcp_connectomics.demo import synthetic_demo
from tools.hcp_connectomics.compatibility import parcel_order_digest, score_external_transfer


def row(person="p0", release="S1200", qc="pass", **changes):
    r = dict(record_id=f"{person}-{release}", participant=person, family=f"f-{person}",
             visit="baseline", session="s1", run="r1", acquisition=f"acq-{person}",
             release=release, pipeline="minimal", modality="MRI", qc=qc, qc_reason="fixture")
    return dict(r, **changes)


def covs(n, seed):
    rng = np.random.default_rng(seed)
    a = rng.normal(size=(n, 4, 4)) * 0.15
    return a @ a.swapaxes(1, 2) + np.eye(4)


PARCELS = ("L1", "L2", "R1", "R2")
EDGES = (((0, 1, 2), (1, 2, 3)),)
CONTRACT = "synthetic-atlas-v1:run1-to-run2:fixed-qc"


class LedgerTests(unittest.TestCase):
    def test_protocol_pin_and_demo(self):
        pin = load_protocol()["sha256"]
        self.assertEqual(load_protocol(expected_sha256=pin)["sha256"], pin)
        with self.assertRaises(ValueError):
            load_protocol(expected_sha256="0" * 64)
        result = synthetic_demo()
        self.assertEqual(result["status"], "SYNTHETIC_ONLY")
        self.assertFalse(result["protocol_executed"])
        self.assertEqual(result["paired_counts"]["PAIRED"], result["test_participants"])
        with self.assertRaises(ValueError):
            evaluate_protocol_pairs([], [], [], parcels=PARCELS, source_spec={},
                                    expected_protocol_sha256=pin, atlas_asset_digest="unverified")

    def test_protocol_rejects_unpinned_atlas_and_wrong_split(self):
        spec = load_protocol()["protocol"]
        spec["atlas_asset_digest"] = "a" * 64
        fields = ("modality", "state", "endpoint", "atlas", "reference", "connectivity",
                  "censor_rule", "duration_rule", "run_pair_rule", "qc_rule")
        source = {k: spec.get(k, "synthetic") for k in fields}
        source.update(dataset=spec["source"], release=spec["source"], evidence_reference="toy",
                      compatibility_review="reviewed", parcel_order_digest=parcel_order_digest(PARCELS))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "protocol.json"
            raw = json.dumps(spec).encode()
            path.write_bytes(raw)
            pin = hashlib.sha256(raw).hexdigest()
            rows = [row(f"p{i}", release=spec["source"], run=spec["source_run"],
                        target_run=spec["target_run"], target_acquisition=f"target-{i}", split="train")
                    for i in range(4)]
            with self.assertRaises(ValueError):
                evaluate_protocol_pairs(rows, covs(4, 1), covs(4, 2), parcels=PARCELS,
                    source_spec=source, expected_protocol_sha256=pin, atlas_asset_digest="a" * 64,
                    protocol_path=path)

    def test_conflicting_acquisition_site(self):
        result = audit_records([row(site="A"), row(release="2025", site="B")])
        self.assertIn("ACQUISITION_SITE_CONFLICT", {i["code"] for i in result["issues"]})

    def test_protocol_and_inventory_governance(self):
        root = Path(__file__).resolve().parents[1]
        protocol = json.loads((root / "docs/hcp_protocol_v1.json").read_text(encoding="utf-8"))
        inventory = json.loads((root / "tools/hcp_connectomics/releases.json").read_text(encoding="utf-8"))
        self.assertFalse(protocol["scientific_pass"])
        self.assertEqual(protocol["raw_access"], "NOT_AUTHORIZED")
        self.assertEqual(protocol["longitudinal"], "DEFERRED")
        self.assertEqual(next(r for r in inventory["releases"] if r["id"] == "HCP-YA-2025")["new_subjects"], 0)

    def test_paired_censor_and_acquisition_clock(self):
        a = np.arange(36, dtype=float).reshape(3, 12)
        fd = np.zeros(12)
        other = fd.copy()
        other[3] = .4
        binding = dict(acquisition="a", clock="clock", parcel_order_digest="parcels", unit="u", reference="r")
        args = dict(left_fd=fd, right_fd=other, left_valid=np.ones(12, dtype=bool),
                    right_valid=np.ones(12, dtype=bool), left_frame_ids=np.arange(12),
                    right_frame_ids=np.arange(12), left_tr=.72, right_tr=.72, retained_frames=8,
                    left_binding=binding, right_binding=binding)
        result = prepare_paired_timeseries(a, a, **args)
        np.testing.assert_array_equal(result["frame_ids"], [0, 1, 5, 6, 7, 8, 9, 10])
        self.assertEqual(result["ledger"]["union_with_padding"], 3)
        self.assertEqual(prepare_paired_timeseries(a, a, **dict(args, retained_frames=10))["status"],
                         "ABSTAIN_INSUFFICIENT_FRAMES")
        with self.assertRaises(ValueError):
            prepare_paired_timeseries(a, a, **dict(args, right_tr=.8))
        with self.assertRaises(ValueError):
            prepare_paired_timeseries(a, a, **dict(args, right_binding=dict(binding, acquisition="other")))
        with self.assertRaises(ValueError):
            prepare_paired_timeseries(a, a, **dict(args, right_frame_ids=np.arange(12)[::-1]))
        wrapped = np.array([2**64-1, *range(11)], dtype=np.uint64)
        with self.assertRaises(ValueError):
            prepare_paired_timeseries(a, a, **dict(args, left_frame_ids=wrapped, right_frame_ids=wrapped))

    def test_site_holdout_purges_relatives(self):
        rows = [row("p0", site="A"), row("p1", family="f-p0", site="B"), row("p2", site="B")]
        result = plan_site_holdout(rows, site="A")
        self.assertEqual(result["status"], "PLANNED_DECLARED")
        self.assertEqual(result["purged_records"], ["p1-S1200"])
        self.assertEqual({r["split"] for r in result["records"]}, {"train", "test"})

    def test_external_endpoint_gate(self):
        fields = ("modality", "state", "endpoint", "atlas", "parcel_order_digest", "reference",
                  "connectivity", "censor_rule", "duration_rule", "run_pair_rule", "qc_rule")
        a = dict.fromkeys(fields, "same")
        a.update(dataset="HCP", release="v1", evidence_reference="review-a", compatibility_review="reviewed")
        b = dict(a, dataset="external", evidence_reference="review-b")
        self.assertEqual(external_compatibility(a, b)["status"], "DECLARED_COMPATIBLE")
        self.assertEqual(external_compatibility(a, dict(b, state="task"))["status"], "ABSTAIN")
        self.assertEqual(external_compatibility(a, dict(b, compatibility_review="pending"))["status"], "ABSTAIN")

    def test_family_split_and_leakage(self):
        records = [row("p0"), row("p1", family="f-p0"), row("p2"), row("p3")]
        plan = plan_family_split(records)
        self.assertEqual(plan["status"], "PLANNED_DECLARED")
        self.assertEqual(plan["records"][0]["split"], plan["records"][1]["split"])
        broken = [row("p0", split="train"), row("p1", family="f-p0", split="test")]
        self.assertIn("SPLIT_LEAKAGE", {x["code"] for x in audit_records(broken)["issues"]})
        self.assertEqual(audit_records([row(split=[])])["status"], "ABSTAIN")

    def test_acquisition_conflict_and_duplicate(self):
        records = [row(), row(release="2025", run="r2"), row()]
        codes = {x["code"] for x in audit_records(records)["issues"]}
        self.assertTrue({"ACQUISITION_CONFLICT", "DUPLICATE_RECORD"} <= codes)
        self.assertEqual(pair_releases(records, left="S1200", right="2025",
                                      left_pipeline="minimal", right_pipeline="minimal")["status"], "ABSTAIN")

    def test_asymmetric_qc_and_missing_are_counted(self):
        records = [row(), row(release="2025", qc="fail"), row("p1"),
                   row("p2"), row("p2", "2025")]
        result = pair_releases(records, left="S1200", right="2025",
                               left_pipeline="minimal", right_pipeline="minimal")
        self.assertEqual(result["counts"], {"QC_EXCLUDED": 1, "MISSING_RIGHT": 1, "PAIRED": 1})
        roster = pair_releases(records, left="S1200", right="2025", left_pipeline="minimal",
                               right_pipeline="minimal", expected_acquisitions=["acq-p0", "absent"])
        self.assertEqual(roster["counts"]["MISSING_BOTH"], 1)

    def test_missing_identity_unknown_qc_and_no_overwrite(self):
        self.assertEqual(audit_records([row(family="unknown")])["status"], "ABSTAIN")
        self.assertEqual(audit_records([row(qc="unknown")])["status"], "ABSTAIN")
        with self.assertRaises(ValueError):
            plan_family_split([row(split="train")])
        self.assertEqual(audit_records([row("p１")])["status"], "ABSTAIN")


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.model = fit_run_transfer(covs(6, 1), covs(6, 2), participants=[f"p{i}" for i in range(6)],
                                      families=[f"f{i}" for i in range(6)], parcels=PARCELS,
                                      edges=EDGES, acquisition_contract=CONTRACT)

    def test_frozen_disjoint_scoring(self):
        result = score_run_transfer(self.model, covs(2, 3), covs(2, 4), participants=["q0", "q1"],
                                    families=["g0", "g1"], parcels=PARCELS, acquisition_contract=CONTRACT)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        self.assertEqual(set(result["mean_mse"]), {"persistence", "ordinary_ridge", "airm_ridge", "sheaf_ridge"})
        self.assertFalse(result["scientific_pass"])
        for kw in ({"families": ["f1", "g1"]}, {"parcels": PARCELS[::-1]},
                   {"acquisition_contract": "different"}, {"participants": ["p0", "q1"]}):
            args = dict(participants=["q0", "q1"], families=["g0", "g1"], parcels=PARCELS,
                        acquisition_contract=CONTRACT)
            args.update(kw)
            with self.assertRaises(ValueError):
                score_run_transfer(self.model, covs(2, 3), covs(2, 4), **args)

    def test_external_requires_model_bound_endpoint(self):
        fields = ("modality", "state", "endpoint", "atlas", "parcel_order_digest", "reference",
                  "connectivity", "censor_rule", "duration_rule", "run_pair_rule", "qc_rule")
        source = dict.fromkeys(fields, "same")
        source.update(dataset="HCP", release="v1", evidence_reference="review-a",
                      compatibility_review="reviewed", parcel_order_digest=parcel_order_digest(PARCELS),
                      run_pair_rule=CONTRACT)
        external = dict(source, dataset="external", evidence_reference="review-b")
        args = dict(participants=["q0", "q1"], families=["g0", "g1"], parcels=PARCELS,
                    acquisition_contract=CONTRACT, source_spec=source, external_spec=external)
        with self.assertRaises(ValueError):
            score_external_transfer(self.model, covs(2, 3), covs(2, 4), **args)
        bound = fit_run_transfer(covs(6, 1), covs(6, 2), participants=[f"p{i}" for i in range(6)],
                                 families=[f"f{i}" for i in range(6)], parcels=PARCELS, edges=EDGES,
                                 acquisition_contract=CONTRACT, source_spec=source)
        self.assertEqual(score_external_transfer(bound, covs(2, 3), covs(2, 4), **args)["status"],
                         "DESCRIPTIVE_ONLY")
        with self.assertRaises(ValueError):
            score_external_transfer(bound, covs(2, 3), covs(2, 4),
                                    **dict(args, source_spec=dict(source, release="different")))

    def test_end_to_end_family_disjoint_workflow(self):
        rows = [row(f"p{i}", split="train" if i < 4 else "test", target_acquisition=f"target-{i}")
                for i in range(6)]
        args = dict(parcels=PARCELS, edges=EDGES, acquisition_contract=CONTRACT)
        result = evaluate_frozen_pairs(rows, covs(6, 1), covs(6, 2), **args)
        self.assertEqual(result["score"]["n_participants"], 2)
        rows[-1]["family"] = rows[0]["family"]
        self.assertEqual(evaluate_frozen_pairs(rows, covs(6, 1), covs(6, 2), **args)["status"], "ABSTAIN")

    def test_paired_pipeline_fixed_target(self):
        records = [row("q0", rel, family="g0") for rel in ("S1200", "2025")]
        first = {r["record_id"]: c for r, c in zip(records, covs(2, 8))}
        target = covs(1, 9)[0]
        bindings = {"acq-q0": {"source_acquisition": "acq-q0", "target_acquisition": "target-q0",
                               "covariance_sha256": covariance_digest(target)}}
        result = paired_release_sensitivity(self.model, records, first, {"acq-q0": target},
                    left="S1200", right="2025", left_pipeline="minimal", right_pipeline="minimal",
                    parcels=PARCELS, acquisition_contract=CONTRACT, target_bindings=bindings)
        self.assertEqual(result["target_policy"], "fixed_reference_target")
        self.assertEqual(result["left"]["n_participants"], 1)
        with self.assertRaises(ValueError):
            paired_release_sensitivity(self.model, records, {}, {}, left="S1200", right="2025",
                    left_pipeline="minimal", right_pipeline="minimal", parcels=PARCELS,
                    acquisition_contract=CONTRACT, target_bindings=bindings)
        with self.assertRaises(ValueError):
            paired_release_sensitivity(self.model, records, first, {"acq-q0": covs(1, 10)[0]},
                    left="S1200", right="2025", left_pipeline="minimal", right_pipeline="minimal",
                    parcels=PARCELS, acquisition_contract=CONTRACT, target_bindings=bindings)

    def test_optional_topology_contract(self):
        topo = np.random.default_rng(12).normal(size=(20, 2))
        model = fit_run_transfer(covs(20, 1), covs(20, 2), participants=[f"p{i}" for i in range(20)],
                                families=[f"f{i}" for i in range(20)], parcels=PARCELS, edges=EDGES,
                                acquisition_contract=CONTRACT, topology=topo, topology_contract="fixture-v1")
        args = dict(participants=["q0", "q1"], families=["g0", "g1"], parcels=PARCELS,
                    acquisition_contract=CONTRACT)
        with self.assertRaises(ValueError):
            score_run_transfer(model, covs(2, 3), covs(2, 4), **args)
        result = score_run_transfer(model, covs(2, 3), covs(2, 4), **args,
                                    topology=topo[:2], topology_contract="fixture-v1")
        self.assertIn("ordinary_plus_topology_ridge", result["mean_mse"])
        with self.assertRaises(ValueError):
            score_run_transfer(model, covs(2, 3), covs(2, 4), **args,
                               topology=topo[:2], topology_contract="other")

    def test_epoch_bridge_matches_existing_covariance(self):
        epochs = np.random.default_rng(7).normal(size=(3, 4, 30))
        cov, topo = epoch_features(epochs, channel_ids=PARCELS, reference="parcel_mean",
                                   unit="arbitrary", shrinkage=0.1)
        from tools.spd_epoch_bridge import epoch_covariances
        expected = epoch_covariances(epochs, channel_ids=PARCELS, reference="parcel_mean",
                                     unit="arbitrary", shrinkage=0.1)
        np.testing.assert_allclose(cov, expected)
        self.assertIsNone(topo)

    def test_copied_topology_cannot_create_augmentation(self):
        x = covs(6, 1)
        sd = np.sqrt(np.diagonal(x, axis1=1, axis2=2))
        copy = (x[:, 0, 1] / sd[:, 0] / sd[:, 1])[:, None]
        model = fit_run_transfer(x, covs(6, 2), participants=[f"p{i}" for i in range(6)],
                                families=[f"f{i}" for i in range(6)], parcels=PARCELS, edges=EDGES,
                                acquisition_contract=CONTRACT, topology=copy, topology_contract="copy")
        result = score_run_transfer(model, covs(2, 3), covs(2, 4), participants=["q0", "q1"],
                                    families=["g0", "g1"], parcels=PARCELS, acquisition_contract=CONTRACT,
                                    topology=copy[:2], topology_contract="copy")
        self.assertEqual(result["topology_augmentation"], "ABSTAIN_NO_NOVEL_COLUMNS")
        self.assertNotIn("ordinary_plus_topology_ridge", result["mean_mse"])

    def test_linear_combination_is_not_new_topology(self):
        from tools.hcp_connectomics.transfer import _corr_edges
        x = covs(20, 1)
        ordinary = _corr_edges(x)
        copy = (ordinary[:, 0] + ordinary[:, 1])[:, None]
        model = fit_run_transfer(x, covs(20, 2), participants=[f"p{i}" for i in range(20)],
                                families=[f"f{i}" for i in range(20)], parcels=PARCELS, edges=EDGES,
                                acquisition_contract=CONTRACT, topology=copy, topology_contract="copy")
        self.assertFalse(model.topology_keep)


class SpinTests(unittest.TestCase):
    def setUp(self):
        self.kw = dict(coordinates=np.array([[1., 0, 0], [0, 1., 0], [-1., 0, 0], [0, -1., 0]]),
                       hemisphere=np.array([0, 0, 1, 1]), mask=np.ones(4, dtype=bool),
                       parcel_ids=PARCELS, draws=2, seed=42)
        self.indices = np.array([[1, 1], [0, 0], [3, 2], [2, 3]])

    def test_fixed_support_and_bilateral_bijection(self):
        result = cortical_spin_test([1, 2, 3, 4], [4, 1, 2, 3], spin_indices=self.indices, **self.kw)
        self.assertEqual(result["status"], "DESCRIPTIVE_ONLY")
        for bad in (np.zeros((4, 2), dtype=int), np.array([[2, 1], [1, 0], [0, 3], [3, 2]])):
            with self.assertRaises(ValueError):
                validate_spin_indices(bad, self.kw["hemisphere"], 2)
        with self.assertRaises(ValueError):
            cortical_spin_test([1, 2, 3, 4], [4, 1, 2, 3], spin_indices=self.indices,
                               **dict(self.kw, mask=np.array([1, 1, 1, 0])))

    def test_no_backend_fallback_and_constant(self):
        with patch.dict("sys.modules", {"neuromaps": None, "neuromaps.nulls": None,
                                         "neuromaps.nulls.spins": None}):
            result = cortical_spin_test([1, 2, 3, 4], [4, 1, 2, 3], **self.kw)
        self.assertEqual(result["status"], "ABSTAIN_SPIN_BACKEND_UNAVAILABLE")
        self.assertEqual(cortical_spin_test([1]*4, [1, 2, 3, 4], **self.kw)["status"], "ABSTAIN_CONSTANT_MAP")

    def test_extreme_scale_is_finite_and_invariant(self):
        x, y = np.array([1., 2, 3, 4]), np.array([4., 1, 2, 3])
        ordinary = cortical_spin_test(x, y, spin_indices=self.indices, **self.kw)
        large = cortical_spin_test(x * 1e200, y * 1e200, spin_indices=self.indices,
                    **dict(self.kw, coordinates=self.kw["coordinates"] * 1e200))
        self.assertAlmostEqual(ordinary["r"], large["r"])
        self.assertEqual(ordinary["spin_p_two_sided"], large["spin_p_two_sided"])

    def test_exact_ring_null_calibration(self):
        result = synthetic_ring_calibration(repetitions=400, parcels_per_hemi=32, seed=5)
        self.assertLessEqual(result["rate"], .085)
        self.assertFalse(result["scientific_pass"])


if __name__ == "__main__":
    unittest.main()
