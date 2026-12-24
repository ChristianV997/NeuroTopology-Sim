"""Offline sample-mask audit for aligned ZUNA-style reconstructions.

The caller supplies the true measurement mask and the mask actually provided
to the reconstructor. These are declarations, not authenticated model logs.
No model, interpolation, resampling or geometry inference is performed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .reconstruction import ReconstructionProvenance, _channels, _text
from .zuna_mask_plan import SFREQ_HZ, plan_zuna_mask


@dataclass(frozen=True)
class SampleErrors:
    """Pooled over measured target cells; undefined metrics are None."""

    count: int
    rmse: float | None
    mae: float | None


@dataclass(frozen=True)
class SampleReconstructionAudit:
    provenance: ReconstructionProvenance
    channel_ids: tuple[str, ...]
    reference: str
    units: str
    sfreq_hz: int
    plan_sha256: str
    requested_measured: SampleErrors
    collateral_measured: SampleErrors
    unmeasured_targets: int
    model_input_samples: int
    scientific_pass: bool = False


def _signal(value, shape, name):
    raw = np.asarray(value)
    if raw.shape != shape or raw.dtype.kind not in "fiu":
        raise ValueError(f"{name} must be a real numeric channel-by-sample array")
    try:
        with np.errstate(over="raise", invalid="raise"):
            converted = raw.astype(np.float64, copy=False)
            # NumPy's mixed int/float comparisons can themselves round integers.
            # Compare as Python scalars only outside float64's exact integer range.
            if raw.dtype.kind in "iu" and raw.dtype.itemsize >= 8:
                suspect = raw > 2**53
                if raw.dtype.kind == "i":
                    suspect |= raw < -(2**53)
                if any(int(v) != float(v) for v in raw[suspect].flat):
                    raise ValueError(f"{name} contains lossy integer-to-float64 values")
            if raw.dtype.kind == "f" and raw.dtype.itemsize > 8:
                finite = np.isfinite(raw)
                if np.any(converted[finite].astype(raw.dtype) != raw[finite]):
                    raise ValueError(f"{name} contains lossy float64 values")
            return converted
    except (FloatingPointError, OverflowError) as exc:
        raise ValueError(f"{name} exceeds float64 range") from exc


def _errors(x, y, mask):
    count = int(mask.sum())
    if not count:
        return SampleErrors(0, None, None)
    delta = y[mask] - x[mask]
    scale = float(np.max(np.abs(delta)))
    if scale == 0:
        return SampleErrors(count, 0., 0.)
    scaled = np.abs(delta) / scale
    return SampleErrors(count, float(scale * np.sqrt(np.mean(scaled ** 2))),
                        float(scale * np.mean(scaled)))


def audit_zuna_sample_reconstruction(
    measured, reconstructed, *, observed_mask, requested_mask, model_input_mask,
    measured_channel_ids: Sequence[str], reconstruction_channel_ids: Sequence[str],
    sfreq_hz: int, reference: str, units: str, provenance: ReconstructionProvenance,
) -> SampleReconstructionAudit:
    """Score measured requested/collateral targets separately on the planned grid.

    All observed references and all expanded predictions must be finite. Other
    cells are ignored and may be NaN. The declared model input must equal the
    observed samples outside the expanded mask; no scored target may be input.
    Unmeasured targets are counted, never compared with a purported reference.
    """
    for value in (measured, reconstructed, observed_mask, requested_mask, model_input_mask):
        if np.ma.isMaskedArray(value):
            raise ValueError("masked arrays are not supported; provide explicit masks and values")
    measured, reconstructed = np.asarray(measured), np.asarray(reconstructed)
    # Conservative: possibly overlapping views are not independent evidence.
    # This detects obvious aliasing only, not copies or training leakage.
    if np.may_share_memory(measured, reconstructed):
        raise ValueError("measured and reconstructed signals must not share memory")
    plan = plan_zuna_mask(observed_mask, requested_mask, sfreq_hz=sfreq_hz)
    observed = np.asarray(observed_mask)
    model_input = np.asarray(model_input_mask)
    if model_input.dtype != np.bool_ or model_input.shape != observed.shape:
        raise ValueError("model input mask must be boolean and match the planned grid")
    if not np.array_equal(model_input, observed & ~plan.expanded_mask):
        raise ValueError("model input mask must match the plan without target leakage")
    x = _signal(measured, observed.shape, "measured")
    y = _signal(reconstructed, observed.shape, "reconstructed")
    if not np.isfinite(x[observed]).all() or not np.isfinite(y[plan.expanded_mask]).all():
        raise ValueError("measured observations and target predictions must be finite")
    channels = _channels(measured_channel_ids, observed.shape[0])
    if _channels(reconstruction_channel_ids, observed.shape[0]) != channels:
        raise ValueError("reconstruction channel order differs from measured")
    _text(reference, "reference")
    _text(units, "units")
    if not isinstance(provenance, ReconstructionProvenance):
        raise ValueError("explicit reconstruction provenance required")
    _text(provenance.measurement_id, "measurement ID")
    _text(provenance.reconstruction_id, "reconstruction ID")
    if provenance.measurement_id == provenance.reconstruction_id:
        raise ValueError("measurement and reconstruction IDs must differ")
    if provenance.source not in ("synthetic", "model_output"):
        raise ValueError("source must be synthetic or model_output")
    if provenance.seed is not None and (type(provenance.seed) is not int or provenance.seed < 0):
        raise ValueError("seed must be a nonnegative integer or None")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            requested = _errors(x, y, plan.reference_requested)
            collateral = _errors(x, y, plan.reference_collateral)
    except (FloatingPointError, OverflowError) as exc:
        raise ValueError("signal scale exceeds numerical audit range") from exc
    return SampleReconstructionAudit(
        provenance, channels, reference, units, SFREQ_HZ, plan.sha256,
        requested, collateral, int(plan.unmeasured_targets.sum()), int(model_input.sum()),
    )
