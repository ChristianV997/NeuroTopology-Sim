"""Optional local-dev HTTP API for `job_runner`, following the exact
`try: from fastapi import FastAPI / except Exception: FastAPI = None`
fallback already established in `api/rag_server.py`.

**Local-dev only. Not production-ready.** Every route except `GET /health`
requires the `X-Job-Api-Key` header, which must equal `JOB_API_KEY`. Auth is
on by default; `JOB_API_AUTH=false` is the only opt-out. With auth on and no
key configured, protected requests are refused with 503. With auth off,
`POST /jobs` is refused with 403. This is a shared secret gate, not user
accounts. Over HTTP a request cannot choose `jobs_root`, and its `spec_path`
must name a file in `job_runner/specs/`; see docs/job_runner.md. The module exists so a future SaaS/API worker
has a concrete starting point, not so this repository ships a hardened service
today: no upload handling, no rate limiting, no TLS, and synchronous request
handling (a `run` request blocks until the pipeline finishes). Do not expose
this outside a local machine.

`fastapi` is declared (unpinned) in `requirements.txt`, so whether it is
actually importable is an environment fact, not a repository constant --
this repository's local sandbox does not have it installed, while a CI
job that runs `pip install -r requirements.txt` does (see
`docs/ci_failure_audit.md` for the PR #203 Required Checks failure this
distinction caused, and its fix). `API_AVAILABLE` below reflects the
*actual* import state in whatever environment this module runs in -- it
is computed once from a real `try: import / except: None`, never
hardcoded. The plain functions (`health`/`create_job`/`get_job`/
`run_job`/`list_jobs`) work regardless -- they are what the tests import
and call directly -- and are the same functions the FastAPI routes call
when the dependency is present. Every one of them is a thin wrapper over
`job_runner.store.JobStore` / `job_runner.runner.run_pipeline_job`; no
pipeline logic is duplicated here. See docs/job_runner.md.
"""
from __future__ import annotations

import hmac
import json
import os
import re
from pathlib import Path
from typing import Any, Mapping, Optional

try:
    from fastapi import Body, Depends, FastAPI, HTTPException, Request
except Exception:
    FastAPI = None

from job_runner.export_job import _job_summary, _result_summary
from job_runner.job import PipelineJobValidationError
from job_runner.store import DEFAULT_JOBS_ROOT, JobLockError, JobStore
from job_runner.validation import JobStoreError

_REPO_ROOT = Path(__file__).resolve().parents[1]
# The one folder a request may name a pipeline spec file in. A spec committed
# here has been reviewed, so a key holder can run only specs the repository holds.
_SPEC_FOLDER = _REPO_ROOT / "job_runner" / "specs"

API_AVAILABLE: bool = FastAPI is not None

JOB_API_KEY_ENV = "JOB_API_KEY"
JOB_API_AUTH_ENV = "JOB_API_AUTH"
JOB_API_KEY_HEADER = "X-Job-Api-Key"


class JobApiAuthError(Exception):
    """A request may not use the job API. `status_code` is the HTTP status to return."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def auth_enabled(env: Optional[Mapping[str, str]] = None) -> bool:
    """Auth is on unless JOB_API_AUTH is exactly "false" (case-insensitive,
    surrounding spaces ignored). Any other value, including a typo, keeps it on."""
    env = os.environ if env is None else env
    return env.get(JOB_API_AUTH_ENV, "").strip().lower() != "false"


def check_api_access(headers: Mapping[str, str], env: Optional[Mapping[str, str]] = None) -> None:
    """Raise JobApiAuthError unless the request carries the configured key.

    Fails closed: with auth on and no JOB_API_KEY configured, every protected
    request is refused with 503 instead of being admitted without a key.
    """
    env = os.environ if env is None else env
    if not auth_enabled(env):
        return
    expected = env.get(JOB_API_KEY_ENV, "")
    if not expected:
        raise JobApiAuthError(
            503, f"{JOB_API_KEY_ENV} is not set; the job API refuses requests while auth is on"
        )
    presented = headers.get(JOB_API_KEY_HEADER, "")
    if not hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8")):
        raise JobApiAuthError(401, "missing or invalid job API key")


def health() -> dict[str, Any]:
    return {"ok": True, "fastapi_available": API_AVAILABLE}


def create_job(payload: dict[str, Any], *, jobs_root: str = DEFAULT_JOBS_ROOT) -> dict[str, Any]:
    """`payload` mirrors the CLI's `create` arguments: one of
    `spec_path`/`spec_dict`, plus optional `requested_outputs`/`job_name`/
    `priority`/`max_attempts`. Never executes the pipeline."""
    store = JobStore(payload.get("jobs_root", jobs_root))
    job = store.create_job(
        spec_path=payload.get("spec_path"), spec_dict=payload.get("spec_dict"),
        requested_outputs=payload.get("requested_outputs"), job_name=payload.get("job_name", ""),
        priority=payload.get("priority", 0), max_attempts=payload.get("max_attempts", 1),
    )
    return _job_summary(job)


def get_job(job_id: str, *, jobs_root: str = DEFAULT_JOBS_ROOT) -> dict[str, Any]:
    store = JobStore(jobs_root)
    job = store.load_job(job_id)
    out = _job_summary(job)
    result = store.load_result(job_id)
    if result is not None:
        out["result"] = _result_summary(result)
    return out


def run_job(job_id: str, *, jobs_root: str = DEFAULT_JOBS_ROOT) -> dict[str, Any]:
    """Synchronous: blocks until the pipeline run finishes (see module
    docstring -- no background queue in v1)."""
    from job_runner.runner import run_pipeline_job

    store = JobStore(jobs_root)
    job = store.load_job(job_id)
    result = run_pipeline_job(job, store=store)
    return _result_summary(result)


def list_jobs(status: Optional[str] = None, *, jobs_root: str = DEFAULT_JOBS_ROOT) -> list[dict[str, Any]]:
    store = JobStore(jobs_root)
    return [_job_summary(job) for job in store.list_jobs(status=status)]


class JobRequestError(ValueError):
    """An HTTP request asks for something the routes do not allow (HTTP 400)."""


# Every field of a pipeline spec that names a file or folder to read. The write
# targets (`output_root`, `html_out`) are held to outputs/ and data/ downstream.
_SPEC_READ_PATH_FIELDS = (
    "recipe_spec_path", "feature_table_path", "mapping_path", "graph_summary_path",
    "evidence_bundle_path", "registry_path",
)
_JOB_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _repo_path(value: Any, field_name: str, *, folder: Path = _REPO_ROOT, where: str = "inside the repository") -> Path:
    """Resolve `value` as the pipeline does (relative to the repository root),
    following symlinks, and refuse it unless it lands inside `folder`.
    The refusal is the same whether or not the target exists."""
    refusal = f"{field_name} must be a path {where}"
    if not isinstance(value, str) or not value:
        raise JobRequestError(refusal)
    try:
        resolved = (_REPO_ROOT / value).resolve()
    except (OSError, RuntimeError, ValueError):  # symlink loop, NUL byte, over-long name
        raise JobRequestError(refusal) from None
    if not resolved.is_relative_to(folder.resolve()):
        raise JobRequestError(refusal)
    return resolved


def _check_spec_paths(spec: Any) -> None:
    if not isinstance(spec, dict):
        raise JobRequestError("the pipeline spec must be a JSON object")
    for name in _SPEC_READ_PATH_FIELDS:
        if spec.get(name):
            _repo_path(spec[name], name)
    source_paths = spec.get("source_paths") or []
    if not isinstance(source_paths, list):
        raise JobRequestError("source_paths must be a list")
    for item in source_paths:
        _repo_path(item, "source_paths")


def _check_create_request(payload: dict[str, Any]) -> None:
    """HTTP-only limits on a create request. The CLI, the worker and direct
    calls to `create_job` are not subject to them."""
    if "jobs_root" in payload and payload["jobs_root"] != DEFAULT_JOBS_ROOT:
        raise JobRequestError("jobs_root cannot be chosen by a request")
    # Both are stored unchecked, and a bad one would break every later listing.
    job_name, priority = payload.get("job_name", ""), payload.get("priority", 0)
    if not isinstance(job_name, str) or not _is_utf8(job_name):
        raise JobRequestError("job_name must be text")
    if not isinstance(priority, int) or isinstance(priority, bool):
        raise JobRequestError("priority must be an integer")
    if payload.get("spec_dict") is not None:
        _check_spec_paths(payload["spec_dict"])
    if payload.get("spec_path") is not None:
        path = _repo_path(payload["spec_path"], "spec_path", folder=_SPEC_FOLDER, where="inside job_runner/specs")
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise JobRequestError("spec_path is not a readable JSON file in the repository") from None
        _check_spec_paths(spec)


def _is_utf8(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:  # a lone surrogate cannot be sent back in a response
        return False
    return True


def _check_stored_job_paths(job_id: str) -> None:
    """Check a stored job's paths again right before it runs: a file may have
    been replaced by a symlink since, or the job made outside this API."""
    try:
        job = JobStore(DEFAULT_JOBS_ROOT).load_job(job_id)
    except JobStoreError:
        return  # unknown job: the handler reports it
    _check_spec_paths(job.pipeline_spec)


def get_app() -> Any:
    """Returns a FastAPI app wired to the functions above, or `None` if
    `fastapi` is not installed in this environment -- callers must check
    for `None` rather than assume the API is usable."""
    if not API_AVAILABLE:
        return None

    def _require_key(request: Request) -> None:
        try:
            check_api_access(request.headers)
        except JobApiAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    def _require_auth_on() -> None:
        if not auth_enabled():
            raise HTTPException(status_code=403, detail=f"creating jobs is refused while {JOB_API_AUTH_ENV}=false")

    def _known_job_id(job_id: str) -> str:
        # The store also accepts a path to a .json file; a URL must not.
        if not _JOB_ID_RE.fullmatch(job_id):
            raise HTTPException(status_code=404, detail="job not found")
        return job_id

    guard = [Depends(_require_key)]

    # Named functions, not lambdas: the JSON body must bind to `payload`.
    def _create(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            _check_create_request(payload)
            return create_job(payload)
        except (JobRequestError, JobStoreError, PipelineJobValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except (TypeError, ValueError):  # a spec field of the wrong JSON type
            raise HTTPException(status_code=400, detail="the request is not a valid job") from None

    def _get(job_id: str) -> dict[str, Any]:
        try:
            return get_job(_known_job_id(job_id))
        except JobStoreError:
            raise HTTPException(status_code=404, detail="job not found") from None

    def _run(job_id: str) -> dict[str, Any]:
        from workflows.report_pipeline import ReportPipelineValidationError

        try:
            _check_stored_job_paths(_known_job_id(job_id))
            return run_job(job_id)
        except JobLockError:
            raise HTTPException(status_code=409, detail="the job is already running") from None
        except JobStoreError:
            raise HTTPException(status_code=404, detail="job not found") from None
        except (JobRequestError, PipelineJobValidationError, ReportPipelineValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    # The documentation routes would answer without the key, so they are off.
    app = FastAPI(
        title="job_runner API (local dev only; X-Job-Api-Key required unless JOB_API_AUTH=false)",
        docs_url=None, redoc_url=None, openapi_url=None,
    )
    app.get("/health")(health)
    app.post("/jobs", dependencies=[*guard, Depends(_require_auth_on)])(_create)
    app.get("/jobs", dependencies=guard)(lambda status=None: list_jobs(status))
    app.get("/jobs/{job_id}", dependencies=guard)(_get)
    app.post("/jobs/{job_id}/run", dependencies=guard)(_run)
    return app


app = get_app()


def main(argv: Optional[list[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args(argv)
    if args.smoke_test:
        _ = health()
        print("job_runner_api_smoke_ok")
        return 0
    if API_AVAILABLE:
        print("FastAPI available -- run e.g. `uvicorn job_runner.api:app` (local dev; set JOB_API_KEY and "
              "send X-Job-Api-Key, or JOB_API_AUTH=false to disable the check, which also "
              "refuses POST /jobs).")
    else:
        print("FastAPI is not installed in this environment -- job_runner.api's plain functions "
              "(health/create_job/get_job/run_job/list_jobs) still work and are what tests call directly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
