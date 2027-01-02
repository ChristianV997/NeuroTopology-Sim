/* Accessible, resilient companion and workstation hook for PR #704 / #705 Unified 3D Atlas.
 * Standalone module: zero edits to unified_spatial.*, unified_research_panels.mjs,
 * holo_atlas.html, brain_anatomy.html, unified_connectome.*, sci_viz/*, backend, or CI.
 * Defers focus-return & shortcut-dialog to #705 when host integration is present.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 * All UI copy uses textContent only. Never claims physical headset or hardware screen-reader validation.
 */
(function (root) {
  'use strict';

  const ATLAS_NAMESPACE = 'nts-atlas';

  const ATLAS_VIEWS = Object.freeze([
    Object.freeze({
      id: 'anatomy',
      index: '01',
      label: 'Anatomy',
      frame: 'anatomy',
      description: 'Named reference structures (not a participant scan).',
    }),
    Object.freeze({
      id: 'eeg',
      index: '02',
      label: 'EEG field',
      frame: 'data',
      description: 'Scalp-zone band power projected onto fsaverage5 (not source localization).',
    }),
    Object.freeze({
      id: 'connectome',
      index: '03',
      label: 'Connectome',
      frame: 'graph',
      description: 'Declared Schaefer-100 centroids and correlations (atlas correspondence unverified; not causal tracts).',
    }),
    Object.freeze({
      id: 'topology',
      index: '04',
      label: 'Topology',
      frame: 'data',
      description: 'Derived winding rings and H1 birth-cell channel pairs (display glyphs only).',
    }),
    Object.freeze({
      id: 'mapper',
      index: '05',
      label: 'Mapper',
      frame: 'data',
      description: 'Non-spatial feature-space graph (no anatomical interpretation).',
    }),
  ]);

  const VIEW_IDS = Object.freeze(ATLAS_VIEWS.map((v) => v.id));

  const ANATOMY_CAMERA_PRESETS = Object.freeze([
    Object.freeze({ id: 'left', label: 'Left angle' }),
    Object.freeze({ id: 'front', label: 'Front angle' }),
    Object.freeze({ id: 'top', label: 'Top angle' }),
    Object.freeze({ id: 'back', label: 'Back angle' }),
  ]);

  const EEG_BANDS = Object.freeze([
    Object.freeze({ id: 'delta', label: 'Delta' }),
    Object.freeze({ id: 'theta', label: 'Theta' }),
    Object.freeze({ id: 'alpha', label: 'Alpha' }),
    Object.freeze({ id: 'beta', label: 'Beta' }),
    Object.freeze({ id: 'gamma_low', label: 'Low gamma' }),
  ]);
  const BAND_IDS = Object.freeze(EEG_BANDS.map((b) => b.id));

  const EEG_CONDITIONS = Object.freeze([
    Object.freeze({ id: 'awake', label: 'Awake' }),
    Object.freeze({ id: 'sedated', label: 'Sedated' }),
  ]);
  const CONDITION_IDS = Object.freeze(EEG_CONDITIONS.map((c) => c.id));

  const TOPOLOGY_LAYERS = Object.freeze([
    Object.freeze({ id: 'betti', label: 'Winding rings' }),
    Object.freeze({ id: 'h1', label: 'H1 birth pairs' }),
    Object.freeze({ id: 'phase', label: 'Phase arrows' }),
  ]);
  const LAYER_IDS = Object.freeze(TOPOLOGY_LAYERS.map((l) => l.id));

  const ATLAS_SHORTCUTS = Object.freeze([
    Object.freeze({ keys: '1 – 5', group: 'Views', description: 'Jump directly to Anatomy, EEG field, Connectome, Topology, or Mapper' }),
    Object.freeze({ keys: '[ / ]', group: 'Views', description: 'Select previous or next atlas view' }),
    Object.freeze({ keys: 'R / Home', group: 'Viewport', description: 'Reset active atlas camera view (disabled in inputs and iframes)' }),
    Object.freeze({ keys: 'L', group: 'Accessibility', description: 'Focus the active accessible structure or parcel listbox' }),
    Object.freeze({ keys: 'V', group: 'Immersive', description: 'Check or trigger WebXR affordance (if available)' }),
    Object.freeze({ keys: '?', group: 'Help', description: 'Open or close atlas keyboard shortcuts dialog' }),
    Object.freeze({ keys: 'Escape', group: 'Help', description: 'Close open dialog and restore focus' }),
  ]);

  const GOVERNANCE_POSTURE = Object.freeze({
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
    visualization_scope: 'synthetic_conceptual_only',
    physical_headset_validated: false,
    screen_reader_hardware_validated: false,
  });

  const VALID_LOAD_STATES = new Set(['loading', 'ready', 'unavailable', 'error', 'context_lost']);

  function getGovernancePosture() {
    return Object.assign({}, GOVERNANCE_POSTURE);
  }

  function makeEl(doc, tag, cls, text) {
    const el = doc.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = String(text);
    return el;
  }

  function safeQuery(rootEl, selector) {
    if (!rootEl || typeof rootEl.querySelector !== 'function') return null;
    try {
      return rootEl.querySelector(selector);
    } catch (_) {
      return null;
    }
  }

  function safeQueryAll(rootEl, selector) {
    if (!rootEl || typeof rootEl.querySelectorAll !== 'function') return [];
    try {
      return Array.from(rootEl.querySelectorAll(selector));
    } catch (_) {
      return [];
    }
  }

  function expectedFrameForView(viewId) {
    if (viewId === 'anatomy') return 'anatomy';
    if (viewId === 'connectome') return 'graph';
    return 'data';
  }

  function findViewMeta(viewId) {
    return ATLAS_VIEWS.find((v) => v.id === viewId) || null;
  }

  function normalizeParts(rawParts) {
    if (!Array.isArray(rawParts)) return [];
    const seen = new Set();
    const out = [];
    for (const p of rawParts) {
      if (!p || typeof p.id !== 'string' || typeof p.label !== 'string') continue;
      if (seen.has(p.id)) continue;
      seen.add(p.id);
      out.push({
        id: p.id,
        label: p.label,
        category: typeof p.category === 'string' ? p.category : 'uncategorized',
        side: typeof p.side === 'string' ? p.side : 'unspecified',
      });
    }
    return out;
  }

  function normalizeParcels(rawParcels) {
    if (!Array.isArray(rawParcels)) return [];
    const seenIds = new Set();
    const out = [];
    for (let i = 0; i < rawParcels.length; i += 1) {
      const item = rawParcels[i];
      if (typeof item === 'string' && item.trim()) {
        const label = item.trim();
        if (seenIds.has(label)) continue;
        seenIds.add(label);
        out.push({ id: label, label, index: i });
      } else if (item && typeof item.label === 'string' && item.label.trim()) {
        const label = item.label.trim();
        const index = Number.isInteger(item.index) && item.index >= 0 ? item.index : i;
        const id = typeof item.id === 'string' && item.id.trim() ? item.id.trim() : label;
        if (seenIds.has(id)) continue;
        seenIds.add(id);
        out.push({ id, label, index });
      }
    }
    return out;
  }

  function buildFilterableListbox(doc, { id, ariaLabel, emptyText, onSelect }) {
    const wrapper = makeEl(doc, 'div', 'nts-atlas-listbox-wrap');
    const listbox = makeEl(doc, 'div', 'nts-a11y-listbox nts-atlas-listbox');
    listbox.id = id;
    listbox.tabIndex = 0;
    listbox.setAttribute('role', 'listbox');
    listbox.setAttribute('aria-label', ariaLabel);

    const emptyNote = makeEl(doc, 'p', 'nts-a11y-note nts-atlas-empty', emptyText);
    wrapper.append(listbox, emptyNote);

    let items = [];
    let selectedId = null;
    let optionEls = new Map();
    let destroyed = false;

    function syncSelectedUI() {
      for (const item of items) {
        const el = optionEls.get(item.id);
        if (!el) continue;
        const active = item.id === selectedId;
        el.setAttribute('aria-selected', active ? 'true' : 'false');
        if (active) listbox.setAttribute('aria-activedescendant', el.id);
      }
      if (!selectedId && typeof listbox.removeAttribute === 'function') {
        listbox.removeAttribute('aria-activedescendant');
      }
    }

    function choose(nextId, emit = true) {
      if (destroyed) return false;
      const item = items.find((entry) => entry.id === nextId || entry.label === nextId || String(entry.index) === String(nextId));
      if (!item) return false;
      selectedId = item.id;
      syncSelectedUI();
      if (emit && typeof onSelect === 'function') {
        onSelect(item);
      }
      return true;
    }

    function render(nextItems) {
      items = nextItems.slice();
      optionEls = new Map();
      if (typeof listbox.replaceChildren === 'function') {
        listbox.replaceChildren();
      } else if (Array.isArray(listbox.children)) {
        listbox.children.length = 0;
      }

      if (!items.length) {
        emptyNote.hidden = false;
        selectedId = null;
        if (typeof listbox.removeAttribute === 'function') {
          listbox.removeAttribute('aria-activedescendant');
        }
        return;
      }

      emptyNote.hidden = true;
      for (let i = 0; i < items.length; i += 1) {
        const item = items[i];
        const opt = makeEl(doc, 'div', 'nts-a11y-option nts-atlas-option');
        opt.id = id + '-opt-' + i;
        opt.setAttribute('role', 'option');
        opt.setAttribute('data-option-id', item.id);
        opt.append(makeEl(doc, 'span', 'nts-a11y-option-title', item.label));
        if (item.meta) {
          opt.append(makeEl(doc, 'span', 'nts-a11y-option-desc', item.meta));
        }
        opt.addEventListener('click', () => choose(item.id, true));
        optionEls.set(item.id, opt);
        listbox.append(opt);
      }

      if (selectedId && !items.some((entry) => entry.id === selectedId)) {
        selectedId = null;
      }
      syncSelectedUI();
    }

    function handleKeydown(event) {
      if (destroyed || !event || !items.length) return;
      const curIndex = items.findIndex((entry) => entry.id === selectedId);
      let handled = true;
      if (event.key === 'ArrowDown' || event.key === 'ArrowRight') {
        choose(items[curIndex < 0 ? 0 : (curIndex + 1) % items.length].id, true);
      } else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') {
        choose(items[curIndex < 0 ? items.length - 1 : (curIndex - 1 + items.length) % items.length].id, true);
      } else if (event.key === 'Home') {
        choose(items[0].id, true);
      } else if (event.key === 'End') {
        choose(items[items.length - 1].id, true);
      } else if (event.key === 'Enter' || event.key === ' ') {
        choose(items[curIndex < 0 ? 0 : curIndex].id, true);
      } else {
        handled = false;
      }
      if (handled && typeof event.preventDefault === 'function') {
        event.preventDefault();
      }
    }

    listbox.addEventListener('keydown', handleKeydown);
    render([]);

    return {
      wrapper,
      listbox,
      render,
      select(nextId, emit = false) {
        return choose(nextId, emit);
      },
      clearSelection() {
        selectedId = null;
        syncSelectedUI();
      },
      getSelectedId() {
        return selectedId;
      },
      getCount() {
        return items.length;
      },
      setEmptyText(text) {
        emptyNote.textContent = String(text);
      },
      focus() {
        if (destroyed || typeof listbox.focus !== 'function') return false;
        listbox.focus();
        return true;
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        if (typeof listbox.removeEventListener === 'function') {
          listbox.removeEventListener('keydown', handleKeydown);
        }
      },
    };
  }

  function attach(atlasRoot, options = {}) {
    if (!atlasRoot) throw new TypeError('atlasRoot is required');
    const doc = options.doc || atlasRoot.ownerDocument || (typeof document !== 'undefined' ? document : null);
    const win = options.win || (doc && doc.defaultView) || (typeof window !== 'undefined' ? window : null);
    const nav = options.navigatorObj || (typeof navigator !== 'undefined' ? navigator : null);
    if (!doc) throw new TypeError('document context is required');

    const prefsMod = options.prefsModule || root.NTSSpatialA11yPrefs;
    const srMod = options.srModule || root.NTSSpatialSRBridge;
    const kbMod = options.keyboardModule || root.NTSSpatialKeyboardNav;
    const xrMod = options.xrModule || root.NTSSpatialXRResilience;
    const perfMod = options.perfModule || root.NTSSpatialPerfTelemetry || null;

    if (!prefsMod || !srMod || !kbMod || !xrMod) {
      throw new Error('Standalone spatial a11y modules must be loaded before NTSSpatialAtlasAdapter');
    }

    const els = Object.assign({
      viewButtons: safeQueryAll(atlasRoot, '[data-view]'),
      anatomyFrame: safeQuery(atlasRoot, '#anatomy-frame'),
      dataFrame: safeQuery(atlasRoot, '#data-frame'),
      resetBtn: safeQuery(atlasRoot, '#reset-view'),
      partSearch: safeQuery(atlasRoot, '#part-search'),
      partSelect: safeQuery(atlasRoot, '#part-select'),
      parcelSelect: safeQuery(atlasRoot, '#parcel'),
      sideSelect: safeQuery(atlasRoot, '#side'),
      opacityInput: safeQuery(atlasRoot, '#opacity'),
      subjectSelect: safeQuery(atlasRoot, '#subject'),
      conditionSelect: safeQuery(atlasRoot, '#condition'),
      bandSelect: safeQuery(atlasRoot, '#band'),
      thresholdInput: safeQuery(atlasRoot, '#threshold'),
      researchPanel: safeQuery(atlasRoot, '#research-panel'),
      researchButtons: safeQueryAll(atlasRoot, '[data-research-view]'),
      selectionEl: safeQuery(atlasRoot, '#selection'),
      statusEl: safeQuery(atlasRoot, '#status'),
      eegBetti: safeQuery(atlasRoot, '#eeg-betti'),
      eegH1: safeQuery(atlasRoot, '#eeg-h1'),
      eegPhase: safeQuery(atlasRoot, '#eeg-phase'),
      topoBetti: safeQuery(atlasRoot, '#betti'),
      topoH1: safeQuery(atlasRoot, '#h1'),
      topoPhase: safeQuery(atlasRoot, '#phase'),
    }, options.elements || {});

    // Auto-detect Codex PR #705 integration to avoid duplicating focus-return & shortcut-dialog.
    const detectedHostResearch = Boolean(
      safeQuery(atlasRoot, '[data-research-view]') ||
      safeQuery(atlasRoot, '#research-panel') ||
      safeQuery(doc, '.nts-a11y-dialog-backdrop')
    );
    const workstationMode = options.workstationMode === true || detectedHostResearch;
    const useHostShortcutDialog = options.useHostShortcutDialog !== undefined
      ? Boolean(options.useHostShortcutDialog)
      : workstationMode;
    const useHostFocusReturn = options.useHostFocusReturn !== undefined
      ? Boolean(options.useHostFocusReturn)
      : workstationMode;
    const useHostMotionControl = options.useHostMotionControl !== undefined
      ? Boolean(options.useHostMotionControl)
      : Boolean(workstationMode && safeQuery(atlasRoot, '.atlas-access-tools'));
    const useHostViewKeyboard = options.useHostViewKeyboard !== undefined
      ? Boolean(options.useHostViewKeyboard)
      : workstationMode;

    const rawOrigin = options.expectedOrigin !== undefined
      ? options.expectedOrigin
      : (win && win.location && typeof win.location.origin === 'string' ? win.location.origin : undefined);
    const expectedOrigin = rawOrigin === 'null' ? undefined : rawOrigin;

    const onViewChange = typeof options.onViewChange === 'function' ? options.onViewChange : () => {};
    const onSelectStructure = typeof options.onSelectStructure === 'function' ? options.onSelectStructure : () => {};
    const onSelectParcel = typeof options.onSelectParcel === 'function' ? options.onSelectParcel : () => {};
    const onBandChange = typeof options.onBandChange === 'function' ? options.onBandChange : () => {};
    const onConditionChange = typeof options.onConditionChange === 'function' ? options.onConditionChange : () => {};
    const onLayerChange = typeof options.onLayerChange === 'function' ? options.onLayerChange : () => {};
    const onResetView = typeof options.onResetView === 'function' ? options.onResetView : null;
    const onCameraCommand = typeof options.onCameraCommand === 'function' ? options.onCameraCommand : null;
    const onLoadStateChange = typeof options.onLoadStateChange === 'function' ? options.onLoadStateChange : () => {};

    let activeView = VIEW_IDS.includes(options.initialView) ? options.initialView : 'anatomy';
    let activeSubject = typeof options.initialSubject === 'string' ? options.initialSubject : '';
    let activeBand = BAND_IDS.includes(options.initialBand) ? options.initialBand : 'alpha';
    let activeCondition = CONDITION_IDS.includes(options.initialCondition) ? options.initialCondition : 'awake';
    let layerState = {
      betti: Boolean(options.initialLayers && options.initialLayers.betti),
      h1: Boolean(options.initialLayers && options.initialLayers.h1),
      phase: Boolean(options.initialLayers && options.initialLayers.phase),
    };
    let eegOverlayState = { betti: false, h1: false, phase: false };

    let allParts = normalizeParts(options.parts);
    let allParcels = normalizeParcels(options.parcels);
    let availableViews = Array.isArray(options.availableViews) ? options.availableViews.slice() : null;
    const bandAvailability = new Map();
    const bandKey = (bandId, cond = activeCondition) => cond + ':' + bandId;
    const getBandAvail = (bandId, cond = activeCondition) => {
      const k = bandKey(bandId, cond);
      return bandAvailability.has(k) ? bandAvailability.get(k) : null;
    };

    let anatomyReady = allParts.length > 0;
    let loadState = anatomyReady && activeView === 'anatomy' ? 'ready' : 'loading';
    let statusMessage = loadState === 'ready'
      ? allParts.length + ' named reference structures ready.'
      : 'Loading ' + (findViewMeta(activeView)?.label || activeView) + ' view…';
    let lastErrorReason = null;

    let viewGeneration = 0;
    let controlGeneration = 0;
    let expectedRequestId = null;
    let highestSeenRequestId = 0;
    let suppressHostClick = false;
    let suppressHostChange = false;
    let destroyed = false;
    const cleanups = [];
    const frameCanvasBindings = new Map();

    const listenEl = (el, eventName, handler) => {
      if (!el || typeof el.addEventListener !== 'function') return;
      el.addEventListener(eventName, handler);
      cleanups.push(() => {
        if (typeof el.removeEventListener === 'function') el.removeEventListener(eventName, handler);
      });
    };

    // Build non-destructive scoped companion / workstation section.
    const layerRoot = makeEl(doc, 'section', 'nts-a11y-layer nts-atlas-a11y');
    if (workstationMode && typeof layerRoot.setAttribute === 'function') {
      layerRoot.setAttribute('data-workstation-hook', 'true');
    }
    layerRoot.setAttribute('aria-label', 'Unified atlas accessibility and resilience controls');
    layerRoot.setAttribute('data-atlas-view', activeView);

    const toolbar = makeEl(doc, 'div', 'nts-a11y-toolbar nts-atlas-toolbar');
    toolbar.setAttribute('role', 'region');
    toolbar.setAttribute('aria-label', 'Atlas accessibility preferences and quick actions');

    const controlsPanelId = 'nts-atlas-a11y-controls-panel';
    const skipLink = makeEl(doc, 'a', 'nts-sr-only nts-skip-link', 'Skip atlas viewport to accessible controls');
    skipLink.href = '#' + controlsPanelId;
    toolbar.append(skipLink);

    let btnShortcuts = null;
    if (!useHostShortcutDialog) {
      btnShortcuts = makeEl(doc, 'button', 'nts-a11y-btn', 'Shortcuts (?)');
      btnShortcuts.type = 'button';
      toolbar.append(btnShortcuts);
    }

    let btnReset = null;
    if (!(workstationMode && els.resetBtn)) {
      btnReset = makeEl(doc, 'button', 'nts-a11y-btn', 'Reset view');
      btnReset.type = 'button';
      toolbar.append(btnReset);
    }

    let btnReduced = null;
    if (!useHostMotionControl) {
      btnReduced = makeEl(doc, 'button', 'nts-a11y-btn', 'Reduced motion');
      btnReduced.type = 'button';
      toolbar.append(btnReduced);
    }

    const btnContrast = makeEl(doc, 'button', 'nts-a11y-btn', 'High contrast');
    btnContrast.type = 'button';

    const btnTouch = makeEl(doc, 'button', 'nts-a11y-btn', 'Touch targets');
    btnTouch.type = 'button';

    const xrStatusId = 'nts-atlas-a11y-xr-status';
    const xrStatus = makeEl(doc, 'p', 'nts-a11y-xr-status', 'WebXR capability not yet checked. Desktop controls remain active.');
    xrStatus.id = xrStatusId;
    xrStatus.setAttribute('role', 'status');
    xrStatus.setAttribute('aria-live', 'polite');

    const xrActionBtn = makeEl(doc, 'button', 'nts-a11y-btn nts-a11y-xr-btn', 'Enter VR');
    xrActionBtn.type = 'button';
    xrActionBtn.setAttribute('aria-describedby', xrStatusId);
    xrActionBtn.disabled = true;

    toolbar.append(btnContrast, btnTouch, xrActionBtn);

    const statusBar = makeEl(doc, 'p', 'nts-atlas-status', statusMessage);
    statusBar.setAttribute('role', 'status');
    statusBar.setAttribute('aria-live', 'polite');
    statusBar.setAttribute('data-load-state', loadState);

    const perfNote = makeEl(
      doc,
      'p',
      'nts-atlas-perf-note',
      'Hardware & telemetry: synthetic benchmark not yet sampled. Desktop/touch fallback active.'
    );

    const controlsPanel = makeEl(doc, 'div', 'nts-atlas-controls-panel');
    controlsPanel.id = controlsPanelId;

    // 1. Accessible view switcher (hidden when host #705 already provides [data-view] rail focus).
    const viewGroup = makeEl(doc, 'div', 'nts-atlas-view-group');
    viewGroup.setAttribute('role', 'group');
    viewGroup.setAttribute('aria-label', 'Accessible atlas view selector');
    const viewTabButtons = new Map();
    for (const v of ATLAS_VIEWS) {
      const b = makeEl(doc, 'button', 'nts-a11y-btn nts-atlas-view-btn', v.index + ' · ' + v.label);
      b.type = 'button';
      b.setAttribute('data-a11y-view', v.id);
      b.setAttribute('aria-pressed', v.id === activeView ? 'true' : 'false');
      listenEl(b, 'click', () => selectView(v.id, { source: 'a11y_view_button', triggerHostClick: true }));
      viewTabButtons.set(v.id, b);
      viewGroup.append(b);
    }

    // 2. Accessible camera & angle controls (keyboard/touch equivalent to 3D canvas orbit/zoom/angle).
    const cameraSection = makeEl(doc, 'div', 'nts-atlas-panel-section');
    cameraSection.setAttribute('aria-label', 'Accessible camera and orientation controls');
    cameraSection.append(makeEl(doc, 'h3', 'nts-a11y-heading', 'Accessible 3D camera controls'));
    const cameraRow = makeEl(doc, 'div', 'nts-atlas-cam-row');
    cameraRow.setAttribute('role', 'group');
    cameraRow.setAttribute('aria-label', 'Camera angle, orbit, and zoom controls');
    const presetButtons = [];
    for (const preset of ANATOMY_CAMERA_PRESETS) {
      const b = makeEl(doc, 'button', 'nts-a11y-btn nts-atlas-cam-btn', preset.label);
      b.type = 'button';
      b.setAttribute('data-a11y-camera-preset', preset.id);
      listenEl(b, 'click', () => sendCameraCommand({ type: 'view', view: preset.id }, preset.label));
      presetButtons.push(b);
      cameraRow.append(b);
    }
    const camSteps = [
      ['Reset camera', () => resetView()],
      ['Orbit left', () => {
        const s = prefs.getState().reducedMotion ? 0.08 : 0.18;
        sendCameraCommand({ type: 'orbit', yaw: -s, pitch: 0 }, 'Orbited left');
      }],
      ['Orbit right', () => {
        const s = prefs.getState().reducedMotion ? 0.08 : 0.18;
        sendCameraCommand({ type: 'orbit', yaw: s, pitch: 0 }, 'Orbited right');
      }],
      ['Orbit up', () => {
        const s = prefs.getState().reducedMotion ? 0.08 : 0.18;
        sendCameraCommand({ type: 'orbit', yaw: 0, pitch: -s }, 'Orbited up');
      }],
      ['Orbit down', () => {
        const s = prefs.getState().reducedMotion ? 0.08 : 0.18;
        sendCameraCommand({ type: 'orbit', yaw: 0, pitch: s }, 'Orbited down');
      }],
      ['Zoom in', () => {
        const f = prefs.getState().reducedMotion ? 1.08 : 1.2;
        sendCameraCommand({ type: 'zoom', factor: f }, 'Zoomed in');
      }],
      ['Zoom out', () => {
        const f = prefs.getState().reducedMotion ? 1.08 : 1.2;
        sendCameraCommand({ type: 'zoom', factor: 1 / f }, 'Zoomed out');
      }],
    ];
    for (const [label, handler] of camSteps) {
      const b = makeEl(doc, 'button', 'nts-a11y-btn nts-atlas-cam-btn', label);
      b.type = 'button';
      listenEl(b, 'click', handler);
      cameraRow.append(b);
    }
    cameraSection.append(cameraRow);

    // 3. Accessible anatomical structure picker.
    const anatomySection = makeEl(doc, 'div', 'nts-atlas-panel-section');
    anatomySection.setAttribute('data-panel-view', 'anatomy');
    anatomySection.append(
      makeEl(doc, 'h3', 'nts-a11y-heading', 'Accessible anatomical structures'),
      makeEl(doc, 'p', 'nts-a11y-note', 'Keyboard alternative to 3D anatomy picking. Reference model only, not a participant scan.')
    );
    const structureListbox = buildFilterableListbox(doc, {
      id: 'nts-atlas-structure-listbox',
      ariaLabel: 'Accessible anatomical structures',
      emptyText: 'No named structures loaded yet. Loading reference anatomy or filter returned no matches.',
      onSelect: (item) => {
        const part = allParts.find((p) => p.id === item.id) || { id: item.id, label: item.label, category: '', side: '' };
        updateSelectionDisplay(part.label + ' · ' + part.category + ' · ' + part.side + ' (reference model, not a participant scan).');
        if (els.partSelect && !suppressHostChange) {
          suppressHostChange = true;
          try {
            els.partSelect.value = part.id;
            if (typeof els.partSelect.dispatchEvent === 'function' && typeof Event === 'function') {
              els.partSelect.dispatchEvent(new Event('change'));
            }
          } finally {
            suppressHostChange = false;
          }
        }
        onSelectStructure(part.id, part);
        announcer.announce(
          'Structure ' + part.label + ' (' + part.category + ', ' + part.side + ') selected. Reference model, not a participant scan.',
          { priority: 'polite', category: 'selection' }
        );
      },
    });
    anatomySection.append(structureListbox.wrapper);

    // 4. Accessible connectome parcel picker (bridges click-only & #705 {label, index} selectParcel).
    const connectomeSection = makeEl(doc, 'div', 'nts-atlas-panel-section');
    connectomeSection.setAttribute('data-panel-view', 'connectome');
    const clearParcelBtn = makeEl(doc, 'button', 'nts-a11y-btn', 'Clear parcel selection');
    clearParcelBtn.type = 'button';
    listenEl(clearParcelBtn, 'click', () => clearParcelSelection({ syncHost: true }));
    connectomeSection.append(
      makeEl(doc, 'h3', 'nts-a11y-heading', 'Accessible connectome parcels'),
      makeEl(doc, 'p', 'nts-a11y-note', 'Keyboard alternative to connectome 3D picking. Declared atlas centroids and correlations; atlas correspondence unverified and not causal tracts.'),
      clearParcelBtn
    );
    const parcelListbox = buildFilterableListbox(doc, {
      id: 'nts-atlas-parcel-listbox',
      ariaLabel: 'Accessible connectome parcels',
      emptyText: 'Parcel list unavailable — keyboard parcel selection awaits exported Schaefer-100 labels.',
      onSelect: (item) => {
        updateSelectionDisplay(item.label + ' · Declared atlas correlation (atlas correspondence unverified; not causal tracts).');
        if (els.parcelSelect && !suppressHostChange) {
          suppressHostChange = true;
          try {
            els.parcelSelect.value = String(item.index);
            if (typeof els.parcelSelect.dispatchEvent === 'function' && typeof Event === 'function') {
              els.parcelSelect.dispatchEvent(new Event('change'));
            }
          } finally {
            suppressHostChange = false;
          }
        } else if (activeView === 'connectome') {
          postToActiveFrame({ type: 'selectParcel', index: item.index });
        }
        onSelectParcel(item.id, item);
        announcer.announce(
          'Parcel ' + item.label + ' selected. Declared correlation only; not an anatomical tract or causal pathway.',
          { priority: 'polite', category: 'selection' }
        );
      },
    });
    connectomeSection.append(parcelListbox.wrapper);

    // 5. Accessible EEG band and condition selectors + abstention banner.
    const eegSection = makeEl(doc, 'div', 'nts-atlas-panel-section');
    eegSection.setAttribute('data-panel-view', 'eeg');
    const condGroup = makeEl(doc, 'div', 'nts-atlas-btn-group');
    condGroup.setAttribute('role', 'group');
    condGroup.setAttribute('aria-label', 'Recorded condition');
    const conditionButtons = new Map();
    for (const c of EEG_CONDITIONS) {
      const b = makeEl(doc, 'button', 'nts-a11y-btn', c.label);
      b.type = 'button';
      b.setAttribute('data-a11y-condition', c.id);
      b.setAttribute('aria-pressed', c.id === activeCondition ? 'true' : 'false');
      listenEl(b, 'click', () => setCondition(c.id, { syncHost: true }));
      conditionButtons.set(c.id, b);
      condGroup.append(b);
    }

    const bandGroup = makeEl(doc, 'div', 'nts-atlas-btn-group');
    bandGroup.setAttribute('role', 'group');
    bandGroup.setAttribute('aria-label', 'Relative power band');
    const bandButtons = new Map();
    for (const bInfo of EEG_BANDS) {
      const b = makeEl(doc, 'button', 'nts-a11y-btn', bInfo.label);
      b.type = 'button';
      b.setAttribute('data-a11y-band', bInfo.id);
      b.setAttribute('aria-pressed', bInfo.id === activeBand ? 'true' : 'false');
      listenEl(b, 'click', () => setBand(bInfo.id, { syncHost: true }));
      bandButtons.set(bInfo.id, b);
      bandGroup.append(b);
    }
    const eegAbstainNote = makeEl(
      doc,
      'p',
      'nts-a11y-note nts-atlas-abstain',
      'Scalp-zone band power projected onto fsaverage5; not cortical source localization. Missing bands abstain with no cohort-average substitution.'
    );
    eegSection.append(
      makeEl(doc, 'h3', 'nts-a11y-heading', 'Accessible EEG band & condition selectors'),
      condGroup,
      bandGroup,
      eegAbstainNote
    );

    // 6. Accessible topology layer toggles.
    const layerSection = makeEl(doc, 'div', 'nts-atlas-panel-section');
    layerSection.setAttribute('data-panel-view', 'topology');
    const layerGroup = makeEl(doc, 'div', 'nts-atlas-btn-group');
    layerGroup.setAttribute('role', 'group');
    layerGroup.setAttribute('aria-label', 'Topology display layers');
    const layerButtons = new Map();
    for (const l of TOPOLOGY_LAYERS) {
      const b = makeEl(doc, 'button', 'nts-a11y-btn', l.label);
      b.type = 'button';
      b.setAttribute('data-a11y-layer', l.id);
      b.setAttribute('aria-pressed', layerState[l.id] ? 'true' : 'false');
      listenEl(b, 'click', () => setLayer(l.id, !getActiveLayerMap()[l.id], { syncHost: true }));
      layerButtons.set(l.id, b);
      layerGroup.append(b);
    }
    layerSection.append(
      makeEl(doc, 'h3', 'nts-a11y-heading', 'Accessible topology layer toggles'),
      layerGroup,
      makeEl(doc, 'p', 'nts-a11y-note', 'H1 lines mark birth-cell channel pairs, not full cycles. Winding rings are display glyphs, not reconstructed neural pathways.')
    );

    // 7. Mapper non-spatial note.
    const mapperSection = makeEl(doc, 'div', 'nts-atlas-panel-section');
    mapperSection.setAttribute('data-panel-view', 'mapper');
    mapperSection.append(
      makeEl(doc, 'h3', 'nts-a11y-heading', 'Mapper feature-space view'),
      makeEl(doc, 'p', 'nts-a11y-note', 'Force-directed feature-space layout with no anatomical coordinate interpretation.')
    );

    const selectionEcho = makeEl(doc, 'p', 'nts-atlas-selection', '');
    selectionEcho.setAttribute('aria-live', 'polite');

    controlsPanel.append(
      viewGroup,
      cameraSection,
      anatomySection,
      connectomeSection,
      eegSection,
      layerSection,
      mapperSection,
      selectionEcho
    );

    const governanceBadge = makeEl(
      doc,
      'p',
      'nts-a11y-boundary',
      GOVERNANCE_POSTURE.standing +
        ' · scientific_pass=false · asankhata_firewall_intact=true · ' +
        GOVERNANCE_POSTURE.numerical_mode +
        ' · Synthetic/reference visualization only; physical headset and hardware screen-reader testing unverified.'
    );

    const dialogHost = makeEl(doc, 'div', 'nts-a11y-dialog-host');
    const liveHost = makeEl(doc, 'div', 'nts-a11y-live-host');

    layerRoot.append(toolbar, statusBar, perfNote, xrStatus, controlsPanel, governanceBadge, dialogHost, liveHost);

    const mountTarget = options.mountTarget || atlasRoot;
    if (typeof mountTarget.append === 'function') {
      mountTarget.append(layerRoot);
    }

    const focusManager = prefsMod.createFocusManager({ doc });
    const announcer = srMod.createAnnouncer(liveHost, { doc });

    function syncSameOriginFrameContrast(enabled) {
      if (!expectedOrigin) return;
      for (const frameEl of [els.anatomyFrame, els.dataFrame]) {
        if (!frameEl || !frameEl.contentWindow) continue;
        try {
          const fWin = frameEl.contentWindow;
          if (!fWin.location || fWin.location.origin !== expectedOrigin) continue;
          const fDoc = fWin.document;
          if (!fDoc || !fDoc.documentElement) continue;
          fDoc.documentElement.setAttribute('data-a11y-high-contrast', enabled ? 'true' : 'false');
          const styleId = 'nts-atlas-a11y-contrast-style';
          const existing = typeof fDoc.getElementById === 'function' ? fDoc.getElementById(styleId) : null;
          if (enabled && !existing && fDoc.head && typeof fDoc.createElement === 'function') {
            const st = fDoc.createElement('style');
            st.id = styleId;
            st.textContent = 'html[data-a11y-high-contrast="true"],html[data-a11y-high-contrast="true"] body{background:#000!important;color:#fff!important}html[data-a11y-high-contrast="true"] button,html[data-a11y-high-contrast="true"] select{background:#0a0a0a!important;color:#fff!important;border-color:#ff0!important}';
            if (typeof fDoc.head.appendChild === 'function') fDoc.head.appendChild(st);
            else if (typeof fDoc.head.append === 'function') fDoc.head.append(st);
          } else if (!enabled && existing && typeof existing.remove === 'function') {
            existing.remove();
          }
        } catch (_) { /* ignore inaccessible iframe */ }
      }
    }

    const prefs = prefsMod.createPreferencesController(atlasRoot, {
      win,
      initial: options.initialPrefs,
      onChange: (snap) => {
        if (btnReduced) btnReduced.setAttribute('aria-pressed', snap.reducedMotion ? 'true' : 'false');
        btnContrast.setAttribute('aria-pressed', snap.highContrast ? 'true' : 'false');
        btnTouch.setAttribute('aria-pressed', snap.touchMode ? 'true' : 'false');
        layerRoot.setAttribute('data-a11y-reduced-motion', snap.reducedMotion ? 'true' : 'false');
        layerRoot.setAttribute('data-a11y-high-contrast', snap.highContrast ? 'true' : 'false');
        layerRoot.setAttribute('data-a11y-forced-colors', snap.forcedColors ? 'true' : 'false');
        layerRoot.setAttribute('data-a11y-touch-mode', snap.touchMode ? 'true' : 'false');
        syncSameOriginFrameContrast(Boolean(snap.highContrast));
      },
    });
    {
      const snap = prefs.getState();
      if (btnReduced) btnReduced.setAttribute('aria-pressed', snap.reducedMotion ? 'true' : 'false');
      btnContrast.setAttribute('aria-pressed', snap.highContrast ? 'true' : 'false');
      btnTouch.setAttribute('aria-pressed', snap.touchMode ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-reduced-motion', snap.reducedMotion ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-high-contrast', snap.highContrast ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-forced-colors', snap.forcedColors ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-touch-mode', snap.touchMode ? 'true' : 'false');
    }

    // Do not duplicate #705's integrated shortcut dialog when useHostShortcutDialog is true.
    const shortcutDialog = useHostShortcutDialog
      ? { open: () => false, close: () => false, toggle: () => false, isOpen: () => false, destroy() {} }
      : kbMod.createShortcutDialog(dialogHost, {
          doc,
          shortcuts: ATLAS_SHORTCUTS,
          focusManager,
          onAnnounce: (msg, opts) => announcer.announce(msg, opts),
        });

    const xr = xrMod.createXRController({
      xr: options.xr || (win && win.NTSSpatialXR) || null,
      win,
      navigatorObj: nav,
      getMode: () => activeView,
      onRestoreFocus: () => {
        if (!useHostFocusReturn) focusManager.restoreFocus(xrActionBtn);
      },
      onAnnounce: (msg, opts) => announcer.announce(msg, opts),
      onStateChange: (xrState) => {
        xrStatus.textContent = xrState.message;
        xrStatus.setAttribute('data-xr-status', xrState.status);
        // Strict allowlist: never enable XR controls without a fresh validated 'ready' or 'active' state.
        xrActionBtn.disabled = !(xrState.status === 'ready' || xrState.status === 'active');
        xrActionBtn.textContent = xrState.status === 'active'
          ? 'Exit VR'
          : (xrState.status === 'checking' || xrState.status === 'rechecking' ? 'Checking VR…' : 'Enter VR');
      },
    });

    let activeCanvasBinding = null;

    function detachCanvas() {
      if (!activeCanvasBinding) return;
      activeCanvasBinding.context.destroy();
      activeCanvasBinding.touch.destroy();
      activeCanvasBinding = null;
    }

    function attachCanvas(canvasEl) {
      if (destroyed) return null;
      detachCanvas();
      if (!canvasEl) return null;
      const context = xrMod.attachContextResilience(canvasEl, {
        onAnnounce: (msg, opts) => announcer.announce(msg, opts),
        onContextLost: (info) => {
          setLoadState(
            info.reason === 'webglcontextlost' ? 'context_lost' : 'unavailable',
            info.reason === 'webglcontextlost'
              ? 'WebGL context lost. Accessible structure and parcel lists remain usable while waiting for restoration.'
              : 'WebGL unavailable (' + info.reason + '). Accessible controls remain usable.',
            info.reason,
            false
          );
        },
        onContextRestored: () => {
          setLoadState('ready', 'WebGL context restored. Active view ready.', null, false);
        },
      });
      const touch = prefsMod.attachTouchControls(canvasEl, {
        win,
        doc,
        preservePageScroll: options.preservePageScroll !== undefined ? options.preservePageScroll : true,
        isReducedMotion: () => prefs.getState().reducedMotion,
        onZoom: (factor) => {
          if (typeof options.onTouchZoom === 'function') options.onTouchZoom(factor);
        },
        onPan: (dx, dy) => {
          if (typeof options.onTouchPan === 'function') options.onTouchPan(dx, dy);
        },
      });
      activeCanvasBinding = { canvasEl, context, touch };
      return activeCanvasBinding;
    }

    function detachFrameCanvasResilience(frameKey) {
      const prev = frameCanvasBindings.get(frameKey);
      if (prev) {
        prev.destroy();
        frameCanvasBindings.delete(frameKey);
      }
    }

    function attachFrameCanvasResilience(frameEl, frameKey = 'frame') {
      detachFrameCanvasResilience(frameKey);
      if (destroyed || !frameEl || !frameEl.contentWindow || !expectedOrigin) return false;
      try {
        const fWin = frameEl.contentWindow;
        if (!fWin.location || fWin.location.origin !== expectedOrigin) return false;
        const fDoc = fWin.document;
        const fCanvas = fDoc && typeof fDoc.querySelector === 'function' ? fDoc.querySelector('canvas') : null;
        if (!fCanvas) return false;
        const binding = xrMod.attachContextResilience(fCanvas, {
          onAnnounce: (msg, opts) => announcer.announce(msg, opts),
          onContextLost: (info) => {
            setLoadState(
              'context_lost',
              'WebGL context lost in ' + frameKey + ' viewport. Accessible structure and parcel lists remain usable.',
              info.reason,
              false
            );
          },
          onContextRestored: () => {
            setLoadState('ready', 'WebGL context restored in ' + frameKey + ' viewport. Re-syncing view.', null, false);
            requestDescribe(frameEl);
          },
        });
        frameCanvasBindings.set(frameKey, binding);
        return true;
      } catch (_) {
        return false;
      }
    }

    function postToActiveFrame(payload) {
      if (destroyed || !expectedOrigin || !payload || typeof payload !== 'object') return false;
      const frameEl = activeView === 'anatomy' ? els.anatomyFrame : els.dataFrame;
      if (!frameEl || frameEl.hidden === true || !frameEl.contentWindow || typeof frameEl.contentWindow.postMessage !== 'function') return false;
      try {
        const winLocOrigin = frameEl.contentWindow.location && frameEl.contentWindow.location.origin;
        if (winLocOrigin && winLocOrigin !== expectedOrigin) return false;
        frameEl.contentWindow.postMessage(Object.assign({ namespace: ATLAS_NAMESPACE }, payload), expectedOrigin);
        return true;
      } catch (_) {
        return false;
      }
    }

    function sendCameraCommand(payload, announceLabel) {
      if (destroyed) return false;
      if (onCameraCommand) {
        onCameraCommand(payload, activeView);
      } else {
        postToActiveFrame(payload);
      }
      if (announceLabel) {
        announcer.announce(announceLabel + ' (' + (findViewMeta(activeView)?.label || activeView) + ').', {
          priority: 'polite',
          category: 'orbit',
        });
      }
      return true;
    }

    function getActiveLayerMap() {
      return activeView === 'eeg' ? eegOverlayState : layerState;
    }

    function hostLayerCheckbox(layerId) {
      if (activeView === 'eeg') {
        return layerId === 'betti' ? els.eegBetti : (layerId === 'h1' ? els.eegH1 : els.eegPhase);
      }
      return layerId === 'betti' ? els.topoBetti : (layerId === 'h1' ? els.topoH1 : els.topoPhase);
    }

    function updateSelectionDisplay(text) {
      const msg = String(text == null ? '' : text);
      selectionEcho.textContent = msg;
      if (options.syncHostSelection !== false && els.selectionEl) {
        els.selectionEl.textContent = msg;
      }
    }

    function setLoadState(nextState, message, reason = null, announce = true) {
      if (destroyed) return;
      const safeState = VALID_LOAD_STATES.has(nextState) ? nextState : 'error';
      loadState = safeState;
      lastErrorReason = reason;
      statusMessage = String(message || '');
      statusBar.textContent = statusMessage;
      statusBar.setAttribute('data-load-state', safeState);
      if (options.syncHostStatus === true && els.statusEl) {
        els.statusEl.textContent = statusMessage;
      }
      if (announce && statusMessage) {
        const priority = (safeState === 'error' || safeState === 'context_lost' || safeState === 'unavailable')
          ? 'assertive'
          : 'polite';
        announcer.announce(statusMessage, { priority, category: 'status' });
      }
      onLoadStateChange({ state: safeState, message: statusMessage, reason, view: activeView, generation: viewGeneration });
    }

    function syncLayerButtons() {
      const map = getActiveLayerMap();
      for (const l of TOPOLOGY_LAYERS) {
        const btn = layerButtons.get(l.id);
        if (btn) btn.setAttribute('aria-pressed', map[l.id] ? 'true' : 'false');
      }
    }

    function syncBandButtons() {
      for (const bInfo of EEG_BANDS) {
        const btn = bandButtons.get(bInfo.id);
        if (!btn) continue;
        btn.setAttribute('aria-pressed', bInfo.id === activeBand ? 'true' : 'false');
        const avail = getBandAvail(bInfo.id);
        if (avail === false) btn.setAttribute('data-band-available', 'false');
        else if (avail === true) btn.setAttribute('data-band-available', 'true');
        else if (typeof btn.removeAttribute === 'function') btn.removeAttribute('data-band-available');
      }
      const curAvail = getBandAvail(activeBand);
      if (curAvail === false) {
        eegAbstainNote.textContent =
          'Unavailable: ' + activeBand + ' band data not exported for ' + activeCondition + '. No cohort average substituted.';
        eegAbstainNote.setAttribute('data-abstain', 'true');
      } else {
        eegAbstainNote.textContent =
          'Scalp-zone band power projected onto fsaverage5; not cortical source localization. Missing bands abstain with no cohort-average substitution.';
        if (typeof eegAbstainNote.removeAttribute === 'function') eegAbstainNote.removeAttribute('data-abstain');
      }
    }

    function syncConditionButtons() {
      for (const c of EEG_CONDITIONS) {
        const btn = conditionButtons.get(c.id);
        if (btn) btn.setAttribute('aria-pressed', c.id === activeCondition ? 'true' : 'false');
      }
    }

    function syncViewPanels() {
      layerRoot.setAttribute('data-atlas-view', activeView);
      viewGroup.hidden = Boolean(useHostViewKeyboard && (els.viewButtons || []).length > 0);
      for (const v of ATLAS_VIEWS) {
        const tabBtn = viewTabButtons.get(v.id);
        if (tabBtn) tabBtn.setAttribute('aria-pressed', v.id === activeView ? 'true' : 'false');
      }
      for (const pBtn of presetButtons) {
        pBtn.hidden = activeView !== 'anatomy';
      }
      anatomySection.hidden = activeView !== 'anatomy';
      connectomeSection.hidden = activeView !== 'connectome';
      eegSection.hidden = activeView !== 'eeg';
      layerSection.hidden = activeView !== 'topology' && activeView !== 'eeg';
      mapperSection.hidden = activeView !== 'mapper';
      syncLayerButtons();
      syncBandButtons();
      syncConditionButtons();
    }

    function renderFilteredParts() {
      const q = els.partSearch && typeof els.partSearch.value === 'string'
        ? els.partSearch.value.trim().toLowerCase()
        : '';
      const filtered = q
        ? allParts.filter((p) => (p.label + ' ' + p.category + ' ' + p.side).toLowerCase().includes(q))
        : allParts;
      structureListbox.setEmptyText(
        allParts.length
          ? 'No anatomical structures match "' + q + '".'
          : 'No named structures loaded yet. Loading reference anatomy.'
      );
      structureListbox.render(filtered.map((p) => ({
        id: p.id,
        label: p.label,
        meta: p.category + ' · ' + p.side,
      })));
    }

    function renderParcels() {
      parcelListbox.setEmptyText('Parcel list unavailable — keyboard parcel selection awaits exported Schaefer-100 labels.');
      parcelListbox.render(allParcels.map((p) => ({
        id: p.id,
        label: p.label,
        index: p.index,
        meta: 'Index ' + p.index + ' · Declared atlas correlation (correspondence unverified)',
      })));
    }

    function setParts(rawParts) {
      if (destroyed) return 0;
      allParts = normalizeParts(rawParts);
      anatomyReady = allParts.length > 0;
      renderFilteredParts();
      return allParts.length;
    }

    function setParcels(rawParcels) {
      if (destroyed) return 0;
      allParcels = normalizeParcels(rawParcels);
      renderParcels();
      return allParcels.length;
    }

    function clearParcelSelection({ syncHost = false } = {}) {
      if (destroyed) return;
      parcelListbox.clearSelection();
      updateSelectionDisplay('');
      if (syncHost) {
        if (els.parcelSelect && !suppressHostChange) {
          suppressHostChange = true;
          try {
            els.parcelSelect.value = '';
            if (typeof els.parcelSelect.dispatchEvent === 'function' && typeof Event === 'function') {
              els.parcelSelect.dispatchEvent(new Event('change'));
            }
          } finally {
            suppressHostChange = false;
          }
        } else if (activeView === 'connectome') {
          postToActiveFrame({ type: 'selectParcel', index: null });
        }
      }
    }

    function setBandAvailability(bandId, available, condition = activeCondition) {
      if (destroyed || !BAND_IDS.includes(bandId) || !CONDITION_IDS.includes(condition)) return false;
      bandAvailability.set(bandKey(bandId, condition), available === null ? null : Boolean(available));
      syncBandButtons();
      return true;
    }

    function selectView(nextView, { source = 'api', triggerHostClick = false } = {}) {
      if (destroyed || !VIEW_IDS.includes(nextView)) return null;
      const meta = findViewMeta(nextView);
      const changed = activeView !== nextView;
      activeView = nextView;
      const generation = ++viewGeneration;
      if (changed) updateSelectionDisplay('');
      syncViewPanels();

      if (triggerHostClick && Array.isArray(els.viewButtons)) {
        const hostBtn = els.viewButtons.find((b) => b && b.dataset && b.dataset.view === nextView);
        if (hostBtn && typeof hostBtn.click === 'function') {
          suppressHostClick = true;
          try {
            hostBtn.click();
          } finally {
            suppressHostClick = false;
          }
        }
      }

      if (nextView === 'anatomy' && anatomyReady) {
        setLoadState('ready', allParts.length + ' named reference structures ready.', null, false);
      } else if (Array.isArray(availableViews) && nextView !== 'anatomy' && !availableViews.includes(nextView)) {
        setLoadState('unavailable', 'Unavailable: no verified export for ' + meta.label + '.', 'export_unavailable', true);
      } else {
        setLoadState('loading', 'Loading ' + meta.label + ' view…', null, false);
      }

      announcer.announce(
        'Switched to ' + meta.index + ' ' + meta.label + '. ' + meta.description,
        { priority: 'polite', category: 'view' }
      );
      onViewChange({ view: activeView, generation, source });
      return { view: activeView, generation };
    }

    function setSubject(subjectId) {
      if (destroyed) return null;
      activeSubject = String(subjectId == null ? '' : subjectId);
      const generation = ++controlGeneration;
      if (els.subjectSelect && !suppressHostChange) {
        suppressHostChange = true;
        try {
          els.subjectSelect.value = activeSubject;
          if (typeof els.subjectSelect.dispatchEvent === 'function' && typeof Event === 'function') {
            els.subjectSelect.dispatchEvent(new Event('change'));
          }
        } finally {
          suppressHostChange = false;
        }
      }
      return { subject: activeSubject, generation };
    }

    function setCondition(condition, { syncHost = true } = {}) {
      if (destroyed || !CONDITION_IDS.includes(condition)) return null;
      activeCondition = condition;
      const generation = ++controlGeneration;
      syncConditionButtons();
      syncBandButtons();
      if (syncHost && els.conditionSelect && !suppressHostChange) {
        suppressHostChange = true;
        try {
          els.conditionSelect.value = condition;
          if (typeof els.conditionSelect.dispatchEvent === 'function' && typeof Event === 'function') {
            els.conditionSelect.dispatchEvent(new Event('change'));
          }
        } finally {
          suppressHostChange = false;
        }
      }
      announcer.announce('Condition set to ' + condition + '.', { priority: 'polite', category: 'control' });
      onConditionChange({ condition, generation });
      return { condition, generation };
    }

    function setBand(band, { syncHost = true } = {}) {
      if (destroyed || !BAND_IDS.includes(band)) return null;
      activeBand = band;
      const generation = ++controlGeneration;
      syncBandButtons();
      if (syncHost && els.bandSelect && !suppressHostChange) {
        suppressHostChange = true;
        try {
          els.bandSelect.value = band;
          if (typeof els.bandSelect.dispatchEvent === 'function' && typeof Event === 'function') {
            els.bandSelect.dispatchEvent(new Event('change'));
          }
        } finally {
          suppressHostChange = false;
        }
      }
      const label = (EEG_BANDS.find((b) => b.id === band) || {}).label || band;
      const avail = getBandAvail(band);
      announcer.announce(
        avail === false
          ? 'Band ' + label + ' unavailable for ' + activeCondition + '. No cohort average substituted.'
          : 'Relative power band set to ' + label + '.',
        { priority: avail === false ? 'assertive' : 'polite', category: 'control' }
      );
      onBandChange({ band, generation, available: avail });
      return { band, generation };
    }

    function setLayer(layerId, enabled, { syncHost = true } = {}) {
      if (destroyed || !LAYER_IDS.includes(layerId)) return null;
      const on = Boolean(enabled);
      getActiveLayerMap()[layerId] = on;
      const generation = ++controlGeneration;
      syncLayerButtons();
      if (syncHost) {
        const box = hostLayerCheckbox(layerId);
        if (box && !suppressHostChange) {
          suppressHostChange = true;
          try {
            box.checked = on;
            if (typeof box.dispatchEvent === 'function' && typeof Event === 'function') {
              box.dispatchEvent(new Event('change'));
            }
          } finally {
            suppressHostChange = false;
          }
        }
      }
      const label = (TOPOLOGY_LAYERS.find((l) => l.id === layerId) || {}).label || layerId;
      const caveat = layerId === 'h1' ? ' H1 marks birth-cell channel pairs, not full cycles.' : '';
      announcer.announce(
        label + (on ? ' enabled.' : ' disabled.') + caveat,
        { priority: 'polite', category: 'control' }
      );
      onLayerChange({ layer: layerId, enabled: on, view: activeView, generation });
      return { layer: layerId, enabled: on, generation };
    }

    function resetView({ restoreFocusEl = null } = {}) {
      if (destroyed) return false;
      if (onResetView) {
        onResetView(activeView);
      } else if (els.resetBtn && typeof els.resetBtn.click === 'function') {
        suppressHostClick = true;
        try {
          els.resetBtn.click();
        } finally {
          suppressHostClick = false;
        }
      } else {
        postToActiveFrame({ type: 'reset' });
      }
      const meta = findViewMeta(activeView);
      announcer.announce('Reset camera for ' + (meta ? meta.label : activeView) + ' view.', {
        priority: 'polite',
        category: 'viewport',
      });
      if (!useHostFocusReturn && restoreFocusEl) {
        focusManager.restoreFocus(restoreFocusEl);
      }
      return true;
    }

    function focusActiveListbox() {
      if (activeView === 'anatomy') {
        structureListbox.focus();
        announcer.announce('Focused accessible anatomical structure list.', { priority: 'polite', category: 'navigation' });
        return 'anatomy';
      }
      if (activeView === 'connectome') {
        parcelListbox.focus();
        announcer.announce('Focused accessible connectome parcel list.', { priority: 'polite', category: 'navigation' });
        return 'connectome';
      }
      const targetBtn = activeView === 'eeg'
        ? bandButtons.get(activeBand)
        : (activeView === 'topology' ? layerButtons.get('betti') : viewTabButtons.get(activeView));
      if (targetBtn && typeof targetBtn.focus === 'function') targetBtn.focus();
      announcer.announce('Focused accessible controls for ' + activeView + ' view.', { priority: 'polite', category: 'navigation' });
      return activeView;
    }

    function reportAssetMissing(assetName, detail = '') {
      const name = String(assetName || 'model asset');
      const suffix = detail ? ' ' + String(detail) : '';
      setLoadState(
        'unavailable',
        'Required asset unavailable (' + name + ').' + suffix + ' Accessible controls remain usable.',
        'asset_missing',
        true
      );
    }

    function reportLoadFailure(message, meta = {}) {
      const text = String(message || 'Atlas dataset failed to load.');
      setLoadState('error', text + ' Accessible controls remain usable.', meta.reason || 'load_failed', true);
    }

    function reportWebGLUnavailable(reason = 'webgl_unavailable') {
      if (activeCanvasBinding && activeCanvasBinding.context) {
        activeCanvasBinding.context.reportUnavailable(reason);
      }
      setLoadState(
        'unavailable',
        'WebGL rendering unavailable (' + String(reason) + '). Use accessible structure, parcel, and selector controls.',
        'webgl_unavailable',
        true
      );
    }

    async function runSyntheticPerfProbe(probeOpts = {}) {
      if (destroyed) return null;
      if (!perfMod) {
        perfNote.textContent = 'Hardware & telemetry: telemetry module not loaded. Physical headset validation: false.';
        return null;
      }
      const iterations = Number.isInteger(probeOpts.iterations) && probeOpts.iterations > 0 ? probeOpts.iterations : 25;
      const interactionFn = typeof probeOpts.interactionFn === 'function'
        ? probeOpts.interactionFn
        : (i) => {
            if (allParts.length) {
              const term = i % 2 === 0 ? 'hippo' : 'thala';
              allParts.filter((p) => p.label.toLowerCase().includes(term));
            }
          };
      const caps = perfMod.probeHardwareCapabilities({ win, navigatorObj: nav, doc, webglOverride: probeOpts.webglOverride });
      const filterBench = perfMod.measureInteractionLatency('synthetic_part_filter', interactionFn, {
        iterations,
        now: probeOpts.now,
      });
      const renderBench = typeof probeOpts.frameStepFn === 'function' && typeof perfMod.measureRenderLoop === 'function'
        ? await perfMod.measureRenderLoop(probeOpts.frameStepFn, {
            win,
            frameCount: Number.isInteger(probeOpts.frameCount) ? probeOpts.frameCount : 15,
            raf: probeOpts.raf,
            cancelRaf: probeOpts.cancelRaf,
            now: probeOpts.now,
          })
        : null;
      const xrState = xr.getState();
      const swLabel = caps.webgl.softwareRendererLikely === true ? 'software-WebGL' : (caps.webgl.available ? caps.webgl.contextType : 'no-WebGL');
      perfNote.textContent =
        caps.summaryText +
        ' · Renderer=' + swLabel +
        ' · CPU p50=' + filterBench.p50Ms + 'ms p95=' + filterBench.p95Ms + 'ms' +
        (renderBench && renderBench.status === 'ok' ? ' · rAF p50=' + renderBench.p50Ms + 'ms' : '') +
        ' · XR=' + xrState.status + ' (physical headset untested).';
      return {
        capabilities: caps,
        interaction: filterBench,
        render: renderBench,
        xrState,
        distinctions: {
          softwareWebGLDetected: caps.webgl.softwareRendererLikely === true,
          cpuTimingScope: 'main_thread_js_and_dom_only',
          xrMode: xrState.physicalHeadsetValidated ? 'verified' : 'mocked_or_unverified_' + xrState.status,
          renderLoopMeasured: Boolean(renderBench && renderBench.status === 'ok'),
        },
      };
    }

    function runSyntheticPerfProbeSync(probeOpts = {}) {
      if (destroyed) return null;
      if (!perfMod) {
        perfNote.textContent = 'Hardware & telemetry: telemetry module not loaded. Physical headset validation: false.';
        return null;
      }
      const caps = perfMod.probeHardwareCapabilities({ win, navigatorObj: nav, doc, webglOverride: probeOpts.webglOverride });
      const iterations = Number.isInteger(probeOpts.iterations) && probeOpts.iterations > 0 ? probeOpts.iterations : 25;
      const interaction = perfMod.measureInteractionLatency('synthetic_part_filter', (i) => {
        if (allParts.length) {
          const term = i % 2 === 0 ? 'hippo' : 'thala';
          allParts.filter((p) => p.label.toLowerCase().includes(term));
        }
      }, { iterations, now: probeOpts.now });
      const xrState = xr.getState();
      perfNote.textContent =
        caps.summaryText +
        ' · CPU p50=' + interaction.p50Ms + 'ms p95=' + interaction.p95Ms + 'ms (' + iterations + ' synthetic runs)' +
        ' · XR=' + xrState.status + ' (untested hardware).';
      return { capabilities: caps, interaction, xrState };
    }

    function handleBridgeMessage(msg, meta = {}) {
      if (destroyed) return { accepted: false, reason: 'destroyed' };
      if (!expectedOrigin || meta.origin !== expectedOrigin) {
        if (meta.origin !== undefined || expectedOrigin === undefined) {
          return { accepted: false, reason: 'origin_mismatch' };
        }
      }
      if (!msg || typeof msg !== 'object' || msg.namespace !== ATLAS_NAMESPACE) {
        return { accepted: false, reason: 'bad_namespace' };
      }
      const msgGen = meta.generation !== undefined ? meta.generation : msg.generation;
      if (msgGen !== undefined && msgGen !== viewGeneration) {
        return { accepted: false, reason: 'stale_generation' };
      }
      const msgFrame = meta.sourceFrame || msg.frame;
      const expectedFrame = expectedFrameForView(activeView);
      if (msgFrame && msgFrame !== expectedFrame) {
        return { accepted: false, reason: 'inactive_frame' };
      }

      const msgReqId = msg.state && Number.isInteger(msg.state.requestId)
        ? msg.state.requestId
        : (Number.isInteger(msg.requestId) ? msg.requestId : null);
      if (msgReqId !== null && (msg.type === 'state' || msg.type === 'selection')) {
        if (expectedRequestId !== null && msgReqId !== expectedRequestId) {
          return { accepted: false, reason: 'stale_request_id' };
        }
        if (msgReqId < highestSeenRequestId) {
          return { accepted: false, reason: 'stale_request_id' };
        }
        highestSeenRequestId = msgReqId;
      }

      if (msg.type === 'ready') {
        if (expectedFrame === 'anatomy' && Array.isArray(msg.parts)) {
          const count = setParts(msg.parts);
          setLoadState('ready', count + ' named reference structures ready.', null, true);
          return { accepted: true, reason: 'anatomy_ready' };
        }
        if (Array.isArray(msg.parcels)) setParcels(msg.parcels);
        if (Array.isArray(msg.availableViews)) {
          availableViews = msg.availableViews.slice();
          if (activeView !== 'anatomy' && !availableViews.includes(activeView)) {
            setLoadState('unavailable', 'Unavailable: no verified export for ' + (findViewMeta(activeView)?.label || activeView) + '.', 'export_unavailable', true);
            return { accepted: true, reason: 'view_unavailable' };
          }
        }
        return { accepted: true, reason: 'ready' };
      }

      if (msg.type === 'selected' && activeView === 'anatomy') {
        const part = allParts.find((p) => p.id === msg.id) || null;
        if (part) {
          structureListbox.select(part.id, false);
          updateSelectionDisplay(part.label + ' · ' + part.category + ' · ' + part.side + ' (reference model, not a participant scan).');
          announcer.announce('Structure ' + part.label + ' selected.', { priority: 'polite', category: 'selection' });
        } else {
          structureListbox.clearSelection();
          updateSelectionDisplay('');
        }
        return { accepted: true, reason: 'selected' };
      }

      if (msg.type === 'selection' && activeView === 'connectome') {
        const label = typeof msg.label === 'string' ? msg.label : '';
        if (!label || msg.index === null) {
          clearParcelSelection({ syncHost: false });
          announcer.announce('Parcel selection cleared.', { priority: 'polite', category: 'selection' });
          return { accepted: true, reason: 'selection_cleared' };
        }
        parcelListbox.select(Number.isInteger(msg.index) ? String(msg.index) : label, false);
        updateSelectionDisplay(label + ' · Declared atlas correlation (atlas correspondence unverified; not causal tracts).');
        announcer.announce('Parcel ' + label + ' selected. Declared correlation only.', { priority: 'polite', category: 'selection' });
        return { accepted: true, reason: 'selection' };
      }

      if (msg.type === 'state') {
        const st = msg.state && typeof msg.state === 'object' ? msg.state : {};
        if (st.view && st.view !== activeView) {
          return { accepted: false, reason: 'view_mismatch' };
        }
        if (st.subject && activeSubject && st.subject !== activeSubject) {
          return { accepted: false, reason: 'subject_mismatch' };
        }
        if (activeView === 'eeg' && st.band && st.band !== activeBand) {
          return { accepted: false, reason: 'band_mismatch' };
        }
        if ((activeView === 'eeg' || activeView === 'topology') && st.condition && st.condition !== activeCondition) {
          return { accepted: false, reason: 'condition_mismatch' };
        }
        if (Array.isArray(msg.parcels)) setParcels(msg.parcels);
        if (msg.available === false) {
          if (activeView === 'eeg') setBandAvailability(activeBand, false);
          setLoadState(
            'unavailable',
            'Unavailable: selected ' + (activeView === 'eeg' ? activeBand + ' / ' + activeCondition : activeView) +
              ' data not exported. No cohort average substituted.',
            'data_unavailable',
            true
          );
          return { accepted: true, reason: 'state_unavailable' };
        }
        if (activeView === 'eeg') setBandAvailability(activeBand, true);
        const detail = typeof msg.detail === 'string' && msg.detail ? ' ' + msg.detail : '';
        setLoadState('ready', (findViewMeta(activeView)?.label || activeView) + ' view ready.' + detail, null, true);
        return { accepted: true, reason: 'state_ready' };
      }

      if (msg.type === 'error') {
        const text = String(msg.message || 'Dataset view unavailable.');
        if (/context\s+lost/i.test(text)) {
          setLoadState('context_lost', text + ' Accessible controls remain usable.', 'webglcontextlost', true);
          return { accepted: true, reason: 'context_lost' };
        }
        if (/webgl/i.test(text) && /unavailable|not supported|failed/i.test(text)) {
          reportWebGLUnavailable('iframe_webgl_unavailable');
          return { accepted: true, reason: 'webgl_unavailable' };
        }
        reportLoadFailure(text, { sourceFrame: msgFrame });
        return { accepted: true, reason: 'error' };
      }

      return { accepted: false, reason: 'unhandled_type' };
    }

    // Wire host #704 / #705 controls non-destructively.
    for (const btn of els.viewButtons || []) {
      listenEl(btn, 'click', () => {
        if (suppressHostClick || !btn.dataset || !btn.dataset.view) return;
        selectView(btn.dataset.view, { source: 'host_button', triggerHostClick: false });
      });
    }
    listenEl(els.partSearch, 'input', () => renderFilteredParts());
    listenEl(els.partSelect, 'change', () => {
      if (suppressHostChange || !els.partSelect) return;
      const val = els.partSelect.value;
      if (val) structureListbox.select(val, false);
      else structureListbox.clearSelection();
    });
    listenEl(els.parcelSelect, 'change', () => {
      if (suppressHostChange || !els.parcelSelect) return;
      const val = els.parcelSelect.value;
      if (val === '') clearParcelSelection({ syncHost: false });
      else parcelListbox.select(val, false);
    });
    listenEl(els.subjectSelect, 'change', () => {
      if (suppressHostChange || !els.subjectSelect) return;
      activeSubject = els.subjectSelect.value || '';
      controlGeneration += 1;
    });
    listenEl(els.conditionSelect, 'change', () => {
      if (suppressHostChange || !els.conditionSelect) return;
      const v = els.conditionSelect.value;
      if (CONDITION_IDS.includes(v)) {
        activeCondition = v;
        controlGeneration += 1;
        syncConditionButtons();
        syncBandButtons();
      }
    });
    listenEl(els.bandSelect, 'change', () => {
      if (suppressHostChange || !els.bandSelect) return;
      const v = els.bandSelect.value;
      if (BAND_IDS.includes(v)) {
        activeBand = v;
        controlGeneration += 1;
        syncBandButtons();
      }
    });
    for (const [id, el] of [['betti', els.topoBetti], ['h1', els.topoH1], ['phase', els.topoPhase]]) {
      listenEl(el, 'change', () => {
        if (suppressHostChange || !el) return;
        layerState[id] = Boolean(el.checked);
        controlGeneration += 1;
        if (activeView !== 'eeg') syncLayerButtons();
      });
    }
    listenEl(els.thresholdInput, 'input', () => {
      if (suppressHostChange || activeView !== 'connectome') return;
      clearParcelSelection({ syncHost: false });
    });
    if (els.researchPanel && typeof els.researchPanel === 'object') {
      const syncPanelVisibility = () => {
        if (!destroyed) controlsPanel.hidden = Boolean(els.researchPanel.hidden === false);
      };
      syncPanelVisibility();
      if (typeof MutationObserver === 'function' && typeof els.researchPanel.nodeType === 'number') {
        const panelObs = new MutationObserver(syncPanelVisibility);
        panelObs.observe(els.researchPanel, { attributes: true, attributeFilter: ['hidden'] });
        cleanups.push(() => panelObs.disconnect());
      }
      for (const rBtn of els.researchButtons || []) {
        listenEl(rBtn, 'click', () => { controlsPanel.hidden = true; });
      }
    }
    if (useHostMotionControl && doc.documentElement && typeof MutationObserver === 'function' && typeof doc.documentElement.nodeType === 'number') {
      const motionObs = new MutationObserver(() => {
        if (destroyed) return;
        const val = doc.documentElement.getAttribute('data-a11y-reduced-motion');
        if (val === 'true' || val === 'false') {
          const reduced = val === 'true';
          if (prefs.getState().reducedMotion !== reduced) {
            prefs.setOverride('reducedMotion', reduced);
          }
        }
      });
      motionObs.observe(doc.documentElement, { attributes: true, attributeFilter: ['data-a11y-reduced-motion'] });
      cleanups.push(() => motionObs.disconnect());
    }

    // Listen to validated same-origin postMessage events from #704 / #705 iframes.
    const onWindowMessage = (event) => {
      if (!event || !event.data || event.data.namespace !== ATLAS_NAMESPACE) return;
      const hasKnownFrames = Boolean((els.anatomyFrame && els.anatomyFrame.contentWindow) || (els.dataFrame && els.dataFrame.contentWindow));
      let sourceFrame = event.data.frame;
      if (hasKnownFrames) {
        if (els.anatomyFrame && els.anatomyFrame.contentWindow && event.source === els.anatomyFrame.contentWindow) {
          sourceFrame = 'anatomy';
        } else if (els.dataFrame && els.dataFrame.contentWindow && event.source === els.dataFrame.contentWindow) {
          // A WindowProxy persists when the iframe navigates. The unified host
          // binds each document to a navigation ID; do not let an old ready or
          // fatal message bypass its guard through this second listener.
          const src = els.dataFrame.getAttribute?.('src') || '';
          const navigation = /[?&]navigation=(\d+)(?:&|$)/.exec(src);
          if (navigation && event.data.navigationId !== Number(navigation[1])) return;
          sourceFrame = event.data.frame || (activeView === 'connectome' ? 'graph' : 'data');
        } else {
          return; // Reject messages whose source window does not match an owned iframe.
        }
      }
      handleBridgeMessage(event.data, { origin: event.origin, source: event.source, sourceFrame });
    };
    listenEl(win, 'message', onWindowMessage);

    function requestDescribe(frameEl) {
      if (destroyed || !frameEl || !frameEl.contentWindow || !expectedOrigin) return;
      if (typeof frameEl.contentWindow.postMessage !== 'function') return;
      try {
        frameEl.contentWindow.postMessage({ namespace: ATLAS_NAMESPACE, type: 'describe' }, expectedOrigin);
      } catch (_) { /* ignore cross-origin or detached frame */ }
    }
    listenEl(els.anatomyFrame, 'load', () => {
      attachFrameCanvasResilience(els.anatomyFrame, 'anatomy');
      syncSameOriginFrameContrast(Boolean(prefs.getState().highContrast));
      if (!anatomyReady) requestDescribe(els.anatomyFrame);
    });
    listenEl(els.dataFrame, 'load', () => {
      attachFrameCanvasResilience(els.dataFrame, 'dataset');
      syncSameOriginFrameContrast(Boolean(prefs.getState().highContrast));
      if (activeView !== 'anatomy') requestDescribe(els.dataFrame);
    });
    if (els.anatomyFrame && els.anatomyFrame.contentWindow) {
      attachFrameCanvasResilience(els.anatomyFrame, 'anatomy');
      requestDescribe(els.anatomyFrame);
    }
    if (activeView !== 'anatomy' && els.dataFrame && els.dataFrame.contentWindow) {
      attachFrameCanvasResilience(els.dataFrame, 'dataset');
      requestDescribe(els.dataFrame);
    }

    for (const [id, el] of [['betti', els.eegBetti], ['h1', els.eegH1], ['phase', els.eegPhase]]) {
      listenEl(el, 'change', () => {
        if (suppressHostChange || !el) return;
        eegOverlayState[id] = Boolean(el.checked);
        controlGeneration += 1;
        if (activeView === 'eeg') syncLayerButtons();
      });
    }
    // Wire toolbar controls.
    listenEl(skipLink, 'click', (event) => {
      if (event && typeof event.preventDefault === 'function') event.preventDefault();
      focusActiveListbox();
    });
    if (btnShortcuts) listenEl(btnShortcuts, 'click', () => shortcutDialog.toggle(btnShortcuts));
    if (btnReset) listenEl(btnReset, 'click', () => resetView({ restoreFocusEl: useHostFocusReturn ? null : btnReset }));
    if (btnReduced) {
      listenEl(btnReduced, 'click', () => {
        const next = !prefs.getState().reducedMotion;
        prefs.setOverride('reducedMotion', next);
        announcer.announce('Reduced motion ' + (next ? 'enabled.' : 'disabled.'), { priority: 'polite', category: 'pref' });
      });
    }
    listenEl(btnContrast, 'click', () => {
      const next = !prefs.getState().highContrast;
      prefs.setOverride('highContrast', next);
      announcer.announce('High contrast ' + (next ? 'enabled.' : 'disabled.'), { priority: 'polite', category: 'pref' });
    });
    listenEl(btnTouch, 'click', () => {
      const next = !prefs.getState().touchMode;
      prefs.setOverride('touchMode', next);
      announcer.announce('Large touch targets ' + (next ? 'enabled.' : 'disabled.'), { priority: 'polite', category: 'pref' });
    });
    listenEl(xrActionBtn, 'click', () => {
      const st = xr.getState();
      if (st.status === 'active') xr.exit();
      else {
        if (!useHostFocusReturn) focusManager.saveFocus(xrActionBtn);
        xr.enter({ userGesture: true });
      }
    });

    // Attach keyboard shortcuts only when host #705 isn't already owning view/dialog keys.
    const keyboard = useHostViewKeyboard
      ? { getShortcuts: () => ATLAS_SHORTCUTS, handleKeydown: () => false, destroy() {} }
      : kbMod.attachKeyboardNav(atlasRoot, {
          stages: ATLAS_VIEWS,
          customShortcuts: ATLAS_SHORTCUTS,
          getSelectedStage: () => activeView,
          selectStage: (viewId) => selectView(viewId, { source: 'keyboard_shortcut', triggerHostClick: true }),
          isReducedMotion: () => prefs.getState().reducedMotion,
          onAnnounce: (msg, opts) => announcer.announce(msg, opts),
          onToggleHelp: () => {
            if (!useHostShortcutDialog && btnShortcuts) shortcutDialog.toggle(btnShortcuts);
          },
          onFocusStageList: () => focusActiveListbox(),
          onRequestXR: () => {
            const st = xr.getState();
            if (st.status === 'ready') {
              if (!useHostFocusReturn) focusManager.saveFocus(xrActionBtn);
              xr.enter({ userGesture: true });
            } else if (st.status === 'active') {
              xr.exit();
            } else {
              if (typeof xrActionBtn.focus === 'function') xrActionBtn.focus();
              announcer.announce(st.message, { priority: 'polite', category: 'xr' });
            }
          },
          actions: {
            r: (_ev, { prevent }) => { prevent(); resetView(); return true; },
            Home: (_ev, { prevent }) => { prevent(); resetView(); return true; },
            Escape: (_ev, { prevent }) => {
              if (useHostShortcutDialog || !shortcutDialog.isOpen()) return false;
              prevent();
              shortcutDialog.close();
              return true;
            },
          },
        });

    if (options.canvasEl) attachCanvas(options.canvasEl);
    renderFilteredParts();
    renderParcels();
    syncViewPanels();

    if (options.autoProbeXR !== false) {
      xr.probeSupport().catch(() => {});
    }

    return {
      prefs,
      focusManager,
      announcer,
      keyboard,
      shortcutDialog,
      xr,
      structureListbox,
      parcelListbox,
      getGovernancePosture,
      inspectHostControls() {
        return {
          shortcutDialog: Boolean(safeQuery(doc, '.nts-a11y-dialog-backdrop')),
          motionControl: Boolean(safeQuery(atlasRoot, '.atlas-access-tools')),
          viewButtons: (els.viewButtons || []).length > 0,
          resetButton: Boolean(els.resetBtn),
          researchPanel: Boolean(els.researchPanel),
        };
      },
      getHostIntegrationMode() {
        return {
          workstationMode,
          useHostFocusReturn,
          useHostShortcutDialog,
          useHostMotionControl,
          useHostViewKeyboard,
          hostControlsPresent: this.inspectHostControls(),
        };
      },
      getState() {
        return {
          view: activeView,
          subject: activeSubject,
          band: activeBand,
          condition: activeCondition,
          layers: Object.assign({}, getActiveLayerMap()),
          loadState,
          statusMessage,
          lastErrorReason,
          viewGeneration,
          controlGeneration,
          partCount: allParts.length,
          parcelCount: allParcels.length,
        };
      },
      selectView,
      setSubject,
      setBand,
      setCondition,
      setLayer,
      setParts,
      setParcels,
      clearParcelSelection,
      setBandAvailability,
      sendCameraCommand,
      resetView,
      focusActiveListbox,
      handleBridgeMessage,
      attachFrameCanvasResilience,
      runSyntheticPerfProbe: runSyntheticPerfProbeSync,
      runSyntheticPerfBenchmark: runSyntheticPerfProbe,
      syncFromHost(snapshot = {}) {
        if (destroyed || !snapshot || typeof snapshot !== 'object') return;
        if (snapshot.view && VIEW_IDS.includes(snapshot.view) && snapshot.view !== activeView) {
          selectView(snapshot.view, { source: 'host_sync', triggerHostClick: false });
        }
        if (snapshot.requestId !== undefined) {
          expectedRequestId = Number.isInteger(snapshot.requestId) ? snapshot.requestId : null;
        }
        if (typeof snapshot.reducedMotion === 'boolean') {
          prefs.setOverride('reducedMotion', snapshot.reducedMotion);
        }
      },
      reportAssetMissing,
      reportLoadFailure,
      reportWebGLUnavailable,
      attachCanvas,
      destroy() {
        if (destroyed) return;
        destroyed = true;
        detachCanvas();
        for (const k of Array.from(frameCanvasBindings.keys())) {
          detachFrameCanvasResilience(k);
        }
        syncSameOriginFrameContrast(false);
        while (cleanups.length) {
          const fn = cleanups.pop();
          try { fn(); } catch (_) { /* ignore */ }
        }
        keyboard.destroy();
        shortcutDialog.destroy();
        xr.destroy();
        structureListbox.destroy();
        parcelListbox.destroy();
        announcer.destroy();
        prefs.destroy();
        if (typeof layerRoot.remove === 'function') layerRoot.remove();
      },
    };
  }

  // Minimal integration entrypoint for Codex PR #705 unified_research_panels.mjs / unified_spatial.mjs.
  function attachWorkstationHook(atlasRoot, options = {}) {
    return attach(
      atlasRoot,
      Object.assign(
        {
          workstationMode: true,
          useHostFocusReturn: true,
          useHostShortcutDialog: true,
          useHostMotionControl: true,
          useHostViewKeyboard: true,
          preservePageScroll: true,
        },
        options
      )
    );
  }

  root.NTSSpatialAtlasAdapter = Object.freeze({
    ATLAS_NAMESPACE,
    ATLAS_VIEWS,
    ANATOMY_CAMERA_PRESETS,
    EEG_BANDS,
    EEG_CONDITIONS,
    TOPOLOGY_LAYERS,
    ATLAS_SHORTCUTS,
    GOVERNANCE_POSTURE,
    getGovernancePosture,
    attach,
    attachWorkstationHook,
  });
})(typeof window !== 'undefined' ? window : globalThis);
