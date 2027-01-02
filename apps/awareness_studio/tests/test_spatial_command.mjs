import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_command.js', import.meta.url), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));
function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.events = new Map(); this.textContent = ''; this.style = {}; }
  append(...nodes) { for (const n of nodes) { n.parent = this; this.children.push(n); } }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(k, fn) { this.events.set(k, fn); }
  click() { if (!this.disabled) this.events.get('click')?.(); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(n => n !== this); }
  get firstChild() { return this.children[0]; }
  get lastChild() { return this.children.at(-1); }
  all() { return [this, ...this.children.flatMap(n => n.all())]; }
}
const valid = label => ({
  schema_version: 'nts-research-workflow-ui/v1', standing: 'HOLD / CONDITIONAL',
  scientific_pass: false, asankhata_firewall_intact: true, numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  lanes: [{ id: 'fixture', label, stage: 'prepare', status: 'CODE_PRESENT', description: 'Synthetic fixture' }]
});
function fixture(xr = {}) {
  const window = { NTSSpatialXR: { supported: async () => true, ...xr } };
  const document = { createElement: tag => new Element(tag) };
  vm.runInNewContext(source, { window, document, AbortController });
  const root = new Element('root'), requests = [];
  const cleanup = window.NTSSpatialCommand.mount(root, {
    fetchJson(path, options) { const d = deferred(); requests.push({ ...d, path, options }); return d.promise; },
    navigate() {}
  });
  const button = label => root.all().find(n => n.tag === 'button' && n.textContent === label);
  const hasText = s => root.all().some(n => n.textContent.includes(s));
  return { root, requests, cleanup, button, hasText };
}

test('late VR startup is ended after unmount; rejected end does not resurrect UI', async () => {
  const start = deferred(); let ends = 0;
  const f = fixture({ start: () => start.promise });
  await flush();
  f.button('Enter VR').click();
  assert.equal(f.button('Workflow').disabled, true);
  f.cleanup();
  start.resolve({ end: async () => { ends++; throw new Error('already ended'); } });
  await flush();
  assert.equal(ends, 1);
  assert.equal(f.root.children.length, 0);
});

test('VR rejection unlocks mode controls; pending session prevents switching', async () => {
  const start = deferred(); let options;
  const f = fixture({ start: opts => { options = opts; return start.promise; } });
  await flush();
  f.button('Enter VR').click();
  assert.equal(f.button('Workflow').disabled, true);
  assert.equal(f.button('Synthetic connectome').disabled, true);
  start.reject(new Error('declined'));
  await flush();
  assert.equal(f.button('Workflow').disabled, false);
  assert.ok(f.hasText('VR session unavailable or declined'));
  f.cleanup();
});

test('active VR keeps mode locked until end', async () => {
  const start = deferred(); let options;
  const f = fixture({ start: opts => { options = opts; return start.promise; } });
  await flush();
  f.button('Enter VR').click();
  start.resolve({ end: async () => {} });
  await flush();
  assert.equal(f.button('Workflow').disabled, true);
  options.onEnd();
  assert.equal(f.button('Workflow').disabled, false);
  f.cleanup();
});

test('inventory ignores stale responses and fails closed on latest failure', async () => {
  const f = fixture();
  assert.equal(f.requests[0].path, '/command-center/research-workflow');
  f.button('Refresh inventory').click();
  assert.equal(f.requests[0].options.signal.aborted, true);
  f.requests[1].resolve(valid('Current lane'));
  await flush();
  assert.ok(f.hasText('Current lane'));
  f.requests[0].resolve(valid('Stale lane'));
  await flush();
  assert.equal(f.hasText('Stale lane'), false);
  assert.ok(f.hasText('Current lane'));
  f.button('Refresh inventory').click();
  f.requests[2].reject(new Error('offline'));
  await flush();
  assert.equal(f.hasText('Current lane'), false);
  assert.ok(f.hasText('Inventory unavailable'));
  f.cleanup();
});

test('invalid inventory and late completion after cleanup cannot populate view', async () => {
  const f = fixture();
  f.requests[0].resolve({ ...valid('Invalid lane'), scientific_pass: true });
  await flush();
  assert.equal(f.hasText('Invalid lane'), false);
  f.button('Refresh inventory').click();
  f.cleanup();
  assert.equal(f.requests[1].options.signal.aborted, true);
  f.requests[1].resolve(valid('After cleanup'));
  await flush();
  assert.equal(f.root.children.length, 0);
});

test('unknown stages, duplicate identities and empty inventories fail closed', async () => {
  for (const lanes of [[], [{ id: 'x', label: 'X', stage: 'unknown', status: 'CODE_PRESENT' }],
    [{ id: 'x', label: 'X', stage: 'prepare', status: 'CODE_PRESENT' },
     { id: 'x', label: 'Y', stage: 'compare', status: 'CODE_PRESENT' }]]) {
    const f = fixture();
    f.requests[0].resolve({ ...valid('invalid'), lanes });
    await flush();
    assert.ok(f.hasText('Inventory unavailable'));
    f.cleanup();
  }
});
