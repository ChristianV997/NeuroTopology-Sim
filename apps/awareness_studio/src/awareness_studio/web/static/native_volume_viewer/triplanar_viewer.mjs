// Isolated tri-planar voxel viewer built strictly on the existing native_volume contract.
// Reuses validateNativeVolume, voxelToWorld, worldToVoxel, and sliceIndex without duplicating
// any NIfTI parser, host shell, or producer handoff. Views are explicitly voxel-aligned.
import {
  VOLUME_LIMITS,
  sliceIndex,
  validateNativeVolume,
  voxelToWorld,
  worldToNearestVoxel,
  worldToVoxel,
} from '../native_volume/adapter.mjs';

export const GOVERNANCE_ENVELOPE = Object.freeze({
  standing: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  clinical_claim_allowed: false,
  anatomical_registration_verified: false,
});

export const ALIGNMENT_MODE = 'voxel-aligned';

const AXES_BY_PLANE = Object.freeze({
  k: Object.freeze([0, 1, 2]),
  j: Object.freeze([0, 2, 1]),
  i: Object.freeze([1, 2, 0]),
});

const PLANE_KEYS = Object.freeze(['k', 'j', 'i']);
const ROLE_ORDER = Object.freeze(['axial', 'coronal', 'sagittal']);

// Target anatomical directions per role in NIfTI scanner mm (+X=Right, +Y=Anterior, +Z=Superior).
const ROLE_TARGETS = Object.freeze({
  axial: Object.freeze({ title: 'Axial', targetNormal: 2, horizWorld: 0, vertWorld: 1 }),
  coronal: Object.freeze({ title: 'Coronal', targetNormal: 1, horizWorld: 0, vertWorld: 2 }),
  sagittal: Object.freeze({ title: 'Sagittal', targetNormal: 0, horizWorld: 1, vertWorld: 2 }),
});

const PERMUTATIONS = Object.freeze([
  ['k', 'j', 'i'],
  ['k', 'i', 'j'],
  ['j', 'k', 'i'],
  ['j', 'i', 'k'],
  ['i', 'k', 'j'],
  ['i', 'j', 'k'],
]);

const POS_AXIS_LABELS = Object.freeze(['R (+X)', 'A (+Y)', 'S (+Z)']);
const NEG_AXIS_LABELS = Object.freeze(['L (-X)', 'P (-Y)', 'I (-Z)']);

const unavailable = (reason) => ({ status: 'UNAVAILABLE', reason, governance: GOVERNANCE_ENVELOPE });
const clampInt = (val, lo, hi) => Math.max(lo, Math.min(hi, Math.round(val)));

function describeWorldDirection(vec) {
  let dom = 0;
  for (let d = 1; d < 3; d++) {
    if (Math.abs(vec[d]) > Math.abs(vec[dom])) dom = d;
  }
  const base = vec[dom] >= 0 ? POS_AXIS_LABELS[dom] : NEG_AXIS_LABELS[dom];
  const norm = Math.hypot(vec[0], vec[1], vec[2]);
  const pureCos = norm > 0 ? Math.abs(vec[dom]) / norm : 1;
  return pureCos < 0.99 ? `${base}*` : base;
}

/**
 * Inspect validated 4x4 millimeter affine + 3D spatial shape via worldToVoxel/voxelToWorld semantics.
 * Computes anisotropic spacing, handedness (det > 0 right-handed vs < 0 left-handed/reflected),
 * bijective view->storage-plane mapping, display orientation flips, oblique angles, and physical extents.
 */
export function analyzeVolumeGeometry(affineMM, shape) {
  if (!Array.isArray(shape) || shape.length < 3 || ![0, 1, 2].every((d) => Number.isSafeInteger(shape[d]) && shape[d] > 0)) {
    return { ok: false, reason: 'Invalid spatial volume shape for geometry analysis.' };
  }
  if (!Array.isArray(affineMM) || affineMM.length !== 4 || !worldToVoxel(affineMM, [0, 0, 0])) {
    return { ok: false, reason: 'Affine matrix is invalid or non-invertible.' };
  }

  // Three voxel-axis basis vectors in world mm
  const cols = [0, 1, 2].map((a) => [affineMM[0][a], affineMM[1][a], affineMM[2][a]]);
  const voxelSizesMm = cols.map((c) => Math.hypot(c[0], c[1], c[2]));
  if (voxelSizesMm.some((s) => !Number.isFinite(s) || s <= 0)) {
    return { ok: false, reason: 'Degenerate zero voxel spacing in affine matrix.' };
  }
  const unitCols = cols.map((c, idx) => c.map((v) => v / voxelSizesMm[idx]));

  const det =
    cols[0][0] * (cols[1][1] * cols[2][2] - cols[1][2] * cols[2][1]) -
    cols[1][0] * (cols[0][1] * cols[2][2] - cols[0][2] * cols[2][1]) +
    cols[2][0] * (cols[0][1] * cols[1][2] - cols[0][2] * cols[1][1]);
  if (!Number.isFinite(det) || Math.abs(det) <= 1e-18) {
    return { ok: false, reason: 'Singular linear affine determinant.' };
  }

  // Choose bijective (axial, coronal, sagittal) -> ('k'|'j'|'i') maximizing alignment with scanner Z, Y, X.
  const sliceAxisOf = { k: 2, j: 1, i: 0 };
  let bestPerm = PERMUTATIONS[0];
  let bestScore = -1;
  for (const perm of PERMUTATIONS) {
    const score =
      Math.abs(unitCols[sliceAxisOf[perm[0]]][2]) +
      Math.abs(unitCols[sliceAxisOf[perm[1]]][1]) +
      Math.abs(unitCols[sliceAxisOf[perm[2]]][0]);
    if (score > bestScore + 1e-12) {
      bestScore = score;
      bestPerm = perm;
    }
  }

  const planes = {};
  ROLE_ORDER.forEach((role, idx) => {
    const sliceKey = bestPerm[idx];
    const [u, v, w] = AXES_BY_PLANE[sliceKey];
    const target = ROLE_TARGETS[role];
    const normalDot = Math.min(1, Math.max(0, Math.abs(unitCols[w][target.targetNormal])));
    const obliqueAngleDeg = (Math.acos(normalDot) * 180) / Math.PI;

    // Determine whether (u, v) should be transposed on screen so horiz aligns with target.horizWorld.
    const scoreDirect = Math.abs(unitCols[u][target.horizWorld]) + Math.abs(unitCols[v][target.vertWorld]);
    const scoreSwapped = Math.abs(unitCols[v][target.horizWorld]) + Math.abs(unitCols[u][target.vertWorld]);
    const transpose = scoreSwapped > scoreDirect + 1e-12;
    const horizAxis = transpose ? v : u;
    const vertAxis = transpose ? u : v;

    // Orient screen Right -> positive target.horizWorld, screen Top (row=0) -> positive target.vertWorld.
    const flipX = cols[horizAxis][target.horizWorld] < 0;
    const flipY = cols[vertAxis][target.vertWorld] > 0;

    const rightVec = cols[horizAxis].map((c) => (flipX ? -c : c));
    const leftVec = rightVec.map((c) => -c);
    const topVec = cols[vertAxis].map((c) => (flipY ? c : -c));
    const bottomVec = topVec.map((c) => -c);

    const widthVoxels = shape[horizAxis];
    const heightVoxels = shape[vertAxis];
    const physicalWidthMm = widthVoxels * voxelSizesMm[horizAxis];
    const physicalHeightMm = heightVoxels * voxelSizesMm[vertAxis];

    planes[role] = Object.freeze({
      role,
      title: target.title,
      sliceKey,
      axes: AXES_BY_PLANE[sliceKey],
      horizAxis,
      vertAxis,
      sliceAxis: w,
      transpose,
      flipX,
      flipY,
      widthVoxels,
      heightVoxels,
      sliceCount: shape[w],
      physicalWidthMm,
      physicalHeightMm,
      physicalAspectRatio: physicalWidthMm / physicalHeightMm,
      obliqueAngleDeg,
      isOblique: obliqueAngleDeg > 0.5,
      edges: Object.freeze({
        left: describeWorldDirection(leftVec),
        right: describeWorldDirection(rightVec),
        top: describeWorldDirection(topVec),
        bottom: describeWorldDirection(bottomVec),
      }),
    });
  });

  const maxObliqueDeg = Math.max(...ROLE_ORDER.map((r) => planes[r].obliqueAngleDeg));
  return {
    ok: true,
    alignment: ALIGNMENT_MODE,
    voxelSizesMm: Object.freeze(voxelSizesMm),
    determinantMm3: det,
    handedness: det > 0 ? 'right-handed' : 'left-handed',
    isReflected: det < 0,
    isOblique: maxObliqueDeg > 0.5,
    maxObliqueDeg,
    planes: Object.freeze(planes),
    planeMapping: Object.freeze({
      axial: planes.axial.sliceKey,
      coronal: planes.coronal.sliceKey,
      sagittal: planes.sagittal.sliceKey,
    }),
  };
}

function normalizeMask(rawMask, spatialShape) {
  if (rawMask === undefined || rawMask === null) return { ok: true, values: null };
  const expected = spatialShape[0] * spatialShape[1] * spatialShape[2];
  let values = rawMask;
  if (typeof rawMask === 'object' && !Array.isArray(rawMask) && !ArrayBuffer.isView(rawMask)) {
    if (!Array.isArray(rawMask.shape) || rawMask.shape.length !== 3 ||
        rawMask.shape.some((n, i) => n !== spatialShape[i])) {
      return { ok: false, reason: 'Mask spatial shape does not match volume shape.' };
    }
    values = rawMask.values;
  }
  const isValidSeq =
    Array.isArray(values) ||
    (ArrayBuffer.isView(values) && !(values instanceof DataView) &&
      !(typeof BigInt64Array !== 'undefined' && (values instanceof BigInt64Array || values instanceof BigUint64Array)));
  if (!isValidSeq || values.length !== expected) {
    return { ok: false, reason: 'Mask length does not match volume spatial dimensions.' };
  }
  for (let i = 0; i < expected; i++) {
    const v = values[i];
    if (typeof v !== 'boolean' && (typeof v !== 'number' || !Number.isFinite(v))) {
      return { ok: false, reason: 'Mask contains non-finite or unsupported entries.' };
    }
  }
  return { ok: true, values };
}

/**
 * Validate either raw `native-voxel-volume` input or a Codex B `#773` NIfTI handoff envelope
 * by delegating strictly to `validateNativeVolume` (zero duplicate NIfTI parser).
 */
export function resolveTriplanarVolumeInput(input, extraOptions = {}) {
  if (!input || typeof input !== 'object') {
    return unavailable('No native voxel volume supplied.');
  }

  let candidate = input;
  let handoffMetadata = null;
  if (input.volume && input.kind !== 'native-voxel-volume') {
    if (input.status !== 'AVAILABLE') {
      return unavailable(input.reason || 'Native NIfTI handoff did not supply an available volume.');
    }
    const v = input.volume;
    candidate = {
      kind: 'native-voxel-volume',
      shape: v.shape,
      values: v.values,
      affine: v.affineMM || v.affine,
      transform: v.transform,
      space: v.space,
      spatialUnit: v.affineMM ? 'mm' : v.spatialUnit,
      valueUnit: v.valueUnit,
      displayRange: v.displayRange,
      sourceId: v.sourceId,
    };
    handoffMetadata = {
      identity: input.identity || null,
      sourceSha256: input.sourceSha256 || null,
      maskSummary: input.maskSummary || null,
      header: input.header || null,
      provenance: input.provenance || null,
    };
  }

  const validated = validateNativeVolume(candidate);
  if (validated.status !== 'AVAILABLE') {
    return unavailable(validated.reason);
  }

  const vol = validated.volume;
  const geom = analyzeVolumeGeometry(vol.affineMM, vol.shape);
  if (!geom.ok) {
    return unavailable(geom.reason);
  }

  const maskCandidate = extraOptions.mask !== undefined ? extraOptions.mask : input.mask;
  const maskCheck = normalizeMask(maskCandidate, vol.shape);
  if (!maskCheck.ok) {
    return unavailable(maskCheck.reason);
  }

  return {
    status: 'AVAILABLE',
    volume: vol,
    geometry: geom,
    mask: maskCheck.values,
    handoffMetadata,
    governance: GOVERNANCE_ENVELOPE,
  };
}

/**
 * Mount coordinated tri-planar voxel viewer onto `root` for Codex A workstation integration.
 * Views are voxel-aligned native storage slices with affine-respecting aspect, handedness,
 * shared crosshair, intensity window/level, 4D frame control, mask/zero/missing separation,
 * ResizeObserver layout tracking, async beginLoad() tickets, and idempotent disposal.
 */
export function mountTriplanarNativeVolume(root, options = {}) {
  if (!root || !root.ownerDocument) {
    throw new TypeError('mountTriplanarNativeVolume requires a DOM element container');
  }
  const doc = root.ownerDocument;
  const win = options.window || doc.defaultView || (typeof window !== 'undefined' ? window : null);
  const ResizeObs = options.ResizeObserver || doc.ResizeObserverImpl || win?.ResizeObserver || null;
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const mk = (tag, className, text) => {
    const el = doc.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  };
  const mkSvg = (tag) => (doc.createElementNS ? doc.createElementNS(SVG_NS, tag) : doc.createElement(tag));

  const container = mk('section', 'nts-nv-triplanar');
  container.setAttribute('aria-label', 'Native voxel tri-planar viewer');
  container.dataset.alignment = ALIGNMENT_MODE;

  const header = mk('header', 'nts-nv-header');
  const titleGroup = mk('div', 'nts-nv-title-group');
  const title = mk('h2', 'nts-nv-title', 'Native voxel tri-planar view');
  const alignNote = mk(
    'p',
    'nts-nv-alignment-note',
    'Voxel-aligned native storage slices mapped to primary scanner axes — not world-aligned resampled or anatomically registered.',
  );
  titleGroup.append(title, alignNote);
  const chipsEl = mk('div', 'nts-nv-chips');
  header.append(titleGroup, chipsEl);

  const statusEl = mk('p', 'nts-nv-status', 'Unavailable: no native voxel volume supplied.');
  statusEl.setAttribute('role', 'status');
  statusEl.dataset.nvRole = 'status';
  statusEl.dataset.nvStatus = 'UNAVAILABLE';

  const gridEl = mk('div', 'nts-nv-grid');
  gridEl.hidden = true;

  const panelRefs = {};
  const cleanups = [];

  for (const role of ROLE_ORDER) {
    const panel = mk('section', 'nts-nv-panel');
    panel.dataset.planeRole = role;
    const head = mk('div', 'nts-nv-panel-head');
    const pTitle = mk('h3', 'nts-nv-panel-title', ROLE_TARGETS[role].title);
    const pSub = mk('span', 'nts-nv-panel-sub');
    head.append(pTitle, pSub);

    const stageFrame = mk('div', 'nts-nv-stage-frame');
    const stage = mk('div', 'nts-nv-stage');
    const canvas = mk('canvas', 'nts-nv-slice');
    canvas.tabIndex = 0;
    canvas.setAttribute('role', 'img');
    canvas.setAttribute(
      'aria-label',
      `${ROLE_TARGETS[role].title} voxel-aligned slice. Arrow keys move crosshair, PageUp/PageDown step slice, [ / ] change frame, r resets.`,
    );

    const crosshairSvg = mkSvg('svg');
    crosshairSvg.setAttribute('class', 'nts-nv-crosshair');
    crosshairSvg.setAttribute('aria-hidden', 'true');
    crosshairSvg.setAttribute('viewBox', '0 0 100 100');
    crosshairSvg.setAttribute('preserveAspectRatio', 'none');
    const vLine = mkSvg('line');
    vLine.setAttribute('x1', '50');
    vLine.setAttribute('x2', '50');
    vLine.setAttribute('y1', '0');
    vLine.setAttribute('y2', '100');
    const hLine = mkSvg('line');
    hLine.setAttribute('x1', '0');
    hLine.setAttribute('x2', '100');
    hLine.setAttribute('y1', '50');
    hLine.setAttribute('y2', '50');
    crosshairSvg.append(vLine, hLine);

    const edgeTop = mk('span', 'nts-nv-edge nts-nv-edge--top');
    const edgeBottom = mk('span', 'nts-nv-edge nts-nv-edge--bottom');
    const edgeLeft = mk('span', 'nts-nv-edge nts-nv-edge--left');
    const edgeRight = mk('span', 'nts-nv-edge nts-nv-edge--right');
    stage.append(canvas, crosshairSvg, edgeTop, edgeBottom, edgeLeft, edgeRight);
    stageFrame.append(stage);

    const sliderRow = mk('label', 'nts-nv-slider-row');
    const sliderHead = mk('span', 'nts-nv-slider-label');
    const sliceText = mk('span', null, 'Slice 0 / 0');
    const worldSliceText = mk('span', null, '');
    sliderHead.append(sliceText, worldSliceText);
    const slider = mk('input');
    slider.type = 'range';
    slider.min = '0';
    slider.max = '0';
    slider.step = '1';
    slider.value = '0';
    slider.setAttribute('aria-label', `${ROLE_TARGETS[role].title} slice index`);
    sliderRow.append(sliderHead, slider);

    panel.append(head, stageFrame, sliderRow);
    gridEl.append(panel);

    panelRefs[role] = {
      role,
      panel,
      pTitle,
      pSub,
      stageFrame,
      stage,
      canvas,
      vLine,
      hLine,
      edgeTop,
      edgeBottom,
      edgeLeft,
      edgeRight,
      sliceText,
      worldSliceText,
      slider,
    };
  }

  // Shared 4D frame, window width, window level, and deterministic reset controls
  const controlsEl = mk('div', 'nts-nv-controls');
  controlsEl.hidden = true;

  const frameItem = mk('label', 'nts-nv-control-item');
  const frameHead = mk('span', 'nts-nv-slider-label');
  const frameLabel = mk('span', null, 'Frame (4D)');
  const frameValText = mk('span', null, '0 / 0');
  frameHead.append(frameLabel, frameValText);
  const frameInput = mk('input');
  frameInput.type = 'range';
  frameInput.min = '0';
  frameInput.max = '0';
  frameInput.step = '1';
  frameInput.value = '0';
  frameInput.dataset.nvRole = 'frame';
  frameInput.setAttribute('aria-label', '4D temporal frame index');
  frameItem.append(frameHead, frameInput);

  const winItem = mk('label', 'nts-nv-control-item');
  const winHead = mk('span', 'nts-nv-slider-label');
  const winLabel = mk('span', null, 'Window width');
  const winValText = mk('span', null, '—');
  winHead.append(winLabel, winValText);
  const winInput = mk('input');
  winInput.type = 'range';
  winInput.dataset.nvRole = 'window';
  winInput.setAttribute('aria-label', 'Intensity window width');
  winItem.append(winHead, winInput);

  const lvlItem = mk('label', 'nts-nv-control-item');
  const lvlHead = mk('span', 'nts-nv-slider-label');
  const lvlLabel = mk('span', null, 'Window level');
  const lvlValText = mk('span', null, '—');
  lvlHead.append(lvlLabel, lvlValText);
  const lvlInput = mk('input');
  lvlInput.type = 'range';
  lvlInput.dataset.nvRole = 'level';
  lvlInput.setAttribute('aria-label', 'Intensity window level');
  lvlItem.append(lvlHead, lvlInput);

  const resetBtn = mk('button', 'nts-nv-btn', 'Reset view');
  resetBtn.type = 'button';
  resetBtn.dataset.nvRole = 'reset';
  resetBtn.setAttribute('aria-label', 'Reset crosshair, frame, and intensity window/level');

  controlsEl.append(frameItem, winItem, lvlItem, resetBtn);

  const readoutBar = mk('div', 'nts-nv-readout-bar');
  readoutBar.hidden = true;
  const readoutEl = mk('p', 'nts-nv-readout');
  readoutEl.setAttribute('aria-live', 'polite');
  readoutEl.dataset.nvRole = 'readout';
  const valuePill = mk('span', 'nts-nv-value-pill');
  valuePill.dataset.nvRole = 'value-pill';
  readoutBar.append(readoutEl, valuePill);

  const legendEl = mk('div', 'nts-nv-legend');
  const addLegendItem = (swatchClass, label) => {
    const item = mk('span');
    const sw = mk('span', `nts-nv-swatch ${swatchClass}`);
    sw.setAttribute('aria-hidden', 'true');
    item.append(sw, label);
    legendEl.append(item);
  };
  addLegendItem('nts-nv-swatch--gray', 'Grayscale intensity (0.000 is valid data)');
  addLegendItem('nts-nv-swatch--masked', 'Masked out');
  addLegendItem('nts-nv-swatch--missing', 'Unavailable / non-finite (not 0)');

  const regWarning = mk(
    'p',
    'nts-nv-reg-warning',
    'HOLD / CONDITIONAL · scientific_pass=false · Header sform/qform defines scanner-native voxel coordinates only; no verified anatomical registration.',
  );

  container.append(header, statusEl, gridEl, controlsEl, readoutBar, legendEl, regWarning);
  root.append(container);

  // Mutable viewer state
  let volume = null;
  let geometry = null;
  let mask = null;
  let handoffMeta = null;
  let crosshair = [0, 0, 0];
  let frame = 0;
  let windowWidth = 1;
  let windowLevel = 0.5;
  let defaultWindowWidth = 1;
  let defaultWindowLevel = 0.5;
  let viewportSizes = {
    axial: { width: 0, height: 0, aspectRatio: 1 },
    coronal: { width: 0, height: 0, aspectRatio: 1 },
    sagittal: { width: 0, height: 0, aspectRatio: 1 },
  };
  let disposed = false;
  let generation = 0;
  let pending = null;
  let loading = false;

  const invalidate = () => {
    const seq = ++generation;
    const prev = pending;
    pending = null;
    loading = false;
    prev?.abort();
    return seq;
  };

  function emitState() {
    if (typeof options.onStateChange === 'function' && !disposed) {
      try {
        options.onStateChange(getState());
      } catch {
        /* listener errors must not corrupt viewer */
      }
    }
  }

  function inspectVoxelState(ijk, t) {
    if (!volume) return null;
    const [x, y, z] = ijk;
    const [nx, ny, nz] = volume.shape;
    const idx = x + nx * (y + ny * (z + nz * t));
    const spatialIdx = x + nx * (y + ny * z);
    const val = volume.values[idx];
    const isMasked = Boolean(mask && (mask[spatialIdx] === 0 || mask[spatialIdx] === false));
    const isMissing = !Number.isFinite(val);
    const isFiniteZero = !isMasked && !isMissing && val === 0;
    return { value: val, isMasked, isMissing, isFiniteZero };
  }

  function syncViewportSizes() {
    const next = {};
    for (const role of ROLE_ORDER) {
      const ref = panelRefs[role];
      const pMeta = geometry?.planes?.[role];
      const ratio = pMeta && pMeta.physicalAspectRatio > 0 ? pMeta.physicalAspectRatio : 1;
      const frameRect = ref.stageFrame.getBoundingClientRect?.() || { width: 0, height: 0 };
      const stageRect = ref.stage.getBoundingClientRect?.() || { width: 0, height: 0 };
      if (Number.isFinite(frameRect.width) && frameRect.width > 0 && Number.isFinite(frameRect.height) && frameRect.height > 0) {
        const availW = Math.max(1, frameRect.width - 8);
        const availH = Math.max(1, frameRect.height - 8);
        let fitW = availW;
        let fitH = fitW / ratio;
        if (fitH > availH) {
          fitH = availH;
          fitW = fitH * ratio;
        }
        const outW = Math.max(1, Math.round(fitW));
        const outH = Math.max(1, Math.round(fitH));
        ref.stage.style.setProperty('width', `${outW}px`);
        ref.stage.style.setProperty('height', `${outH}px`);
        next[role] = { width: outW, height: outH, aspectRatio: ratio };
      } else {
        ref.stage.style.removeProperty?.('width');
        ref.stage.style.removeProperty?.('height');
        next[role] = {
          width: Number.isFinite(stageRect.width) ? Math.round(stageRect.width) : 0,
          height: Number.isFinite(stageRect.height) ? Math.round(stageRect.height) : 0,
          aspectRatio: ratio,
        };
      }
    }
    viewportSizes = next;
  }

  function clearDisplay(reason, tone = 'UNAVAILABLE') {
    gridEl.hidden = true;
    controlsEl.hidden = true;
    readoutBar.hidden = true;
    chipsEl.replaceChildren();
    for (const role of ROLE_ORDER) {
      const c = panelRefs[role].canvas;
      c.width = 0;
      c.height = 0;
    }
    statusEl.dataset.nvStatus = tone;
    statusEl.textContent = tone === 'LOADING' ? reason : `Unavailable: ${reason}`;
    readoutEl.textContent = '';
  }

  function updateChips() {
    chipsEl.replaceChildren();
    if (!volume || !geometry) return;
    const items = [
      `${volume.sourceId}`,
      `${volume.transform.kind} (code ${volume.transform.code})`,
      geometry.handedness === 'right-handed' ? 'Right-handed (det > 0)' : 'Left-handed / reflected (det < 0)',
      `Spacing ${geometry.voxelSizesMm.map((n) => n.toFixed(2)).join('×')} mm`,
      `Alignment: ${ALIGNMENT_MODE}`,
    ];
    for (const text of items) {
      const ch = mk('span', 'nts-nv-chip', text);
      chipsEl.append(ch);
    }
    if (geometry.isOblique) {
      const ob = mk('span', 'nts-nv-chip nts-nv-chip--warn', `Oblique · max ${geometry.maxObliqueDeg.toFixed(1)}°`);
      chipsEl.append(ob);
    }
    if (handoffMeta?.sourceSha256) {
      chipsEl.append(mk('span', 'nts-nv-chip', `SHA-256 ${handoffMeta.sourceSha256.slice(0, 8)}…`));
    }
  }

  function renderAllPanels() {
    if (!volume || !geometry || disposed) return false;
    const shape = volume.shape;
    if (volume.values.length !== shape.reduce((a, b) => a * b, 1)) {
      volume = null;
      geometry = null;
      clearDisplay('invalid or released volume.');
      return false;
    }

    const winLow = windowLevel - windowWidth / 2;
    const invSpan = windowWidth > 0 ? 1 / windowWidth : 1;

    for (const role of ROLE_ORDER) {
      const ref = panelRefs[role];
      const pMeta = geometry.planes[role];
      const wVal = crosshair[pMeta.sliceAxis];
      const [u, v, w] = pMeta.axes;

      ref.pTitle.textContent = `${pMeta.title} (${pMeta.sliceKey} plane)`;
      ref.pSub.textContent = pMeta.isOblique
        ? `Voxel-aligned · ${pMeta.obliqueAngleDeg.toFixed(1)}° oblique`
        : 'Voxel-aligned';
      ref.stage.style.setProperty('aspect-ratio', String(pMeta.physicalAspectRatio));
      ref.stage.style.aspectRatio = String(pMeta.physicalAspectRatio);

      ref.edgeTop.textContent = pMeta.edges.top;
      ref.edgeBottom.textContent = pMeta.edges.bottom;
      ref.edgeLeft.textContent = pMeta.edges.left;
      ref.edgeRight.textContent = pMeta.edges.right;

      ref.slider.max = String(shape[w] - 1);
      ref.slider.value = String(wVal);
      ref.sliceText.textContent = `Slice ${wVal} / ${shape[w] - 1}`;
      const sliceWorld = voxelToWorld(volume.affineMM, crosshair);
      ref.worldSliceText.textContent = `${sliceWorld[ROLE_TARGETS[role].targetNormal].toFixed(1)} mm`;

      const ctx = ref.canvas.getContext?.('2d');
      if (!ctx) {
        volume = null;
        geometry = null;
        clearDisplay('2D canvas is not supported.');
        return false;
      }
      ref.canvas.width = pMeta.widthVoxels;
      ref.canvas.height = pMeta.heightVoxels;

      let img;
      try {
        img = ctx.createImageData(pMeta.widthVoxels, pMeta.heightVoxels);
      } catch {
        volume = null;
        geometry = null;
        clearDisplay('canvas allocation failed.');
        return false;
      }

      for (let py = 0; py < pMeta.heightVoxels; py++) {
        const vIdx = pMeta.flipY ? pMeta.heightVoxels - 1 - py : py;
        for (let px = 0; px < pMeta.widthVoxels; px++) {
          const hIdx = pMeta.flipX ? pMeta.widthVoxels - 1 - px : px;
          const colArg = pMeta.transpose ? vIdx : hIdx;
          const rowArg = pMeta.transpose ? hIdx : vIdx;
          const hit = sliceIndex(pMeta.sliceKey, colArg, rowArg, wVal, frame, shape);
          const outOff = 4 * (px + pMeta.widthVoxels * py);
          if (!hit) {
            img.data.set([160, 40, 130, 255], outOff);
            continue;
          }
          const [ix, iy, iz] = hit.ijk;
          const spatialIdx = ix + shape[0] * (iy + shape[1] * iz);
          const maskedOut = Boolean(mask && (mask[spatialIdx] === 0 || mask[spatialIdx] === false));
          const val = volume.values[hit.index];

          if (maskedOut) {
            // Subtle slate diagonal crosshatch visually distinct from grayscale intensity 0 and magenta missing
            const hatch = ((px + py) & 1) === 0;
            img.data.set(hatch ? [34, 48, 66, 255] : [18, 27, 39, 255], outOff);
            continue;
          }
          if (!Number.isFinite(val)) {
            // High-visibility magenta pattern for non-finite / unavailable voxels (never coerced to 0)
            const check = ((px ^ py) & 1) === 0;
            img.data.set(check ? [160, 40, 130, 255] : [115, 28, 94, 255], outOff);
            continue;
          }
          const norm = Math.max(0, Math.min(1, (val - winLow) * invSpan));
          const g = Math.round(255 * norm);
          img.data.set([g, g, g, 255], outOff);
        }
      }
      ctx.putImageData(img, 0, 0);

      // Sync SVG vector crosshair cleanly without obscuring backing voxel pixels
      const screenCol = pMeta.flipX ? pMeta.widthVoxels - 1 - crosshair[pMeta.horizAxis] : crosshair[pMeta.horizAxis];
      const screenRow = pMeta.flipY ? pMeta.heightVoxels - 1 - crosshair[pMeta.vertAxis] : crosshair[pMeta.vertAxis];
      const xPct = (((screenCol + 0.5) / pMeta.widthVoxels) * 100).toFixed(3);
      const yPct = (((screenRow + 0.5) / pMeta.heightVoxels) * 100).toFixed(3);
      ref.vLine.setAttribute('x1', xPct);
      ref.vLine.setAttribute('x2', xPct);
      ref.hLine.setAttribute('y1', yPct);
      ref.hLine.setAttribute('y2', yPct);
    }

    // Update shared controls & live voxel/world readouts
    frameInput.max = String(shape[3] - 1);
    frameInput.value = String(frame);
    frameValText.textContent = `${frame} / ${shape[3] - 1}`;
    frameItem.hidden = shape[3] <= 1;

    winInput.value = String(windowWidth);
    winValText.textContent = windowWidth.toPrecision(4);
    lvlInput.value = String(windowLevel);
    lvlValText.textContent = windowLevel.toPrecision(4);

    const worldMm = voxelToWorld(volume.affineMM, crosshair);
    const voxState = inspectVoxelState(crosshair, frame);
    const valStr = voxState.isMissing ? 'UNAVAILABLE' : voxState.value.toPrecision(4);
    readoutEl.textContent =
      `Voxel [${crosshair.join(', ')}] · ${volume.space.id} [${worldMm.map((n) => n.toFixed(3)).join(', ')}] mm · frame ${frame}`;

    if (voxState.isMasked) {
      valuePill.dataset.voxelState = 'masked';
      valuePill.textContent = `MASKED OUT (raw: ${valStr} ${volume.valueUnit})`;
    } else if (voxState.isMissing) {
      valuePill.dataset.voxelState = 'missing';
      valuePill.textContent = 'UNAVAILABLE · NOT 0';
    } else if (voxState.isFiniteZero) {
      valuePill.dataset.voxelState = 'zero';
      valuePill.textContent = `0.000 ${volume.valueUnit} · VALID ZERO`;
    } else {
      valuePill.dataset.voxelState = 'finite';
      valuePill.textContent = `${valStr} ${volume.valueUnit}`;
    }

    statusEl.dataset.nvStatus = 'AVAILABLE';
    statusEl.textContent =
      `${volume.sourceId} · ${shape.join('×')} · ${volume.transform.kind} · frame ${frame}/${shape[3] - 1}`;

    gridEl.hidden = false;
    controlsEl.hidden = false;
    readoutBar.hidden = false;
    syncViewportSizes();
    emitState();
    return true;
  }

  function applyResolved(resolved) {
    if (disposed) return unavailable('View destroyed.');
    if (resolved.status !== 'AVAILABLE') {
      volume = null;
      geometry = null;
      mask = null;
      handoffMeta = null;
      clearDisplay(resolved.reason);
      emitState();
      return resolved;
    }

    volume = resolved.volume;
    geometry = resolved.geometry;
    mask = resolved.mask;
    handoffMeta = resolved.handoffMetadata;

    const [lo, hi] = volume.displayRange;
    defaultWindowWidth = hi - lo;
    defaultWindowLevel = (lo + hi) / 2;
    const span = defaultWindowWidth;
    winInput.min = String(Math.max(span / 1000, Number.MIN_VALUE));
    winInput.max = String(span * 4);
    winInput.step = String(span / 200);
    lvlInput.min = String(lo - span);
    lvlInput.max = String(hi + span);
    lvlInput.step = String(span / 200);

    crosshair = [
      Math.floor(volume.shape[0] / 2),
      Math.floor(volume.shape[1] / 2),
      Math.floor(volume.shape[2] / 2),
    ];
    frame = 0;
    windowWidth = defaultWindowWidth;
    windowLevel = defaultWindowLevel;

    updateChips();
    if (!renderAllPanels()) {
      return unavailable('Tri-planar rendering failed.');
    }
    return { status: 'AVAILABLE', geometry, governance: GOVERNANCE_ENVELOPE };
  }

  function setCrosshair(ijk) {
    if (!volume || disposed || !Array.isArray(ijk) || ijk.length !== 3) return false;
    if (!ijk.every((n, d) => Number.isSafeInteger(n) && n >= 0 && n < volume.shape[d])) return false;
    crosshair = [...ijk];
    return renderAllPanels();
  }

  function setWorldPosition(worldMm) {
    if (!volume || disposed) return false;
    const nearest = worldToNearestVoxel(volume.affineMM, worldMm, volume.shape);
    if (!nearest) return false;
    return setCrosshair(nearest);
  }

  function setFrame(nextFrame) {
    if (!volume || disposed || !Number.isSafeInteger(nextFrame) || nextFrame < 0 || nextFrame >= volume.shape[3]) {
      return false;
    }
    frame = nextFrame;
    return renderAllPanels();
  }

  function setWindowLevel({ window: w, level: l } = {}) {
    if (!volume || disposed) return false;
    if (typeof w !== 'number' || !Number.isFinite(w) || w <= 0) return false;
    if (typeof l !== 'number' || !Number.isFinite(l)) return false;
    windowWidth = w;
    windowLevel = l;
    return renderAllPanels();
  }

  function reset() {
    if (!volume || disposed) return false;
    crosshair = [
      Math.floor(volume.shape[0] / 2),
      Math.floor(volume.shape[1] / 2),
      Math.floor(volume.shape[2] / 2),
    ];
    frame = 0;
    windowWidth = defaultWindowWidth;
    windowLevel = defaultWindowLevel;
    return renderAllPanels();
  }

  function resize() {
    if (disposed) return null;
    syncViewportSizes();
    return viewportSizes;
  }

  // Bind panel interactions cleanly
  for (const role of ROLE_ORDER) {
    const ref = panelRefs[role];
    const onSliceInput = () => {
      if (!volume || !geometry) return;
      const pMeta = geometry.planes[role];
      const next = [...crosshair];
      next[pMeta.sliceAxis] = clampInt(Number(ref.slider.value), 0, pMeta.sliceCount - 1);
      setCrosshair(next);
    };
    const onCanvasClick = (ev) => {
      if (!volume || !geometry) return;
      const rect = ref.stage.getBoundingClientRect?.() || ref.canvas.getBoundingClientRect?.();
      if (!rect || !rect.width || !rect.height) return;
      const pMeta = geometry.planes[role];
      const nx = Math.max(0, Math.min(0.999999, (ev.clientX - rect.left) / rect.width));
      const ny = Math.max(0, Math.min(0.999999, (ev.clientY - rect.top) / rect.height));
      const scCol = Math.floor(nx * pMeta.widthVoxels);
      const scRow = Math.floor(ny * pMeta.heightVoxels);
      const next = [...crosshair];
      next[pMeta.horizAxis] = pMeta.flipX ? pMeta.widthVoxels - 1 - scCol : scCol;
      next[pMeta.vertAxis] = pMeta.flipY ? pMeta.heightVoxels - 1 - scRow : scRow;
      setCrosshair(next);
    };
    const onCanvasKeydown = (ev) => {
      if (!volume || !geometry || ev.altKey || ev.ctrlKey || ev.metaKey) return;
      const pMeta = geometry.planes[role];
      const stepMag = ev.shiftKey ? 5 : 1;
      const next = [...crosshair];
      if (ev.key === 'ArrowRight') {
        next[pMeta.horizAxis] = clampInt(next[pMeta.horizAxis] + (pMeta.flipX ? -1 : 1), 0, volume.shape[pMeta.horizAxis] - 1);
      } else if (ev.key === 'ArrowLeft') {
        next[pMeta.horizAxis] = clampInt(next[pMeta.horizAxis] + (pMeta.flipX ? 1 : -1), 0, volume.shape[pMeta.horizAxis] - 1);
      } else if (ev.key === 'ArrowUp') {
        next[pMeta.vertAxis] = clampInt(next[pMeta.vertAxis] + (pMeta.flipY ? 1 : -1), 0, volume.shape[pMeta.vertAxis] - 1);
      } else if (ev.key === 'ArrowDown') {
        next[pMeta.vertAxis] = clampInt(next[pMeta.vertAxis] + (pMeta.flipY ? -1 : 1), 0, volume.shape[pMeta.vertAxis] - 1);
      } else if (ev.key === 'PageUp') {
        next[pMeta.sliceAxis] = clampInt(next[pMeta.sliceAxis] + stepMag, 0, volume.shape[pMeta.sliceAxis] - 1);
      } else if (ev.key === 'PageDown') {
        next[pMeta.sliceAxis] = clampInt(next[pMeta.sliceAxis] - stepMag, 0, volume.shape[pMeta.sliceAxis] - 1);
      } else if (ev.key === '[' || ev.key === ']') {
        ev.preventDefault?.();
        setFrame(clampInt(frame + (ev.key === ']' ? 1 : -1), 0, volume.shape[3] - 1));
        return;
      } else if (ev.key === 'r' || ev.key === '0') {
        ev.preventDefault?.();
        reset();
        return;
      } else {
        return;
      }
      ev.preventDefault?.();
      setCrosshair(next);
    };

    ref.slider.addEventListener('input', onSliceInput);
    ref.canvas.addEventListener('click', onCanvasClick);
    ref.canvas.addEventListener('keydown', onCanvasKeydown);
    cleanups.push(() => {
      ref.slider.removeEventListener('input', onSliceInput);
      ref.canvas.removeEventListener('click', onCanvasClick);
      ref.canvas.removeEventListener('keydown', onCanvasKeydown);
    });
  }

  const onFrameInput = () => setFrame(Number(frameInput.value));
  const onWinInput = () => setWindowLevel({ window: Number(winInput.value), level: windowLevel });
  const onLvlInput = () => setWindowLevel({ window: windowWidth, level: Number(lvlInput.value) });
  const onResetClick = () => reset();
  frameInput.addEventListener('input', onFrameInput);
  winInput.addEventListener('input', onWinInput);
  lvlInput.addEventListener('input', onLvlInput);
  resetBtn.addEventListener('click', onResetClick);
  cleanups.push(() => {
    frameInput.removeEventListener('input', onFrameInput);
    winInput.removeEventListener('input', onWinInput);
    lvlInput.removeEventListener('input', onLvlInput);
    resetBtn.removeEventListener('click', onResetClick);
  });

  if (ResizeObs) {
    const ro = new ResizeObs(() => resize());
    for (const role of ROLE_ORDER) ro.observe(panelRefs[role].stageFrame);
    cleanups.push(() => ro.disconnect());
  }
  if (win?.addEventListener) {
    const onWinResize = () => resize();
    win.addEventListener('resize', onWinResize);
    cleanups.push(() => win.removeEventListener('resize', onWinResize));
  }

  function getState() {
    const st = disposed ? 'DISPOSED' : loading ? 'LOADING' : volume ? 'AVAILABLE' : 'UNAVAILABLE';
    const worldMm = volume ? voxelToWorld(volume.affineMM, crosshair) : null;
    const vox = volume ? inspectVoxelState(crosshair, frame) : null;
    return Object.freeze({
      status: st,
      alignment: ALIGNMENT_MODE,
      anatomicalRegistrationVerified: false,
      handedness: geometry?.handedness || null,
      isReflected: geometry?.isReflected ?? null,
      isOblique: geometry?.isOblique ?? null,
      voxelSizesMm: geometry?.voxelSizesMm || null,
      planeMapping: geometry?.planeMapping || null,
      crosshair: volume ? Object.freeze([...crosshair]) : null,
      worldMm: worldMm ? Object.freeze(worldMm) : null,
      frame: volume ? frame : null,
      windowLevel: volume ? Object.freeze({ window: windowWidth, level: windowLevel }) : null,
      voxelValue: vox ? Object.freeze(vox) : null,
      viewportSizes: Object.freeze({ ...viewportSizes }),
      governance: GOVERNANCE_ENVELOPE,
    });
  }

  return Object.freeze({
    setVolume(input, volumeOptions = {}) {
      const seq = invalidate();
      if (disposed || seq !== generation) return unavailable('View destroyed or superseded.');
      return applyResolved(resolveTriplanarVolumeInput(input, volumeOptions));
    },
    beginLoad() {
      if (disposed) return null;
      const seq = invalidate();
      if (disposed || seq !== generation) return null;
      volume = null;
      geometry = null;
      mask = null;
      handoffMeta = null;
      loading = true;
      clearDisplay('Loading native voxel volume…', 'LOADING');
      const controller = new AbortController();
      pending = controller;
      const isCurrent = () => !disposed && seq === generation && !controller.signal.aborted;
      return {
        signal: controller.signal,
        complete(input, volumeOptions = {}) {
          if (!isCurrent()) return unavailable('Stale volume load.');
          const next = invalidate();
          if (next !== generation) return unavailable('Stale volume load.');
          return applyResolved(resolveTriplanarVolumeInput(input, volumeOptions));
        },
        fail(reason = 'Native volume loading failed.') {
          if (!isCurrent()) return unavailable('Stale volume load.');
          const next = invalidate();
          if (next !== generation) return unavailable('Stale volume load.');
          clearDisplay(reason, 'UNAVAILABLE');
          emitState();
          return unavailable(reason);
        },
      };
    },
    setCrosshair,
    setWorldPosition,
    setFrame,
    setWindowLevel,
    reset,
    resize,
    getState,
    destroy() {
      if (disposed) return;
      disposed = true;
      invalidate();
      volume = null;
      geometry = null;
      mask = null;
      handoffMeta = null;
      for (const stop of cleanups) stop();
      container.remove();
    },
  });
}
