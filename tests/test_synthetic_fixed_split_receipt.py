"""Planted metadata only; no models, signals or external resources."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from tools.neurotech_benchmark import guarded_matched
from tools.neurotech_benchmark.guarded_neuralbench import plan_guarded_neuralbench
from tools.neurotech_benchmark.neuralbench_preflight import CROSSWALK_SCHEMA
from tools.neurotech_benchmark.synthetic_fixed_split_receipt import (
    SCHEMA, verify_synthetic_fixed_split_receipt as verify_receipt,
)


def verify_synthetic_fixed_split_receipt(**kwargs):
    return verify_receipt(expected_model_config_sha256="c" * 64, **kwargs)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def fixture():
    table = (b"timeline,subject,split,n_triggers\n"
             b"r1,synthetic:s1,train,1\nr2,synthetic:s2,val,1\n"
             b"r3,synthetic:s3,test,1\nr4,synthetic:s4,test,1\n")
    folder = "splits/eeg/task/synthetic-data"
    group = {
        "folder": folder, "spaces": [None],
        "study": {"name": "Synthetic", "public": True, "version": None, "query": None},
        "trigger_event_type": ["Stimulus"], "split_steps": {}, "stimulus_columns": [],
        "files": {"recordings.csv": {"sha256": digest(table), "rows": 4}},
        "counts": {
            **{s: {"recordings": n, "subjects": n, "triggers": n}
               for s, n in (("train", 1), ("val", 1), ("test", 2))},
            "test_subjects_also_in_train_or_val": 0,
        },
    }
    identity = ("eeg", "task", "synthetic-data")
    item = encode(dict(device=identity[0], task=identity[1], dataset=identity[2],
                       status="ok", commit="a" * 40, groups=[group]))
    pairs = [[f"synthetic:p{i}", f"synthetic:s{i}"] for i in range(1, 5)]
    crosswalk = dict(schema=CROSSWALK_SCHEMA, nts_dataset_id="synthetic:nts",
                     identity=list(identity), item_sha256=digest(item), group_folder=folder,
                     pairs=pairs)
    evidence = encode(dict(
        checkpoint_sha256="b" * 64, identity=list(identity), item_sha256=digest(item),
        group_folder=folder, subject_namespace="item_recordings_subject",
        subject_ids=["synthetic:s1"], complete=True, source_url="https://example.org/exposure",
        license="cc-by-nc-4.0", license_source_url="https://example.org/model",
        dataset_license="cc0-1.0", dataset_license_source_url="https://example.org/data",
    ))
    pre = dict(
        item_bytes=item, files={"recordings.csv": table}, expected_item_sha256=digest(item),
        identity=identity, group_index=0, heldout_unit="subject", nts_dataset_id="synthetic:nts",
        nts_splits={"train": ["synthetic:p1"], "val": ["synthetic:p2"],
                    "test": ["synthetic:p3", "synthetic:p4"]},
        heldout_subjects=["synthetic:p3", "synthetic:p4"], crosswalk=crosswalk,
        checkpoint_sha256="b" * 64, evidence_bytes=evidence, evidence_sha256=digest(evidence),
        accepted_license="cc-by-nc-4.0", accepted_dataset_license="cc0-1.0",
        use="academic_noncommercial",
    )
    windows = [dict(dataset_id="synthetic:nts", window_id=f"synthetic:w{i}",
                    participant=f"synthetic:p{i}", recording=f"synthetic:r{i}",
                    start_s=0, end_s=1) for i in range(1, 5)]
    args = dict(preflight_inputs=pre, nts_dataset_id="synthetic:nts",
                neuralbench_identity=identity, windows=windows, guard_s=0.5,
                held_out={"a": ["synthetic:p3"], "b": ["synthetic:p4"]})
    plan = plan_guarded_neuralbench(**args)
    folds = {}
    for fold, i in (("a", 3), ("b", 4)):
        test = [f"synthetic:w{i}"]
        folds[fold] = dict(preprocess_fit_window_ids=["synthetic:w1"],
                           fit_window_ids=["synthetic:w1"],
                           selection_window_ids=["synthetic:w2"],
                           prediction_window_ids=test, score_window_ids=test.copy())
    receipt = dict(schema=SCHEMA, plan_sha256=plan["declaration_sha256"],
                   model_config_sha256="c" * 64, folds=folds)
    return args, receipt


def test_consistency_is_not_execution_or_provenance(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("must not execute a model")
    monkeypatch.setattr(guarded_matched, "compare_guarded", forbidden)
    args, receipt = fixture()
    original = deepcopy(receipt)
    result = verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)
    assert result["status"] == "DECLARATIONS_CONSISTENT_ONLY"
    assert not any(result[k] for k in ("execution_verified", "provenance_verified",
                                       "execution_authorized", "scientific_pass"))
    assert receipt == original


@pytest.mark.parametrize("role,bad", [
    ("preprocess_fit_window_ids", ["synthetic:w3"]),
    ("fit_window_ids", ["synthetic:w1", "synthetic:w4"]),
    ("selection_window_ids", ["synthetic:w3"]),
    ("prediction_window_ids", ["synthetic:w4"]),
    ("score_window_ids", ["synthetic:w3", "synthetic:w3"]),
])
def test_role_leakage_and_misalignment_rejected(role, bad):
    args, receipt = fixture()
    receipt["folds"]["a"][role] = bad
    with pytest.raises(ValueError, match=role):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)


def test_plan_binding_and_exact_fold_coverage():
    args, receipt = fixture()
    args["windows"].reverse()
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)
    args["windows"].reverse()
    del receipt["folds"]["b"]
    with pytest.raises(ValueError, match="exactly the planned folds"):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)


def test_unknown_terms_and_non_synthetic_ids_fail_closed():
    args, receipt = fixture()
    args["preflight_inputs"].pop("evidence_bytes")
    args["preflight_inputs"].pop("evidence_sha256")
    with pytest.raises(ValueError, match="preflight blocked"):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)
    args, receipt = fixture()
    args["windows"][0]["recording"] = "real-recording"
    with pytest.raises(ValueError, match="synthetic window namespace"):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)


def test_malformed_receipt_cannot_add_execution_claims():
    args, receipt = fixture()
    receipt["execution_authorized"] = True
    with pytest.raises(ValueError, match="schema"):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)


def test_config_must_match_separate_caller_pin():
    args, receipt = fixture()
    receipt["model_config_sha256"] = "d" * 64
    with pytest.raises(ValueError, match="config digest mismatch"):
        verify_synthetic_fixed_split_receipt(plan_inputs=args, receipt=receipt)
