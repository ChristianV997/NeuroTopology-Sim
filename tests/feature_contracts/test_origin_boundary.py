"""Offline regressions for origin declarations and explicit migration."""

import json

import pytest

from shared.feature_contracts import (
    CanonicalFeatureBundle,
    CanonicalFeatureRecord,
    FeatureContractValidationError,
    bundle_from_dict,
    bundle_from_json,
    migrate_legacy_record,
    record_from_dict,
    record_to_json,
    validate_feature_bundle,
    validate_feature_record,
)


def payload(**overrides):
    return dict(feature_family="psd", feature_name="test", mathematical_definition="test feature", units="dimensionless", **overrides)


def test_missing_origin_never_defaults_to_empirical():
    direct = CanonicalFeatureRecord(**payload())
    loaded = record_from_dict(payload())
    for record in (direct, loaded):
        assert record.synthetic_empirical_origin == "unknown"
        assert record.evidence_class == "unknown"
        record.evidence_class = "empirical_feature"
        with pytest.raises(FeatureContractValidationError, match="measured origin"):
            validate_feature_record(record)
        with pytest.raises(FeatureContractValidationError):
            record_to_json(record)
    with pytest.raises(FeatureContractValidationError):
        record_from_dict(payload(evidence_class="empirical_feature"))


@pytest.mark.parametrize("origin", ["synthetic", "fixture", "unknown"])
def test_nonmeasured_cannot_claim_empirical(origin):
    with pytest.raises(FeatureContractValidationError):
        record_from_dict(payload(synthetic_empirical_origin=origin, evidence_class="empirical_feature", source_id="test", source_checksum="a" * 64))


@pytest.mark.parametrize("origin", [{"measured": True}, ["measured"]])
def test_deserialization_rejects_nonstring_origin_with_contract_error(origin):
    with pytest.raises(FeatureContractValidationError, match="Unknown origin"):
        record_from_dict(payload(synthetic_empirical_origin=origin))


@pytest.mark.parametrize("origin", [{"measured": True}, ["measured"]])
def test_direct_validation_rejects_nonstring_origin_with_contract_error(origin):
    record = CanonicalFeatureRecord(**payload(synthetic_empirical_origin=origin))
    with pytest.raises(FeatureContractValidationError, match="Invalid feature origin"):
        validate_feature_record(record)


@pytest.mark.parametrize("origin", [{"measured": True}, ["measured"]])
def test_migration_rejects_nonstring_origin_with_contract_error(origin):
    with pytest.raises(FeatureContractValidationError, match="Migration requires"):
        migrate_legacy_record(payload(), origin=origin, source_id="test", source_checksum="a" * 64)


@pytest.mark.parametrize("fields", [
    {"is_synthetic": "false"},
    {"is_synthetic": True, "synthetic_empirical_origin": "measured"},
    {"is_synthetic": False, "synthetic_empirical_origin": "synthetic"},
    {"synthetic_empirical_origin": "empirical"},
    {"source_checksum": "a" * 64, "provenance_checksum": "b" * 64},
    {"source_checksum": "z" * 64},
])
def test_conflicting_or_invalid_fields_rejected(fields):
    with pytest.raises(FeatureContractValidationError):
        record_from_dict(payload(**fields))


def test_explicit_migration_and_mixed_bundle():
    legacy = payload(evidence_class="empirical_feature")
    measured = migrate_legacy_record(legacy, origin="measured", source_id="test", source_checksum="a" * 64)
    assert measured.synthetic_empirical_origin == "measured"
    with pytest.raises(FeatureContractValidationError):
        migrate_legacy_record(payload(synthetic_empirical_origin="synthetic"), origin="measured", source_id="test", source_checksum="a" * 64)
    fixture = record_from_dict(payload(synthetic_empirical_origin="fixture"))
    with pytest.raises(FeatureContractValidationError, match="Mixed feature origins"):
        validate_feature_bundle(CanonicalFeatureBundle(bundle_id="mixed", records=[measured, fixture]))


@pytest.mark.parametrize("fields", [
    {"synthetic_empirical_origin": "synthetic"},
    {"synthetic_empirical_origin": "fixture"},
    {"is_synthetic": True},
    {"source_id": "different"},
    {"source_checksum": "b" * 64},
    {"provenance_checksum": "b" * 64},
])
def test_legacy_migration_refuses_conflicts(fields):
    with pytest.raises(FeatureContractValidationError, match="conflicts"):
        migrate_legacy_record(payload(**fields), origin="measured", source_id="test", source_checksum="a" * 64)


def test_explicit_synthetic_bundle_roundtrip():
    from shared.feature_contracts import bundle_from_json, bundle_to_json

    record = CanonicalFeatureRecord(**payload(is_synthetic=True, evidence_class="synthetic_scaffolding"))
    validate_feature_record(record)
    bundle = CanonicalFeatureBundle(bundle_id="synthetic", records=[record], is_synthetic=True)
    restored = bundle_from_json(bundle_to_json(bundle))
    assert restored.records[0].synthetic_empirical_origin == "synthetic"


@pytest.mark.parametrize("flag", ["false", "true", 0, 1, None, [], {}])
def test_bundle_deserialization_rejects_non_boolean_synthetic_flag(flag):
    synthetic_record = payload(
        is_synthetic=True,
        synthetic_empirical_origin="synthetic",
        evidence_class="synthetic_scaffolding",
    )
    with pytest.raises(FeatureContractValidationError, match="bundle is_synthetic must be a boolean"):
        bundle_from_json(
            json.dumps({"bundle_id": "malformed-flag", "is_synthetic": flag, "records": [synthetic_record]}),
            validate=False,
        )


@pytest.mark.parametrize("flag", [False, True])
def test_bundle_deserialization_preserves_json_boolean(flag):
    record = payload()
    if flag:
        record.update(
            is_synthetic=True,
            synthetic_empirical_origin="synthetic",
            evidence_class="synthetic_scaffolding",
        )
    bundle = bundle_from_json(
        json.dumps({"bundle_id": "valid-flag", "is_synthetic": flag, "records": [record]})
    )
    assert bundle.is_synthetic is flag


def test_missing_bundle_synthetic_flag_defaults_to_false():
    bundle = bundle_from_json('{"bundle_id":"legacy-bundle","records":[]}')
    assert bundle.is_synthetic is False


def test_direct_bundle_validation_rejects_non_boolean_synthetic_flag():
    bundle = CanonicalFeatureBundle(bundle_id="malformed-flag", is_synthetic="false")
    with pytest.raises(FeatureContractValidationError, match="bundle is_synthetic must be a boolean"):
        validate_feature_bundle(bundle)


def test_feature_contract_document_matches_validator():
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[2] / "docs/data/canonical_feature_contracts.md").read_text(encoding="utf-8")
    assert "`measured`, `synthetic`, `fixture`, or `unknown`" in doc
    assert "synthetic_empirical_origin: 'empirical'" not in doc
    example = doc.split("def extract_alpha_psd", 1)[1].split("```", 1)[0]
    assert '"synthetic_empirical_origin": "measured"' in example
    assert '"source_id": "example-dataset-v1"' in example
    assert "all-zero source checksum are placeholders" in doc
