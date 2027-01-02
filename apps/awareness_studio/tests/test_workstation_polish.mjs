import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const modUrl = new URL('../src/awareness_studio/web/static/workstation_polish/workstation_polish.mjs', import.meta.url);
const cssUrl = new URL('../src/awareness_studio/web/static/workstation_polish/workstation_polish.css', import.meta.url);

class FakeClassList {
  constructor(owner) {
    this.owner = owner;
    this._set = new Set();
  }
  add(...names) {
    for (const n of names) if (n) this._set.add(n);
  }
  remove(...names) {
    for (const n of names) this._set.delete(n);
  }
  toggle(name, force) {
    const next = force === undefined ? !this._set.has(name) : Boolean(force);
    if (next) this._set.add(name);
    else this._set.delete(name);
    return next;
  }
  contains(name) {
    return this._set.has(name);
  }
}

class FakeElement {
  constructor(doc, tagName = 'div') {
    this.ownerDocument = doc;
    this.tagName = tagName.toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attrs = Object.create(null);
    this.listeners = Object.create(null);
    this.dataset = Object.create(null);
    this.classList = new FakeClassList(this);
    const props = Object.create(null);
    this.style = {
      setProperty(k, v) { props[k] = String(v); },
      getPropertyValue(k) { return props[k] || ''; },
      removeProperty(k) { delete props[k]; },
    };
    this.id = '';
    this.type = '';
    this.value = '';
    this.checked = false;
    this.hidden = false;
    this.disabled = false;
    this.tabIndex = -1;
    this._textContent = '';
  }
  set className(val) {
    this.classList = new FakeClassList(this);
    for (const token of String(val || '').split(/\s+/).filter(Boolean)) {
      this.classList.add(token);
    }
  }
  get className() {
    return [...this.classList._set].join(' ');
  }
  get textContent() {
    if (this.children.length === 0) return this._textContent;
    return this.children.map((c) => c.textContent).join('');
  }
  set textContent(val) {
    this.children = [];
    this._textContent = val == null ? '' : String(val);
  }
  get firstChild() {
    return this.children[0] || null;
  }
  get firstElementChild() {
    return this.children.find((c) => c.tagName !== '#TEXT') || null;
  }
  get nextSibling() {
    if (!this.parentNode) return null;
    const idx = this.parentNode.children.indexOf(this);
    return idx >= 0 && idx + 1 < this.parentNode.children.length ? this.parentNode.children[idx + 1] : null;
  }
  get isConnected() {
    let cur = this;
    while (cur) {
      if (cur === this.ownerDocument.body || cur === this.ownerDocument.documentElement) return true;
      cur = cur.parentNode;
    }
    return false;
  }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k === 'id') this.id = String(v);
    if (k.startsWith('data-')) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
      this.dataset[camel] = String(v);
    }
  }
  getAttribute(k) {
    if (k === 'id') return this.id || null;
    if (k.startsWith('data-')) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
      if (Object.hasOwn(this.dataset, camel)) return this.dataset[camel];
    }
    return Object.hasOwn(this.attrs, k) ? this.attrs[k] : null;
  }
  hasAttribute(k) {
    return this.getAttribute(k) !== null;
  }
  removeAttribute(k) {
    delete this.attrs[k];
    if (k.startsWith('data-')) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
      delete this.dataset[camel];
    }
  }
  append(...nodes) {
    for (const node of nodes) {
      const child = typeof node === 'string' ? this.ownerDocument.createTextNode(node) : node;
      if (child.parentNode) child.remove();
      child.parentNode = this;
      this.children.push(child);
    }
  }
  prepend(...nodes) {
    for (let i = nodes.length - 1; i >= 0; i--) {
      const node = nodes[i];
      const child = typeof node === 'string' ? this.ownerDocument.createTextNode(node) : node;
      if (child.parentNode) child.remove();
      child.parentNode = this;
      this.children.unshift(child);
    }
  }
  insertBefore(newNode, refNode) {
    if (!refNode) {
      this.append(newNode);
      return newNode;
    }
    const idx = this.children.indexOf(refNode);
    if (idx < 0) {
      this.append(newNode);
      return newNode;
    }
    if (newNode.parentNode) newNode.remove();
    newNode.parentNode = this;
    this.children.splice(idx, 0, newNode);
    return newNode;
  }
  after(...nodes) {
    if (!this.parentNode) return;
    const idx = this.parentNode.children.indexOf(this);
    const wrapped = nodes.map((n) => (typeof n === 'string' ? this.ownerDocument.createTextNode(n) : n));
    wrapped.forEach((n) => {
      if (n.parentNode) n.remove();
      n.parentNode = this.parentNode;
    });
    this.parentNode.children.splice(idx + 1, 0, ...wrapped);
  }
  replaceChildren(...nodes) {
    for (const c of this.children) c.parentNode = null;
    this.children = [];
    this._textContent = '';
    this.append(...nodes);
  }
  remove() {
    if (!this.parentNode) return;
    const idx = this.parentNode.children.indexOf(this);
    if (idx >= 0) this.parentNode.children.splice(idx, 1);
    this.parentNode = null;
  }
  contains(other) {
    if (!other) return false;
    if (other === this) return true;
    return this.children.some((c) => c.contains(other));
  }
  matches(selector) {
    if (selector.startsWith('#')) return this.id === selector.slice(1);
    if (selector.startsWith('.')) return this.classList.contains(selector.slice(1));
    const attrMatch = /^\[([a-z0-9_-]+)(?:=["']?([^"'\]]+)["']?)?\]$/i.exec(selector);
    if (attrMatch) {
      const val = this.getAttribute(attrMatch[1]);
      return attrMatch[2] === undefined ? val !== null : val === attrMatch[2];
    }
    if (/^[a-z0-9]+$/i.test(selector)) return this.tagName === selector.toUpperCase();
    return false;
  }
  _walk(out = []) {
    for (const c of this.children) {
      out.push(c);
      c._walk(out);
    }
    return out;
  }
  querySelectorAll(selector) {
    const parts = selector.split(',').map((s) => s.trim()).filter(Boolean);
    const all = this._walk();
    return all.filter((el) => parts.some((part) => matchCompound(el, part)));
  }
  querySelector(selector) {
    return this.querySelectorAll(selector)[0] || null;
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  removeEventListener(type, fn) {
    if (!this.listeners[type]) return;
    this.listeners[type] = this.listeners[type].filter((f) => f !== fn);
  }
  closest(selector) {
    let cur = this;
    while (cur) {
      if (typeof cur.matches === 'function' && cur.matches(selector)) return cur;
      cur = cur.parentNode;
    }
    return null;
  }
  dispatchEvent(ev) {
    const event = { target: this, currentTarget: this, defaultPrevented: false, bubbles: false, preventDefault() { this.defaultPrevented = true; }, ...ev };
    let cur = this;
    while (cur) {
      event.currentTarget = cur;
      for (const fn of [...(cur.listeners[ev.type] || [])]) {
        fn.call(cur, event);
      }
      if (!event.bubbles) break;
      cur = cur.parentNode;
    }
    return !event.defaultPrevented;
  }
  focus() {
    this.ownerDocument.activeElement = this;
  }
}

function matchCompound(el, selector) {
  if (selector.includes(' ')) {
    const tokens = selector.trim().split(/\s+/);
    if (tokens.length === 2) {
      if (!matchSimple(el, tokens[1])) return false;
      let p = el.parentNode;
      while (p) {
        if (matchSimple(p, tokens[0])) return true;
        p = p.parentNode;
      }
      return false;
    }
  }
  return matchSimple(el, selector);
}

function matchSimple(el, token) {
  if (token === 'fieldset.nts-wp-fieldset') return el.tagName === 'FIELDSET' && el.classList.contains('nts-wp-fieldset');
  const pieces = token.match(/(?:#[a-z0-9_-]+|\.[a-z0-9_-]+|\[[^\]]+\]|^[a-z0-9]+)/gi);
  if (!pieces) return el.matches(token);
  return pieces.every((piece) => el.matches(piece));
}

function createFakeWorkspaceDom(width = 1440) {
  const doc = {
    documentElement: null,
    body: null,
    activeElement: null,
    listeners: Object.create(null),
    defaultView: null,
    createElement: (tag) => new FakeElement(doc, tag),
    createTextNode: (text) => {
      const node = new FakeElement(doc, '#TEXT');
      node._textContent = text;
      return node;
    },
    getElementById: (id) => doc.body.querySelector('#' + id),
    addEventListener: (type, fn) => { (doc.listeners[type] ||= []).push(fn); },
    removeEventListener: (type, fn) => {
      if (!doc.listeners[type]) return;
      doc.listeners[type] = doc.listeners[type].filter((f) => f !== fn);
    },
    dispatchEvent: (ev) => {
      for (const fn of [...(doc.listeners[ev.type] || [])]) fn.call(doc, ev);
      return true;
    },
  };
  doc.documentElement = new FakeElement(doc, 'html');
  doc.body = new FakeElement(doc, 'body');
  doc.documentElement.append(doc.body);
  doc.defaultView = {
    innerWidth: width,
    innerHeight: 900,
    matchMedia: (query) => ({
      matches: query.includes('prefers-reduced-motion') ? false : false,
      media: query,
      addEventListener() {},
      removeEventListener() {},
    }),
    addEventListener() {},
    removeEventListener() {},
  };

  const root = doc.createElement('main');
  root.className = 'workspace nts-workspace-layout';

  const rail = doc.createElement('nav');
  rail.className = 'rail';
  rail.setAttribute('aria-label', 'Visualization views');
  for (const [id, title] of [
    ['anatomy', '01 · Anatomy'],
    ['eeg', '02 · EEG field'],
    ['connectome', '03 · Connectome'],
    ['topology', '04 · Topology'],
    ['mapper', '05 · Mapper'],
  ]) {
    const b = doc.createElement('button');
    b.dataset.view = id;
    b.setAttribute('aria-pressed', String(id === 'anatomy'));
    b.textContent = title;
    rail.append(b);
  }
  const researchBtn = doc.createElement('button');
  researchBtn.dataset.researchView = 'measurements';
  researchBtn.setAttribute('aria-pressed', 'false');
  researchBtn.textContent = '07 · Scientific panels';
  rail.append(researchBtn);

  const viewport = doc.createElement('section');
  viewport.className = 'viewport';
  const vbar = doc.createElement('div');
  vbar.className = 'viewport-bar';
  const frameLabel = doc.createElement('span');
  frameLabel.id = 'frame-label';
  frameLabel.textContent = 'Reference anatomy · GLB';
  const resetBtn = doc.createElement('button');
  resetBtn.id = 'reset-view';
  resetBtn.textContent = 'Reset camera';
  const inspToggle = doc.createElement('button');
  inspToggle.type = 'button';
  inspToggle.textContent = 'Inspector';
  inspToggle.setAttribute('aria-expanded', 'true');
  const accessTools = doc.createElement('div');
  accessTools.className = 'atlas-access-tools';
  const reduceMotionBtn = doc.createElement('button');
  reduceMotionBtn.type = 'button';
  reduceMotionBtn.textContent = 'Reduce motion';
  reduceMotionBtn.setAttribute('aria-pressed', 'false');
  accessTools.append(reduceMotionBtn);
  vbar.append(frameLabel, resetBtn, inspToggle, accessTools);

  const templateLayers = doc.createElement('fieldset');
  templateLayers.id = 'template-layers';
  templateLayers.hidden = true;
  const tplLegend = doc.createElement('legend');
  tplLegend.textContent = 'Template display layers';
  const eegLbl = doc.createElement('label');
  const eegChk = doc.createElement('input');
  eegChk.type = 'checkbox';
  eegChk.dataset.templateLayer = 'eeg';
  eegLbl.append(eegChk);
  const topoLbl = doc.createElement('label');
  const topoChk = doc.createElement('input');
  topoChk.type = 'checkbox';
  topoChk.dataset.templateLayer = 'topology';
  topoLbl.append(topoChk);
  templateLayers.append(tplLegend, eegLbl, topoLbl);

  const frames = doc.createElement('div');
  frames.className = 'frames';
  const anatomyFrame = doc.createElement('iframe');
  anatomyFrame.id = 'anatomy-frame';
  const dataFrame = doc.createElement('iframe');
  dataFrame.id = 'data-frame';
  dataFrame.hidden = true;
  const templateScene = doc.createElement('div');
  templateScene.id = 'template-scene';
  templateScene.hidden = true;
  frames.append(anatomyFrame, dataFrame, templateScene);

  const vfoot = doc.createElement('div');
  vfoot.className = 'viewport-foot';
  const frameDetail = doc.createElement('span');
  frameDetail.id = 'frame-detail';
  frameDetail.textContent = 'Reference model; not a participant scan.';
  vfoot.append(frameDetail);

  viewport.append(vbar, templateLayers, frames, vfoot);

  const inspector = doc.createElement('aside');
  inspector.className = 'inspector';
  inspector.id = 'workspace-inspector';
  const inspTitle = doc.createElement('h2');
  inspTitle.id = 'inspector-title';
  inspTitle.textContent = 'Anatomy';
  const desc = doc.createElement('p');
  desc.id = 'description';

  const anatomyControls = doc.createElement('div');
  anatomyControls.id = 'anatomy-controls';
  const partSearch = doc.createElement('input');
  partSearch.id = 'part-search';
  partSearch.type = 'search';
  const partSelect = doc.createElement('select');
  partSelect.id = 'part-select';
  const catFs = doc.createElement('fieldset');
  const catLegend = doc.createElement('legend');
  catLegend.textContent = 'Structure groups';
  const catDiv = doc.createElement('div');
  catDiv.id = 'category-controls';
  for (const labelText of ['cortex', 'subcortical', 'cerebellum']) {
    const lbl = doc.createElement('label');
    lbl.className = 'check';
    const chk = doc.createElement('input');
    chk.type = 'checkbox';
    chk.checked = true;
    lbl.append(chk, ' ' + labelText);
    catDiv.append(lbl);
  }
  catFs.append(catLegend, catDiv);
  anatomyControls.append(partSearch, partSelect, catFs);

  const dataControls = doc.createElement('div');
  dataControls.id = 'data-controls';
  dataControls.hidden = true;
  const sensorDisplaySel = doc.createElement('select');
  sensorDisplaySel.id = 'sensor-display';
  sensorDisplaySel.value = 'native';
  const bandSel = doc.createElement('select');
  bandSel.id = 'band';
  bandSel.value = 'alpha';
  const threshInput = doc.createElement('input');
  threshInput.id = 'threshold';
  threshInput.type = 'range';
  threshInput.value = '0.3';
  const parcelSel = doc.createElement('select');
  parcelSel.id = 'parcel';
  const eegOverlayFs = doc.createElement('fieldset');
  eegOverlayFs.id = 'eeg-overlay-row';
  const eegOvLegend = doc.createElement('legend');
  eegOvLegend.textContent = 'Same-recording overlays';
  eegOverlayFs.append(eegOvLegend);
  const layerFs = doc.createElement('fieldset');
  layerFs.id = 'layer-row';
  const layerLegend = doc.createElement('legend');
  layerLegend.textContent = 'Topology layers';
  layerFs.append(layerLegend);
  dataControls.append(sensorDisplaySel, bandSel, threshInput, parcelSel, eegOverlayFs, layerFs);

  const anatomyContextStatus = doc.createElement('p');
  anatomyContextStatus.id = 'anatomy-context-status';
  anatomyContextStatus.textContent = 'Reference manifest SHA-256 verified.';
  const anatomyRegState = doc.createElement('p');
  anatomyRegState.id = 'anatomy-registration-state';
  anatomyRegState.textContent = 'Registration: unverified; overlays disabled.';
  anatomyControls.append(anatomyContextStatus, anatomyRegState);

  const legend = doc.createElement('div');
  legend.id = 'legend';
  legend.hidden = true;
  const selection = doc.createElement('div');
  selection.id = 'selection';
  selection.className = 'selection';
  const measurements = doc.createElement('div');
  measurements.id = 'measurements';
  measurements.className = 'measurements';
  const status = doc.createElement('p');
  status.id = 'status';
  status.className = 'status';
  status.textContent = 'Reference anatomy ready.';
  const sciInsp = doc.createElement('div');
  sciInsp.id = 'atlas-scientific-inspector';

  inspector.append(
    inspTitle,
    desc,
    anatomyControls,
    dataControls,
    legend,
    selection,
    measurements,
    status,
    sciInsp,
  );
  root.append(rail, viewport, inspector);
  doc.body.append(root);
  return {
    doc,
    root,
    rail,
    viewport,
    inspector,
    measurements,
    selection,
    status,
    legend,
    sensorDisplaySel,
    bandSel,
    threshInput,
    reduceMotionBtn,
    catFs,
    sciInsp,
    anatomyFrame,
    dataFrame,
    templateScene,
    templateLayers,
    anatomyRegState,
    eegChk,
    topoChk,
  };
}

test('workstation_polish module exports governance posture and distinct zero vs missing classifier', async () => {
  const mod = await import(modUrl.href);
  assert.equal(mod.GOVERNANCE_POSTURE.standing, 'HOLD / CONDITIONAL');
  assert.equal(mod.GOVERNANCE_POSTURE.scientific_pass, false);
  assert.equal(mod.GOVERNANCE_POSTURE.asankhata_firewall_intact, true);
  assert.equal(mod.GOVERNANCE_POSTURE.numerical_mode, 'DIAGNOSTIC_FLOAT_ONLY');

  for (const zeroInput of [0, -0, '0', '0.0', '0.000']) {
    const res = mod.classifyNumericState(zeroInput);
    assert.equal(res.state, 'zero');
    assert.equal(res.value, 0);
    assert.equal(res.display, '0.000');
    assert.equal(res.missingReason, null);
  }

  for (const missingInput of [null, undefined, NaN, Infinity, -Infinity, '', 'Unavailable', 'UNAVAILABLE', 'Missing', 'Unknown', '—', 'none']) {
    const res = mod.classifyNumericState(missingInput);
    assert.equal(res.state, 'missing');
    assert.equal(res.value, null);
    assert.equal(res.display, 'UNAVAILABLE');
    assert.ok(res.missingReason);
  }

  const nz = mod.classifyNumericState('0.350');
  assert.equal(nz.state, 'nonzero');
  assert.equal(nz.value, 0.35);
});

test('view specs enforce explicit distinct units, EEG schematic warning, and Mapper non-spatial lock', async () => {
  const mod = await import(modUrl.href);
  const anatomy = mod.buildViewPresentationSpec({ view: 'anatomy' });
  const eeg = mod.buildViewPresentationSpec({ view: 'eeg', band: 'alpha' });
  const connectome = mod.buildViewPresentationSpec({ view: 'connectome', threshold: 0.45 });
  const topology = mod.buildViewPresentationSpec({ view: 'topology' });
  const mapper = mod.buildViewPresentationSpec({ view: 'mapper' });

  assert.equal(eeg.isSchematic, true);
  assert.match(eeg.boundaryNotice, /schematic/i);
  assert.match(eeg.boundaryNotice, /not (cortical )?source localization/i);
  assert.match(eeg.unitLabel, /relative power/i);
  assert.match(eeg.unitRange, /8–13 Hz/);

  assert.equal(mapper.isNonSpatial, true);
  assert.match(mapper.boundaryNotice, /non-spatial/i);
  assert.match(mapper.unitLabel, /window/i);

  assert.match(connectome.unitLabel, /Pearson r/i);
  assert.match(connectome.unitRange, /0\.45/);

  assert.match(topology.unitLabel, /winding/i);
  assert.match(topology.unitLabel, /H1/i);
  assert.doesNotMatch(topology.unitLabel, /relative power/i);

  const unitSet = new Set([anatomy.unitLabel, eeg.unitLabel, connectome.unitLabel, topology.unitLabel, mapper.unitLabel]);
  assert.equal(unitSet.size, 5, 'Every view must declare a distinct unit label');
});

test('mountWorkstationPolish enhances live workspace non-destructively, handles collapse/selection/missingness, and cleanly destroys', async () => {
  const mod = await import(modUrl.href);
  const {
    doc,
    root,
    rail,
    measurements,
    selection,
    status,
    bandSel,
    reduceMotionBtn,
    catFs,
    sciInsp,
    anatomyFrame,
    dataFrame,
    templateScene,
  } = createFakeWorkspaceDom(1440);

  const mZero = doc.createElement('div');
  mZero.className = 'measure-row';
  const zLbl = doc.createElement('span');
  zLbl.textContent = 'frontal';
  const zVal = doc.createElement('b');
  zVal.textContent = '0.000';
  mZero.append(zLbl, zVal);

  const mMiss = doc.createElement('div');
  mMiss.className = 'measure-row';
  const mLbl = doc.createElement('span');
  mLbl.textContent = 'occipital';
  const mVal = doc.createElement('b');
  mVal.textContent = 'Unavailable';
  mMiss.append(mLbl, mVal);

  measurements.append(mZero, mMiss);
  selection.textContent = 'Left hippocampus · subcortical · left';
  status.textContent = 'Dataset view ready.';

  const api = mod.mountWorkstationPolish(root);
  assert.equal(mod.mountWorkstationPolish(root), api, 'mount must be idempotent');
  assert.equal(root.classList.contains('nts-workstation-polish'), true);
  assert.equal(root.dataset.wpViewportTier, 'desktop');
  assert.equal(root.dataset.wpReducedMotion, 'false');

  // Existing frames and inspector nodes remain untouched inside their owners.
  assert.equal(anatomyFrame.isConnected, true);
  assert.equal(dataFrame.isConnected, true);
  assert.equal(templateScene.isConnected, true);
  assert.equal(sciInsp.isConnected, true);

  // Missing vs zero distinction without mutating measurement text.
  assert.equal(mZero.dataset.valueState, 'zero');
  assert.equal(mMiss.dataset.valueState, 'missing');
  assert.equal(zVal.textContent, '0.000');
  assert.equal(mVal.textContent, 'Unavailable');

  // Selection highlight and status tone applied.
  assert.equal(selection.dataset.hasSelection, 'true');
  assert.equal(status.dataset.statusTone, 'ready');

  // Collapsible disclosure on Structure groups preserves native legend & keyboard ARIA.
  const catBtn = catFs.querySelector('button.nts-wp-disclosure-btn');
  assert.ok(catBtn, 'Expected collapsible button inside Structure groups fieldset');
  assert.equal(catBtn.getAttribute('aria-expanded'), 'false', 'Secondary structure group defaults compactly collapsed');
  assert.equal(catFs.classList.contains('nts-wp-collapsed'), true);
  catBtn.dispatchEvent({ type: 'click' });
  assert.equal(catBtn.getAttribute('aria-expanded'), 'true');
  assert.equal(catFs.classList.contains('nts-wp-collapsed'), false);

  // Switching to EEG updates contextual legend and explicitly keeps schematic disclaimer.
  const buttons = rail.querySelectorAll('button[data-view]');
  buttons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === 'eeg')));
  bandSel.value = 'gamma_low';
  bandSel.dispatchEvent({ type: 'change' });
  api.refresh();

  const legendCard = root.querySelector('#nts-wp-legend-card');
  assert.ok(legendCard);
  assert.match(legendCard.textContent, /schematic/i);
  assert.match(legendCard.textContent, /not source localization/i);
  assert.match(legendCard.textContent, /Low gamma|30–45 Hz/);
  assert.match(legendCard.textContent, /Zero:\s*1/i);
  assert.match(legendCard.textContent, /Unavailable:\s*1/i);

  // Reduced motion syncs cleanly.
  reduceMotionBtn.setAttribute('aria-pressed', 'true');
  reduceMotionBtn.dispatchEvent({ type: 'click' });
  api.setReducedMotion(true);
  assert.equal(root.dataset.wpReducedMotion, 'true');

  // Mapper view asserts non-spatial lock and distinct unit declaration; connectome updates |r| threshold dynamically.
  buttons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === 'mapper')));
  api.refresh();
  assert.equal(api.getState().isNonSpatial, true);
  assert.match(legendCard.textContent, /Non-spatial/i);

  buttons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === 'connectome')));
  const threshEl = root.querySelector('#threshold');
  threshEl.value = '0.65';
  threshEl.dispatchEvent({ type: 'input' });
  assert.match(legendCard.textContent, /0\.65/);
  assert.match(legendCard.textContent, /Pearson r/i);

  // Programmatic collapse API preserves valid sections and rejects unknown IDs.
  assert.equal(api.setCollapsed('measurements', true), true);
  assert.equal(measurements.classList.contains('nts-wp-panel-collapsed'), true);
  assert.equal(api.setCollapsed('unknown-id', true), false);

  // Responsive viewport tiers recalculate cleanly.
  doc.defaultView.innerWidth = 900;
  api.refresh();
  assert.equal(root.dataset.wpViewportTier, 'tablet');
  doc.defaultView.innerWidth = 390;
  api.refresh();
  assert.equal(root.dataset.wpViewportTier, 'mobile');

  // Clean destroy restores DOM completely and is idempotent.
  api.destroy();
  api.destroy();
  assert.equal(root.classList.contains('nts-workstation-polish'), false);
  assert.equal(root.querySelector('#nts-wp-legend-card'), null);
  assert.equal(catFs.querySelector('button.nts-wp-disclosure-btn'), null);
  assert.equal(catFs.classList.contains('nts-wp-collapsed'), false);
  assert.equal(mZero.dataset.valueState, undefined);
  assert.equal(mMiss.dataset.valueState, undefined);
  assert.equal(selection.dataset.hasSelection, undefined);
  assert.equal(status.dataset.statusTone, undefined);
  assert.equal(root.dataset.wpViewportTier, undefined);
  assert.equal(root.dataset.wpReducedMotion, undefined);
});

test('workstation_polish CSS defines responsive breakpoints, reduced motion, and distinct missing vs zero styles with zero external imports', async () => {
  const css = await readFile(cssUrl, 'utf8');
  assert.doesNotMatch(css, /https?:\/\//i);
  assert.doesNotMatch(css, /@import/i);
  assert.match(css, /\.nts-workstation-polish/);
  assert.match(css, /@media\s*\(\s*max-width:\s*1024px\s*\)/);
  assert.match(css, /@media\s*\(\s*max-width:\s*680px\s*\)/);
  assert.match(css, /@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)/);
  assert.match(css, /data-value-state="missing"/);
  assert.match(css, /data-value-state="zero"/);
  assert.match(css, /:focus-visible/);
  assert.match(css, /\.nts-wp-resizer/);
  assert.match(css, /data-wp-eeg-legend="visible"/);
  assert.match(css, /data-wp-scale-mode="native-hsl"/);
});

test('layer-driven EEG scale shows only when EEG layer is active across views', async () => {
  const mod = await import(modUrl.href);
  const { root, rail, legend, sensorDisplaySel, bandSel, templateLayers, eegChk, topoChk } = createFakeWorkspaceDom(1440);
  const api = mod.mountWorkstationPolish(root);
  const buttons = rail.querySelectorAll('button[data-view]');
  const switchView = (v) => {
    buttons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === v)));
    api.refresh();
  };

  // Native EEG view shows EEG legend in native HSL scale mode.
  sensorDisplaySel.value = 'native';
  templateLayers.hidden = true;
  switchView('eeg');
  assert.equal(legend.dataset.wpEegLegend, 'visible');
  assert.equal(legend.dataset.wpScaleMode, 'native-hsl');

  // Switching to Topology in template mode with EEG layer checked must show EEG legend even on Topology view!
  sensorDisplaySel.value = 'template';
  templateLayers.hidden = false;
  eegChk.checked = true;
  topoChk.checked = true;
  switchView('topology');
  assert.equal(api.getState().activeLayers.eeg, true);
  assert.equal(api.getState().activeLayers.topology, true);
  assert.equal(legend.dataset.wpEegLegend, 'visible');
  assert.equal(legend.dataset.wpScaleMode, 'template-ramp');
  const cardTextBoth = root.querySelector('#nts-wp-legend-card').textContent;
  assert.match(cardTextBoth, /relative power/i);
  assert.match(cardTextBoth, /winding/i);

  // Unchecking EEG layer while still in EEG view must HIDE EEG legend!
  switchView('eeg');
  eegChk.checked = false;
  topoChk.checked = true;
  bandSel.value = 'beta';
  root.dispatchEvent({ type: 'nts:workspace-template-layers', bubbles: true });
  api.refresh();
  assert.equal(api.getState().activeLayers.eeg, false);
  assert.equal(legend.dataset.wpEegLegend, 'hidden');
  assert.doesNotMatch(root.querySelector('#nts-wp-legend-card').textContent, /relative power/i);

  api.destroy();
  assert.equal(legend.dataset.wpEegLegend, undefined);
  assert.equal(legend.dataset.wpScaleMode, undefined);
});

test('space separation distinguishes reference anatomy, native-space data, registered overlays, and non-spatial Mapper', async () => {
  const mod = await import(modUrl.href);
  const anatomySpec = mod.buildViewPresentationSpec({ view: 'anatomy', registrationState: 'Registration: unverified; overlays disabled.' });
  const nativeSensorSpec = mod.buildViewPresentationSpec({ view: 'eeg', sensorDisplay: 'native' });
  const templateSpec = mod.buildViewPresentationSpec({ view: 'eeg', sensorDisplay: 'template', templateLayers: { eeg: true, topology: false } });
  const registeredOverlaySpec = mod.buildViewPresentationSpec({ view: 'anatomy', overlayMode: 'affine_contract', registrationState: 'Registered contract (not anatomically certified)' });
  const connectomeSpec = mod.buildViewPresentationSpec({ view: 'connectome', threshold: 0.4 });
  const mapperSpec = mod.buildViewPresentationSpec({ view: 'mapper' });

  assert.equal(anatomySpec.spaceKind, 'reference_anatomy');
  assert.match(anatomySpec.spaceBadge, /Reference anatomy/i);
  assert.equal(nativeSensorSpec.spaceKind, 'native_space');
  assert.match(nativeSensorSpec.spaceBadge, /Native-space data/i);
  assert.equal(templateSpec.spaceKind, 'schematic_template');
  assert.match(templateSpec.spaceBadge, /Schematic template/i);
  assert.equal(registeredOverlaySpec.spaceKind, 'declared_transform');
  assert.match(registeredOverlaySpec.spaceBadge, /unverified/i);
  assert.equal(mod.buildViewPresentationSpec({ view: 'mapper', overlayMode: 'affine_contract' }).spaceKind, 'non_spatial_mapper');
  assert.equal(connectomeSpec.spaceKind, 'native_space');
  assert.match(connectomeSpec.spaceBadge, /Native-space data/i);
  assert.equal(mapperSpec.spaceKind, 'non_spatial_mapper');
  assert.match(mapperSpec.spaceBadge, /Non-spatial Mapper/i);

  assert.ok(anatomySpec.sourceProvenance);
  assert.ok(anatomySpec.registrationState);
  assert.ok(connectomeSpec.registrationState);
});

test('desktop inspector resizer adjusts width via keyboard and resets cleanly on destroy', async () => {
  const mod = await import(modUrl.href);
  const { root } = createFakeWorkspaceDom(1440);
  const api = mod.mountWorkstationPolish(root);

  const resizer = root.querySelector('.nts-wp-resizer');
  assert.ok(resizer, 'Expected accessible desktop inspector resizer separator');
  assert.equal(resizer.getAttribute('role'), 'separator');
  assert.equal(resizer.getAttribute('aria-orientation'), 'vertical');

  const initialWidth = api.getState().inspectorWidthPx;
  assert.ok(initialWidth >= 240 && initialWidth <= 460);

  // ArrowLeft expands inspector toward viewport; ArrowRight narrows inspector; Home/End/0 clamp & reset.
  resizer.dispatchEvent({ type: 'keydown', key: 'ArrowLeft' });
  assert.equal(api.getState().inspectorWidthPx, initialWidth + 16);
  assert.equal(root.style.getPropertyValue('--wp-inspector-width'), `${initialWidth + 16}px`);
  resizer.dispatchEvent({ type: 'keydown', key: 'ArrowRight' });
  assert.equal(api.getState().inspectorWidthPx, initialWidth);
  resizer.dispatchEvent({ type: 'keydown', key: 'Home' });
  assert.equal(api.getState().inspectorWidthPx, 240);
  resizer.dispatchEvent({ type: 'keydown', key: 'End' });
  assert.equal(api.getState().inspectorWidthPx, 460);
  resizer.dispatchEvent({ type: 'keydown', key: '0' });
  assert.equal(root.style.getPropertyValue('--wp-inspector-width'), '');

  // Host collapse (.workspace-inspector-closed) updates aria-hidden on resizer cleanly.
  root.classList.add('workspace-inspector-closed');
  api.refresh();
  assert.equal(resizer.getAttribute('aria-hidden'), 'true');
  root.classList.remove('workspace-inspector-closed');
  api.refresh();
  assert.equal(resizer.getAttribute('aria-hidden'), 'false');

  api.destroy();
  assert.equal(root.querySelector('.nts-wp-resizer'), null);
  assert.equal(root.style.getPropertyValue('--wp-inspector-width'), '');
});

test('prefers-reduced-motion media query activates reduced motion even when host button starts unpressed', async () => {
  const mod = await import(modUrl.href);
  const { doc, root, reduceMotionBtn } = createFakeWorkspaceDom(1440);
  let mediaReduce = true;
  doc.defaultView.matchMedia = (q) => ({
    matches: q.includes('prefers-reduced-motion') ? mediaReduce : false,
    media: q,
    addEventListener() {},
    removeEventListener() {},
  });
  const api = mod.mountWorkstationPolish(root);
  assert.equal(root.dataset.wpReducedMotion, 'true');
  // Explicit user toggle off via toolbar button overrides media query cleanly.
  reduceMotionBtn.setAttribute('aria-pressed', 'false');
  reduceMotionBtn.dispatchEvent({ type: 'click', bubbles: true });
  assert.equal(root.dataset.wpReducedMotion, 'false');
  mediaReduce = false;
  api.destroy();
});

test('unverified or stale host state cannot promote a spatial overlay or source', async () => {
  const mod = await import(modUrl.href);
  const { doc, root } = createFakeWorkspaceDom(1440);
  const api = mod.mountWorkstationPolish(root);
  doc.dispatchEvent({ type: 'nts:validated-atlas-selection', detail: {
    available: true, state: { view: 'mapper' }, source: 'stale-source', overlayMode: 'affine_contract',
  } });
  assert.notEqual(api.getState().spaceKind, 'registered_overlay');
  assert.doesNotMatch(root.querySelector('#nts-wp-legend-card').textContent, /stale-source/);
  api.destroy();
});
