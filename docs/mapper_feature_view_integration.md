# Mapper Feature-Space Interactive Visualization (`mapper_feature_view`)

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.

Zero-dependency interactive SVG + accessible directory table visualization for exported Mapper topological graphs, built cleanly on top of `#752` (`7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5`) and `native_topology/adapter.mjs` (`#760`) without modifying shared host files, `workspace_layout/*`, `unified_research_panels.mjs`, or scene modules.

## Owned Isolated Files

- `apps/awareness_studio/src/awareness_studio/web/static/mapper_feature_view/mapper_graph_model.mjs`
- `apps/awareness_studio/src/awareness_studio/web/static/mapper_feature_view/mapper_graph_view.mjs`
- `apps/awareness_studio/src/awareness_studio/web/static/mapper_feature_view/mapper_graph_view.css`
- `apps/awareness_studio/src/awareness_studio/web/static/mapper_feature_view/preview.html`
- `apps/awareness_studio/tests/test_mapper_feature_view.mjs`
- `apps/awareness_studio/tests/test_mapper_feature_view.py`
- `apps/awareness_studio/tests/integration/mapper_feature_view_browser_check.mjs`

## Validation, Layout & Anti-Misinterpretation Guarantees

1. **No New Estimator / Reused Contract:** Non-empty exports pass through `adaptMapperGraph(payload, binding)` and `mapperMemberKey` (`../native_topology/adapter.mjs`), preserving strict checks against dangling edges, self-loops, unshared-member edges, duplicate members, inconsistent `start_s`, and `TOPOLOGY_LIMITS`. Well-formed empty exports (`nodes: []`, `edges: []`) yield `status: 'EMPTY'` rather than fabricated clusters.
2. **Deterministic Feature-Space Layouts (`computeMapperLayout`):**
   - `feature-axes`: plots nodes strictly by exported finite `feature_mean` pairs with labeled ticks and explicit `(feature axis · non-anatomical)` disclaimer; nodes missing an axis value are placed in a labeled `"Missing feature"` gutter rather than zero-filled.
   - `structural`: deterministic FNV-1a/component-seeded stress layout (zero `Math.random()`) used automatically when fewer than two varying finite numeric features are available or when selected explicitly.
3. **Truthful Encodings & Provenance:** Node radius scales strictly with `Math.sqrt(size)` (membership count); node color tracks verified `awake` vs `sedated` member fraction; edge selection displays shared `(subject, condition, window, start_s)` member provenance and Jaccard overlap.
4. **Accessibility & Stale Safety:** Full keyboard control (`Arrow` keys cycle nodes, `Enter`/`Space` select, `+`/`-` zoom, `0`/`Home` reset, `Escape` clear), accessible `<table role="grid">` node directory & view switcher (`Graph + List`, `Graph only`, `Accessible list`), `prefers-reduced-motion` support, `AbortController` async cancellation, and monotonic `ticket` rejection of stale selections.

## Integration Instructions for Codex A (`workspace_layout/layout.mjs` / `unified_spatial.html`)

1. Include `<link rel="stylesheet" href="/static/mapper_feature_view/mapper_graph_view.css">` in `unified_spatial.html`.
2. In `workspace_layout/layout.mjs`'s `mapper` view host (replacing/upgrading the inline circle `<svg>` when ready), mount:

```js
import { mountMapperFeatureView } from '../mapper_feature_view/mapper_graph_view.mjs';

const mapperView = mountMapperFeatureView(panel, {
  binding: {
    source: 'tools/export_mapper_graph_for_vortex_field.py (kmapper.KeplerMapper, MIT-licensed)',
    sourceId: 'pitnn-cohort-ds005620',
    frame: { kind: 'feature-space', id: 'ds005620-mapper' },
  },
  loadMapper: (signal) =>
    fetch('/mapper-graph/data', { signal, credentials: 'same-origin' }).then((r) => r.json()),
  emitWorkspaceEvents: true, // dispatches nts:workspace-mapper-node & nts:workspace-mapper-member
  onSelectMember: ({ member }) => {
    // Declared window identity: { subject, condition, window, start_s }
  },
  onFallback: () => showLegacy(),
});
```

## Verification Summary & Limitations

- Offline synthetic & DOM unit suite (`test_mapper_feature_view.mjs`) + regression check against `test_native_topology_contract.mjs` and `test_workspace_layout_contract.mjs`.
- Offline FastAPI static asset check (`test_mapper_feature_view.py`).
- Real Chromium CDP standalone check (`mapper_feature_view_browser_check.mjs`) on `/static/mapper_feature_view/preview.html` at desktop (`1366x840`) and mobile (`390x844`) with `prefers-reduced-motion: reduce`.
- Limitations: Uses synthetic Mapper exports and offline `/mapper-graph/data` unavailable checks rather than live ds005620 cohort files; host integration into `workspace_layout/layout.mjs` awaits Codex A.
