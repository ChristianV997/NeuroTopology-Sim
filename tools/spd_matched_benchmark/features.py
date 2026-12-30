"""NumPy covariance features fitted without labels or test-set statistics.

Inputs are nonempty batches of real SPD matrices, shape (n, channels, channels).
All vectorizations use the upper triangle, scaling off-diagonal entries by
sqrt(2) so Euclidean vector norm equals matrix Frobenius norm.

For ``sheaf``, each edge is a pair of channel-index groups with nonempty
intersection. Node sections are log marginal covariances. The edge feature is
the difference of the two node log sections restricted to their intersection.
This tests consistency of these particular sections; it is not a full sheaf
construction. Groups and edges are fixed by the caller, not learned.
"""

from dataclasses import dataclass
from numbers import Integral

import numpy as np


_KINDS = ("euclidean", "log_euclidean", "airm", "sheaf")


def _reject_masks(value):
    if np.ma.isMaskedArray(value):
        raise ValueError("masked covariance input is not supported")
    if isinstance(value, (list, tuple)):
        for item in value:
            _reject_masks(item)


def _covariances(value, channels=None):
    _reject_masks(value)
    x = np.asarray(value)
    if x.dtype.kind not in "fiu" or x.ndim != 3 or x.shape[0] == 0:
        raise ValueError("expected a nonempty real numeric (n, c, c) batch")
    if x.shape[1] == 0 or x.shape[1] != x.shape[2]:
        raise ValueError("covariances must be nonempty square matrices")
    if channels is not None and x.shape[1] != channels:
        raise ValueError("channel count differs from training")
    x = x.astype(np.float64, copy=False)
    if not np.isfinite(x).all():
        raise ValueError("covariances must be finite")
    xt = x.swapaxes(-1, -2)
    scale = np.max(np.abs(x), axis=(-2, -1))
    if np.any(np.max(np.abs(x - xt), axis=(-2, -1)) > 1e-10 * scale):
        raise ValueError("covariances must be symmetric")
    x = _sym(x)
    if np.any(np.linalg.eigvalsh(x) <= 0):
        raise ValueError("covariances must be strictly positive definite")
    return x


def _sym(x):
    return x * 0.5 + x.swapaxes(-1, -2) * 0.5


def _spectral(x, function, positive=False):
    values, vectors = np.linalg.eigh(_sym(x))
    if positive and np.any(values <= 0):
        raise ValueError("non-positive eigenvalue in SPD matrix operation")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        mapped = function(values)
        result = (vectors * mapped[..., None, :]) @ vectors.swapaxes(-1, -2)
    if not np.isfinite(result).all():
        raise ValueError("nonfinite SPD matrix operation")
    return _sym(result)


def _log(x):
    return _spectral(x, np.log, positive=True)


def _exp(x):
    return _spectral(x, np.exp)


def _sqrt(x):
    return _spectral(x, np.sqrt, positive=True)


def _invsqrt(x):
    return _spectral(x, lambda v: 1 / np.sqrt(v), positive=True)


def _svec(x):
    i, j = np.triu_indices(x.shape[-1])
    return x[..., i, j] * np.where(i == j, 1.0, np.sqrt(2.0))


def _airm_logs(reference, x):
    inv = _invsqrt(reference)
    return _log(_sym(inv @ x @ inv))


def _karcher_mean(x, tol=1e-8, max_iter=100):
    """Iterative affine-invariant mean; fail rather than return unconverged."""
    # Work in a common power-of-two scale to avoid overflowing the sum.
    exponent = int(np.frexp(np.max(np.abs(x)))[1])
    x = np.ldexp(x, -exponent)
    if np.any(np.linalg.eigvalsh(x) <= 0):
        raise ValueError("AIRM scaling exceeds numerical range")
    mean = _sym(np.mean(x, axis=0))
    for _ in range(max_iter):
        logs = _airm_logs(mean, x)
        gradient = _sym(logs.mean(axis=0))
        residual = np.linalg.norm(gradient, ord="fro")
        if residual <= tol:
            with np.errstate(over="raise", invalid="raise"):
                try:
                    result = np.ldexp(mean, exponent)
                except FloatingPointError as exc:
                    raise ValueError("AIRM mean outside numerical range") from exc
            if not np.isfinite(result).all():
                raise ValueError("AIRM mean outside numerical range")
            return result
        objective = np.mean(np.sum(logs * logs, axis=(-2, -1)))
        root = _sqrt(mean)
        step = 1.0
        for _ in range(40):
            candidate = _sym(root @ _exp(step * gradient) @ root)
            try:
                candidate_logs = _airm_logs(candidate, x)
                score = np.mean(np.sum(candidate_logs * candidate_logs, axis=(-2, -1)))
            except (ValueError, FloatingPointError, np.linalg.LinAlgError):
                step *= 0.5
                continue
            # Allow roundoff at the minimum, but require a smaller residual
            # when objective improvement is numerically indistinguishable.
            slack = 16 * np.finfo(float).eps * max(1.0, objective)
            if score < objective - slack or (
                score <= objective + slack
                and np.linalg.norm(candidate_logs.mean(axis=0), ord="fro") < residual
            ):
                mean = candidate
                break
            step *= 0.5
        else:
            raise RuntimeError("AIRM Karcher mean line search did not converge")
    raise RuntimeError("AIRM Karcher mean did not converge")


def _edge_spec(edges, channels):
    nodes, links = [], []
    seen = set()

    def group(g):
        try:
            indices = tuple(g)
        except TypeError as exc:
            raise ValueError("each edge endpoint must be a channel group") from exc
        if not indices or any(isinstance(i, (bool, np.bool_)) or not isinstance(i, Integral)
                              or not 0 <= i < channels for i in indices):
            raise ValueError("channel groups must contain valid integer indices")
        if len(set(indices)) != len(indices):
            raise ValueError("duplicate channel in group")
        return tuple(sorted(int(i) for i in indices))

    try:
        edge_iter = iter(edges)
    except TypeError as exc:
        raise ValueError("edges must be an iterable of group pairs") from exc
    for edge in edge_iter:
        try:
            a, b = edge
        except (TypeError, ValueError) as exc:
            raise ValueError("each edge must contain two channel groups") from exc
        a, b = group(a), group(b)
        overlap = tuple(sorted(set(a).intersection(b)))
        key = frozenset((a, b))
        if a == b or not overlap or key in seen:
            raise ValueError("edges must be unique distinct groups with nonempty overlap")
        seen.add(key)
        for node in (a, b):
            if node not in nodes:
                nodes.append(node)
        links.append((nodes.index(a), nodes.index(b), overlap))
    if not links:
        raise ValueError("sheaf features require at least one edge")
    return tuple(nodes), tuple(links)


@dataclass(frozen=True)
class FittedFeatureMap:
    """A fixed map; transform never estimates or updates a reference."""

    kind: str
    channels: int
    _reference: np.ndarray | None = None
    _nodes: tuple = ()
    _links: tuple = ()
    _log_scale_exponent: int = 0

    @property
    def reference(self):
        """Copy of the training-only AIRM reference, or None for other maps."""
        return None if self._reference is None else self._reference.copy()

    def transform(self, covariances):
        x = _covariances(covariances, self.channels)
        if self.kind == "euclidean":
            return _svec(x)
        if self.kind == "log_euclidean":
            return _svec(_log(_scaled_for_log(x, self._log_scale_exponent)))
        if self.kind == "airm":
            # Whitened tangent coordinates: a local approximation to AIRM
            # distances, exact for distance from the reference only.
            return _svec(_airm_logs(self._reference, x))
        x = _scaled_for_log(x, self._log_scale_exponent)
        sections = [_log(x[:, group, :][:, :, group]) for group in self._nodes]
        parts = [_svec(section) for section in sections]
        for a, b, overlap in self._links:
            ia = [self._nodes[a].index(i) for i in overlap]
            ib = [self._nodes[b].index(i) for i in overlap]
            left = sections[a][:, ia, :][:, :, ia]
            right = sections[b][:, ib, :][:, :, ib]
            parts.append(_svec(left - right))
        return np.concatenate(parts, axis=1)


def _scaled_for_log(x, exponent):
    # Power-of-two scaling avoids subtracting large log-unit offsets and
    # preserves representable mantissa contrasts. No test-set scale fitting.
    with np.errstate(over="raise", invalid="raise", under="ignore"):
        try:
            scaled = np.ldexp(x, -exponent)
        except FloatingPointError as exc:
            raise ValueError("log scale exceeds numerical range") from exc
    if not np.isfinite(scaled).all() or np.any(np.linalg.eigvalsh(scaled) <= 0):
        raise ValueError("log scale exceeds numerical range")
    return scaled


def fit_feature_map(covariances, kind, edges=(), *, normalize_log_scale=False):
    """Fit on training covariances only; return an object with transform().

    AIRM fits the affine-invariant Karcher mean and returns whitened tangent
    coordinates there. Other maps have no estimated parameters. For sheaf,
    edges are pairs of nonempty channel-index groups with shared channels.
    No labels, masks or test-set fitting are accepted.
    When normalize_log_scale is true, log maps use a training-only power-of-two
    unit reference. This changes absolute coordinates, not ideal log distances;
    it avoids cancellation of small contrasts at extreme common unit scales.
    """
    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {_KINDS}")
    x = _covariances(covariances)
    exponent = int(np.frexp(np.max(np.abs(x)))[1]) if normalize_log_scale and kind in ("log_euclidean", "sheaf") else 0
    if kind == "sheaf":
        nodes, links = _edge_spec(edges, x.shape[1])
        return FittedFeatureMap(kind, x.shape[1], _nodes=nodes, _links=links, _log_scale_exponent=exponent)
    if tuple(edges):
        raise ValueError("edges are only supported for sheaf features")
    reference = _karcher_mean(x) if kind == "airm" else None
    if reference is not None:
        reference.setflags(write=False)
    return FittedFeatureMap(kind, x.shape[1], reference, _log_scale_exponent=exponent)
