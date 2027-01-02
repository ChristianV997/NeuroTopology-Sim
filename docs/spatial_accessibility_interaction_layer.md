# Spatial Accessibility & Interaction Layer (Extending Draft PRs #699, #704, #705 & #740)

> **Governance Posture:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY`  
> **Visualization Scope:** Conceptual synthetic workflow, decorative mesh, and reference-atlas controls only.  
> **Hardware Verification Status:** **No physical WebXR headset validation** and **no real screen-reader (NVDA / JAWS / VoiceOver) hardware/AT testing** have been performed (`physical_headset_validated: false`, `screen_reader_hardware_validated: false`).

## PR Ownership & Inspected Heads

| PR | Branch | Inspected Head SHA | Relationship to `#702` |
|---|---|---|---|
| `main` | `main` | `421caf7f37c36922ab85f7b13827b560be2b5166` | Live `origin/main` (note `#702` branched off `10b78e61b75386b9ad4dcd3e0eae0e6f14d8a9de`) |
| `#699` | `codex/spatial-command-deck-20261231` (draft) | `b172548e87a72aaa645d60a42894624abb341682` | Spatial command deck & XR host (**0 overlap** with `#702`) |
| `#700` | `antigravity/spatial-dependency-engine-20261231` (draft) | `2e87f2287bb3bdf4e85684133c7c5027b2aa69fb` | Dependency graph engine (**0 overlap** with `#702`) |
| `#701` | `antigravity/scientific-viz-suite-20261231` (draft) | `669b7610f891e61b8ca68d844330810cd08ed0e0` | Scientific chart suite (**0 overlap** with `#702`) |
| `#702` | `antigravity/spatial-a11y-interaction-20261231` (draft) | *(this branch)* | **Owned:** standalone spatial accessibility, keyboard/touch, XR resilience, synthetic telemetry, and `#705`/`#740` workstation hook |
| `#703` | `antigravity/command-center-e2e-20261231` (draft) | `ab274f6b692f002f93754e84bbd2e61b727fa16f` | Independent E2E verification lane (**0 overlap** with `#702`) |
| `#704` | `codex/unified-spatial-atlas-20261231` (draft) | `0b28c826f912ac493762c8b51b822c63754dd64d` | Unified 3D Atlas base (**0 overlap** with `#702`) |
| `#705` | `codex/unified-atlas-ui-integration-20270101` (draft) | `9d717ac12f8a8e1df76793955e71304d3f36d9fb` | Integrated shell + research panels (`unified_spatial.*`, `unified_research_panels.mjs`, `unified_frame_shortcuts.mjs`, `sci_viz/*`, CI) |
| `#740` | `codex/atlas-registration-wiring-20270101` (draft) | `2f53a37b7b94e6458975e7854bd9d209d576b363` | Stacked on `#705`; mounts `#702`'s workstation hook inside `<details id="atlas-accessibility">` via `unified_accessibility_host.mjs`. `#702` edits **zero** `#740` shared host files. |

## `#740` Host-Control Audit (`2f53a37b`)

Verified directly against `#740`'s `unified_spatial.html`, `unified_research_panels.mjs`, `unified_frame_shortcuts.mjs`, `unified_accessibility_host.mjs`, and `spatial_command.js`:

1. **Confirmed Host Equivalents Present on `#740`:**
   - `useHostShortcutDialog`: Host renders `.nts-a11y-dialog-backdrop` + `Keyboard shortcuts` button (`dialogBackdropCount === 1`, `shortcutButtonsCount === 1`). Pressing `?` from inside same-origin `#anatomy-frame` opens the dialog; `Escape` closes it and returns focus to `#anatomy-frame`.
   - `useHostMotionControl`: Host renders `.atlas-access-tools` containing an explicit `Reduce motion` button. Clicking it writes `data-a11y-reduced-motion="true"` on `<html>` (fixed via `#702`'s `Document.documentElement` fallback in `spatial_a11y_preferences.js`) and syncs `#702`'s workstation hook automatically via `MutationObserver`.
   - `useHostViewKeyboard`: Host renders `[data-view]` rail buttons, `#reset-view`, and `#research-panel` (`06`/`07`), handling `1–5`, `[`/`]`, arrows, `+`/`-`, `Home`/`0`, `L`, and `?` on `.viewport` plus forwarding `1–5`/`[`/`]`/`?` from active same-origin iframes via `bindFrameShortcuts`.
   - `spatial_command.js`: `#740` already updated `unlockXR()` to keep `xr.disabled = true` until `window.NTSSpatialXR?.supported()` freshly resolves truthy.
2. **3 Stale `#702` Files on `#740` (For Codex Sync):**
   - `git diff origin/pr-702 origin/pr-740` shows 3 `#702` files on `#740` are still from an earlier snapshot (`af9980b2` / `#705` base):
     - `apps/awareness_studio/src/awareness_studio/web/static/spatial_sr_bridge.js` (missing bounded `maxLength`, per-category rate limits, polite burst cap, assertive bypass, `getStats()`, `getHistory()`)
     - `apps/awareness_studio/src/awareness_studio/web/static/spatial_keyboard_nav.js` (missing `composedPath()` Shadow DOM guard, `<summary>` protection, and `bindIframeKeyBridge`)
     - `apps/awareness_studio/src/awareness_studio/web/static/spatial_interaction_a11y.css` (missing `touch-action: pan-y`, `overscroll-behavior: auto`, and `@media (max-width: 950px)` / `(max-width: 640px)` responsive wrap rules)
   - Plus sync the new `spatial_atlas_adapter.js` commit from `#702` (`inspectHostControls()` + `hostControlsPresent` + `cameraRow` `role="group"` / `aria-label`).
3. **Minimal Proposed Host Patch Guidance (Codex-Owned `#740` Files — Not Edited by `#702`):**
   - Sync those 3 stale `#702` files plus updated `spatial_atlas_adapter.js` into `#740` (do not merge duplicate copies from both PRs).
   - Optional in `unified_accessibility_host.mjs`: log or surface a warning if `Object.values(instance.getHostIntegrationMode().hostControlsPresent).some(v => !v)` so missing host controls fail visibly rather than silently deferring.
   - Optional in `unified_spatial.mjs`: pass `instance.syncFromHost({ view, requestId })` if `#740` exposes the hook instance so regressive `requestId` checks stay pinned to the latest host request counter (monotonic rejection already runs passively).

## Delta in This `#702` Update (Owned Files Only)

- `spatial_atlas_adapter.js`: Added `inspectHostControls()` returning `{ shortcutDialog, motionControl, viewButtons, resetButton, researchPanel }`, exposed `hostControlsPresent` in `getHostIntegrationMode()`, and added `role="group"` + `aria-label="Camera angle, orbit, and zoom controls"` on `.nts-atlas-cam-row`.
- `test_spatial_atlas_adapter.mjs`: Added regression test mirroring `#740`'s `unified_accessibility_host.mjs` mount options (`mountTarget`, `syncHostSelection: false`, `syncHostStatus: false`, host deferral flags), asserting `hostControlsPresent`, non-duplicate dialog, ARIA group labeling, `#part-select`/`#parcel` sync without clobbering host `#selection`, and clean teardown.
- `docs/spatial_accessibility_interaction_layer.md`: Documented `#740 @ 2f53a37b` audit, stale-file delta, and minimal host patch guidance.

## Verification Scope: Real-Browser vs. Mocked vs. Untested

| Area | Real-Browser (Headless Chrome CDP + SwiftShader WebGL2 vs `#740 @ 2f53a37b`) | Mocked Unit / Lifecycle (Node `vm` + pytest) | Untested / Excluded |
|---|---|---|---|
| `#740` disclosure mount, `hostControlsPresent`, no duplicate dialog/shortcut button | Yes (`insideDisclosure: true`, `dialogBackdropCount: 1`, `shortcutButtonsCount: 1`) | Yes (`PR #740 unified_accessibility_host` regression test) | Cross-browser Firefox / Safari engines |
| `?` shortcut, `Escape`, focus return from `#anatomy-frame`, editable-control protection | Yes (`iframeHelpOpened/Closed`, `focusReturnedToAnatomyFrame`, `#part-search` & iframe `<input>`) | Yes (`IFRAME`, `SUMMARY`, `slider`, `composedPath`, `bindIframeKeyBridge`) | Real NVDA / JAWS / VoiceOver AT speech output |
| Explicit `Reduce motion` toggle syncing `<html>` and hook, high contrast | Yes (`htmlReducedMotion: 'true'`, `hookReducedMotion: true`) | Yes (`Document` attribute fallback + contrast cleanup) | OS `forced-colors` visual check |
| Selection sync (`#part-select` & `#parcel`), camera preset `role="group"` ARIA label | Yes (`partSelectValue: 'hipp_l'`, `parcelSelectValue: '0'`, `camRowRole: 'group'`) | Yes (`syncHostSelection: false` leaves host `#selection` intact) | Real `ds005620`/`ds006644` datasets |
| Iframe `<canvas>` `webglcontextlost`/`restored`, XR rejection & rapid bursts | Yes (`context_lost` -> `ready`; XR `desktop_only`, `xrBtnDisabled: true`) | Yes (idle/revoked XR block, 4x `enter()` bursts, orphan handle cleanup) | **Physical WebXR headset** & real GPU driver reset |
| Mobile `390x844` scroll safety (`touch-action: pan-y`) & >=44px targets | Yes (`touchAction: pan-y`, `minTouchBtnHeight: 44`, `0` horizontal overflow) | Yes (`preservePageScroll`, vertical swipe pass-through, `hidden` modal non-trap) | Physical touchscreen digitizer |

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
