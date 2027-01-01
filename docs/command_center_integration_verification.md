# Command Centre & Unified Spatial Atlas Integration Verification

Independent end-to-end verification suite supporting the NeuroTopology-Sim
Command Centre across Codex drafts **#699** (`codex/spatial-command-deck-20261231`)
and **#704** (`codex/unified-spatial-atlas-20261231`), and Antigravity's
complementary extensions **#700** (`spatial-dependency-engine`), **#701**
(`scientific-viz-suite`), and **#702** (`spatial-a11y-interaction`).

This suite complements — and does not duplicate — `spatial_browser_smoke.mjs`
and `unified_spatial_browser_smoke.mjs` (both of which use mock Node HTTP
servers). It boots the **actual** FastAPI application
(`awareness_studio.web.app:app`) with synthetic fixtures derived from
`apps/awareness_studio/tests/pages/sample_data.py` and synthetic
`NEUROTOPOLOGY_REPOSITORY_ROOT` marker directories.

## Standing and Non-Claims

- Standing remains **HOLD / CONDITIONAL**.
- `scientific_pass = false`, `asankhata_firewall_intact = true`,
  `numerical_mode = DIAGNOSTIC_FLOAT_ONLY`.
- No raw brain recordings, clinical claims, awakening/liberation detectors,
  paid services, or live external APIs are used.
- `CODE_PRESENT` never implies execution, authorization, or scientific
  validation.
- Unwired extensions are reported explicitly as `UNWIRED` (never silently
  marked wired or skipped as green).

## Files Owned

| Path | Role |
| :--- | :--- |
| `apps/awareness_studio/tests/integration/__init__.py` | Package marker. |
| `apps/awareness_studio/tests/integration/command_center_e2e_harness.mjs` | Zero-npm-dep Node (`>= 22`) CDP harness for Command Centre (`#699` + shell): assets/MIME, all 7 views + sub-routes, rapid switching, fault/recovery (`503`/abort/malformed/XSS), stale-response races, 56 desktop/mobile×theme×workspace checks, keyboard/focus/reduced-motion, and feature-detected extension checks. |
| `apps/awareness_studio/tests/integration/unified_atlas_e2e_harness.mjs` | Zero-npm-dep Node (`>= 22`) CDP harness for `#704` Unified Spatial Atlas (`anatomy`, `eeg`, `connectome`, `topology`, `mapper`), missing-band/missing-condition abstention, same-origin `postMessage` boundaries, malformed/aborted exports, offline blocked-CDN mode, mocked WebGL-unavailable mode, opt-in pinned `three@0.166.1` 3D WebGL mode, and live interactive `#700`/`#701`/`#702` probes (including programmatic SVG `getBBox()` clipping checks). |
| `apps/awareness_studio/tests/integration/test_command_center_e2e.py` | Pytest suite for FastAPI `TestClient` contracts (always) and real-browser Command Centre runs. |
| `apps/awareness_studio/tests/integration/test_unified_spatial_e2e.py` | Pytest suite for `#704` Unified Spatial Atlas + `#700`/`#701`/`#702` interactive probes (skips cleanly if `#704` is absent unless `NTS_E2E_REQUIRE_UNIFIED_ATLAS=1`). |
| `apps/awareness_studio/tests/integration/compatibility_matrix.py` | Reproducible JSON + Markdown matrix builder (`v2`) with PR SHA provenance, coverage-mode separation, `UNWIRED` status, and severity-sorted defect ledger. |
| `.github/workflows/command-center-e2e.yml` | Standalone, nonoverlapping CI workflow running `pytest tests/integration -v` offline by default with an optional `workflow_dispatch` `allow_cdn_3d` input. |

No production UI, backend route, existing workflow, or source PR file is
modified.

## Running Locally

From `apps/awareness_studio` with `.[web,dev]` installed, Node `>= 22`, and a
local Chrome, Edge, or Playwright Chromium binary:

```powershell
# Offline deterministic mode (default CI behavior; blocks external CDNs)
$env:NTS_E2E_BROWSER_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$env:NTS_E2E_REQUIRE_BROWSER = "1"
$env:NTS_E2E_REPORT_DIR = "$PWD\..\..\..\outputs\command_center_e2e"
pytest tests/integration -v --tb=short

# Opt-in real 3D WebGL mode using pinned jsDelivr three@0.166.1 (or set NTS_E2E_CDN_LIBS)
$env:NTS_E2E_ALLOW_CDN = "1"
pytest tests/integration/test_unified_spatial_e2e.py -v --tb=short
```

Combine multiple JSON reports (Command Centre + Unified Atlas, Chrome + Edge)
with PR provenance:

```powershell
python tests/integration/compatibility_matrix.py `
  --inputs report_empty.json report_populated.json atlas_offline_blocked_cdn.json atlas_webgl_disabled.json atlas_3d_populated.json atlas_3d_empty.json `
  --pr-provenance-json pr_provenance.json `
  --api-status PASS `
  --json-out compatibility_matrix.json `
  --md-out compatibility_matrix.md
```

## Coverage Modes

| Coverage Mode | Meaning |
| :--- | :--- |
| `REAL_FASTAPI_REAL_BROWSER_CDP` | Live `uvicorn` FastAPI + real Blink browser over CDP (Command Centre views). |
| `REAL_FASTAPI_REAL_BROWSER_CDP_WEBGL_3D` | Live `uvicorn` FastAPI + real browser + real `brain.glb` / `fsaverage5_pial.json` + pinned `three@0.166.1` (either `NTS_E2E_CDN_LIBS` or opt-in `NTS_E2E_ALLOW_CDN=1`). |
| `REAL_FASTAPI_REAL_BROWSER_CDP_OFFLINE` | Live `uvicorn` FastAPI + real browser with all non-loopback CDN URLs aborted. |
| `MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER` | Real browser with `HTMLCanvasElement.prototype.getContext` returning `null` for WebGL contexts. |
| `MOCKED_PROBE_IN_REAL_BROWSER` | Detached-container probe (e.g., lost WebXR capability); not physical headset validation. |
| `REAL_FASTAPI_TESTCLIENT` | In-process FastAPI `TestClient` contract verification. |
| `REAL_BROWSER_EXTENSION_CHECK` | Live browser check reporting `WIRED` vs `UNWIRED` integration status. |
| `HARDWARE_GATED` / `CROSS_BROWSER_DEVICE` / `MANUAL_A11Y` | Explicitly unverified physical headsets, Firefox/Safari/Android touch, and screen readers. |

## Recommended Integration Order

1. Merge Codex **#699** after owner triage of workflow-schema, overview-contract, XR-unlock, `aria-current`, and favicon defects.
2. Merge Codex **#704** (stacked on `#699`; zero conflict with `#700`–`#703`).
3. Merge Antigravity **#700**, **#701**, and **#702** independently (zero file overlap; `#700`/`#701`/`#702` stay `UNWIRED` in `command_center.html` until a dedicated wiring PR mounts them; `#702` also awaits optional `viewport.orbitBy` on `#699`).
4. Retarget PR **#703** to `main` and re-run `Command Centre E2E` (including manual `allow_cdn_3d=true` run) against the merged stack.
