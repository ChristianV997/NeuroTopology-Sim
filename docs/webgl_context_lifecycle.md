# WebGL Context Lifecycle & Reliability Helper (`webgl_lifecycle_manager.mjs`)

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.
>
> Isolated addition branched from `#752` (`7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5`) with zero edits to `unified_spatial.*`, `unified_template_scene.mjs`, `unified_reference_scene.mjs`, `workspace_layout/*`, or `#765`.

## Root Causes Diagnosed

1. **Intermittent Three.js `r166` (`three@0.166.1`) `null.trim` Crash:**
   - In pinned `three.module.js` (`lines 19315, 20139–20141`), `WebGLPrograms` / `WebGLProgram` calls `gl.getShaderInfoLog(shader).trim()` and `gl.getProgramInfoLog(program).trim()` unconditionally.
   - Per the WebGL specification, both functions return **`null`** when the WebGL context is lost, throwing `TypeError: Cannot read properties of null (reading 'trim')` whenever a context drops right before or during shader compilation.
2. **Stale `READY` Status (`NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-STALE-STATUS`):**
   - In `unified_template_scene.mjs`, `anatomy_scene.mjs` handles `webglcontextlost` silently (`lost = true`) without disabling `OrbitControls`, stopping `requestAnimationFrame` cleanly, notifying `onStatus`, or coordinating async GPU resource re-upload during `webglcontextrestored`.
3. **Duplicate Loop / Repeated-Loss / Navigation Races:**
   - Re-starting animation loops on restore or visibility changes without a single pending frame token spawns duplicate `rAF` loops; completing an async restoration after a 2nd context loss or `AbortSignal` navigation would wrongly mark the scene `READY`.

## Implemented API (`apps/awareness_studio/src/awareness_studio/web/static/webgl_lifecycle_manager.mjs`)

- **`WEBGL_STATES`**: `'initializing'`, `'context-ready'`, `'lost'`, `'restoring'`, `'failed'`, `'disposed'`
- **`installWebGLInfoLogGuard(gl, { onNullDuringLoss })`**: idempotent, reversible guard wrapping `getShaderInfoLog` / `getProgramInfoLog` to return `''` when native calls return `null` on a lost context and notify the lifecycle manager.
- **`probeWebGLCapabilities(canvas)`**: reports honest `webgl_supported`, `webgl2_supported`, `context_lost`, `lose_context_extension`, `max_texture_size`, and `unsupported_reasons`.
- **`createWebGLLifecycleManager({ onStateChange, signal, maxRestoreAttempts, visible, autoDisposeRenderer })`**:
  - Synchronous `onStateChange(snapshot)` on every transition (`ready: state === 'context-ready'`), preventing stale `READY` UI badges.
  - Suspends/restores `controls.enabled` and `controls.autoRotate`.
  - Guarantees at most one active `requestAnimationFrame` loop (`loop_active`).
  - Tracks monotonic `epoch` across `webglcontextlost` and `webglcontextrestored` so repeated loss or `AbortSignal` navigation during async restoration cannot promote an invalidated scene to `'context-ready'`.

## Host Integration Interface for Codex (`#752` / `unified_template_scene.mjs` & `unified_spatial.mjs`)

Without editing `#752` directly here, Codex can wire `webgl_lifecycle_manager.mjs` in ~12 lines inside `unified_template_scene.mjs` (and equivalently in `unified_reference_scene.mjs` / `unified_native_connectome_scene.mjs`):

```js
import { createWebGLLifecycleManager, WEBGL_STATES } from './webgl_lifecycle_manager.mjs';

const lifecycle = createWebGLLifecycleManager({
  signal,
  onStateChange: (snap) => {
    if (snap.state === WEBGL_STATES.LOST) onStatus('WebGL context lost — waiting for restoration (no render active).');
    else if (snap.state === WEBGL_STATES.RESTORING) onStatus('Restoring WebGL surface and GPU resources…');
    else if (snap.state === WEBGL_STATES.FAILED) onStatus(`WebGL unavailable: ${snap.reason}`);
    else if (snap.state === WEBGL_STATES.CONTEXT_READY) onStatus('Reference fsaverage5 · no participant anatomy or source localization.');
  },
});

lifecycle.attachRenderer({
  renderer,
  controls,
  onResize: resize,
  onRender: () => { if (visible) renderer.render(scene, camera); },
  onRestoreResources: async () => {
    // Re-upload or refresh surface/overlay buffers if needed, then re-paint.
    paintTemplateSurface(THREE, surface);
  },
});
lifecycle.startLoop();

// In stop() / cleanup:
lifecycle.dispose();
// In setVisible(v):
lifecycle.setVisible(v);
```

And in `unified_spatial.mjs`: listen for `onStatus` / lifecycle state updates instead of leaving stale `READY` status when `mountedTemplateScene` transitions through `'lost'`, `'restoring'`, or `'failed'`.

## Verification Commands

- Unit / adversarial lifecycle tests (offline Node):
  ```bash
  node --test apps/awareness_studio/tests/test_webgl_lifecycle_manager.mjs
  ```
- Real Chromium trusted `WEBGL_lose_context` + pinned `three@0.166.1` E2E:
  ```bash
  node apps/awareness_studio/tests/integration/webgl_context_loss_browser_e2e.mjs --browser-bin "C:\Program Files\Google\Chrome\Application\chrome.exe" --three-root "C:\Users\HP\.gemini\antigravity\scratch\nts-three-0.166.1\node_modules\three"
  ```
