/* Non-destructive workstation presentation enhancement for Unified 3D Atlas (#752).
 * Hooks into existing unified_spatial DOM, workspace_layout, and nts:validated-atlas-selection
 * without duplicating WebGL renderers, host toolbars, headers, or accessibility controls.
 *
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 */

export const GOVERNANCE_POSTURE = Object.freeze({
  standing: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
});

const EEG_BAND_INFO = Object.freeze({
  delta: 'Delta (1–4 Hz)',
  theta: 'Theta (4–8 Hz)',
  alpha: 'Alpha (8–13 Hz)',
  beta: 'Beta (13–30 Hz)',
  gamma_low: 'Low gamma (30–45 Hz)',
});

const KNOWN_MISSING_TOKENS = new Set(['', 'unavailable', 'missing', 'unknown', 'nan', 'none', 'n/a', '—', '-', '--']);
const INSPECTOR_MIN_PX = 240;
const INSPECTOR_MAX_PX = 460;

const mounts = new WeakMap();

/**
 * Classify a displayed measurement token cleanly so finite zero is never conflated with missing/unknown.
 */
export function classifyNumericState(value) {
  if (value === null || value === undefined) {
    return { state: 'missing', value: null, display: 'UNAVAILABLE', missingReason: 'null_or_undefined' };
  }
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) {
      return { state: 'missing', value: null, display: 'UNAVAILABLE', missingReason: 'non_finite_number' };
    }
    if (value === 0) {
      return { state: 'zero', value: 0, display: '0.000', missingReason: null };
    }
    return { state: 'nonzero', value, display: value.toFixed(3), missingReason: null };
  }
  if (typeof value === 'string') {
    const trimmed = value.trim();
    const lower = trimmed.toLowerCase();
    if (KNOWN_MISSING_TOKENS.has(lower)) {
      return { state: 'missing', value: null, display: 'UNAVAILABLE', missingReason: lower || 'empty_value' };
    }
    if (/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(trimmed)) {
      const parsed = Number(trimmed);
      if (!Number.isFinite(parsed)) {
        return { state: 'missing', value: null, display: 'UNAVAILABLE', missingReason: 'non_finite_string' };
      }
      if (parsed === 0) {
        return { state: 'zero', value: 0, display: '0.000', missingReason: null };
      }
      return { state: 'nonzero', value: parsed, display: parsed.toFixed(3), missingReason: null };
    }
    return { state: 'missing', value: null, display: 'UNAVAILABLE', missingReason: 'unparseable_value' };
  }
  return { state: 'missing', value: null, display: 'UNAVAILABLE', missingReason: 'unsupported_type' };
}

/**
 * Classify status text into a restrained visual tone without masking abstention notices.
 */
export function classifyStatusTone(text) {
  const s = typeof text === 'string' ? text.trim().toLowerCase() : '';
  if (!s) return 'neutral';
  if (/unavailable|not ready|failed|error|abstain|mismatch|unverified|no export|no valid/.test(s)) {
    return 'unavailable';
  }
  if (/loading|checking|fetching/.test(s)) {
    return 'loading';
  }
  if (/ready|non-spatial|no anatomical coordinates|dataset view ready|template display ready/.test(s)) {
    return 'ready';
  }
  return 'neutral';
}

function resolveSpaceClassification({ view, sensorDisplay, templateActive, overlayMode, registrationState }) {
  if (overlayMode && !['mapper', 'dependencies', 'measurements'].includes(view)) {
    return {
      spaceKind: 'declared_transform',
      spaceBadge: 'Declared transform · unverified',
      regDefault: registrationState || 'Declared affine contract only (not anatomically certified)',
    };
  }
  if (view === 'anatomy') {
    return {
      spaceKind: 'reference_anatomy',
      spaceBadge: 'Reference anatomy',
      regDefault: registrationState || 'Unverified against participant anatomy; overlays disabled',
    };
  }
  if (view === 'mapper') {
    return {
      spaceKind: 'non_spatial_mapper',
      spaceBadge: 'Non-spatial Mapper',
      regDefault: 'Coordinate-free feature space (registration does not apply)',
    };
  }
  if (view === 'dependencies' || view === 'measurements') {
    return {
      spaceKind: 'inventory',
      spaceBadge: 'Inventory & audit',
      regDefault: 'Non-spatial repository & measurement audit',
    };
  }
  if (view === 'connectome') {
    return {
      spaceKind: 'native_space',
      spaceBadge: 'Native-space data',
      regDefault: registrationState || 'Declared MNI152 centroids; GLB correspondence unverified',
    };
  }
  if (templateActive || sensorDisplay === 'template') {
    return {
      spaceKind: 'schematic_template',
      spaceBadge: 'Schematic template',
      regDefault: registrationState || 'Unregistered fsaverage5 display surface (not source localization)',
    };
  }
  return {
    spaceKind: 'native_space',
    spaceBadge: 'Native-space data',
    regDefault: registrationState || 'Unregistered 2D native sensor plane (no cortical mapping)',
  };
}

function resolveActiveLayers({ view, sensorDisplay, templateLayers, templateActive }) {
  const eeg = Boolean(
    (templateActive && templateLayers?.eeg) ||
    (!templateActive && view === 'eeg'),
  );
  const topology = Boolean(
    (templateActive && templateLayers?.topology) ||
    (!templateActive && view === 'topology'),
  );
  return {
    anatomy: view === 'anatomy',
    eeg,
    connectome: view === 'connectome',
    topology,
    mapper: view === 'mapper',
  };
}

/**
 * Build explicit per-view units, layer-driven legend semantics, space classification,
 * provenance/registration summary, and honest boundary notices.
 */
export function buildViewPresentationSpec({
  view = 'anatomy',
  band = 'alpha',
  threshold = 0.3,
  sensorDisplay = null,
  templateLayers = null,
  templateActive = false,
  overlayMode = null,
  sourceProvenance = null,
  registrationState = null,
  valueCounts = null,
} = {}) {
  const bandLabel = Object.hasOwn(EEG_BAND_INFO, band) ? EEG_BAND_INFO[band] : 'Selected band';
  const finiteThreshold = typeof threshold === 'number' && Number.isFinite(threshold)
    ? Math.max(0.3, Math.min(1, threshold))
    : 0.3;

  const activeLayers = resolveActiveLayers({ view, sensorDisplay, templateLayers, templateActive });
  const space = resolveSpaceClassification({ view, sensorDisplay, templateActive, overlayMode, registrationState });

  const layerDescriptors = [];
  if (activeLayers.anatomy) {
    layerDescriptors.push({
      id: 'anatomy',
      label: '01 · Reference anatomy',
      unitLabel: 'Reference mesh index (dimensionless geometry)',
      unitRange: 'Structural hierarchy · L / R / Bilateral',
      swatches: [
        { style: 'background:#6488a8', text: 'Named reference meshes (opacity controllable)' },
        { cls: 'nts-wp-swatch--missing', text: 'Unverified participant registration (overlays disabled)' },
      ],
    });
  }
  if (activeLayers.eeg) {
    const scaleKind = sensorDisplay === 'native' && !templateActive ? 'Native HSL ramp [0, 1]' : `Template 5-stop ramp [0.000, 1.000]`;
    layerDescriptors.push({
      id: 'eeg',
      label: 'EEG relative power layer',
      unitLabel: 'relative power (0–1, dimensionless band ratio)',
      unitRange: `${bandLabel} · ${scaleKind}`,
      swatches: [
        { cls: 'nts-wp-swatch--zero', text: '0.000 · Finite zero band power (valid reading)' },
        { cls: 'nts-wp-swatch--missing', text: 'UNAVAILABLE · Missing band or unpositioned zone (not 0)' },
      ],
    });
  }
  if (activeLayers.connectome) {
    layerDescriptors.push({
      id: 'connectome',
      label: '03 · Functional connectome',
      unitLabel: 'Pearson r ∈ [−1.00, +1.00] (functional edge correlation)',
      unitRange: `Displayed edges |r| ≥ ${finiteThreshold.toFixed(2)} (export floor ≥ 0.30)`,
      legendType: 'connectome',
      swatches: [
        { style: 'background:#4adbd0', text: 'Positive correlation (r ≥ 0)' },
        { style: 'background:#ff866f', text: 'Negative correlation (r < 0)' },
        { cls: 'nts-wp-swatch--missing', text: 'Suppressed below threshold or missing export (not 0)' },
      ],
    });
  }
  if (activeLayers.topology) {
    layerDescriptors.push({
      id: 'topology',
      label: 'Topology winding & H1 layer',
      unitLabel: 'signed triangle winding w (cycles) · H1 birth-cell index pairs',
      unitRange: 'Rings: |w| > 0.060 cutoff · H1 lines: top 24 persistent birth pairs',
      swatches: [
        { style: 'background:#ffa14a', text: 'Positive winding ring (w > +0.06)' },
        { style: 'background:#45baff', text: 'Negative winding ring (w < −0.06)' },
        { style: 'background:#d4a1ff', text: 'H1 birth-cell channel pair segment' },
        { style: 'background:#485766', text: 'Neutral curvature surface (not band power)' },
      ],
    });
  }
  if (activeLayers.mapper) {
    layerDescriptors.push({
      id: 'mapper',
      label: '05 · Mapper (non-spatial)',
      unitLabel: 'cluster size (integer windows) · shared-window overlap edges',
      unitRange: 'Non-metric topological summary · window selection',
      swatches: [
        { style: 'background:#64ddf1', text: 'Cluster node (size = exported windows)' },
        { style: 'background:#f6c453', text: 'Selected cluster node (shared windows)' },
      ],
    });
  }
  if (view === 'dependencies' || view === 'measurements') {
    layerDescriptors.push({
      id: view,
      label: view === 'dependencies' ? '06 · Research inventory' : '07 · Scientific panels',
      unitLabel: view === 'dependencies'
        ? 'workflow stage / module readiness status'
        : 'explicitly declared panel metric units (UNAVAILABLE if absent)',
      unitRange: view === 'dependencies'
        ? 'CODE_PRESENT | NOT_IN_CHECKOUT | CHECKOUT_UNAVAILABLE'
        : 'Missing metrics hatched separately from 0',
      swatches: view === 'measurements'
        ? [
            { cls: 'nts-wp-swatch--zero', text: '0.000 · Valid finite zero measurement' },
            { cls: 'nts-wp-swatch--missing', text: 'UNAVAILABLE · Missing or abstained (never zero-filled)' },
          ]
        : [],
    });
  }
  if (layerDescriptors.length === 0) {
    layerDescriptors.push({
      id: 'surface-only',
      label: 'Reference display surface only',
      unitLabel: 'Curvature shading only (no scalar data layer active)',
      unitRange: 'Enable EEG field or Topology layer above viewport',
      swatches: [],
    });
  }

  const baseMeta = {
    anatomy: { index: '01', label: 'Reference anatomy', semanticKind: 'REFERENCE_GEOMETRY', coordinateFrame: 'Reference anatomy · scene local', isSchematic: false, isNonSpatial: false, defaultSource: 'Reference asset · identity not verified here', boundaryNotice: 'Reference template anatomy only; not a participant MRI/scan or metric stereotactic frame.' },
    eeg: { index: '02', label: 'EEG projection', semanticKind: 'DERIVED', coordinateFrame: templateActive || sensorDisplay === 'template' ? 'fsaverage5 display template' : 'Native 2D sensor plane', isSchematic: true, isNonSpatial: false, defaultSource: 'Export identity unavailable', boundaryNotice: 'Schematic scalp-zone projection — not cortical source localization.' },
    connectome: { index: '03', label: 'Functional connectome', semanticKind: 'DERIVED', coordinateFrame: 'Declared atlas centroids', isSchematic: false, isNonSpatial: false, defaultSource: 'Export identity unavailable', boundaryNotice: 'Functional correlations across declared centroids; not white-matter tracts or causal pathways.' },
    topology: { index: '04', label: 'Sensor topology', semanticKind: 'DERIVED', coordinateFrame: templateActive || sensorDisplay === 'template' ? 'fsaverage5 display template' : 'Native 2D sensor plane', isSchematic: true, isNonSpatial: false, defaultSource: 'Export identity unavailable', boundaryNotice: activeLayers.eeg ? 'Schematic scalp EEG layer + winding/H1 display glyphs — not source localization or neural tracts.' : 'Winding rings and H1 birth-cell pairs are display glyphs only, not traced cycles or neural pathways.' },
    mapper: { index: '05', label: 'Mapper (non-spatial)', semanticKind: 'DERIVED', coordinateFrame: 'Feature space · non-spatial ring layout', isSchematic: false, isNonSpatial: true, defaultSource: 'Export identity unavailable', boundaryNotice: 'Non-spatial feature-space graph: layout coordinates and distances have no anatomical interpretation.' },
    dependencies: { index: '06', label: 'Research inventory', semanticKind: 'INVENTORY', coordinateFrame: 'Declared repository stages · non-spatial', isSchematic: false, isNonSpatial: true, defaultSource: 'Repository workflow declaration', boundaryNotice: 'Organizational stage inventory only; code presence does not constitute scientific validation.' },
    measurements: { index: '07', label: 'Scientific panels', semanticKind: 'INVENTORY', coordinateFrame: 'Audit metrics · six-surface & preservation checks', isSchematic: false, isNonSpatial: true, defaultSource: 'Command-center audit inventory', boundaryNotice: 'Inventory and audit panels only; synthetic fixtures remain explicitly badged.' },
  };
  const meta = baseMeta[view] || baseMeta.anatomy;
  const primary = layerDescriptors[0];

  return {
    view,
    index: meta.index,
    label: meta.label,
    semanticKind: meta.semanticKind,
    coordinateFrame: meta.coordinateFrame,
    spaceKind: space.spaceKind,
    spaceBadge: space.spaceBadge,
    sourceProvenance: sourceProvenance || meta.defaultSource,
    registrationState: space.regDefault,
    sensorDisplay: sensorDisplay || null,
    activeLayers,
    layers: layerDescriptors,
    unitLabel: layerDescriptors.map((l) => l.unitLabel).join(' + '),
    unitRange: primary.unitRange,
    isSchematic: meta.isSchematic || activeLayers.eeg || activeLayers.topology,
    isNonSpatial: meta.isNonSpatial,
    legendType: activeLayers.connectome ? 'connectome' : activeLayers.eeg ? 'eeg' : activeLayers.topology ? 'topology' : view,
    swatches: layerDescriptors.flatMap((l) => l.swatches || []),
    boundaryNotice: activeLayers.eeg && !meta.boundaryNotice.toLowerCase().includes('not source localization')
      ? `${meta.boundaryNotice} Active EEG overlay is schematic, not source localization.`
      : meta.boundaryNotice,
    valueCounts: valueCounts || null,
    governance: GOVERNANCE_POSTURE,
  };
}

function viewportTierForWidth(width) {
  if (typeof width !== 'number' || !Number.isFinite(width)) return 'desktop';
  if (width <= 680) return 'mobile';
  if (width <= 1024) return 'tablet';
  return 'desktop';
}

function defaultInspectorWidth(winWidth) {
  if (typeof winWidth !== 'number' || !Number.isFinite(winWidth)) return 266;
  return Math.max(248, Math.min(276, Math.round(winWidth * 0.185)));
}

function clampInspectorWidth(px, winWidth) {
  const safeWin = typeof winWidth === 'number' && Number.isFinite(winWidth) ? winWidth : 1440;
  const maxByViewport = Math.max(INSPECTOR_MIN_PX, Math.min(INSPECTOR_MAX_PX, safeWin - 156 - 520));
  return Math.round(Math.max(INSPECTOR_MIN_PX, Math.min(maxByViewport, px)));
}

function readActiveView(root) {
  const pressedResearch = root.querySelector?.('button[data-research-view][aria-pressed="true"]');
  if (pressedResearch?.dataset?.researchView) return pressedResearch.dataset.researchView;
  const pressedView = root.querySelector?.('button[data-view][aria-pressed="true"]');
  if (pressedView?.dataset?.view) return pressedView.dataset.view;
  return 'anatomy';
}

function readReducedMotion(root, win, options, hostOverride) {
  if (typeof options.reducedMotion === 'boolean') return options.reducedMotion;
  if (typeof hostOverride === 'boolean') return hostOverride;
  if (options.a11yPreferences?.getState) {
    return options.a11yPreferences.getState().reducedMotion === true;
  }
  const hostBtn = root.querySelector?.('.atlas-access-tools button[aria-pressed]');
  const btnPressed = hostBtn && hostBtn.textContent?.toLowerCase().includes('reduce motion')
    ? hostBtn.getAttribute('aria-pressed') === 'true'
    : false;
  const layer = root.querySelector?.('[data-a11y-reduced-motion]');
  const layerReduced = layer ? layer.getAttribute('data-a11y-reduced-motion') === 'true' : false;
  let mediaReduced = false;
  if (win?.matchMedia) {
    try {
      mediaReduced = win.matchMedia('(prefers-reduced-motion: reduce)').matches === true;
    } catch { /* ignore */ }
  }
  return btnPressed || layerReduced || mediaReduced;
}

function readHighContrast(root, win, options) {
  if (typeof options.highContrast === 'boolean') return options.highContrast;
  if (options.a11yPreferences?.getState) {
    return options.a11yPreferences.getState().highContrast === true;
  }
  const layer = root.querySelector?.('[data-a11y-high-contrast]');
  if (layer) return layer.getAttribute('data-a11y-high-contrast') === 'true';
  if (win?.matchMedia) {
    try {
      return win.matchMedia('(prefers-contrast: more)').matches === true;
    } catch { /* ignore */ }
  }
  return false;
}

/**
 * Mount isolated visual presentation enhancements onto existing unified_spatial `main.workspace`.
 */
export function mountWorkstationPolish(root, options = {}) {
  if (!root || !root.ownerDocument) {
    throw new TypeError('mountWorkstationPolish requires a workspace DOM element');
  }
  if (mounts.has(root)) return mounts.get(root);

  const doc = root.ownerDocument;
  const win = doc.defaultView || (typeof window !== 'undefined' ? window : null);
  const inspector = root.querySelector('.inspector');
  const framesContainer = root.querySelector('.frames');
  const legendEl = root.querySelector('#legend');
  const selectionEl = root.querySelector('#selection');
  const measurementsEl = root.querySelector('#measurements');
  const statusEl = root.querySelector('#status');
  const sensorDisplayEl = root.querySelector('#sensor-display');
  const templateLayersEl = root.querySelector('#template-layers');
  const anatomyContextStatusEl = root.querySelector('#anatomy-context-status');
  const anatomyRegStateEl = root.querySelector('#anatomy-registration-state');
  const subjectEl = root.querySelector('#subject');
  const bandEl = root.querySelector('#band');
  const thresholdEl = root.querySelector('#threshold');
  const sciInspectorEl = root.querySelector('#atlas-scientific-inspector');

  let disposed = false;
  let explicitReducedMotion = typeof options.reducedMotion === 'boolean' ? options.reducedMotion : null;
  let hostReducedOverride = null;
  let customInspectorWidth = null;
  let lastAtlasSummary = null;
  const collapseState = new Map([
    ['structure-groups', true],
    ['eeg-overlay-row', true],
    ['layer-row', false],
    ['measurements', false],
    ['scientific-inspector', false],
  ]);

  const cleanups = [];
  const fieldsetHandles = [];
  const sectionHandles = [];

  root.classList.add('nts-workstation-polish');
  doc.body?.classList?.add('nts-wp-body');

  // Insert accessible vertical resizer handle directly before inspector on desktop.
  let resizerEl = null;
  if (inspector && inspector.parentNode === root) {
    resizerEl = doc.createElement('div');
    resizerEl.className = 'nts-wp-resizer';
    resizerEl.setAttribute('role', 'separator');
    resizerEl.setAttribute('aria-orientation', 'vertical');
    resizerEl.setAttribute('aria-label', 'Resize inspector panel');
    resizerEl.setAttribute('aria-valuemin', String(INSPECTOR_MIN_PX));
    resizerEl.setAttribute('aria-valuemax', String(INSPECTOR_MAX_PX));
    resizerEl.tabIndex = 0;
    root.insertBefore(resizerEl, inspector);

    const onResizerKeydown = (ev) => {
      if (disposed || viewportTierForWidth(win?.innerWidth ?? 1440) !== 'desktop') return;
      const current = customInspectorWidth ?? defaultInspectorWidth(win?.innerWidth ?? 1440);
      let next = null;
      if (ev.key === 'ArrowLeft') next = current + 16;
      else if (ev.key === 'ArrowRight') next = current - 16;
      else if (ev.key === 'Home') next = INSPECTOR_MIN_PX;
      else if (ev.key === 'End') next = INSPECTOR_MAX_PX;
      else if (ev.key === '0') { customInspectorWidth = null; syncInspectorWidth(); return; }
      if (next === null) return;
      ev.preventDefault?.();
      setInspectorWidth(next);
    };
    resizerEl.addEventListener('keydown', onResizerKeydown);
    cleanups.push(() => resizerEl.removeEventListener('keydown', onResizerKeydown));

    let dragging = false;
    let startX = 0;
    let startW = 0;
    const endDrag = () => {
      if (!dragging) return;
      dragging = false;
      resizerEl.classList.remove('is-dragging');
      if (framesContainer?.style) framesContainer.style.pointerEvents = '';
    };
    const onPointerDown = (ev) => {
      if (disposed || ev.button !== 0 || viewportTierForWidth(win?.innerWidth ?? 1440) !== 'desktop') return;
      dragging = true;
      startX = ev.clientX;
      startW = inspector.getBoundingClientRect?.().width || customInspectorWidth || defaultInspectorWidth(win?.innerWidth ?? 1440);
      resizerEl.classList.add('is-dragging');
      resizerEl.setPointerCapture?.(ev.pointerId);
      if (framesContainer?.style) framesContainer.style.pointerEvents = 'none';
      ev.preventDefault?.();
    };
    const onPointerMove = (ev) => {
      if (!dragging || disposed) return;
      setInspectorWidth(startW + (startX - ev.clientX));
    };
    resizerEl.addEventListener('pointerdown', onPointerDown);
    win?.addEventListener?.('pointermove', onPointerMove);
    win?.addEventListener?.('pointerup', endDrag);
    win?.addEventListener?.('pointercancel', endDrag);
    cleanups.push(() => {
      endDrag();
      resizerEl.removeEventListener('pointerdown', onPointerDown);
      win?.removeEventListener?.('pointermove', onPointerMove);
      win?.removeEventListener?.('pointerup', endDrag);
      win?.removeEventListener?.('pointercancel', endDrag);
      resizerEl.remove();
    });
  }

  function syncInspectorWidth() {
    const winW = win?.innerWidth ?? 1440;
    const isHidden = root.classList.contains('workspace-inspector-closed') || viewportTierForWidth(winW) !== 'desktop';
    const effective = customInspectorWidth !== null
      ? clampInspectorWidth(customInspectorWidth, winW)
      : defaultInspectorWidth(winW);
    if (customInspectorWidth !== null) {
      root.style?.setProperty?.('--wp-inspector-width', `${effective}px`);
    } else {
      root.style?.removeProperty?.('--wp-inspector-width');
    }
    if (resizerEl) {
      resizerEl.setAttribute('aria-valuenow', String(effective));
      resizerEl.setAttribute('aria-hidden', String(isHidden));
      resizerEl.tabIndex = isHidden ? -1 : 0;
    }
    return effective;
  }

  function setupCollapsibleFieldset(fs, sectionId, titleText, countReader) {
    if (!fs || fs.querySelector('button.nts-wp-disclosure-btn')) return;
    const legend = fs.querySelector('legend');
    if (!legend) return;
    const origNodes = [...(legend.children || [])];
    const origText = legend.textContent?.trim() || titleText;
    const btn = doc.createElement('button');
    btn.type = 'button';
    btn.className = 'nts-wp-disclosure-btn';
    btn.dataset.wpSection = sectionId;
    if (fs.id) btn.setAttribute('aria-controls', fs.id);
    const labelSpan = doc.createElement('span');
    labelSpan.textContent = origText;
    const metaSpan = doc.createElement('span');
    metaSpan.className = 'nts-wp-disclosure-meta';
    const countSpan = doc.createElement('span');
    const chevron = doc.createElement('span');
    chevron.className = 'nts-wp-chevron';
    chevron.setAttribute('aria-hidden', 'true');
    metaSpan.append(countSpan, chevron);
    btn.append(labelSpan, metaSpan);

    const sync = () => {
      const collapsed = Boolean(collapseState.get(sectionId));
      btn.setAttribute('aria-expanded', String(!collapsed));
      fs.classList.toggle('nts-wp-collapsed', collapsed);
      const nextCount = countReader ? countReader() : '';
      if (countSpan.textContent !== nextCount) countSpan.textContent = nextCount;
    };
    const onClick = () => {
      collapseState.set(sectionId, !collapseState.get(sectionId));
      sync();
    };
    btn.addEventListener('click', onClick);
    fs.classList.add('nts-wp-fieldset');
    legend.replaceChildren(btn);
    sync();

    fieldsetHandles.push({
      sectionId,
      sync,
      destroy() {
        btn.removeEventListener('click', onClick);
        fs.classList.remove('nts-wp-fieldset', 'nts-wp-collapsed');
        if (origNodes.length) legend.replaceChildren(...origNodes);
        else legend.textContent = origText;
      },
    });
  }

  function setupSectionToggle(targetEl, sectionId, titleText, metaReader) {
    if (!targetEl || !targetEl.parentNode) return;
    const btn = doc.createElement('button');
    btn.type = 'button';
    btn.className = 'nts-wp-disclosure-btn';
    btn.id = `nts-wp-toggle-${sectionId}`;
    if (targetEl.id) btn.setAttribute('aria-controls', targetEl.id);
    const labelSpan = doc.createElement('span');
    labelSpan.textContent = titleText;
    const metaSpan = doc.createElement('span');
    metaSpan.className = 'nts-wp-disclosure-meta';
    const countSpan = doc.createElement('span');
    const chevron = doc.createElement('span');
    chevron.className = 'nts-wp-chevron';
    chevron.setAttribute('aria-hidden', 'true');
    metaSpan.append(countSpan, chevron);
    btn.append(labelSpan, metaSpan);
    targetEl.parentNode.insertBefore(btn, targetEl);

    const sync = () => {
      const collapsed = Boolean(collapseState.get(sectionId));
      const meta = metaReader ? metaReader() : '';
      const hasBody = meta !== null;
      btn.hidden = !hasBody;
      if (!hasBody) {
        targetEl.classList.remove('nts-wp-panel-collapsed');
        return;
      }
      btn.setAttribute('aria-expanded', String(!collapsed));
      targetEl.classList.toggle('nts-wp-panel-collapsed', collapsed);
      countSpan.textContent = meta || '';
    };
    const onClick = () => {
      collapseState.set(sectionId, !collapseState.get(sectionId));
      sync();
    };
    btn.addEventListener('click', onClick);
    sync();

    sectionHandles.push({
      sectionId,
      sync,
      destroy() {
        btn.removeEventListener('click', onClick);
        btn.remove();
        targetEl.classList.remove('nts-wp-panel-collapsed');
      },
    });
  }

  // Contextual legend card placed directly beneath #legend in the right inspector.
  const legendCard = doc.createElement('section');
  legendCard.id = 'nts-wp-legend-card';
  legendCard.className = 'nts-wp-legend-card';
  legendCard.setAttribute('aria-label', 'Coordinate space, provenance, active layer units, and scope boundaries');
  if (inspector) {
    if (legendEl && legendEl.parentNode === inspector) legendEl.after(legendCard);
    else if (selectionEl && selectionEl.parentNode === inspector) inspector.insertBefore(legendCard, selectionEl);
    else inspector.append(legendCard);
  }

  const catFs = root.querySelector('#anatomy-controls fieldset');
  setupCollapsibleFieldset(catFs, 'structure-groups', 'Structure groups', () => {
    const boxes = catFs?.querySelectorAll?.('input[type="checkbox"]') || [];
    if (!boxes.length) return '';
    const active = [...boxes].filter((b) => b.checked).length;
    return `${active}/${boxes.length}`;
  });
  setupCollapsibleFieldset(root.querySelector('#eeg-overlay-row'), 'eeg-overlay-row', 'Same-recording overlays');
  setupCollapsibleFieldset(root.querySelector('#layer-row'), 'layer-row', 'Topology layers');
  setupSectionToggle(measurementsEl, 'measurements', 'Displayed values', () => {
    const count = measurementsEl?.querySelectorAll?.('.measure-row')?.length || 0;
    return count > 0 ? `${count} rows` : null;
  });
  setupSectionToggle(sciInspectorEl, 'scientific-inspector', 'Evidence & provenance', () => (
    sciInspectorEl && sciInspectorEl.textContent.trim().length > 0 ? 'detail' : null
  ));

  function annotateMeasurements() {
    const counts = { present: 0, zero: 0, missing: 0 };
    if (!measurementsEl) return null;
    const rows = measurementsEl.querySelectorAll('.measure-row');
    for (const row of rows) {
      const valueEl = row.querySelector('b') || row.children?.[1];
      if (!valueEl) continue;
      const classified = classifyNumericState(valueEl.textContent);
      row.dataset.valueState = classified.state;
      if (classified.state === 'zero') {
        counts.zero += 1;
        counts.present += 1;
      } else if (classified.state === 'nonzero') {
        counts.present += 1;
      } else {
        counts.missing += 1;
      }
    }
    if (rows.length === 0 && Array.isArray(lastAtlasSummary?.values)) {
      for (const entry of lastAtlasSummary.values) {
        const classified = classifyNumericState(entry?.value);
        if (classified.state === 'zero') {
          counts.zero += 1;
          counts.present += 1;
        } else if (classified.state === 'nonzero') {
          counts.present += 1;
        } else {
          counts.missing += 1;
        }
      }
    }
    return counts.present + counts.zero + counts.missing > 0 ? counts : null;
  }

  function renderLegendCard(spec) {
    if (!legendCard.parentNode) return;
    const head = doc.createElement('div');
    head.className = 'nts-wp-legend-head';
    const spacePill = doc.createElement('span');
    spacePill.className = 'nts-wp-space-pill';
    spacePill.dataset.spaceKind = spec.spaceKind;
    spacePill.textContent = spec.spaceBadge;
    head.append(spacePill);
    if (spec.activeLayers.eeg && spec.isSchematic) {
      const flag = doc.createElement('span');
      flag.className = 'nts-wp-flag-pill nts-wp-flag-pill--warn';
      flag.textContent = 'Schematic';
      head.append(flag);
    }
    if (spec.isNonSpatial) {
      const flag = doc.createElement('span');
      flag.className = 'nts-wp-flag-pill nts-wp-flag-pill--warn';
      flag.textContent = 'Non-spatial';
      head.append(flag);
    }

    const provGrid = doc.createElement('dl');
    provGrid.className = 'nts-wp-prov-grid';
    for (const [k, v] of [
      ['Source', spec.sourceProvenance],
      ['Reg', spec.registrationState],
      ['Frame', spec.coordinateFrame],
    ]) {
      const dt = doc.createElement('dt');
      dt.textContent = k;
      const dd = doc.createElement('dd');
      dd.textContent = v;
      provGrid.append(dt, dd);
    }

    const nodes = [head, provGrid];
    for (const layer of spec.layers) {
      const unitRow = doc.createElement('div');
      unitRow.className = 'nts-wp-unit-row';
      unitRow.textContent = `Unit (${layer.label}): ${layer.unitLabel} — ${layer.unitRange}`;
      nodes.push(unitRow);
      if (layer.legendType === 'connectome') {
        const bar = doc.createElement('div');
        bar.className = 'nts-wp-corr-bar';
        bar.setAttribute('aria-hidden', 'true');
        nodes.push(bar);
      }
    }

    if (spec.swatches?.length) {
      const list = doc.createElement('ul');
      list.className = 'nts-wp-swatch-list';
      for (const sw of spec.swatches) {
        const li = doc.createElement('li');
        li.className = 'nts-wp-swatch-item';
        const swatch = doc.createElement('span');
        swatch.className = `nts-wp-swatch ${sw.cls || ''}`.trim();
        if (sw.style) swatch.setAttribute('style', sw.style);
        swatch.setAttribute('aria-hidden', 'true');
        const copy = doc.createElement('span');
        copy.textContent = sw.text;
        li.append(swatch, copy);
        list.append(li);
      }
      nodes.push(list);
    }
    if (spec.valueCounts) {
      const row = doc.createElement('div');
      row.className = 'nts-wp-counts-row';
      row.textContent = `Valid: ${spec.valueCounts.present} · Zero: ${spec.valueCounts.zero} · Unavailable: ${spec.valueCounts.missing} (not coerced to 0)`;
      nodes.push(row);
    }
    const boundary = doc.createElement('p');
    boundary.className = 'nts-wp-boundary-note';
    boundary.textContent = spec.boundaryNotice;
    nodes.push(boundary);
    legendCard.replaceChildren(...nodes);
  }

  let currentSpec = null;

  function readProvenanceContext(view, sensorDisplay, templateActive) {
    const subj = subjectEl?.value ? ` (${subjectEl.value})` : '';
    let sourceProvenance = null;
    let registrationState = null;

    if (view === 'anatomy') {
      const ctxStatus = anatomyContextStatusEl?.textContent?.trim();
      const regText = anatomyRegStateEl?.textContent?.trim();
      if (ctxStatus) sourceProvenance = ctxStatus;
      if (regText) registrationState = regText;
    } else if (lastAtlasSummary?.available === true && lastAtlasSummary?.state?.view === view &&
      (!subjectEl?.value || lastAtlasSummary.state.subject === subjectEl.value) &&
      typeof lastAtlasSummary.source === 'string' && lastAtlasSummary.source.trim()) {
      sourceProvenance = `${lastAtlasSummary.source}${subj}`;
    }

    // Host events describe display state; they do not certify registration.
    // The current workstation has no registered-overlay mode.
    const overlayMode = null;
    if (overlayMode) {
      registrationState = 'Affine contract declared (not anatomically certified)';
    } else if (view === 'eeg' || view === 'topology') {
      if (templateActive || sensorDisplay === 'template') {
        registrationState = 'Unregistered fsaverage5 schematic display (not source localization)';
      } else {
        registrationState = 'Unregistered 2D native sensor plane';
      }
    }
    return { sourceProvenance, registrationState, overlayMode };
  }

  function refresh() {
    if (disposed) return null;
    const width = win?.innerWidth ?? 1280;
    root.dataset.wpViewportTier = viewportTierForWidth(width);
    const reduced = explicitReducedMotion !== null
      ? explicitReducedMotion
      : readReducedMotion(root, win, options, hostReducedOverride);
    root.dataset.wpReducedMotion = String(reduced);
    root.dataset.wpHighContrast = String(readHighContrast(root, win, options));
    syncInspectorWidth();

    if (selectionEl) {
      const hasSel = selectionEl.textContent.trim().length > 0;
      if (hasSel) selectionEl.dataset.hasSelection = 'true';
      else delete selectionEl.dataset.hasSelection;
    }
    if (statusEl) {
      statusEl.dataset.statusTone = classifyStatusTone(statusEl.textContent);
    }

    const valueCounts = annotateMeasurements();
    const view = readActiveView(root);
    const band = bandEl?.value || lastAtlasSummary?.state?.band || 'alpha';
    const parsedThresh = Number(thresholdEl?.value);
    const threshold = Number.isFinite(parsedThresh) ? parsedThresh : 0.3;
    const sensorDisplay = sensorDisplayEl?.value || null;
    const templateActive = Boolean(templateLayersEl && !templateLayersEl.hidden && ['eeg', 'topology'].includes(view));
    const templateLayers = templateLayersEl
      ? {
          eeg: Boolean(templateLayersEl.querySelector?.('[data-template-layer="eeg"]')?.checked),
          topology: Boolean(templateLayersEl.querySelector?.('[data-template-layer="topology"]')?.checked),
        }
      : null;

    const { sourceProvenance, registrationState, overlayMode } = readProvenanceContext(view, sensorDisplay, templateActive);
    currentSpec = buildViewPresentationSpec({
      view,
      band,
      threshold,
      sensorDisplay,
      templateLayers,
      templateActive,
      overlayMode,
      sourceProvenance,
      registrationState,
      valueCounts,
    });

    // Layer-driven EEG scale visibility: visible if and only if EEG layer is active!
    if (legendEl) {
      legendEl.dataset.wpEegLegend = currentSpec.activeLayers.eeg && legendEl.dataset.eegScaleAvailable !== 'false' ? 'visible' : 'hidden';
      legendEl.dataset.wpScaleMode = (currentSpec.activeLayers.eeg && sensorDisplay === 'native' && !templateActive)
        ? 'native-hsl'
        : 'template-ramp';
    }

    renderLegendCard(currentSpec);
    for (const h of fieldsetHandles) h.sync();
    for (const h of sectionHandles) h.sync();
    return getState();
  }

  const onValidatedSelection = (ev) => {
    lastAtlasSummary = ev?.detail || null;
    refresh();
  };
  doc.addEventListener('nts:validated-atlas-selection', onValidatedSelection);
  cleanups.push(() => doc.removeEventListener('nts:validated-atlas-selection', onValidatedSelection));

  const onAnyControl = () => refresh();
  for (const el of [bandEl, thresholdEl, catFs, sensorDisplayEl, subjectEl, templateLayersEl]) {
    if (el) {
      el.addEventListener('change', onAnyControl);
      el.addEventListener('input', onAnyControl);
      cleanups.push(() => {
        el.removeEventListener('change', onAnyControl);
        el.removeEventListener('input', onAnyControl);
      });
    }
  }
  const onViewClick = () => refresh();
  for (const btn of root.querySelectorAll('button[data-view], button[data-research-view]')) {
    btn.addEventListener('click', onViewClick);
    cleanups.push(() => btn.removeEventListener('click', onViewClick));
  }
  root.addEventListener('nts:workspace-template-layers', onViewClick);
  root.addEventListener('nts:workspace-mapper-node', onViewClick);
  doc.addEventListener('nts:research-return-to-view', onViewClick);
  cleanups.push(() => {
    root.removeEventListener('nts:workspace-template-layers', onViewClick);
    root.removeEventListener('nts:workspace-mapper-node', onViewClick);
    doc.removeEventListener('nts:research-return-to-view', onViewClick);
  });

  if (win?.addEventListener) {
    win.addEventListener('resize', onViewClick);
    cleanups.push(() => win.removeEventListener('resize', onViewClick));
  }
  const viewportBarEl = root.querySelector('.viewport-bar');
  const onToolbarClick = (ev) => {
    const rawTarget = ev?.target;
    const btn = rawTarget?.closest
      ? rawTarget.closest('button')
      : (rawTarget?.tagName === 'BUTTON' ? rawTarget : null);
    if (btn && btn.textContent?.toLowerCase().includes('reduce motion')) {
      explicitReducedMotion = null;
      hostReducedOverride = btn.getAttribute('aria-pressed') === 'true';
    }
    refresh();
  };
  if (viewportBarEl) {
    viewportBarEl.addEventListener('click', onToolbarClick);
    cleanups.push(() => viewportBarEl.removeEventListener('click', onToolbarClick));
  }
  if (win?.matchMedia) {
    try {
      const mmMotion = win.matchMedia('(prefers-reduced-motion: reduce)');
      const mmContrast = win.matchMedia('(prefers-contrast: more)');
      mmMotion?.addEventListener?.('change', onViewClick);
      mmContrast?.addEventListener?.('change', onViewClick);
      cleanups.push(() => {
        mmMotion?.removeEventListener?.('change', onViewClick);
        mmContrast?.removeEventListener?.('change', onViewClick);
      });
    } catch { /* ignore media query registration errors in mock envs */ }
  }
  if (typeof MutationObserver === 'function') {
    const categoryDivEl = root.querySelector('#category-controls');
    const obs = new MutationObserver(() => refresh());
    obs.observe(root, { attributes: true, attributeFilter: ['class'] });
    for (const target of [
      measurementsEl,
      selectionEl,
      statusEl,
      sciInspectorEl,
      categoryDivEl,
      anatomyContextStatusEl,
      anatomyRegStateEl,
      templateLayersEl,
      root.querySelector('.rail'),
      viewportBarEl,
    ]) {
      if (target) {
        obs.observe(target, {
          childList: true,
          characterData: true,
          subtree: true,
          attributes: true,
          attributeFilter: ['aria-pressed', 'hidden'],
        });
      }
    }
    cleanups.push(() => obs.disconnect());
  }

  function setCollapsed(sectionId, collapsed) {
    if (disposed || !collapseState.has(sectionId)) return false;
    collapseState.set(sectionId, Boolean(collapsed));
    refresh();
    return true;
  }

  function setReducedMotion(reduced) {
    if (disposed) return false;
    explicitReducedMotion = Boolean(reduced);
    refresh();
    return true;
  }

  function setInspectorWidth(px) {
    if (disposed || typeof px !== 'number' || !Number.isFinite(px)) return false;
    customInspectorWidth = clampInspectorWidth(px, win?.innerWidth ?? 1440);
    refresh();
    return true;
  }

  function getState() {
    return Object.freeze({
      view: currentSpec?.view || readActiveView(root),
      spaceKind: currentSpec?.spaceKind || 'reference_anatomy',
      activeLayers: currentSpec?.activeLayers ? Object.freeze({ ...currentSpec.activeLayers }) : Object.freeze({}),
      viewportTier: root.dataset.wpViewportTier || 'desktop',
      inspectorWidthPx: syncInspectorWidth(),
      reducedMotion: root.dataset.wpReducedMotion === 'true',
      highContrast: root.dataset.wpHighContrast === 'true',
      unitLabel: currentSpec?.unitLabel || '',
      isSchematic: currentSpec?.isSchematic === true,
      isNonSpatial: currentSpec?.isNonSpatial === true,
      collapsedSections: Object.fromEntries(collapseState.entries()),
      valueCounts: currentSpec?.valueCounts || null,
      governance: GOVERNANCE_POSTURE,
    });
  }

  function destroy() {
    if (disposed) return;
    disposed = true;
    for (const stop of cleanups) stop();
    for (const h of fieldsetHandles) h.destroy();
    for (const h of sectionHandles) h.destroy();
    legendCard.remove();
    if (legendEl) {
      delete legendEl.dataset.wpEegLegend;
      delete legendEl.dataset.wpScaleMode;
    }
    if (measurementsEl) {
      for (const row of measurementsEl.querySelectorAll('.measure-row')) {
        delete row.dataset.valueState;
      }
    }
    if (selectionEl) delete selectionEl.dataset.hasSelection;
    if (statusEl) delete statusEl.dataset.statusTone;
    root.style?.removeProperty?.('--wp-inspector-width');
    delete root.dataset.wpViewportTier;
    delete root.dataset.wpReducedMotion;
    delete root.dataset.wpHighContrast;
    root.classList.remove('nts-workstation-polish');
    doc.body?.classList?.remove('nts-wp-body');
    mounts.delete(root);
  }

  refresh();
  const handle = Object.freeze({
    refresh,
    setCollapsed,
    setReducedMotion,
    setInspectorWidth,
    getState,
    destroy,
  });
  mounts.set(root, handle);
  return handle;
}
