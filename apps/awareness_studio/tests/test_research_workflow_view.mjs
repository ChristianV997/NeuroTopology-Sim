import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const staticDir = new URL('../src/awareness_studio/web/static/', import.meta.url);
const read = name => readFile(new URL(name, staticDir), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

// Minimal DOM for the APIs used by the view. Text is stored as text, never parsed.
class Element {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.attributes = {};
    this.listeners = new Map();
    this.dataset = {};
    this.classList = { add: name => { this.className = (this.className || '') + ' ' + name; } };
    this.textContent = '';
  }
  append(...nodes) {
    for (const node of nodes) {
      node.parent = this;
      this.children.push(node);
    }
  }
  replaceChildren(...nodes) {
    for (const child of this.children) child.parent = null;
    this.children = [];
    this.textContent = '';
    this.append(...nodes);
  }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  removeAttribute(key) { delete this.attributes[key]; }
  addEventListener(key, fn) { this.listeners.set(key, fn); }
  removeEventListener(key, fn) {
    if (this.listeners.get(key) === fn) this.listeners.delete(key);
  }
  remove() {
    if (this.parent) this.parent.children = this.parent.children.filter(n => n !== this);
    this.parent = null;
  }
  click() { return this.listeners.get('click')?.(); }
  all() { return [this, ...this.children.flatMap(n => n.all())]; }
  text() { return this.textContent + this.children.map(n => n.text()).join(' '); }
  byClass(cls) { return this.all().find(n => n.className === cls); }
}

async function setup() {
  const document = { createElement: tag => new Element(tag) };
  const context = vm.createContext({ document, AbortController });
  context.window = context;
  vm.runInContext(await read('research_workflow_view.js'), context);
  return { mount: context.NTSResearchWorkflowView.mount, root: new Element('root') };
}

function payload() {
  return {
    schema_version: 'nts-research-workflow-ui/v1', standing: 'HOLD / CONDITIONAL',
    scientific_pass: false, asankhata_firewall_intact: true, numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
    stages: [{ id: 'prepare', label: 'Prepare', description: 'Inputs' }],
    lanes: [{ id: 'hcp', label: 'HCP', kind: 'protocol', status: 'NOT_IN_CHECKOUT',
      description: 'Review inputs', requirements: ['tools/hcp'], stage: 'prepare' }],
    gates: [{ id: 'science', label: 'Science', status: 'HOLD', detail: 'Not validated' }],
  };
}

test('command center loads and disposes the workflow view', async () => {
  const html = await read('command_center.html');
  assert.ok(html.indexOf('/static/research_workflow_view.js') >= 0);
  assert.ok(html.indexOf('/static/research_workflow_view.js') < html.indexOf('/static/command_center.js'));
  assert.match(html, /data-workspace="research-workflow"/);
  assert.match(html, /\/static\/research_workflow_view\.css/);
  const controller = await read('command_center.js');
  assert.match(controller, /NTSResearchWorkflowView\.mount/);
  assert.match(controller, /workflowCleanup\s*\(/);
});

test('renders hostile labels as text and keeps evidence boundaries visible', async () => {
  const { mount, root } = await setup();
  const data = payload();
  const hostile = '<img src=x onerror=alert(1)>';
  data.lanes[0].label = hostile;
  data.gates[0].detail = hostile;
  const cleanup = mount(root, { fetchJson: async () => data });
  await flush();
  assert.ok(root.text().includes(hostile));
  assert.ok(!root.all().some(n => n.tag === 'img'));
  assert.match(root.text(), /Code presence describes the checkout only/);
  assert.match(root.text(), /Six distinct measurement surfaces/);
  cleanup();
  assert.equal(root.children.length, 0);
});

test('invalid contract fails closed and refresh can recover', async () => {
  const { mount, root } = await setup();
  let calls = 0;
  const cleanup = mount(root, { fetchJson: async path => {
    assert.equal(path, '/command-center/research-workflow');
    return ++calls === 1 ? { ...payload(), scientific_pass: true } : payload();
  } });
  await flush();
  assert.match(root.byClass('nw-message').textContent, /unavailable or incompatible/);
  await root.byClass('nw-refresh').click();
  assert.match(root.byClass('nw-message').textContent, /Catalogue loaded/);
  assert.equal(calls, 2);
  cleanup();
});

test('cleanup aborts pending requests and ignores late responses', async () => {
  const { mount, root } = await setup();
  let resolve, signal;
  const pending = new Promise(r => { resolve = r; });
  const cleanup = mount(root, { fetchJson: (_, options) => {
    signal = options.signal;
    return pending;
  } });
  const refresh = root.byClass('nw-refresh');
  cleanup();
  assert.equal(signal.aborted, true);
  assert.equal(refresh.listeners.size, 0);
  resolve(payload());
  await flush();
  assert.equal(root.children.length, 0);
});

test('superseded refresh cannot overwrite newer catalogue', async () => {
  const { mount, root } = await setup();
  let resolveOld, calls = 0;
  const cleanup = mount(root, { fetchJson: () => ++calls === 1
    ? new Promise(r => { resolveOld = r; }) : Promise.resolve(payload()) });
  await root.byClass('nw-refresh').click();
  resolveOld({ ...payload(), scientific_pass: true });
  await flush();
  assert.match(root.byClass('nw-message').textContent, /Catalogue loaded/);
  cleanup();
});

test('stage controls filter lanes and expose selection to assistive technology', async () => {
  const { mount, root } = await setup();
  const data = payload();
  data.stages.push({ id: 'review', label: 'Review', description: 'Outputs' });
  data.lanes.push({ ...data.lanes[0], id: 'report', stage: 'review' });
  const cleanup = mount(root, { fetchJson: async () => data });
  await flush();
  const stages = root.byClass('nw-stages').children;
  const review = stages.find(b => b.dataset.stage === 'review' || b.text().includes('Review'));
  const prepare = stages.find(b => b.dataset.stage === 'prepare' || b.text().includes('Prepare'));
  assert.ok(review && prepare);
  review.click();
  assert.equal(review.attributes['aria-pressed'], 'true');
  assert.match(root.byClass('nw-count').textContent, /1 of 2/);
  prepare.click();
  assert.match(root.byClass('nw-count').textContent, /1 of 2/);
  cleanup();
});

