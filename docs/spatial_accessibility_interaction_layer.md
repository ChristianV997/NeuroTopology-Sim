# Spatial Accessibility & Interaction Layer (Extending Draft PR #699)

> **Governance Posture:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY`  
> **Visualization Scope:** Conceptual synthetic workflow / decorative mesh only (`SYNTHETIC · NOT ANATOMY`).  
> **WebXR Verification Status:** Mocked unit and lifecycle tests only. **No physical headset validation has been performed.**

## Ownership & Non-Overlap Boundary

- **Base SHA:** `origin/main` @ `10b78e61b75386b9ad4dcd3e0eae0e6f14d8a9de`
- **Extended Draft PR:** `#699` (`codex/spatial-command-deck-20261231` @ `f6c148f70d7007ed72869a349a5b1d9893ff1379`)
- **Zero files modified** in `#699` (`spatial_command.*`, `spatial_viewport.js`, `spatial_connectome.js`, `spatial_xr.js`, `command_center.html`, `command_center.js`, `app.py`, `research_workflow_ui.py`, `research_workflow_view.*`, and all `#699` tests/docs).

## New Standalone Modules

All modules live under `apps/awareness_studio/src/awareness_studio/web/static/`:

| File | Global | Purpose |
|---|---|---|
| `spatial_a11y_preferences.js` | `window.NTSSpatialA11yPrefs` | `prefers-reduced-motion`, `prefers-contrast`, `forced-colors`, `pointer: coarse` detection + user overrides, focus save/restore/trap, touch pinch-zoom & pan gesture handling (`pointercancel`/`lostpointercapture` safe) |
| `spatial_sr_bridge.js` | `window.NTSSpatialSRBridge` | Polite/assertive `.nts-sr-only` live regions (orbit throttling + identical-message re-announce) and semantic `role="listbox"` stage selector alternative to 3D canvas picking |
| `spatial_keyboard_nav.js` | `window.NTSSpatialKeyboardNav` | Keyboard-first spatial shortcuts (`1–9`, `[ / ]`, `L`, `M`, `Arrows`, `+ / -`, `0 / Home`, `V`, `?`, `Escape`) ignoring editable fields & modifier combos (`Ctrl`/`Meta`/`Alt`), plus focus-trapped shortcut dialog |
| `spatial_xr_resilience.js` | `window.NTSSpatialXRResilience` | Explicit WebXR state machine (`idle`, `checking`, `desktop_only`, `ready`, `requesting`, `active`, `ending`, `error`), error classification (`cancelled`, `unsupported`, `security_blocked`, `context_error`, `runtime_error`), user-gesture guard, desktop fallback messaging, and `webglcontextlost`/`webglcontextrestored` handling |
| `spatial_interaction_adapter.js` | `window.NTSSpatialInteractionAdapter` | Single non-destructive `attach(deckRoot, options)` composer with `syncFromDeck(...)`, `getGovernancePosture()`, and idempotent `destroy()` |
| `spatial_interaction_a11y.css` | — | Scoped `.nts-a11y-layer` styles for SR-only skip links, high contrast, forced colors, reduced motion, and `>= 44px` touch targets |

## Discoverable Keyboard Shortcuts

| Keys | Group | Action |
|---|---|---|
| `1 – 9` | Stages | Jump directly to workflow stage by number |
| `[ / ]` | Stages | Select previous / next workflow stage |
| `L` | Accessibility | Focus screen-reader accessible stage listbox |
| `M` | Viewport | Toggle conceptual workflow and synthetic mesh mode |
| `Arrow keys` | Viewport | Orbit viewport when `viewport.orbitBy` is provided (yields to canvas native orbit and listbox arrows; Shift or reduced motion uses fine step) |
| `+ / -` | Viewport | Zoom in / out (reduced step under reduced motion) |
| `0 / Home` | Viewport | Reset camera view |
| `V` | Immersive | Trigger/focus WebXR session affordance |
| `?` | Help | Open/close discoverable shortcuts modal dialog |
| `Escape` | Help | Close open dialog and restore focus |

## Integration Instructions (For Post-#699 Coordination)

Once `#699` merges (or inside a coordinated integration PR), load the stylesheet and 5 scripts alongside `#699`'s scripts:

```html
<link rel="stylesheet" href="/static/spatial_interaction_a11y.css">
<script src="/static/spatial_a11y_preferences.js"></script>
<script src="/static/spatial_sr_bridge.js"></script>
<script src="/static/spatial_keyboard_nav.js"></script>
<script src="/static/spatial_xr_resilience.js"></script>
<script src="/static/spatial_interaction_adapter.js"></script>
```

Then attach inside `spatial_command.js` after `viewport` mounts (and call `a11y?.destroy?.()` during teardown):

```js
const a11y = window.NTSSpatialInteractionAdapter?.attach(shell, {
  viewport,
  xr: window.NTSSpatialXR,
  stages,
  initialMode: mode,
  initialStage: selected,
  getMode: () => mode,
  getSelectedStage: () => selected,
  onSelectStage: (id) => select(id),
  onSetMode: (next) => setMode(next),
  onLockControls: (locked) => {
    workflowMode.disabled = locked;
    connectomeMode.disabled = locked || !viewport?.setMode || viewport.available === false || !window.NTSSpatialConnectome;
  },
});
```

Call `a11y?.syncFromDeck({ stageId: selected, mode, stageSummaries })` whenever stage, mode, or inventory counts update.

> **Note:** `#699`'s `spatial_viewport.js` currently exposes `{ available, select, reset, zoomBy, setMode, destroy }` without `orbitBy`. Keyboard arrow navigation already yields cleanly to `#699`'s native canvas arrow orbit; adding an optional `orbitBy(dyaw, dpitch)` method later enables external keyboard and single-finger touch panning automatically.

## Automated Tests

Run offline with Node.js (zero external deps):

```bash
node --test --test-timeout=10000 \
  apps/awareness_studio/tests/test_spatial_a11y_preferences.mjs \
  apps/awareness_studio/tests/test_spatial_sr_bridge.mjs \
  apps/awareness_studio/tests/test_spatial_keyboard_nav.mjs \
  apps/awareness_studio/tests/test_spatial_xr_resilience.mjs \
  apps/awareness_studio/tests/test_spatial_interaction_adapter.mjs
```

Or via pytest:

```bash
pytest apps/awareness_studio/tests/test_spatial_a11y_node_suite.py -v
```
