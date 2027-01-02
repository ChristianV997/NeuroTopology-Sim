import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const files = [
  'spatial_a11y_preferences.js',
  'spatial_sr_bridge.js',
  'spatial_keyboard_nav.js',
  'spatial_xr_resilience.js',
  'spatial_perf_telemetry.js',
  'spatial_atlas_adapter.js',
];

const sources = await Promise.all(
  files.map((name) => readFile(new URL(`../src/awareness_studio/web/static/${name}`, import.meta.url), 'utf8'))
);

function makeNode(tag, doc, attrsInit = {}) {
  const attrs = {};
  for (const [k, v] of Object.entries(attrsInit)) attrs[k] = String(v);
  const listeners = new Map();
  const children = [];
  const el = {
    ownerDocument: doc,
    tagName: tag.toUpperCase(),
    className: '',
    id: attrsInit.id || '',
    href: '',
    type: attrsInit.type || '',
    value: attrsInit.value ?? '',
    checked: Boolean(attrsInit.checked),
    hidden: false,
    disabled: false,
    isConnected: true,
    dataset: attrsInit.dataset ? Object.assign({}, attrsInit.dataset) : {},
    style: {},
    textContent: '',
    children,
    focused: 0,
    clicked: 0,
    setAttribute(k, v) {
      attrs[k] = String(v);
      if (k === 'id') this.id = String(v);
    },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null; },
    removeAttribute(k) { delete attrs[k]; },
    append(...els) {
      for (const child of els) {
        if (child) children.push(child);
      }
    },
    replaceChildren(...els) {
      children.length = 0;
      for (const child of els) {
        if (child) children.push(child);
      }
    },
    addEventListener(k, fn) {
      const list = listeners.get(k) || [];
      list.push(fn);
      listeners.set(k, list);
    },
    removeEventListener(k, fn) {
      const list = (listeners.get(k) || []).filter((item) => item !== fn);
      if (list.length) listeners.set(k, list);
      else listeners.delete(k);
    },
    dispatch(k, ev = {}) {
      for (const fn of (listeners.get(k) || []).slice()) fn(ev);
    },
    dispatchEvent(ev) {
      this.dispatch(ev.type, ev);
      return true;
    },
    click() {
      this.clicked += 1;
      this.dispatch('click', { type: 'click', preventDefault() {} });
    },
    focus() {
      this.focused += 1;
      doc.activeElement = this;
    },
    setPointerCapture() {},
    remove() { this.removed = true; },
    listenerCount() {
      let n = 0;
      for (const list of listeners.values()) n += list.length;
      return n;
    },
    querySelector(sel) {
      return this._queryMap?.[sel] || null;
    },
    querySelectorAll(sel) {
      return this._queryAllMap?.[sel] || [];
    },
    attrs,
  };
  return el;
}

function makeHarness(extraOpts = {}) {
  const winListeners = new Map();
  const win = {
    isSecureContext: true,
    location: { origin: 'http://127.0.0.1:8000' },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    addEventListener(k, fn) {
      const list = winListeners.get(k) || [];
      list.push(fn);
      winListeners.set(k, list);
    },
    removeEventListener(k, fn) {
      const list = (winListeners.get(k) || []).filter((item) => item !== fn);
      if (list.length) winListeners.set(k, list);
      else winListeners.delete(k);
    },
    dispatch(k, ev) {
      for (const fn of (winListeners.get(k) || []).slice()) fn(ev);
    },
    listenerCount() {
      let n = 0;
      for (const list of winListeners.values()) n += list.length;
      return n;
    },
  };
  const docListeners = new Map();
  const doc = {
    defaultView: win,
    activeElement: null,
    hidden: false,
    visibilityState: 'visible',
    createElement: (tag) => makeNode(tag, doc),
    addEventListener(k, fn) {
      const list = docListeners.get(k) || [];
      list.push(fn);
      docListeners.set(k, list);
    },
    removeEventListener(k, fn) {
      const list = (docListeners.get(k) || []).filter((item) => item !== fn);
      if (list.length) docListeners.set(k, list);
      else docListeners.delete(k);
    },
  };
  const window = Object.assign({}, win);
  const EventCtor = class { constructor(type) { this.type = type; } };
  for (const src of sources) vm.runInNewContext(src, { window, Event: EventCtor });

  const atlasRoot = makeNode('main', doc);
  const viewButtons = ['anatomy', 'eeg', 'connectome', 'topology', 'mapper'].map((v) =>
    makeNode('button', doc, { dataset: { view: v } })
  );
  const anatomyFrame = makeNode('iframe', doc, { id: 'anatomy-frame' });
  anatomyFrame.contentWindow = { name: 'anatomy-win' };
  const dataFrame = makeNode('iframe', doc, { id: 'data-frame' });
  dataFrame.contentWindow = { name: 'data-win' };
  const resetBtn = makeNode('button', doc, { id: 'reset-view' });
  const partSearch = makeNode('input', doc, { id: 'part-search', value: '' });
  const partSelect = makeNode('select', doc, { id: 'part-select' });
  const parcelSelect = makeNode('select', doc, { id: 'parcel' });
  const subjectSelect = makeNode('select', doc, { id: 'subject' });
  const conditionSelect = makeNode('select', doc, { id: 'condition', value: 'awake' });
  const bandSelect = makeNode('select', doc, { id: 'band', value: 'alpha' });
  const selectionEl = makeNode('div', doc, { id: 'selection' });
  const statusEl = makeNode('p', doc, { id: 'status' });
  const eegBetti = makeNode('input', doc, { id: 'eeg-betti' });
  const eegH1 = makeNode('input', doc, { id: 'eeg-h1' });
  const eegPhase = makeNode('input', doc, { id: 'eeg-phase' });
  const topoBetti = makeNode('input', doc, { id: 'betti' });
  const topoH1 = makeNode('input', doc, { id: 'h1' });
  const topoPhase = makeNode('input', doc, { id: 'phase' });
  const thresholdInput = makeNode('input', doc, { id: 'threshold', value: '0.3' });

  atlasRoot._queryMap = {
    '#anatomy-frame': anatomyFrame,
    '#data-frame': dataFrame,
    '#reset-view': resetBtn,
    '#part-search': partSearch,
    '#part-select': partSelect,
    '#parcel': parcelSelect,
    '#subject': subjectSelect,
    '#condition': conditionSelect,
    '#band': bandSelect,
    '#threshold': thresholdInput,
    '#selection': selectionEl,
    '#status': statusEl,
    '#eeg-betti': eegBetti,
    '#eeg-h1': eegH1,
    '#eeg-phase': eegPhase,
    '#betti': topoBetti,
    '#h1': topoH1,
    '#phase': topoPhase,
  };
  atlasRoot._queryAllMap = { '[data-view]': viewButtons };

  const canvasEl = makeNode('canvas', doc);
  const events = { views: [], parts: [], parcels: [], bands: [], conditions: [], layers: [], loadStates: [] };
  const adapter = window.NTSSpatialAtlasAdapter.attach(atlasRoot, {
    doc,
    win,
    navigatorObj: {},
    autoProbeXR: false,
    canvasEl,
    onViewChange: (info) => events.views.push(info),
    onSelectStructure: (id, part) => events.parts.push([id, part.label]),
    onSelectParcel: (id, parcel) => events.parcels.push([id, parcel.label]),
    onBandChange: (info) => events.bands.push(info),
    onConditionChange: (info) => events.conditions.push(info),
    onLayerChange: (info) => events.layers.push(info),
    onLoadStateChange: (info) => events.loadStates.push(info),
    ...extraOpts,
  });

  return {
    win, doc, atlasRoot, viewButtons, anatomyFrame, dataFrame, resetBtn,
    partSearch, partSelect, parcelSelect, subjectSelect, conditionSelect, bandSelect, thresholdInput,
    selectionEl, statusEl, eegBetti, eegH1, eegPhase, topoBetti, topoH1, topoPhase,
    canvasEl, adapter, events,
  };
}

function findByAttr(node, attr, val) {
  if (!node) return null;
  if (node.getAttribute && node.getAttribute(attr) === val) return node;
  for (const child of (node.children || [])) {
    const found = findByAttr(child, attr, val);
    if (found) return found;
  }
  return null;
}

test('atlas adapter locks governance posture, manages view switching, reset, and focus restoration', () => {
  const h = makeHarness();
  const posture = h.adapter.getGovernancePosture();
  assert.equal(posture.standing, 'HOLD / CONDITIONAL');
  assert.equal(posture.scientific_pass, false);
  assert.equal(posture.asankhata_firewall_intact, true);
  assert.equal(posture.numerical_mode, 'DIAGNOSTIC_FLOAT_ONLY');
  assert.equal(posture.physical_headset_validated, false);
  assert.equal(posture.screen_reader_hardware_validated, false);

  assert.equal(h.adapter.getState().loadState, 'loading');
  assert.equal(h.adapter.getState().view, 'anatomy');

  // Keyboard 1..5 switches views and clicks host button once.
  const ev3 = { key: '3', prevented: false, preventDefault() { this.prevented = true; } };
  h.atlasRoot.dispatch('keydown', ev3);
  assert.equal(ev3.prevented, true);
  assert.equal(h.adapter.getState().view, 'connectome');
  assert.equal(h.viewButtons[2].clicked, 1);

  // R resets active atlas view and clicks #reset-view.
  h.atlasRoot.dispatch('keydown', { key: 'r', preventDefault() {} });
  assert.equal(h.resetBtn.clicked, 1);

  // Focus restoration via explicit target on resetView.
  const btn = makeNode('button', h.doc);
  h.adapter.resetView({ restoreFocusEl: btn });
  assert.equal(btn.focused, 1);

  // Shortcut dialog opens via ? and closes on Escape restoring focus.
  const opener = makeNode('button', h.doc);
  h.doc.activeElement = opener;
  h.atlasRoot.dispatch('keydown', { key: '?', preventDefault() {} });
  assert.equal(h.adapter.shortcutDialog.isOpen(), true);
  h.atlasRoot.dispatch('keydown', { key: 'Escape', preventDefault() {} });
  assert.equal(h.adapter.shortcutDialog.isOpen(), false);
  assert.equal(h.doc.activeElement, opener);

  h.adapter.destroy();
  h.adapter.destroy();
  assert.equal(h.win.listenerCount(), 0);
  assert.equal(h.atlasRoot.listenerCount(), 0);
  assert.equal(h.canvasEl.listenerCount(), 0);
});

test('accessible listboxes cover anatomical structures and connectome parcels with filter & keyboard nav', () => {
  const h = makeHarness();

  // Anatomy ready populates filterable structure listbox.
  const resReady = h.adapter.handleBridgeMessage({
    namespace: 'nts-atlas',
    frame: 'anatomy',
    type: 'ready',
    parts: [
      { id: 'hipp_l', label: 'Hippocampus', category: 'limbic', side: 'left' },
      { id: 'thal_r', label: 'Thalamus', category: 'subcortical', side: 'right' },
    ],
  }, { origin: 'http://127.0.0.1:8000', sourceFrame: 'anatomy' });
  assert.equal(resReady.accepted, true);
  assert.equal(h.adapter.getState().loadState, 'ready');
  assert.equal(h.adapter.structureListbox.getCount(), 2);

  // Filter via #part-search.
  h.partSearch.value = 'thala';
  h.partSearch.dispatch('input', {});
  assert.equal(h.adapter.structureListbox.getCount(), 1);
  h.partSearch.value = '';
  h.partSearch.dispatch('input', {});
  assert.equal(h.adapter.structureListbox.getCount(), 2);

  // Keyboard selection inside structure listbox syncs #part-select and announces boundary.
  h.adapter.structureListbox.listbox.dispatch('keydown', { key: 'ArrowDown', preventDefault() {} });
  assert.equal(h.partSelect.value, 'hipp_l');
  assert.deepEqual(h.events.parts, [['hipp_l', 'Hippocampus']]);
  assert.match(h.selectionEl.textContent, /not a participant scan/i);

  // Connectome parcels bridge click-only unified_connectome.mjs cleanly.
  h.adapter.selectView('connectome');
  assert.equal(h.adapter.parcelListbox.getCount(), 0);
  const resGraph = h.adapter.handleBridgeMessage({
    namespace: 'nts-atlas',
    frame: 'graph',
    type: 'state',
    state: { view: 'connectome' },
    available: true,
    parcels: ['LH_Vis_1', 'RH_Default_PFC_1'],
    detail: 'ds006644 correlations',
  }, { origin: 'http://127.0.0.1:8000', sourceFrame: 'graph' });
  assert.equal(resGraph.accepted, true);
  assert.equal(h.adapter.parcelListbox.getCount(), 2);

  h.adapter.parcelListbox.listbox.dispatch('keydown', { key: 'End', preventDefault() {} });
  assert.equal(h.adapter.parcelListbox.getSelectedId(), 'RH_Default_PFC_1');
  assert.deepEqual(h.events.parcels, [['RH_Default_PFC_1', 'RH_Default_PFC_1']]);
  assert.match(h.selectionEl.textContent, /not causal tracts|not an anatomical tract/i);

  h.adapter.destroy();
});

test('EEG selectors abstain on missing bands and topology layer toggles isolate eeg vs topology state', () => {
  const h = makeHarness();
  h.adapter.selectView('eeg');

  // Missing alpha band in awake condition abstains without cohort average substitution.
  h.adapter.setBand('alpha');
  const resMissing = h.adapter.handleBridgeMessage({
    namespace: 'nts-atlas',
    frame: 'data',
    type: 'state',
    state: { view: 'eeg', band: 'alpha', condition: 'awake' },
    available: false,
  }, { origin: 'http://127.0.0.1:8000', sourceFrame: 'data' });
  assert.equal(resMissing.accepted, true);
  assert.equal(h.adapter.getState().loadState, 'unavailable');
  assert.match(h.adapter.getState().statusMessage, /No cohort average substituted/i);

  const alphaBtn = findByAttr(h.atlasRoot.children[0], 'data-a11y-band', 'alpha');
  assert.equal(alphaBtn.getAttribute('data-band-available'), 'false');

  // Switching condition to sedated does not carry awake's missing flag over.
  h.adapter.setCondition('sedated');
  assert.equal(alphaBtn.getAttribute('data-band-available'), null);

  // EEG overlay toggles sync #eeg-h1 without flipping topology's #h1.
  h.adapter.setLayer('h1', true);
  assert.equal(h.eegH1.checked, true);
  assert.equal(h.topoH1.checked, false);

  h.adapter.selectView('topology');
  assert.equal(h.adapter.getState().layers.h1, false);
  h.adapter.setLayer('h1', true);
  assert.equal(h.topoH1.checked, true);
  assert.match(h.adapter.announcer.getLastAnnouncement().message, /birth-cell channel pairs/i);

  h.adapter.destroy();
});

test('rejects stale messages across view switches, rapid band/subject changes, and wrong origin', () => {
  const h = makeHarness();
  const { generation: g1 } = h.adapter.selectView('eeg');
  h.adapter.setSubject('sub-02');
  h.adapter.setBand('delta');
  h.adapter.setCondition('sedated');

  // Wrong origin rejected.
  assert.equal(
    h.adapter.handleBridgeMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'eeg' }, available: true },
      { origin: 'https://evil.example', sourceFrame: 'data' }).reason,
    'origin_mismatch'
  );

  // Rapid band/condition/subject stale replies rejected.
  assert.equal(
    h.adapter.handleBridgeMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'eeg', band: 'alpha' }, available: true },
      { origin: 'http://127.0.0.1:8000', sourceFrame: 'data' }).reason,
    'band_mismatch'
  );
  assert.equal(
    h.adapter.handleBridgeMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'eeg', condition: 'awake' }, available: true },
      { origin: 'http://127.0.0.1:8000', sourceFrame: 'data' }).reason,
    'condition_mismatch'
  );
  assert.equal(
    h.adapter.handleBridgeMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'eeg', subject: 'sub-01' }, available: true },
      { origin: 'http://127.0.0.1:8000', sourceFrame: 'data' }).reason,
    'subject_mismatch'
  );

  // Switch views during pending request -> old generation and inactive frame rejected.
  const { generation: g2 } = h.adapter.selectView('connectome');
  assert.ok(g2 > g1);
  assert.equal(
    h.adapter.handleBridgeMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'eeg' }, available: true },
      { origin: 'http://127.0.0.1:8000', sourceFrame: 'data', generation: g1 }).reason,
    'stale_generation'
  );
  assert.equal(
    h.adapter.handleBridgeMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'connectome' }, available: true },
      { origin: 'http://127.0.0.1:8000', sourceFrame: 'data' }).reason,
    'inactive_frame'
  );
  assert.equal(h.adapter.getState().loadState, 'loading');

  h.adapter.destroy();
});

test('handles WebGL unavailable/context lost, missing assets, and load failures cleanly', () => {
  const h = makeHarness();

  // WebGL context lost via canvas event.
  const lostEv = { prevented: false, preventDefault() { this.prevented = true; } };
  h.canvasEl.dispatch('webglcontextlost', lostEv);
  assert.equal(lostEv.prevented, true);
  assert.equal(h.adapter.getState().loadState, 'context_lost');
  assert.match(h.adapter.getState().statusMessage, /accessible/i);

  h.canvasEl.dispatch('webglcontextrestored', {});
  assert.equal(h.adapter.getState().loadState, 'ready');

  // WebGL context lost via iframe postMessage.
  h.adapter.selectView('connectome');
  const r = h.adapter.handleBridgeMessage({
    namespace: 'nts-atlas',
    frame: 'graph',
    type: 'error',
    message: 'WebGL context lost. Reload to restore the viewer.',
  }, { origin: 'http://127.0.0.1:8000', sourceFrame: 'graph' });
  assert.equal(r.reason, 'context_lost');
  assert.equal(h.adapter.getState().loadState, 'context_lost');

  // Missing asset, load failure, WebGL unavailable.
  h.adapter.reportAssetMissing('brain_parts.glb', 'HTTP 404');
  assert.equal(h.adapter.getState().loadState, 'unavailable');
  assert.equal(h.adapter.getState().lastErrorReason, 'asset_missing');

  h.adapter.reportLoadFailure('Dataset request failed (503)');
  assert.equal(h.adapter.getState().loadState, 'error');

  h.adapter.reportWebGLUnavailable('no_webgl2');
  assert.equal(h.adapter.getState().loadState, 'unavailable');
  assert.equal(h.adapter.getState().lastErrorReason, 'webgl_unavailable');

  h.adapter.destroy();
});

test('keyboard shortcuts yield to iframes, native inputs, sliders, defaultPrevented, composing, and modifiers', () => {
  const h = makeHarness();
  const blockedTargets = [
    { tagName: 'IFRAME' },
    { tagName: 'INPUT' },
    { tagName: 'SELECT' },
    { tagName: 'TEXTAREA' },
    { tagName: 'DIV', getAttribute: (k) => (k === 'role' ? 'slider' : null) },
    { tagName: 'DIV', getAttribute: (k) => (k === 'role' ? 'searchbox' : null) },
    { tagName: 'DIV', isContentEditable: true },
  ];

  for (const target of blockedTargets) {
    const ev = { key: '3', target, prevented: false, preventDefault() { this.prevented = true; } };
    h.atlasRoot.dispatch('keydown', ev);
    assert.equal(ev.prevented, false);
    assert.equal(h.adapter.getState().view, 'anatomy');
  }

  for (const extra of [{ defaultPrevented: true }, { isComposing: true }, { ctrlKey: true }, { metaKey: true }, { altKey: true }]) {
    const ev = { key: '3', ...extra, prevented: false, preventDefault() { this.prevented = true; } };
    h.atlasRoot.dispatch('keydown', ev);
    assert.equal(ev.prevented, false);
    assert.equal(h.adapter.getState().view, 'anatomy');
  }

  // Preferences toggles persist attributes on atlasRoot.
  h.adapter.prefs.setOverride('reducedMotion', true);
  h.adapter.prefs.setOverride('highContrast', true);
  h.adapter.prefs.setOverride('touchMode', true);
  assert.equal(h.atlasRoot.getAttribute('data-a11y-reduced-motion'), 'true');
  assert.equal(h.atlasRoot.getAttribute('data-a11y-high-contrast'), 'true');
  assert.equal(h.atlasRoot.getAttribute('data-a11y-touch-mode'), 'true');

  h.adapter.destroy();
});

test('attachWorkstationHook defers focus-return & shortcut-dialog to #705, syncs indexed #parcel + camera + iframe WebGL recovery', async () => {
  const posted = [];
  const h = makeHarness();
  h.adapter.destroy();

  const frameCanvas = makeNode('canvas', h.doc);
  const frameHead = makeNode('head', h.doc);
  const frameDoc = {
    documentElement: makeNode('html', h.doc),
    head: frameHead,
    createElement: (tag) => makeNode(tag, h.doc),
    getElementById(id) { return frameHead.children.find((c) => c.id === id) || null; },
    querySelector(sel) { return sel === 'canvas' ? frameCanvas : null; },
  };
  h.anatomyFrame.contentWindow = {
    location: { origin: 'http://127.0.0.1:8000' },
    document: frameDoc,
    postMessage(msg, targetOrigin) { posted.push(['anatomy', targetOrigin, msg]); },
  };
  h.dataFrame.contentWindow = {
    location: { origin: 'http://127.0.0.1:8000' },
    document: { documentElement: makeNode('html', h.doc), querySelector: () => null },
    postMessage(msg, targetOrigin) { posted.push(['data', targetOrigin, msg]); },
  };

  // Re-attach using the Codex #705 workstation hook!
  const windowObj = {
    isSecureContext: true,
    location: { origin: 'http://127.0.0.1:8000' },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  };
  Object.assign(windowObj, h.win);
  const EventCtor = class { constructor(type) { this.type = type; } };
  for (const src of sources) vm.runInNewContext(src, { window: windowObj, Event: EventCtor, Date, performance: { now: () => 5 } });

  const hook = windowObj.NTSSpatialAtlasAdapter.attachWorkstationHook(h.atlasRoot, {
    doc: h.doc,
    win: h.win,
    navigatorObj: {},
    autoProbeXR: false,
  });

  const modeInfo = hook.getHostIntegrationMode();
  assert.equal(modeInfo.workstationMode, true);
  assert.equal(modeInfo.useHostFocusReturn, true);
  assert.equal(modeInfo.useHostShortcutDialog, true);
  assert.equal(hook.shortcutDialog.isOpen(), false);
  assert.equal(hook.shortcutDialog.open(), false); // never creates duplicate dialog
  assert.equal(findByAttr(h.atlasRoot.children[h.atlasRoot.children.length - 1], 'role', 'dialog'), null);

  // Camera presets send same-origin view/orbit/zoom messages to #anatomy-frame.
  hook.sendCameraCommand({ type: 'view', view: 'front' }, 'Front angle');
  assert.ok(posted.some(([target, origin, m]) => target === 'anatomy' && origin === 'http://127.0.0.1:8000' && m.type === 'view' && m.view === 'front'));

  // Per-iframe canvas WebGL context loss & recovery works without editing iframe source.
  const lostEv = { prevented: false, preventDefault() { this.prevented = true; } };
  frameCanvas.dispatch('webglcontextlost', lostEv);
  assert.equal(lostEv.prevented, true);
  assert.equal(hook.getState().loadState, 'context_lost');
  frameCanvas.dispatch('webglcontextrestored', {});
  assert.equal(hook.getState().loadState, 'ready');

  // High contrast propagates into same-origin iframe documentElement.
  hook.prefs.setOverride('highContrast', true);
  assert.equal(frameDoc.documentElement.getAttribute('data-a11y-high-contrast'), 'true');
  assert.equal(frameHead.children.length, 1);

  // #705 connectome {label, index} parcels sync bidirectionally with #parcel and post selectParcel.
  hook.selectView('connectome');
  hook.handleBridgeMessage({
    namespace: 'nts-atlas',
    frame: 'graph',
    type: 'state',
    state: { view: 'connectome' },
    available: true,
    parcels: [{ label: 'Left test', index: 0 }, { label: 'Right test', index: 1 }],
  }, { origin: 'http://127.0.0.1:8000', sourceFrame: 'graph' });
  hook.parcelListbox.listbox.dispatch('keydown', { key: 'ArrowDown', preventDefault() {} });
  assert.equal(h.parcelSelect.value, '0');
  hook.clearParcelSelection({ syncHost: true });
  assert.equal(h.parcelSelect.value, '');

  // Rejects opaque 'null' origin and foreign window event.source cleanly.
  h.win.dispatch('message', {
    origin: 'null',
    source: h.dataFrame.contentWindow,
    data: { namespace: 'nts-atlas', frame: 'graph', type: 'selection', label: 'Spoof' },
  });
  h.win.dispatch('message', {
    origin: 'http://127.0.0.1:8000',
    source: { name: 'rogue-popup' },
    data: { namespace: 'nts-atlas', frame: 'graph', type: 'selection', label: 'Spoof2' },
  });
  assert.equal(h.selectionEl.textContent, '');

  // Synthetic telemetry runs and keeps headset validation false.
  const perf = hook.runSyntheticPerfProbe({ iterations: 4, webglOverride: { available: false, contextType: null, softwareRendererLikely: 'unknown' } });
  assert.equal(perf.capabilities.physicalHeadsetValidated, false);
  assert.equal(perf.interaction.count, 4);

  const bench = await hook.runSyntheticPerfBenchmark({
    iterations: 3,
    frameCount: 3,
    webglOverride: { available: true, contextType: 'webgl2', renderer: 'ANGLE SwiftShader', softwareRendererLikely: true },
    raf: (cb) => { queueMicrotask(() => cb(16)); return 1; },
    cancelRaf: () => {},
  });
  assert.equal(bench.distinctions.softwareWebGLDetected, true);
  assert.equal(bench.distinctions.cpuTimingScope, 'main_thread_js_and_dom_only');

  // Threshold input on connectome clears stale parcel highlight cleanly without extra outgoing message.
  h.parcelSelect.value = '0';
  hook.parcelListbox.select('0', false);
  const postedCountBeforeThreshold = posted.length;
  h.thresholdInput.value = '0.5';
  h.thresholdInput.dispatch('input', {});
  assert.equal(hook.parcelListbox.getSelectedId(), null);
  assert.equal(posted.length, postedCountBeforeThreshold);

  // Regressive / mismatched requestId messages are rejected as stale.
  hook.syncFromHost({ requestId: 5 });
  assert.equal(
    hook.handleBridgeMessage({
      namespace: 'nts-atlas',
      frame: 'graph',
      type: 'state',
      state: { view: 'connectome', requestId: 4 },
      available: true,
    }, { origin: 'http://127.0.0.1:8000', sourceFrame: 'graph' }).reason,
    'stale_request_id'
  );

  // Hidden / inactive iframe never receives postToActiveFrame camera messages.
  h.dataFrame.hidden = true;
  const postedBeforeHidden = posted.length;
  hook.sendCameraCommand({ type: 'orbit', yaw: 0.1, pitch: 0 }, 'Orbit right');
  assert.equal(posted.length, postedBeforeHidden);
  h.dataFrame.hidden = false;

  hook.destroy();
  assert.equal(frameDoc.documentElement.getAttribute('data-a11y-high-contrast'), 'false');
  assert.equal(frameCanvas.listenerCount(), 0);
});

test('PR #740 unified_accessibility_host contract verifies hostControlsPresent, ARIA labels, selection sync, and clean teardown', () => {
  const h = makeHarness();
  h.adapter.destroy();

  const mountTarget = makeNode('div', h.doc, { id: 'atlas-accessibility-host' });
  const researchPanel = makeNode('section', h.doc, { id: 'research-panel' });
  researchPanel.hidden = true;
  const motionTools = makeNode('div', h.doc);
  const hostDialogBackdrop = makeNode('div', h.doc);
  h.atlasRoot._queryMap['#research-panel'] = researchPanel;
  h.atlasRoot._queryMap['.atlas-access-tools'] = motionTools;
  h.doc.querySelector = (sel) => (sel === '.nts-a11y-dialog-backdrop' ? hostDialogBackdrop : null);

  const windowObj = {
    isSecureContext: true,
    location: { origin: 'http://127.0.0.1:8000' },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  };
  Object.assign(windowObj, h.win);
  const EventCtor = class { constructor(type) { this.type = type; } };
  for (const src of sources) vm.runInNewContext(src, { window: windowObj, Event: EventCtor, Date, performance: { now: () => 5 } });

  const hostHook = windowObj.NTSSpatialAtlasAdapter.attachWorkstationHook(h.atlasRoot, {
    doc: h.doc,
    win: h.win,
    navigatorObj: {},
    mountTarget,
    syncHostSelection: false,
    syncHostStatus: false,
    useHostFocusReturn: true,
    useHostShortcutDialog: true,
    useHostMotionControl: true,
    useHostViewKeyboard: true,
    autoProbeXR: false,
    onViewChange: () => {},
  });

  const mode = hostHook.getHostIntegrationMode();
  assert.deepEqual({ ...mode.hostControlsPresent }, {
    shortcutDialog: true,
    motionControl: true,
    viewButtons: true,
    resetButton: true,
    researchPanel: true,
  });
  assert.equal(mode.useHostShortcutDialog, true);
  assert.equal(mode.useHostMotionControl, true);
  assert.equal(mode.useHostViewKeyboard, true);
  assert.equal(mode.useHostFocusReturn, true);

  const mountedLayer = mountTarget.children[0];
  assert.ok(mountedLayer, 'Expected companion layer inside mountTarget');
  assert.equal(findByAttr(mountedLayer, 'role', 'dialog'), null);
  const camRow = findByAttr(mountedLayer, 'aria-label', 'Camera angle, orbit, and zoom controls');
  assert.ok(camRow);
  assert.equal(camRow.getAttribute('role'), 'group');

  // syncHostSelection: false keeps host #selection untouched while syncing #part-select and #parcel.
  h.selectionEl.textContent = 'host-owned';
  hostHook.setParts([{ id: 'hipp_l', label: 'Hippocampus', category: 'limbic', side: 'left' }]);
  hostHook.structureListbox.listbox.dispatch('keydown', { key: 'ArrowDown', preventDefault() {} });
  assert.equal(h.partSelect.value, 'hipp_l');
  assert.equal(h.selectionEl.textContent, 'host-owned');

  hostHook.selectView('connectome');
  hostHook.setParcels([{ label: 'Left test', index: 0 }, { label: 'Right test', index: 1 }]);
  hostHook.parcelListbox.listbox.dispatch('keydown', { key: 'ArrowDown', preventDefault() {} });
  assert.equal(h.parcelSelect.value, '0');
  assert.equal(h.selectionEl.textContent, 'host-owned');

  hostHook.destroy();
  assert.equal(mountedLayer.removed, true);
  assert.equal(h.win.listenerCount(), 0);
});
