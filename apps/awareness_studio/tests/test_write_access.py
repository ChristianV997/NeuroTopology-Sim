"""Decision rule for the write-endpoint key gate, tested without the web framework.

The gate protects write routes when AUTH_ENABLED=true. These tests pin the rule the web
layer must follow: a disabled gate allows everything, an enabled gate with no configured key
is refused with 503, and an enabled gate refuses a missing or different key with 401.
"""

import pytest

from awareness_studio import write_access
from awareness_studio.write_access import WriteAccessDenied, check_write_access


def test_disabled_gate_allows_every_request():
    for presented in (None, "", "wrong", "secret"):
        check_write_access(presented, enabled=False, expected="")
        check_write_access(presented, enabled=False, expected="secret")


def test_enabled_gate_without_a_configured_key_is_503_even_for_an_empty_header():
    for presented in (None, "", "anything"):
        with pytest.raises(WriteAccessDenied) as refused:
            check_write_access(presented, enabled=True, expected="")
        assert refused.value.status_code == 503
        assert refused.value.detail == "Auth enabled but AUTH_API_KEY not set."


def test_enabled_gate_accepts_the_configured_key():
    check_write_access("secret", enabled=True, expected="secret")


@pytest.mark.parametrize("presented", [None, "", "secret ", "Secret", "secret2", "clé", "\ud800"])
def test_enabled_gate_refuses_a_missing_or_different_key_with_401(presented):
    with pytest.raises(WriteAccessDenied) as refused:
        check_write_access(presented, enabled=True, expected="secret")
    assert refused.value.status_code == 401
    assert refused.value.detail == "Invalid or missing X-Awareness-Key header."


def test_key_comparison_is_constant_time(monkeypatch):
    seen = []
    real_compare = write_access.hmac.compare_digest

    def recording_compare(left, right):
        seen.append((left, right))
        return real_compare(left, right)

    monkeypatch.setattr(write_access.hmac, "compare_digest", recording_compare)
    check_write_access("secret", enabled=True, expected="secret")
    assert seen == [(b"secret", b"secret")]
