"""What the `job_runner` HTTP routes let a caller reach.

These run the real job functions through FastAPI's in-process test client: no
server is started and no job is executed on anything but the in-tree demo spec.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

import job_runner.api as api
from job_runner.store import DEFAULT_JOBS_ROOT, JobStore
from workflows.report_pipeline import ReportPipelineSpecV1

# Shares fixed in-tree paths under outputs/; serialized across xdist workers (root conftest).
pytestmark = [
    pytest.mark.serial,
    pytest.mark.skipif(
        any(importlib.util.find_spec(m) is None for m in ("fastapi", "httpx")),
        reason="fastapi/httpx not installed",
    ),
]

_REPO_ROOT = Path(__file__).resolve().parents[1]
_KEY = "test-key-123"
_AUTH = {api.JOB_API_KEY_HEADER: _KEY}
_SCRATCH = _REPO_ROOT / "outputs" / "report_packs" / "api-exposure-scratch"
_SPEC_FOLDER = _REPO_ROOT / "job_runner" / "specs"


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    for name in ("outputs/jobs", "outputs/report_packs", "outputs/other_jobs", "data/jobs"):
        shutil.rmtree(_REPO_ROOT / name, ignore_errors=True)


@pytest.fixture()
def scratch():
    _SCRATCH.mkdir(parents=True, exist_ok=True)
    return _SCRATCH


@pytest.fixture()
def spec_folder():
    folder = _SPEC_FOLDER / "api-exposure-scratch"
    folder.mkdir(parents=True, exist_ok=True)
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture()
def client(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.delenv(api.JOB_API_AUTH_ENV, raising=False)
    monkeypatch.setenv(api.JOB_API_KEY_ENV, _KEY)
    return TestClient(api.get_app(), raise_server_exceptions=False)


def _spec(**overrides) -> dict:
    fields = dict(
        input_mode="builtin_ds005620_cohort_summary", dataset_id="ds005620", modality="EEG",
        output_root="outputs/report_packs/api-exposure",
        source_paths=["contracts/btc_icft/ds005620/pitnn_cohort"],
        limitations=["api test"], provenance="api test", dry_run=True,
    )
    fields.update(overrides)
    return ReportPipelineSpecV1.make(**fields).to_dict()


def _bundle_spec(path) -> dict:
    return _spec(input_mode="existing_evidence_bundle", source_paths=[], evidence_bundle_path=str(path))


def _post(client, **body):
    # json.dumps escapes a lone surrogate; httpx's own encoder would refuse to send it.
    return client.post("/jobs", content=json.dumps(body), headers={**_AUTH, "Content-Type": "application/json"})


def _no_jobs() -> bool:
    return not [p for top in ("outputs", "data") for p in (_REPO_ROOT / top).glob("*jobs/*/PipelineJob.json")]


# ── jobs_root ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("root", ["outputs/other_jobs", "data/jobs", "/tmp/jobs", "outputs/jobs/../x", "", None, 3])
def test_a_request_cannot_choose_another_jobs_root(client, root):
    r = _post(client, spec_dict=_spec(), jobs_root=root)
    assert r.status_code == 400
    assert _no_jobs()


@pytest.mark.parametrize("extra", [{}, {"jobs_root": DEFAULT_JOBS_ROOT}])
def test_a_created_job_can_be_read_and_run(client, extra):
    r = _post(client, spec_dict=_spec(), **extra)
    assert r.status_code == 200, r.text
    job_id = r.json()["job_id"]
    assert client.get(f"/jobs/{job_id}", headers=_AUTH).json()["job_status"] == "created"
    ran = client.post(f"/jobs/{job_id}/run", headers=_AUTH)
    assert ran.status_code == 200
    assert ran.json()["job_status"] == "completed"


# ── file paths ───────────────────────────────────────────────────────────────

def test_spec_path_inside_the_spec_folder_is_accepted(client, spec_folder):
    path = spec_folder / "spec.json"
    path.write_text(json.dumps(_spec()), encoding="utf-8")
    assert _post(client, spec_path=str(path.relative_to(_REPO_ROOT))).status_code == 200
    assert _post(client, spec_path=str(path)).status_code == 200


def test_spec_path_elsewhere_in_the_repository_is_refused(client, scratch):
    path = scratch / "spec.json"
    path.write_text(json.dumps(_spec()), encoding="utf-8")
    replies = [
        _post(client, spec_path=str(path.relative_to(_REPO_ROOT))),
        _post(client, spec_path="job_runner/api.py"),
        _post(client, spec_path="job_runner/specs/../api.py"),
    ]
    assert [r.status_code for r in replies] == [400] * 3
    assert _no_jobs()


def test_a_symlink_out_of_the_spec_folder_is_refused(client, spec_folder, tmp_path):
    present = tmp_path / "spec.json"
    present.write_text(json.dumps(_spec()), encoding="utf-8")
    link = spec_folder / "link.json"
    link.symlink_to(present)
    assert _post(client, spec_path=str(link.relative_to(_REPO_ROOT))).status_code == 400
    assert _no_jobs()


def test_outside_spec_path_is_refused_without_revealing_whether_it_exists(client, scratch, tmp_path):
    present = tmp_path / "present.json"
    present.write_text(json.dumps(_spec(provenance="SECRET-MARKER")), encoding="utf-8")
    link = scratch / "link.json"
    link.symlink_to(present)
    dangling = scratch / "dangling.json"
    dangling.symlink_to(tmp_path / "absent.json")
    climb = "../" * len(_REPO_ROOT.parts) + str(present).lstrip("/")
    replies = [
        _post(client, spec_path=str(p))
        for p in (present, tmp_path / "absent.json", link, dangling, tmp_path, climb)
    ]
    assert [r.status_code for r in replies] == [400] * len(replies)
    assert len({r.text for r in replies}) == 1
    assert "SECRET-MARKER" not in replies[0].text and str(tmp_path) not in replies[0].text
    assert _no_jobs()


def test_outside_evidence_bundle_path_is_refused_without_revealing_whether_it_exists(client, scratch, tmp_path):
    present = tmp_path / "bundle.json"
    present.write_text('{"note": "SECRET-MARKER"}', encoding="utf-8")
    link = scratch / "bundle-link.json"
    link.symlink_to(present)
    replies = [
        _post(client, spec_dict=_bundle_spec(p)) for p in (present, tmp_path / "absent.json", link)
    ]
    assert [r.status_code for r in replies] == [400] * 3
    assert len({r.text for r in replies}) == 1
    assert "SECRET-MARKER" not in replies[0].text and str(tmp_path) not in replies[0].text
    assert _no_jobs()


def test_outside_path_named_by_a_spec_file_is_refused(client, spec_folder, tmp_path):
    path = spec_folder / "spec.json"
    path.write_text(json.dumps(_bundle_spec(tmp_path / "bundle.json")), encoding="utf-8")
    assert _post(client, spec_path=str(path)).status_code == 400
    assert _no_jobs()


@pytest.mark.parametrize("field", [
    "recipe_spec_path", "feature_table_path", "mapping_path", "graph_summary_path", "registry_path", "source_paths",
])
def test_every_other_input_path_in_a_spec_is_held_to_the_repository(client, field):
    value = ["contracts", "/etc/hostname"] if field == "source_paths" else "/etc/hostname"
    r = _post(client, spec_dict=_spec(**{field: value}))
    assert r.status_code == 400
    assert field in r.json()["detail"]
    assert _no_jobs()


def test_path_is_checked_again_when_the_job_runs(client, scratch, tmp_path):
    bundle = scratch / "bundle.json"
    bundle.write_text("{}", encoding="utf-8")
    created = _post(client, spec_dict=_bundle_spec(bundle))
    assert created.status_code == 200, created.text
    bundle.unlink()
    bundle.symlink_to(tmp_path / "outside.json")
    job_id = created.json()["job_id"]
    assert client.post(f"/jobs/{job_id}/run", headers=_AUTH).status_code == 400
    assert JobStore().load_job(job_id).attempts == 0


# ── auth off, documentation routes ───────────────────────────────────────────

def test_create_is_refused_while_auth_is_off(client, monkeypatch):
    job_id = _post(client, spec_dict=_spec()).json()["job_id"]
    monkeypatch.setenv(api.JOB_API_AUTH_ENV, "false")
    for headers in ({}, _AUTH):
        assert client.post("/jobs", json={"spec_dict": _spec()}, headers=headers).status_code == 403
    assert [j["job_id"] for j in client.get("/jobs").json()] == [job_id]
    assert client.get(f"/jobs/{job_id}").status_code == 200


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_documentation_routes_are_not_served(client, path):
    assert client.get(path).status_code == 404


def test_every_registered_route_except_health_needs_the_key(client):
    checked = set()
    for route in client.app.routes:
        for method in route.methods - {"HEAD"}:
            path = route.path.replace("{job_id}", "job-1")
            status = client.request(method, path, json={} if method == "POST" else None).status_code
            assert status == (200 if path == "/health" else 401), (method, path)
            checked.add((method, route.path))
    assert len(checked) == 5


# ── error mapping ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("body", [
    {},
    {"spec_dict": {"bad": "spec"}},
    {"spec_dict": ["not", "an", "object"]},
    {"spec_dict": {"input_mode": ["x"], "source_paths": 5}},
    {"spec_dict": _spec(), "spec_path": "CLAUDE.md"},
    {"spec_path": "does/not/exist.json"},
    {"spec_path": "CLAUDE.md"},
    {"spec_path": "docs"},
    {"spec_path": ""},
    {"spec_path": 7},
    {"spec_path": "a\x00b"},
    {"spec_dict": _spec(evidence_bundle_path={"a": 1})},
    {"spec_dict": _spec(), "requested_outputs": [{}]},
    {"spec_dict": _spec(), "requested_outputs": ["nope"]},
    {"spec_dict": _spec(), "max_attempts": 0},
    {"spec_dict": _spec(), "priority": "high"},
    {"spec_dict": _spec(), "job_name": 5},
    {"spec_dict": _spec(), "job_name": "\ud800"},
])
def test_an_invalid_create_request_is_a_400_and_stores_nothing(client, body):
    r = _post(client, **body)
    assert r.status_code == 400, r.text
    assert str(_REPO_ROOT) not in r.text
    assert _no_jobs()


@pytest.mark.parametrize("job_id", ["does_not_exist", "package.json", "%2e%2e", "a b"])
def test_an_unknown_job_is_a_404(client, job_id):
    assert client.get(f"/jobs/{job_id}", headers=_AUTH).status_code == 404
    assert client.post(f"/jobs/{job_id}/run", headers=_AUTH).status_code == 404


def test_running_a_locked_job_is_a_409(client):
    job_id = _post(client, spec_dict=_spec()).json()["job_id"]
    JobStore().acquire_job_lock(job_id)
    r = client.post(f"/jobs/{job_id}/run", headers=_AUTH)
    assert r.status_code == 409
    assert str(_REPO_ROOT) not in r.text
