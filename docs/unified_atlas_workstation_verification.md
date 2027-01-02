# Unified 3D Atlas Workstation Integration Verification (`#752`)

> **Governance Posture:** `HOLD / CONDITIONAL` · `scientific_pass=false` · `asankhata_firewall_intact=true` · `DIAGNOSTIC_FLOAT_ONLY`  
> Synthetic fixtures and committed reference assets only. No raw participant brain recordings, clinical claims, registration certifications, or paid external services.

## Verified Scope & Provenance

- **Target PR:** `#752` (`codex/unified-atlas-workstation-integration-20270103`, draft)
- **Exact Verified Head:** `75c9077bb7d580828e01fe23d52708342fed7304` (initially inspected at `35b30347fb9099f35c7d9ac0c79f226b3b528dae` and `420d1d8af1631f654ab00ad1f17b40471fcc51e5`)
- **Non-duplicative Owned Artifacts:**
  - `apps/awareness_studio/tests/integration/unified_atlas_workstation_verify_harness.mjs`
  - `apps/awareness_studio/tests/integration/test_unified_atlas_workstation_verify.py`
  - `docs/unified_atlas_workstation_verification.md`
- **Sibling Suites Not Duplicated:**
  - `#707` (`integrated_atlas_e2e_harness.mjs`, `test_integrated_atlas_e2e.py`): `#705`/`#740` legacy iframe E2E baseline
  - `#742` (`workstation_failure_paths_harness.mjs`, `test_workstation_failure_paths_e2e.py`): `#740` context-loss, GLB failure, accessibility host
  - `#747` (`anatomy_lod_perf_harness.mjs`, `test_anatomy_lod_perf_browser.py`): standalone GLB per-mesh LOD controller benchmark
  - `#755` (`anatomy_reference_browser_smoke.mjs`): standalone reference GLB mount smoke
  - `#746` (`unified_atlas_keyboard_browser_smoke.mjs`): standalone mock-shell keyboard navigation smoke

## Nonduplicative Browser & API Coverage (`75c9077bb7d580828e01fe23d52708342fed7304`)

| Suite / Mode | Result | Key Conditions Verified |
| :--- | :--- | :--- |
| `test_assembled_workstation_static_and_mapper_api_contracts` | **PASS** | Verifies `/static/data/fsaverage5_pial.json` SHA-256 (`2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b`), serving of `#749`/`#750`/`#751`/`#752`/`#753`/`#754`/`#755`/`#757` modules, compliant `mapperContract`, partial/total missing EEG bands, and `status: "unavailable"` when adapter is absent |
| `test_assembled_workstation_interactive_and_failures_browser` (`assembled_3d`) | **PASS** (`7/7` check groups) | Chrome `159.0.8154.113` (`win32-x64`), real FastAPI `uvicorn`, local `three@0.166.1`, `externalRequestsAllowed=[]`: `#reference-scene` GLB + `#reference-tier` (`full`/`coarse`), `#native-volume-panel` default abstention, `#anatomy-audit` coarse plan (`75 meshes`, `59,966 triangles`), `#connectome-scene` native-evidence fallback, `#template-scene` EEG + simultaneous `EEG field` + `Topology` toggles, condition-based subject filtering (`sub-03` awake-only), partial zone missingness (`temporalUnavailable`), `#workspace-mapper-panel` SVG + window jump (`sub-02`/`sedated`) + stale abort + legacy fallback, `#754` Inspector toggle focus safety + `Return to visualization`, `WEBGL_lose_context` lose/restore on `#template-scene`, tampered `fsaverage5` SHA-256 fallback, and responsive layout across `1440x960`, `820x700`, `390x844`, and `320x640` (`docOverflow <= 0`, `clips=0`, `runtime=0`, `console=0`) |
| `test_assembled_workstation_missing_exports_browser` (`missing_exports`) | **PASS** (`2/2` check groups) | Absent FastAPI dataset adapter: reference GLB anatomy stays available while EEG, Topology, Mapper, and Connectome abstain with zero invented rows (`runtime=0`, `console=0`) |
| `test_assembled_workstation_webgl_disabled_and_blocked_cdn_browser` | **PASS** (`webgl_disabled` + `blocked_cdn`) | Mocked `getContext('webgl*') -> null` and CDP-blocked CDN (`4` blocked external requests, `0` allowed) both fail closed on WebGL views while non-spatial SVG Mapper continues working cleanly |

## Measured Software-WebGL Frame-Time Distributions (`Chrome 159 / ANGLE SwiftShader`)

- **Renderer:** `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`
- **Caveat:** `softwareRendering = true`, `gpuFpsMeasured = false`. These `requestAnimationFrame` distributions reflect CPU-bound software rasterization on Windows headless Chrome and must not be extrapolated to discrete or mobile GPUs.

| View / State | Sample Count | Min (ms) | p50 (ms) | p95 (ms) | Max (ms) | Frames > 33.3 ms |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `#reference-scene` (`#reference-tier = full`) | 23 | 16.6 | 682.9 | 699.6 | 732.8 | 22 / 23 |
| `#reference-scene` (`#reference-tier = coarse`) | 23 | 249.8 | 266.6 | 466.4 | 682.9 | 23 / 23 |
| `#template-scene` (`EEG field` only) | 23 | 16.5 | 216.5 | 233.2 | 283.2 | 22 / 23 |
| `#template-scene` (`EEG field` + `Topology`) | 23 | 199.8 | 216.5 | 233.1 | 233.2 | 23 / 23 |

Switching `#reference-tier` from `full` to `coarse` reduced median `rAF` frame time from `682.9 ms` to `266.6 ms` (~2.56x under SwiftShader). Adding `Topology` glyphs simultaneously onto `#template-scene` preserved the `216.5 ms` median frame interval.

## Defect Ledger & Progression (`420d1d8a` -> `75c9077b`)

1. **`NTS-DEFECT-752-RETURN-EVENT-TARGET` (`high`, fixed in `75c9077b`):** On `420d1d8a`, `mountResearchPanels(document)` dispatched `nts:research-return-to-view` on `document` while `unified_spatial.mjs` listened on `main.workspace`, leaving `#template-scene` hidden on Return. Verified fixed on `75c9077b` via `document.addEventListener('nts:research-return-to-view', ...)`.
2. **`NTS-DEFECT-752-TEMPLATE-ALL-MISSING-BAND-READY` (`medium`, open on `75c9077b`):** In `apps/awareness_studio/src/awareness_studio/web/static/unified_template_layers.mjs` (`selectedDisplayData`), when `showEeg` is enabled and all zones lack the selected band (`sub-02` `awake` `beta`), `status` remains `'AVAILABLE'` and `#status` reports `'Template display ready; not source localization.'` (while all `#measurements` rows read `Unavailable`), unlike legacy `installAtlasBridge` which abstains.
3. **`NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-STALE-STATUS` (`medium`, open on `75c9077b`):** In `apps/awareness_studio/src/awareness_studio/web/static/unified_template_scene.mjs`, `createAnatomyScene` stops rendering when `WEBGL_lose_context` fires, but `#status` is not notified via `onStatus` and stays `'Template display ready; not source localization.'` while the WebGL context is lost.
4. **`NTS-DEFECT-752-ANATOMY-FRAME-DETAIL-STALE` (`low`, observed in `75c9077b` screenshot):** `showView('anatomy')` in `unified_spatial.mjs` returns at `openReference(epoch)` before setting `#frame-detail`, leaving the footer reading `'Loading reference anatomy…'` after the `373` structures load.
5. **Advisory (`#752` / `unified_research_panels.mjs` + CI smoke tests):**
   - Keyboard camera handlers (`Arrows`, `+`, `-`) in `unified_research_panels.mjs` still `postMessage` to `#data-frame` even when `#reference-scene` or `#template-scene` is active (`Reset camera` works via `reference.reset()` / `template.reset()`).
   - Existing `unified_spatial_browser_smoke.mjs` (`browser` job) and `integrated_atlas_e2e_harness.mjs` (`integrated-atlas-e2e` job) fail on `75c9077b` because they assert legacy `#anatomy-frame canvas` / `'Dataset view ready'` rather than `#reference-scene` / `#template-scene`.

## Reproducible Verification Command

```powershell
$env:PYTHONPATH="$PWD\apps\awareness_studio\src;$PWD"
$env:NTS_E2E_REQUIRE_BROWSER="1"
$env:NTS_E2E_THREE_ROOT="<path-to-three@0.166.1>"
$env:NTS_E2E_BROWSER_BIN="<path-to-chrome>"
pytest apps/awareness_studio/tests/integration/test_unified_atlas_workstation_verify.py -c apps/awareness_studio/pyproject.toml -v --tb=short
```

## Explicit Limitations

- Tested under Chrome `159.0.8154.113` headless with ANGLE Vulkan/SwiftShader software rendering (`win32-x64`) using synthetic fixtures and committed `brain.glb` / `fsaverage5_pial.json`.
- Not verified on physical GPUs, physical WebXR headsets, Gecko/Firefox, WebKit/Safari, mobile touch hardware, screen readers, or real neuroimaging datasets.
