"""Validation rules and guardrail enforcement for canonical feature contracts.

Enforces schema correctness, finite numerical values, physical units, dimension axes,
channel uniqueness, condition-label validity, mathematical guardrails, migration warnings,
and synthetic-empirical boundary separation.
"""
from __future__ import annotations

import math
from typing import Any, Sequence
import warnings

from .models import (
    CanonicalFeatureRecord,
    CanonicalFeatureBundle,
    CoordinateStatus,
    EvidenceClass,
    FeatureOrigin,
    FeatureFamily,
)


class FeatureContractValidationError(ValueError):
    """Raised when a feature record violates schema, units, axes, or guardrail rules."""


VALID_UNITS: frozenset[str] = frozenset({
    "uV^2/Hz",
    "V^2/Hz",
    "uV",
    "V",
    "dimensionless",
    "rad",
    "rad/s",
    "Hz",
    "1/s",
    "ms",
    "s",
    "bpm",
    "fraction",
    "arbitrary_units",
    "a.u.",
    "counts",
    "integer",
    "index",
    "ratio",
    "z-score",
    "dB",
    "log_uV2_Hz",
    "normalized",
    "bits",
    "nats",
})


def validate_provenance_fields(
    source_checksum: Any, provenance_checksum: Any, *, source_id: Any = "", bundle: bool = False,
) -> None:
    """Check declarations before aliases can hide malformed or conflicting values."""
    prefix = "bundle " if bundle else ""
    if not isinstance(source_id, str):
        raise FeatureContractValidationError(f"{prefix}source_id must be a string.")
    for checksum in (source_checksum, provenance_checksum):
        if not isinstance(checksum, str) or (
            checksum and (len(checksum) != 64 or any(c not in "0123456789abcdefABCDEF" for c in checksum))
        ):
            raise FeatureContractValidationError(f"{prefix}source checksum must be a SHA-256 hex digest or empty.")
    if source_checksum and provenance_checksum and source_checksum != provenance_checksum:
        raise FeatureContractValidationError(f"Conflicting {prefix}source and provenance checksums.")


def validate_record_origin(record: CanonicalFeatureRecord) -> None:
    if not isinstance(record.schema_version, str) or record.schema_version not in (
        "FeatureRecord.v1", "CanonicalFeatureRecord.v1",
        "NeuroTopologySim.CanonicalFeatureRecord.v1", "FeatureRecord.v0_beta",
    ):
        raise FeatureContractValidationError("Unsupported record schema_version at origin boundary.")
    origin = record.synthetic_empirical_origin
    if not isinstance(origin, str) or origin not in {item.value for item in FeatureOrigin}:
        raise FeatureContractValidationError("Invalid feature origin; use explicit legacy migration.")
    if not isinstance(record.is_synthetic, bool) or record.is_synthetic != (origin == FeatureOrigin.SYNTHETIC.value):
        raise FeatureContractValidationError("Conflicting origin and is_synthetic declarations.")
    validate_provenance_fields(record.source_checksum, record.provenance_checksum, source_id=record.source_id)
    if record.evidence_class == EvidenceClass.EMPIRICAL_FEATURE.value:
        source = record.source_id.strip().lower()
        checksum = record.source_checksum or record.provenance_checksum
        placeholders = {"", "unknown", "unspecified", "none", "null", "n/a", "latest", "unversioned"}
        if origin != FeatureOrigin.MEASURED.value or source in placeholders or not checksum or checksum == "0" * 64:
            raise FeatureContractValidationError("Empirical feature requires measured origin, source_id and source checksum.")


def validate_bundle_origin(bundle: CanonicalFeatureBundle) -> None:
    if not isinstance(bundle.schema_version, str) or bundle.schema_version not in (
        "FeatureBundle.v1", "CanonicalFeatureBundle.v1", "NeuroTopologySim.CanonicalFeatureBundle.v1",
    ):
        raise FeatureContractValidationError("Unsupported bundle schema_version at origin boundary.")
    if not isinstance(bundle.is_synthetic, bool):
        raise FeatureContractValidationError("bundle is_synthetic must be a boolean.")
    validate_provenance_fields(bundle.source_checksum, bundle.provenance_checksum, bundle=True)
    for record in bundle.records:
        validate_record_origin(record)
    if len({record.synthetic_empirical_origin for record in bundle.records}) > 1:
        raise FeatureContractValidationError("Mixed feature origins cannot be bundled.")
    for idx, record in enumerate(bundle.records):
        if bundle.is_synthetic != record.is_synthetic:
            raise FeatureContractValidationError(
                f"Record [{idx}] is_synthetic ({record.is_synthetic}) does not match bundle is_synthetic ({bundle.is_synthetic})."
            )


def _check_finite_values(val: Any, path: str = "values") -> None:
    """Recursively validates that all numerical values are finite."""
    if isinstance(val, float):
        if not math.isfinite(val):
            raise FeatureContractValidationError(
                f"Non-finite value detected at {path}: {val}. Values must be strictly finite (no NaN or Infinity)."
            )
    elif isinstance(val, (list, tuple)):
        for idx, item in enumerate(val):
            _check_finite_values(item, path=f"{path}[{idx}]")
    elif isinstance(val, dict):
        for k, v in val.items():
            _check_finite_values(v, path=f"{path}.{k}")


def _infer_shape(val: Any) -> list[int]:
    """Infers multi-dimensional shape from nested lists."""
    if val is None:
        return []
    if not isinstance(val, (list, tuple)):
        return []
    shape = [len(val)]
    curr = val
    while curr and isinstance(curr[0], (list, tuple)):
        shape.append(len(curr[0]))
        curr = curr[0]
    return shape


def validate_feature_record(record: CanonicalFeatureRecord) -> None:
    """Performs rigorous schema, unit, axis, finite-value, and guardrail validation."""
    # 1. Schema version and migration warnings
    valid_versions = (
        "FeatureRecord.v1",
        "CanonicalFeatureRecord.v1",
        "NeuroTopologySim.CanonicalFeatureRecord.v1",
        "FeatureRecord.v0_beta",
    )
    if not record.schema_version:
        warnings.warn(
            "Missing schema_version; defaulting to 'FeatureRecord.v1'. Consider upgrading schema.",
            UserWarning,
            stacklevel=2,
        )
    elif record.schema_version not in valid_versions:
        raise FeatureContractValidationError(
            f"Unsupported schema_version: '{record.schema_version}'. Expected one of {valid_versions}."
        )
    elif record.schema_version == "FeatureRecord.v0_beta":
        warnings.warn(
            f"Non-standard schema_version '{record.schema_version}'. Recommended canonical version is 'FeatureRecord.v1'.",
            UserWarning,
            stacklevel=2,
        )

    # 2. Feature Family
    valid_families = {f.value for f in FeatureFamily}
    if record.feature_family not in valid_families:
        raise FeatureContractValidationError(
            f"Unrecognized feature_family: '{record.feature_family}'. Allowed families: {sorted(valid_families)}"
        )

    # 3. Feature Name and Mathematical Definition
    if not record.feature_name or not isinstance(record.feature_name, str) or not record.feature_name.strip():
        raise FeatureContractValidationError("feature_name must be a non-empty string.")

    if not record.mathematical_definition or not isinstance(record.mathematical_definition, str) or not record.mathematical_definition.strip():
        raise FeatureContractValidationError("mathematical_definition must be a non-empty string.")

    # 4. Units
    if not record.units or not isinstance(record.units, str) or not record.units.strip():
        raise FeatureContractValidationError("units must be a non-empty string.")

    norm_units = record.units.strip()
    if norm_units not in VALID_UNITS:
        raise FeatureContractValidationError(
            f"Invalid units '{norm_units}'. Must be one of registered units: {sorted(VALID_UNITS)}"
        )

    # 5. Missing metadata null rule: Never 0 or 0.0 when missing
    if record.sampling_rate_hz is not None and record.sampling_rate_hz <= 0:
        raise FeatureContractValidationError(
            f"sampling_rate_hz must be strictly positive or null, got: {record.sampling_rate_hz}."
        )

    band = record.frequency_axis or record.frequency_band
    if band is not None:
        if not isinstance(band, dict):
            raise FeatureContractValidationError("frequency_axis/frequency_band must be a dictionary or null.")
        low = band.get("low_hz")
        high = band.get("high_hz")
        if low is None or high is None or low < 0 or high <= low:
            raise FeatureContractValidationError(
                f"frequency_axis must have low_hz >= 0 and high_hz > low_hz, got: {band}."
            )

    win = record.time_axis or record.time_window
    if win is not None:
        if not isinstance(win, dict):
            raise FeatureContractValidationError("time_axis/time_window must be a dictionary or null.")
        start = win.get("start_s")
        dur = win.get("duration_s")
        if start is None or dur is None or dur <= 0:
            raise FeatureContractValidationError(
                f"time_axis must specify duration_s > 0, got: {win}."
            )

    # 6. Condition label preservation and validation
    if record.condition_label is not None:
        if not isinstance(record.condition_label, str) or not record.condition_label.strip():
            raise FeatureContractValidationError(
                "condition_label cannot be empty or purely whitespace when provided."
            )

    # 7. Channel / Node Identity Uniqueness
    if record.channel_node_identity:
        seen = set()
        duplicates = []
        for ch in record.channel_node_identity:
            if ch in seen:
                duplicates.append(ch)
            seen.add(ch)
        if duplicates:
            raise FeatureContractValidationError(
                f"Duplicate channel/node identities detected: {duplicates}."
            )

    # 8. Coordinate Status and Montage Coordinates
    valid_coords = {c.value for c in CoordinateStatus}
    if record.coordinate_status not in valid_coords:
        raise FeatureContractValidationError(
            f"Invalid coordinate_status '{record.coordinate_status}'. Allowed: {sorted(valid_coords)}"
        )

    if record.montage_coordinates is not None:
        if record.coordinate_status == CoordinateStatus.MISSING.value:
            raise FeatureContractValidationError(
                "montage_coordinates provided but coordinate_status is marked 'missing'."
            )
        if not isinstance(record.montage_coordinates, (list, tuple)):
            raise FeatureContractValidationError("montage_coordinates must be a list of 3D coordinates.")
        if record.channel_node_identity and len(record.montage_coordinates) != len(record.channel_node_identity):
            raise FeatureContractValidationError(
                f"montage_coordinates length ({len(record.montage_coordinates)}) does not match "
                f"channel_node_identity length ({len(record.channel_node_identity)})."
            )

    # 9. Axes and Shape Validation
    if record.values is not None:
        _check_finite_values(record.values)
        inferred = _infer_shape(record.values)
        if record.shape and record.shape != inferred:
            raise FeatureContractValidationError(
                f"Declared shape {record.shape} does not match inferred shape {inferred}."
            )
        if record.axes and len(record.axes) != len(inferred):
            raise FeatureContractValidationError(
                f"Length of axes ({len(record.axes)}) does not match dimensionality ({len(inferred)})."
            )
    else:
        if record.shape or record.axes:
            raise FeatureContractValidationError(
                "shape and axes must be empty when values is null."
            )

    # 10. Synthetic-Data and Evidence-Class Separation
    valid_evidence = {e.value for e in EvidenceClass}
    if not isinstance(record.evidence_class, str) or record.evidence_class not in valid_evidence:
        raise FeatureContractValidationError(
            f"Invalid evidence_class '{record.evidence_class}'. Allowed: {sorted(valid_evidence)}"
        )

    validate_record_origin(record)

    # 11. Specific Scientific Guardrails
    # A. Graph beta-1 is NOT spatial charge
    if record.feature_family == FeatureFamily.GRAPH_BETA_1.value:
        banned_terms = ["spatial_charge", "vortex_charge", "spatial_winding", "sensor_vortex"]
        desc = (record.feature_name + " " + record.mathematical_definition).lower()
        if any(term in desc for term in banned_terms):
            raise FeatureContractValidationError(
                f"Graph beta-1 features cannot claim spatial phase charge: found banned terms in '{desc}'."
            )

    # B. Spatial phase charge requires valid coordinates and is NOT graph beta-1
    if record.feature_family == FeatureFamily.SPATIAL_PHASE_CHARGE.value:
        if record.coordinate_status == CoordinateStatus.MISSING.value or record.montage_coordinates is None:
            raise FeatureContractValidationError(
                "spatial_phase_charge family requires valid montage coordinates (coordinate_status cannot be 'missing')."
            )
        banned_terms = ["betti_1", "graph_persistence", "vietoris_rips", "clique_complex"]
        desc = (record.feature_name + " " + record.mathematical_definition).lower()
        if any(term in desc for term in banned_terms):
            raise FeatureContractValidationError(
                f"Spatial phase charge cannot claim graph persistent homology cycles: found banned terms in '{desc}'."
            )

    # C. Triadic FC is NOT causality
    if record.feature_family == FeatureFamily.TRIADIC_FC.value:
        banned_terms = ["granger_causality", "causal_driver", "directed_causality", "causal_influence"]
        desc = (record.feature_name + " " + record.mathematical_definition).lower()
        if any(term in desc for term in banned_terms):
            raise FeatureContractValidationError(
                f"Triadic FC reflects higher-order statistical dependence and cannot claim causality: found '{desc}'."
            )

    # D. Trispectral modulation / higher order spectra is NOT topology
    trispectral_families = {
        FeatureFamily.HIGHER_ORDER_SPECTRA.value,
        FeatureFamily.BISPECTRUM.value,
        FeatureFamily.TRISPECTRUM_MODULOGRAM.value,
        FeatureFamily.TRISPECTRUM.value,
        FeatureFamily.MODULOGRAM.value,
    }
    if record.feature_family in trispectral_families:
        banned_terms = ["homology_group", "betti_number", "euler_characteristic", "topological_invariant"]
        desc = (record.feature_name + " " + record.mathematical_definition).lower()
        if any(term in desc for term in banned_terms):
            raise FeatureContractValidationError(
                f"Trispectral modulation reflects phase-amplitude coupling and cannot claim topology: found '{desc}'."
            )

    # E. Respiration is NOT automatically arousal / consciousness
    if record.feature_family == FeatureFamily.RESPIRATION.value:
        banned_terms = ["consciousness_level", "depth_of_anesthesia", "arousal_level", "conscious_state"]
        desc = (record.feature_name + " " + record.mathematical_definition).lower()
        if any(term in desc for term in banned_terms):
            raise FeatureContractValidationError(
                f"Respiration cannot claim direct cognitive arousal or consciousness state: found '{desc}'."
            )

    # F. Behavioral constructs / discernment are NOT inferred from EEG alone
    banned_mental = [
        "discernment_score",
        "enlightenment_index",
        "spiritual_level",
        "mindfulness_level",
        "behavioral_construct",
    ]
    desc = (record.feature_name + " " + record.mathematical_definition).lower()
    if any(term in desc for term in banned_mental):
        raise FeatureContractValidationError(
            f"Behavioral constructs and mental discernment cannot be inferred from EEG alone: found '{desc}'."
        )


def validate_feature_bundle(bundle: CanonicalFeatureBundle) -> None:
    """Validates an entire feature bundle and checks internal consistency."""
    validate_bundle_origin(bundle)

    valid_bundle_versions = (
        "FeatureBundle.v1",
        "CanonicalFeatureBundle.v1",
        "NeuroTopologySim.CanonicalFeatureBundle.v1",
    )
    if not bundle.schema_version:
        warnings.warn(
            "Missing bundle schema_version; defaulting to 'FeatureBundle.v1'.",
            UserWarning,
            stacklevel=2,
        )
    elif bundle.schema_version not in valid_bundle_versions:
        raise FeatureContractValidationError(
            f"Unsupported bundle schema_version: '{bundle.schema_version}'."
        )

    if not bundle.bundle_id:
        raise FeatureContractValidationError("bundle_id must be a non-empty string.")

    for idx, rec in enumerate(bundle.records):
        try:
            validate_feature_record(rec)
        except FeatureContractValidationError as exc:
            raise FeatureContractValidationError(
                f"Validation error in record [{idx}] '{rec.feature_name}': {exc}"
            ) from exc

        # Consistency with bundle subject/session
        if bundle.subject and rec.subject and bundle.subject != rec.subject:
            raise FeatureContractValidationError(
                f"Record [{idx}] subject '{rec.subject}' does not match bundle subject '{bundle.subject}'."
            )


def check_feature_compatibility(
    record_a: CanonicalFeatureRecord,
    record_b: CanonicalFeatureRecord,
) -> tuple[bool, list[str]]:
    """Evaluate broad cross-family comparability, not time-aligned fusion.

    Checks:
    - Subject/session alignment when declared
    - Condition-label alignment
    - Synthetic status alignment
    - Channel set compatibility
    This does not establish run or time alignment. Use
    check_feature_alignment for strict window-level fusion.
    """
    incompatibilities: list[str] = []

    # 1. Subject alignment
    if record_a.subject and record_b.subject and record_a.subject != record_b.subject:
        incompatibilities.append(
            f"Mismatched subjects: '{record_a.subject}' vs '{record_b.subject}'."
        )

    # 2. Session alignment
    if record_a.session and record_b.session and record_a.session != record_b.session:
        incompatibilities.append(
            f"Mismatched sessions: '{record_a.session}' vs '{record_b.session}'."
        )

    # 3. Condition label alignment
    if record_a.condition_label and record_b.condition_label and record_a.condition_label != record_b.condition_label:
        incompatibilities.append(
            f"Mismatched condition labels: '{record_a.condition_label}' vs '{record_b.condition_label}'."
        )

    # 4. Synthetic status alignment
    if record_a.synthetic_empirical_origin != record_b.synthetic_empirical_origin:
        incompatibilities.append("Cannot combine features with different input origins.")
    if record_a.is_synthetic != record_b.is_synthetic:
        incompatibilities.append(
            f"Cannot combine synthetic feature ({record_a.is_synthetic}) with empirical feature ({record_b.is_synthetic})."
        )

    # 5. Channel alignment (if both have channel sets)
    if record_a.channel_node_identity and record_b.channel_node_identity:
        common = set(record_a.channel_node_identity).intersection(set(record_b.channel_node_identity))
        phys_families = (FeatureFamily.RESPIRATION.value, FeatureFamily.ECG_HRV.value)
        if not common and record_a.feature_family not in phys_families and record_b.feature_family not in phys_families:
            incompatibilities.append(
                "Zero overlapping channels between electrophysiology feature records."
            )

    return (len(incompatibilities) == 0, incompatibilities)


def check_feature_alignment(
    record_a: CanonicalFeatureRecord,
    record_b: CanonicalFeatureRecord,
    *,
    clock_a: str,
    clock_b: str,
) -> tuple[bool, list[str]]:
    """Require identical declared recording identity, clock and time interval.

    Clock IDs must be recording-scoped and supplied by the caller from verified
    synchronization provenance. Matching declarations do not authenticate data.
    Sampling rates may differ; both windows are in seconds on the same clock.
    """
    _, errors = check_feature_compatibility(record_a, record_b)
    for record in (record_a, record_b):
        rate = record.sampling_rate_hz
        if type(rate) not in (int, float) or not 0 < rate <= 1e9 or not math.isfinite(rate):
            errors.append("Finite positive sampling rate required for aligned fusion.")
            continue
        try:
            validate_feature_record(record)
            if record.synthetic_empirical_origin == FeatureOrigin.UNKNOWN.value:
                errors.append("Explicit input origin required for aligned fusion.")
            if record.evidence_class not in {e.value for e in EvidenceClass} or record.evidence_class == EvidenceClass.UNKNOWN.value:
                errors.append("Explicit valid evidence class required for aligned fusion.")
            if record.synthetic_empirical_origin == FeatureOrigin.MEASURED.value:
                checksum = record.source_checksum or record.provenance_checksum
                if not record.source_id.strip() or not checksum or checksum == "0" * 64:
                    errors.append("Measured alignment requires source identity and checksum.")
        except (FeatureContractValidationError, TypeError, OverflowError) as exc:
            errors.append(f"Invalid origin for aligned fusion: {exc}")
    if (record_a.source_id != record_b.source_id or
            (record_a.source_checksum or record_a.provenance_checksum) !=
            (record_b.source_checksum or record_b.provenance_checksum)):
        errors.append("Cross-source fusion requires a separate verified synchronization contract.")
    for field in ("subject", "session", "run"):
        a, b = getattr(record_a, field), getattr(record_b, field)
        if (not isinstance(a, str) or not a.strip() or a != a.strip()
                or not isinstance(b, str) or not b.strip() or b != b.strip() or a != b):
            errors.append(f"Missing or mismatched {field} for aligned fusion.")
    if (not isinstance(clock_a, str) or not clock_a.strip() or clock_a != clock_a.strip()
            or not isinstance(clock_b, str) or not clock_b.strip() or clock_b != clock_b.strip()
            or clock_a != clock_b):
        errors.append("Matching explicit clock identifiers required for aligned fusion.")

    def interval(record):
        axis, window = record.time_axis, record.time_window
        if axis is not None and window is not None and axis != window:
            return None
        value = axis if axis is not None else window
        if not isinstance(value, dict):
            return None
        start, duration = value.get("start_s"), value.get("duration_s")
        if type(start) not in (int, float) or type(duration) not in (int, float):
            return None
        try:
            if not math.isfinite(start) or not math.isfinite(duration) or duration <= 0:
                return None
        except OverflowError:
            return None
        return start, duration

    a, b = interval(record_a), interval(record_b)
    if a is None or b is None or a != b:
        errors.append("Matching finite time windows required for aligned fusion.")
    return not errors, errors
