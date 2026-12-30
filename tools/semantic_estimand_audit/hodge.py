"""Orientation-covariance checks for supplied simplicial incidence matrices.

The Euler rank identity is not an orientation test. These checks compare the
actual operators under a declared edge relabeling; they do not validate the
physical meaning or completeness of the supplied complex.
"""
import numpy as np


def _incidence(value, name):
    if np.ma.isMaskedArray(value):
        raise ValueError(f"{name}: masked incidence unsupported")
    a = np.asarray(value)
    if a.ndim != 2 or a.dtype.kind not in "fiu" or not np.isin(a, (-1, 0, 1)).all():
        raise ValueError(f"{name}: signed incidence entries required")
    return a.astype(float)


def audit_edge_reorientation(d0, d1, new_d0, new_d1, *, order, signs):
    """Check D0'=S D0 and D1'=D1 S^-1 for a signed edge permutation S.

    `order[i]` is the old edge index at new position i; `signs[i]` is
    its orientation in that position. Vertices and faces stay in their old
    order/orientation. Integer incidence identities are evaluated exactly
    within binary64's exact integer range for the bounded dimensions here.
    """
    result = {"status": "ABSTAIN", "scientific_pass": False,
              "scope": "declared_edge_reorientation_only"}
    try:
        a, b = _incidence(d0, "d0"), _incidence(d1, "d1")
        ap, bp = _incidence(new_d0, "new_d0"), _incidence(new_d1, "new_d1")
        edges = a.shape[0]
        if not edges or not a.shape[1] or b.shape[1] != edges or ap.shape != a.shape or bp.shape != b.shape:
            raise ValueError("incompatible incidence dimensions")
        if edges > 1_000_000:
            raise ValueError("edge count exceeds diagnostic exact-sum bound")
        order, signs = tuple(order), tuple(signs)
        if (len(order) != edges or any(type(i) is not int for i in order)
                or set(order) != set(range(edges)) or len(signs) != edges
                or any(type(s) is not int or s not in (-1, 1) for s in signs)):
            raise ValueError("a signed permutation of all edges is required")
        s = np.asarray(signs, dtype=float)
        checks = {"original_chain": bool(np.all(b @ a == 0)),
                  "new_chain": bool(np.all(bp @ ap == 0)),
                  "vertex_edge_covariance": bool(np.array_equal(ap, a[list(order)] * s[:, None])),
                  "edge_face_covariance": bool(np.array_equal(bp, b[:, list(order)] * s[None, :]))}
        result.update(status="MATCH" if all(checks.values()) else "MISMATCH", checks=checks)
    except (ValueError, TypeError, OverflowError) as exc:
        result["reason"] = str(exc)
    return result
