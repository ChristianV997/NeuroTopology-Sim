"""Conditional Gaussian information decomposition for synthetic diagnostics.

No regularization, imputation or significance test. The caller supplies a
joint covariance in order [target, candidate, conditioning].
"""
import numpy as np


def conditional_spectrum(covariance, target_dim, candidate_dim):
    if np.ma.isMaskedArray(covariance):
        raise ValueError('masked covariance')
    s = np.asarray(covariance, dtype=float)
    if (type(target_dim) is not int or type(candidate_dim) is not int
            or target_dim < 1 or candidate_dim < 1 or s.ndim != 2
            or s.shape[0] != s.shape[1] or target_dim+candidate_dim > len(s)
            or not np.isfinite(s).all() or not np.allclose(s, s.T, rtol=1e-12, atol=1e-14)):
        raise ValueError('finite symmetric aligned covariance required')
    s = (s+s.T)/2
    try:
        np.linalg.cholesky(s)
        n = target_dim+candidate_dim
        a = s[:n, :n].copy()
        if n < len(s):
            a -= s[:n, n:] @ np.linalg.solve(s[n:, n:], s[n:, :n])
        a = (a+a.T)/2
        m = target_dim
        la = np.linalg.cholesky(a[:m, :m])
        lb = np.linalg.cholesky(a[m:, m:])
        cross = np.linalg.solve(la, a[:m, m:])
        cross = np.linalg.solve(lb, cross.T).T
        rho = np.linalg.svd(cross, compute_uv=False)
        if not np.isfinite(rho).all() or np.any(rho >= 1):
            raise ValueError('conditional canonical correlation outside numerical range')
        information = float(-.5*np.log1p(-rho*rho).sum())
        if not np.isfinite(information):
            raise ValueError('nonfinite conditional information')
    except np.linalg.LinAlgError as exc:
        raise ValueError('strictly positive definite covariance required') from exc
    return {'conditional_canonical_correlations': rho, 'gaussian_cmi_nats': information,
            'status': 'DIAGNOSTIC_FLOAT_ONLY', 'scientific_pass': False}
