"""Offline contract checks and optional real-Chrome CDP multi-viewport verification for workstation_polish."""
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


def test_workstation_polish_assets_serve_and_enforce_governance():
    client = TestClient(app)
    for rel in (
        "/static/workstation_polish/workstation_polish.css",
        "/static/workstation_polish/workstation_polish.mjs",
    ):
        resp = client.get(rel)
        assert resp.status_code == 200, f"{rel} returned {resp.status_code}"
        assert "Authorization" not in resp.text
        assert "Bearer " not in resp.text
        assert "OPENAI_API_KEY" not in resp.text
        assert "ANTHROPIC_API_KEY" not in resp.text
        assert "HOLD / CONDITIONAL" in resp.text
        assert "DIAGNOSTIC_FLOAT_ONLY" in resp.text

    css = (_STATIC_DIR / "workstation_polish" / "workstation_polish.css").read_text(encoding="utf-8")
    assert "http://" not in css.lower() and "https://" not in css.lower()
    assert "@import" not in css.lower()
    assert "max-width: 1024px" in css
    assert "max-width: 680px" in css
    assert "prefers-reduced-motion: reduce" in css
    assert 'data-value-state="missing"' in css
    assert 'data-value-state="zero"' in css
    assert ".nts-wp-resizer" in css
    assert 'data-wp-eeg-legend="visible"' in css

    mjs = (_STATIC_DIR / "workstation_polish" / "workstation_polish.mjs").read_text(encoding="utf-8")
    assert "scientific_pass: false" in mjs
    assert "asankhata_firewall_intact: true" in mjs
    assert "mountWorkstationPolish" in mjs


def test_workstation_polish_node_unit_contracts():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for workstation_polish Node unit tests")
    result = subprocess.run(
        [node, "--test", "--test-timeout=10000", str(_TEST_DIR / "test_workstation_polish.mjs")],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, f"workstation_polish Node unit tests failed:\n{result.stdout}\n{result.stderr}"


def test_workstation_polish_browser_desktop_tablet_mobile_and_reduced_motion(tmp_path: Path):
    chrome_bin = os.getenv("CHROME_BIN") or os.getenv("NTS_E2E_BROWSER_BIN")
    three_root = os.getenv("NTS_THREE_ROOT") or os.getenv("NTS_E2E_THREE_ROOT")
    require_browser = os.getenv("NTS_POLISH_REQUIRE_BROWSER") == "1"
    node = shutil.which("node")
    if not (node and chrome_bin and Path(chrome_bin).is_file() and three_root and Path(three_root).is_dir()):
        if require_browser:
            pytest.fail("NTS_POLISH_REQUIRE_BROWSER=1 set, but CHROME_BIN / NTS_THREE_ROOT / node unavailable")
        pytest.skip("Set CHROME_BIN and NTS_THREE_ROOT (with local three@0.166.1) to run real-browser multi-viewport verification")

    shots_dir = Path(os.getenv("NTS_POLISH_SHOTS_DIR") or (tmp_path / "polish_shots"))
    shots_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["CHROME_BIN"] = str(chrome_bin)
    env["NTS_THREE_ROOT"] = str(three_root)
    env["NTS_POLISH_SHOTS_DIR"] = str(shots_dir)
    result = subprocess.run(
        [node, str(_TEST_DIR / "workstation_polish_browser_check.mjs")],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        check=False,
    )
    assert result.returncode == 0, f"Real-browser workstation polish check failed:\n{result.stdout}\n{result.stderr}"
    for filename in (
        "before_desktop_1440x900.png",
        "before_desktop_1280x800.png",
        "before_mobile_390x844.png",
        "after_desktop_1440x900_anatomy.png",
        "after_desktop_1440x900_eeg_native.png",
        "after_desktop_1440x900_eeg_template.png",
        "after_desktop_1440x900_mapper.png",
        "after_desktop_1280x800_connectome.png",
        "after_tablet_900x800.png",
        "after_mobile_390x844.png",
    ):
        shot = shots_dir / filename
        assert shot.is_file() and shot.stat().st_size > 1000, f"Missing or empty screenshot {filename}"
