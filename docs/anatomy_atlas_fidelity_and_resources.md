# Anatomical Resource Registry & `fsaverage5` Fidelity Validator

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.
>
> Isolated addition branched from `codex/unified-atlas-workstation-integration-20270103` (`35b30347`) with zero edits to shared `unified_spatial.*`, `workspace_layout/*`, `unified_template_scene.mjs`, `unified_template_layers.mjs`, `unified_scene_layers.mjs`, or PR `#747` files.

## Audited Repository Resources & Licenses

| Resource ID | Bundled Path | SHA-256 / Resolution | Frame / Orientation | License & Terms |
|---|---|---|---|---|
| `fsaverage5_pial` | `apps/awareness_studio/src/awareness_studio/web/static/data/fsaverage5_pial.json` | `2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b` (`792,191` B, `20,484` verts, `40,960` faces, `10,242` LH / `10,242` RH) | `fsaverage5` · `mm` · `RAS+` | FreeSurfer Software License (packaged via `nilearn` BSD-3-Clause) |
| `brain_glb_z_anatomy` | `apps/awareness_studio/src/awareness_studio/web/static/anatomy/brain.glb` + `manifest.json` | `4894ad3c...` (`373` meshes, `1,041,413` tris) | `GLB_SCENE_LOCAL` · `m` · `UNSPECIFIED` | `CC-BY-SA-4.0` + WU-Minn HCP Open Access Data Use Terms (42 HCP-derived meshes) |
| `schaefer2018_100_7networks` | Referenced via `validation/atlas_utils.py` (no static mesh bundled) | `100` ROIs | `MNI152NLin6Asym` · `mm` · `RAS+` | `MIT` (Schaefer et al. 2018 / CBIG) via `nilearn` (`BSD-3-Clause`) |
| `mni152_nlin_2009c_asym` | Candidate public volumetric target (not bundled) | — | `MNI152NLin2009cAsym` · `mm` · `RAS+` | `CC0-1.0` / TemplateFlow Open Reference Terms |

## `fsaverage5_pial.json` Fidelity Checks (`anatomy_fsaverage5_fidelity.js`)

- **SHA-256:** `verifyFsaverage5(payload, {sha256})` checks a caller declaration only. It does not authenticate bytes. Use `await verifyFsaverage5Bytes(uint8Array)` for the pinned JSON, with Web Crypto available. Only that API issues a byte-verified descriptor.
- **Exact Binary Buffer Verification:** decodes `vertices_b64` (`Float32`), `faces_b64` (`Uint16`), `curv_b64` (`Float32`), and `hemi_b64` (`Int8`) into exact isolated buffers without Buffer-pool slab leakage.
- **Hemisphere & Winding Integrity:** verifies `[0..10241] === 0` (left) and `[10242..20483] === 1` (right) (`HEMISPHERE_LABEL_MISMATCH`), confirms `leftMeanX = -29.551 mm < 0 < +30.024 mm = rightMeanX` (`HEMISPHERE_ORIENTATION_CONTRADICTION`), and enforces `0` degenerate faces and `0` triangles spanning left ↔ right hemispheres (`CROSS_HEMISPHERE_FACE_BRIDGE`).
- **Display Transform Audit (`validateDisplayRotationMatrix`):** verifies `unified_template_layers.mjs`'s Three.js Y-up rotation `[1,0,0,0, 0,0,1,0, 0,-1,0,0, 0,0,0,1]` is proper orthonormal (`det = +1`, right-handed), rejecting reflections (`IMPROPER_DISPLAY_REFLECTION`).

## Changed Paths

- `apps/awareness_studio/src/awareness_studio/web/static/anatomy_fsaverage5_fidelity.js`
- `apps/awareness_studio/tests/test_anatomy_fsaverage5_fidelity.mjs`
- `docs/anatomy_atlas_fidelity_and_resources.md`

## Minimal Integration API (`codex/unified-atlas-workstation-integration-20270103`)

```js
const api = window.NTSFsaverage5Fidelity.buildIntegrationApi();
const fsAudit = await api.verifyFsaverage5Bytes(new Uint8Array(await response.arrayBuffer()));
if (!fsAudit.ok) throw Error(fsAudit.reason);
const rotAudit = api.verifyDisplayTransform(); // checks the scene's exact RAS+ -> Three.js Y-up rotation
const compat = api.checkCompatibility({ sourceAsset, targetAsset, transformContract, registrationContract });
```

Pass the returned descriptor directly to `checkCompatibility`; copying it loses the in-memory verification binding. Structural checks and the optional digest declaration cannot establish byte identity. Web Crypto and a trusted execution environment are required. This verifies a reference file, not participant registration. The GLB remains unregistered. A proper rotation alone does not establish the intended axis mapping.

## Blockers & Non-Claims

- No external GLB-to-MNI or GLB-to-`fsaverage5` affine/surface transform exists in the repository; none was invented.
- `fsaverage5_pial.json` is strictly `REFERENCE_TEMPLATE` (`is_participant_scan: false`), never individual participant anatomy or EEG source localization.
