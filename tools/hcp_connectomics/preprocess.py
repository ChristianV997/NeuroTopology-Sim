"""In-memory paired-release frame alignment; no imaging file access."""
import numpy as np

from tools.spd_matched_benchmark.features import _reject_masks


def prepare_paired_timeseries(left, right, *, left_fd, right_fd, left_valid, right_valid,
                              left_frame_ids, right_frame_ids, left_tr, right_tr,
                              left_binding, right_binding, fd_threshold=0.3, retained_frames=800):
    """Use the same eligible frames in both versions of one acquisition.

    Caller must verify parcel order, physical acquisition identity and Power FD
    convention. A bad frame in either release also censors its neighbours.
    """
    fields = ("acquisition", "clock", "parcel_order_digest", "unit", "reference")
    if (not isinstance(left_binding, dict) or not isinstance(right_binding, dict)
            or any(not isinstance(left_binding.get(k), str) or not left_binding[k].strip()
                   or left_binding[k] != right_binding.get(k) for k in fields)):
        raise ValueError("matching declared acquisition, clock, parcels, unit and reference required")
    for value in (left, right, left_fd, right_fd, left_valid, right_valid,
                  left_frame_ids, right_frame_ids):
        _reject_masks(value)
    a, b = np.asarray(left), np.asarray(right)
    fa, fb = np.asarray(left_fd), np.asarray(right_fd)
    va, vb = np.asarray(left_valid), np.asarray(right_valid)
    ia, ib = np.asarray(left_frame_ids), np.asarray(right_frame_ids)
    if (a.dtype.kind not in "fiu" or b.dtype.kind not in "fiu" or a.ndim != 2
            or a.shape != b.shape or a.shape[0] < 3 or a.shape[1] < 2
            or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("finite aligned parcel-by-frame arrays required")
    n = a.shape[1]
    if (fa.shape != (n,) or fb.shape != (n,) or fa.dtype.kind not in "fiu" or fb.dtype.kind not in "fiu"
            or not np.isfinite(fa).all() or not np.isfinite(fb).all() or np.any(fa < 0) or np.any(fb < 0)
            or va.shape != (n,) or vb.shape != (n,) or va.dtype.kind != "b" or vb.dtype.kind != "b"
            or ia.shape != (n,) or ib.shape != (n,) or ia.dtype.kind not in "iu"
            or ib.dtype.kind not in "iu"
            or np.any(ia < 0) or np.any(ia > np.iinfo(np.int64).max)
            or np.any(ib < 0) or np.any(ib > np.iinfo(np.int64).max)
            or not np.array_equal(ia.astype(np.int64), ib.astype(np.int64))
            or np.any(ia[1:] <= ia[:-1])):
        raise ValueError("aligned increasing frame IDs, finite FD and boolean validity required")
    if (not np.isfinite(left_tr) or not np.isfinite(right_tr) or left_tr <= 0 or left_tr != right_tr
            or not np.isfinite(fd_threshold) or fd_threshold < 0
            or type(retained_frames) is not int or retained_frames < 2):
        raise ValueError("matching positive TR and valid censor parameters required")
    bad = (fa > fd_threshold) | (fb > fd_threshold) | ~va | ~vb
    expanded = bad.copy()
    # Neighbours mean adjacent original frames, not adjacent rows after gaps.
    clock = ia.astype(np.int64)
    adjacent = clock[1:] == clock[:-1] + 1
    expanded[1:] |= bad[:-1] & adjacent
    expanded[:-1] |= bad[1:] & adjacent
    eligible = np.flatnonzero(~expanded)
    ledger = {"total_frames": n, "left_flagged": int(np.sum((fa > fd_threshold) | ~va)),
              "right_flagged": int(np.sum((fb > fd_threshold) | ~vb)),
              "union_with_padding": int(expanded.sum()), "eligible_frames": len(eligible),
              "required_frames": retained_frames}
    if len(eligible) < retained_frames:
        return {"status": "ABSTAIN_INSUFFICIENT_FRAMES", "ledger": ledger}
    chosen = eligible[:retained_frames]
    return {"status": "ALIGNED_DECLARED", "ledger": ledger, "frame_ids": ia[chosen].copy(),
            "left": a[:, chosen].copy(), "right": b[:, chosen].copy()}
