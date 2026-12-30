from __future__ import annotations
import numpy as np

# Written beside saved signed counts; an older file without it may use the opposite sign.
Q_SIGN_CONVENTION = "counter_clockwise_positive"


def wrap_phase(x: np.ndarray) -> np.ndarray:
    """Wrap phase differences into (-pi, pi]."""
    return (x + np.pi) % (2 * np.pi) - np.pi

def _loop_charge(theta: np.ndarray) -> np.ndarray:
    """Winding of every plaquette in the last two axes of a phase array.

    Each grid edge is wrapped once and its two plaquettes read it with opposite
    signs, so shared edges cancel exactly and the plaquette sum equals the winding
    around the border. Wrapping each plaquette's loop separately breaks that when
    two neighbours are exactly half a cycle apart (a core sitting on a sensor):
    ``wrap_phase`` gives -pi in both directions.
    """
    along_0 = wrap_phase(theta[..., 1:, :] - theta[..., :-1, :])
    along_1 = wrap_phase(theta[..., :, 1:] - theta[..., :, :-1])
    return (
        along_1[..., :-1, :] + along_0[..., :, 1:]
        - along_1[..., 1:, :] - along_0[..., :, :-1]
    ) / (2 * np.pi)


def plaquette_charge(theta2d: np.ndarray) -> np.ndarray:
    """Compute local winding charge on each plaquette of a 2D phase field.

    Sign convention: counter-clockwise positive, with axis 1 as the horizontal (x)
    axis and axis 0 as the vertical (y) axis increasing upward. A true charge +k
    field yields Q=+k, matching the triangle counts in validation/montage_topology.
    Before this convention the grid counts returned -k, so signed values saved by
    older runs have the opposite sign; magnitudes (Qabs, |Q|, f_dress) do not change.
    Validated against analytic ground-truth defects (integer charges -3..+3,
    half-integer nematic charges via the 2-theta convention) across resolutions
    16-2048 and multiple core offsets -- see tests/test_topology_analytic_ground_truth.py.
    """
    if theta2d.ndim != 2:
        raise ValueError("theta2d must be 2D")
    return _loop_charge(theta2d)

def compute_Q_slice(theta2d: np.ndarray) -> int:
    """Compute integer-like signed topological charge Q for one 2D slice."""
    q = plaquette_charge(theta2d)
    return int(np.rint(q.sum()))


def compute_nematic_defect_charge(director_theta2d: np.ndarray) -> float:
    """Topological charge of a nematic director field (head-tail symmetric, defined mod pi).

    Nematic defects are physically half-integer (+-1/2, +-1, +-3/2, ...) because the
    director n and -n are physically identical. Applying plaquette_charge directly to
    the raw director angle is WRONG for half-integer defects (it silently returns 0 for
    a true +-1/2 defect). The correct approach doubles the angle so the field becomes
    single-valued mod 2*pi, computes the integer winding of that, then halves the result.
    Counter-clockwise positive, like plaquette_charge.
    """
    psi = wrap_phase(2.0 * director_theta2d)
    q_psi = compute_Q_slice(psi)
    return q_psi / 2.0

def compute_Qabs_slice(theta2d: np.ndarray) -> float:
    """Compute absolute plaquette charge sum Qabs for one 2D slice."""
    q = plaquette_charge(theta2d)
    return float(np.sum(np.abs(q)))

def compute_Qz(psi3d: np.ndarray, axis: int = 2):
    """Compute Q and Qabs for each slice along a selected axis of a 3D field.

    Vectorised implementation: operates on all slices simultaneously instead
    of looping in Python, giving a substantial speed-up for large fields.
    """
    psi3d = np.asarray(psi3d)
    if psi3d.ndim != 3:
        raise ValueError("psi3d must be 3D")
    # Move the target axis to position 0 so shape is (nslices, nx, ny)
    if not np.all(np.isfinite(psi3d)):
        raise ValueError("psi3d contains non-finite values")
    sl = np.moveaxis(psi3d, axis, 0)
    theta = np.angle(sl)                         # (nslices, nx, ny)
    q = _loop_charge(theta)                     # (nslices, nx-1, ny-1)
    Qz   = np.rint(q.sum(axis=(1, 2))).astype(int)
    Qabs = np.abs(q).sum(axis=(1, 2))
    return Qz, Qabs

def compute_f_dress(Qz: np.ndarray, Qabs: np.ndarray, eps: float = 1e-9) -> float:
    """Compute excess absolute winding relative to net winding.

    This is near zero when unsigned winding equals the net charge, and grows
    when unsigned local winding dominates it. The denominator is never below
    one, so at zero net charge the value is the unsigned winding itself rather
    than a division by ~0. ``eps`` is unused and kept for callers.
    """
    net = abs(np.mean(Qz))
    return float((np.mean(Qabs) - net) / max(net, 1.0))


# ─────────────────────────────────────────────────────────────────────────────
# Cubical persistent homology (GUDHI backend, MIT license).
#
# `compute_Qz`/`plaquette_charge` above are a SINGLE-THRESHOLD summary: they sum
# winding at the field's own phase values only. Cubical persistence scans ALL
# sub-level-set thresholds of a real-valued grid at once, returning the full
# birth/death diagram per homology dimension -- H0 (amplitude basins/connected
# components), H1 (loops -- vortex/antivortex structure), and (3D fields) H2
# (voids). This is additive, not a replacement: run on `|psi|` (amplitude, e.g.
# from `validation.synthetic.cgl_defect_field`) or on a signed charge-density
# map to get a scale-resolved generalization of the current single-threshold
# `Qabs` count, and run separately on positive-/negative-charge density to
# preserve chirality information plain persistent homology otherwise discards.
#
# Requires the optional `gudhi` dependency (MIT; `pip install gudhi`) --
# guarded exactly like this repo's other optional deps (see
# `validation/montage_topology.get_channel_xy` for the MNE equivalent): a clear
# ImportError-derived message, not a silent no-op.
# ─────────────────────────────────────────────────────────────────────────────


def compute_cubical_persistence(field: np.ndarray, max_dimension: int = 2) -> dict:
    """Full sub-level cubical persistence diagrams of a real-valued 2D/3D grid.

    Returns ``{"diagrams": {dim: (n_pairs, 2) array of (birth, death)},
    "betti_numbers": [...], "metric_kind": "cubical_persistence"}``. Infinite
    death values (features that never die, e.g. the single connected component
    of a finite grid) are kept as ``np.inf`` -- callers doing finite-only
    summaries (e.g. `betti_curve`, `persistence_landscape` below) already
    filter these out.
    """
    try:
        import gudhi
    except ImportError as exc:
        raise ImportError(
            "compute_cubical_persistence requires the optional 'gudhi' dependency "
            "(pip install gudhi; MIT license)"
        ) from exc

    arr = np.asarray(field, dtype=float)
    if arr.ndim not in (2, 3):
        raise ValueError(f"field must be 2D or 3D, got shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("field contains non-finite values")

    cc = gudhi.CubicalComplex(top_dimensional_cells=arr)
    cc.persistence()

    n_dims = min(max_dimension, arr.ndim) + 1
    diagrams = {}
    for dim in range(n_dims):
        intervals = cc.persistence_intervals_in_dimension(dim)
        diagrams[dim] = np.asarray(intervals, dtype=float) if len(intervals) else np.empty((0, 2))

    return {
        "diagrams": diagrams,
        "betti_numbers": [int(b) for b in cc.betti_numbers()],
        "metric_kind": "cubical_persistence",
    }


def extract_h1_cycle_locations(field: np.ndarray, dimension: int = 1) -> list[dict]:
    """Real grid-cell locations of each persistent feature's birth/death, for a
    2D field, via GUDHI's `cofaces_of_persistence_pairs`.

    A cubical complex built from `top_dimensional_cells=field` indexes its
    top-dimensional cells in the same flat (row-major) order as `field` itself,
    so `np.unravel_index(cell_index, field.shape)` recovers the exact `(row, col)`
    grid position GUDHI attributes to that cell -- e.g. for a PLV matrix this is
    the exact `(channel_i, channel_j)` pair the birth/death cell corresponds to.
    This is NOT a full cycle representative (GUDHI's cubical-complex Python API
    does not expose the traversal of cells forming the loop, only its birth and
    death cells) -- it is the real location of where each persistent feature is
    born and where it dies in the input grid, which is what is returned here.

    Only regular (finite-death) pairs are returned; essential (infinite-death)
    pairs have no death cell and are dropped, matching `compute_cubical_persistence`'s
    own diagram convention.
    """
    try:
        import gudhi
    except ImportError as exc:
        raise ImportError(
            "extract_h1_cycle_locations requires the optional 'gudhi' dependency "
            "(pip install gudhi; MIT license)"
        ) from exc

    arr = np.asarray(field, dtype=float)
    if arr.ndim != 2:
        raise ValueError(f"field must be 2D, got shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("field contains non-finite values")

    cc = gudhi.CubicalComplex(top_dimensional_cells=arr)
    cc.persistence()
    regular_pairs, _essential_pairs = cc.cofaces_of_persistence_pairs()

    if dimension >= len(regular_pairs) or regular_pairs[dimension].shape[0] == 0:
        return []

    flat = arr.reshape(-1)
    locations = []
    for birth_idx, death_idx in regular_pairs[dimension]:
        birth_idx, death_idx = int(birth_idx), int(death_idx)
        birth_row, birth_col = np.unravel_index(birth_idx, arr.shape)
        death_row, death_col = np.unravel_index(death_idx, arr.shape)
        locations.append({
            "birth_cell": [int(birth_row), int(birth_col)],
            "death_cell": [int(death_row), int(death_col)],
            "birth": float(flat[birth_idx]),
            "death": float(flat[death_idx]),
        })
    return locations


def betti_curve(diagram: np.ndarray, grid: np.ndarray) -> np.ndarray:
    """Betti curve: count of persistence pairs alive at each value in `grid`.

    A scale-resolved generalization of a single Betti number -- how many
    topological features (of the diagram's dimension) exist at each
    filtration threshold, not just at one. Infinite-death pairs are treated as
    alive from `birth` to the end of `grid`.
    """
    grid = np.asarray(grid, dtype=float)
    diagram = np.asarray(diagram, dtype=float)
    if diagram.size == 0:
        return np.zeros_like(grid)
    b = diagram[:, 0]
    d = np.where(np.isfinite(diagram[:, 1]), diagram[:, 1], grid.max() + 1.0)
    alive = (grid[None, :] >= b[:, None]) & (grid[None, :] < d[:, None])
    return alive.sum(axis=0).astype(float)


def persistence_landscape(diagram: np.ndarray, grid: np.ndarray, n_layers: int = 5) -> np.ndarray:
    """First `n_layers` persistence landscape functions (Bubenik 2015),
    sampled on `grid`, shape ``(n_layers, grid.size)``.

    Generalizes the single hand-rolled lambda_1-only landscape in
    `dual_engine/spectral_tda.py` to the full landscape hierarchy: layer k is
    the k-th largest tent function ``max(0, min(t-birth, death-t))`` at each
    grid point, over all (finite) persistence pairs. Layer 0 (lambda_1 in the
    usual 1-indexed notation) alone reproduces that module's existing
    landscape; the additional layers are new information this project did not
    previously extract. Infinite-death pairs are excluded (a landscape is a
    finite-persistence summary).
    """
    grid = np.asarray(grid, dtype=float)
    diagram = np.asarray(diagram, dtype=float)
    if diagram.size == 0:
        return np.zeros((n_layers, grid.size))
    finite = diagram[np.isfinite(diagram).all(axis=1)]
    if finite.size == 0:
        return np.zeros((n_layers, grid.size))
    b = finite[:, 0][:, None]
    d = finite[:, 1][:, None]
    tents = np.maximum(0.0, np.minimum(grid[None, :] - b, d - grid[None, :]))  # (m, grid)
    tents_sorted = -np.sort(-tents, axis=0)  # descending per grid point
    m = tents_sorted.shape[0]
    out = np.zeros((n_layers, grid.size))
    k = min(n_layers, m)
    out[:k] = tents_sorted[:k]
    return out


def diagram_bottleneck_distance(diagram_a: np.ndarray, diagram_b: np.ndarray) -> float:
    """Bottleneck distance between two persistence diagrams (via GUDHI), the
    principled way to ask "how much did this field's topology change" between
    two states/timepoints/conditions -- the topological analogue of the PCI
    comparison already used for EEG complexity, but for spatial topology.
    """
    try:
        import gudhi
    except ImportError as exc:
        raise ImportError(
            "diagram_bottleneck_distance requires the optional 'gudhi' dependency "
            "(pip install gudhi; MIT license)"
        ) from exc
    a = np.asarray(diagram_a, dtype=float)
    b = np.asarray(diagram_b, dtype=float)
    dist = float(gudhi.bottleneck_distance(a, b))
    if not np.isfinite(dist):
        raise ValueError("bottleneck distance is non-finite")
    return dist


def compute_cubical_persistence_cripser(
    field: np.ndarray,
    max_dimension: int = 2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cubical persistence via CubicalRipser (optional faster alternative to GUDHI).

    Computes full persistence diagrams for H0, H1, H2 on a cubical complex derived
    from the input field (e.g., 2D amplitude field, 3D charge density). Requires
    the optional 'cripser' dependency (LGPL license; install via pip install cripser).

    Faster than GUDHI's CubicalComplex for 3D/4D volumes; also returns birth/death
    voxel coordinates (``cripser``'s unique feature) for spatial localization.

    Parameters
    ----------
    field : array-like, shape (...,)
        Scalar field (2D, 3D, or higher) to compute persistence on.
    max_dimension : int
        Maximum homology dimension to compute (0, 1, 2, ...).

    Returns
    -------
    diagram_h0, diagram_h1, diagram_h2 : array, shape (n_pairs, 2)
        Persistence diagrams (birth, death) for H0, H1, H2 respectively.
        Empty array if no pairs exist for that dimension.
    """
    try:
        import cripser
    except ImportError as exc:
        raise ImportError(
            "compute_cubical_persistence_cripser requires the optional 'cripser' dependency "
            "(pip install cripser; LGPL license)"
        ) from exc

    field = np.asarray(field, dtype=float)
    if not np.all(np.isfinite(field)):
        raise ValueError("field contains non-finite values")

    # The installed cripser API (checked against 0.0.35) has no `ripser()`
    # function and no ripser-style `{"dgms": [...]}` return -- `computePH`
    # returns ONE combined (n_pairs, 9) array: columns
    # [dimension, birth, death, birth_x, birth_y, birth_z, death_x, death_y, death_z].
    # Negate so that low values (minima) come first in the persistence pipeline.
    result = cripser.computePH(-field, maxdim=max_dimension)

    def _diagram_for_dim(dim: int) -> np.ndarray:
        rows = result[result[:, 0] == dim]
        if rows.shape[0] == 0:
            return np.empty((0, 2))
        return rows[:, 1:3].astype(float)

    diagram_h0 = _diagram_for_dim(0)
    diagram_h1 = _diagram_for_dim(1) if max_dimension >= 1 else np.empty((0, 2))
    diagram_h2 = _diagram_for_dim(2) if max_dimension >= 2 else np.empty((0, 2))

    return diagram_h0, diagram_h1, diagram_h2


def export_persistence_json(field: np.ndarray, max_dimension: int = 2) -> dict:
    """Compute and export persistence diagrams as JSON-serializable dict.

    Convenience wrapper around compute_cubical_persistence that converts
    numpy arrays to JSON-safe format via persistence_export module.

    Args:
        field: 2D or 3D real-valued array
        max_dimension: maximum homology dimension to compute (default 2)

    Returns: dict with "diagrams", "statistics", "betti_numbers" keys,
        all JSON-serializable.
    """
    # Import lazily because persistence_export delegates bottleneck distance
    # back to this module's canonical implementation.
    from core import persistence_export

    result = compute_cubical_persistence(field, max_dimension=max_dimension)
    return persistence_export.persistence_to_dict(
        result["diagrams"],
        result["betti_numbers"],
    )
