"""Synthetic metadata only; no downloads, signals, or checkpoint reads."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from tools.neurotech_benchmark.neuralbench_preflight import CROSSWALK_SCHEMA, preflight


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return sha256(data).hexdigest()


def fixture(*, overlap=False, collision=False, extra_rows=()):
    rows = [("s3" if collision else "r1", "s1", "train"), ("r2", "s2", "val"),
            ("r3", "s3", "test"), ("r4", "s4", "test")]
    if overlap:
        rows.append(("r5", "s1", "val"))
    rows.extend(extra_rows)
    table = ("timeline,subject,split,n_triggers\n" +
             "".join(f"{r},{s},{split},1\n" for r, s, split in rows)).encode()
    counts = {s: {"recordings": sum(t == s for _, _, t in rows),
                  "subjects": len({p for _, p, t in rows if t == s}),
                  "triggers": sum(t == s for _, _, t in rows)}
              for s in ("train", "val", "test")}
    counts["test_subjects_also_in_train_or_val"] = 0
    folder = "splits/eeg/task/data"
    group = {"folder": folder, "spaces": [None],
             "study": {"name": "Study", "public": True, "version": None, "query": None},
             "trigger_event_type": ["Stimulus"], "split_steps": {}, "stimulus_columns": [],
             "files": {"recordings.csv": {"sha256": digest(table), "rows": len(rows)}},
             "counts": counts}
    item = encode({"device": "eeg", "task": "task", "dataset": "data", "status": "ok",
                   "commit": "a" * 40, "groups": [group]})
    identity = ("eeg", "task", "data")
    crosswalk = {"schema": CROSSWALK_SCHEMA, "nts_dataset_id": "nts-study",
                 "identity": list(identity), "item_sha256": digest(item), "group_folder": folder,
                 "pairs": [["p1", "s1"], ["p2", "s2"], ["p3", "s3"], ["p4", "s4"]]}
    return dict(item_bytes=item, files={"recordings.csv": table}, expected_item_sha256=digest(item),
                identity=identity, group_index=0, heldout_unit="subject", nts_dataset_id="nts-study",
                nts_splits={"train": ["p1"], "val": ["p2"], "test": ["p3", "p4"]},
                heldout_subjects=["p3", "p4"], crosswalk=crosswalk, checkpoint_sha256="b" * 64)


def with_evidence(args, **changes):
    evidence = {"checkpoint_sha256": args["checkpoint_sha256"],
                "identity": list(args["identity"]), "item_sha256": args["expected_item_sha256"],
                "group_folder": args["crosswalk"]["group_folder"],
                "subject_namespace": "item_recordings_subject", "subject_ids": ["s1"],
                "complete": True, "source_url": "https://example.org/exposure",
                "license": "cc-by-nc-4.0", "license_source_url": "https://example.org/model",
                "dataset_license": "cc0-1.0", "dataset_license_source_url": "https://example.org/data"}
    raw = encode(evidence | changes)
    return args | dict(evidence_bytes=raw, evidence_sha256=digest(raw),
                       accepted_license="cc-by-nc-4.0", accepted_dataset_license="cc0-1.0",
                       use="academic_noncommercial")


def test_unknown_exposure_and_terms_are_not_clearance():
    result = preflight(**fixture())
    assert result["status"] == "BLOCKED"
    assert result["checkpoint_audit"]["overlap_status"] == "unknown"
    assert result["checkpoint_audit"]["license_status"] == "unknown"
    assert result["checkpoint_audit"]["dataset_license_status"] == "unknown"
    assert not result["independent_evaluation_cleared"]


def test_pinned_declarations_only_allow_manual_review():
    args = with_evidence(fixture())
    result = preflight(**args)
    assert result["status"] == "REVIEW_REQUIRED" and not result["reasons"]
    assert result["checkpoint_audit"]["eligible_for_manual_review"]
    assert not result["checkpoint_audit"]["independent_evaluation_cleared"]
    assert not result["independent_evaluation_cleared"]
    reordered = deepcopy(args)
    reordered["crosswalk"]["pairs"].reverse()
    reordered["heldout_subjects"].reverse()
    assert preflight(**reordered) == result


@pytest.mark.parametrize("change", [
    {"subject_ids": ["s3"], "complete": False}, {"complete": False},
    {"license": "unknown"}, {"dataset_license_source_url": None},
])
def test_incomplete_or_overlapping_evidence_blocks(change):
    result = preflight(**with_evidence(fixture(), **change))
    assert result["status"] == "BLOCKED" and result["reasons"]


def test_terms_and_evidence_binding():
    args = with_evidence(fixture())
    assert preflight(**(args | {"use": "commercial"}))["status"] == "BLOCKED"
    with pytest.raises(ValueError, match="mismatch"):
        preflight(**(args | {"evidence_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="mismatch"):
        preflight(**with_evidence(fixture(), checkpoint_sha256="c" * 64))


@pytest.mark.parametrize("field,value", [
    ("nts_dataset_id", "other"), ("identity", ["eeg", "other", "data"]),
    ("item_sha256", "0" * 64), ("group_folder", "splits/eeg/task/other"),
    ("schema", "unknown"),
    ("pairs", [["p1", "s1"], ["p2", "s2"], ["p3", "s3"], ["p4", "s3"]]),
    ("pairs", [["p1", "s1"], ["p2", "s2"], ["p3", "s3"]]),
    ("pairs", [["p1", "s1"], ["p2", "s2"], ["p3", "s3"], ["p3", "s4"]]),
    ("pairs", [["p1", "s2"], ["p2", "s1"], ["p3", "s3"], ["p4", "s4"]]),
])
def test_crosswalk_must_be_explicit_bijective_and_bound(field, value):
    args = fixture()
    args["crosswalk"][field] = value
    with pytest.raises(ValueError):
        preflight(**args)


def test_heldout_identity_and_unit_cannot_be_inferred():
    args = fixture()
    for change in ({"heldout_unit": "recording"}, {"heldout_subjects": ["p3"]},
                   {"heldout_subjects": ["p3", "p3"]},
                   {"nts_splits": {"train": ["p1"], "val": ["p2"], "test": ["p1", "p4"]}}):
        with pytest.raises(ValueError):
            preflight(**(args | change))
    # A different but internally consistent NTS test population is not the item test set.
    args["nts_splits"]["test"] = ["p3"]
    args["heldout_subjects"] = ["p3"]
    args["crosswalk"]["pairs"] = args["crosswalk"]["pairs"][:-1]
    with pytest.raises(ValueError, match="exactly match NeuralBench test"):
        preflight(**args)


def test_upstream_overlap_remains_blocked():
    result = preflight(**with_evidence(fixture(overlap=True)))
    assert result["status"] == "BLOCKED"
    assert "NEURALBENCH_SUBJECT_SPLITS_OVERLAP" in result["reasons"]


def test_reused_audit_rejects_tampered_metadata():
    args = fixture()
    args["files"]["recordings.csv"] += b"tamper"
    with pytest.raises(ValueError, match="SHA-256"):
        preflight(**args)


@pytest.mark.parametrize("ids,status", [(["r3"], "unknown"), (["s1", "foreign"], "unknown"),
                                        (["s3", "foreign"], "declared_overlap")])
def test_foreign_or_recording_exposure_cannot_clear(ids, status):
    result = preflight(**with_evidence(fixture(), subject_ids=ids))
    assert result["status"] == "BLOCKED"
    assert result["checkpoint_audit"]["overlap_status"] == status
    assert not result["checkpoint_audit"]["eligible_for_manual_review"]
    assert "CHECKPOINT_SUBJECT_NAMESPACE_UNRESOLVED" in result["reasons"]


def test_recording_id_colliding_with_another_subject_blocks():
    result = preflight(**with_evidence(fixture(collision=True)))
    assert result["status"] == "BLOCKED"
    assert result["checkpoint_audit"]["overlap_status"] == "unknown"
    assert not result["checkpoint_audit"]["eligible_for_manual_review"]
    assert "NEURALBENCH_RECORDING_SUBJECT_ID_COLLISION" in result["reasons"]


def test_same_spelling_in_nts_and_item_namespaces_is_not_identity():
    args = fixture()
    args["nts_splits"] = {"train": ["s3"], "val": ["s2"], "test": ["s1", "s4"]}
    args["heldout_subjects"] = ["s1", "s4"]
    args["crosswalk"]["pairs"] = [["s3", "s1"], ["s2", "s2"], ["s1", "s3"], ["s4", "s4"]]
    result = preflight(**with_evidence(args))  # item s1 is NTS train, not NTS test
    assert result["status"] == "REVIEW_REQUIRED"
    assert not result["crosswalk_identity_verified"]
    overlap = preflight(**with_evidence(args, subject_ids=["s3"]))
    assert overlap["status"] == "BLOCKED"
    assert overlap["checkpoint_audit"]["overlap_status"] == "declared_overlap"


@pytest.mark.parametrize("change", [{"subject_namespace": "nts_subject"},
                                    {"group_folder": "splits/eeg/task/other"},
                                    {"identity": ["eeg", "task", "other"]}])
def test_exposure_from_other_source_namespace_is_rejected(change):
    with pytest.raises(ValueError, match="mismatch"):
        preflight(**with_evidence(fixture(), **change))


def replace_item(args, item):
    raw = encode(item)
    args["item_bytes"] = raw
    args["expected_item_sha256"] = args["crosswalk"]["item_sha256"] = digest(raw)


def test_duplicate_group_folders_cannot_bind_source_identity():
    args = fixture()
    item = json.loads(args["item_bytes"])
    item["groups"].append(deepcopy(item["groups"][0]))
    item["groups"][1]["study"]["name"] = "Other study"
    replace_item(args, item)
    for index in (0, 1):
        with pytest.raises(ValueError, match="ambiguous.*group"):
            preflight(**(args | {"group_index": index}))


def test_multiple_spaces_do_not_establish_subject_namespace():
    args = fixture()
    item = json.loads(args["item_bytes"])
    item["groups"][0]["spaces"] = ["space-a", "space-b"]
    replace_item(args, item)
    result = preflight(**with_evidence(args))
    assert result["status"] == "BLOCKED"
    assert result["checkpoint_audit"]["overlap_status"] == "unknown"
    assert "NEURALBENCH_SUBJECT_NAMESPACE_AMBIGUOUS" in result["reasons"]


@pytest.mark.parametrize("subject", ["unknown", "ｓ１"])
def test_placeholder_or_normalization_collision_in_source_blocks(subject):
    args = fixture(extra_rows=[("r6", subject, "train")])
    result = preflight(**with_evidence(args, subject_ids=[subject]))
    assert result["status"] == "BLOCKED"
    assert "NEURALBENCH_SUBJECT_IDS_UNRESOLVED" in result["reasons"]
    assert not result["checkpoint_audit"]["eligible_for_manual_review"]


def test_nts_normalized_subject_collision_is_not_a_disjoint_split():
    args = fixture()
    args["nts_splits"]["test"] = ["Ｐ１", "p4"]
    args["heldout_subjects"] = ["Ｐ１", "p4"]
    with pytest.raises(ValueError, match="ambiguous NTS subject"):
        preflight(**args)


def test_recording_collision_detected_without_rewriting_ids():
    args = fixture(extra_rows=[("Ｓ３", "s1", "train")])
    result = preflight(**with_evidence(args))
    assert result["status"] == "BLOCKED"
    assert "NEURALBENCH_RECORDING_SUBJECT_ID_COLLISION" in result["reasons"]
