import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy

import pytest

from tools.neuralbench_split_audit import audit_checkpoint, audit_split_item


def digest(data):
    return sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True).encode()


def fixture(*, shared=False, triggers=False, stimuli=False):
    recordings = ("timeline,subject,split,n_triggers\n"
                  "r1,s1,train,2\nr2,s2,val,1\nr3,s3,test,1\n")
    if shared:
        recordings = recordings.replace("r3,s3,test", "r3,s1,test")
    if triggers:
        recordings = recordings.replace("r1,s1,train,2", "r1,s1,train,1").replace("r3,s3,test,1", "r1,s1,test,1")
        if shared:
            recordings = recordings.replace("r3,s1,test", "r1,s1,test")
    files = {"recordings.csv": recordings.encode()}
    subjects = {"train": "s1", "val": "s2", "test": "s1" if shared or triggers else "s3"}
    counts = {s: {"recordings": 1, "subjects": 1, "triggers": 2 if s == "train" and not triggers else 1}
              for s in ("train", "val", "test")}
    counts["test_subjects_also_in_train_or_val"] = int(shared or triggers)
    if triggers:
        suffix = ",word" if stimuli else ""
        words = (",a", ",b", ",c") if stimuli else ("", "", "")
        raw = ("timeline,start,split" + suffix + "\n" +
               f"r1,0.000000,train{words[0]}\nr2,1.000000,val{words[1]}\nr1,2.000000,test{words[2]}\n").encode()
        files["triggers.csv.gz"] = gzip.compress(raw, mtime=0)
    if stimuli:
        files["stimuli.csv"] = ("word,split,n_triggers\na,train," +
                                ("1" if triggers else "2") + "\nb,val,1\nc,test,1\n").encode()
        for s in ("train", "val", "test"):
            counts[s]["stimuli"] = 1
    specs = {}
    for name, data in files.items():
        raw = gzip.decompress(data) if name.endswith(".gz") else data
        specs[name] = {"sha256": digest(raw), "rows": len(raw.splitlines()) - 1}
    group = {"folder": "splits/eeg/task/data", "files": specs, "counts": counts,
             "stimulus_columns": ["word"] if stimuli else [], "spaces": ["default"],
             "study": {"name": "Study", "version": None, "query": None, "public": True},
             "trigger_event_type": ["Stimulus"], "split_steps": {}}
    item = {"device": "eeg", "task": "task", "dataset": "data", "status": "ok",
            "commit": "a" * 40, "groups": [group]}
    return item, files


def audit(item, files, unit="subject", **changes):
    raw = encode(item)
    args = dict(expected_item_sha256=digest(raw), identity=("eeg", "task", "data"),
                group_index=0, heldout_unit=unit)
    args.update(changes)
    return audit_split_item(raw, files, **args)


def evidence(**changes):
    obj = {"checkpoint_sha256": "b" * 64, "subject_ids": ["s9"],
           "complete": True, "source_url": "https://example.org/exposure",
           "license": "cc-by-nc-4.0", "license_source_url": "https://example.org/model-card",
           "dataset_license": "cc0-1.0", "dataset_license_source_url": "https://example.org/dataset"}
    return obj | changes


def check(split, obj, **changes):
    scope = {"identity": list(split.identity), "item_sha256": split.item_sha256,
             "group_folder": split.group_folder, "subject_namespace": "item_recordings_subject"}
    raw = encode(scope | obj)
    args = dict(checkpoint_sha256="b" * 64, evidence_bytes=raw, evidence_sha256=digest(raw),
                accepted_license="cc-by-nc-4.0", accepted_dataset_license="cc0-1.0",
                use="academic_noncommercial")
    args.update(changes)
    return audit_checkpoint(split, **args)


def test_disjoint_and_checkpoint_review_is_not_clearance():
    item, files = fixture(stimuli=True)
    split = audit(item, files)
    assert split.split_status == "disjoint" and split.test_subjects == ("s3",)
    result = check(split, evidence())
    assert result.eligible_for_manual_review
    assert not result.independent_evaluation_cleared
    assert not split.independent_evaluation_cleared


def test_overlap_depends_on_requested_unit_and_trigger_files_are_decompressed():
    item, files = fixture(triggers=True, stimuli=True)
    assert audit(item, files, "subject").split_status == "overlap"
    assert audit(item, files, "recording").test_overlap_count == 1
    assert audit(item, files, "trigger").split_status == "disjoint"
    assert audit(item, files, "stimulus").split_status == "disjoint"
    files["triggers.csv.gz"] = gzip.compress(gzip.decompress(files["triggers.csv.gz"]), mtime=123)
    assert audit(item, files, "trigger").split_status == "disjoint"


def test_pins_identity_counts_and_required_files_fail_closed():
    item, files = fixture(triggers=True)
    for changes in ({"expected_item_sha256": "0" * 64}, {"identity": ("eeg", "other", "data")},
                    {"group_index": 1}, {"heldout_unit": "stimulus"}):
        with pytest.raises(ValueError):
            audit(item, files, **changes)
    with pytest.raises(ValueError):
        audit(item, {"recordings.csv": files["recordings.csv"]})
    with pytest.raises(ValueError):
        audit(item, files | {"recordings.csv": files["recordings.csv"] + b"tamper"})
    item["groups"][0]["counts"]["test"]["subjects"] = 99
    with pytest.raises(ValueError, match="counts"):
        audit(item, files)


def test_rehashed_inconsistent_trigger_and_duplicate_recording_rejected():
    item, files = fixture(triggers=True)
    raw = gzip.decompress(files["triggers.csv.gz"]).replace(b"2.000000", b"0.000000")
    files["triggers.csv.gz"] = gzip.compress(raw)
    item["groups"][0]["files"]["triggers.csv.gz"]["sha256"] = digest(raw)
    with pytest.raises(ValueError, match="duplicate trigger"):
        audit(item, files)
    item, files = fixture()
    raw = files["recordings.csv"] + b"r1,s1,train,2\n"
    files["recordings.csv"] = raw
    item["groups"][0]["files"]["recordings.csv"] = {"sha256": digest(raw), "rows": 4}
    with pytest.raises(ValueError, match="duplicate recording"):
        audit(item, files)


def test_unknown_overlap_and_licenses_never_clear():
    split = audit(*fixture())
    assert not audit_checkpoint(split, checkpoint_sha256="b" * 64).eligible_for_manual_review
    for change in ({"complete": False}, {"subject_ids": []}, {"subject_ids": ["s3"]},
                   {"license": "unknown"}, {"dataset_license": "unknown"},
                   {"license_source_url": None}, {"dataset_license_source_url": None}):
        assert not check(split, evidence(**change)).eligible_for_manual_review
    assert not check(split, evidence(), use="commercial").eligible_for_manual_review
    assert not check(split, evidence(), accepted_license="mit").eligible_for_manual_review
    assert check(split, evidence(subject_ids=["s3"], complete=False)).overlap_status == "declared_overlap"
    with pytest.raises(ValueError, match="mismatch"):
        check(split, evidence(checkpoint_sha256="c" * 64))
    with pytest.raises(ValueError, match="mismatch"):
        check(split, evidence(identity=["eeg", "other", "data"]))
    with pytest.raises(ValueError, match="SHA-256"):
        check(split, evidence(), evidence_sha256="0" * 64)


def test_split_overlap_blocks_even_with_compatible_declarations():
    split = audit(*fixture(shared=True))
    assert split.split_status == "overlap"
    assert not check(split, evidence()).eligible_for_manual_review
    trigger = audit(*fixture(triggers=True), unit="trigger")
    assert trigger.split_status == "disjoint" and trigger.test_subject_overlap_count == 1
    assert not check(trigger, evidence()).eligible_for_manual_review


def test_scope_and_upstream_metadata_are_required():
    split = audit(*fixture())
    for change in ({"identity": ["meg", "task", "data"]}, {"item_sha256": "c" * 64},
                   {"group_folder": "splits/eeg/task/other"}, {"subject_namespace": "other"}):
        with pytest.raises(ValueError, match="mismatch"):
            check(split, evidence(**change))
    for key in ("spaces", "study", "trigger_event_type", "split_steps"):
        item, files = fixture()
        del item["groups"][0][key]
        with pytest.raises(ValueError):
            audit(item, files)
    item, files = fixture()
    item["groups"][0]["spaces"] = [None]
    assert audit(item, files).split_status == "disjoint"


def test_candidate_ci_registers_implementation_and_test():
    root = Path(__file__).resolve().parents[1]
    config = runpy.run_path(str(root / ".github/workflows/round6_experimental_tests.py"))["COMPONENTS"]
    component = config["neuralbench_split_audit"]
    assert component["candidate_pairs"] == ({"implementation": "tools/neuralbench_split_audit.py",
                                              "test": "tests/test_neuralbench_split_audit.py"},)
    assert "tests/test_neuralbench_split_audit.py" in component["tests"]
    assert "tests/test_neuralbench_split_audit.py" in (root / ".github/workflows/required-checks.yml").read_text()
