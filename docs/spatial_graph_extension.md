# Spatial Research Dependency Graph Extension

Isolated spatial visualization extension for the **NeuroTopology-Sim** Command Centre, designed to mount alongside Codex draft **#699** (`codex/spatial-command-deck-20261231`) without modifying any of #699's 19 files.

## Guardrails

All fixtures, metadata adapters, and mounted UI surfaces preserve:

- `standing = "HOLD / CONDITIONAL"`
- `scientific_pass = false`
- `asankhata_firewall_intact = true`
- `numerical_mode = "DIAGNOSTIC_FLOAT_ONLY"`
- Zero real brain recordings, zero fabricated experimental results, zero external CDN dependencies.

## Owned Files (Zero Overlap with #699)

| File | Global / Export | Purpose |
|---|---|---|
| `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_fixtures.js` | `window.NTSSpatialGraphFixtures` | Deterministic synthetic graph (`SYNTHETIC_FIXTURE`) and fail-closed repository-metadata adapter (`REPO_METADATA`). |
| `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_layout.js` | `window.NTSSpatialGraphLayout` | Deterministic 3D layout modes (`workflow`, `evidence`, `computational`), semantic zoom, clustering, and rendering budgets. |
| `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_renderer.js` | `window.NTSSpatialGraphRenderer` | Minimalist dark spaceship Canvas 2D perspective renderer with graceful accessible HTML fallback. |
| `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_extension.js` | `window.NTSSpatialGraphExtension` | Orchestration shell, provenance badge, toolbar, and node/edge inspector. |
| `apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_extension.css` | `.nts-sge-*` | Scoped stylesheet (zero class collision with #699's `.spatial-*`). |
| `apps/awareness_studio/tests/test_spatial_graph_fixtures.mjs` | Node test | Provenance distinction and fail-closed metadata abstention. |
| `apps/awareness_studio/tests/test_spatial_graph_layout.mjs` | Node test | Determinism, 3 layout modes, cycle handling, semantic zoom, expansion, and budgets. |
| `apps/awareness_studio/tests/test_spatial_graph_extension.mjs` | Node test | Mount/destroy, fallback rendering, selection, expansion, edge inspection, callbacks. |

## Optional Integration Interface for Codex #699

No files in #699 are modified by this PR. When ready to mount this extension as an optional panel/tab beside #699's existing viewport, connectome, WebXR, and navigation:

```html
<link rel="stylesheet" href="/static/spatial_graph_extension.css">
<script src="/static/spatial_graph_fixtures.js"></script>
<script src="/static/spatial_graph_layout.js"></script>
<script src="/static/spatial_graph_renderer.js"></script>
<script src="/static/spatial_graph_extension.js"></script>
```

```js
const extController = window.NTSSpatialGraphExtension.mount(containerEl, {
  initialMode: 'workflow', // 'workflow' | 'evidence' | 'computational'
  metadata: optionalCatalogJson, // omits -> uses SYNTHETIC_FIXTURE explicitly
  onSelectNode: (node) => { /* inspect */ },
  onSelectEdge: (edge) => { /* inspect */ },
  onModeChange: (mode) => { /* telemetry */ },
  onStageSync: (stageId) => { /* optional sync with #699 prepare/compare/review */ },
  budgets: { maxNodes: 160, maxEdges: 320, maxLabels: 48 },
});
```

### Controller API

- `setMode('workflow' | 'evidence' | 'computational')`
- `setGraph(graphObject)`
- `setRepositoryMetadata(inventoryPayload)` (abstains cleanly on invalid/empty payloads)
- `selectNode(id)` / `selectEdge(id)` / `toggleExpand(id)`
- `setZoom(z)` / `zoomBy(factor)` / `reset()`
- `getState()` / `destroy()`

## Layout Modes & Semantic Zoom

- **`workflow`**: three-stage progression (`prepare` -> `compare` -> `review`) with cluster orbits and expanded child nodes.
- **`evidence`**: concentric rings (`input`, `control`, `diagnostic`, `gate`) placing unresolved gates on the outer ring.
- **`computational`**: Kahn topological DAG layering (deterministic, cycle-safe fallback).
- **Semantic zoom LOD**: `zoom < 0.85` -> `cluster` (aggregates collapsed child edges), `0.85 <= zoom < 1.55` -> `stage`, `zoom >= 1.55` -> `detail`.

## Controls

- Pointer: drag to orbit, scroll wheel to zoom, click node/edge to inspect, double-click node to expand/collapse.
- Keyboard: `Arrow` keys orbit, `+`/`-` zoom, `Home` reset, `Enter`/`Space` cycle node selection, `1`/`2`/`3` switch layout modes.

## Limitations

- Uses a zero-dependency Canvas 2D perspective projection rather than WebGL/Unity runtime; real Unity/WebXR headset rendering remains separate.
- Synthetic fixture nodes are conceptual placeholders and do not represent empirical brain connectivity, EEG features, or validated scientific claims.
- Node tests exercise headless fallback rendering; interactive pointer hit-testing should also be smoke-tested in a live browser when wired into #699.
