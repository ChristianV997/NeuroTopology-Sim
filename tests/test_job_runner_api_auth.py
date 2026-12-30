"""Access control for the `job_runner` HTTP API.

Auth is on by default. Every route except `GET /health` requires the
`X-Job-Api-Key` header to equal `JOB_API_KEY`. `JOB_API_AUTH=false` (exactly,
case-insensitive) is the only opt-out; any other value keeps auth on. With auth
on and no key configured, protected requests are refused with 503 rather than
admitted, so a missing secret cannot silently open the API.

The access-check tests call `check_api_access` directly and always run. The
HTTP tests need `fastapi` and `httpx` (both declared in requirements-base.txt)
and are skipped only where they are absent. The HTTP tests replace the plain
job functions with recorders, so they never touch `outputs/`.
"""
from __future__ import annotations

import importlib.util

import pytest

import job_runner.api as api

_HAS_HTTP_STACK = all(importlib.util.find_spec(m) is not None for m in ("fastapi", "httpx"))
_KEY = "test-key-123"
_HEADER = api.JOB_API_KEY_HEADER


# ── access check (no HTTP stack needed) ─────────────────────────────────────

def test_auth_is_on_by_default():
    assert api.auth_enabled({}) is True


@pytest.mark.parametrize("value", ["false", "FALSE", "  False  "])
def test_explicit_false_disables_auth(value):
    assert api.auth_enabled({api.JOB_API_AUTH_ENV: value}) is False


@pytest.mark.parametrize("value", ["0", "no", "off", "", "fasle", "true"])
def test_any_other_value_keeps_auth_on(value):
    assert api.auth_enabled({api.JOB_API_AUTH_ENV: value}) is True


def test_correct_key_is_accepted():
    api.check_api_access({_HEADER: _KEY}, env={api.JOB_API_KEY_ENV: _KEY})


@pytest.mark.parametrize("headers", [
    {},
    {_HEADER: ""},
    {_HEADER: "wrong"},
    {_HEADER: _KEY + "x"},
    {_HEADER: "t\u00e9st-key-123"},
])
def test_missing_or_wrong_key_is_refused_with_401(headers):
    with pytest.raises(api.JobApiAuthError) as exc:
        api.check_api_access(headers, env={api.JOB_API_KEY_ENV: _KEY})
    assert exc.value.status_code == 401


def test_unset_key_fails_closed_while_auth_is_on():
    with pytest.raises(api.JobApiAuthError) as exc:
        api.check_api_access({_HEADER: _KEY}, env={})
    assert exc.value.status_code == 503
    assert api.JOB_API_KEY_ENV in exc.value.detail


def test_unset_key_is_admitted_only_with_explicit_opt_out():
    api.check_api_access({}, env={api.JOB_API_AUTH_ENV: "false"})


def test_key_is_read_at_call_time_so_rotation_takes_effect(monkeypatch):
    monkeypatch.delenv(api.JOB_API_AUTH_ENV, raising=False)
    monkeypatch.setenv(api.JOB_API_KEY_ENV, _KEY)
    api.check_api_access({_HEADER: _KEY})
    monkeypatch.setenv(api.JOB_API_KEY_ENV, "rotated-key")
    with pytest.raises(api.JobApiAuthError):
        api.check_api_access({_HEADER: _KEY})


# ── HTTP routes ──────────────────────────────────────────────────────────────

requires_http = pytest.mark.skipif(not _HAS_HTTP_STACK, reason="fastapi/httpx not installed")


@pytest.fixture()
def key_env(monkeypatch):
    monkeypatch.delenv(api.JOB_API_AUTH_ENV, raising=False)
    monkeypatch.setenv(api.JOB_API_KEY_ENV, _KEY)
    return monkeypatch


@pytest.fixture()
def calls(monkeypatch):
    recorded: dict[str, list[tuple]] = {}

    def recorder(name):
        def _fake(*args, **kwargs):
            recorded.setdefault(name, []).append(args)
            return {"handled_by": name}
        return _fake

    for name in ("create_job", "get_job", "run_job", "list_jobs"):
        monkeypatch.setattr(api, name, recorder(name))
    return recorded


@pytest.fixture()
def client(key_env):
    from fastapi.testclient import TestClient

    app = api.get_app()
    assert app is not None
    return TestClient(app)


@requires_http
def test_health_stays_open_without_key(client, calls):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


@requires_http
def test_reads_are_refused_without_key(client, calls):
    assert client.get("/jobs").status_code == 401
    assert client.get("/jobs/job-1").status_code == 401
    assert calls == {}


@requires_http
def test_create_is_refused_without_key_and_never_reaches_handler(client, calls):
    r = client.post("/jobs", json={"job_name": "demo"})
    assert r.status_code == 401
    assert "create_job" not in calls


@requires_http
def test_run_is_refused_with_wrong_key_and_never_reaches_handler(client, calls):
    r = client.post("/jobs/job-1/run", headers={_HEADER: "wrong"})
    assert r.status_code == 401
    assert "run_job" not in calls


@requires_http
def test_refusal_does_not_echo_the_configured_key(client, calls):
    r = client.post("/jobs/job-1/run", headers={_HEADER: "wrong"})
    assert _KEY not in r.text


@requires_http
def test_create_with_key_receives_the_json_body(client, calls):
    body = {"job_name": "demo", "priority": 2}
    r = client.post("/jobs", json=body, headers={_HEADER: _KEY})
    assert r.status_code == 200
    assert calls["create_job"] == [(body,)]


@requires_http
def test_run_with_key_reaches_handler(client, calls):
    r = client.post("/jobs/job-1/run", headers={_HEADER: _KEY})
    assert r.status_code == 200
    assert calls["run_job"] == [("job-1",)]


@requires_http
def test_reads_with_key_reach_handlers(client, calls):
    assert client.get("/jobs", headers={_HEADER: _KEY}).status_code == 200
    assert client.get("/jobs/job-1", headers={_HEADER: _KEY}).status_code == 200
    assert "list_jobs" in calls and "get_job" in calls


@requires_http
def test_unset_key_refuses_protected_routes_even_with_a_header(key_env, client, calls):
    key_env.delenv(api.JOB_API_KEY_ENV)
    r = client.get("/jobs", headers={_HEADER: _KEY})
    assert r.status_code == 503
    assert calls == {}


@requires_http
def test_explicit_opt_out_admits_requests_without_key(key_env, client, calls):
    key_env.setenv(api.JOB_API_AUTH_ENV, "false")
    key_env.delenv(api.JOB_API_KEY_ENV)
    assert client.get("/jobs").status_code == 200
    assert "list_jobs" in calls
