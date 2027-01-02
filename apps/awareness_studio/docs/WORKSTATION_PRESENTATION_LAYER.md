# Optional Workstation Presentation Layer

Isolated, read-only presentation shell under `apps/awareness_studio/src/awareness_studio/web/static/workstation_presentation/`.
Built as an optional visual coherence layer for `#705` / `#740` (not a competing dashboard), with **zero edits** to `#740` shared shell (`unified_spatial.*`, `command_center.*`), atlas bridge, `sci_viz/*`, backend (`app.py`), `#702` accessibility, or `#706` anatomy transforms.

## Governance Posture
- `HOLD / CONDITIONAL`
- `scientific_pass = false`
- `asankhata_firewall_intact = true`
- `DIAGNOSTIC_FLOAT_ONLY = true`
- Synthetic preview fixtures only; no raw recordings, clinical claims, or paid dependencies.

## Audited Base & Live PRs
- Branched from `origin/main` @ `4eb5d11f7b13e64521b406412c3480a49bcc7934` (after `#699` merged).
- `#701` (`antigravity/scientific-viz-suite-20261231`) @ `4b41c3503dbec9f94e6cbd0ec47aa62074ce7bd5`
- `#702` (`antigravity/spatial-a11y-interaction-20261231`) @ `b739b0c680de85f1e668c73366e3b3ff688eb2e4`
- `#705` (`codex/unified-atlas-ui-integration-20270101`) @ `9d717ac12f8a8e1df76793955e71304d3f36d9fb`
- `#706` (`antigravity/anatomy-spatial-registration-20261231`) @ `11025df421b3cadece5e720423b51f399a1313f8`
- `#740` (`codex/atlas-registration-wiring-20270101`) @ `156bc2982ec1a710f84d78dbf9b471432ca956c3`

## Visual Semantics & Honest Boundaries
| View | Semantic Kind | Coordinate Frame | Contextual Legend | Explicit Limitation |
| :--- | :--- | :--- | :--- | :--- |
| `01 · Anatomy` | `REFERENCE_GEOMETRY` | Reference anatomy · GLB | Template geometry note (no scalar scale) | Not an individual scan or surgical coordinate system |
| `02 · Functional Connectome` | `DERIVED` | Declared MNI centroids (unverified binding) | Diverging `−1.00` coral → `+1.00` teal, `\|r\| ≥ 0.30` floor | Functional correlations are not anatomical tracts or causal links |
| `03 · EEG Projection` | `DERIVED` | EEG projection · fsaverage5 | Fixed `[0.00, 1.00]` 5-stop ramp + per-zone rows (`UNAVAILABLE` when missing) | Scalp projections are not cortical source localization |
| `04 · Topology` | `DERIVED` | Sensor topology · template display | Winding ring & H1 birth-cell pair glyph legend | H1 birth-cell pairs are not traced cycles or neural pathways |
| `05 · Mapper` | `DERIVED` | Feature space · non-spatial layout | Non-spatial notice (camera presets disabled) | Proximity carries no anatomical coordinate distance |

## Minimal Host Integration Hook Proposal (For Codex `#740`)
No duplicate modal dialogs or global keyboard listeners are registered. `#740` can optionally reuse `#702` `a11yPreferences` and forward camera/view/overlay/clear events into its existing `#anatomy-frame` / `#data-frame` iframes:

```html
<link rel="stylesheet" href="/static/workstation_presentation/workstation_presentation.css">
<script src="/static/workstation_presentation/presentation_model.js"></script>
<script src="/static/workstation_presentation/presentation_view.js"></script>
<script src="/static/workstation_presentation/presentation_mount.js"></script>
<script>
  const wp = window.NTSWorkstationPresentationMount.mountWorkstationPresentation(
    document.getElementById("workstation-host"),
    {
      mode: "empty", // or "fixture" for standalone synthetic preview
      a11yPreferences: window.NTSSpatialA11yPreferences?.createPreferences?.(),
      onViewChange: (state) => hostSwitchView(state.view),
      onCameraPreset: (preset, state) => hostPostCameraPreset(state.view, preset),
      onOverlayToggle: (overlayId, enabled, state) => hostToggleOverlay(state.view, overlayId, enabled),
      onClearSelection: () => hostClearSelection(),
    }
  );
  // Mount existing iframe container inside [data-wp-viewport-slot="true"] if adopting shell layout.
</script>
```
