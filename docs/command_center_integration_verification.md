# Command Centre Integration Verification

Independent end-to-end verification suite supporting the NeuroTopology-Sim
Command Centre, Codex draft **#699** (`codex/spatial-command-deck-20261231`),
and Antigravity's separate visualization extensions (**#700** and **#701**).

This suite complements — and does not duplicate —
`apps/awareness_studio/tests/spatial_browser_smoke.mjs`, which serves mock
JSON payloads from a Node HTTP server. Instead, it boots the **actual**
FastAPI application (`awareness_studio.web.app:app`) with synthetic fixtures
from `apps/awareness_studio/tests/pages/sample_data.py` and synthetic
`NEUROTOPOLOGY_REPOSITORY_ROOT` marker directories.

## Standing and Non-Claims

- Standing remains **HOLD / CONDITIONAL**.
- `scientific_pass = false`, `asankhata_firewall_intact = true`,
  `numerical_mode = DIAGNOSTIC_FLOAT_ONLY`.
- No raw recordings, clinical claims, awakening/liberation detectors, paid
  services, or live external APIs are used.
- Code presence (`CODE_PRESENT`) never implies execution, authorization, or
  scientific validation.
- External CDN hosts requested by Atlas sub-viewer iframes are aborted during
  offline browser runs and tracked separately. Vendored CDN rendering is
  covered by `.github/workflows/page-checks.yml` (`NTS_PAGE_LIBS`).

## Files Owned

| Path | Role |
| :--- | :--- |
| `apps/awareness_studio/tests/integration/__init__.py` | Package marker. |
| `apps/awareness_studio/tests/integration/command_center_e2e_harness.mjs` | Zero-npm-dependency Node (`>= 22`) CDP harness driving real Chromium/Chrome/Edge against a real FastAPI server with `Fetch` fault injection, race control, keyboard input, viewport/theme sweeps, and optional `#700`/`#701` feature-detected checks. |
| `apps/awareness_studio/tests/integration/test_command_center_e2e.py` | Pytest orchestration running FastAPI `TestClient` contract checks (always) and real-browser E2E runs across `empty` and `populated` synthetic fixtures. |
| `apps/awareness_studio/tests/integration/compatibility_matrix.py` | Reproducible JSON + Markdown matrix builder separating real-browser coverage from TestClient, mocked probes, offline-aborted CDNs, unmounted extensions, and untested hardware/platforms. |
| `.github/workflows/command-center-e2e.yml` | Standalone, nonoverlapping CI workflow running `pytest tests/integration -v` with Playwright Chromium and `NTS_E2E_REQUIRE_BROWSER=1`. |

No production UI, backend route, existing workflow, or `#699`/`#700`/`#701`
source file is modified.

## Running Locally

From `apps/awareness_studio` in an environment with `.[web,dev]` installed
(plus Node `>= 22` and a local Chrome, Edge, or Playwright Chromium binary):

```powershell
$env:NTS_E2E_BROWSER_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$env:NTS_E2E_REQUIRE_BROWSER = "1"
$env:NTS_E2E_REPORT_DIR = "$PWD\..\..\..\outputs\command_center_e2e"
pytest tests/integration -v --tb=short
```

To combine reports from multiple browsers (for example Chrome and Edge) into
one compatibility matrix:

```powershell
python tests/integration/compatibility_matrix.py `
  --inputs path\to\chrome_empty.json path\to\chrome_populated.json path\to\edge_empty.json path\to\edge_populated.json `
  --json-out path\to\compatibility_matrix.json `
  --md-out path\to\compatibility_matrix.md
```

Without `NTS_E2E_BROWSER_BIN`, `CHROME_BIN`, or Playwright Chromium, FastAPI
`TestClient` contract tests still execute while browser E2E tests skip cleanly
unless `NTS_E2E_REQUIRE_BROWSER=1`.

## Coverage and Compatibility Matrix Semantics

| Coverage Mode | Meaning |
| :--- | :--- |
| `REAL_FASTAPI_REAL_BROWSER_CDP` | Live `uvicorn` FastAPI server + real Chrome/Edge/Chromium over DevTools Protocol. |
| `REAL_FASTAPI_TESTCLIENT` | In-process FastAPI `TestClient` checking routes, headers, MIME types, and synthetic checkout states. |
| `MOCKED_PROBE_IN_REAL_BROWSER` | Detached-container probe in a real browser (for example simulating lost WebXR capability); not physical headset testing. |
| `OFFLINE_ABORTED_EXTERNAL` | Non-loopback CDN requests aborted cleanly to preserve offline determinism. |
| `HARDWARE_GATED` | Physical WebXR headsets (`Quest`, `Vision Pro`, `OpenXR`) not tested in headless CI. |
| `CROSS_BROWSER_DEVICE` | Firefox, Safari/iOS WebKit, and Android Chrome touch hardware not yet tested. |
| `MANUAL_A11Y` | Screen-reader announcement flows (NVDA/VoiceOver) not automated here. |
| `OUT_OF_SCOPE_GOVERNANCE` | Real recordings, live LLM completions, and external paid APIs excluded by policy. |

## Extension Compatibility (`#700` and `#701`)

The harness feature-detects both complementary Antigravity drafts without
depending on them:

- **#700 (`antigravity/spatial-dependency-engine-20261231`)**: checks
  `/static/spatial_graph_extension.js`, mounts `NTSSpatialGraphExtension` in an
  isolated container, switches `workflow`/`evidence`/`computational` modes,
  verifies `HOLD` metadata preservation, checks invalid-metadata abstention, and
  destroys cleanly.
- **#701 (`antigravity/scientific-viz-suite-20261231`)**: navigates to
  `/static/sci_viz/index.html`, verifies rendered content, governance locks, and
  explicit `UNAVAILABLE` missingness markers.

When absent from the inspected checkout, both are reported explicitly as
`NOT_PRESENT_IN_CHECKOUT`.

## Recommended Integration Order

1. Merge Codex **#699** (`codex/spatial-command-deck-20261231`) after owners
   triage any defects listed in the generated compatibility matrix.
2. Merge Antigravity **#700** (`spatial_graph_extension.*`) and **#701**
   (`sci_viz/*`) independently (zero file overlap with `#699` or each other).
3. Retarget this verification PR from `codex/spatial-command-deck-20261231` to
   `main` and re-run `.github/workflows/command-center-e2e.yml` so `#699`,
   `#700`, and `#701` are exercised together on the real FastAPI app.
