"""Synthetic metadata only: no signals, checkpoint files, or model execution."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import Mock

import pytest

from tools.neurotech_benchmark import guarded_matched, guarded_neuralbench as bridge
from tools.neurotech_benchmark.neuralbench_preflight import CROSSWALK_SCHEMA


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def inputs():
    table = (b"timeline,subject,split,n_triggers\n"
             b"r1,s1,train,1\nr2,s2,val,1\nr3,s3,test,1\nr4,s4,test,1\n")
    folder = "splits/eeg/task/data"
    group = {
        "folder": folder, "spaces": [None],
        "study": {"name": "Study", "public": True, "version": None, "query": None},
        "trigger_event_type": ["Stimulus"], "split_steps": {}, "stimulus_columns": [],
        "files": {"recordings.csv": {"sha256": digest(table), "rows": 4}},
        "counts": {
            **{s: {"recordings": n, "subjects": n, "triggers": n}
               for s, n in (("train", 1), ("val", 1), ("test", 2))},
            "test_subjects_also_in_train_or_val": 0,
        },
    }
    identity = ("eeg", "task", "data")
    item = encode(dict(device="eeg", task="task", dataset="data", status="ok",
                       commit="a" * 40, groups=[group]))
    crosswalk = dict(schema=CROSSWALK_SCHEMA, nts_dataset_id="nts-study",
                     identity=list(identity), item_sha256=digest(item), group_folder=folder,
                     pairs=[[f"p{i}", f"s{i}"] for i in range(1, 5)])
    evidence = encode(dict(
        checkpoint_sha256="b" * 64, identity=list(identity), item_sha256=digest(item),
        group_folder=folder, subject_namespace="item_recordings_subject", subject_ids=["s1"],
        complete=True, source_url="https://example.org/exposure", license="cc-by-nc-4.0",
        license_source_url="https://example.org/model", dataset_license="cc0-1.0",
        dataset_license_source_url="https://example.org/data",
    ))
    preflight = dict(
        item_bytes=item, files={"recordings.csv": table}, expected_item_sha256=digest(item),
        identity=identity, group_index=0, heldout_unit="subject", nts_dataset_id="nts-study",
        nts_splits={"train": ["p1"], "val": ["p2"], "test": ["p3", "p4"]},
        heldout_subjects=["p3", "p4"], crosswalk=crosswalk, checkpoint_sha256="b" * 64,
        evidence_bytes=evidence, evidence_sha256=digest(evidence),
        accepted_license="cc-by-nc-4.0", accepted_dataset_license="cc0-1.0",
        use="academic_noncommercial",
    )
    return dict(
        preflight_inputs=preflight, nts_dataset_id="nts-study", neuralbench_identity=identity,
        windows=[dict(dataset_id="nts-study", window_id=f"w{i}", participant=f"p{i}",
                      recording=f"rec{i}", start_s=0, end_s=1) for i in range(1, 5)],
        held_out={"fold-a": ["p3"], "fold-b": ["p4"]}, guard_s=0.5,
    )


@pytest.fixture(autouse=True)
def forbid_evaluation(monkeypatch):
    evaluator = Mock(side_effect=AssertionError("evaluation must not run"))
    monkeypatch.setattr(guarded_matched, "compare_guarded", evaluator)
    yield
    evaluator.assert_not_called()


def test_valid_declarations_only_make_a_review_plan():
    args = inputs()
    original = deepcopy(args)
    plan = bridge.plan_guarded_neuralbench(**args)
    assert args == original
    assert plan["status"] == "REVIEW_ONLY"
    assert plan["preflight"]["status"] == "REVIEW_REQUIRED"
    assert not plan["execution_authorized"]
    assert not plan["independent_evaluation_cleared"]
    assert not plan["provenance_verified"] and not plan["scientific_pass"]
    assert plan["training_ids"] == ["p1"] and plan["validation_ids"] == ["p2"]
    assert plan["fold_checks"]["fold-a"]["test_ids"] == ["p3"]
    assert plan["fold_checks"]["fold-b"]["train_windows"] == 1
    assert all(c["temporal_guard_status"] == "no_shared_recording"
               for c in plan["split_checks"])
    assert plan == bridge.plan_guarded_neuralbench(**args)


def test_blocked_preflight_precedes_window_checks():
    args = inputs()
    args["preflight_inputs"].pop("evidence_bytes")
    args["preflight_inputs"].pop("evidence_sha256")
    args["windows"] = None
    with pytest.raises(bridge.PreflightBlocked) as exc:
        bridge.plan_guarded_neuralbench(**args)
    assert exc.value.report["status"] == "BLOCKED"
    assert exc.value.report["checkpoint_audit"]["overlap_status"] == "unknown"


def test_future_or_promoted_preflight_status_cannot_authorize(monkeypatch):
    real = bridge.preflight
    for change in ({"status": "CLEARED"}, {"independent_evaluation_cleared": True},
                   {"crosswalk_identity_verified": True}):
        monkeypatch.setattr(bridge, "preflight", lambda **kw: real(**kw) | change)
        with pytest.raises(bridge.PreflightBlocked):
            bridge.plan_guarded_neuralbench(**inputs())


@pytest.mark.parametrize("change", [
    lambda a: a.update(nts_dataset_id="other"),
    lambda a: a.update(neuralbench_identity=("eeg", "task", "other")),
    lambda a: a["windows"][0].update(dataset_id="other"),
    lambda a: a["windows"][0].update(participant="s1"),
    lambda a: a["windows"].pop(),
    lambda a: a["held_out"].update({"fold-a": ["p1"]}),
    lambda a: a["held_out"].update({"fold-a": ["p4"]}),
    lambda a: a["held_out"].update({"fold-a": ["p3", "p3"]}),
    lambda a: a["windows"][0].update(window_id="W2"),
    lambda a: a["windows"][0].update(recording="rec2"),
    lambda a: a["windows"][0].update(end_s=0),
    lambda a: a["windows"][0].update(start_s=float("nan")),
    lambda a: a.update(guard_s=-1),
])
def test_identity_fold_and_window_errors_fail_closed(change):
    args = inputs()
    change(args)
    with pytest.raises(ValueError):
        bridge.plan_guarded_neuralbench(**args)


def test_digest_binds_window_order_and_fold_assignment():
    args = inputs()
    original = bridge.plan_guarded_neuralbench(**args)["declaration_sha256"]
    args["windows"].reverse()
    assert bridge.plan_guarded_neuralbench(**args)["declaration_sha256"] != original
    args["windows"].reverse()
    args["held_out"] = {"fold-a": ["p4"], "fold-b": ["p3"]}
    assert bridge.plan_guarded_neuralbench(**args)["declaration_sha256"] != original


def test_digest_binds_exact_checkpoint_evidence_bytes():
    args = inputs()
    original = bridge.plan_guarded_neuralbench(**args)
    pre = args["preflight_inputs"]
    # Identical JSON semantics and audit outcome, different pinned bytes.
    pre["evidence_bytes"] += b"\n"
    pre["evidence_sha256"] = digest(pre["evidence_bytes"])
    changed = bridge.plan_guarded_neuralbench(**args)
    assert changed["preflight"] == original["preflight"]
    assert changed["declaration_sha256"] != original["declaration_sha256"]


def test_digest_binds_intended_use_for_compatible_terms():
    args = inputs()
    pre = args["preflight_inputs"]
    evidence = json.loads(pre["evidence_bytes"])
    evidence["license"] = pre["accepted_license"] = "mit"
    pre["evidence_bytes"] = encode(evidence)
    pre["evidence_sha256"] = digest(pre["evidence_bytes"])
    original = bridge.plan_guarded_neuralbench(**args)
    pre["use"] = "commercial"
    changed = bridge.plan_guarded_neuralbench(**args)
    assert changed["preflight"] == original["preflight"]
    assert changed["declaration_sha256"] != original["declaration_sha256"]


@pytest.mark.parametrize("field", ["accepted_license", "accepted_dataset_license"])
def test_digest_binds_accepted_terms_even_if_audit_status_is_unchanged(monkeypatch, field):
    args = inputs()
    original = bridge.plan_guarded_neuralbench(**args)
    # Isolate the digest contract from current preflight compatibility rules.
    monkeypatch.setattr(bridge, "preflight", lambda **kw: original["preflight"])
    args["preflight_inputs"][field] = "different-declaration"
    changed = bridge.plan_guarded_neuralbench(**args)
    assert changed["declaration_sha256"] != original["declaration_sha256"]


def test_fixed_split_never_enters_complement_fold_evaluator(monkeypatch):
    validator = Mock(wraps=bridge.validate_guarded_split)
    monkeypatch.setattr(bridge, "validate_guarded_split", validator)
    bridge.plan_guarded_neuralbench(**inputs())
    assert validator.call_count == 5
    for call in validator.call_args_list:
        train, test = call.args
        assert {r["participant"] for r in train} in ({"p1"}, {"p2"})
        assert not ({r["participant"] for r in train} & {r["participant"] for r in test})
