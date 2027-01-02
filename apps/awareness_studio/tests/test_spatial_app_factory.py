import hashlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient

from awareness_studio.web.app import app, create_app


def test_factory_preserves_lifespan_handlers_and_static(monkeypatch):
    events = []

    @asynccontextmanager
    async def lifespan(original):
        events.append(("start", original is app))
        try:
            yield {"synthetic_state": "active"}
        finally:
            events.append(("stop", original is app))

    monkeypatch.setattr(app.router, "lifespan_context", lifespan)
    for instance in (app, create_app()):
        with TestClient(instance) as client:
            assert events[-1][0] == "start"
            assert client.get("/health").status_code == 200
            assert client.get("/static/").status_code in (200, 404, 405)
        assert events[-1][0] == "stop"
    assert [e[0] for e in events] == ["start", "stop", "start", "stop"]


def test_factory_preserves_startup_shutdown_and_exception_handlers(monkeypatch):
    from starlette.exceptions import HTTPException
    from fastapi.responses import JSONResponse

    events = []
    monkeypatch.setattr(app.router, "on_startup", [lambda: events.append("start")])
    monkeypatch.setattr(app.router, "on_shutdown", [lambda: events.append("stop")])

    async def handle(request, exc):
        return JSONResponse({"custom": True}, status_code=418)

    monkeypatch.setitem(app.exception_handlers, HTTPException, handle)
    monkeypatch.setattr(app, "middleware_stack", None)
    for instance in (app, create_app()):
        with TestClient(instance) as client:
            assert events[-1] == "start"
            assert client.get("/missing-synthetic-route").json() == {"custom": True}
        assert events[-1] == "stop"


def test_default_app_and_factory_have_no_spatial_routes():
    for instance in (app, create_app()):
        with TestClient(instance) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/spatial-evidence/v1/volume/ds000245/sub-01/ses-01/manifest").status_code == 404
        assert not any(getattr(r, "path", "").startswith("/spatial-evidence/") for r in instance.routes)
    with pytest.raises(ValueError):
        create_app(spatial_authorize=lambda *args: True)


def test_injected_app_isolated_authorization_identity_and_cache():
    identity = dict(dataset="ds000245", subjectId="sub-01", sessionId="ses-01",
                    sourceId="fixture", nativeSpaceId="native-01", valueUnit="arbitrary")
    data = b"synthetic-only"
    binding = dict(identity=identity, sha256=hashlib.sha256(data).hexdigest())
    calls = []

    def authorize(request, kind, selection):
        return request.headers.get("x-test") == "allowed"

    def provider(kind, selection):
        calls.append(selection)
        if kind == "volume" and selection == {k: identity[k] for k in ("dataset", "subjectId", "sessionId")}:
            return dict(identity=identity, sourceBinding=binding, bytes=data)
        return None

    instance = create_app(spatial_authorize=authorize, spatial_provider=provider)
    url = "/spatial-evidence/v1/volume/ds000245/sub-01/ses-01"
    with TestClient(instance) as client:
        assert client.get("/health").status_code == 200
        assert client.get(url + "/manifest").status_code == 403
        assert calls == []
        headers = {"x-test": "allowed"}
        response = client.get(url + "/manifest", headers=headers)
        assert response.status_code == 200
        assert response.json()["identity"] == identity
        assert "no-store" in response.headers["cache-control"]
        assert client.get(url + "/bytes", headers=headers).content == data
        def fetch_allowed(_):
            return client.get(url + "/manifest", headers=headers)
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(fetch_allowed, range(8)))
        assert all(r.status_code == 200 and "no-store" in r.headers["cache-control"] for r in responses)
        assert client.get(url.replace("ses-01", "ses-02") + "/manifest", headers=headers).status_code == 404
        assert client.get(url + "/manifest").status_code == 403
    with TestClient(app) as default_client:
        assert default_client.get(url + "/manifest", headers={"x-test": "allowed"}).status_code == 404
