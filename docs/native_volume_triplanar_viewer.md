# Isolated Tri-Planar Native Voxel Viewer (`native_volume_viewer`)

Scoped rendering-interaction and display-quality module built strictly on top of `#752`'s `apps/awareness_studio/src/awareness_studio/web/static/native_volume/adapter.mjs`. Reuses `validateNativeVolume`, `voxelToWorld`, `worldToVoxel`, `worldToNearestVoxel`, `sliceIndex`, and `VOLUME_LIMITS` without duplicating any NIfTI parser, host shell, or Codex B's `#773` byte/provenance handoff.

> **Integration Status:** Isolated module ready for Codex A host wiring into `#752` (`codex/unified-atlas-workstation-integration-20270103` @ `7bde247d`). Not yet mounted into shared `unified_spatial.*` files.

## Voxel-Aligned vs. World-Aligned Statement
- **All three slice panels (`Axial`, `Coronal`, `Sagittal`) render strictly `voxel-aligned` native storage planes** (`ALIGNMENT_MODE = 'voxel-aligned'`), never world-aligned interpolated/resampled oblique slices.
- Axis assignment (`k`, `j`, `i`) is deterministically chosen as the bijection maximizing alignment with scanner anatomical `Z`, `Y`, `X` columns of `affineMM`, with per-panel screen orientation (`flipX`, `flipY`, and optional `transpose`) computed so anatomical direction badges (`L/R`, `A/P`, `S/I`) match the declared affine without permuting or interpolating raw voxel samples.
- When `affineMM` is oblique (`maxObliqueDeg > 0.5°`), the viewer displays explicit oblique angle badges (`Oblique · X.X°`) instead of masquerading as orthogonal scanner slices.
- **No Registration Claim:** Header `sform`/`qform` (`code = 1`) establishes native scanner-coordinate mapping only; `anatomical_registration_verified` stays strictly `false`.

## Capabilities
1. **Coordinated Tri-Planar Slice Panels (`Axial`, `Coronal`, `Sagittal`):**
   - Shared `[i, j, k]` crosshair rendered via a crisp `viewBox="0 0 100 100"` SVG overlay (`vector-effect: non-scaling-stroke`), keeping backing voxel `<canvas>` buffers exact (`shape[u] × shape[v]`).
   - Physical display aspect ratio (`stage.style.aspectRatio = physicalWidthMm / physicalHeightMm`) honors **anisotropic voxel spacing** without fabricating interpolated texels.
   - Real-time `voxelToWorld(affineMM, ijk)` world coordinate readout in millimeters (`mm`) and slice offset indicator per panel.
2. **Voxel Handedness, Masks, Finite Zero, and Missing Values:**
   - Computes signed linear determinant (`det > 0` right-handed vs `det < 0` left-handed/reflected) and aligns pointer click / keyboard arrow direction with true screen anatomy.
   - Distinct visual channels:
     - Grayscale ramp `[0..255]` where finite `0.000` is **valid data** (`data-voxel-state="zero"`, `VALID ZERO`).
     - Slate crosshatch for **masked-out** voxels (`data-voxel-state="masked"`, `MASKED OUT (raw: ...)`).
     - Magenta checkerboard for **non-finite / unavailable** voxels (`data-voxel-state="missing"`, `UNAVAILABLE · NOT 0`).
3. **Interactive Controls & Lifecycle:**
   - Keyboard: `ArrowLeft`/`ArrowRight`/`ArrowUp`/`ArrowDown` (panel crosshair), `PageUp`/`PageDown` (`Shift` for `±5` slices), `[`/`]` (4D frame), `r`/`0` (deterministic reset).
   - Intensity `Window width` (`> 0`) and `Window level` controls + `Frame (4D)` slider (hidden cleanly for 3D volumes).
   - Deterministic `reset()` restores volume center `[floor(nx/2), floor(ny/2), floor(nz/2)]`, frame `0`, and `displayRange` default window/level.
   - Robust `ResizeObserver` + `window` `resize` + explicit `resize()` handling (`0x0` hidden state safe).
   - Reentrant-safe `beginLoad()` (`AbortController` + monotonic generation counter) and idempotent `destroy()`.

## Codex A Host Integration API (`#752`)

```js
import { mountTriplanarNativeVolume } from './native_volume_viewer/triplanar_viewer.mjs';
// Load stylesheet once in host HTML:
// <link rel="stylesheet" href="/static/native_volume_viewer/triplanar_viewer.css">

const viewer = mountTriplanarNativeVolume(document.getElementById('native-volume-panel'), {
  onStateChange(state) {
    // state: { status, alignment: 'voxel-aligned', handedness, crosshair, worldMm, frame, voxelValue, ... }
  },
});

// Accepts raw native-voxel-volume OR Codex B #773 prepareNativeNiftiHandoff() result envelope:
viewer.setVolume(volumeOrHandoff, { mask });
viewer.setCrosshair([i, j, k]);
viewer.setWorldPosition([xMm, yMm, zMm]);
viewer.setFrame(t);
viewer.setWindowLevel({ window: width, level: center });
viewer.reset();
viewer.resize();
viewer.destroy();
```

## Verification Scope & Limitations
- Verified against **synthetic** 3D/4D anisotropic, oblique, reflected (`det < 0`), masked, zero-vs-NaN, invalid-affine, and async stale-load fixtures (`test_native_volume_triplanar_viewer.mjs`, `test_native_volume_triplanar_viewer.py`, `native_volume_triplanar_browser_check.mjs`).
- Does **not** verify real participant NIfTI recordings, external file fetches, WebGL context loss (2D `<canvas>` + SVG viewer has no WebGL dependency), or physical screen-reader hardware.

`HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.`
