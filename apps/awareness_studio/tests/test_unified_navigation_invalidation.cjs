const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function setup() {
  const events = {}, messages = [], elements = new Map();
  function element(id) {
    if (elements.has(id)) return elements.get(id);
    const e = {
      id, value: '', textContent: '', hidden: false, style: {}, dataset: {}, options: [], listeners: {},
      contentWindow: {postMessage: m => messages.push(m)},
      addEventListener(t, f) { this.listeners[t] = f; },
      replaceChildren() { this.options = []; this.textContent = ''; },
      add(o) { this.options.push(o); },
      getAttribute(k) { return this[k]; },
      querySelector() { return {checked:false}; },
      set src(v) { this._src = v; }, get src() { return this._src; },
      dispatchEvent(ev) { this.listeners[ev.type]?.(ev); }
    };
    elements.set(id, e);
    return e;
  }
  const buttons = ['anatomy', 'eeg', 'connectome', 'topology', 'mapper'].map(view => ({
    dataset: {view}, setAttribute() {}, addEventListener(t, f) { this.click = f; }
  }));
  const doc = {
    documentElement: {dataset: {}}, getElementById: element,
    querySelectorAll: selector => selector === '[data-view]' ? buttons : [],
    querySelector: () => element('workspace'),
    addEventListener: (t, f) => events['document:' + t] = f,
    dispatchEvent: e => messages.push(e.detail), createElement: () => ({append() {}})
  };
  const src = fs.readFileSync(require.resolve('../src/awareness_studio/web/static/unified_spatial.mjs'), 'utf8')
    .replace(/^import .*;\r?\n/gm, '');
  vm.runInNewContext(src, {
    document: doc, window: {addEventListener: (t, f) => events[t] = f},
    location: {origin: 'http://local'}, setTimeout: () => 1, clearTimeout() {},
    Option: function(label, value) { this.value = value; this.label = label; },
    CustomEvent: function(t, o) { this.detail = o.detail; }, Event: function(t) { this.type = t; },
    boundParcelSelection: () => false,
    mountWorkspaceLayout: () => ({setView: async () => true}),
    mountUnifiedReference: async () => ({status:'ABSTAIN',reason:'synthetic legacy fallback'}),
    mountUnifiedConnectome: async () => ({status:'ABSTAIN',reason:'synthetic legacy fallback'}),
    mountNativeVolume: () => ({}),
    mountTriplanarNativeVolume: () => ({}),
    mountWorkstationPolish: () => ({refresh() {}}),
    matchesConfiguredConnectome: () => false,
    createSpatialEvidenceTransport: () => ({}),
    mountNativeSensorScene: () => ({hide() {}}),
    mountTemplateScene: async () => ({status:'ABSTAIN',reason:'synthetic legacy fallback'})
  });
  const receive = m => events.message({origin: 'http://local', source: element('data-frame').contentWindow,
    data: {namespace: 'nts-atlas', navigationId: Number(new URL(element('data-frame').src, 'http://local').searchParams.get('navigation')), ...m}});
  return {element, buttons, receive, messages};
}

test('band changes invalidate old values immediately and reject late replies', async () => {
  const {element, buttons, receive, messages} = setup();
  buttons[1].click();
  await new Promise(setImmediate);
  receive({frame: 'data', type: 'ready', subjects: {eeg: ['sub-1']}, availableViews: ['eeg', 'mapper']});
  const first = messages.filter(x => x?.type === 'configure').at(-1).state;
  receive({frame: 'data', type: 'state', state: first, available: true, values: []});
  element('measurements').textContent = 'old values';
  element('frame-detail').textContent = 'old provenance';
  element('band').value = 'beta';
  element('band').dispatchEvent({type: 'change'});
  assert.equal(element('measurements').textContent, '');
  assert.equal(element('frame-detail').textContent, 'Loading selected view…');
  assert.equal(messages.filter(x => x?.type === 'state' && x.available === false).at(-1).state.band, 'beta');
  receive({frame: 'data', type: 'state', state: first, available: true, values: []});
  assert.notEqual(element('status').textContent, 'Dataset view ready.');
  const next = messages.filter(x => x?.type === 'configure').at(-1).state;
  receive({frame: 'data', type: 'state', state: next, available: true, values: []});
  assert.equal(element('status').textContent, 'Dataset view ready.');
  buttons[4].click();
  assert.notEqual(element('status').textContent, 'Dataset view ready.');
});

test('old documents cannot change readiness or fail the current navigation', async () => {
  const {element, buttons, receive, messages} = setup();
  buttons[1].click();
  await new Promise(setImmediate);
  const first = Number(new URL(element('data-frame').src, 'http://local').searchParams.get('navigation'));
  buttons[2].click();
  await new Promise(setImmediate); // Native connectome may abstain before legacy navigation.
  buttons[1].click();
  await new Promise(setImmediate);
  const current = Number(new URL(element('data-frame').src, 'http://local').searchParams.get('navigation'));
  assert.notEqual(first, current);
  const before = messages.filter(m => m?.type === 'configure').length;
  receive({frame:'data', type:'ready', navigationId:first, subjects:{eeg:['stale']}, availableViews:['eeg']});
  receive({frame:'data', type:'error', navigationId:first, fatal:true, message:'stale failure'});
  assert.equal(messages.filter(m => m?.type === 'configure').length, before);
  assert.notEqual(element('status').textContent, 'stale failure');
  receive({frame:'data', type:'ready', navigationId:current, subjects:{eeg:['current']}, availableViews:['eeg']});
  assert.equal(messages.filter(m => m?.type === 'configure').at(-1).state.subject, 'current');
});
