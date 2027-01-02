# Anatomy Spatial Registration & Interactive Workstation Layer

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.
>
> Reference anatomy is **not** individual participant anatomy or clinical evidence. Zero external dependencies. Standalone browser (`window.NTSAnatomy*`) and CommonJS (`module.exports`) modules extending draft PR `#706` with zero overlap against PRs `#704`, `#705`, or `#707`.

## Module Inventory

| Module | Browser Global | Purpose |
|---|---|---|
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_asset_provenance.js` | `window.NTSAnatomyProvenance` | `REFERENCE_TEMPLATE` vs `PARTICIPANT_SPECIFIC` classification, SHA-256 digest pinning (`verifyAssetDigest`), duplicate-ID detection (`detectDuplicateNodeIds`), per-structure HCP/CC BY-SA 4.0 attribution (`getStructureLicenseAttribution`), and fail-closed pairing checks |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_coordinate_transforms.js` | `window.NTSAnatomyTransforms` | Coordinate-frame (`MNI152NLin2009cAsym`, `MNI152NLin6Asym`, `fsaverage`, `fsaverage5`, `GLB_SCENE_LOCAL`, `SUBJECT_NATIVE_T1W`), unit (`mm`/`m`), orientation (`RAS+`/`LPS+`), direction (`forward`/`inverse`), 4×4 affine invertibility, nonlinear-warp rejection, and full registration-contract binding (`validateRegistrationContract`) |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_hierarchy_lod.js` | `window.NTSAnatomyHierarchyLOD` | Pure-JS GLB parser (`parseGlbMeshStats`), empirical GLB/manifest coordinate-semantics audit (`auditGlbAndManifestSemantics`), strict duplicate-ID hierarchy index, related-structure lookup (`findRelatedStructures`), real-GLB vs heuristic LOD planner with budget-exhaustion tracking, and CPU-only timing (`gpu_fps_measured: false`) |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_registration_bridge.js` | `window.NTSAnatomyRegistrationBridge` | Minimal facade connecting the modules with `validateRegistrationBinding`, `inspectStructure`, `auditCoordinateSemantics`, and `textContent`-safe `formatOverlayAbstention` (`nts-atlas` namespace) |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_workstation_demo.js` | `window.NTSAnatomyWorkstationDemo` | Standalone demonstration and Node CLI verifier showing GLB audit, structure selection/related highlighting, HCP vs Z-Anatomy license inspection, real-GLB LOD planning, and visible abstentions on unregistered overlays |
| `apps/awareness_studio/src/awareness_studio/web/static/anatomy_registration_preview.js` | `window.NTSAnatomyRegistrationPreview` | Isolated preview adapter for explicitly supplied transforms over reference-space points, parcel centroids, sensor projections, and corresponding landmarks (`DISPLAY_STATES`, `geometrically_verified` vs `declared_only`, deterministic synthetic fixtures) |

Test suites (offline via `node --test`):
- `apps/awareness_studio/tests/test_anatomy_spatial_registration.mjs`
- `apps/awareness_studio/tests/test_anatomy_adversarial_and_demo.mjs`
- `apps/awareness_studio/tests/test_anatomy_registration_preview.mjs`

Run the standalone CLI demo:

```bash
node apps/awareness_studio/src/awareness_studio/web/static/anatomy_workstation_demo.js
```

## Audited `brain.glb` & `manifest.json` Coordinate Semantics

Verified directly against the committed files under `apps/awareness_studio/src/awareness_studio/web/static/anatomy/`:

| Property | Value |
|---|---|
| `brain.glb` SHA-256 | `4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec` (3,593,216 bytes) |
| `manifest.json` SHA-256 | `a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0` |
| Manifest ↔ GLB alignment | `373` manifest nodes ↔ `373` GLB nodes ↔ `373` GLB meshes (`0` duplicates, `0` missing `bx_id`, `0` unmatched, `0` node transforms, `0` non-indexed primitives) |
| Total geometry | `677,991` vertices · `1,041,413` triangles (`min: 58`, `max: 56,192`, `avg: 2,792`) |
| Global bounding box (scene meters) | min `[-0.07624, 1.10492, -0.11238]`, max `[0.07624, 1.70187, 0.08802]` |
| Observed axis signs (`GLTF_Y_UP_LSA_SCENE_LOCAL`) | `+X ≈ Left` (`left` mean `+0.02247 m`, `right` `-0.02232 m`, `median` `+0.00004 m`); `+Y ≈ Superior` (`Frontal` `+1.64657 m`, `Brainstem` `+1.59395 m`, `Cerebellum` `+1.58714 m`); `+Z ≈ Anterior` (`Frontal` `+0.03165 m`, `Occipital` `-0.07568 m`) |
| Categories / core / HCP-derived | `11` categories / `261` `core: true` / `42` HCP-derived (`CIT168 (Pauli 2018)`, `CIT168 amygdala (Tyszka 2016)`, `Najdenovska 2018`, `Neudorfer 2020`) / `331` `Z-Anatomy / BodyParts3D` |
| Licence & terms | `CC-BY-SA-4.0` plus WU-Minn HCP Open Access Data Use Terms for the 42 HCP-derived meshes (`64` white-matter meshes removed per `ATTRIBUTION.md`) |
| Registration status | `UNREGISTERED_DISPLAY_ASSET` (`orientation: "UNSPECIFIED"`, `registration_inferred: false`) |

### Real Triangle Totals by Category (`brain.glb`)

| Category | Triangles |
|---|---:|
| `cranial_nerves` | 259,736 |
| `arteries` | 259,582 |
| `cerebellum` | 150,509 |
| `cortex` | 113,066 |
| `veins_sinuses` | 94,440 |
| `brainstem` | 57,090 |
| `meninges_dura` | 23,668 |
| `deep_grey` | 23,545 |
| `ventricles` | 21,201 |
| `diencephalon` | 33,088 |
| `white_matter` | 5,488 |
| **Total** | **1,041,413** |

Matching structure labels or meter units **never** establish registration to `MNI152NLin2009cAsym`, `MNI152NLin6Asym` (used by `#705`'s Schaefer-100 connectome), `fsaverage`, `fsaverage5` (used by `#705`'s scalp EEG projection), or `SUBJECT_NATIVE_T1W`.

## Supported Coordinate Frames & Registration Binding Contract

Supported frames: `MNI152NLin2009cAsym`, `MNI152NLin6Asym`, `fsaverage`, `fsaverage5`, `GLB_SCENE_LOCAL`, `SUBJECT_NATIVE_T1W`.
Supported units: `mm`, `m`.
Supported orientations: `RAS+`, `LPS+`.
Supported transform directions: `forward`, `inverse`.
Supported transform model: `affine_4x4` only (nonlinear warps are rejected).

`validateRegistrationContract` requires:
- `contract_id`, `source_asset_id`, `target_asset_id`, `transform_id`
- Pinned 64-char hex `source_asset_sha256` and `target_asset_sha256` (checked against asset descriptors and optional caller expectations)
- `transform_model: "affine_4x4"` (rejects `syn`, `bspline`, `displacement_field`, `spherical_surface`, `is_nonlinear: true`, `nonlinear_field`)
- `provenance`: `{ method, software, created_at (ISO), verified_by }`
- `validity`: `{ status: "VALID", expires_at? (ISO) }` evaluated against `evaluationTimeIso`

### Key Abstention Codes

- Provenance / integrity: `STALE_ASSET_DIGEST`, `DUPLICATE_STRUCTURE_ID`, `DUPLICATE_GLB_NODE_ID`, `MISSING_LICENSE`, `MISSING_ATTRIBUTION`, `INVALID_GOVERNANCE_OVERRIDE`
- Registration / pairing: `MISSING_SUBJECT_TEMPLATE_REGISTRATION`, `INVALID_REGISTRATION_CONTRACT`, `EXPIRED_REGISTRATION_CONTRACT`, `INVALID_REGISTRATION_STATUS`, `MISSING_REGISTRATION_PROVENANCE`
- Coordinates / transforms: `MISSING_TRANSFORM_CROSS_FRAME`, `LABEL_OR_UNIT_MATCH_NOT_REGISTRATION`, `UNSUPPORTED_NONLINEAR_WARP`, `UNIT_MISMATCH`, `ORIENTATION_MISMATCH`, `ATLAS_IDENTITY_MISMATCH`, `DIRECTION_MISMATCH`, `TRANSFORM_FRAME_MISMATCH`, `TRANSFORM_UNIT_MISMATCH`, `TRANSFORM_ORIENTATION_MISMATCH`, `TRANSFORM_ATLAS_MISMATCH`, `INVALID_AFFINE_MATRIX`, `SINGULAR_TRANSFORM`, `INVALID_POINT_INPUT`
- GLB / hierarchy / LOD: `INVALID_GLB_HEADER`, `INVALID_GLTF_JSON`, `GLB_NOT_LOADED`, `MANIFEST_SCHEMA_INVALID`, `MANIFEST_NOT_LOADED`, `STRUCTURE_NOT_FOUND`, `UNSUPPORTED_LOD_TIER`

## LOD & Selective Loading Honesty Contract

| Tier | `maxMeshes` | `maxTriangles` | Selection Rule |
|---|---|---|---|
| `coarse` | `120` | `60,000` | `core: true` in `cortex`, `brainstem`, `cerebellum`, `diencephalon`, `deep_grey` (or caller `selectedCategories`), sorted by `(categoryPriority, id)` |
| `medium` | `270` | `160,000` | All `261` core structures plus up to 9 additional matching structures |
| `fine` | `373` | `350,000` | All matching structures |

- When `glbBuffer`/`glbJson` (or `glbMeshStats`) is provided, `planLOD` uses real glTF accessor triangle counts (`triangle_count_source: "parsed_glb_mesh_stats"`, `is_heuristic_budget: false`).
- When omitted, heuristic estimates (`500` tris / `320` verts per mesh) are explicitly flagged (`triangle_count_source: "heuristic_estimate_no_gltf_parsed"`, `is_heuristic_budget: true`).
- Budget exhaustion reports `budget_exhausted: true`, `exhaustion_reason` (`"none" | "mesh_budget" | "triangle_budget" | "mesh_and_triangle_budget" | "zero_budget"`), and `skipped_oversized_ids`.
- `measurePerformance` sets `gpu_fps_measured: false` and `measurement_scope: "cpu_selection_and_lod_planning_only_not_gpu_fps"`.

## Reproducible Defects Found & Fixed in Integrity Audit

1. **Improper reflections accepted (`IMPROPER_REFLECTION_CHIRALITY_FLIP`):** Matrices with `det < 0` (e.g., `diag(-1, 1, 1, 1)`) were previously accepted because `|det| > 1e-12`, risking silent left ↔ right hemisphere mirroring between right-handed frames. Now rejected while preserving `is_mathematically_invertible: true`, `is_chirality_preserving: false`, `anatomical_registration_verified: false`.
2. **Axis swaps & unflipped `RAS+ <-> LPS+` accepted (`ORIENTATION_AXIS_SWAP_MISMATCH`):** Mathematically invertible 90° swaps and positive-diagonal `RAS+ -> LPS+` transforms passed validation. Now checked against declared orientation diagonal sign dominance (`(+,+,+)` for same orientation; `(-,-,+)` for `RAS+ <-> LPS+`).
3. **1000× unit-scale bugs accepted (`PLAUSIBLE_SCALE_UNIT_MISMATCH`):** `mm -> m` transforms with `|det|^(1/3) ≈ 1` (instead of `0.001`) previously passed. Now constrained to `[0.5, 2.0] × expected_scale_ratio`.
4. **Optional stale manifest/GLB digest pinning (`STALE_ASSET_DIGEST`):** `buildBrainGlbReferenceDescriptor` and `createAtlasRegistrationContext` now accept and verify optional `manifestSha256` and `glbSha256` against committed SHA-256 digests.
5. **Volume-preserving anisotropic scaling accepted (`ANISOTROPIC_SCALE_DISTORTION`):** Matrices like `diag(-0.01, -0.0001, 0.001)` have `det = +1e-9` matching `mm -> m` scale, yet distort axes by `100×`. Column-norm anisotropy ratio `max(‖cᵢ‖) / min(‖cᵢ‖)` is now capped at `MAX_ANISOTROPY_RATIO = 2.0`.

> **Mathematical invertibility ≠ anatomical registration.** Every valid affine response now sets `is_mathematically_invertible: true`, `is_chirality_preserving: true`, `anisotropy_ratio`, and `anatomical_registration_verified: false`.

## Registration-Preview Display States (`anatomy_registration_preview.js`)

| Display State | Meaning | `allow_overlay` |
|---|---|---|
| `REFERENCE_ONLY` | Unregistered `brain.glb` display asset (`GLB_SCENE_LOCAL`, `orientation: "UNSPECIFIED"`) | `false` |
| `DECLARED_TRANSFORM` | Digest-pinned registration contract + affine transform passed geometry checks (still not empirically verified) | `false` |
| `UNVERIFIED_REGISTRATION` | Raw affine transform without pinned registration contract, or landmark residual exceeded threshold | `false` |
| `ABSTAINED_UNREGISTERED` | Missing transform, cross-frame mismatch, reflection, axis swap, unit-scale, or anisotropic distortion | `false` |

Every preview response separates `geometrically_verified` (invertibility, chirality, unit-scale consistency, `anisotropy_ratio`, `max_inverse_error`, landmark residuals) from `declared_only` (`anatomical_registration_verified: false`, `clinical_claim_allowed: false`).

## Missing External Evidence Before Scientific Overlays

`ctx.assessOverlayReadiness()` returns `can_support_scientific_overlays: false` (`UNREGISTERED_DISPLAY_ASSET`) until all 5 external artifacts exist:

1. `certified_anatomical_orientation_spec` (explicit `RAS+`/`LPS+` verified against source geometry)
2. `externally_computed_registration_transform` (audited landmark/surface/volume transform from `GLB_SCENE_LOCAL` to target template)
3. `quantitative_registration_validation_report` (TRE / Dice / surface-distance residuals with uncertainty bounds)
4. `digest_pinned_registration_contract` (source/target SHA-256s, `transform_id`, direction, units, orientation, validity window)
5. `independent_fiducial_or_multirater_verification` (independent anatomical reviewer sign-off)

## Integration Instructions for PR `#740` (`156bc298`) / PR `#705` (`9d717ac1`)

Load the isolated scripts in order (zero edits required inside `#705` until Codex decides to mount them):

```html
<script src="./anatomy_asset_provenance.js"></script>
<script src="./anatomy_coordinate_transforms.js"></script>
<script src="./anatomy_hierarchy_lod.js"></script>
<script src="./anatomy_registration_bridge.js"></script>
<script src="./anatomy_workstation_demo.js"></script>
```

Mount inside `#705`'s `nts-atlas` adapter / inspector shell:

```js
const ctx = window.NTSAnatomyRegistrationBridge.createAtlasRegistrationContext({
  manifestData, // ./anatomy/manifest.json
  glbBuffer,    // optional ArrayBuffer/Uint8Array from ./anatomy/brain.glb
});

// 1. Validate a cross-frame overlay before rendering onto brain.glb (textContent-safe banner):
const check = ctx.validateOverlay(schaeferMni6Spec);
const banner = ctx.formatOverlayAbstention(check);
if (!banner.allow_overlay) {
  statusTitle.textContent = banner.headline; // e.g. "Overlay blocked (MISSING_TRANSFORM_CROSS_FRAME)"
  statusBody.textContent = banner.detail;
}

// 2. Validate a full SHA-256-pinned registration contract (rejects stale digests & nonlinear warps):
const bound = ctx.validateRegistrationBinding({
  sourceAsset,
  registrationContract,
  transformContract,
  evaluationTimeIso: new Date().toISOString(),
});

// 3. Select structure, highlight related anatomy, and display exact license/HCP credit:
const info = ctx.inspectStructure(selectedId);
// info.glb_stats.triangles, info.related.bilateral_partner, info.provenance_license.acknowledgment_text

// 4. Plan selective loading using parsed GLB triangle stats:
const lod = ctx.planLOD({ tier: 'medium', selectedCategories: ['cortex'], maxTriangles: 150000 });
```

## Known Limitations

- Nonlinear warps (ANTs SyN, FreeSurfer spherical, B-spline displacement fields) are intentionally rejected rather than silently approximated as affine matrices.
- `brain.glb` orientation remains `UNSPECIFIED` (`UNREGISTERED_DISPLAY_ASSET`) until an empirically verified registration transform is provided; observed axis means (`GLTF_Y_UP_LSA_SCENE_LOCAL`) are descriptive only.
- `measureLODPerformance` measures CPU planning/selection duration only, not WebGL/WebXR/GPU frame rate.
- No raw participant recordings, licensed downloads, paid services, or clinical claims.
