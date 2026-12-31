"""Deterministic synthetic end-to-end smoke test; never loads MRI data."""
import numpy as np

from .ledger import plan_family_split, pair_releases
from .compatibility import parcel_order_digest
from .preprocess import prepare_paired_timeseries
from .protocol import load_protocol
from .transfer import covariance_digest, epoch_features, fit_run_transfer, paired_release_sensitivity
from .workflow import evaluate_frozen_pairs


def synthetic_demo(seed=20261231):
    rng = np.random.default_rng(seed)
    parcels = tuple(f"toy-{i}" for i in range(6))
    edges = (((0, 1, 2, 3), (2, 3, 4, 5)),)
    contract = "SYNTHETIC_ONLY:6-parcels:paired-frames:run1-to-run2:shrinkage-0.1"
    binding_base = dict(clock="toy-clock", parcel_order_digest=parcel_order_digest(parcels), unit="toy", reference="toy")
    records, first_by_record, targets, training_rows = [], {}, {}, []
    for i in range(12):
        person, family, acquisition = f"toy-p{i}", f"toy-f{i // 2}", f"toy-a{i}"
        mixing = rng.normal(size=(6, 3))
        def run():
            return mixing @ rng.normal(size=(3, 64)) + .5 * rng.normal(size=(6, 64))
        left, target = run(), run()
        right = left + .03 * rng.normal(size=left.shape)
        fd = np.zeros(64)
        other_fd = fd.copy()
        other_fd[5] = .4
        valid = np.ones(64, dtype=bool)
        aligned = prepare_paired_timeseries(left, right, left_fd=fd, right_fd=other_fd,
                    left_valid=valid, right_valid=valid, left_frame_ids=np.arange(64),
                    right_frame_ids=np.arange(64), left_tr=.72, right_tr=.72, retained_frames=48,
                    left_binding=dict(binding_base, acquisition=acquisition),
                    right_binding=dict(binding_base, acquisition=acquisition))
        a, _ = epoch_features(aligned["left"][None], channel_ids=parcels, reference="toy",
                              unit="toy", shrinkage=.1)
        b, _ = epoch_features(aligned["right"][None], channel_ids=parcels, reference="toy",
                              unit="toy", shrinkage=.1)
        t, _ = epoch_features(target[None], channel_ids=parcels, reference="toy", unit="toy", shrinkage=.1)
        for release, cov in (("S1200", a[0]), ("2025", b[0])):
            rid = f"{person}-{release}"
            records.append(dict(record_id=rid, participant=person, family=family, visit="toy-visit",
                                session="toy-session", run="run1", acquisition=acquisition,
                                release=release, pipeline="toy", modality="synthetic",
                                qc="pass", qc_reason="synthetic"))
            first_by_record[rid] = cov
        targets[acquisition] = t[0]
        training_rows.append(dict(records[-2], target_acquisition=f"toy-target-{i}"))
    plan = plan_family_split(training_rows, seed=seed)
    rows = plan["records"]
    x = np.stack([first_by_record[r["record_id"]] for r in rows])
    y = np.stack([targets[r["acquisition"]] for r in rows])
    workflow = evaluate_frozen_pairs(rows, x, y, parcels=parcels, edges=edges,
                                     acquisition_contract=contract)
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    model = fit_run_transfer(np.stack([first_by_record[r["record_id"]] for r in train]),
                np.stack([targets[r["acquisition"]] for r in train]),
                participants=[r["participant"] for r in train], families=[r["family"] for r in train],
                parcels=parcels, edges=edges, acquisition_contract=contract)
    test_ids = {r["acquisition"] for r in test}
    paired = paired_release_sensitivity(model, [r for r in records if r["acquisition"] in test_ids],
                first_by_record, targets, left="S1200", right="2025", left_pipeline="toy",
                right_pipeline="toy", parcels=parcels, acquisition_contract=contract,
                target_bindings={a: {"source_acquisition": a, "target_acquisition": "target-" + a,
                                      "covariance_sha256": covariance_digest(targets[a])} for a in test_ids})
    return {"status": "SYNTHETIC_ONLY", "seed": seed, "protocol_reference_sha256": load_protocol()["sha256"],
            "protocol_executed": False, "train_participants": len(train), "test_participants": len(test),
            "test_mse": workflow["score"]["mean_mse"], "paired_counts": paired["ledger"]["counts"],
            "paired_right_minus_left_mse": paired["right_minus_left_mse"],
            "scientific_pass": False, "raw_data_accessed": False}
