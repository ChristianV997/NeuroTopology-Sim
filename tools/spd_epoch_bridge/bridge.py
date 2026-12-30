"""Convert aligned in-memory epochs to fixed-shrinkage SPD comparisons.

No file access, learned preprocessing, or automatic channel repair. Channel,
reference and unit declarations are caller assertions, not provenance proof.
"""

import numpy as np

from tools.pyriemann_covariance.adapter import shrink_covariances
from tools.spd_matched_benchmark import compare_loso
from tools.spd_matched_benchmark.features import _reject_masks


def _names(values, size, name):
    _reject_masks(values)
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    try:
        items = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if len(items) != size or any(type(v) is not str or not v or v != v.strip() for v in items):
        raise ValueError(f"{name} needs {size} canonical nonempty strings")
    return items


def epoch_covariances(epochs, *, channel_ids, reference, unit, shrinkage):
    """Per-epoch centered sample covariance, then fixed trace shrinkage.

    All epochs must already share the declared channel order, reference and
    unit. Shrinkage is fixed by the caller, never estimated on held-out rows.
    """
    _reject_masks(epochs)
    x = np.asarray(epochs)
    if x.dtype.kind not in "fiu" or x.ndim != 3 or x.shape[0] < 1 or x.shape[1] < 2 or x.shape[2] < 2:
        raise ValueError("epochs must be real numeric (trial, channel, time), with >=2 channels and samples")
    channels = _names(channel_ids, x.shape[1], "channel_ids")
    if len(set(channels)) != len(channels):
        raise ValueError("channel_ids must be unique")
    for value, name in ((reference, "reference"), (unit, "unit")):
        if type(value) is not str or not value or value != value.strip():
            raise ValueError(f"{name} must be an explicit canonical string")
    x = x.astype(np.float64, copy=False)
    if not np.isfinite(x).all() or np.any(np.all(x == x[..., :1], axis=(1, 2))):
        raise ValueError("epochs must be finite and have nonzero temporal variance")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        # Remove a per-channel anchor before averaging. Computing the mean
        # directly on a large DC offset can round away the fractional mean
        # of the signal and inject spurious covariance into the centered data.
        exponent = np.frexp(np.max(np.abs(x), axis=(1, 2)))[1]
        scaled = np.ldexp(x, -exponent[:, None, None])
        relative = scaled - scaled[..., :1]
        centered = relative - relative.mean(axis=-1, keepdims=True)
        cov = centered @ centered.swapaxes(1, 2) / (x.shape[-1] - 1)
        try:
            cov = np.ldexp(cov, 2 * exponent[:, None, None])
        except FloatingPointError as exc:
            raise ValueError("epoch covariance outside float64 range") from exc
    return shrink_covariances(cov, shrinkage)


def compare_epoch_loso(epochs, labels, participants, *, channel_ids, reference, unit,
                       shrinkage, edges):
    """Run the existing descriptive LOSO benchmark on aligned epoch arrays.

    This does not verify subject/site independence, artifact removal, or
    clinical validity. The caller must predeclare edges and shrinkage.
    """
    _reject_masks(channel_ids)
    if isinstance(channel_ids, (str, bytes)):
        raise ValueError("channel_ids must be a sequence")
    try:
        channel_ids = tuple(channel_ids)
    except TypeError as exc:
        raise ValueError("channel_ids must be a sequence") from exc
    cov = epoch_covariances(epochs, channel_ids=channel_ids, reference=reference,
                            unit=unit, shrinkage=shrinkage)
    channels = _names(channel_ids, cov.shape[1], "channel_ids")
    report = compare_loso(cov, labels, participants, edges=edges)
    return {"schema": "NTS.SPDEpochBridge.v1", "status": report["status"],
            "standing": "HOLD / CONDITIONAL", "scientific_pass": False,
            "asankhata_firewall_intact": True, "mode": "DIAGNOSTIC_FLOAT_ONLY",
            "input_declarations": {"channel_ids": list(channels), "reference": reference,
                                   "unit": unit, "shrinkage": float(shrinkage),
                                   "covariance": "per_epoch_centered_scm_trace_shrinkage",
                                   "provenance_verified": False},
            "comparison": report}
