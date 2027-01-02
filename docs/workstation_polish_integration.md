# Isolated Workstation Presentation Polish (`workstation_polish`)

Scoped, non-destructive visual presentation enhancement module for the `#752` Unified 3D Atlas workstation (`codex/unified-atlas-workstation-integration-20270103`), designed without touching `unified_spatial.*`, `workspace_layout/*`, `sci_viz/*`, `spatial_atlas_adapter.js`, or backend routes.

## Governance & Epistemic Boundaries
- `HOLD / CONDITIONAL`
- `scientific_pass = false`
- `asankhata_firewall_intact = true`
- `DIAGNOSTIC_FLOAT_ONLY = true`
- **No duplicate renderer or fake brain:** enhances only the real `.workspace` DOM (`#anatomy-frame`, `#data-frame`, `#template-scene`, `#workspace-mapper-panel`, `#measurements`, `#selection`, `#status`, `#atlas-scientific-inspector`).
- **Missing vs. Finite Zero:** classifies `.measure-row` entries with `data-value-state="zero"` (`0.000`) vs `data-value-state="missing"` (`UNAVAILABLE` — dashed border + diagonal hatch + `NOT 0` badge) without mutating underlying text values.
- **EEG Projection:** explicitly declared **schematic** projection onto `fsaverage5`, **not** cortical source localization.
- **Mapper View:** explicitly declared **non-spatial** feature-space layout; distances carry no anatomical coordinates.
- **Distinct Units:** each view renders an explicit unit declaration (`Reference mesh index`, `relative power (0–1)`, `Pearson r ∈ [-1.00, +1.00]`, `signed winding w / H1 index pairs`, `cluster size (windows)`).

## Small `mount / destroy` API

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
polish.setReducedMotion(true);
polish.getState();
polish.destroy(); // cleanly removes injected legend, buttons, classes, attributes, and observers
```

## Minimal Codex Integration Instructions (2 lines in `#752`)

1. Load `workstation_polish.css` after `unified_spatial.css` and `workspace_layout/layout.css` in `apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.html`:

```html
<link rel="stylesheet" href="/static/workstation_polish/workstation_polish.css">
```

2. Import and mount `mountWorkstationPolish(workspace)` alongside `mountWorkspaceLayout(workspace)` in `apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.mjs`:

```js
import { mountWorkspaceLayout } from './workspace_layout/layout.mjs';
import { mountWorkstationPolish } from './workstation_polish/workstation_polish.mjs';
// ...
const workspace = document.querySelector('main.workspace');
const layout = mountWorkspaceLayout(workspace);
const polish = mountWorkstationPolish(workspace);
```

Nothing else in `unified_spatial.mjs`, `workspace_layout/*`, `unified_research_panels.mjs`, or `sci_viz/*` needs to change: `mountWorkstationPolish` observes existing `[data-view]`, `[data-research-view]`, `#measurements`, `#selection`, `#status`, `#band`, `#threshold`, `#category-controls`, `#atlas-scientific-inspector`, `nts:validated-atlas-selection`, `nts:workspace-template-layers`, `nts:workspace-mapper-node`, and `Reduce motion`.
