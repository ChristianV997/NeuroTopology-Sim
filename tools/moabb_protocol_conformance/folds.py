"""Check supplied offline fold identities, not data or benchmark execution."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

FOLD_SCHEMA_VERSION = "NeuroTopology.MoabbFoldManifest.v1"
_SUBJECT_POLICIES = {"cross_subject_leave_one_out", "custom_subject_holdout"}
_WITHIN_POLICIES = {"within_session_kfold", "within_subject_session_pooled_kfold"}
_CV_POLICIES = _SUBJECT_POLICIES - {"custom_subject_holdout"} | _WITHIN_POLICIES | {
    "cross_session_leave_one_out"
}
_ID_FIELDS = ("subject_id", "session_id", "recording_id", "trial_id", "window_id")


def _identifier(value: Any) -> Optional[str]:
    # Do not silently turn booleans, floats, containers or null into IDs.
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    return str(value).strip() or None


def assess_fold_manifest(
    manifest: Any,
    *,
    split_policy: str,
    unit_of_analysis: str,
    dataset_id: Optional[str],
    dataset_subject_ids: Any = None,
    train_subject_ids: Any = None,
    test_subject_ids: Any = None,
) -> Dict[str, Any]:
    """Assess supplied identities per fold; missing evidence never passes.

    IDs are scoped hierarchically: session by subject, recording by session,
    trial by session/optional recording, and window by trial. Within-session
    splits must block trials, even when rows describe individual windows.
    """
    missing: set[str] = set()
    errors: set[str] = set()
    results = []

    def finish() -> Dict[str, Any]:
        status = "failed" if errors else "inconclusive" if missing else "ok"
        return {
            "status": status,
            "findings": sorted(errors | missing),
            "folds": sorted(results, key=lambda item: item["fold_id"]),
            "evidence": "supplied_identity_manifest_only",
        }

    if split_policy not in _CV_POLICIES | {"custom_subject_holdout"}:
        missing.add("fold_policy_not_supported")
    if split_policy in _WITHIN_POLICIES and unit_of_analysis == "subject":
        missing.add("subject_unit_with_within_subject_split")

    def id_list(value: Any, label: str) -> Optional[set[str]]:
        if value is None:
            missing.add(f"{label}_missing")
            return None
        if not isinstance(value, list):
            errors.add(f"{label}_must_be_list")
            return None
        ids = [_identifier(item) for item in value]
        if not ids or any(item is None for item in ids):
            errors.add(f"{label}_invalid")
        valid = {item for item in ids if item is not None}
        if len(valid) != len(ids):
            errors.add(f"{label}_duplicate_or_invalid")
        return valid

    declared = {}
    for side, values in (("train", train_subject_ids), ("test", test_subject_ids)):
        if values is not None:
            declared[side] = id_list(values, f"declared_{side}_subjects")
    inventory = (
        id_list(dataset_subject_ids, "dataset_subject_ids")
        if dataset_subject_ids is not None else None
    )

    if manifest is None:
        missing.add("fold_manifest_missing")
        return finish()
    if not isinstance(manifest, Mapping):
        errors.add("fold_manifest_must_be_object")
        return finish()
    version = manifest.get("schema_version")
    if version is None:
        missing.add("fold_schema_missing")
    elif version != FOLD_SCHEMA_VERSION:
        errors.add("fold_schema_mismatch")
    bound_id = _identifier(manifest.get("dataset_id"))
    if bound_id is None or dataset_id is None:
        missing.add("fold_dataset_binding_missing")
    elif bound_id != dataset_id:
        errors.add("fold_dataset_mismatch")

    expected = id_list(manifest.get("expected_fold_ids"), "expected_fold_ids")
    folds = manifest.get("folds")
    if folds is None:
        missing.add("folds_missing")
        return finish()
    if not isinstance(folds, list):
        errors.add("folds_must_be_list")
        return finish()
    if not folds:
        missing.add("folds_empty")
        return finish()

    seen_folds: set[str] = set()
    seen_test: set[tuple] = set()
    partitions = []
    recording_modes: dict[tuple, set[bool]] = {}
    for fold in folds:
        if not isinstance(fold, Mapping):
            errors.add("fold_must_be_object")
            continue
        fold_id = _identifier(fold.get("fold_id"))
        if fold_id is None:
            missing.add("fold_id_missing_or_invalid")
            continue
        if fold_id in seen_folds:
            errors.add(f"{fold_id}:duplicate_fold_id")
            continue
        seen_folds.add(fold_id)
        local_errors: set[str] = set()
        local_missing: set[str] = set()

        def read_side(side: str) -> list[tuple]:
            rows = fold.get(side)
            if rows is None:
                local_missing.add(f"{side}_missing")
                return []
            if not isinstance(rows, list):
                local_errors.add(f"{side}_must_be_list")
                return []
            if not rows:
                local_errors.add(f"{side}_empty")
            required = {0, 1, 3} if split_policy in _WITHIN_POLICIES else (
                {0, 1} if split_policy == "cross_session_leave_one_out" else {0}
            )
            identities = []
            seen_rows = set()
            for row in rows:
                if not isinstance(row, Mapping):
                    local_errors.add(f"{side}_row_must_be_object")
                    continue
                if set(row) - set(_ID_FIELDS):
                    local_errors.add(f"{side}_unknown_id_fields")
                parts = []
                for index, field in enumerate(_ID_FIELDS):
                    if row.get(field) is None:
                        if index in required:
                            local_missing.add(f"{side}_{field}_missing")
                        parts.append(None)
                    else:
                        value = _identifier(row[field])
                        if value is None:
                            local_errors.add(f"{side}_{field}_invalid")
                        parts.append(value)
                if ((parts[1] is not None and parts[0] is None)
                    or (parts[2] is not None and parts[1] is None)
                    or (parts[3] is not None and parts[1] is None)
                    or (parts[4] is not None and parts[3] is None)):
                    local_missing.add(f"{side}_id_parent_missing")
                if any(parts[i] is None for i in required):
                    continue
                identity = tuple(parts)
                if parts[3] is not None:
                    recording_modes.setdefault(tuple(parts[:2]), set()).add(parts[2] is not None)
                if identity in seen_rows:
                    local_errors.add(f"{side}_duplicate_row")
                seen_rows.add(identity)
                identities.append(identity)
            return identities

        train, test = read_side("train"), read_side("test")
        train_subjects = {row[0] for row in train}
        test_subjects = {row[0] for row in test}
        if inventory is not None and (train_subjects | test_subjects) - inventory:
            local_errors.add("subject_not_in_dataset_inventory")
        for side, subjects in (("train", train_subjects), ("test", test_subjects)):
            if declared.get(side) is not None and subjects != declared[side]:
                # Partial evidence cannot establish an exact mismatch.
                if local_missing:
                    local_missing.add(f"{side}_declared_subjects_unverified")
                else:
                    local_errors.add(f"{side}_declared_subjects_mismatch")

        test_groups: set[tuple] = set()
        if split_policy in _SUBJECT_POLICIES:
            if train_subjects & test_subjects:
                local_errors.add("train_test_subject_overlap")
            if split_policy == "cross_subject_leave_one_out" and len(test_subjects) > 1:
                local_errors.add("loo_requires_one_test_subject")
            test_groups = {(s,) for s in test_subjects}
        elif split_policy == "cross_session_leave_one_out":
            train_sessions = {row[:2] for row in train}
            test_sessions = {row[:2] for row in test}
            if len(train_subjects | test_subjects) > 1:
                local_errors.add("cross_session_requires_one_subject")
            if len(test_sessions) > 1:
                local_errors.add("loo_requires_one_test_session")
            if train_sessions & test_sessions:
                local_errors.add("train_test_session_overlap")
            test_groups = test_sessions
        elif split_policy in _WITHIN_POLICIES:
            if len(train_subjects | test_subjects) > 1:
                local_errors.add("within_subject_requires_one_subject")
            sessions = {row[:2] for row in train + test}
            if split_policy == "within_session_kfold" and len(sessions) > 1:
                local_errors.add("within_session_requires_one_session")
            if unit_of_analysis == "session" and (
                {row[:2] for row in train} & {row[:2] for row in test}
            ):
                local_missing.add("session_unit_overlaps_train_test")
            if unit_of_analysis == "recording":
                if any(row[2] is None for row in train + test):
                    local_missing.add("recording_unit_ids_missing")
                elif {row[:3] for row in train} & {row[:3] for row in test}:
                    local_missing.add("recording_unit_overlaps_train_test")
            train_trials = {row[:4] for row in train}
            test_groups = {row[:4] for row in test}
            if train_trials & test_groups:
                local_errors.add("train_test_trial_overlap")
        if split_policy in _CV_POLICIES and test_groups & seen_test:
            local_errors.add("repeated_test_group_across_folds")
        seen_test.update(test_groups)
        if train and test and not local_errors and not local_missing:
            if split_policy == "cross_subject_leave_one_out":
                partitions.append(((), {(s,) for s in train_subjects}, test_groups))
            elif split_policy == "cross_session_leave_one_out":
                partitions.append(((next(iter(train_subjects)),), train_sessions, test_groups))
            elif split_policy in _WITHIN_POLICIES:
                context = tuple(train[0][:2 if split_policy == "within_session_kfold" else 1])
                partitions.append((context, train_trials, test_groups))
        errors.update(f"{fold_id}:{finding}" for finding in local_errors)
        missing.update(f"{fold_id}:{finding}" for finding in local_missing)
        results.append({
            "fold_id": fold_id,
            "status": "failed" if local_errors else "inconclusive" if local_missing else "ok",
            "findings": sorted(local_errors | local_missing),
        })
    if expected is not None:
        if expected - seen_folds:
            missing.add("expected_folds_missing")
        if seen_folds - expected:
            errors.add("unexpected_fold_ids")
    if any(len(modes) > 1 for modes in recording_modes.values()):
        missing.add("mixed_recording_identity_scope")
    # CV/LOO partitions must cover the observed population and use its
    # complement for training. Do not infer completeness from partial folds.
    if not errors and not missing and split_policy in _CV_POLICIES:
        populations: dict[tuple, set[tuple]] = {}
        held_out: dict[tuple, set[tuple]] = {}
        for context, train_groups, test_groups in partitions:
            populations.setdefault(context, set()).update(train_groups | test_groups)
            held_out.setdefault(context, set()).update(test_groups)
        for context, train_groups, test_groups in partitions:
            if train_groups != populations[context] - test_groups:
                errors.add("cv_train_not_population_complement")
        if any(populations[key] != held_out[key] for key in populations):
            missing.add("cv_observed_groups_not_all_held_out")
    return finish()
