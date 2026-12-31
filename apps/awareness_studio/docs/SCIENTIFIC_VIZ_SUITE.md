# Scientific Visualization Suite (Complementary to Codex Draft `#699`)

Isolated, read-only scientific chart modules served from `apps/awareness_studio/src/awareness_studio/web/static/sci_viz/`.
Does **not** recreate `#699`'s spatial mesh, workflow inventory, stage navigation, or existing Brain Atlas, and makes **zero** edits to shared entrypoints (`app.py`, `command_center.html`, `command_center.js`, `spatial_*.js`).

## Governance Locks
- Standing: `HOLD / CONDITIONAL`
- `scientific_pass = false`
- `asankhata_firewall_intact = true`
- `DIAGNOSTIC_FLOAT_ONLY = true`
- Missing/absent data renders explicitly as `UNAVAILABLE` (never zero-filled, imputed, or fabricated).

## Modules
| File | Global / Export | Purpose |
| :--- | :--- | :--- |
| `sci_viz.css` | Stylesheet | Responsive grids, missingness hatching, `:focus-visible`, tooltip, `prefers-reduced-motion`. |
| `contracts.js` | `NTSSciVizContracts` | Adapts documented read-only payloads (`adaptReadOnlyContracts`) and provides `SYNTHETIC_FIXTURES`. |
| `charts.js` | `NTSSciVizCharts` | Accessible HTML/SVG renderers for all 4 panels (N/F/A/C/R/P small multiples, paired comparisons with CI & provenance, separated signal preservation, split lineage & abstention). |
| `mount.js` | `NTSSciVizMount` | Minimal `mountScientificVizSuite(container, options)` hook with keyboard/hover tooltips and `AbortController` read-only fetch. |
| `index.html` | Standalone preview | Accessible at `/static/sci_viz/index.html` on `SYNTHETIC_FIXTURES`. |

## Read-Only Contract Mappings
- **`surfaces` (`N/F/A/C/R/P`):** Expects optional keyed map `{ N, F, A, C, R, P }` of `{ value, unit, series, status, missingReason }`. Any missing or non-finite entry renders `UNAVAILABLE`.
- **`pairedComparisons`:** Expects `{ id, label, baseline, candidate, delta, ci_low, ci_high, metric, n_units, unit_kind, data_mode, provenance_sha256 }`.
- **`integration` (`NTS.SignalPipelineIntegration.v1`) / `challenge` (`NTS.SyntheticChallenge.v1`):** Maps `signal_error_mse` / `signal_error.l2`, `prediction_flip_rate`, and `clean_log_loss` / `perturbed_log_loss` into **three separate panels** (never collapsed).
- **`splitLineage` (or `integration` participant arrays):** Maps `train_count`, `validation_count`, `test_count`, `purged_count`, `participant_disjoint`, and `abstention_reasons`.
- **`overview` (`/command-center/overview`):** Reads `data_mode` without implying live EEG.

## Minimal Integration Hook (For Codex `#699` Coordination)
```html
<link rel="stylesheet" href="/static/sci_viz/sci_viz.css">
<div id="nts-sci-viz-host"></div>
<script src="/static/sci_viz/contracts.js"></script>
<script src="/static/sci_viz/charts.js"></script>
<script src="/static/sci_viz/mount.js"></script>
<script>
  const viz = window.NTSSciVizMount.mountScientificVizSuite(
    document.getElementById("nts-sci-viz-host"),
    { mode: "read_only_fetch", baseUrl: "" } // or { data: normalizedPayload } / { mode: "fixture" }
  );
</script>
```
