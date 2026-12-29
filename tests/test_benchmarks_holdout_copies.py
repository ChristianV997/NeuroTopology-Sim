"""Holdout copy gap: a record that shares data with a holdout must not stay usable.

Before this change, `BenchmarkRegistry.lock_for_validation` refused a lock only
when the record it shared data with was already a used holdout. Locking a copy
first therefore left the original usable for discovery and training, and the
original could never be locked afterwards. A sibling exposed after a lock also
did not stop that holdout's validation or consumption.

Tests named `test_gap_*` fail on `main` and pass with the fix. Tests named
`test_*_keeps_*` or `test_*_stays_*` are regression guards: they pass on both.
"""
from __future__ import annotations

import pytest

from benchmarks.artifact_registry import ArtifactRecordV1
from benchmarks.dataset_registry import DatasetRecordV1
from benchmarks.export_registry import BenchmarkRegistry
from benchmarks.holdout_lock import HoldoutLockError

_SOURCE = "fixture cohort A (declared source)"


def _dataset(dataset_id, *, role="development", provenance=_SOURCE, artifact_paths=None,
             allowed=("transition_export",), forbidden=()):
    return DatasetRecordV1.make(
        dataset_id=dataset_id, display_name=dataset_id, modalities=["EEG"],
        current_role=role, allowed_uses=list(allowed), forbidden_uses=list(forbidden),
        contamination_status="unseen", claim_scope_ceiling="exploratory_metric",
        evidence_level_ceiling="L0_computational_artifact", provenance=provenance,
        limitations=["test only"], artifact_paths=list(artifact_paths or []),
    )


def _holdout(dataset_id, **kwargs):
    kwargs.setdefault("role", "locked_internal_validation")
    kwargs.setdefault("allowed", ("internal_validation",))
    return _dataset(dataset_id, **kwargs)


def _lock(registry, record_id, claim_family="fam_copy"):
    return registry.lock_for_validation(
        record_id, locked_by="operator", reason="copy gap test", claim_family=claim_family,
    )


# ── lock order: a copy and its original cannot both stay usable ─────────────

def test_gap_locking_a_copy_blocks_its_original_for_discovery():
    original = _dataset("ds_original")
    copy = _holdout("ds_copy")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (original, copy)})
    _lock(registry, "ds_copy")

    allowed, reason = registry.check_use("ds_original", "transition_export")

    assert not allowed
    assert "ds_copy" in reason


def test_gap_locking_the_original_blocks_its_copy_for_discovery():
    original = _holdout("ds_original")
    copy = _dataset("ds_copy")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (original, copy)})
    _lock(registry, "ds_original")

    allowed, reason = registry.check_use("ds_copy", "transition_export")

    assert not allowed
    assert "ds_original" in reason


def test_original_cannot_be_locked_once_its_copy_is_locked():
    original = _holdout("ds_original")
    copy = _holdout("ds_copy")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (original, copy)})
    _lock(registry, "ds_copy")

    with pytest.raises(HoldoutLockError):
        _lock(registry, "ds_original")


def test_copy_cannot_be_locked_once_its_original_is_locked():
    original = _holdout("ds_original")
    copy = _holdout("ds_copy")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (original, copy)})
    _lock(registry, "ds_original")

    with pytest.raises(HoldoutLockError):
        _lock(registry, "ds_copy")


# ── exposure: a sibling already seen, or seen after the lock ────────────────

def test_gap_lock_refused_when_a_sharing_record_was_already_seen():
    holdout = _holdout("ds_holdout")
    exposed = _dataset("ds_exposed")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (holdout, exposed)})
    registry.mark_seen("ds_exposed", seen_by="exploration")

    with pytest.raises(HoldoutLockError, match="exposed"):
        _lock(registry, "ds_holdout")


def test_gap_holdout_validation_refused_after_a_sharing_record_is_exposed():
    holdout = _holdout("ds_holdout")
    sibling = _dataset("ds_sibling")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (holdout, sibling)})
    _lock(registry, "ds_holdout")
    registry.mark_seen("ds_sibling", seen_by="exploration")

    allowed, reason = registry.check_use("ds_holdout", "internal_validation", claim_family="fam_copy")

    assert not allowed
    assert "ds_sibling" in reason


def test_gap_consume_refused_while_a_sharing_record_is_exposed():
    holdout = _holdout("ds_holdout")
    sibling = _dataset("ds_sibling")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (holdout, sibling)})
    _lock(registry, "ds_holdout")
    registry.mark_seen("ds_sibling", seen_by="exploration")

    with pytest.raises(HoldoutLockError, match="ds_sibling"):
        registry.consume_validation_lock("ds_holdout", claim_family="fam_copy", consumed_by="run")


# ── sharing through a declared file path, not only a declared source ────────

def test_gap_path_sharing_blocks_discovery_on_the_other_record():
    holdout = _holdout("ds_holdout", artifact_paths=["data/shared_recording.npz"])
    other = _dataset("ds_other", provenance="fixture cohort B", artifact_paths=["data/shared_recording.npz"])
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (holdout, other)})
    _lock(registry, "ds_holdout")

    allowed, reason = registry.check_use("ds_other", "transition_export")

    assert not allowed
    assert "ds_holdout" in reason


def test_gap_artifact_sharing_a_held_out_path_is_refused_for_discovery():
    holdout = _holdout("ds_holdout", artifact_paths=["contracts/shared_result.json"])
    artifact = ArtifactRecordV1.make(
        dataset_id="ds_other", path="contracts/shared_result.json", artifact_kind="json",
        current_role="development", allowed_uses=["transition_export"], forbidden_uses=[],
        contamination_status="unseen", claim_scope_ceiling="exploratory_metric",
        evidence_level_ceiling="L0_computational_artifact", produced_by="fixture producer",
        limitations=["test only"],
    )
    registry = BenchmarkRegistry(
        datasets={holdout.dataset_id: holdout}, artifacts={artifact.artifact_id: artifact},
    )
    _lock(registry, "ds_holdout")

    allowed, reason = registry.check_use(artifact.artifact_id, "transition_export")

    assert not allowed
    assert "ds_holdout" in reason


# ── regression guards: the fix must not block unrelated or legitimate use ───

def test_unrelated_records_stay_usable_after_a_lock():
    holdout = _holdout("ds_holdout")
    unrelated = _dataset("ds_unrelated", provenance="fixture cohort C")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (holdout, unrelated)})
    _lock(registry, "ds_holdout")

    allowed, _ = registry.check_use("ds_unrelated", "transition_export")

    assert allowed


def test_holdout_keeps_its_own_validation_use_when_nothing_shares_its_data():
    holdout = _holdout("ds_holdout")
    unrelated = _dataset("ds_unrelated", provenance="fixture cohort C")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (holdout, unrelated)})
    _lock(registry, "ds_holdout")

    allowed, _ = registry.check_use("ds_holdout", "internal_validation", claim_family="fam_copy")

    assert allowed


def test_copy_stays_permitted_for_documentation_after_a_lock():
    original = _dataset("ds_original")
    copy = _holdout("ds_copy")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in (original, copy)})
    _lock(registry, "ds_copy")

    allowed, _ = registry.check_use("ds_original", "documentation")

    assert allowed
