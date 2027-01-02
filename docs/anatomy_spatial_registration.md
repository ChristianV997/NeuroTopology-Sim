# Anatomy Spatial Registration & Realism Modules

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.
>
> Zero external dependencies. Standalone browser (`window.NTSAnatomy*`) and CommonJS (`module.exports`) modules added without modifying any shared Unified 3D Atlas, backend, or PR `#699`–`#705` files.

## Module Inventory

| Module | Browser Global | Purpose |
|---|---|---|
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_asset_provenance.js` | `window.NTSAnatomyProvenance` | Explicit `REFERENCE_TEMPLATE` vs `PARTICIPANT_SPECIFIC` classification, atlas identity/SHA-256 validation, HCP/CC BY-SA 4.0 provenance accounting, and fail-closed pairing guard |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_coordinate_transforms.js` | `window.NTSAnatomyTransforms` | Coordinate-frame, unit (`mm`/`m`), orientation (`RAS+`/`LPS+`), direction (`forward`/`inverse`), 4×4 affine invertibility, and fail-closed overlay/point-cloud validation |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_hierarchy_lod.js` | `window.NTSAnatomyHierarchyLOD` | Manifest hierarchy builder (`category -> region -> structure` + TA2 index), `'median' -> 'midline'` hemisphere normalization, deterministic structure selection, LOD/selective-loading budget planner, and CPU-side performance measurement |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_registration_bridge.js` | `window.NTSAnatomyRegistrationBridge` | Minimal read-only facade connecting the three modules for Codex (`#704`/`#705`) integration |

Test suite: `apps/awareness_studio/tests/test_anatomy_spatial_registration.mjs` (runs offline via `node --test`).

## Grounded Reference Asset (`brain.glb` / `manifest.json`)

Measured directly from the committed files under `apps/awareness_studio/src/awareness_studio/web/static/anatomy/`:

| Property | Value |
|---|---|
| `brain.glb` SHA-256 | `4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec` (3,593,216 bytes) |
| `manifest.json` SHA-256 | `a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0` |
| glTF geometry (measured from accessors) | `373` meshes / `373` nodes / `677,991` vertices / `1,041,413` triangles |
| glTF bounding box (scene meters, Y-up) | min `[-0.0762, 1.1049, -0.1124]`, max `[0.0762, 1.7019, 0.0880]` |
| Categories / core count | `11` categories / `261` `core: true` nodes |
| HCP-derived meshes | `42` (`CIT168 (Pauli 2018)`, `CIT168 amygdala (Tyszka 2016)`, `Najdenovska 2018`, `Neudorfer 2020`) |
| Remaining meshes | `331` (`Z-Anatomy / BodyParts3D`); `64` white-matter meshes removed per `ATTRIBUTION.md` |
| Licence & terms | `CC-BY-SA-4.0` plus WU-Minn HCP Open Access Data Use Terms for the 42 HCP-derived meshes |
| Coordinate frame / orientation status | `GLB_SCENE_LOCAL`, `units: "m"` (unverified registration), `orientation: "UNSPECIFIED"` (`UNREGISTERED_DISPLAY_ASSET`) |

Because `brain.glb` sits in an unregistered standing-body glTF Y-up frame (`y ≈ 1.10–1.70 m`), overlaying MNI152 (`mm`, `RAS+`) or `fsaverage` coordinates directly onto `brain.glb` without an explicit transform contract **fails closed** by design.

## Supported Coordinate Frames & Fail-Closed Rules

Supported frames: `MNI152NLin2009cAsym`, `fsaverage`, `fsaverage5`, `GLB_SCENE_LOCAL`, `SUBJECT_NATIVE_T1W`.
Supported units: `mm`, `m`.
Supported orientations: `RAS+`, `LPS+`.
Supported transform directions: `forward`, `inverse`.

### Abstention Codes

- `INVALID_DESCRIPTOR` / `INVALID_ANATOMY_CLASS` / `MISSING_LICENSE` / `MISSING_ATTRIBUTION`
- `INVALID_GOVERNANCE_OVERRIDE` (rejects `scientific_pass !== false`, `asankhata_firewall_intact !== true`, or `clinical_claim_allowed !== false`)
- `MISSING_SUBJECT_TEMPLATE_REGISTRATION` / `INVALID_REGISTRATION_CONTRACT`
- `MISSING_TRANSFORM_CROSS_FRAME` (never silently overlays MNI, `fsaverage`, `fsaverage5`, `GLB_SCENE_LOCAL`, or `SUBJECT_NATIVE_T1W`)
- `UNIT_MISMATCH` / `ORIENTATION_MISMATCH` / `ATLAS_IDENTITY_MISMATCH`
- `INVALID_TRANSFORM_CONTRACT` / `DIRECTION_MISMATCH` / `TRANSFORM_FRAME_MISMATCH` / `TRANSFORM_UNIT_MISMATCH` / `TRANSFORM_ORIENTATION_MISMATCH` / `TRANSFORM_ATLAS_MISMATCH`
- `INVALID_AFFINE_MATRIX` / `SINGULAR_TRANSFORM` / `INVALID_POINT_INPUT`
- `MANIFEST_SCHEMA_INVALID` / `MANIFEST_NOT_LOADED` / `UNSUPPORTED_LOD_TIER`

## LOD & Selective Loading Budgets

Default tiers aligned with `manifest.json` (`261` core / `373` total):

| Tier | `maxMeshes` | `maxTriangles` | Selection Rule |
|---|---|---|---|
| `coarse` | `120` | `60,000` | `core: true` in `cortex`, `brainstem`, `cerebellum`, `diencephalon`, `deep_grey` (or caller `selectedCategories`), sorted by `(categoryPriority, id)` |
| `medium` | `270` | `160,000` | All `261` core structures plus up to 9 additional matching structures |
| `fine` | `373` | `350,000` | All matching structures |

> `manifest.json` does not include per-node triangle counts. When callers omit `meshStatsById`, the planner uses an explicit heuristic (`500` triangles / `320` vertices per mesh) and marks `triangle_count_source: "heuristic_estimate_no_gltf_parsed"`. Passing real per-mesh glTF stats switches `triangle_count_source` to `"caller_supplied_gltf_stats"`. `measureLODPerformance` measures **CPU-side selection/planning only**, not WebGL/GPU frame rates.

## Minimal Codex Integration Instructions (`#704` / `#705`)

Load the four scripts in order (no shared files modified by this PR):

```html
<script src="./anatomy_asset_provenance.js"></script>
<script src="./anatomy_coordinate_transforms.js"></script>
<script src="./anatomy_hierarchy_lod.js"></script>
<script src="./anatomy_registration_bridge.js"></script>
```

Mount inside the Unified Atlas shell or adapter:

```js
const ctx = window.NTSAnatomyRegistrationBridge.createAtlasRegistrationContext({
  manifestData, // loaded from ./anatomy/manifest.json
});

// 1. Refuse cross-frame silent overlays before rendering any marker or mesh layer:
const check = ctx.validateOverlay(sourceSpec, targetSpec, transformContract);
if (!check.ok) {
  showAbstentionBanner(check.abstention_code, check.reason);
  return;
}

// 2. Transform points only after validation passes:
const moved = ctx.transformPoints(points, sourceSpec, targetSpec, transformContract);

// 3. Drive selective loading & hierarchy filters:
const leftCortex = ctx.selectStructures({ category: 'cortex', hemisphere: 'left', coreOnly: true });
const lodPlan = ctx.planLOD({ tier: 'coarse' }); // or pass meshStatsById parsed from brain.glb
```

## Known Limitations

- Nonlinear warps (e.g., ANTs SyN, FreeSurfer spherical registration) are not executed in this client-side JS module; only explicit 4×4 affine transforms are validated and applied.
- Per-node triangle/vertex counts for `brain.glb` are not stored in `manifest.json`; the default LOD planner uses clearly labeled heuristics unless the caller passes `meshStatsById` extracted from the GLB.
- `brain.glb` orientation is intentionally left `UNSPECIFIED` until an empirically verified anatomical registration transform is supplied.
- No real participant recordings, clinical validations, or WebGL/WebXR frame-rate claims are included.
