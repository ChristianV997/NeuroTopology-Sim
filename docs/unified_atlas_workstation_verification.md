# Unified 3D Atlas Workstation Integration Verification (`#752`)

> **Governance Posture:** `HOLD / CONDITIONAL` · `scientific_pass=false` · `asankhata_firewall_intact=true` · `DIAGNOSTIC_FLOAT_ONLY`  
> Synthetic fixtures and committed reference assets only (`brain.glb`, `fsaverage5_pial.json`). No raw participant brain recordings, clinical claims, registration certifications, or paid external services. Software WebGL (`SwiftShader`) timings must not be extrapolated to hardware GPUs or WebXR devices.

## Verified Scope & Exact Provenance

- **Target PR:** `#752` (`codex/unified-atlas-workstation-integration-20270103`, draft)
- **Exact Verified `#752` Head SHA:** `7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5` (prior `#765` v1 at `98456297` was tested against `75c9077bb7d580828e01fe23d52708342fed7304`)
- **Non-duplicative `#765` Owned Files (`antigravity/unified-atlas-verification-20270103`):**
  - `apps/awareness_studio/tests/integration/unified_atlas_workstation_verify_harness.mjs` (`harness: unified_atlas_workstation_verify/v2`)
  - `apps/awareness_studio/tests/integration/test_unified_atlas_workstation_verify.py`
  - `docs/unified_atlas_workstation_verification.md`
- **Sibling Suites Not Duplicated or Modified:**
  - `#707` (`integrated_atlas_e2e_harness.mjs`, `test_integrated_atlas_e2e.py`): `#705`/`#740` legacy iframe E2E baseline
  - `#742` (`workstation_failure_paths_harness.mjs`, `test_workstation_failure_paths_e2e.py`): `#740` context-loss, GLB failure, accessibility host
  - `#747` (`anatomy_lod_perf_harness.mjs`, `test_anatomy_lod_perf_browser.py`): standalone GLB per-mesh LOD controller benchmark
  - `#755` (`anatomy_reference_browser_smoke.mjs`), `#746` (`unified_atlas_keyboard_browser_smoke.mjs`), `#756`/`#761`/`#764` companion tests and modules

## Exact-Head Suite Execution (`7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5`)

Executed with real FastAPI (`uvicorn`), headless Chrome `159.0.8154.113` (`win32-x64`), pinned local `three@0.166.1` (`localThreeCount = 7`), blocked external requests (`externalRequestsAllowed = []`), `NTS_E2E_REQUIRE_BROWSER=1`:

| Suite / Pytest Target | Outcome | Exact Check Breakdown & Verified Scope |
| :--- | :--- | :--- |
| `test_workstation_api_assets_and_provenance_contracts` | **PASS** | Verifies `/static/data/fsaverage5_pial.json` SHA-256 (`2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b`), serving of native/template/workspace/anatomy static modules, honest synthetic fixtures (`gamma_low` partial missingness on `sub-01` awake `temporal`, `sub-03` awake-only), and `status: "unavailable"` fail-closed responses when adapter is absent |
| `test_reference_scene_native_canvas_lod_volume_and_fallback_browser` (`reference_and_fallback`) | **FAIL** (`4 PASS, 1 FAIL`) | `#reference-scene` native canvas (`957x753`), `#reference-tier` (`full` -> `coarse`: `75 meshes`, `59966 triangles`), `#native-volume-panel` abstention & affine contract, explicit legacy `#anatomy-frame` fallback on `brain.glb` `ConnectionRefused`, and clean console/runtime all **PASS**; **FAIL** on `NTS-DEFECT-752-ANATOMY-FRAME-DETAIL-STALE` |
| `test_sensor_modes_provenance_missing_band_legend_and_selection_browser` (`sensor_matrix`) | **FAIL** (`3 PASS, 3 FAIL`) | Native SVG EEG/Topology rendering + native all-missing `beta` abstention (`Unavailable: no_positioned_band_values`), `#template-scene` `fsaverage5` simultaneous `EEG field` + `Topology` layers + partial `temporalUnavailable` + selection clearing, and clean console all **PASS**; **FAIL** on `NTS-DEFECT-752-NATIVE-SENSOR-PROVENANCE-HARDCODE`, `NTS-DEFECT-752-LEGEND-NOT-LAYER-DRIVEN`, and `NTS-DEFECT-752-TEMPLATE-ALL-MISSING-BAND-READY` |
| `test_native_connectome_mounted_vs_fallback_and_incompatible_frames_browser` (`connectome_and_frames`) | **PASS** (`3 PASS, 0 FAIL`) | Distinguishes `03 · Connectome` legacy `#data-frame` fallback (`100` parcels) from directly mounted `mountUnifiedConnectome` (`AVAILABLE`, `native_space_unregistered`, non-blank canvas with SHA-bound `frameEvidenceJson` + `provenanceEnvelope`); verifies UI abstention on `GLB_SCENE_LOCAL` (`No valid labeled connectome export is available`) and `prepareSceneLayer` `target_not_scene_local` + clean console |
| `test_webgl_repeated_loss_restore_stale_raf_keyboard_and_races_browser` (`resilience_and_keyboard`) | **FAIL** (`1 PASS, 3 FAIL`) | Delayed Mapper abort + `Return to visualization` preserving sedated template + tampered `fsaverage5` SHA-256 legacy fallback **PASS**; **FAIL** on `NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-STALE-STATUS`, `NTS-DEFECT-752-NATIVE-KEYBOARD-CAMERA-UNWIRED`, and an uncaught `TypeError` in Three `onFirstUse` via `unified_template_scene.mjs:53:85` during repeated `WEBGL_lose_context` lose/restore cycles |
| `test_missing_exports_webgl_disabled_blocked_cdn_and_responsive_audit_browser` (`missing_exports_and_layout`, `webgl_disabled`, `blocked_cdn`) | **PASS** (`7 PASS, 0 FAIL` across 3 runs) | Missing exports abstain across all data views while GLB anatomy works; responsive checks across `1440x960`, `820x700`, `390x844`, and `320x640` show `0` horizontal overflow and `0` clipping; `webgl_disabled` and `blocked_cdn` (`4` CDN scripts blocked, `0` allowed) fail closed on WebGL while non-spatial SVG Mapper stays operational |
| **Offline Unit & Repo Gates** | **PASS** | `node --test` (7 spatial/native/template contract suites): `49 passed, 0 failed`; `validate_ontology_claim_language.py`: `PASS`; `tests/ci/test_workflow_contracts.py`: `6 passed` |

## Measured Software-WebGL Frame-Time Distributions (`Chrome 159 / ANGLE SwiftShader`)

- **Renderer:** `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`
- **Limitation:** `softwareRendering = true`, `gpuFpsMeasured = false`. Values measure `requestAnimationFrame` intervals under headless CPU rasterization on Windows and are **not** representative of hardware GPUs.

| View / Layer Configuration | Samples | Min (ms) | p50 (ms) | p95 (ms) | Max (ms) | Frames > 33.3 ms |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `#reference-scene` (`#reference-tier = full`) | 23 | 16.5 | 682.9 | 699.6 | 699.6 | 22 / 23 |
| `#reference-scene` (`#reference-tier = coarse`) | 23 | 249.8 | 266.5 | 466.3 | 666.3 | 23 / 23 |
| `#template-scene` (`EEG field` only) | 23 | 16.6 | 199.8 | 266.6 | 333.2 | 22 / 23 |
| `#template-scene` (`EEG field` + `Topology`) | 23 | 99.8 | 199.9 | 283.1 | 366.4 | 23 / 23 |

## Defect Ledger on `7bde247d` (Strict Regression Failures Kept Intentionally Failing)

1. **`NTS-DEFECT-752-NATIVE-SENSOR-PROVENANCE-HARDCODE` (`high`, `unified_native_sensor_scene.mjs:5,115`):**
   - `bindSpatialEnvelope` rejects honest synthetic `source` strings (`"synthetic E2E fixture (no real recordings)"`) via exact CLI-string equality (`'tools/stream_pitnn_cohort_ds005620.py --export-spatial'`) and reports `'Unavailable: Source unavailable.'`; line 115 also unconditionally hardcodes `data_mode: 'measured'` onto `prepareNativeScalpField`.
2. **`NTS-DEFECT-752-LEGEND-NOT-LAYER-DRIVEN` (`medium`, `unified_spatial.mjs:126,317`):**
   - In `02 · EEG field` (`Schematic template projection`), unchecking `EEG field` in `#template-layers` while keeping `Topology` checked leaves the `0 .. Relative power .. 1` `#legend` visible (`#legend.hidden === false`) because `#legend.hidden` is updated in `showView()`, not `updateTemplate()`.
3. **`NTS-DEFECT-752-TEMPLATE-ALL-MISSING-BAND-READY` (`medium`, `unified_template_layers.mjs:75` / `unified_template_scene.mjs`):**
   - Selecting `sub-02` `awake` `beta` (missing in every zone) in `Schematic template projection` keeps `#status` at `'Template display ready; not source localization.'` (unlike `native` sensor mode and legacy `installAtlasBridge`, which abstain).
4. **`NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-STALE-STATUS` (`medium`, `unified_template_scene.mjs`):**
   - `#template-scene` stops rendering when `WEBGL_lose_context` fires (`preventDefault()` succeeds twice), but `#status` is never updated via `onStatus` and continues reading `'Template display ready; not source localization.'`.
5. **`NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-RENDER-RACE` (`medium`, `unified_template_scene.mjs:53`):**
   - `animate()` guards only `!controller.getState().context_lost` (set asynchronously when `webglcontextlost` arrives) without checking `renderer.getContext()?.isContextLost()`, allowing Three `WebGLProgram` / `onFirstUse` (`three@0.166.1`) to throw `TypeError: Cannot read properties of null (reading 'trim')` during repeated `loseContext()` / `restoreContext()` + view-switch cycles.
6. **`NTS-DEFECT-752-NATIVE-KEYBOARD-CAMERA-UNWIRED` (`medium`, `unified_research_panels.mjs:161-170`):**
   - Focusing `#reset-view` inside `.viewport` during `01 · Anatomy` (`#reference-scene` active) and pressing `ArrowLeft` or `=` dispatches `orbit`/`zoom` `postMessage` calls to hidden `#data-frame` while leaving `#reference-scene` canvas pixels unchanged (`changedCanvas = false`).
7. **`NTS-DEFECT-752-ANATOMY-FRAME-DETAIL-STALE` (`low`, `unified_spatial.mjs:276`):**
   - `showView('anatomy')` returns immediately at `openReference(epoch)` before updating `#frame-detail`, leaving the footer stuck on `'Loading reference anatomy…'` after the `373` structures load (observed in both `1440x960` and `390x844` screenshots).

## Hosted CI Context Investigated

- **PR `#752` (`7bde247d`) `integrated-atlas-e2e` (`53274598022/job/164982966532`):** Failed `1 failed, 5 passed in 108.14s` because legacy `#707` `integrated_atlas_e2e_harness.mjs` checks `#anatomy-frame canvas`, expects `'EEG sub-01 alpha ready'` under native sensor mode, and hits a null `.focus()` selector in `research_graph_scientific_panels_and_focus_restoration`. (`Unified Atlas Browser` `53274598098/job/164982967269` passed.)
- **PR `#765` v1 (`98456297` merged with `7bde247d`) `integrated-atlas-e2e` (`53274606619/job/164982993220`):** Failed `3 failed, 7 passed in 401.41s` because v1 predated `#752` commit `7bde247d` and its `<select id="sensor-display">` / strict native `source` requirement.

## Reproducible Verification Command

```powershell
$env:PYTHONPATH="$PWD\apps\awareness_studio\src;$PWD"
$env:NTS_E2E_REQUIRE_BROWSER="1"
$env:NTS_E2E_THREE_ROOT="<path-to-three@0.166.1>"
$env:NTS_E2E_BROWSER_BIN="<path-to-chrome>"
pytest apps/awareness_studio/tests/integration/test_unified_atlas_workstation_verify.py -c apps/awareness_studio/pyproject.toml -v --tb=short
```

## Explicit Coverage Limitations

- Verified on Chrome `159.0.8154.113` headless with ANGLE Vulkan/SwiftShader software rendering (`win32-x64`) using synthetic fixtures and committed `brain.glb` / `fsaverage5_pial.json`.
- Not verified on physical GPUs, WebXR headsets, Firefox (Gecko), Safari/WebKit, mobile touch hardware, screen readers (NVDA/VoiceOver/TalkBack), or real participant datasets.
