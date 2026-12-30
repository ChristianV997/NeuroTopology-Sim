"""Offline subject-heldout bridge from declared NTS splits to a pinned NeuralBench item.

All inputs are caller-supplied metadata bytes or declarations. No files, network,
signals or checkpoints are opened. A matching digest does not authenticate the
authority of its source. This preflight can request review, never clear an
independent evaluation or authorize use.
"""
from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import asdict, replace
from hashlib import sha256
import io
import json
import unicodedata

from tools.neuralbench_split_audit import SPLITS, audit_checkpoint, audit_split_item

CROSSWALK_SCHEMA = "NTS.NeuralBenchSubjectCrosswalk.v1"
MAX_SUBJECTS = 100_000


def _identifier(value):
    return (type(value) is str and 0 < len(value) <= 256 and value == value.strip()
            and _identity_key(value) not in {"n/a", "nan", "none", "null", "unknown"}
            and all(unicodedata.category(c)[0] != "C" for c in value))


def _subjects(values, label):
    if (type(values) not in (list, tuple) or not 1 <= len(values) <= MAX_SUBJECTS
            or not all(_identifier(v) for v in values) or len(set(values)) != len(values)):
        raise ValueError(f"{label}: explicit unique subject IDs required")
    return set(values)


def _digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")
    return sha256(data).hexdigest()


def _identity_key(value):
    # Used only to detect ambiguity, never to join or rewrite identifiers.
    return unicodedata.normalize("NFKC", value).casefold()


def _ambiguous_ids(values):
    return len({_identity_key(v) for v in values}) != len(values)


def preflight(item_bytes, files, *, expected_item_sha256, identity, group_index,
              heldout_unit, nts_dataset_id, nts_splits, heldout_subjects, crosswalk,
              checkpoint_sha256, evidence_bytes=None, evidence_sha256=None,
              accepted_license=None, accepted_dataset_license=None, use=None):
    """Check a complete, explicit subject crosswalk against verified split tables.

    ``nts_splits`` maps train/val/test to unique NTS participant IDs; the explicit
    ``heldout_subjects`` are NTS IDs and must equal the test split. ``crosswalk``
    contains exactly schema, nts_dataset_id, identity (device/task/dataset list),
    item_sha256, group_folder, and pairs (NTS ID, item subject ID). Mapping is
    bijective over the declared NTS population. Train/val may be subsets of the
    corresponding item splits; test must equal the full item test population.
    The NTS split and crosswalk are declarations, not authenticated observations.
    """
    if heldout_unit != "subject":
        raise ValueError("subject-heldout identity required; other units are not substitutes")
    if not _identifier(nts_dataset_id):
        raise ValueError("explicit NTS dataset identity required")
    if not isinstance(files, Mapping):
        raise ValueError("supplied split table bytes required")
    # Use the same immutable byte values for validation and membership checks.
    files = dict(files)
    split = audit_split_item(item_bytes, files, expected_item_sha256=expected_item_sha256,
                             identity=identity, group_index=group_index, heldout_unit=heldout_unit)
    # The reused checkpoint evidence binds the folder, not the group index.
    # Duplicate folder names therefore cannot identify a unique source group.
    item = json.loads(item_bytes)
    groups = item["groups"]
    if sum(isinstance(g, dict) and g.get("folder") == split.group_folder for g in groups) != 1:
        raise ValueError("ambiguous NeuralBench group folder")
    multiple_spaces = len(groups[group_index]["spaces"]) != 1
    if type(nts_splits) is not dict or set(nts_splits) != set(SPLITS):
        raise ValueError("exact NTS train/val/test splits required")
    populations = {s: _subjects(nts_splits[s], f"NTS {s}") for s in SPLITS}
    if any(populations[a] & populations[b] for a, b in (("train", "val"), ("train", "test"), ("val", "test"))):
        raise ValueError("NTS subject splits overlap")
    all_subjects = set().union(*populations.values())
    if len(all_subjects) > MAX_SUBJECTS:
        raise ValueError("too many NTS subjects")
    if _ambiguous_ids(all_subjects):
        raise ValueError("ambiguous NTS subject IDs across splits")
    heldout = _subjects(heldout_subjects, "heldout")
    if heldout != populations["test"]:
        raise ValueError("heldout identity must exactly match NTS test subjects")

    fields = {"schema", "nts_dataset_id", "identity", "item_sha256", "group_folder", "pairs"}
    if (type(crosswalk) is not dict or set(crosswalk) != fields
            or crosswalk["schema"] != CROSSWALK_SCHEMA
            or crosswalk["nts_dataset_id"] != nts_dataset_id
            or crosswalk["identity"] != list(split.identity)
            or crosswalk["item_sha256"] != split.item_sha256
            or crosswalk["group_folder"] != split.group_folder):
        raise ValueError("crosswalk schema or dataset binding mismatch")
    pairs = crosswalk["pairs"]
    if type(pairs) not in (list, tuple) or len(pairs) != len(all_subjects):
        raise ValueError("complete explicit crosswalk required")
    mapping = {}
    used = set()
    for pair in pairs:
        if (type(pair) not in (list, tuple) or len(pair) != 2
                or not all(_identifier(v) for v in pair)):
            raise ValueError("invalid crosswalk pair")
        nts_id, nb_id = pair
        if nts_id in mapping or nb_id in used:
            raise ValueError("crosswalk must be one-to-one")
        mapping[nts_id] = nb_id
        used.add(nb_id)
    if set(mapping) != all_subjects:
        raise ValueError("crosswalk must cover exactly the declared NTS subjects")

    # The reused audit has already verified the recording table hash, schema and
    # counts. Read only those same supplied bytes to check train/val membership.
    rows = csv.DictReader(io.StringIO(files["recordings.csv"].decode("utf-8"), newline=""), strict=True)
    official = {s: set() for s in SPLITS}
    timeline_subject = {}
    for row in rows:
        official[row["split"]].add(row["subject"])
        timeline_subject[row["timeline"]] = row["subject"]
    official_subjects = set().union(*official.values())
    if any(not {mapping[n] for n in populations[s]} <= official[s] for s in SPLITS):
        raise ValueError("crosswalk subjects do not match the declared NeuralBench split")
    if {mapping[n] for n in heldout} != set(split.test_subjects):
        raise ValueError("heldout crosswalk must exactly match NeuralBench test subjects")

    checkpoint = audit_checkpoint(split, checkpoint_sha256=checkpoint_sha256,
                                  evidence_bytes=evidence_bytes, evidence_sha256=evidence_sha256,
                                  accepted_license=accepted_license,
                                  accepted_dataset_license=accepted_dataset_license, use=use)
    reasons = []
    if not all(_identifier(s) for s in official_subjects) or _ambiguous_ids(official_subjects):
        reasons.append("NEURALBENCH_SUBJECT_IDS_UNRESOLVED")
        if checkpoint.overlap_status == "declared_disjoint":
            checkpoint = replace(checkpoint, overlap_status="unknown", eligible_for_manual_review=False)
    if multiple_spaces:
        # The recording table has no per-row space namespace to disambiguate IDs.
        reasons.append("NEURALBENCH_SUBJECT_NAMESPACE_AMBIGUOUS")
        if checkpoint.overlap_status == "declared_disjoint":
            checkpoint = replace(checkpoint, overlap_status="unknown", eligible_for_manual_review=False)
    # The reused audit checks the declared namespace and item binding, but a
    # nonempty list of foreign IDs alone cannot establish disjointness. Only
    # interpret IDs within this exact item's subject namespace. Preserve a
    # known overlap even when additional IDs cannot be resolved.
    if evidence_bytes is not None:
        exposure = set(json.loads(evidence_bytes)["subject_ids"])  # already pinned and validated
        if exposure - official_subjects:
            reasons.append("CHECKPOINT_SUBJECT_NAMESPACE_UNRESOLVED")
            if checkpoint.overlap_status == "declared_disjoint":
                checkpoint = replace(checkpoint, overlap_status="unknown", eligible_for_manual_review=False)
    # A recording ID that is also another person's subject ID is ambiguous
    # if a declaration accidentally used the recording namespace.
    subject_keys = {_identity_key(s) for s in official_subjects}
    if any(_identity_key(t) in subject_keys and _identity_key(t) != _identity_key(subject)
           for t, subject in timeline_subject.items()):
        reasons.append("NEURALBENCH_RECORDING_SUBJECT_ID_COLLISION")
        if checkpoint.overlap_status == "declared_disjoint":
            checkpoint = replace(checkpoint, overlap_status="unknown", eligible_for_manual_review=False)
    if any(official[a] & official[b] for a, b in (("train", "val"), ("train", "test"), ("val", "test"))):
        reasons.append("NEURALBENCH_SUBJECT_SPLITS_OVERLAP")
    if checkpoint.overlap_status != "declared_disjoint":
        reasons.append("CHECKPOINT_EXPOSURE_" + checkpoint.overlap_status.upper())
    if checkpoint.license_status != "declared_compatible":
        reasons.append("CHECKPOINT_TERMS_" + checkpoint.license_status.upper())
    if checkpoint.dataset_license_status != "declared_compatible":
        reasons.append("DATASET_TERMS_" + checkpoint.dataset_license_status.upper())
    if not checkpoint.eligible_for_manual_review and not reasons:
        reasons.append("SPLIT_NOT_ELIGIBLE")

    return {
        "schema": "NTS.NeuralBenchPreflight.v1",
        "status": "BLOCKED" if reasons else "REVIEW_REQUIRED",
        "reasons": reasons,
        "nts_dataset_id": nts_dataset_id,
        "identity": list(split.identity), "group_folder": split.group_folder,
        "item_sha256": split.item_sha256, "checkpoint_sha256": checkpoint_sha256,
        "heldout_unit": "subject", "nts_split_basis": "caller_declared",
        "crosswalk_identity_verified": False,
        "crosswalk_sha256": _digest({**crosswalk, "pairs": sorted(mapping.items())}),
        "nts_splits_sha256": _digest({s: sorted(populations[s]) for s in SPLITS}),
        "heldout_sha256": _digest(sorted(heldout)),
        "subject_counts": {s: len(populations[s]) for s in SPLITS},
        "neuralbench_split_status": split.split_status,
        "test_subject_overlap_count": split.test_subject_overlap_count,
        "checkpoint_audit": asdict(checkpoint),
        "independent_evaluation_cleared": False,
    }
