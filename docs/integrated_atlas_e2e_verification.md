# Integrated Unified 3D Atlas E2E Verification (#705)

**Standing:** `HOLD / CONDITIONAL` | `scientific_pass=false` | `asankhata_firewall_intact=true` | `DIAGNOSTIC_FLOAT_ONLY`

## Purpose

This document describes the independent FastAPI + Chromium/Chrome/Edge CDP integration harness for the `#705` Unified 3D Atlas (`apps/awareness_studio/tests/integration/`). It complements the lightweight Node fixture check in `apps/awareness_studio/tests/unified_spatial_browser_smoke.mjs` without modifying shared `#705` application code or `.github/workflows/unified-atlas-browser.yml`.

All checks run against **synthetic in-memory fixtures** or legacy `sample_data.py` abstention fixtures. No raw EEG/MRI/MEG participant recordings, live external APIs, or paid services are used, and browser UI readiness checks never imply neuroscientific, phenomenological, or clinical validation.

## Requirements Enforced

1. **No Silent Skip on Integrated Mounts:** `integrated_atlas_e2e_harness.mjs` asserts that `#700` (`[data-research-view="dependencies"]`), `#701` (`[data-research-view="measurements"]`, `#atlas-scientific-inspector`), `#702` (`Keyboard shortcuts`, `Reduce motion`), and `#704`/`#705` (`#parcel`, `/static/unified_spatial.html`) are mounted and interactive.
2. **Deterministic Local Three.js Asset:** Required runs use `--three-root` (`NTS_E2E_THREE_ROOT`) pointing to a local pinned `three@0.166.1` install (`npm install --no-save --ignore-scripts three@0.166.1`). All other non-loopback network requests are blocked via CDP `Fetch`, ensuring zero live external traffic.
3. **Explicit Coverage Mode Separation:**
   - `REAL_FASTAPI_REAL_BROWSER_CDP_LOCAL_3D`: Real `uvicorn` FastAPI + real Chrome/Edge/Chromium rendering Three.js from local `three@0.166.1`.
   - `REAL_FASTAPI_REAL_BROWSER_CDP_BLOCKED_CDN`: Real `uvicorn` FastAPI + real browser with all external CDN URLs blocked (`--block-cdn`).
   - `MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER`: Real browser with `HTMLCanvasElement.prototype.getContext` returning `null` for WebGL contexts (`--webgl-disabled`).
   - `MOCKED_PROBE_ONLY` / `UNTESTED_PHYSICAL_HARDWARE`: `NTSSpatialXR` rejection tests and unverified physical VR headsets, external displays, screen readers, and non-Blink engines (Firefox/Safari).
4. **Abstention & Schema Contracts Tested:**
   - `#705` `sub-02` EEG missing `beta` band abstains cleanly without fabricated measurement rows.
   - Real repository `sample_data.py` (3 connectome centroids; unbound EEG without `subject_id` / `coordinate_frame`) abstains cleanly rather than inventing cross-dataset links.
   - Stale `postMessage` frames, out-of-order `/command-center/research-workflow` races, and malformed overview/workflow/connectome envelopes are rejected.

## Local Execution

```bash
npm --prefix /tmp/nts-three install --no-save --ignore-scripts three@0.166.1
NTS_E2E_REQUIRE_BROWSER=1 \
NTS_E2E_THREE_ROOT=/tmp/nts-three/node_modules/three \
NTS_E2E_ARTIFACTS_DIR=/tmp/nts-e2e-artifacts \
pytest apps/awareness_studio/tests/integration -v --tb=short
```
