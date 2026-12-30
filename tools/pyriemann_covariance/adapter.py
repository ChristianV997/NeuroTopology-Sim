"""Train-only tangent-space baseline. Scientific inputs are caller supplied."""

from numbers import Real


def _numpy():
    try:
        import numpy as np
    except ImportError as exc:
        raise ImportError("The covariance baseline requires numpy.") from exc
    return np


def _backend():
    try:
        from pyriemann.estimation import Covariances
        from pyriemann.tangentspace import TangentSpace
        from sklearn.linear_model import LogisticRegression
    except ImportError as exc:
        raise ImportError(
            "The covariance baseline requires optional pyriemann and scikit-learn."
        ) from exc
    return Covariances, TangentSpace, LogisticRegression


def _alpha(value):
    if isinstance(value, bool) or not isinstance(value, Real) or not 0 < value < 1:
        raise ValueError("shrinkage must be finite and strictly between 0 and 1")
    return float(value)


def shrink_covariances(covariances, shrinkage):
    """Trace-target shrinkage of PSD sample covariances; require SPD output.

    Reject materially asymmetric or indefinite input rather than repairing it.
    Singular PSD matrices are allowed; zero-energy matrices are not.
    """
    np = _numpy()
    alpha = _alpha(shrinkage)
    raw = np.asarray(covariances)
    if raw.dtype.kind not in "fiu" or raw.ndim != 3:
        raise ValueError("covariances must be a real numeric (trial, channel, channel) array")
    if not len(raw) or raw.shape[1] < 2 or raw.shape[1] != raw.shape[2]:
        raise ValueError("covariances must contain square matrices of at least two channels")
    cov = raw.astype(float, copy=False)
    if not np.isfinite(cov).all():
        raise ValueError("covariances must be finite")
    scale = np.max(np.abs(cov), axis=(1, 2))
    if np.any(scale == 0):
        raise ValueError("zero-energy covariance")
    # Scale first so the tolerance is relative to each matrix's magnitude.
    normalized = cov / scale[:, None, None]
    if np.any(np.max(np.abs(normalized - normalized.swapaxes(1, 2)), axis=(1, 2)) > 1e-10):
        raise ValueError("covariances must be symmetric")
    normalized = (normalized + normalized.swapaxes(1, 2)) / 2
    if np.any(np.linalg.eigvalsh(normalized) < -1e-10):
        raise ValueError("covariances must be positive semidefinite before shrinkage")
    target = np.trace(normalized, axis1=1, axis2=2) / cov.shape[1]
    if np.any(target <= 0):
        raise ValueError("covariance trace must be positive")
    result = ((1 - alpha) * normalized + alpha * target[:, None, None] * np.eye(cov.shape[1]))
    result = result * scale[:, None, None]
    if not np.isfinite(result).all():
        raise ValueError("shrunk covariance is not finite")
    try:
        np.linalg.cholesky(result)
    except np.linalg.LinAlgError as exc:
        raise ValueError("shrunk covariance is not numerically positive definite") from exc
    return result


def _ids(values, expected, name):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence of strings")
    try:
        items = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence of strings") from exc
    if len(items) != expected or any(not isinstance(v, str) or not v.strip() for v in items):
        raise ValueError(f"{name} must contain {expected} nonempty strings")
    return tuple(v.strip() for v in items)


def _epochs(X):
    np = _numpy()
    raw = np.asarray(X)
    if raw.dtype.kind not in "fiu" or raw.ndim != 3:
        raise ValueError("X must be a real numeric (trial, channel, time) array")
    if raw.shape[0] < 1 or raw.shape[1] < 2 or raw.shape[2] < 2:
        raise ValueError("X needs trials, at least two channels and two time samples")
    X = raw.astype(float, copy=False)
    if not np.isfinite(X).all():
        raise ValueError("X must be finite")
    # Weighted centering can leave roundoff on an exactly constant epoch.
    if np.any(np.all(X == X[..., :1], axis=(1, 2))):
        raise ValueError("zero-energy constant epoch")
    return X


class PyRiemannTangentBaseline:
    """Fit SCM/shrinkage/affine-invariant tangent features and logistic regression.

    fit accepts training participants only. transform/predict accept disjoint
    held-out participants only; channel identities and order must match.
    """

    def __init__(self, shrinkage=0.1):
        self.shrinkage = _alpha(shrinkage)
        self._state = None

    def fit(self, X, y, participant_ids, *, channel_ids):
        # A failed refit must not leave an apparently usable stale model.
        self._state = None
        np = _numpy()
        X = _epochs(X)
        participants = _ids(participant_ids, len(X), "participant_ids")
        channels = _ids(channel_ids, X.shape[1], "channel_ids")
        if len(set(channels)) != len(channels):
            raise ValueError("channel_ids must be unique")
        y = np.asarray(y)
        if y.ndim != 1 or len(y) != len(X):
            raise ValueError("y must contain one class label per trial")
        Covariances, TangentSpace, LogisticRegression = _backend()
        estimator = Covariances(estimator="scm").fit(X)
        cov = shrink_covariances(estimator.transform(X), self.shrinkage)
        tangent = TangentSpace(metric="riemann", tsupdate=False)
        features = tangent.fit_transform(cov)
        classifier = LogisticRegression(C=1.0, max_iter=1000, random_state=0).fit(features, y)
        self._state = (estimator, tangent, classifier, frozenset(participants), channels, self.shrinkage)
        return self

    def transform(self, X, participant_ids, *, channel_ids):
        if self._state is None:
            raise RuntimeError("fit must be called successfully before transform")
        estimator, tangent, _, training, channels, alpha = self._state
        X = _epochs(X)
        participants = _ids(participant_ids, len(X), "participant_ids")
        incoming = _ids(channel_ids, X.shape[1], "channel_ids")
        if incoming != channels:
            raise ValueError("held-out channel identities/order differ from training")
        if training.intersection(participants):
            raise ValueError("held-out participants overlap training participants")
        cov = shrink_covariances(estimator.transform(X), alpha)
        return tangent.transform(cov)

    def predict(self, X, participant_ids, *, channel_ids):
        features = self.transform(X, participant_ids, channel_ids=channel_ids)
        return self._state[2].predict(features)
