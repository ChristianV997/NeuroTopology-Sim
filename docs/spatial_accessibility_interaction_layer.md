# Spatial Accessibility & Interaction Layer (Extending Draft PRs #699 & #704)

> **Governance Posture:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY`  
> **Visualization Scope:** Conceptual synthetic workflow, decorative mesh, and reference-atlas controls only.  
> **Hardware Verification Status:** **No physical WebXR headset validation** and **no real screen-reader (NVDA / JAWS / VoiceOver) hardware/AT testing** have been performed (`physical_headset_validated: false`, `screen_reader_hardware_validated: false`).

## PR Ownership & Inspected Heads

| PR | Branch | Inspected Head SHA | Role / Overlap |
|---|---|---|---|
| `main` | `main` | `10b78e61b75386b9ad4dcd3e0eae0e6f14d8a9de` | Base commit for `#702` |
| `#699` | `codex/spatial-command-deck-20261231` (draft) | `b172548e87a72aaa645d60a42894624abb341682` | Spatial command deck & XR host (**0 overlap** with `#702`) |
| `#700` | `antigravity/spatial-dependency-engine-20261231` (draft) | `2e87f2287bb3bdf4e85684133c7c5027b2aa69fb` | Dependency graph engine (**0 overlap** with `#702`) |
| `#701` | `antigravity/scientific-viz-suite-20261231` (draft) | `08c6d5422d4b11c44b71847195a24ee9740068f1` | Scientific chart suite (**0 overlap** with `#702`) |
| `#702` | `antigravity/spatial-a11y-interaction-20261231` (draft) | *(updated by this branch)* | **Owned:** standalone a11y, keyboard, touch, XR resilience, and unified atlas companion adapter |
| `#703` | `antigravity/command-center-e2e-20261231` (draft) | `66a2b6fcb93d902410d5cee023d94dc421f7f9df` | Integration/E2E verification lane (**0 overlap** with `#702`) |
| `#704` | `codex/unified-spatial-atlas-20261231` (draft) | `0b28c826f912ac493762c8b51b822c63754dd64d` | Unified 3D Atlas (`unified_spatial.*`, `holo_atlas.html`, `brain_anatomy.html`, `unified_connectome.*`) (**0 overlap** with `#702`) |

**Zero files modified** in `#699`, `#700`, `#701`, `#703`, `#704`, `app.py`, `command_center.js`, graph engine, or scientific chart files.

## Owned Standalone Modules

All runtime assets live under `apps/awareness_studio/src/awareness_studio/web/static/`:

| File | Global | Purpose |
|---|---|---|
| `spatial_a11y_preferences.js` | `window.NTSSpatialA11yPrefs` | `prefers-reduced-motion`, `prefers-contrast`, `forced-colors`, `pointer: coarse` detection + user overrides, focus save/restore/trap, touch pinch-zoom & pan gesture handling (ignores native `INPUT`/`SELECT`/`TEXTAREA`/`BUTTON`/`A`/`IFRAME` targets; clears active pointers on `pointercancel`, `lostpointercapture`, `blur`, and `visibilitychange`) |
| `spatial_sr_bridge.js` | `window.NTSSpatialSRBridge` | Polite/assertive `.nts-sr-only` live regions (orbit throttling + identical-message re-announce) and semantic `role="listbox"` stage selector alternative to 3D canvas picking |
| `spatial_keyboard_nav.js` | `window.NTSSpatialKeyboardNav` | Keyboard-first spatial shortcuts, `shouldYieldToNativeControl(event)` guard (yields on `defaultPrevented`, `isComposing`, `Ctrl`/`Meta`/`Alt`, `INPUT`/`TEXTAREA`/`SELECT`/`IFRAME`/`OBJECT`/`EMBED`, `contenteditable`, and ARIA roles `textbox`/`searchbox`/`combobox`/`slider`/`spinbutton`/`menu`/`menuitem`/`listbox`/`option`/`tree`/`grid`), reusable `actions`/`customShortcuts`, plus focus-trapped shortcut dialog |
| `spatial_xr_resilience.js` | `window.NTSSpatialXRResilience` | Explicit WebXR state machine (`idle`, `checking`, `rechecking`, `desktop_only`, `ready`, `requesting`, `active`, `ending`, `error`), monotonic `probeGeneration` counter, `recheckSupport(...)` called after `onEnd`, `exit()` failure, cancellation, and runtime/context errors (never blindly restores `ready`), user-gesture guard, and `webglcontextlost`/`webglcontextrestored` handling |
| `spatial_interaction_adapter.js` | `window.NTSSpatialInteractionAdapter` | Non-destructive composer for `#699` spatial command deck (keeps XR button disabled during `checking` and `rechecking`) |
| `spatial_atlas_adapter.js` | `window.NTSSpatialAtlasAdapter` | Non-destructive companion adapter for `#704` Unified 3D Atlas: keyboard view switching (`1–5`, `[ / ]`, `R`/`Home`, `L`, `V`, `?`, `Escape`), accessible `role="listbox"` alternatives for anatomical structures and connectome parcels, accessible EEG band/condition selectors with condition-scoped missing-band abstention, `aria-pressed` topology layer toggles, `viewGeneration` + origin/frame/view/subject/band/condition stale-message rejection, proactive same-origin `describe` handshake (prevents attach-after-load iframe race), loading/unavailable/error/context-lost state bar, and idempotent `destroy()` |
| `spatial_interaction_a11y.css` | — | Scoped `.nts-a11y-layer` and `.nts-atlas-a11y` styles for SR-only skip links, loading/abstention pills, high contrast, forced colors, reduced motion, and `>= 44px` touch targets |

## Exact Attach / Destroy Lifecycle & Mount Instructions for `#704` (`unified_spatial.html`)

To opt in inside `#704` (in a coordinated integration PR — `#702` does **not** edit `unified_spatial.html`), add these tags inside `<body>` after `#704`'s `<script type="module" src="/static/unified_spatial.mjs"></script>`:

```html
<link rel="stylesheet" href="/static/spatial_interaction_a11y.css">
<script src="/static/spatial_a11y_preferences.js"></script>
<script src="/static/spatial_sr_bridge.js"></script>
<script src="/static/spatial_keyboard_nav.js"></script>
<script src="/static/spatial_xr_resilience.js"></script>
<script src="/static/spatial_atlas_adapter.js"></script>
<script>
  window.addEventListener('DOMContentLoaded', () => {
    const atlasRoot = document.querySelector('main.workspace') || document.body;
    const atlasA11y = window.NTSSpatialAtlasAdapter.attach(atlasRoot, {
      // Optional hooks when #704 exposes a parent canvas or XR wrapper:
      // canvasEl: document.querySelector('canvas'),
      // xr: window.NTSSpatialXR,
      // autoProbeXR: true,
      // syncHostStatus: false,    // default false; keeps #704 #status untouched
      // syncHostSelection: true,  // syncs #selection when picking from accessible listboxes
      // parcels: [],              // optional initial Schaefer-100 labels
    });
    window.addEventListener('beforeunload', () => atlasA11y.destroy(), { once: true });
  });
</script>
```

### Shared HTML / `#704` Coordination Notes (for Codex)

1. **Attach-after-load iframe race (found during real headless Chrome verification):** In `#704`'s `unified_spatial.mjs`, `anatomy.addEventListener('load', () => post(anatomy, { type: 'describe' }))` can miss fast/cached iframes that finish loading before the module executes. `spatial_atlas_adapter.js` mitigates this by proactively posting `{ namespace: 'nts-atlas', type: 'describe' }` to same-origin `anatomyFrame` (and active `dataFrame`) on `attach()`. Adding the same proactive `describe` call in `unified_spatial.mjs` fixes the standalone page even without the adapter.
2. **Connectome keyboard parcel selection:** `unified_connectome.mjs` currently handles parcel selection by canvas `Raycaster` click only and does not include parcel labels in `ready`/`state` messages. Forwarding `parcels: records.find(r => r.id === state.subject)?.graph.labels` (and handling an optional inbound `{ type: 'select', label }`) lets `#702`'s parcel `role="listbox"` populate automatically without fabricating labels. Until then, the adapter explicitly displays: *"Parcel list unavailable — keyboard parcel selection awaits exported Schaefer-100 labels."*
3. **`connectome` `state.subject` field:** `unified_connectome.mjs` emits `state: { view: 'connectome' }` without `subject`. Including `subject: state.subject` enables subject-mismatch stale-reply rejection for connectome too (already active for EEG/topology when present).
4. **Known `#699` `unlockXR()` bug patch (no edits made to `#699`):** In `spatial_command.js`, replace unconditional `xr.disabled = false` inside `unlockXR()` with a recheck:

```js
async function unlockXR() {
  xr.disabled = true;
  if (!window.isSecureContext || !navigator.xr || !window.NTSSpatialXR?.supported) return;
  try {
    xr.disabled = (await window.NTSSpatialXR.supported()) !== true;
  } catch (_) {
    xr.disabled = true;
  }
}
```

## Coordination Notes (for Agent D / `#703`)

- `#703` can assert the `.nts-atlas-a11y` mount, `data-load-state` transitions (`loading` -> `ready` | `unavailable` | `error` | `context_lost`), `data-a11y-reduced-motion` / `data-a11y-high-contrast` / `data-a11y-touch-mode` attributes, `#nts-atlas-structure-listbox` / `#nts-atlas-parcel-listbox` keyboard selection, `data-band-available="false"` abstention, XR `desktop_only` status, and clean `destroy()` teardown once `#702` and `#704` are composed in an integration branch.
- Real-browser tests against `#704` should account for offline environments where `cdn.jsdelivr.net` Three.js/Draco assets are blocked (either stub iframe `nts-atlas` endpoints or assert graceful `unavailable`/`error` copy).

## Verification Scope Matrix

| Behavior | Real-Browser Tested (Headless Chrome vs `#704` HTML/CSS/MJS + synthetic iframe stubs) | Mocked Unit / Lifecycle Tested (Node `vm` + pytest) | Hardware / AT Unverified |
|---|---|---|---|
| `#704` DOM mount, CSS scoping, `0` uncaught exceptions / `0` console errors | Yes (Chrome CDP) | Yes | — |
| Proactive `describe` handshake fixing attach-after-load iframe race | Yes (Chrome CDP) | — | Real CDN GLB/Three.js asset load offline |
| Keyboard `1–5`, `?`, `Escape`, `#part-search` non-interference | Yes (Chrome CDP) | Yes (incl. `IFRAME`, `slider`, `searchbox`, `defaultPrevented`, `isComposing`, `Ctrl`/`Meta`/`Alt`) | — |
| Anatomical structure & connectome parcel `role="listbox"` picking | Yes (Chrome CDP, synthetic stubs) | Yes | Real NVDA / JAWS / VoiceOver announcement timing |
| EEG missing-band abstention (`gamma_low`, condition-scoped) | Yes (Chrome CDP, synthetic stub) | Yes | Real `ds005620`/`ds006644` datasets (not downloaded) |
| Rapid view switch & stale `postMessage` rejection (`inactive_frame`, `stale_generation`, `band_mismatch`, `condition_mismatch`, `subject_mismatch`, `origin_mismatch`) | Yes (`inactive_frame` in Chrome CDP) | Yes (all 6 rejection reasons) | — |
| `webglcontextlost` fallback, `webglcontextrestored`, missing asset, load failure, WebGL unavailable | Yes (`webglcontextlost` on real `<canvas>` in Chrome CDP) | Yes (all 5 paths) | GPU driver reset recovery |
| Touch pointer guards (`INPUT`/`IFRAME`/`SELECT`), pinch damping, `blur`/`visibilitychange` cleanup | — | Yes | Physical touch screen gestures |
| Reduced motion / high contrast `data-a11y-*` attributes | Yes (Chrome CDP overrides) | Yes (incl. media queries & legacy `addListener`) | OS forced-colors visual inspection |
| XR `recheckSupport()` after `onEnd`/`exit()`/cancel/error & overlapping `probeGeneration` discard | Desktop `desktop_only` (`no_webxr_api`) in Chrome CDP | Yes (deferred & overlapping probes) | **Physical WebXR headset (Meta Quest / OpenXR) NOT tested** |
| Idempotent `destroy()` listener & DOM teardown | Yes (Chrome CDP: `0` `.nts-atlas-a11y` nodes left) | Yes (`0` listeners remaining) | — |

## Automated Tests

```bash
node --test --test-timeout=10000 \
  apps/awareness_studio/tests/test_spatial_a11y_preferences.mjs \
  apps/awareness_studio/tests/test_spatial_sr_bridge.mjs \
  apps/awareness_studio/tests/test_spatial_keyboard_nav.mjs \
  apps/awareness_studio/tests/test_spatial_xr_resilience.mjs \
  apps/awareness_studio/tests/test_spatial_interaction_adapter.mjs \
  apps/awareness_studio/tests/test_spatial_atlas_adapter.mjs

pytest apps/awareness_studio/tests/test_spatial_a11y_node_suite.py -v
```
