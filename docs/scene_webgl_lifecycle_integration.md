# Scene WebGL Lifecycle Integration Readiness (`scene_webgl_lifecycle_adapter.mjs`)

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.
>
> Additive integration adapter stacked cleanly on live `#752` (`f353fd88912b0b2ddae7ecad2ca960740ebfc3a6`, which already incorporates `#766` @ `e71fd0dd` verbatim). Zero edits to `webgl_lifecycle_manager.mjs`, `unified_spatial.*`, `unified_scene_runtime.mjs`, `unified_template_scene.mjs`, `unified_reference_scene.mjs`, `unified_native_connectome_scene.mjs`, `anatomy_planned_scene.mjs` (`#776`), or `workspace_layout/*`.

## Audit of `#766` Integration on Live `#752` (`f353fd88`) & `#776` (`3edacc21`)

On `f353fd88`, Codex A integrated `#766`'s `webgl_lifecycle_manager.mjs` inside `unified_scene_runtime.mjs` (`acquireSceneRuntime`) and wired `onContextState` on `unified_reference_scene.mjs` and `unified_template_scene.mjs`. Four concrete integration gaps remain:

| Surface / Module | WebGL Required? | Remaining Gap Audited on `f353fd88` / `3edacc21` | Additive Adapter Support (`scene_webgl_lifecycle_adapter.mjs`) |
|---|---|---|---|
| `unified_spatial.mjs` (`openConnectome` / `mountUnifiedConnectome`) | Yes | Does not pass `onContextState` to `mountUnifiedConnectome`, so context loss on Connectome leaves `#status` stale | Wire `onContextState: s => contextState('connectome', s)` and `wrapSharedRuntimeLease` |
| `unified_scene_runtime.mjs` + `unified_spatial.mjs` (`contextState`, `lease.setVisible`) | Yes | Switching views while shared runtime `r.lost` is already `true` never notifies the newly active lease; `openReference`/`updateTemplate` overwrite `#status` with `READY` over a lost context; `restoring` / `failed` states are collapsed/dropped | `wrapSharedRuntimeLease` (`setVisible`, `emitStatusIfReady`) + `createAtlasViewportLifecycleCoordinator` |
| `unified_scene_runtime.mjs` (`lease.move`) & `anatomy_planned_scene.mjs` (`#776`) | Yes | `lease.move()` checks `r.lost` without checking `gl.isContextLost()` synchronously before DOM `webglcontextlost` arrives; `#776` defers `onRender` via `queueMicrotask` without trapping lost context or `null.trim` | `wrapSharedRuntimeLease.move()` checks `gl.isContextLost()` + `null.trim`; `adapter.wrapRenderHook(notifyRender)` |
| `unified_native_sensor_scene.mjs` (`mountNativeSensorScene`) | **No (2D SVG)** | Must stay available and report `READY` when shared WebGL is lost or disabled | `createManagedSceneAdapter({ sceneKind: 'svg_sensor' })` (`webgl_required: false`) |

## Software WebGL vs Physical GPU Distinction

`classifyWebGLEnvironment(gl)` inspects `WEBGL_debug_renderer_info` (`UNMASKED_RENDERER_WEBGL`, falling back to masked `gl.RENDERER`) to detect ANGLE SwiftShader / llvmpipe software renderers (`environment: 'software_webgl_swiftshader'`, `is_software_webgl: true`) and always sets `physical_gpu_validated: false`. Automated Chromium headless runs validate Three.js `0.166.1` software WebGL event semantics only — physical hardware GPU fleet testing remains a separate runtime validation.

## Integration Instructions for Codex A (`#752`) & Codex D (`#765`)

1. **Inside `unified_spatial.mjs` (`openConnectome` + cross-view `#status` sync):**
   - Pass `onContextState: s => contextState('connectome', s)` into `mountUnifiedConnectome(...)`.
   - Wrap `#status` updates and `lease.setVisible` / `lease.move` through `wrapSharedRuntimeLease` (or `createAtlasViewportLifecycleCoordinator`) so switching views while `r.lost` is `true` preserves LOST/FAILED status and never prints `READY`.
2. **Inside standalone / `#776` WebGL scenes (`anatomy_planned_scene.mjs`, standalone viewers):**
   ```js
   import { createManagedSceneAdapter, SCENE_KINDS } from './scene_webgl_lifecycle_adapter.mjs';

   const adapter = createManagedSceneAdapter({
     sceneKind: SCENE_KINDS.PLANNED_ANATOMY,
     statusElement: document.getElementById('status'),
     onStatus,
     signal,
   });
   const safe = adapter.createStaleSafeCallbacks({ onSelect });
   const wrappedRender = adapter.wrapRenderHook(notifyRender);
   ```
3. **Host DOM markers for Codex D (`#765` verification):** `#status[data-webgl-state][data-webgl-ready="true|false"]` updates synchronously on `lost` / `restoring` / `failed` / `disposed`.

## Unresolved Limitations

- `unified_spatial.*`, `unified_scene_runtime.mjs`, `unified_template_scene.mjs`, `unified_reference_scene.mjs`, `unified_native_connectome_scene.mjs`, and `anatomy_planned_scene.mjs` are **not** modified by this PR (awaiting Codex A wiring).
- Browser verification used Chrome headless ANGLE SwiftShader software WebGL (`physical_gpu_validated: false`).
- `webgl_lifecycle_manager.mjs` guard cannot catch third-party code that instantiates an unattached `THREE.WebGLRenderer` directly on an unregistered canvas before `attach()` runs.
