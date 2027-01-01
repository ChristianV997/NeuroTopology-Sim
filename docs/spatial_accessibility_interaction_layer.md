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
| `#705` | `codex/unified-atlas-ui-integration-20270101` (draft) | `fede05d16c73ed4611d6d49f249fad5030265ca2` | Combined shell + research panels (`unified_spatial.*`, `unified_research_panels.mjs`, `unified_frame_shortcuts.mjs`, `sci_viz/*`, CI workflow). `#702` edits **zero** shared shell/inspector/backend/CI files. |

## Owned Standalone Modules (`apps/awareness_studio/src/awareness_studio/web/static/`)

| File | Global | Purpose |
|---|---|---|
| `spatial_a11y_preferences.js` | `window.NTSSpatialA11yPrefs` | `prefers-reduced-motion`, `prefers-contrast`, `forced-colors`, `pointer: coarse` tracking + overrides, focus save/restore/trap (skips trapping on `hidden` containers), touch pinch-zoom & pan (`preservePageScroll` uses `touch-action: pan-y pinch-zoom` and lets single-finger vertical swipes scroll naturally; ignores `INPUT`/`SELECT`/`TEXTAREA`/`BUTTON`/`A`/`IFRAME`/`SUMMARY` and `slider`/`listbox`/`option`/`textbox`/`searchbox`; clears pointers on `pointercancel`/`lostpointercapture`/`blur`/`visibilitychange`) |
| `spatial_sr_bridge.js` | `window.NTSSpatialSRBridge` | Bounded live announcer (`maxLength: 240`, per-category cooldowns for `orbit`/`slider`/`telemetry`, sliding-window polite burst cap `maxPerWindow: 12 / 2000ms` with unthrottled `assertive` bypass for critical failures, duplicate zero-width re-announce, `getStats()`, `getHistory()`) + semantic `role="listbox"` stage selector |
| `spatial_keyboard_nav.js` | `window.NTSSpatialKeyboardNav` | Keyboard navigation, `shouldYieldToNativeControl(event)` / `isEditableTarget(target, event)` with Shadow DOM `composedPath()` inspection (`INPUT`, `TEXTAREA`, `SELECT`, `IFRAME`, `OBJECT`, `EMBED`, `SUMMARY`, `contenteditable`, ARIA interactive roles, `defaultPrevented`, `isComposing`, `Ctrl`/`Meta`/`Alt`), `bindIframeKeyBridge(...)` with same-origin + opaque-`'null'` guards, and focus-trapped shortcut dialog |
| `spatial_xr_resilience.js` | `window.NTSSpatialXRResilience` | Explicit WebXR state machine (`idle`, `checking`, `rechecking`, `desktop_only`, `ready`, `requesting`, `active`, `ending`, `error`), monotonic `probeGeneration`, `recheckSupport(...)` after session end/cancel/error, user-gesture guard, and `webglcontextlost`/`webglcontextrestored` handling |
| `spatial_perf_telemetry.js` | `window.NTSSpatialPerfTelemetry` | `probeHardwareCapabilities(...)` (WebGL2/WebGL1 + `WEBGL_debug_renderer_info` software rasterizer detection with explicit `WEBGL_lose_context` cleanup, honest `unsupportedFeatures` list), `measureInteractionLatency(...)`, and `measureRenderLoop(...)` on synthetic scenes only |
| `spatial_interaction_adapter.js` | `window.NTSSpatialInteractionAdapter` | Non-destructive composer for `#699` spatial command deck (XR button stays disabled during `checking` and `rechecking`) |
| `spatial_atlas_adapter.js` | `window.NTSSpatialAtlasAdapter` | Unified Atlas companion & **small `#705` workstation hook (`attachWorkstationHook`)**: auto-defers focus return (`useHostFocusReturn`) & shortcut dialog (`useHostShortcutDialog`) & host motion button (`useHostMotionControl`) when `#705` is present so zero duplicate dialogs/listeners are created; provides accessible structure & `#705`-indexed `{label, index}` connectome parcel `role="listbox"` pickers + explicit clear (`selectParcel: null`), accessible 3D camera preset/orbit/zoom buttons, condition-scoped EEG missing-band abstention, symmetric same-origin `event.source` + `expectedOrigin` (rejects opaque `'null'`) iframe validation, per-iframe `<canvas>` `webglcontextlost`/`webglcontextrestored` resilience, high-contrast iframe CSS sync, and synthetic telemetry readout |
| `spatial_interaction_a11y.css` | — | Scoped `.nts-a11y-layer` / `.nts-atlas-a11y` styles (`touch-action: pan-y`, `overscroll-behavior: auto`, small-screen `@media (max-width: 950px)` / `(max-width: 640px)` wrap with `>= 44px` hit targets, high contrast, forced colors, reduced motion) |

## Small Adapter Hook for Codex (`#705`)

Because `#705`'s `unified_research_panels.mjs` already integrates focus-return (`returnToView` -> `invoker.focus()`), the shortcut dialog (`createShortcutDialog`), and `Reduce motion` button, `#705` only needs to load the missing resilience, telemetry, and workstation hook scripts in `unified_spatial.html` (or wire inside `unified_research_panels.mjs`):

```html
<script defer src="/static/spatial_xr_resilience.js"></script>
<script defer src="/static/spatial_perf_telemetry.js"></script>
<script defer src="/static/spatial_atlas_adapter.js"></script>
```

And wire once after DOM ready (returning `destroy()` into `#705`'s cleanup path):

```js
const workstationHook = window.NTSSpatialAtlasAdapter?.attachWorkstationHook(
  document.querySelector('main.workspace') || document.body,
  {
    // Defers focus-return, shortcut-dialog, and host motion toggle to #705 by default:
    // useHostFocusReturn: true,
    // useHostShortcutDialog: true,
    // useHostMotionControl: true,
    // useHostViewKeyboard: true,
    preservePageScroll: true,
    autoProbeXR: true,
  }
);
// Teardown:
workstationHook?.destroy();
```

No duplicate shortcut dialog, duplicate `Shortcuts (?)` button, or conflicting focus-return handler is created when `attachWorkstationHook` (or `attach` on a page with `[data-research-view]` / `#research-panel`) is mounted on `#705`.

## Verification Coverage & Limits Matrix

| Area | Real-Browser Tested (Headless Chrome CDP vs `#705` shell + synthetic iframe stubs + SwiftShader WebGL2) | Mocked Unit / Lifecycle Tested (Node `vm` + pytest) | Hardware / External Unverified |
|---|---|---|---|
| No duplicate dialog / host focus-return preserved on `#705` | Yes (`dialogBackdropCount === 1`, `#research-panel` focus return verified) | Yes (`attachWorkstationHook` mode checks) | — |
| Keyboard `role="listbox"` structures & `#705` `{label, index}` parcels + `#parcel` sync + camera presets | Yes (`ArrowDown`, `#parcel`, `clearParcelSelection`, `[data-a11y-camera-preset="front"]`) | Yes | Real NVDA / JAWS / VoiceOver AT output |
| Same-origin `event.source` validation, native input preservation (`#part-search`, sliders, `composedPath`) | Yes (`#part-search` key `'3'` ignored) | Yes (incl. opaque `'null'`, foreign `event.source`, `IFRAME`, `SUMMARY`, `slider`, `composedPath`, `bindIframeKeyBridge`) | Cross-browser Firefox / Safari engines |
| Per-iframe `<canvas>` `webglcontextlost` / `webglcontextrestored`, missing asset, load error | Yes (`webglcontextlost` + `webglcontextrestored` on same-origin iframe canvas) | Yes (`webgl_unavailable`, `asset_missing`, `load_failed`) | Real GPU driver crash recovery |
| Bounded SR announcements (`maxLength`, rate limits, burst cap, `assertive` bypass) | Yes (`announcerStats`: rate-limit drops + assertive bypass) | Yes | Physical screen reader speech queue |
| High-contrast iframe propagation, reduced motion, mobile `390x844` scroll safety (`touch-action: pan-y`, `>= 44px`, `0` overflow) | Yes (mobile `390x844` CDP emulation) | Yes (`preservePageScroll`, vertical swipe pass-through, `blur`/`visibilitychange`, hidden modal non-trap) | Physical touchscreen finger gestures |
| Synthetic scene interaction/rAF telemetry & hardware truth (`SwiftShader` detection, XR status) | Yes (`NTSSpatialPerfTelemetry` in Chrome SwiftShader) | Yes | **Physical WebXR headset (Meta Quest / OpenXR) & real GPU benchmarks NOT tested** |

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
