# Spatial Research Dependency Graph Extension

Isolated spatial visualization extension for the **NeuroTopology-Sim** Command Centre, designed to mount alongside Codex draft **#699** (`codex/spatial-command-deck-20261231`) and **#704** (`codex/unified-spatial-atlas-20261231`) without modifying any shared files (`command_center.*`, `app.py`, `unified_spatial.*`, `unified_atlas_bridge.mjs`).

**Important boundary:** This is a **research dependency graph**, **NOT** a neural connectome and **NOT** an anatomical correspondence map. Every node and inspection event carries `anatomical_correspondence: "NONE_FORBIDDEN"`.

## Guardrails

All fixtures, real-metadata adapters, and UI surfaces enforce:

- `standing = "HOLD / CONDITIONAL"`
- `scientific_pass = false` (inputs asserting `true` are rejected with `ABSTAIN_GUARDRAIL_VIOLATION`)
- `asankhata_firewall_intact = true` (inputs asserting `false` are rejected with `ABSTAIN_GUARDRAIL_VIOLATION`)
- `numerical_mode = "DIAGNOSTIC_FLOAT_ONLY"`
- Zero real brain recordings, zero fabricated scientific results, zero external CDN dependencies.

## Supported Real Read-Only NTS Metadata Schemas (`NTS.SpatialDependencyGraph.v2`)

| Adapter | Source / Endpoint | Schema | Distinction / Firewall |
|---|---|---|---|
| `fromResearchWorkflowUI` | `#699` `GET /command-center/research-workflow` | `nts-research-workflow-ui/v1` | `CODE_PRESENT` maps to `UNVERIFIED_CODE_PRESENCE`; zero inter-lane edges invented unless `depends_on` / `declared_dependencies` is explicitly present. |
| `fromResearchOpsGraph` | `origin/main` `GET /research-ops/graph` | `research-ops-graph/v1` | Maps only declared `governed_by` (`GOVERNANCE_GATE`), `documents`, `belongs_to_group`, and `shares_dataset` edges; drops dangling edges. |
| `fromCommandCenterRegistry` | `origin/main` `GET /command-center/registry` | `command-center-registry/v1` | Abstains with `ABSTAIN_UNAVAILABLE_REGISTRY` when `data_mode === "unavailable"` and all registries are empty. |
| `fromHcpMetadata` | `docs/hcp_protocol_v1.json` + `tools/hcp_connectomics/releases.json` | `NTS.HCPVerificationProtocol.v1` | Preserves `raw_access = NOT_AUTHORIZED`; emits only declared `source` / `sensitivity_release` relations. |
| `fromDatasetOnboardingRegistry` | `configs/btc_icft/dataset_onboarding_registry.json` | Onboarding JSON | Maps declared datasets and contrasts only; zero raw downloads. |
| `fromRepositoryMetadata` | Auto-dispatcher | Any above or generic `{ items: [...] }` | Rejects malformed/empty payloads, guardrail violations, and missing provenance (when `{ requireProvenance: true }`). |
| `loadFromEndpoint` | Caller-supplied `fetchJson` | Any above | Read-only fetch; abstains with `ABSTAIN_FETCH_FAILED` on network/parse failure without silently falling back to synthetic fixtures. |

Every graph payload reports:
- `provenance`: `data_origin` (`SYNTHETIC_FIXTURE` vs `REPO_METADATA`), `source_id`, `source_schema_version`, `adapter_schema`, `evidence_basis`, `verified_evidence_count` (`0` for inventory/file-presence metadata), `declared_dependency_count`, `anatomical_correspondence`, `non_connectome_notice`.
- `diagnostics`: `duplicate_nodes_dropped`, `dangling_edges_dropped`, `self_loops_dropped`, `missing_provenance_fields`.

## Owned Files (Zero Overlap with #699–#704)

- `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_fixtures.js` (`window.NTSSpatialGraphFixtures`)
- `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_layout.js` (`window.NTSSpatialGraphLayout`)
- `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_renderer.js` (`window.NTSSpatialGraphRenderer`)
- `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_extension.js` (`window.NTSSpatialGraphExtension`)
- `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_extension.css` (`.nts-sge-*`)
- `apps/awareness_studio/tests/test_spatial_graph_fixtures.mjs`
- `apps/awareness_studio/tests/test_spatial_graph_layout.mjs`
- `apps/awareness_studio/tests/test_spatial_graph_extension.mjs`
- `apps/awareness_studio/tests/test_spatial_graph_real_metadata.mjs`

## Integration Example (Beside `#699` / `#704`)

Keep `#704`'s anatomical atlas (`unified_spatial.*`, `unified_atlas_bridge.mjs`) strictly separate. Mount this extension inside an adjacent tab or panel:

```html
<link rel="stylesheet" href="/static/spatial_graph_extension.css">
<script src="/static/spatial_graph_fixtures.js"></script>
<script src="/static/spatial_graph_layout.js"></script>
<script src="/static/spatial_graph_renderer.js"></script>
<script src="/static/spatial_graph_extension.js"></script>
```

```js
const ext = window.NTSSpatialGraphExtension.mount(panelEl, {
  initialMode: 'workflow', // 'workflow' | 'evidence' | 'computational'
  edgeFilterMode: 'all',   // 'all' | 'mode_focused'
  onSelectNode: (node) => { /* update side readout */ },
  onSelectEdge: (edge) => { /* inspect relation_class */ },
  onModeChange: (mode) => { /* sync UI state */ },
  onStageSync: (stageId) => { /* optional sync with #699 prepare/compare/review */ },
  onViewLink: (viewLink, node) => {
    // Navigate to existing workspace view (e.g. '/command-center#research-workflow').
    // NEVER map a research node to an anatomical brain region.
  },
  onInspectEvent: (event) => {
    // Structured event with anatomical_correspondence: 'NONE_FORBIDDEN'.
  },
  budgets: { maxNodes: 160, maxEdges: 320, maxLabels: 48 },
});

// Load authorized read-only repository metadata (fails closed on error/abstention):
await ext.loadEndpoint(
  (url) => fetch(url).then(r => { if (!r.ok) throw new Error(r.statusText); return r.json(); }),
  '/research-ops/graph'
);
```

### `#703` E2E Compatibility Contract Preserved
- Loads the exact 4 scripts (`spatial_graph_fixtures.js`, `spatial_graph_layout.js`, `spatial_graph_renderer.js`, `spatial_graph_extension.js`).
- `ctrl.setRepositoryMetadata({ scientific_pass: true })` returns **`false`** and sets `status: "ABSTAIN_GUARDRAIL_VIOLATION"`.
- `getState()` preserves `HOLD / CONDITIONAL` via `guardrails.standing`.

## Unresolved Optional Backend Requirements for Codex
1. In `#699` `research_workflow_ui.py` (`nts-research-workflow-ui/v1`), lanes currently report `requirements` (marker paths) without inter-lane dependencies. If Codex wants real computational DAG edges between lanes, add an optional `declared_dependencies: [{ source, target, label }]` list (or per-lane `depends_on: [...]`). Until then, this adapter intentionally emits zero guessed lane-to-lane edges.
2. In `#704` (`unified_spatial.html` / `unified_spatial.mjs`), add an optional "Research Dependencies" tab hosting the mount snippet above and wire `onViewLink` only to existing non-anatomical routes (`/command-center#research-workflow`, `/command-center#workbench`, `/command-center#registry`, `/research-ops/file?path=...`).

## Limitations
- Zero-dependency Canvas 2D perspective projection (no WebGL/Unity runtime embedded); Unity/WebXR headset rendering remains separate.
- `verified_evidence_count` is always `0` for file-presence/inventory inputs until an authorized, independently verified evidence ledger backend exists.
- Automated Node tests cover headless fallback rendering, schemas, and real committed JSON fixtures; interactive pointer hit-testing should be smoke-tested in a browser once mounted alongside `#699`/`#704`.
