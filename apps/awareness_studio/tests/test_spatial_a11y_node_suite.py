"""Run standalone spatial accessibility/interaction Node tests and static contract checks."""
from pathlib import Path
import shutil
import subprocess

import pytest

_STATIC_DIR = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"
_TEST_DIR = Path(__file__).resolve().parent

_ASSETS = (
    "spatial_a11y_preferences.js",
    "spatial_sr_bridge.js",
    "spatial_keyboard_nav.js",
    "spatial_xr_resilience.js",
    "spatial_perf_telemetry.js",
    "spatial_interaction_adapter.js",
    "spatial_atlas_adapter.js",
    "spatial_interaction_a11y.css",
)


def test_spatial_a11y_assets_preserve_governance_and_media_queries():
    for name in _ASSETS:
        assert (_STATIC_DIR / name).is_file(), f"Missing standalone asset: {name}"

    adapter_src = (_STATIC_DIR / "spatial_interaction_adapter.js").read_text(encoding="utf-8")
    assert "HOLD / CONDITIONAL" in adapter_src
    assert "scientific_pass: false" in adapter_src
    assert "asankhata_firewall_intact: true" in adapter_src
    assert "DIAGNOSTIC_FLOAT_ONLY" in adapter_src
    assert "physical_headset_validated: false" in adapter_src

    atlas_src = (_STATIC_DIR / "spatial_atlas_adapter.js").read_text(encoding="utf-8")
    assert "HOLD / CONDITIONAL" in atlas_src
    assert "scientific_pass: false" in atlas_src
    assert "asankhata_firewall_intact: true" in atlas_src
    assert "DIAGNOSTIC_FLOAT_ONLY" in atlas_src
    assert "physical_headset_validated: false" in atlas_src
    assert "screen_reader_hardware_validated: false" in atlas_src
    assert "attachWorkstationHook" in atlas_src

    perf_src = (_STATIC_DIR / "spatial_perf_telemetry.js").read_text(encoding="utf-8")
    assert "HOLD / CONDITIONAL" in perf_src
    assert "physical_headset_validated: false" in perf_src
    assert "screen_reader_hardware_validated: false" in perf_src

    xr_src = (_STATIC_DIR / "spatial_xr_resilience.js").read_text(encoding="utf-8")
    assert "recheckSupport" in xr_src
    assert "probeGeneration" in xr_src
    assert "'rechecking'" in xr_src

    css = (_STATIC_DIR / "spatial_interaction_a11y.css").read_text(encoding="utf-8")
    for token in ("prefers-reduced-motion", "prefers-contrast: more", "forced-colors: active", "min-height: 44px"):
        assert token in css, f"Missing accessibility CSS rule: {token}"


def test_spatial_a11y_node_contracts():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for spatial accessibility UI contract tests")
    files = [
        _TEST_DIR / name
        for name in (
            "test_spatial_a11y_preferences.mjs",
            "test_spatial_sr_bridge.mjs",
            "test_spatial_keyboard_nav.mjs",
            "test_spatial_xr_resilience.mjs",
            "test_spatial_perf_telemetry.mjs",
            "test_spatial_interaction_adapter.mjs",
            "test_spatial_atlas_adapter.mjs",
        )
    ]
    result = subprocess.run(
        [node, "--test", "--test-timeout=10000", *map(str, files)],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert result.returncode == 0, f"Spatial a11y Node contracts failed:\n{result.stdout}\n{result.stderr}"
