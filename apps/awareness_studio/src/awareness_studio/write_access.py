"""Decision for the write-endpoint key gate (``AUTH_ENABLED`` and ``X-Awareness-Key``).

This module holds the rule in one place. It is framework-free: a web layer calls
``check_write_access`` with the presented header and the configuration to apply, and turns a
``WriteAccessDenied`` into its own response. Values are passed in rather than read from the
environment, so the caller decides which configuration applies.

The rule, in order:

1. Gate disabled: every request is allowed.
2. Gate enabled but no key configured: refused with 503. An empty configured key never
   matches an empty header.
3. Gate enabled and the presented key is missing or different: refused with 401. The keys are
   compared with ``hmac.compare_digest``, not ``==``, and odd input is refused rather than raised.
"""

from __future__ import annotations

import hmac
from typing import Optional

MISCONFIGURED_DETAIL = "Auth enabled but AUTH_API_KEY not set."
INVALID_KEY_DETAIL = "Invalid or missing X-Awareness-Key header."


class WriteAccessDenied(Exception):
    """A write request was refused. ``status_code`` and ``detail`` are for the web layer."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def check_write_access(presented: Optional[str], *, enabled: bool, expected: str) -> None:
    """Return normally when the request may proceed; raise ``WriteAccessDenied`` otherwise."""
    if not enabled:
        return
    if not expected:
        raise WriteAccessDenied(503, MISCONFIGURED_DETAIL)
    if presented is None or not hmac.compare_digest(
        presented.encode("utf-8", "surrogatepass"), expected.encode("utf-8", "surrogatepass")
    ):
        raise WriteAccessDenied(401, INVALID_KEY_DETAIL)
