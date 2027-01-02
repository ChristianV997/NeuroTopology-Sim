# Integrated Unified 3D Atlas E2E Verification (#705)

## Failure-path integration (#740 / #742)

The connectome viewport suspends its render loop on context loss and resumes only after the context is restored. The embedded EEG viewer does not request unrelated fMRI exports; other optional embedded requests have a bounded timeout and remain unavailable on failure. Required EEG and template requests still fail closed. Synthetic lifecycle tests do not establish physical GPU recovery. Run #742's separate browser harness against the integrated head when reviewing it; its original base predates these fixes.

**Standing:** `HOLD / CONDITIONAL` | `scientific_pass=false` | `asankhata_firewall_intact=true` | `DIAGNOSTIC_FLOAT_ONLY`

## Purpose

This document describes the independent FastAPI + Chromium/Chrome/Edge CDP integration harness for the `#705` Unified 3D Atlas (`apps/awareness_studio/tests/integration/`). It complements the lightweight Node fixture check in `apps/awareness_studio/tests/unified_spatial_browser_smoke.mjs` without modifying shared `#705` application code or `.github/workflows/unified-atlas-browser.yml`.

All checks run against **synthetic in-memory fixtures** or legacy `sample_data.py` abstention fixtures. No raw EEG/MRI/MEG participant recordings, live external APIs, or paid services are used, and browser UI readiness checks never imply neuroscientific, phenomenological, or clinical validation.

## Requirements Enforced

1. **No Silent Skip on Integrated Mounts:** `integrated_atlas_e2e_harness.mjs` asserts that `#700` (`[data-research-view="dependencies"]`), `#701` (`[data-research-view="measurements"]`, `#atlas-scientific-inspector`), `#702` (`Keyboard shortcuts`, `Reduce motion`), and `#704`/`#705` (`#parcel`, `/static/unified_spatial.html`) are mounted and interactive.
2. **Deterministic Local Three.js Asset:** Required runs use `--three-root` (`NTS_E2E_THREE_ROOT`) pointing to a local pinned `three@0.166.1` install (`npm install --no-save --ignore-scripts three@0.166.1`). All other non-loopback network requests are blocked via CDP `Fetch`, ensuring zero live external traffic.
3. **Explicit Coverage Mode Separation:**
   - `REAL_FASTAPI_REAL_BROWSER_CDP_LOCAL_3D`: Real `uvicorn` FastAPI + real Chrome/Edge/Chromium rendering Three.js from local `three@0.166.1`.
   - `SOFTWARE_RENDERING_IN_REAL_BROWSER`: Distinguishes headless ANGLE/SwiftShader software WebGL inside a real browser from physical discrete/mobile GPU rendering.
   - `REAL_FASTAPI_REAL_BROWSER_CDP_BLOCKED_CDN`: Real `uvicorn` FastAPI + real browser with all external CDN URLs blocked (`--block-cdn`).
   - `MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER`: Real browser with `HTMLCanvasElement.prototype.getContext` returning `null` for WebGL contexts (`--webgl-disabled`).
   - `MOCKED_PROBE_IN_REAL_BROWSER` / `HARDWARE_GATED`: `NTSSpatialXR` rejection tests and unverified physical VR headsets, GPU hardware drivers, external displays, screen readers, and non-Blink engines (Firefox/Safari).
4. **Abstention, Schema & Screenshot Layout Checks:**
   - `#705` `sub-02` EEG missing `beta` band, contradictory `coordinate_frame`, and mismatched cross-subject Schaefer-100 parcel ordering abstain cleanly without fabricated measurement rows.
   - Real repository `sample_data.py` / missing artifacts abstain cleanly rather than inventing cross-dataset links.
   - Stale `postMessage` frames, out-of-order `/command-center/research-workflow` races, HTTP `500`/`503` network errors, native-input shortcut suppression, and malformed overview/workflow/connectome envelopes are tested.
   - Screenshot-based layout checks inspect long single-token identifiers (`Range.getClientRects()` & `.sv-inspector-kv dd` width), SVG `getBBox()` bounds, and desktop/tablet/mobile (`1440`/`1024`/`390`) horizontal clipping.

## Local Execution

```bash
npm --prefix /tmp/nts-three install --no-save --ignore-scripts three@0.166.1
NTS_E2E_REQUIRE_BROWSER=1 \
NTS_E2E_THREE_ROOT=/tmp/nts-three/node_modules/three \
NTS_E2E_ARTIFACTS_DIR=/tmp/nts-e2e-artifacts \
pytest apps/awareness_studio/tests/integration -v --tb=short
```

## Workstation Failure-Path Coverage (`#740`)

`test_workstation_failure_paths_e2e.py` / `workstation_failure_paths_harness.mjs` adds non-duplicate failure-path verification on top of `#740` (without modifying `#707` or shared production files). Note: `#740` already includes a passing 6/6 synthetic Chromium suite and real-frame parcel mismatch regression; those checks are referenced rather than duplicated here.

1. **Genuine WebGL Context Loss, Restoration & Lifecycle:** Retains `WEBGL_lose_context` *before* calling `loseContext()` (extensions return `null` while lost), forbids synthetic event fallback (`syntheticFallbackUsed: false`), reports `unsupported_webgl_lose_context` explicitly if unavailable, awaits `isTrusted === true` `webglcontextlost` / `webglcontextrestored` events with `gl.isContextLost()` assertions, and exercises 2 consecutive loss/restore cycles, loss during connectome animation, view navigation during loss, and frame-replacement cleanup (`connectome` -> `eeg` -> `connectome`).
2. **Failed GLB & Manifest Loads:** Injects HTTP `404` and tampered-digest responses for `/static/anatomy/manifest.json` and HTTP `500` for `/static/anatomy/brain.glb`, verifying truthful `#anatomy-context-status` messages, disabled `#anatomy-audit` when unverified, and zero fabricated structure entries.
3. **Rapid Switching, Stale Held Responses & Selection Clearing:** Holds an in-flight connectome payload across rapid view/subject/condition switches and verifies stale data never pollutes `#selection`, `#measurements`, or `#atlas-scientific-inspector`.
4. **Accessibility Host & Provenance States:** Confirms `#atlas-accessibility-host` renders companion controls without hijacking host `[data-view]` navigation, and verifies `UNAVAILABLE`, `PROVENANCE CONFLICT`, and `IDENTITY CONFLICT` inspector states.
5. **Narrow/Mobile Layout & Long-Label Wrapping:** Captures `740-narrow-768.png` and `740-narrow-390.png`, checks horizontal overflow, and verifies `#atlas-scientific-inspector .sv-inspector-kv dd` single-token wrapping.
6. **Structured Console & Runtime Attribution:** Attributes every `Log.entryAdded` and `Runtime.exceptionThrown` event to `{ phase, frame, url, source, text, classification }`, strictly separating `intentional_fault_injection` (404/500/503 inside fault phases), `known_shell_favicon_404`, `expected_webgl_context_loss`, `webgl_restore_exception`, and `unexpected`.

**Hardware Limitation Note:** Headless Chromium/Chrome runs use ANGLE/SwiftShader software WebGL (`softwareRendering=true`), which does not validate discrete/mobile GPU drivers, physical WebXR headsets (Quest/Vision Pro/OpenXR), screen readers (NVDA/VoiceOver/TalkBack), raw participant recordings, or Gecko/WebKit engines.
