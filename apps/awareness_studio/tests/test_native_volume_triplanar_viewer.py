"""Offline contract checks and optional real-Chrome CDP verification for native_volume_viewer."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

from fastapi.testclient import TestClient
import pytest

from awareness_studio.web.app import app

_STATIC_DIR = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"
_TEST_DIR = Path(__file__).resolve().parent


def test_triplanar_viewer_assets_serve_cleanly_and_enforce_governance():
    client = TestClient(app)
    for rel in (
        "/static/native_volume_viewer/triplanar_viewer.mjs",
        "/static/native_volume_viewer/triplanar_viewer.css",
    ):
        resp = client.get(rel)
        assert resp.status_code == 200, f"{rel} returned {resp.status_code}"
        assert "Authorization" not in resp.text
        assert "Bearer " not in resp.text
        assert "OPENAI_API_KEY" not in resp.text
        assert "ANTHROPIC_API_KEY" not in resp.text
        assert "HOLD / CONDITIONAL" in resp.text
        assert "DIAGNOSTIC_FLOAT_ONLY" in resp.text

    css = (_STATIC_DIR / "native_volume_viewer" / "triplanar_viewer.css").read_text(encoding="utf-8")
    assert "http://" not in css.lower() and "https://" not in css.lower()
    assert "@import" not in css.lower()
    assert 'data-voxel-state="zero"' in css
    assert 'data-voxel-state="missing"' in css
    assert 'data-voxel-state="masked"' in css
    assert "prefers-reduced-motion: reduce" in css

    mjs = (_STATIC_DIR / "native_volume_viewer" / "triplanar_viewer.mjs").read_text(encoding="utf-8")
    assert "scientific_pass: false" in mjs
    assert "asankhata_firewall_intact: true" in mjs
    assert "anatomical_registration_verified: false" in mjs
    assert "ALIGNMENT_MODE = 'voxel-aligned'" in mjs
    assert "from '../native_volume/adapter.mjs'" in mjs
    assert "mountTriplanarNativeVolume" in mjs


def test_triplanar_viewer_node_unit_suite():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for triplanar viewer Node unit tests")
    result = subprocess.run(
        [
            node,
            "--test",
            "--test-timeout=10000",
            str(_TEST_DIR / "test_native_volume_triplanar_viewer.mjs"),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, f"Triplanar viewer Node tests failed:\n{result.stdout}\n{result.stderr}"


def test_triplanar_viewer_real_chrome_browser(tmp_path: Path):
    chrome_bin = os.getenv("CHROME_BIN") or os.getenv("NTS_E2E_BROWSER_BIN")
    require_browser = os.getenv("NTS_NV_REQUIRE_BROWSER") == "1"
    node = shutil.which("node")
    if not (node and chrome_bin and Path(chrome_bin).is_file()):
        if require_browser:
            pytest.fail("NTS_NV_REQUIRE_BROWSER=1 set, but CHROME_BIN or node is unavailable")
        pytest.skip("Set CHROME_BIN to run real-Chrome triplanar native volume browser verification")

    shots_dir = Path(os.getenv("NTS_NV_SHOTS_DIR") or (tmp_path / "nv_triplanar_shots"))
    shots_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["CHROME_BIN"] = str(chrome_bin)
    env["NTS_NV_SHOTS_DIR"] = str(shots_dir)
    result = subprocess.run(
        [node, str(_TEST_DIR / "native_volume_triplanar_browser_check.mjs")],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        check=False,
    )
    assert result.returncode == 0, f"Real-Chrome triplanar browser check failed:\n{result.stdout}\n{result.stderr}"
    for filename in (
        "triplanar_desktop_aniso_zero.png",
        "triplanar_desktop_oblique_reflected.png",
        "triplanar_mobile_390x844.png",
    ):
        shot = shots_dir / filename
        assert shot.is_file() and shot.stat().st_size > 1000, f"Missing or empty screenshot {filename}"
