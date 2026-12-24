"""Optional, participant-held-out covariance geometry baseline."""

from .adapter import PyRiemannTangentBaseline, shrink_covariances

__all__ = ["PyRiemannTangentBaseline", "shrink_covariances"]
