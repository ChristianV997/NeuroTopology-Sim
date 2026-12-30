"""Use-policy and holdout-lock tests for benchmarks.split_policy / holdout_lock.

Uses the real committed benchmarks/registry_seed.json for the seeded
dataset/artifact scenarios (ds005620, ds000245), and small synthetic
in-memory records for the generic contamination/lock mechanics.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from benchmarks.artifact_registry import ArtifactRecordV1
from benchmarks.dataset_registry import DatasetRecordV1
from benchmarks.export_registry import BenchmarkRegistry
from benchmarks.holdout_lock import (
    HoldoutLockError,
    consume_validation_lock,
    lock_for_validation,
    shares_data,
)
from benchmarks.split_policy import (
    PolicyError,
    assert_allowed_use,
    can_use_dataset,
    mark_seen,
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SEED = _REPO_ROOT / "benchmarks" / "registry_seed.json"


@pytest.fixture()
def registry():
    return BenchmarkRegistry.load(_SEED)


def _dev_dataset(**overrides):
    kwargs = dict(
        dataset_id="ds_dev",
        display_name="dev dataset",
        modalities=["EEG"],
        current_role="development",
        allowed_uses=["transition_export", "phase_space_export"],
        forbidden_uses=["final_claim_confirmation", "cross_dataset_replication_claim"],
        contamination_status="unseen",
        claim_scope_ceiling="exploratory_metric",
        evidence_level_ceiling="L0_computational_artifact",
        provenance="synthetic fixture",
        limitations=["test only"],
    )
    kwargs.update(overrides)
    return DatasetRecordV1.make(**kwargs)


def _locked_dataset(**overrides):
    kwargs = dict(
        dataset_id="ds_locked",
        display_name="locked validation dataset",
        modalities=["EEG"],
        current_role="locked_internal_validation",
        allowed_uses=["internal_validation", "final_claim_confirmation"],
        forbidden_uses=[],
        contamination_status="unseen",
        claim_scope_ceiling="exploratory_metric",
        evidence_level_ceiling="L0_computational_artifact",
        provenance="synthetic fixture",
        limitations=["test only"],
    )
    kwargs.update(overrides)
    return DatasetRecordV1.make(**kwargs)


# ── 3. Use policy ────────────────────────────────────────────────────────────

def test_ds005620_development_artifact_allows_transition_export(registry):
    allowed, reason = registry.check_use("ds005620", "transition_export")
    assert allowed, reason


def test_ds005620_development_artifact_blocks_final_claim_confirmation(registry):
    allowed, reason = registry.check_use("ds005620", "final_claim_confirmation")
    assert not allowed
    assert "forbidden_uses" in reason


def test_ds000245_development_artifact_allows_phase_space_export(registry):
    allowed, reason = registry.check_use("ds000245", "phase_space_export")
    assert allowed, reason


def test_ds005917_candidate_blocks_transition_export(registry):
    allowed, reason = registry.check_use("ds005917", "transition_export")
    assert not allowed


def test_ds005917_candidate_allows_documentation(registry):
    allowed, reason = registry.check_use("ds005917", "documentation")
    assert allowed, reason


def test_seen_by_llm_blocks_independent_validation():
    record = _locked_dataset(current_role="development", contamination_status="seen_by_llm")
    allowed, reason = can_use_dataset(record, "internal_validation", claim_family="fam")
    assert not allowed
    assert "rule 2" in reason


def test_seen_by_theory_generation_blocks_independent_validation():
    record = _locked_dataset(current_role="development", contamination_status="seen_by_theory_generation")
    allowed, reason = can_use_dataset(record, "external_validation", claim_family="fam")
    assert not allowed
    assert "rule 2" in reason


def test_retired_blocks_all_non_documentation_use():
    record = _dev_dataset(current_role="retired", allowed_uses=["transition_export"], forbidden_uses=[])
    for use in ("transition_export", "phase_space_export", "feature_design", "visualization"):
        allowed, reason = can_use_dataset(record, use)
        assert not allowed, use
        assert "rule 5" in reason
    allowed, reason = can_use_dataset(record, "documentation")
    assert allowed, reason


def test_deprecated_blocks_all_non_documentation_use():
    record = _dev_dataset(current_role="deprecated", allowed_uses=["visualization"], forbidden_uses=[])
    allowed, reason = can_use_dataset(record, "visualization")
    assert not allowed
    allowed, reason = can_use_dataset(record, "documentation")
    assert allowed


def test_unknown_requested_use_fails_closed():
    record = _dev_dataset()
    allowed, reason = can_use_dataset(record, "some_made_up_use_that_does_not_exist")
    assert not allowed
    assert "rule 7" in reason


def test_always_blocked_use_rejected_even_if_in_allowed_uses_list():
    # Defense in depth: even a misconfigured record that lists a blocked use
    # in allowed_uses must still be rejected (rule 6 short-circuits first).
    record = _dev_dataset()
    record.allowed_uses = list(record.allowed_uses) + ["clinical_claim"]
    allowed, reason = can_use_dataset(record, "clinical_claim")
    assert not allowed
    assert "rule 6" in reason


def test_exploration_development_role_cannot_confirm_a_claim():
    record = _dev_dataset(allowed_uses=["transition_export", "final_claim_confirmation"], forbidden_uses=[])
    allowed, reason = can_use_dataset(record, "final_claim_confirmation")
    assert not allowed
    assert "rule 1" in reason


def test_assert_allowed_use_raises_policy_error_on_denial():
    record = _dev_dataset()
    with pytest.raises(PolicyError):
        assert_allowed_use(record, "final_claim_confirmation")


def test_assert_allowed_use_passes_silently_when_allowed():
    record = _dev_dataset()
    assert_allowed_use(record, "transition_export")  # should not raise


def test_mark_seen_updates_contamination_status_and_seen_by():
    record = _dev_dataset()
    mark_seen(record, seen_by="llm", note="tested via a fixture")
    assert record.contamination_status == "seen_by_llm"
    assert any("llm" in s for s in record.seen_by)


def test_mark_seen_rejects_unknown_kind():
    record = _dev_dataset()
    with pytest.raises(PolicyError):
        mark_seen(record, seen_by="not_a_real_kind")


def test_mark_seen_refuses_to_mutate_terminal_state():
    record = _dev_dataset(contamination_status="validation_consumed")
    with pytest.raises(PolicyError):
        mark_seen(record, seen_by="exploration")


# ── 4. Holdout locks ─────────────────────────────────────────────────────────

def test_lock_for_validation_requires_reason_and_claim_family():
    record = _locked_dataset()
    with pytest.raises(HoldoutLockError):
        lock_for_validation(record, locked_by="operator", reason="", claim_family="fam_x")
    with pytest.raises(HoldoutLockError):
        lock_for_validation(record, locked_by="operator", reason="valid reason", claim_family="")


def test_lock_for_validation_requires_locked_role():
    record = _dev_dataset()  # role is "development", not a locked_* role
    with pytest.raises(HoldoutLockError):
        lock_for_validation(record, locked_by="operator", reason="valid reason", claim_family="fam_x")


def test_locked_validation_allows_only_matching_validation_use():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered replication", claim_family="fam_x")
    allowed, _ = can_use_dataset(record, "internal_validation", claim_family="fam_x")
    assert allowed
    allowed, reason = can_use_dataset(record, "internal_validation", claim_family="fam_other")
    assert not allowed
    assert "does not match" in reason
    allowed, reason = can_use_dataset(record, "external_validation", claim_family="fam_x")
    assert not allowed
    assert "requires role 'locked_external_validation'" in reason


def test_validation_consumption_marks_record_consumed():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered replication", claim_family="fam_x")
    consume_validation_lock(record, claim_family="fam_x", consumed_by="exporter_run_1")
    assert record.validation_lock["consumed"] is True
    assert record.contamination_status == "validation_consumed"


def test_consumed_validation_cannot_be_reused_as_fresh_validation():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered replication", claim_family="fam_x")
    consume_validation_lock(record, claim_family="fam_x", consumed_by="exporter_run_1")
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="fam_x", consumed_by="exporter_run_2")
    allowed, reason = can_use_dataset(record, "internal_validation", claim_family="fam_x")
    assert not allowed
    assert "already been consumed" in reason


def test_cannot_issue_new_lock_over_unconsumed_lock():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="first lock", claim_family="fam_x")
    with pytest.raises(HoldoutLockError):
        lock_for_validation(record, locked_by="operator", reason="second lock", claim_family="fam_y")


@pytest.mark.parametrize("exposure", ["training", "model_selection", "exploration", "llm", "theory_generation"])
def test_discovery_exposure_cannot_be_relabelled_as_external_holdout(exposure):
    record = _locked_dataset(current_role="locked_external_validation",
                             allowed_uses=["external_validation", "final_claim_confirmation"])
    mark_seen(record, seen_by=exposure)
    for use in ("external_validation", "final_claim_confirmation"):
        allowed, _ = can_use_dataset(record, use, claim_family="fam_x")
        assert not allowed
    with pytest.raises(HoldoutLockError, match="unseen"):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam_x")


def test_seen_history_cannot_be_erased_by_changing_status():
    record = _locked_dataset(current_role="locked_external_validation", allowed_uses=["external_validation"])
    mark_seen(record, seen_by="training")
    record.contamination_status = "unseen"
    assert not can_use_dataset(record, "external_validation", claim_family="fam_x")[0]
    with pytest.raises(HoldoutLockError, match="unseen"):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam_x")


def test_consumed_lock_cannot_be_replaced_after_status_reset():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="first", claim_family="fam_x")
    consume_validation_lock(record, claim_family="fam_x", consumed_by="run")
    original_lock = dict(record.validation_lock)
    record.contamination_status = "unseen"
    with pytest.raises(HoldoutLockError, match="cannot be replaced"):
        lock_for_validation(record, locked_by="operator", reason="second", claim_family="fam_y")
    assert record.validation_lock == original_lock
    assert not can_use_dataset(record, "internal_validation", claim_family="fam_x")[0]


def test_prospective_role_requires_protocol_id():
    record = _dev_dataset(
        current_role="prospective", allowed_uses=["prospective_prediction"], forbidden_uses=[],
        prospective_protocol_id=None,
    )
    allowed, reason = can_use_dataset(record, "prospective_prediction")
    assert not allowed
    assert "rule 4" in reason

    record.prospective_protocol_id = "PROTO-2026-001"
    allowed, reason = can_use_dataset(record, "prospective_prediction")
    assert allowed, reason


@pytest.mark.parametrize("role", ["invented", "", None, ["prospective"]])
def test_unknown_role_cannot_confirm_even_with_allowed_use_and_lock(role):
    record = _locked_dataset(current_role=role, allowed_uses=["final_claim_confirmation"])
    record.validation_lock = {"locked_at": "now", "locked_by": "operator", "reason": "test",
                              "allowed_claim_family": "fam", "consumed": False}
    assert not can_use_dataset(record, "final_claim_confirmation", claim_family="fam")[0]


def test_prospective_confirmation_requires_protocol_and_matching_fresh_lock():
    record = _locked_dataset(current_role="prospective", prospective_protocol_id="proto",
                             allowed_uses=["prospective_prediction", "prospective_prediction_claim",
                                           "final_claim_confirmation"])
    assert can_use_dataset(record, "prospective_prediction")[0]
    assert not can_use_dataset(record, "prospective_prediction_claim", claim_family="fam")[0]
    lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="fam")
    for use in ("prospective_prediction_claim", "final_claim_confirmation"):
        assert not can_use_dataset(record, use)[0]
        assert not can_use_dataset(record, use, claim_family="other")[0]
        assert can_use_dataset(record, use, claim_family="fam")[0]
    consume_validation_lock(record, claim_family="fam", consumed_by="run")
    assert not can_use_dataset(record, "prospective_prediction_claim", claim_family="fam")[0]


def test_prospective_lock_requires_real_protocol_and_family():
    record = _locked_dataset(current_role="prospective", prospective_protocol_id="  ")
    with pytest.raises(HoldoutLockError, match="protocol"):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    record.prospective_protocol_id = "proto"
    with pytest.raises(HoldoutLockError):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="  ")


@pytest.mark.parametrize("kind", ["dataset", "artifact"])
def test_registry_check_use_validates_record_before_authorizing(registry, kind):
    record = next(iter(registry.datasets.values() if kind == "dataset" else registry.artifacts.values()))
    key = record.dataset_id if kind == "dataset" else record.artifact_id
    record.current_role = "development"
    record.contamination_status = "unseen"
    record.allowed_uses = ["documentation"]
    record.forbidden_uses = []
    record.limitations = []
    allowed, reason = registry.check_use(key, "documentation")
    assert not allowed and "invalid registry record" in reason


@pytest.mark.parametrize("role,use", [
    ("locked_internal_validation", "internal_validation"),
    ("locked_external_validation", "external_validation"),
    ("prospective", "prospective_prediction_claim"),
])
def test_registry_allows_valid_locked_confirmation_workflows(role, use):
    record = _locked_dataset(current_role=role, prospective_protocol_id="proto",
                             allowed_uses=[use, "final_claim_confirmation"])
    registry = BenchmarkRegistry(datasets={record.dataset_id: record})
    registry.lock_for_validation(record.dataset_id, locked_by="operator", reason="preregistered", claim_family="fam")
    assert registry.check_use(record.dataset_id, use, claim_family="fam")[0]
    assert registry.check_use(record.dataset_id, "final_claim_confirmation", claim_family="fam")[0]
    assert not registry.check_use(record.dataset_id, use, claim_family="other")[0]


@pytest.mark.parametrize("field,value", [
    ("dataset_id", "different"), ("current_role", "locked_external_validation"),
    ("prospective_protocol_id", "different"), ("prospective_protocol_id", "  "),
])
def test_lock_binding_rejects_changed_record_role_or_protocol(field, value):
    record = _locked_dataset(current_role="prospective", prospective_protocol_id="proto",
                             allowed_uses=["final_claim_confirmation"])
    lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    setattr(record, field, value)
    assert record.validate()
    assert not can_use_dataset(record, "final_claim_confirmation", claim_family="fam")[0]
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="fam", consumed_by="run")


def test_artifact_lock_cannot_be_transplanted_or_reparented():
    from benchmarks.split_policy import can_use_artifact

    record = ArtifactRecordV1(artifact_id="art", dataset_id="ds", produced_by="fixture",
                               path="synthetic/fixture.json", artifact_kind="fixture",
                               current_role="locked_external_validation", allowed_uses=["external_validation"])
    lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    assert can_use_artifact(record, "external_validation", claim_family="fam")[0]
    record.dataset_id = "other"
    assert not can_use_artifact(record, "external_validation", claim_family="fam")[0]
    record.dataset_id = "ds"
    record.artifact_id = "other"
    assert not can_use_artifact(record, "external_validation", claim_family="fam")[0]


@pytest.mark.parametrize("updates", [
    {"consumed": False, "consumed_at": "now"}, {"consumed": False, "consumed_by": "run"},
    {"consumed": True, "consumed_at": "now", "consumed_by": "run"},
    {"consumed": True, "consumed_at": " ", "consumed_by": "run"},
    {"consumed": "false"}, {"locked_by": "  "}, {"reason": 42}, {"allowed_claim_family": None},
])
def test_contradictory_or_malformed_lock_cannot_be_used_or_consumed(updates):
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    record.validation_lock.update(updates)
    assert record.validate()
    assert not can_use_dataset(record, "internal_validation", claim_family="fam")[0]
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="fam", consumed_by="run")


@pytest.mark.parametrize("provenance", [None, False, 42, [], {}, "", "  "])
def test_invalid_provenance_rejected_at_registry_and_lock_issuance(provenance):
    record = _locked_dataset(provenance=provenance)
    assert record.validate()
    with pytest.raises(HoldoutLockError, match="provenance"):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")


@pytest.mark.parametrize("field,value", [
    ("provenance", "another synthetic source"),
    ("artifact_paths", ["other/fixture.json"]),
    ("modalities", ["PPG"]),
    ("label_quality", "changed"),
    ("claim_scope_ceiling", "changed"),
    ("evidence_level_ceiling", "changed"),
])
def test_locked_dataset_cannot_repoint_or_change_evidence_declarations(field, value):
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    setattr(record, field, value)
    assert record.validate()
    assert not can_use_dataset(record, "internal_validation", claim_family="fam")[0]
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="fam", consumed_by="run")


@pytest.mark.parametrize("field,value", [
    ("path", "other/fixture.json"), ("produced_by", "different-run"),
    ("artifact_kind", "different-kind"), ("record_kind", "candidate_unstructured"),
    ("external", True), ("modality", "PPG"), ("source_state", "other"),
    ("target_state", "other"), ("feature_families", ["different"]),
])
def test_locked_artifact_cannot_repoint_or_change_producer_or_scope(field, value):
    from benchmarks.split_policy import can_use_artifact

    record = ArtifactRecordV1(
        artifact_id="art", dataset_id="ds", path="synthetic/fixture.json",
        artifact_kind="fixture", produced_by="synthetic-run",
        current_role="locked_external_validation", allowed_uses=["external_validation"],
    )
    lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    setattr(record, field, value)
    assert not can_use_artifact(record, "external_validation", claim_family="fam")[0]
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="fam", consumed_by="run")


@pytest.mark.parametrize("placeholder", ["unknown", " UNSPECIFIED ", "latest", "unversioned"])
def test_placeholder_provenance_cannot_be_locked(placeholder):
    record = _locked_dataset(provenance=placeholder)
    with pytest.raises(HoldoutLockError, match="provenance"):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    artifact = ArtifactRecordV1(
        artifact_id="art", dataset_id="ds", path="synthetic/fixture.json",
        artifact_kind="fixture", produced_by=placeholder,
        current_role="locked_external_validation",
    )
    with pytest.raises(HoldoutLockError, match="provenance"):
        lock_for_validation(artifact, locked_by="operator", reason="test", claim_family="fam")


@pytest.mark.parametrize("external", ["false", "true", 0, 1, None])
def test_artifact_external_flag_cannot_be_coerced_to_bypass_local_checks(external, tmp_path):
    record = ArtifactRecordV1.from_dict({
        "artifact_id": "art", "dataset_id": "ds", "path": "missing/fixture.json",
        "artifact_kind": "fixture", "produced_by": "synthetic-run",
        "external": external, "current_role": "locked_external_validation",
    })
    assert any("external must be a boolean" in error for error in record.validate(repo_root=tmp_path))
    with pytest.raises(HoldoutLockError, match="external"):
        lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")


def test_bound_lock_survives_serialization_and_can_be_consumed():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="test", claim_family="fam")
    restored = DatasetRecordV1.from_dict(record.to_dict())
    assert not restored.validate()
    assert can_use_dataset(restored, "internal_validation", claim_family="fam")[0]
    consume_validation_lock(restored, claim_family="fam", consumed_by="synthetic-run")
    assert not can_use_dataset(restored, "internal_validation", claim_family="fam")[0]


@pytest.mark.parametrize("kind", ["dataset", "artifact"])
def test_claim_family_cannot_be_relabelled_after_lock_issuance(kind):
    from benchmarks.split_policy import can_use_artifact

    record = _locked_dataset() if kind == "dataset" else ArtifactRecordV1(
        artifact_id="art", dataset_id="ds", path="synthetic/fixture.json",
        artifact_kind="fixture", produced_by="synthetic-run",
        current_role="locked_external_validation", allowed_uses=["external_validation"],
    )
    use = "internal_validation" if kind == "dataset" else "external_validation"
    can_use = can_use_dataset if kind == "dataset" else can_use_artifact
    lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="A")
    assert can_use(record, use, claim_family="A")[0]
    record.validation_lock["allowed_claim_family"] = "B"
    assert not can_use(record, use, claim_family="B")[0]
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="B", consumed_by="run")


# ── Retiring a locked or consumed holdout ────────────────────────────────


def _retire_by_role(record):
    record.current_role = "retired"


def _deprecate_by_role(record):
    record.current_role = "deprecated"


def _retire_by_status(record):
    record.contamination_status = "retired"


@pytest.mark.parametrize("consume", [False, True])
@pytest.mark.parametrize("retire", [_retire_by_role, _deprecate_by_role, _retire_by_status])
def test_locked_or_consumed_holdout_can_be_retired(consume, retire):
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="fam_x")
    if consume:
        consume_validation_lock(record, claim_family="fam_x", consumed_by="run_1")
    retire(record)
    assert record.validate() == []
    assert can_use_dataset(record, "documentation")[0]
    for use in ("internal_validation", "final_claim_confirmation"):
        assert not can_use_dataset(record, use, claim_family="fam_x")[0]


@pytest.mark.parametrize("retire", [_retire_by_role, _retire_by_status])
def test_retired_holdout_cannot_be_consumed_or_relocked(retire):
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="fam_x")
    retire(record)
    before = (record.contamination_status, dict(record.validation_lock))
    with pytest.raises(HoldoutLockError):
        consume_validation_lock(record, claim_family="fam_x", consumed_by="run_1")
    with pytest.raises(HoldoutLockError):
        lock_for_validation(record, locked_by="operator", reason="again", claim_family="fam_x")
    assert (record.contamination_status, record.validation_lock) == before


def test_retirement_does_not_let_a_locked_record_be_repointed():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="fam_x")
    record.current_role = "retired"
    record.provenance = "a different source"
    assert any("does not match" in error for error in record.validate())


def test_un_retiring_a_consumed_holdout_does_not_make_it_fresh():
    record = _locked_dataset()
    lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="fam_x")
    consume_validation_lock(record, claim_family="fam_x", consumed_by="run_1")
    record.contamination_status = "retired"
    record.contamination_status = "confirmatory_locked"
    assert not can_use_dataset(record, "internal_validation", claim_family="fam_x")[0]


def _lock(record):
    return lock_for_validation(record, locked_by="operator", reason="preregistered", claim_family="fam_x")


@pytest.mark.parametrize("use", ["theory_generation", "model_selection", "feature_design", "visualization"])
def test_locked_holdout_allows_no_discovery_use(use):
    record = _locked_dataset(allowed_uses=["internal_validation", "documentation", use])
    _lock(record)
    assert not can_use_dataset(record, use, claim_family="fam_x")[0]
    assert can_use_dataset(record, "internal_validation", claim_family="fam_x")[0]
    assert can_use_dataset(record, "documentation")[0]


def test_locked_role_allows_no_discovery_use_even_before_the_lock():
    record = _locked_dataset(allowed_uses=["theory_generation"])
    assert not can_use_dataset(record, "theory_generation")[0]


def test_changing_the_role_does_not_reopen_a_locked_holdout_to_discovery():
    record = _locked_dataset(allowed_uses=["internal_validation", "theory_generation"])
    _lock(record)
    record.current_role = "exploration"
    assert not can_use_dataset(record, "theory_generation")[0]


@pytest.mark.parametrize(
    "widen",
    [
        lambda r: r.allowed_uses.append("final_claim_confirmation"),
        lambda r: r.forbidden_uses.remove("cross_dataset_replication_claim"),
    ],
)
def test_permissions_cannot_be_widened_after_locking(widen):
    record = _locked_dataset(
        allowed_uses=["internal_validation", "cross_dataset_replication_claim"],
        forbidden_uses=["cross_dataset_replication_claim"],
    )
    _lock(record)
    widen(record)
    assert record.validate()
    assert not can_use_dataset(record, "internal_validation", claim_family="fam_x")[0]


def test_reordering_permissions_does_not_break_the_lock():
    record = _locked_dataset()
    _lock(record)
    record.allowed_uses.reverse()
    assert record.validate() == []


def test_retired_holdout_may_have_its_permissions_rewritten():
    record = _locked_dataset()
    _lock(record)
    record.current_role = "retired"
    record.allowed_uses = ["documentation"]
    assert record.validate() == []


@pytest.mark.parametrize("state", ["locked", "consumed", "retired"])
@pytest.mark.parametrize(
    "shared",
    [
        {"provenance": " Synthetic Fixture ", "artifact_paths": []},
        {"provenance": "another source", "artifact_paths": ["data/./holdout.csv"]},
    ],
)
def test_copy_of_a_used_holdout_cannot_be_locked(state, shared):
    original = _locked_dataset(artifact_paths=["data/holdout.csv"])
    copy = _locked_dataset(dataset_id="ds_copy", **shared)
    registry = BenchmarkRegistry({"ds_locked": original, "ds_copy": copy})
    registry.lock_for_validation("ds_locked", locked_by="operator", reason="preregistered", claim_family="fam_x")
    if state != "locked":
        registry.consume_validation_lock("ds_locked", claim_family="fam_x", consumed_by="run_1")
    if state == "retired":
        original.current_role = "retired"
    with pytest.raises(HoldoutLockError):
        registry.lock_for_validation("ds_copy", locked_by="operator", reason="preregistered", claim_family="fam_y")
    assert copy.validation_lock is None


def test_unrelated_holdout_can_still_be_locked():
    original = _locked_dataset(artifact_paths=["data/holdout.csv"])
    other = _locked_dataset(dataset_id="ds_other", provenance="another source", artifact_paths=["data/other.csv"])
    registry = BenchmarkRegistry({"ds_locked": original, "ds_other": other})
    for record_id in ("ds_locked", "ds_other"):
        registry.lock_for_validation(record_id, locked_by="operator", reason="preregistered", claim_family="fam_x")
    assert other.validation_lock


# ── 6. Shared-source guard is order-independent ─────────────────────────────
#
# A holdout's source must not be exposed to discovery, and a source that has
# been exposed must not become a holdout. Both must hold whichever happens
# first, so the guard cannot depend on the order of lock, exposure and use.

def _holdout_and_sibling():
    holdout = _locked_dataset(dataset_id="ds_holdout", provenance="shared raw release")
    sibling = _dev_dataset(dataset_id="ds_sibling", provenance="Shared Raw Release",
                           allowed_uses=["transition_export", "documentation"])
    return BenchmarkRegistry(datasets={holdout.dataset_id: holdout, sibling.dataset_id: sibling})


def test_shared_source_exposure_refused_when_sibling_is_locked():
    registry = _holdout_and_sibling()
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    with pytest.raises(PolicyError, match="ds_holdout"):
        registry.mark_seen("ds_sibling", seen_by="exploration")
    assert registry.get("ds_sibling").contamination_status == "unseen"


def test_shared_source_lock_refused_when_sibling_was_exposed():
    registry = _holdout_and_sibling()
    registry.mark_seen("ds_sibling", seen_by="exploration")
    with pytest.raises(HoldoutLockError, match="ds_sibling"):
        registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    assert registry.get("ds_holdout").validation_lock is None
    assert registry.get("ds_holdout").contamination_status == "unseen"


def test_shared_source_sibling_of_locked_holdout_is_documentation_only():
    registry = _holdout_and_sibling()
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    allowed, reason = registry.check_use("ds_sibling", "transition_export")
    assert not allowed and "ds_holdout" in reason
    allowed, reason = registry.check_use("ds_sibling", "documentation")
    assert allowed, reason


def test_shared_source_sibling_of_consumed_holdout_stays_refused():
    registry = _holdout_and_sibling()
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    registry.consume_validation_lock("ds_holdout", claim_family="fam", consumed_by="run")
    with pytest.raises(PolicyError, match="ds_holdout"):
        registry.mark_seen("ds_sibling", seen_by="llm")
    assert not registry.check_use("ds_sibling", "transition_export")[0]


def test_shared_source_guard_ignores_unrelated_records():
    holdout = _locked_dataset(dataset_id="ds_holdout", provenance="shared raw release")
    other = _dev_dataset(dataset_id="ds_other", provenance="unrelated release")
    registry = BenchmarkRegistry(datasets={holdout.dataset_id: holdout, other.dataset_id: other})
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    registry.mark_seen("ds_other", seen_by="exploration")
    assert registry.check_use("ds_other", "transition_export")[0]


def _locked_holdout_with_late_sibling(**sibling):
    """A locked holdout whose sibling joined the registry afterwards, as the adapters do in memory."""
    registry = _holdout_and_sibling()
    late = registry.datasets.pop("ds_sibling")
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    for key, value in sibling.items():
        setattr(late, key, value)
    registry.datasets["ds_sibling"] = late
    return registry


_EXPOSED = [
    {"contamination_status": "seen_by_llm", "seen_by": ["llm"]},
    {"contamination_status": "retired", "current_role": "retired", "seen_by": ["llm"]},
]


@pytest.mark.parametrize("sibling", _EXPOSED)
@pytest.mark.parametrize("use", ["internal_validation", "final_claim_confirmation"])
def test_shared_source_validation_use_refused_after_sibling_exposed(use, sibling):
    registry = _locked_holdout_with_late_sibling()
    assert registry.check_use("ds_holdout", use, claim_family="fam")[0]
    registry = _locked_holdout_with_late_sibling(**sibling)
    allowed, reason = registry.check_use("ds_holdout", use, claim_family="fam")
    assert not allowed and "ds_sibling" in reason


@pytest.mark.parametrize("sibling", _EXPOSED)
def test_shared_source_consume_refused_after_sibling_exposed(sibling):
    registry = _locked_holdout_with_late_sibling(**sibling)
    with pytest.raises(HoldoutLockError, match="ds_sibling"):
        registry.consume_validation_lock("ds_holdout", claim_family="fam", consumed_by="run")
    assert registry.get("ds_holdout").validation_lock["consumed"] is False
    assert registry.get("ds_holdout").contamination_status == "confirmatory_locked"


@pytest.mark.parametrize("first_consumed", [False, True])
def test_shared_source_cannot_be_consumed_twice(first_consumed):
    records = [_locked_dataset(dataset_id=i, provenance="shared raw release") for i in ("ds_a", "ds_b")]
    for record in records:
        lock_for_validation(record, locked_by="operator", reason="prereg", claim_family="fam")
    if first_consumed:
        consume_validation_lock(records[0], claim_family="fam", consumed_by="run_1")
    registry = BenchmarkRegistry(datasets={r.dataset_id: r for r in records})
    with pytest.raises(HoldoutLockError, match="ds_a"):
        registry.consume_validation_lock("ds_b", claim_family="fam", consumed_by="run_2")
    assert records[1].validation_lock["consumed"] is False


@pytest.mark.parametrize(
    "first, second",
    [
        ("data/h.csv", str(_REPO_ROOT / "data" / "h.csv")),
        ("./data/h.csv", str(_REPO_ROOT / "data" / "x" / ".." / "h.csv")),
        ("data/h.csv", f"../{_REPO_ROOT.name}/data/h.csv"),
        ("/data/h.csv", "//data/h.csv"),
        # Pairs that already counted as shared must keep counting.
        ("data/h.csv", "data\\h.csv"),
        ("../outside/h.csv", "../outside/./h.csv"),
        ("bad\0name.csv", "bad\0name.csv"),
    ],
)
def test_path_spellings_of_one_file_count_as_shared(first, second):
    a = _dev_dataset(dataset_id="a", provenance="release a", artifact_paths=[first])
    b = _dev_dataset(dataset_id="b", provenance="release b", artifact_paths=[second])
    assert shares_data(a, b) and shares_data(b, a)


def test_symlinked_path_counts_as_shared(tmp_path):
    (tmp_path / "h.csv").write_text("x", encoding="utf-8")
    (tmp_path / "link.csv").symlink_to(tmp_path / "h.csv")
    a = _dev_dataset(dataset_id="a", provenance="release a", artifact_paths=[str(tmp_path / "h.csv")])
    b = _dev_dataset(dataset_id="b", provenance="release b", artifact_paths=[str(tmp_path / "link.csv")])
    assert shares_data(a, b)


def test_relative_and_absolute_paths_of_different_files_are_not_shared():
    a = _dev_dataset(dataset_id="a", provenance="release a", artifact_paths=["data/h.csv"])
    b = _dev_dataset(dataset_id="b", provenance="release b", artifact_paths=["/data/h.csv"])
    assert not shares_data(a, b)


@pytest.mark.parametrize("spelling", ["Shared  raw\trelease", "shared raw\nrelease", "  SHARED RAW RELEASE "])
def test_provenance_whitespace_and_case_do_not_hide_a_shared_source(spelling):
    a = _dev_dataset(dataset_id="a", provenance="shared raw release")
    assert shares_data(a, _dev_dataset(dataset_id="b", provenance=spelling))
    assert not shares_data(a, _dev_dataset(dataset_id="b", provenance="shared rawrelease"))


def test_artifacts_with_one_path_and_different_kinds_count_as_one_source():
    first, second = (
        ArtifactRecordV1.make(
            dataset_id="ds", path="README.md", artifact_kind=kind, modality="EEG", produced_by="tool",
            current_role=role, allowed_uses=uses, limitations=["test only"],
        )
        for kind, role, uses in (
            ("family_a", "development", ["transition_export"]),
            ("family_b", "locked_internal_validation", ["internal_validation"]),
        )
    )
    registry = BenchmarkRegistry(artifacts={r.artifact_id: r for r in (first, second)})
    registry.mark_seen(first.artifact_id, seen_by="llm")
    with pytest.raises(HoldoutLockError, match=first.artifact_id):
        registry.lock_for_validation(second.artifact_id, locked_by="operator", reason="prereg", claim_family="fam")


# Order: lock, then exposure, then consume. The lock-time check cannot see an
# exposure that happens later, so consumption must re-check the source.

def test_shared_source_consume_refused_when_sibling_exposed_after_lock():
    registry = _holdout_and_sibling()
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    # Bypasses BenchmarkRegistry.mark_seen, which would refuse this exposure.
    mark_seen(registry.get("ds_sibling"), seen_by="exploration")
    with pytest.raises(HoldoutLockError, match="ds_sibling"):
        registry.consume_validation_lock("ds_holdout", claim_family="fam", consumed_by="run")
    holdout = registry.get("ds_holdout")
    assert holdout.validation_lock["consumed"] is False
    assert holdout.contamination_status == "confirmatory_locked"


def test_shared_path_consume_refused_when_sibling_exposed_after_lock():
    holdout = _locked_dataset(dataset_id="ds_holdout", artifact_paths=["data/holdout.csv"])
    sibling = _dev_dataset(dataset_id="ds_sibling", artifact_paths=["data/holdout.csv"])
    registry = BenchmarkRegistry(datasets={holdout.dataset_id: holdout, sibling.dataset_id: sibling})
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    mark_seen(sibling, seen_by="training")
    with pytest.raises(HoldoutLockError, match="ds_sibling"):
        registry.consume_validation_lock("ds_holdout", claim_family="fam", consumed_by="run")
    assert holdout.validation_lock["consumed"] is False


def test_shared_source_consume_allowed_when_sibling_unexposed():
    registry = _holdout_and_sibling()
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    registry.consume_validation_lock("ds_holdout", claim_family="fam", consumed_by="run")
    assert registry.get("ds_holdout").contamination_status == "validation_consumed"


def test_consume_refused_when_holdout_itself_exposed_after_lock():
    holdout = _locked_dataset(dataset_id="ds_holdout")
    registry = BenchmarkRegistry(datasets={holdout.dataset_id: holdout})
    registry.lock_for_validation("ds_holdout", locked_by="operator", reason="prereg", claim_family="fam")
    # Direct write of the exposure history; mark_seen refuses locked records.
    holdout.seen_by = ["training"]
    with pytest.raises(HoldoutLockError, match="exposure"):
        registry.consume_validation_lock("ds_holdout", claim_family="fam", consumed_by="run")
    assert holdout.validation_lock["consumed"] is False
