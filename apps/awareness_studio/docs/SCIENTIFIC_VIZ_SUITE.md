# Scientific Visualization Suite & Evidence-Aware Atlas Inspector

Isolated, read-only scientific chart and inspector modules served from `apps/awareness_studio/src/awareness_studio/web/static/sci_viz/`.
Does **not** recreate a competing brain renderer, `#699`'s spatial mesh, workflow inventory, or `#704`'s 3D atlas frames, and makes **zero** edits to shared entrypoints (`app.py`, `command_center.*`, `unified_spatial.*`, `holo_atlas.html`, `brain_anatomy.html`).

## Governance Locks & Scientific Boundaries
- Standing: `HOLD / CONDITIONAL`
- `scientific_pass = false`
- `asankhata_firewall_intact = true`
- `DIAGNOSTIC_FLOAT_ONLY = true`
- Reference anatomy is not an individual scan.
- Scalp projections are not source localization.
- Functional correlations are not causal tracts.
- Missing values remain `UNAVAILABLE`, never zero-filled or imputed.
- Synthetic fixtures must never appear as real measurements (`SYNTHETIC FIXTURE` badge enforced; unknown/`"live"` origin modes are classified `UNKNOWN`, never `ARTIFACT-BACKED`).

## Audited PR Heads
| PR | Branch | Exact Head SHA | Role |
| :--- | :--- | :--- | :--- |
| `#699` | `codex/spatial-command-deck-20261231` | `b172548e87a72aaa645d60a42894624abb341682` | Spatial research command deck (base) |
| `#700` | `antigravity/spatial-dependency-engine-20261231` | `c6d10e57b17d27dc43fa78668f4789d915479fab` | Isolated 3D spatial dependency graph |
| `#701` | `antigravity/scientific-viz-suite-20261231` | Base `669b7610f891e61b8ca68d844330810cd08ed0e0` | This PR (`sci_viz/*`) |
| `#702` | `antigravity/spatial-a11y-interaction-20261231` | `39f724eae00b9a88c540b1252093c8677d22a776` | Spatial accessibility & interaction layer |
| `#703` | `antigravity/command-center-e2e-20261231` | `66a2b6fcb93d902410d5cee023d94dc421f7f9df` | FastAPI CDP E2E suite & compatibility matrix |
| `#704` | `codex/unified-spatial-atlas-20261231` | `0b28c826f912ac493762c8b51b822c63754dd64d` | Unified anatomical & dataset atlas views |
| `#705` | `codex/unified-atlas-ui-integration-20270101` | `9d717ac12f8a8e1df76793955e71304d3f36d9fb` | Integration candidate pinning `#701` @ `08c6d542` (+ 2 Codex guards) |
| `#706` | `antigravity/anatomy-spatial-registration-20261231` | `6227635da7f20e563a992b9a7731c8f8bd68630d` | Isolated anatomy spatial registration modules |
| `#707` | `antigravity/integrated-atlas-e2e-20270101` | `23247aeff581d2c5ffec0e3e90936757ed8d2d36` | Independent FastAPI CDP E2E suite targeting `#705` |
| `#740` | `codex/atlas-registration-wiring-20270101` | `2f53a37b7b94e6458975e7854bd9d209d576b363` | Ports `#701` @ `669b7610` + 3 `mount.js` race/focus guards |

## Modules
| File | Global / Export | Purpose |
| :--- | :--- | :--- |
| `sci_viz.css` | Stylesheet | Explicit `3×2` / `2×3` / `1×6` breakpoints (fixes 5+1 wrapping), compact inspector layout, fixed-scale EEG/correlation legends, missingness hatching, `:focus-visible`, tooltip, `prefers-reduced-motion`. |
| `contracts.js` | `NTSSciVizContracts` | Adapts documented read-only payloads (`adaptReadOnlyContracts`), enforces paired unit-mismatch rejection and CI provenance+unit gating, normalizes `dataMode`, provides `SYNTHETIC_FIXTURES`. |
| `atlas_adapters.js` | `NTSAtlasAdapters` | Isolated adapters matching PR `#704`'s `nts-atlas` envelopes and underlying payloads (`adaptEegBandPayload`, `adaptConnectomePayload`, `adaptTopologyPayload`, `adaptAnatomySelection`, `adaptAtlasSelectionEvent`, `classifyDataOrigin`, `ATLAS_SYNTHETIC_FIXTURES`). |
| `charts.js` | `NTSSciVizCharts` | Accessible HTML/SVG renderers for N/F/A/C/R/P small multiples, paired comparisons (widened `760px` `viewBox` with `<title>` + ellipsis + `130px` right margin to prevent clipping), separated signal preservation (MSE/L2, prediction flips, task loss), and split lineage & abstention. |
| `inspector.js` | `NTSAtlasInspector` | Compact, escaped, responsive inspector UI: governance/origin header, selected entity & provenance card, fixed-scale `[0, 1]` EEG band legend (`#071a50 → #147bb2 → #29c7a1 → #f0c64d → #e34337`), diverging signed correlation edge summary (`−1` coral → `+1` teal), topology glyph explanation card, and compact N/F/A/C/R/P cards. |
| `mount.js` | `NTSSciVizMount` | Exposes `mountScientificVizSuite(container, options)`, `mountAtlasInspector(container, options)`, `EVENT_ATLAS_SELECTION` (`"nts:atlas-selection"`), and `EVENT_INSPECTOR_STATE` (`"nts:sci-viz-inspector-state"`). |
| `index.html` | Standalone preview | Accessible at `/static/sci_viz/index.html` with interactive synthetic view switcher + 4-panel suite. |

## PR `#704` Contract Mappings
- **`nts-atlas` postMessage envelopes** (`unified_atlas_bridge.mjs`, `unified_spatial.mjs`, `unified_connectome.mjs`):
  - `frame: "anatomy", type: "selected"` → `anatomy` coordinate frame (`reference_glb`), `/static/anatomy/ATTRIBUTION.md`, no fabricated numeric scalar (`valueStatus: "UNAVAILABLE"`).
  - `frame: "data", type: "state", state.view === "eeg"` → `eeg` coordinate frame (`fsaverage5_scalp_projection`), bands `delta`/`theta`/`alpha`/`beta`/`gamma_low`, fixed `[0, 1]` relative power scale, preserves finite `0`, rejects missing/non-finite/out-of-range/unit-mismatched values.
  - `frame: "graph", type: "selection" | "state"` → `connectome` coordinate frame (`mni_schaefer100_centroids`), `|r| >= 0.30` export floor, signed `Pearson r` edges in `[-1, 1]`, parcel MNI coordinates when full `graph` is provided.
  - `frame: "data", type: "state", state.view === "topology"` → `topology` coordinate frame (`sensor_topology_template`), H1 birth-cell electrode pairs count, optional `defects.signed_winding` counts when supplied, abstains if `aligned === false` or `available === false`.
  - `frame: "data", type: "state", state.view === "mapper"` → non-spatial feature-space frame (`feature_space_non_spatial`).

## Confidence Interval & Unit-Mismatch Rules (`contracts.js` / `charts.js`)
- Baseline and candidate units are compared case-insensitively when both are supplied; mismatches produce `status: "UNIT_MISMATCH"`, `delta: null`, `ciValid: false`, and render an explicit suppressed-comparison warning row (no plotted point or whisker).
- CI whiskers render **only** when `ciLow` and `ciHigh` are finite, `ciLow <= delta <= ciHigh`, `provenance_sha256` is non-empty, and a non-empty `unit` is present. Otherwise the reason (`missing_bounds`, `invalid_ci_order`, `missing_provenance`, `missing_unit`, `unit_mismatch`) is surfaced in the row sub-label and tooltip.

## Layout Fixes
- **SVG text clipping (`charts.js`):** Expanded paired comparison `viewBox` from `680` to `760` (`leftX = 265`, `rightX = 630`, `130px` right margin), added clean ellipsis truncation (`32` chars) + untruncated SVG `<title>`, and switched extreme values (`|v| >= 1e5` or `0 < |v| < 1e-4`) to exponential notation.
- **5+1 surface card wrapping (`sci_viz.css`):** Replaced `repeat(auto-fit, minmax(220px, 1fr))` on `.sv-grid-surfaces` with deterministic breakpoints: `repeat(3, minmax(0, 1fr))` (`>= 860px`, **3×2**), `repeat(2, minmax(0, 1fr))` (`560–859px`, **2×3**), and `1fr` (`< 560px`, **1×6**).

## Sample Integration Code (For Codex `#704` & Agent D)
```html
<link rel="stylesheet" href="/static/sci_viz/sci_viz.css">
<div id="nts-atlas-inspector-host"></div>
<script src="/static/sci_viz/contracts.js"></script>
<script src="/static/sci_viz/atlas_adapters.js"></script>
<script src="/static/sci_viz/charts.js"></script>
<script src="/static/sci_viz/inspector.js"></script>
<script src="/static/sci_viz/mount.js"></script>
<script>
  const inspector = window.NTSSciVizMount.mountAtlasInspector(
    document.getElementById("nts-atlas-inspector-host"),
    {
      mode: "empty",
      listenPostMessage: true,          // opt-in; verifies e.origin === location.origin and namespace === "nts-atlas"
      allowedOrigin: location.origin,
      onSelectionChange: (model) => {
        // Optional hook for host layout or accessibility announcer (Agent D / #702)
        console.debug("inspector state:", model.view, model.dataOrigin.code);
      },
    }
  );

  // Or push enriched selections directly via CustomEvent:
  window.dispatchEvent(new CustomEvent(window.NTSSciVizMount.EVENT_ATLAS_SELECTION, {
    detail: {
      view: "connectome",
      dataMode: "artifact_backed", // or "synthetic_fixture"
      dataset: "ds006644",
      subject: "sub-01",
      threshold: 0.35,
      connectome: { unit: "Pearson r", selectedLabel: "LH_Default_PFC_1", graph },
      provenance: { schema_version: "...", provenance_sha256: "...", pipeline: "...", exported_at: "..." },
    },
  }));
</script>
```

## Exported Artifact Metadata Audit (Faithful Display Gaps)
Inspected against `apps/awareness_studio/src/awareness_studio/integrations/neurotopology_results.py`, `app.py` routes, `#704`, and `#705` (no raw data accessed; no metadata fabricated):

| Exported Artifact / View | Available Now | Missing for Faithful Display |
| :--- | :--- | :--- |
| `ds005620` EEG band power (`/holo-atlas`, `unified_atlas_bridge.mjs`) | Relative scalp-zone power `[0, 1]`, band key, subject/condition | `value_kind`, `metric_id`, explicit `unit`, `recording_id`, `preprocessing_version`, `provenance_sha256`, `data_mode`, paired uncertainty |
| `ds005620` topology / vortex field (`/vortex-field/data`) | `h1_cycles` length (in `state` message), local snapshot triangulation/winding when aligned | `defects.signed_winding` summary counts in bridge message, `value_kind`, `metric_id`, `recording_id`, `preprocessing_version`, `provenance_sha256`, `data_mode` |
| `ds006644` / `ds005917` connectome (`/fmri-connectome/data`) | Centroids (MNI), labels, thresholded edges (`\|r\| >= 0.30`) in full graph; minimal `{ label }` on click | `value_kind`, `metric_id`, explicit `unit`, `recording_id`, `preprocessing_version`, `provenance_sha256`, `data_mode`, parcel MNI coords & incident edges on selection event |
| `ds005620` Mapper graph (`/mapper-graph/data`) | Non-spatial feature-space graph topology | `value_kind`, `metric_id`, `preprocessing_version`, `provenance_sha256`, `data_mode` |
| Reference GLB anatomy (`brain_anatomy.html`) | Named structures, category, side, attribution link | Explicit `value_kind: "reference_geometry"` & model digest (`provenance_sha256`) |
| `neurotopology_results.py` fallback payloads | `status: "unavailable"` / `"not_available"`, `schema_version: "cortex-viewer/v1"` | Remains explicitly `UNAVAILABLE`; exporters must add fields above under separate owner authorization |

## Schema & Adapter Handoff (`NTS.AtlasSelectionPayload.v2`)
Backward-compatible payload that Codex (`#705`, `unified_research_panels.mjs`) can pass to `scientificInspector.setSelection(payload)` (or `clearSelection()` / `setSelection(null)` when switching/clearing views):

```json
{
  "view": "eeg | connectome | topology | anatomy | mapper",
  "dataMode": "artifact_backed | synthetic_fixture | unavailable",
  "value_kind": "measured | derived | reference_geometry | unavailable",
  "identity_verified": true,
  "metric_id": "scalp_zone_rel_band_power",
  "metric_label": "Relative scalp-zone band power",
  "dataset": "ds005620",
  "subject": "sub-01",
  "recording_id": "rec-01-awake",
  "condition": "awake",
  "preprocessing_version": "pipeline-v1.2.0",
  "coordinate_frame": { "id": "fsaverage5_scalp_projection", "label": "EEG projection · fsaverage5" },
  "provenance": {
    "schema_version": "...",
    "provenance_sha256": "...",
    "pipeline": "...",
    "preprocessing_version": "pipeline-v1.2.0",
    "exported_at": "..."
  },
  "uncertainty": {
    "is_paired": true,
    "baseline": 0.42,
    "candidate": 0.35,
    "delta": -0.07,
    "ci_low": -0.12,
    "ci_high": -0.02,
    "interval_label": "95% CI",
    "unit": "relative power (0–1)"
  }
}
```

### `#701`-to-`#740` Handoff Delta (`#740` @ `2f53a37b`)
`#740` already ports `#701` @ `669b7610` identically for `atlas_adapters.js`, `inspector.js`, `sci_viz.css`, `index.html`, `test_scientific_viz_suite.py`, and `SCIENTIFIC_VIZ_SUITE.md`, and adds 3 guards in `mount.js` + matching test coverage in `test_scientific_viz_suite.mjs`. This `#701` update **syncs all 3 `#740` `mount.js` guards** and adds strictly scoped fail-closed conflict checks:

- `sci_viz/mount.js`: synced `generation`/`destroyed` guards, unversioned post-`lastRequestId` drop, and comparison-filter button focus restoration from `#740`.
- `sci_viz/atlas_adapters.js`: added outer-vs-nested `recording_id`, `metric_id`, and `preprocessing_version` (including vs `provenance.preprocessing_version`) conflict detection; added explicit incompatible `coordinate_frame` detection (`COORDINATE_FRAME_CONFLICT`, suppressing values, uncertainty, and comparisons).
- `sci_viz/inspector.js`: renders `COORDINATE FRAME CONFLICT` danger badge in `Value & Units` and `Coordinate Frame` rows.
- `tests/test_scientific_viz_suite.mjs`: synced `#740`'s fetch-race and unversioned-drop assertions; added adversarial regression tests for recording/metric/preprocessing conflicts, incompatible coordinate frames, and cross-selection state isolation.

### Exact `#701`-to-`#705` Port Delta (Single-Copy Sync Guide for Codex)
`#705` (`9d717ac12f8a8e1df76793955e71304d3f36d9fb`) currently pins `#701`'s older `08c6d542` snapshot plus two Codex guards in `atlas_adapters.js`. This `#701` update **incorporates both Codex guards** so Codex can replace `sci_viz/*` in `#705` once with zero regressions:

| Path | `#705` @ `9d717ac1` vs `#701` `08c6d542` | Delta to Port from New `#701` Head |
| :--- | :--- | :--- |
| `sci_viz/atlas_adapters.js` | Modified by Codex (`ambiguous_parcel_labels`, `unit_undeclared`) | Incorporates case-insensitive `duplicate_parcel_labels` + `unit_undeclared` guard; adds `VALUE_KINDS`, EEG `unitDeclared` (no invented unit), `source`, `requestId`, `parcelCleared`, `adaptPairedUncertainty` (metric/subject/condition/unit compatibility), `adaptComparisonSmallMultiples`, `long_parcel_connectome` fixture |
| `sci_viz/inspector.js` | Identical to `08c6d542` | Adds value-kind badge, `Source`, `Metric Identity`, `Rec.`, `Preprocessing Version`, `IDENTITY`/`PROVENANCE CONFLICT` badges, `.sv-id-text` + full SHA `title`, `UNAVAILABLE (undeclared)` unit fallback, and `renderComparisonSmallMultiples` |
| `sci_viz/sci_viz.css` | Identical to `08c6d542` | Adds `@container sv-inspector` (`<= 440px` stacked kv & `2`-col surfaces; `<= 280px` `1`-col surfaces, stacked zone bars & edge rows), `@container sv-suite`, `.sv-id-text`, `.sv-warning-banner`, and comparison small-multiple styles (fixes `#707`'s `265px` connectome sidebar wrapping) |
| `sci_viz/mount.js` | Identical to `08c6d542` | Adds `requestId` stale-response dropping (`getDroppedStaleCount()`, `onStaleDropped`), `clearSelection({ requestId })`, `detail: null`/`{ clear: true }` clearing, and delegated `[data-sv-compare-filter]` click handling |
| `sci_viz/index.html` | Identical to `08c6d542` | Adds `Connectome (Long ID Synthetic)` preview button |
| `sci_viz/charts.js` | Identical to `08c6d542` | Unchanged since `08c6d542` |
| `sci_viz/contracts.js` | Identical to `08c6d542` | Unchanged since `08c6d542` |
| `tests/test_scientific_viz_suite.mjs` | Identical to `08c6d542` | Expanded with value-kind, identity/provenance conflict, stale `requestId`, paired compatibility, comparison small-multiples, duplicate labels, `unit_undeclared`, clearing, and narrow-panel checks |
| `tests/test_scientific_viz_suite.py` | Not in `#705` | Optional copy for FastAPI static-serving & container-query CSS verification |
| `docs/SCIENTIFIC_VIZ_SUITE.md` | Identical to `08c6d542` | Updated audit, schema handoff, and this delta table |

### Minimal Integration Instructions for `#705`
- **No breaking change:** `window.NTSSciVizMount.mountAtlasInspector(host, {})` and `setSelection(e.detail)` keep the exact `#705` call signature.
- **Clear on view change / deselect:** Call `scientificInspector.clearSelection({ requestId })` (or dispatch `nts:atlas-selection` with `detail: null` or `{ clear: true }`).
- **Avoid duplicate merges:** `#705` currently pins a copy of `sci_viz/*` from `08c6d542` (plus the 2 `atlas_adapters.js` guards now merged into `#701`). Replace `sci_viz/*` in `#705` once from `#701`'s new head SHA instead of merging both PR copies separately.

## Remaining Contract Gaps in PR `#704` / `#705`
1. **No `provenance` or `data_mode` in `nts-atlas` `postMessage` envelopes:** Bare messages from `unified_atlas_bridge.mjs` and `unified_connectome.mjs` classify as `UNKNOWN ORIGIN` with `provenance: UNAVAILABLE` until enriched by the host.
2. **Topology winding counts omitted from summary message:** `unified_atlas_bridge.mjs` posts `cycles` (`h1_cycles.length`) but omits `defects.signed_winding` positive/negative/net counts, so those rows explicitly display `UNAVAILABLE (not in summary message)`.
3. **Connectome graph unit forwarded as `"correlation"` in `#705`:** Accepted by `VALID_CONNECTOME_UNITS`, while undeclared connectome units now abstain (`unit_undeclared`).
4. **No six-surface (`N/F/A/C/R/P`) payload in `#704` / `#705`:** Surfaces absent from the selection event render explicitly as `UNAVAILABLE`.
5. **No paired uncertainty payload exported by `#704` / `#705`:** Inspector suppresses uncertainty unless compatible paired metadata + interval + provenance + unit are supplied.
