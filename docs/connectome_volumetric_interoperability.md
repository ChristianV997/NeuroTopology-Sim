# Functional Connectome & Volumetric Interoperability Adapters

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.

These standalone ES modules make functional connectome exports (`ds006644` Schaefer-100 and `ds005917` native KMeans) and NIfTI / `NiiVue` volumetric descriptors (`ds000245` BOLD and structural maps) interoperable with NeuroTopology-Sim's unified atlas contracts without arbitrary coordinate rescaling or false spatial fusion.

## Module Ownership (Isolated from Shared Shell & Active Lanes)

- `apps/awareness_studio/src/awareness_studio/web/static/spatial_adapters/connectome_atlas_adapter.mjs`
- `apps/awareness_studio/src/awareness_studio/web/static/spatial_adapters/volumetric_overlay_adapter.mjs`
- `apps/awareness_studio/src/awareness_studio/web/static/spatial_adapters/index.mjs`
- Tests:
  - `apps/awareness_studio/tests/test_connectome_volume_adapters.mjs`
  - `apps/awareness_studio/tests/test_connectome_volume_adapters.py`

Reuses `unified_atlas_bridge.mjs`, `unified_scene_layers.mjs`, `native_connectome_layer.mjs`, and `anatomy_coordinate_transforms.js` without modifying shared shell (`unified_spatial.*`), `anatomy_scene.mjs`, `workspace_layout/*`, `unified_template_*`, `#756`, or `#757`.

## Declared vs. Verified Coordinate Audit

| Dataset / Modality | Declared vs. Convention Status | Frame / Units / Orientation | Allowed Displays | Never Allowed |
|---|---|---|---|---|
| `ds006644` legacy JSON (`tools/export_ds006644_connectome_for_command_center.py`) | `CONVENTION_INFERRED_UNDECLARED` (exporter omits frame, units, orientation, and atlas SHA-256) | Convention `MNI152NLin6Asym_mm`, `mm`, `RAS+` | `ABSTAIN` by default; separate native MNI viewer only with `acceptConventionDeclaredFrame: true` and `anatomicalRegistrationVerified: false` | Implicit fusion onto `fsaverage`, `fsaverage5`, or unregistered `GLB_SCENE_LOCAL` |
| `ds006644` with `coordinate_frame` + SHA-256 provenance | `DECLARED_MNI_UNVERIFIED_ANATOMY` (or `AFFINE_CONTRACT_VERIFIED_NOT_ANATOMICALLY_CERTIFIED` with `GLB_SCENE_LOCAL` contract) | `MNI152NLin6Asym_mm`, `mm`, `RAS+` | Separate native MNI view, or `GLB_SCENE_LOCAL` via `prepareSceneLayer` when SHA-pinned `affine_4x4` contract validates | Arbitrary rescaling to `GLB_SCENE_LOCAL`, `fsaverage`, or `fsaverage5` |
| `ds005917` KMeans connectome (`fmri_connectome.json`) | `NATIVE_UNNORMALIZED_KMEANS` | Subject-native KMeans clusters (unstandardized) | Standalone `SUBJECT_NATIVE_KMEANS` viewer (`/fmri-connectome?dataset=ds005917`) | Any anatomical atlas, MNI, `fsaverage`, or `GLB_SCENE_LOCAL` overlay |
| `ds000245` / NIfTI volumes (`/volumetric/{subject_id}` in NiiVue) | Header-declared `sform`/`qform` + `xyzt_units` + `orientationEvidence` | Normalized to `mm` + explicit `s`/`ms`/`us` (4D) and `RAS+`/`LPS+` | Standalone `NATIVE_VOLUME_VIEWER`, matched-frame volume overlays (`voxel_to_voxel`), or contract-verified cross-frame / GLB bounds | Overlapping unverified participant on template (`sform_code=1` on `code=4`), wrong subject/session, rescaling to `fsaverage` or unregistered `GLB_SCENE_LOCAL` |

## Public Adapter APIs

### Connectome (`connectome_atlas_adapter.mjs`)

- `parseSchaefer100Metadata(labels, expectedAtlas)`: parses `7Networks_{LH|RH}_{Network}_{Idx}` parcel structure and explicitly sets `correspondenceType: 'LABEL_DECLARED_ONLY'`, `verifiedAgainstNiftiMask: false`.
- `classifyConnectomeCoordinates({ dataset, payload, graph, provenance, registrationContract, crossFrameValidated })`: separates convention-inferred, header-declared, and contract-validated coordinates.
- `filterConnectomeEdges(edges, parcelCount, { threshold, exportFloor, mask, indexRemap })`: preserves signed Pearson correlation weights (`unit: 'pearson_r'`), enforces exporter pruning floor (`>= 0.3`), and drops edges touching masked-out parcels.
- `await evaluateConnectomeInteroperability(request)`: returns `{ status: 'RENDERABLE', nodes, edges, edgeSummary, provenance, nativeSpaceOption, governance }` or `{ status: 'ABSTAIN', code, reason, nativeSpaceOption, governance }`.
- `selectConnectomeParcel(rendered, indexOrLabel)`: computes sorted incident signed edges, degree summary, and provenance-tagged parcel selection (`CLEARED` on `null`).

### Volumetric (`volumetric_overlay_adapter.mjs`)

- `decodeNiftiXyztUnits({ xyztUnits, spatialUnit, temporalUnit })`: decodes NIfTI-1 packed bits and rejects `0` (unspecified) spatial/temporal units.
- `classifyNiftiSpaceCode(sformCode, qformCode)`: rejects code `0` (`UNKNOWN`) and Talairach (`3`) implicit fusion.
- `extractAffineFromNiftiHeader(source, { preferredTransform, affineDisagreementTolerance })`: detects active `sform` vs `qform` conflicts.
- `analyzeAffine4x4Mm(rawAffine, spatialUnit)`: converts to millimetres, verifies invertibility (`SINGULAR_AFFINE` / `DEGENERATE_VOXEL_SPACING`), and preserves valid left-handed `LAS+` NIfTI voxel storage.
- `validateVolumetricMask(mask, spatialDims)`: validates dense boolean arrays or descriptor masks without zero-filling missing masks.
- `validateVolumeDescriptor(input, { requireMask })`: enforces affine, units, orientation evidence, 4D temporal bounds (`frameIndex` and TR), and mask validity.
- `prepareVolumetricOverlay(request)`: validates single-volume NiiVue config, volume-on-volume overlays (computing `overlayVoxelToBaseVoxel` and world overlap), or SHA-pinned `GLB_SCENE_LOCAL` bounds while always offering `nativeSpaceOption` on cross-frame abstention.

## Minimal Integration Example for `#752` (`unified_spatial.mjs` / Future Shell Wiring)

```js
import {
  evaluateConnectomeInteroperability,
  selectConnectomeParcel,
  prepareVolumetricOverlay,
} from '/static/spatial_adapters/index.mjs';

const result = await evaluateConnectomeInteroperability({
  payload: connectomeJson,
  subjectId,
  targetFrame: 'GLB_SCENE_LOCAL',
  threshold,
  mask: parcelMask,
  sourceAsset,
  targetAsset,
  geometryBinding,
  registrationContract,
  transformContract,
  evaluationTimeIso,
});

if (result.status === 'ABSTAIN') {
  // Display result.reason and, when result.nativeSpaceOption.available,
  // offer the separate native viewer button pointing to result.nativeSpaceOption.viewerRoute.
}
```
