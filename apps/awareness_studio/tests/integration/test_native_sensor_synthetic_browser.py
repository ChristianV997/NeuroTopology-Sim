"""Real FastAPI/Chromium test of rejection and an explicitly synthetic-only shim.

The shim is served only through this test's CDP interception. It never alters
the app or marks synthetic values measured. No real recordings are loaded.
"""
from pathlib import Path
import os
import subprocess

from .test_integrated_atlas_e2e import _live_server, _require_browser_and_node, _require_three_root, _with_adapter
from .test_unified_atlas_workstation_verify import _build_workstation_adapter


def test_native_sensor_synthetic_browser(tmp_path: Path):
    node, browser = _require_browser_and_node()
    three = _require_three_root()
    harness = Path(__file__).with_name("native_sensor_synthetic_browser.mjs")
    with _with_adapter(_build_workstation_adapter()), _live_server() as url:
        for mode in ("unmodified_rejection", "synthetic_shim"):
            result = subprocess.run(
                [node, str(harness), url, browser, three, mode, str(tmp_path)],
                text=True, capture_output=True, timeout=120, check=False,
                env={**os.environ, "NODE_NO_WARNINGS": "1"},
            )
            assert result.returncode == 0, f"{mode}: {result.stdout}\n{result.stderr}"
            assert f'"mode":"{mode}"' in result.stdout
