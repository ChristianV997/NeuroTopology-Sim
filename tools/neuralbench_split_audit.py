"""Offline checks of supplied NeuralBench release-bundle metadata, never signals.

The caller supplies an independently pinned item.json digest. Matching it
authenticates bytes against that anchor, not the anchor's authority.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import csv
import gzip
from hashlib import sha256
import io
import json
import math
import re
from typing import Mapping
from urllib.parse import urlsplit

SPLITS = ("train", "val", "test")
MAX_ITEM_BYTES = 4 * 1024 * 1024
MAX_TABLE_BYTES = 64 * 1024 * 1024
_HEX64 = re.compile(r"[0-9a-f]{64}")
_HEX40 = re.compile(r"[0-9a-f]{40}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_MISSING = {"", "n/a", "nan", "none", "null"}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _digest(value: object) -> bool:
    return type(value) is str and _HEX64.fullmatch(value) is not None


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def _json(data: bytes, expected: str) -> dict:
    _require(type(data) is bytes and len(data) <= MAX_ITEM_BYTES and _digest(expected),
             "bounded JSON bytes and independent SHA-256 required")
    _require(sha256(data).hexdigest() == expected, "JSON SHA-256 mismatch")
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
    _require(type(obj) is dict, "JSON object required")
    return obj


def _id(value: object) -> bool:
    return type(value) is str and bool(value.strip()) and value.strip() == value and value.lower() not in _MISSING


def _table(data: bytes, name: str, spec: dict) -> tuple[list[str], list[dict[str, str]]]:
    _require(type(data) is bytes and len(data) <= MAX_TABLE_BYTES, "bounded table bytes required")
    if name.endswith(".gz"):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = stream.read(MAX_TABLE_BYTES + 1)
        _require(len(data) <= MAX_TABLE_BYTES, "expanded table too large")
    _require(sha256(data).hexdigest() == spec.get("sha256"), f"{name} SHA-256 mismatch")
    reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    header = next(reader, [])
    _require(bool(header) and len(set(header)) == len(header), f"{name} invalid header")
    rows = []
    for row in reader:
        _require(len(row) == len(header), f"{name} invalid row")
        rows.append(dict(zip(header, row)))
    _require(type(spec.get("rows")) is int and spec["rows"] == len(rows), f"{name} row count mismatch")
    return header, rows


def _positive(value: str) -> int:
    _require(re.fullmatch(r"[1-9][0-9]{0,11}", value) is not None, "invalid trigger count")
    return int(value)


@dataclass(frozen=True)
class SplitAudit:
    identity: tuple[str, str, str]
    group_folder: str
    item_sha256: str
    heldout_unit: str
    test_overlap_count: int
    test_subject_overlap_count: int
    test_subjects: tuple[str, ...]
    split_status: str
    # A byte match cannot establish training exposure or legal permission.
    independent_evaluation_cleared: bool = field(default=False, init=False)


def audit_split_item(item_bytes: bytes, files: Mapping[str, bytes], *,
                     expected_item_sha256: str, identity: tuple[str, str, str],
                     group_index: int, heldout_unit: str) -> SplitAudit:
    """Check one official-format item/group against a caller-pinned item hash.

    Files are keyed by basename within the selected group. Trigger gzip hashes
    cover decompressed UTF-8 bytes, as in the upstream release exporter.
    """
    _require(type(identity) is tuple and len(identity) == 3 and
             all(type(x) is str and _NAME.fullmatch(x) for x in identity), "invalid item identity")
    _require(type(group_index) is int and group_index >= 0, "invalid group index")
    _require(heldout_unit in ("subject", "recording", "stimulus", "trigger"), "invalid heldout unit")
    item = _json(item_bytes, expected_item_sha256)
    _require(item.get("status") == "ok" and type(item.get("commit")) is str and
             _HEX40.fullmatch(item["commit"]) is not None, "successful pinned exporter item required")
    device, task, dataset = identity
    _require(tuple(item.get(k) for k in ("device", "task", "dataset")) == identity, "item identity mismatch")
    groups = item.get("groups")
    _require(type(groups) is list and group_index < len(groups) and type(groups[group_index]) is dict,
             "missing group")
    group = groups[group_index]
    folder = group.get("folder")
    base = f"splits/{device}/{task}/{dataset}"
    _require(type(folder) is str and (folder == base or
             re.fullmatch(re.escape(base) + r"/space-[A-Za-z0-9][A-Za-z0-9._-]*", folder) is not None),
             "invalid group folder")
    spaces, study = group.get("spaces"), group.get("study")
    trigger_types, split_steps = group.get("trigger_event_type"), group.get("split_steps")
    # The exporter records None for a device without a named space.
    _require(type(spaces) is list and bool(spaces) and all(s is None or _id(s) for s in spaces)
             and len(set(spaces)) == len(spaces), "invalid spaces")
    _require(type(study) is dict and _id(study.get("name"))
             and type(study.get("public")) is bool and "version" in study and "query" in study,
             "invalid study metadata")
    _require(type(trigger_types) is list and bool(trigger_types) and all(_id(t) for t in trigger_types)
             and len(set(trigger_types)) == len(trigger_types) and type(split_steps) is dict,
             "invalid trigger or split metadata")
    specs = group.get("files")
    _require(type(specs) is dict and isinstance(files, Mapping) and
             set(specs) == set(files) and "recordings.csv" in specs and
             set(specs) <= {"recordings.csv", "stimuli.csv", "triggers.csv.gz"}, "exact group files required")
    tables = {}
    for name, spec in specs.items():
        _require(type(spec) is dict and _digest(spec.get("sha256")), "invalid file specification")
        tables[name] = _table(files[name], name, spec)
    columns = group.get("stimulus_columns")
    _require(type(columns) is list and all(_id(c) for c in columns) and
             len(set(columns)) == len(columns) and not set(columns) &
             {"timeline", "subject", "split", "n_triggers", "start", "type"}, "invalid stimulus columns")
    _require(bool(columns) == ("stimuli.csv" in tables), "stimulus table mismatch")
    header, recordings = tables["recordings.csv"]
    _require(set(header) == {"timeline", "subject", "split", "n_triggers"}, "invalid recordings columns")
    by_unit = {unit: {s: set() for s in SPLITS} for unit in ("subject", "recording", "stimulus", "trigger")}
    rec_counts = Counter()
    subjects = {}
    for row in recordings:
        timeline, subject, split = row["timeline"], row["subject"], row["split"]
        _require(_id(timeline) and _id(subject) and split in SPLITS, "invalid recording identity")
        _require(timeline not in subjects or subjects[timeline] == subject, "conflicting recording subject")
        subjects[timeline] = subject
        key = (timeline, split)
        _require(key not in rec_counts, "duplicate recording/split")
        rec_counts[key] = _positive(row["n_triggers"])
        by_unit["subject"][split].add(subject)
        by_unit["recording"][split].add(timeline)
    _require(all(by_unit["recording"][s] for s in SPLITS), "empty split")
    stim_counts = Counter()
    if columns:
        header, stimuli = tables["stimuli.csv"]
        _require(set(header) == set(columns) | {"split", "n_triggers"}, "invalid stimuli columns")
        for row in stimuli:
            split = row["split"]
            _require(split in SPLITS and all(_id(row[c]) for c in columns), "invalid stimulus")
            key = tuple(row[c] for c in columns)
            _require((key, split) not in stim_counts, "duplicate stimulus/split")
            stim_counts[key, split] = _positive(row["n_triggers"])
            by_unit["stimulus"][split].add(key)
    if "triggers.csv.gz" in tables:
        header, triggers = tables["triggers.csv.gz"]
        expected = {"timeline", "start", "split", *columns}
        if len(trigger_types) > 1:
            expected.add("type")
        _require(set(header) == expected, "invalid triggers columns")
        actual_rec, actual_stim = Counter(), Counter()
        seen = set()
        for row in triggers:
            timeline, split = row["timeline"], row["split"]
            _require((timeline, split) in rec_counts and _id(row["start"]) and
                     ("type" not in row or row["type"] in trigger_types), "invalid trigger identity")
            start = float(row["start"])
            _require(math.isfinite(start) and start >= 0, "invalid trigger start")
            key = (timeline, start, row.get("type"))
            _require(key not in seen, "duplicate trigger")
            seen.add(key)
            by_unit["trigger"][split].add(key)
            actual_rec[timeline, split] += 1
            if columns:
                actual_stim[tuple(row[c] for c in columns), split] += 1
        _require(actual_rec == rec_counts and (not columns or actual_stim == stim_counts),
                 "trigger counts disagree with tables")
    else:
        _require(len(subjects) == len(recordings), "split recordings require trigger table")
        for split in SPLITS:
            by_unit["trigger"][split].update(by_unit["recording"][split])
    _require(not columns or all(sum(n for (_, s), n in stim_counts.items() if s == split) ==
                                sum(n for (_, s), n in rec_counts.items() if s == split)
                                for split in SPLITS), "stimulus counts disagree")
    counts = {s: {"recordings": len(by_unit["recording"][s]), "subjects": len(by_unit["subject"][s]),
                  "triggers": sum(n for (_, t), n in rec_counts.items() if t == s)} for s in SPLITS}
    if columns:
        for s in SPLITS:
            counts[s]["stimuli"] = len(by_unit["stimulus"][s])
    counts["test_subjects_also_in_train_or_val"] = len(
        by_unit["subject"]["test"] & (by_unit["subject"]["train"] | by_unit["subject"]["val"]))
    _require(json.dumps(counts, sort_keys=True) == json.dumps(group.get("counts"), sort_keys=True),
             "manifest counts disagree")
    _require(heldout_unit != "stimulus" or bool(columns), "stimulus holdout not represented")
    unit = by_unit[heldout_unit]
    overlap = len(unit["test"] & (unit["train"] | unit["val"]))
    subject_overlap = len(by_unit["subject"]["test"] & (by_unit["subject"]["train"] | by_unit["subject"]["val"]))
    return SplitAudit(identity, folder, expected_item_sha256, heldout_unit, overlap, subject_overlap,
                      tuple(sorted(by_unit["subject"]["test"])), "overlap" if overlap else "disjoint")


@dataclass(frozen=True)
class CheckpointAudit:
    overlap_status: str
    license_status: str
    dataset_license_status: str
    eligible_for_manual_review: bool
    independent_evaluation_cleared: bool = field(default=False, init=False)


def _https(value: object) -> bool:
    if not _id(value):
        return False
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None


def audit_checkpoint(split: SplitAudit, *, checkpoint_sha256: str,
                     evidence_bytes: bytes | None = None, evidence_sha256: str | None = None,
                     accepted_license: str | None = None, accepted_dataset_license: str | None = None,
                     use: str | None = None) -> CheckpointAudit:
    """Compare a caller-pinned exposure/terms declaration, not actual training data.

    Evidence is an NTS JSON declaration, not an upstream NeuralBench schema.
    Even a compatible declaration never grants permission or clears independence.
    """
    _require(isinstance(split, SplitAudit) and _digest(checkpoint_sha256), "split and checkpoint SHA-256 required")
    _require((evidence_bytes is None) == (evidence_sha256 is None), "both evidence bytes and digest required")
    overlap, license_status, dataset_license_status = "unknown", "unknown", "unknown"
    if evidence_bytes is not None:
        evidence = _json(evidence_bytes, evidence_sha256)
        _require(evidence.get("checkpoint_sha256") == checkpoint_sha256 and
                 evidence.get("identity") == list(split.identity) and
                 evidence.get("item_sha256") == split.item_sha256 and
                 evidence.get("group_folder") == split.group_folder and
                 evidence.get("subject_namespace") == "item_recordings_subject",
                 "checkpoint or dataset evidence mismatch")
        _require(_https(evidence.get("source_url")), "HTTPS evidence source required")
        exposure = evidence.get("subject_ids")
        complete = evidence.get("complete")
        _require(type(complete) is bool and type(exposure) is list and
                 all(_id(s) for s in exposure) and len(set(exposure)) == len(exposure),
                 "explicit subject exposure declaration required")
        if set(exposure) & set(split.test_subjects):
            overlap = "declared_overlap"
        elif complete and exposure and split.test_subjects:
            overlap = "declared_disjoint"
        allowed = {"apache-2.0": {"academic_noncommercial", "commercial"},
                   "mit": {"academic_noncommercial", "commercial"},
                   "cc0-1.0": {"academic_noncommercial", "commercial"},
                   "cc-by-4.0": {"academic_noncommercial", "commercial"},
                   "cc-by-nc-4.0": {"academic_noncommercial"}}

        def license_status_for(key, source, accepted):
            license_id = evidence.get(key)
            if not _https(evidence.get(source)) or type(license_id) is not str or license_id not in allowed:
                return "unknown"
            return ("declared_compatible" if accepted == license_id and use in allowed[license_id]
                    else "not_accepted_or_incompatible")

        license_status = license_status_for("license", "license_source_url", accepted_license)
        dataset_license_status = license_status_for("dataset_license", "dataset_license_source_url",
                                                    accepted_dataset_license)
    review = (split.split_status == "disjoint" and split.test_subject_overlap_count == 0 and
              overlap == "declared_disjoint" and
              license_status == dataset_license_status == "declared_compatible")
    return CheckpointAudit(overlap, license_status, dataset_license_status, review)
