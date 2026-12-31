"""Bilateral cortical spin checks on caller-supplied spherical parcel centroids.

No atlas downloads, volumetric fallback or inferred hemisphere labels. A valid
index map checks bookkeeping, not anatomical validity of the supplied sphere.
"""
import numpy as np


def _inputs(x, y, coordinates, hemisphere, mask, parcel_ids):
    for v in (x, y, coordinates, hemisphere, mask):
        if np.ma.isMaskedArray(v):
            raise ValueError("masked arrays are not accepted; supply an explicit boolean mask")
    x, y, xyz, hemi, keep = map(np.asarray, (x, y, coordinates, hemisphere, mask))
    if any(v.dtype.kind not in "fiu" for v in (x, y, xyz)):
        raise ValueError("maps and coordinates must be real numeric arrays")
    ids = tuple(parcel_ids)
    n = len(ids)
    if (n < 4 or any(not isinstance(p, str) or not p.strip() for p in ids)
            or len(set(ids)) != n or x.shape != (n,) or y.shape != (n,)
            or xyz.shape != (n, 3) or hemi.shape != (n,) or keep.shape != (n,)
            or keep.dtype.kind != "b" or hemi.dtype.kind not in "iu"
            or not np.isin(hemi, [0, 1]).all()):
        raise ValueError("invalid aligned parcel, hemisphere, mask or coordinate arrays")
    if not np.isfinite(x[keep]).all() or not np.isfinite(y[keep]).all() or not np.isfinite(xyz[keep]).all():
        raise ValueError("nonfinite values on the fixed analysis support")
    if any(np.sum(keep & (hemi == h)) < 2 for h in (0, 1)):
        raise ValueError("at least two included parcels per hemisphere required")
    points = xyz[keep].astype(float)
    scale = np.max(np.abs(points))
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("invalid sphere scale")
    points = points / scale
    radii = np.linalg.norm(points, axis=1)
    if np.any(radii <= 0) or np.ptp(radii) > 0.02 * np.mean(radii):
        raise ValueError("coordinates must lie on a common sphere; do not supply MNI coordinates")
    if len(np.unique(points, axis=0)) != len(points):
        raise ValueError("included spherical parcel coordinates must be distinct")
    return x[keep], y[keep], points, hemi[keep], tuple(p for p, k in zip(ids, keep) if k)


def _unit_centered(values):
    values = np.asarray(values, dtype=float)
    scale = np.max(np.abs(values))
    if not np.isfinite(scale) or scale == 0:
        return None
    scaled = values / scale
    centered = scaled - scaled.mean()
    norm = np.linalg.norm(centered)
    if not np.isfinite(norm) or norm == 0:
        return None
    return centered / norm


def validate_spin_indices(indices, hemisphere, draws):
    """Require a hemisphere-preserving bijection for every draw."""
    idx, hemi = np.asarray(indices), np.asarray(hemisphere)
    n = len(hemi)
    if (type(draws) is not int or draws < 1 or idx.shape != (n, draws)
            or idx.dtype.kind not in "iu" or np.any(idx < 0) or np.any(idx >= n)):
        raise ValueError("invalid spin index shape or range")
    if not np.all(np.sort(idx, axis=0) == np.arange(n)[:, None]):
        raise ValueError("spin indices must be permutations on the fixed mask")
    if not np.all(hemi[idx] == hemi[:, None]):
        raise ValueError("spin crosses hemispheres")
    columns = [tuple(col) for col in idx.T]
    if len(set(columns)) != draws or any(np.array_equal(col, np.arange(n)) for col in idx.T):
        raise ValueError("duplicate or identity spins cannot be counted as distinct null draws")
    return idx


def cortical_spin_test(x, y, *, coordinates, hemisphere, mask, parcel_ids, draws=999, seed=0,
                       spin_indices=None):
    """Two-sided Pearson spin diagnostic; supplied indices refer to masked order.

    The optional neuromaps backend uses Hungarian assignment on the fixed
    bilateral sphere. Supplied indices are useful for auditing, not evidence
    that they came from valid rotations. Never substitutes a 2D null.
    """
    if type(draws) is not int or draws < 1 or type(seed) is not int or seed < 0:
        raise ValueError("positive draws and nonnegative integer seed required")
    x, y, xyz, hemi, ids = _inputs(x, y, coordinates, hemisphere, mask, parcel_ids)
    xc, yc = _unit_centered(x), _unit_centered(y)
    if xc is None or yc is None:
        return {"status": "ABSTAIN_CONSTANT_MAP", "scientific_pass": False}
    if spin_indices is None:
        from math import factorial
        if draws > factorial(int(np.sum(hemi == 0))) * factorial(int(np.sum(hemi == 1))) - 1:
            return {"status": "ABSTAIN_INSUFFICIENT_UNIQUE_SPINS", "scientific_pass": False}
        try:
            from neuromaps.nulls.spins import gen_spinsamples
        except ImportError:
            return {"status": "ABSTAIN_SPIN_BACKEND_UNAVAILABLE", "scientific_pass": False}
        spin_indices = gen_spinsamples(xyz, hemi, n_rotate=draws, check_duplicates=True,
                                       method="hungarian", seed=seed)
        origin = "neuromaps_hungarian"
    else:
        origin = "caller_supplied_unverified"
    idx = validate_spin_indices(spin_indices, hemi, draws)
    observed = float(xc @ yc)
    null = xc @ yc[idx]
    if not np.isfinite(observed) or not np.isfinite(null).all():
        return {"status": "ABSTAIN_NONFINITE_CORRELATION", "scientific_pass": False}
    p = (1 + np.count_nonzero(np.abs(null) >= abs(observed) - 1e-12)) / (draws + 1)
    return {"status": "DESCRIPTIVE_ONLY", "scientific_pass": False, "r": observed,
            "spin_p_two_sided": float(p), "draws": draws, "seed": seed,
            "index_origin": origin, "included_parcels": ids,
            "surface_provenance_verified": False}


def synthetic_ring_calibration(*, repetitions=400, parcels_per_hemi=32, seed=0):
    """Check the scorer under an exactly exchangeable bilateral ring null.

    The cyclic group is not a cortical spin model. This only checks the
    p-value bookkeeping under a known null, not calibration on brain surfaces.
    """
    if (type(repetitions) is not int or repetitions < 1 or type(parcels_per_hemi) is not int
            or parcels_per_hemi < 4 or type(seed) is not int or seed < 0):
        raise ValueError("positive repetitions, >=4 parcels per hemisphere and seed required")
    m = parcels_per_hemi
    angles = 2 * np.pi * np.arange(m) / m
    xyz = np.concatenate([np.column_stack((np.full(m, h), .8 * np.cos(angles), .8 * np.sin(angles)))
                          for h in (-.6, .6)])
    hemi = np.repeat([0, 1], m)
    ids = tuple(f"{h}-{i}" for h in (0, 1) for i in range(m))
    indices = np.column_stack([np.concatenate([np.roll(np.arange(m), k),
                                               m + np.roll(np.arange(m), k)]) for k in range(1, m)])
    rng = np.random.default_rng(seed)

    def field():
        z = rng.normal(size=(2, m))
        return (z + np.roll(z, 1, axis=1) + np.roll(z, 2, axis=1)).ravel()

    rejected = 0
    for _ in range(repetitions):
        result = cortical_spin_test(field(), field(), coordinates=xyz, hemisphere=hemi,
                                    mask=np.ones(2 * m, dtype=bool), parcel_ids=ids,
                                    draws=m - 1, seed=seed, spin_indices=indices)
        rejected += result["spin_p_two_sided"] <= .05
    return {"status": "SYNTHETIC_ONLY", "repetitions": repetitions, "seed": seed,
            "alpha": .05, "rejections": int(rejected), "rate": rejected / repetitions,
            "scientific_pass": False}
