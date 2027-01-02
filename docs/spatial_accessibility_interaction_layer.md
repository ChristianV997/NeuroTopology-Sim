# Spatial Accessibility & Interaction Layer (Extending Draft PRs #699, #704 & #705)

> **Governance Posture:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY`  
> **Visualization Scope:** Conceptual synthetic workflow, decorative mesh, and reference-atlas controls only.  
> **Hardware Verification Status:** **No physical WebXR headset validation** and **no real screen-reader (NVDA / JAWS / VoiceOver) hardware/AT testing** have been performed (`physical_headset_validated: false`, `screen_reader_hardware_validated: false`).

## PR Ownership & Inspected Heads

| PR | Branch | Inspected Head SHA | Relationship to `#702` |
|---|---|---|---|
| `main` | `main` | `10b78e61b75386b9ad4dcd3e0eae0e6f14d8a9de` | Base commit for `#702` |
| `#699` | `codex/spatial-command-deck-20261231` (draft) | `b172548e87a72aaa645d60a42894624abb341682` | Spatial command deck & XR host (**0 overlap** with `#702`) |
| `#700` | `antigravity/spatial-dependency-engine-20261231` (draft) | `2e87f2287bb3bdf4e85684133c7c5027b2aa69fb` | Dependency graph engine (**0 overlap** with `#702`) |
| `#701` | `antigravity/scientific-viz-suite-20261231` (draft) | `08c6d5422d4b11c44b71847195a24ee9740068f1` | Scientific chart suite (**0 overlap** with `#702`) |
| `#702` | `antigravity/spatial-a11y-interaction-20261231` (draft) | *(this branch)* | **Owned:** standalone spatial accessibility, keyboard/touch, XR resilience, synthetic telemetry, and `#705` workstation hook |
| `#703` | `antigravity/command-center-e2e-20261231` (draft) | `ab274f6b692f002f93754e84bbd2e61b727fa16f` | Independent E2E verification lane (**0 overlap** with `#702`) |
| `#704` | `codex/unified-spatial-atlas-20261231` (draft) | `0b28c826f912ac493762c8b51b822c63754dd64d` | Unified 3D Atlas base (**0 overlap** with `#702`) |
| `#705` | `codex/unified-atlas-ui-integration-20270101` (draft) | `9d717ac12f8a8e1df76793955e71304d3f36d9fb` | Combined shell + research panels (`unified_spatial.*`, `unified_research_panels.mjs`, `unified_frame_shortcuts.mjs`, `sci_viz/*`, CI workflow). `#702` edits **zero** shared `#705` shell, inspector, anatomy, backend, or CI files. |

## Delta Since `#702` `9a0c450c` (For Codex Sync into `#705`)

Because `#705 @ 9d717ac1` already integrated the `9a0c450c` copies of our spatial accessibility modules, this update hardens only owned files (`spatial_*.js`, `test_spatial_*.mjs`, and this doc):

- `spatial_xr_resilience.js`: Added monotonic `sessionRequestId`, enforces a fresh `probeSupport()` -> `'ready'` check inside `enter()` before calling `xr.start()`, rejects concurrent rapid `enter()` bursts with `'busy'`, cleans up superseded/destroyed in-flight `start()` handles, and cancels stale callbacks.
- `spatial_interaction_adapter.js` & `spatial_atlas_adapter.js`: Switched XR button enabling from blocklist to strict allowlist (`!(status === 'ready' || status === 'active')`) so XR controls never enable without a fresh valid capability state.
- `spatial_a11y_preferences.js`: Fixed `applyAttributes` to fall back to `rootEl.documentElement` when given a `Document` root (fixing `#705`'s `createPreferencesController(document, ...)` so `data-a11y-reduced-motion` updates `<html>`), added `createPreferencesController(document)` unit coverage.
- `spatial_atlas_adapter.js`:
  - Hides duplicate `[data-a11y-view]` buttons and omits duplicate toolbar `Reset view` button in `workstationMode` when `#705` already renders `[data-view]` and `#reset-view`.
  - Passively hides `.nts-atlas-controls-panel` while `#research-panel` is open (via `MutationObserver` + `[data-research-view]`) without stealing `#research-panel h2` focus or overriding `#705`'s focus restoration.
  - Observes `document.documentElement[data-a11y-reduced-motion]` so `#705`'s `Reduce motion` button keeps workstation step damping synchronized automatically.
  - Validates visible/non-hidden active iframe and `contentWindow.location.origin === expectedOrigin` inside `postToActiveFrame`.
  - Adds `#threshold` input clear-sync, monotonic/expected `requestId` guard (`stale_request_id`) via `syncFromHost({ requestId, view, reducedMotion })`, and `#705`-aligned connectome provenance copy (`Declared atlas centroids... correspondence unverified`).
- `spatial_perf_telemetry.js`: Added `benchmarkSyntheticScene(...)` separating `softwareWebGLDetected`, `cpuTimingScope` (`main_thread_js_and_dom_only`), `renderTimingScope`, `xrMode`, and explicit `untestedHardware` list.
- Dedicated test expansions: `test_spatial_xr_resilience.mjs`, `test_spatial_perf_telemetry.mjs`, `test_spatial_a11y_preferences.mjs`, and `test_spatial_atlas_adapter.mjs`.

## Minimal Integration Instructions for Codex (`#705`)

Load the three remaining owned modules in `#705`'s `unified_spatial.html` (or update `#705`'s copied files from `#702`'s head):

```html
<script defer src="/static/spatial_xr_resilience.js"></script>
<script defer src="/static/spatial_perf_telemetry.js"></script>
<script defer src="/static/spatial_atlas_adapter.js"></script>
```

Wire once after DOM ready and destroy during host teardown:

```js
const workstationHook = window.NTSSpatialAtlasAdapter?.attachWorkstationHook(
  document.querySelector('main.workspace') || document.body,
  { preservePageScroll: true, autoProbeXR: true }
);
// Optional sync when host dispatches a new requestId:
workstationHook?.syncFromHost({ view, requestId });
// Teardown:
workstationHook?.destroy();
```

No duplicate shortcut dialog, duplicate `Shortcuts (?)` button, or conflicting focus-return handler is created when `attachWorkstationHook` runs inside `#705`.

## Verification Scope: Real-Browser vs. Mocked vs. Untested

| Area | Real-Browser (Headless Chrome CDP + SwiftShader WebGL2 vs `#705 @ 9d717ac1`) | Mocked Unit / Lifecycle (Node `vm` + pytest) | Untested / Excluded |
|---|---|---|---|
| No duplicate dialog/rail/reset & `#705` focus return | Yes (`dialogBackdropCount: 1`, `duplicateViewGroupHidden: true`, research & dialog focus return) | Yes | Cross-browser Firefox / Safari engines |
| Host `Reduce motion` `<html>` sync + high-contrast iframe propagation | Yes (`htmlReducedMotion: 'true'`, `hookSyncedReducedMotion: true`, iframe `data-a11y-high-contrast`) | Yes (`Document` attribute target + contrast cleanup) | OS `forced-colors` visual check |
| Keyboard `role="listbox"` picking (`anatomy` & `#705` `{label, index}` `#parcel`) + native `#part-search` | Yes (with synthetic iframe stubs) | Yes (`#threshold` clear + `stale_request_id` + opaque `'null'` origin) | Real NVDA / JAWS / VoiceOver AT speech output |
| Iframe `<canvas>` `webglcontextlost` / `webglcontextrestored`, WebXR rejection & rapid bursts | Yes (`webglcontextlost`/`restored` on same-origin iframe canvas; desktop XR `desktop_only`, `xrBtnDisabled: true`) | Yes (`idle`/revoked XR block, rapid 4x `enter()` bursts, destroyed start cleanup, `asset_missing`) | **Physical WebXR headset** & real GPU driver reset |
| Mobile `390x844` scroll safety (`touch-action: pan-y`) & >=44px targets | Yes (`touchAction: pan-y`, `minTouchBtnHeight: 44`, `0` horizontal overflow) | Yes (`preservePageScroll`, vertical swipe pass-through, `hidden` modal non-trap) | Physical touchscreen digitizer |
| Synthetic latency & software WebGL detection | Yes (`SwiftShader` WebGL2 flagged; 50 CPU filter runs; 20 synthetic rAF frames) | Yes (`benchmarkSyntheticScene` regime separation) | Dedicated hardware GPU, real recordings, CDN GLB offline |

## Automated Tests

```bash
node --test --test-timeout=10000 \
  apps/awareness_studio/tests/test_spatial_a11y_preferences.mjs \
  apps/awareness_studio/tests/test_spatial_sr_bridge.mjs \
  apps/awareness_studio/tests/test_spatial_keyboard_nav.mjs \
  apps/awareness_studio/tests/test_spatial_xr_resilience.mjs \
  apps/awareness_studio/tests/test_spatial_perf_telemetry.mjs \
  apps/awareness_studio/tests/test_spatial_interaction_adapter.mjs \
  apps/awareness_studio/tests/test_spatial_atlas_adapter.mjs

pytest apps/awareness_studio/tests/test_spatial_a11y_node_suite.py -v
```
