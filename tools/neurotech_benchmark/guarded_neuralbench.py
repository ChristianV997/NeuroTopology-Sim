"""Offline, review-only bridge between NeuralBench and fixed NTS splits.

No signals, checkpoints, or evaluators are accepted or executed. The existing
compare_guarded uses complement-of-fold training, which is not a fixed
train/validation/test protocol. Reuse its window validator, not that training
schedule. A review plan is not authorization or evidence of provenance.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json

from .guarded_matched import _rational_seconds, validate_guarded_split
from .neuralbench_preflight import _identifier, _identity_key, preflight


class PreflightBlocked(ValueError):
    """The upstream preflight did not permit even a review plan."""

    def __init__(self, report):
        super().__init__("NeuralBench preflight blocked")
        self.report = report


def plan_guarded_neuralbench(*, preflight_inputs, nts_dataset_id,
                             neuralbench_identity, windows, held_out, guard_s):
    """Plan declared fixed-split checks only; never authorize or run evaluation.

    windows are ordered metadata rows with dataset_id, window_id, participant
    (NTS namespace), recording, start_s and end_s. held_out maps fold IDs to
    explicit, disjoint groups partitioning the NTS test split only. Training
    remains the declared train split; validation is reserved, not training.
    preflight_inputs are the keyword arguments to neuralbench_preflight.preflight.
    """
    inputs = deepcopy(preflight_inputs)
    report = preflight(**inputs)
    # Even a future new status must not silently grant execution.
    if (report.get("status") != "REVIEW_REQUIRED"
            or report.get("independent_evaluation_cleared") is not False
            or report.get("crosswalk_identity_verified") is not False):
        raise PreflightBlocked(report)
    if (not _identifier(nts_dataset_id) or nts_dataset_id != report["nts_dataset_id"]
            or type(neuralbench_identity) not in (tuple, list)
            or list(neuralbench_identity) != report["identity"]):
        raise ValueError("dataset or NeuralBench identity mismatch")

    splits = {name: set(inputs["nts_splits"][name]) for name in ("train", "val", "test")}
    population = set().union(*splits.values())
    if type(held_out) is not dict or len(held_out) < 2:
        raise ValueError("at least two explicit test folds required")
    folds, assigned = {}, set()
    for fold, group in held_out.items():
        if (not _identifier(fold) or type(group) not in (list, tuple) or not group
                or not all(_identifier(p) for p in group)
                or len(set(group)) != len(group) or assigned.intersection(group)):
            raise ValueError("invalid or overlapping test folds")
        folds[fold] = tuple(group)
        assigned.update(group)
    if assigned != splits["test"]:
        raise ValueError("folds must partition exactly the declared NTS test IDs")
    if len({_identity_key(f) for f in folds}) != len(folds):
        raise ValueError("ambiguous fold IDs")

    fields = {"dataset_id", "window_id", "participant", "recording", "start_s", "end_s"}
    if type(windows) not in (list, tuple) or not windows:
        raise ValueError("explicit ordered windows required")
    rows, ids, recording_keys, owners, observed = [], set(), {}, {}, set()
    for row in windows:
        if type(row) is not dict or set(row) != fields:
            raise ValueError("exact window metadata fields required")
        if row["dataset_id"] != nts_dataset_id:
            raise ValueError("window dataset identity mismatch")
        wid, person, rec = (row[k] for k in ("window_id", "participant", "recording"))
        if not all(_identifier(v) for v in (wid, person, rec)) or person not in population:
            raise ValueError("unknown participant or invalid window identity")
        if _identity_key(wid) in ids:
            raise ValueError("duplicate or ambiguous window identity")
        ids.add(_identity_key(wid))
        key = _identity_key(rec)
        if key in recording_keys and recording_keys[key] != rec:
            raise ValueError("ambiguous recording identity")
        recording_keys[key] = rec
        if rec in owners and owners[rec] != person:
            raise ValueError("recording assigned to multiple participants")
        owners[rec] = person
        observed.add(person)
        rows.append({k: row[k] for k in fields})
    if observed != population:
        raise ValueError("windows must cover every declared NTS participant")

    def subset(people):
        return [r for r in rows if r["participant"] in people]

    train, val, test = (subset(splits[s]) for s in ("train", "val", "test"))
    # These checks also validate all intervals and duplicate physical windows.
    checks = [
        {"split": "train_val", **validate_guarded_split(train, val, guard_s=guard_s)},
        {"split": "train_test", **validate_guarded_split(train, test, guard_s=guard_s)},
        {"split": "val_test", **validate_guarded_split(val, test, guard_s=guard_s)},
    ]
    fold_checks = {}
    for fold, people in folds.items():
        fold_checks[fold] = {
            "test_ids": sorted(people),
            **validate_guarded_split(train, subset(set(people)), guard_s=guard_s),
        }
    declaration = {
        "schema": "NTS.GuardedNeuralBenchDeclaration.v2",
        "preflight": report, "nts_dataset_id": nts_dataset_id,
        "neuralbench_identity": list(neuralbench_identity),
        # Bind the exact evidence and caller's terms, not just the lossy
        # compatible/disjoint audit statuses in the preflight report.
        "checkpoint_terms": {
            "evidence_bytes_sha256": (sha256(inputs["evidence_bytes"]).hexdigest()
                                      if inputs.get("evidence_bytes") is not None else None),
            "evidence_sha256": inputs.get("evidence_sha256"),
            "accepted_license": inputs.get("accepted_license"),
            "accepted_dataset_license": inputs.get("accepted_dataset_license"),
            "intended_use": inputs.get("use"),
        },
        "guard_s": _rational_seconds(guard_s),
        "folds": {f: sorted(g) for f, g in folds.items()},
        "windows": [{**r, "start_s": _rational_seconds(r["start_s"]),
                     "end_s": _rational_seconds(r["end_s"])} for r in rows],
    }
    digest = sha256(json.dumps(declaration, sort_keys=True, separators=(",", ":"),
                               allow_nan=False).encode()).hexdigest()
    return {
        "schema": "NTS.GuardedNeuralBenchPlan.v1", "status": "REVIEW_ONLY",
        "preflight": report, "declaration_sha256": digest,
        "split_checks": checks, "fold_checks": fold_checks,
        "training_ids": sorted(splits["train"]), "validation_ids": sorted(splits["val"]),
        "execution_authorized": False, "independent_evaluation_cleared": False,
        "provenance_verified": False, "scientific_pass": False,
        "execution_blockers": [
            "SEPARATE_EXECUTION_AUTHORIZATION_REQUIRED",
            "COMPARE_GUARDED_REQUIRES_COMPLEMENT_FOLDS",
        ],
    }
