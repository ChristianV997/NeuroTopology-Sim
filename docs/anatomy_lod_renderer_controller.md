# Anatomy LOD Renderer Controller & Per-Mesh Metadata

**Standing:** `HOLD / CONDITIONAL` | `scientific_pass=false` | `asankhata_firewall_intact=true` | `DIAGNOSTIC_FLOAT_ONLY`

## Overview

These isolated UMD modules extend `#706`'s `anatomy_hierarchy_lod.js` without modifying shared `#740`, `#706`, `#702`, or `#742` files:

- `apps/awareness_studio/src/awareness_studio/web/static/anatomy_mesh_metadata.js` — Joins `parseGlbMeshStats` accessor counts with `manifest.json` structure metadata (`id`, `name`, `label`, `category`, `hemisphere`, `region`, `source`), strictly separating parsed counts (`is_measured: true`, `triangle_count_source: "parsed_glb_json_accessors"`) from heuristic defaults (`is_measured: false`).
- `apps/awareness_studio/src/awareness_studio/web/static/anatomy_lod_controller.js` — Optional renderer-side visibility and budget controller (`coarse` / `medium` / `fine`) that preserves selected structures across LOD changes, pauses animation loops when hidden or on WebGL context loss, honors reduced motion, deduplicates shared materials, disposes owned resources, and separates CPU planning timings from render telemetry.

## Verified Reference Asset Metadata

- `apps/awareness_studio/src/awareness_studio/web/static/anatomy/brain.glb`: `3,593,216` bytes, `373` nodes / `373` meshes, `1,041,413` measured triangles, `677,991` measured vertices (`min=58`, `max=56,192`, `avg=2,792` triangles/mesh).
- `apps/awareness_studio/src/awareness_studio/web/static/anatomy/manifest.json`: `146,848` bytes, `373` structure entries (`nodes`, `categories`).

## Measured Browser Benchmark Results (`Chrome/159.0.8154.113`, `win32-x64`, `960x640`, ANGLE/SwiftShader Software WebGL)

All counts below are from real execution (`test_anatomy_lod_perf_browser.py`, `selectedIds=[38]`, 1 warm-up + 5 timed frames per tier, synthetic 112-triangle overlay marker, pinned local `three@0.166.1`, `externalRequestsAllowed=[]`). `gpu_fps_measured` is `false` because headless Chrome ran under software WebGL.

| Tier | Visible / Hidden Meshes | Visible Tris | Rendered Tris | Draw Calls | Geometries in Memory | CPU Plan (ms) | Frame p50 / p95 (ms) | Budget Exhausted / Fallback |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `coarse` | `76 / 297` | `116,158` | `116,270` | `149` | `149` | `10.3` | `6.2 / 6.6` | `true / true` |
| `medium` | `182 / 191` | `216,157` | `216,269` | `309` | `309` | `9.1` | `3.2 / 3.5` | `true / true` |
| `fine` | `248 / 125` | `406,188` | `406,300` | `375` | `376` | `4.3` | `3.8 / 50.4` | `true / true` |

*(Note: `fine` tier displays `248` of `373` meshes because `#706`'s default `fine` triangle budget is `350,000` while total `brain.glb` contains `1,041,413` measured triangles, and selected structure `id=38` (`56,192` triangles) is preserved across LOD changes.)*

## Minimal Opt-In Integration Hook for `#740`

Without altering `#740` shared files now, Codex can opt into `brain_anatomy.html` with:

```html
<script src="/static/anatomy_hierarchy_lod.js"></script>
<script src="/static/anatomy_mesh_metadata.js"></script>
<script src="/static/anatomy_lod_controller.js"></script>
<script>
  const hook = window.NTSAnatomyLODController.attachAnatomyLODController(
    {
      onContextLost: () => updateHostStatus('WebGL context lost. Waiting to restore…'),
      onContextRestored: () => updateHostStatus('WebGL context restored.'),
    },
    { manifestData, glbBuffer, renderer, controls, canvas: renderer.domElement, onRender: () => renderer.render(scene, camera) }
  );
  hook.controller.registerMeshesFromMap(structureMeshesById);
  hook.controller.applyTier('coarse', { selectedIds: activeSelection ? [activeSelection] : [] });
</script>
```

## Limitations & Measurement Scope

- Headless Chromium/Chrome benchmarks execute under **ANGLE/SwiftShader software WebGL** (`softwareRendering=true`), so `gpu_fps_measured` is explicitly `false`.
- Software WebGL timings do not represent discrete/mobile GPU frame rates, thermal behavior, or physical WebXR headset performance.
- This module manages visual/budget visibility only and makes no clinical, neuroanatomical registration, or scientific claims.
