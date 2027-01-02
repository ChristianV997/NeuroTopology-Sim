# Isolated Workstation Presentation Polish (`workstation_polish`)

Scoped, non-destructive visual presentation enhancement module for the `#752` Unified 3D Atlas workstation (`codex/unified-atlas-workstation-integration-20270103`, inspected against `7bde247d`), designed without modifying `unified_spatial.*`, `workspace_layout/*`, `sci_viz/*`, `spatial_atlas_adapter.js`, or backend routes.

> **Integration Status:** `#761` and the standalone preview are **NOT integrated** into `#752` (`7bde247d`) yet. Host wiring requires the 2-line addition documented below inside `#752`.

## Governance & Epistemic Boundaries
- `HOLD / CONDITIONAL`
- `scientific_pass = false`
- `asankhata_firewall_intact = true`
- `DIAGNOSTIC_FLOAT_ONLY = true`
- **No duplicate renderer or fake brain:** enhances only the live `.workspace` DOM (`#reference-scene`, `#connectome-scene`, `#native-sensor-scene`, `#template-scene`, `#anatomy-frame`, `#data-frame`, `#workspace-mapper-panel`, `#measurements`, `#selection`, `#status`, `#atlas-scientific-inspector`).
- **Coordinate Space Separation:** labels reference, native, schematic and non-spatial views. A declared transform is unverified; host events do not certify registration or source identity.
- **Layer-Driven Legends:** `#legend` EEG relative-power scale displays (`data-wp-eeg-legend="visible"`) if and only if an EEG layer is active — including when `04 · Topology` displays a template with the EEG layer enabled — and hides when the EEG layer is inactive, even in `02 · EEG field`. Matches `native-hsl` vs `template-ramp` color gradients and suppresses duplicate ramps/lock badges inside `#atlas-scientific-inspector`.
- **Missing vs. Finite Zero:** classifies `.measure-row` entries with `data-value-state="zero"` (`0.000`) vs `data-value-state="missing"` (`UNAVAILABLE` — dashed border + diagonal hatch + `NOT 0` badge) without mutating underlying values.
- **Distinct Units:** each view renders an explicit unit declaration (`Reference mesh index`, `relative power (0–1)`, `Pearson r ∈ [-1.00, +1.00]`, `signed winding w / H1 index pairs`, `cluster size (windows)`).

## Small `mount / destroy` API

The adapter observes the existing workspace controls and uses `#template-layers` checkbox state for the active legend. It does not create a second scene or layer selector. Mount after `mountWorkspaceLayout`, call `refresh()` after programmatic changes that do not emit events, and call `destroy()` before removing the host. The displayed source is unknown unless supplied by a current available host event with a source field; that field remains a declaration.

```js
import { mountWorkstationPolish } from './workstation_polish/workstation_polish.mjs';

const polish = mountWorkstationPolish(document.querySelector('main.workspace'), {
  // Optional: integrates with host a11y preferences or explicit initial setting
  // a11yPreferences,
  // reducedMotion: false,
  // highContrast: false,
});

// Methods on returned frozen handle:
polish.refresh();
polish.setCollapsed('structure-groups', false);
polish.setInspectorWidth(320); // clamped [240, 460] px on desktop; respects host .workspace-inspector-closed
polish.setReducedMotion(true);
polish.getState();
polish.destroy(); // removes injected separator, legend card, classes, attributes, and observers
```

## Exact Host Wiring Instructions for Codex (`#752`)

1. Load `workstation_polish.css` after `unified_spatial.css` and `workspace_layout/layout.css` in `apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.html`:

```html
<link rel="stylesheet" href="/static/workstation_polish/workstation_polish.css">
```

2. Import and mount `mountWorkstationPolish(workspace)` after `mountWorkspaceLayout(workspace)` in `apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.mjs`:

```js
import { mountWorkspaceLayout } from './workspace_layout/layout.mjs';
import { mountWorkstationPolish } from './workstation_polish/workstation_polish.mjs';
// ...
const workspace = document.querySelector('main.workspace');
const layout = mountWorkspaceLayout(workspace);
const polish = mountWorkstationPolish(workspace);
```

Nothing else in `unified_spatial.mjs`, `workspace_layout/*`, `unified_research_panels.mjs`, or `sci_viz/*` needs to change: `mountWorkstationPolish` observes `[data-view]`, `[data-research-view]`, `#sensor-display`, `#template-layers`, `#measurements`, `#selection`, `#status`, `#band`, `#threshold`, `#category-controls`, `#anatomy-context-status`, `#anatomy-registration-state`, `#atlas-scientific-inspector`, `nts:validated-atlas-selection`, `nts:workspace-template-layers`, `nts:workspace-mapper-node`, `nts:research-return-to-view`, host `.workspace-inspector-closed`, and `Reduce motion`.

## Local & CI Verification

- Node unit tests (mock DOM, SVG, layer toggles, resizer, reduced motion): `node --test apps/awareness_studio/tests/test_workstation_polish.mjs`
- Python API + real Chrome multi-viewport CDP suite (`1440x900`, `1280x800`, `900x800`, `390x844` before/after + clipping):
  `CHROME_BIN=... NTS_THREE_ROOT=... NTS_POLISH_REQUIRE_BROWSER=1 pytest apps/awareness_studio/tests/test_workstation_polish.py`
