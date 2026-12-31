"""Bridge an already joined NTS body_join result to matched comparisons.

No file loading, interpolation, automatic alignment, or causal adjustment claim.
"""
import numpy as np

from .runner import run_matched


def run_joined(joined, *, channel_ids, reference, units, held_out, dataset_id=None,
               rivals=None):
    """Compare the same epochs with and without train-only body adjustment."""
    required = ("epochs", "sfreq", "labels", "participants", "epoch_start_s",
                "body", "body_names", "epochs_per_body_row", "is_synthetic")
    if any(key not in joined for key in required):
        raise ValueError("complete body_join output required")
    if any(np.ma.isMaskedArray(joined[k]) for k in required):
        raise ValueError("masked joined inputs require explicit handling")
    x, body = np.asarray(joined["epochs"]), np.asarray(joined["body"])
    counts = np.asarray(joined["epochs_per_body_row"])
    starts = np.asarray(joined["epoch_start_s"])
    if (x.ndim != 3 or body.ndim != 2 or len(body) != len(x)
            or counts.shape != (len(x),) or counts.dtype.kind not in "iu"
            or not np.all(counts == 1) or starts.shape != (len(x),)
            or not np.isfinite(starts).all()):
        raise ValueError("unique body row per epoch and finite clocks required")
    names = tuple(np.asarray(joined["body_names"]).tolist())
    if len(names) != body.shape[1] or not names:
        raise ValueError("named body columns required")
    synthetic = np.asarray(joined["is_synthetic"])
    if synthetic.shape != () or synthetic.dtype.kind not in "biu" or synthetic.item() not in (0, 1):
        raise ValueError("explicit synthetic/real declaration required")
    kw = dict(channel_ids=channel_ids, reference=reference, units=units,
              sfreq=float(joined["sfreq"]), held_out=held_out, dataset_id=dataset_id,
              rivals=rivals)
    args = (x, joined["labels"], joined["participants"])
    unadjusted = run_matched(*args, **kw)
    adjusted = run_matched(*args, **kw, nuisance=body, nuisance_names=names)
    return {"unadjusted": unadjusted, "body_adjusted": adjusted,
            "body_adjustment_is_causal": False, "synthetic_declared": bool(synthetic.item()),
            "scientific_pass": False}
