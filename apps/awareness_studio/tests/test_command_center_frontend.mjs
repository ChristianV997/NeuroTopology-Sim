import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT_PATH = path.resolve(
  __dirname,
  '..',
  'src',
  'awareness_studio',
  'web',
  'static',
  'command_center.js',
);
const SCRIPT_SOURCE = fs.readFileSync(SCRIPT_PATH, 'utf8');

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function makeResponse(body, { ok = true, status = 200, statusText = 'OK' } = {}) {
  const text = typeof body === 'string' ? body : JSON.stringify(body);
  return {
    ok,
    status,
    statusText,
    async text() {
      return text;
    },
  };
}

function makeElement(id = '', tag = 'div', attrs = {}) {
  const listeners = new Map();
  const classes = new Set();
  const el = {
    id,
    tagName: tag.toUpperCase(),
    value: attrs.value ?? '',
    checked: Boolean(attrs.checked),
    open: false,
    textContent: '',
    _innerHTML: '',
    dataset: {},
    attributes: new Map(),
    _children: [],
    className: '',
    style: {},
    download: '',
    href: '',
    parentElement: null,
    classList: {
      add(...names) { names.forEach((n) => classes.add(n)); },
      remove(...names) { names.forEach((n) => classes.delete(n)); },
      toggle(name, force) {
        const next = force === undefined ? !classes.has(name) : Boolean(force);
        if (next) classes.add(name);
        else classes.delete(name);
        return next;
      },
      contains(name) { return classes.has(name); },
    },
    addEventListener(type, fn) {
      const list = listeners.get(type) || [];
      list.push(fn);
      listeners.set(type, list);
    },
    dispatch(type, event = {}) {
      const ev = {
        target: el,
        defaultPrevented: false,
        propagationStopped: false,
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() { this.propagationStopped = true; },
        ...event,
      };
      for (const fn of listeners.get(type) || []) {
        fn(ev);
      }
      return ev;
    },
    setAttribute(k, v) { this.attributes.set(k, String(v)); },
    getAttribute(k) { return this.attributes.has(k) ? this.attributes.get(k) : null; },
    removeAttribute(k) { this.attributes.delete(k); },
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() {},
    blur() {},
    click() { return el.dispatch('click'); },
    querySelector(sel) { return queryFromList(this._children, sel)[0] || null; },
    querySelectorAll(sel) { return queryFromList(this._children, sel); },
  };
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith('data-')) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      el.dataset[camel] = v;
      el.attributes.set(k, v);
    }
  }
  Object.defineProperty(el, 'innerHTML', {
    get() { return el._innerHTML; },
    set(html) {
      el._innerHTML = String(html);
      el._children = parseInteractiveElements(el._innerHTML);
    },
  });
  return el;
}

function parseInteractiveElements(html) {
  const found = [];
  const re = /<(button|input|select|textarea|a)\b([^>]*)>/gi;
  let m;
  while ((m = re.exec(html)) !== null) {
    const tag = m[1].toLowerCase();
    const rawAttrs = m[2];
    const attrs = {};
    const attrRe = /([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*"([^"]*)"/g;
    let am;
    while ((am = attrRe.exec(rawAttrs)) !== null) {
      attrs[am[1]] = am[2];
    }
    found.push(makeElement(attrs.id || '', tag, attrs));
  }
  return found;
}

function matchesSelector(el, sel) {
  if (sel.startsWith('#')) return el.id === sel.slice(1);
  const dataMatch = /^\[([a-z-]+)(?:="([^"]*)")?\]$/.exec(sel);
  if (dataMatch) {
    const attr = dataMatch[1];
    const val = el.attributes.get(attr);
    return dataMatch[2] === undefined ? val !== undefined : val === dataMatch[2];
  }
  return false;
}

function queryFromList(list, sel) {
  const results = [];
  for (const el of list) {
    if (matchesSelector(el, sel)) results.push(el);
    if (el._children && el._children.length) {
      results.push(...queryFromList(el._children, sel));
    }
  }
  return results;
}

function createHarness(fetchImpl, { initialHash = '#overview' } = {}) {
  const staticEls = new Map();
  const ids = [
    'cc-shell', 'cc-crumb', 'cc-view-title', 'cc-root', 'cc-toast',
    'backend-pill', 'theme-dark', 'theme-light', 'density-compact',
    'density-comfortable', 'btn-focus', 'btn-menu', 'btn-refresh',
    'btn-snapshot', 'btn-backend-url', 'btn-backend-open',
    'backend-dialog', 'backend-form', 'backend-url-input', 'api-key-input',
    'backend-reset', 'preview-dialog', 'preview-title', 'preview-body',
    'btn-palette', 'palette-dialog', 'palette-input', 'palette-list',
  ];
  for (const id of ids) staticEls.set(id, makeElement(id, 'div'));

  const workspaceBtns = ['overview', 'atlas', 'workbench', 'agents', 'graph'].map((ws) =>
    makeElement('', 'button', { 'data-workspace': ws }),
  );
  const downloaded = [];
  const storage = new Map();
  const session = new Map();
  const winListeners = new Map();
  const requests = [];

  const mockStorage = (map) => ({
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  });

  const location = { hash: initialHash, origin: 'http://127.0.0.1:8765' };
  const document = {
    documentElement: makeElement('html', 'html'),
    body: makeElement('body', 'body'),
    getElementById(id) {
      if (staticEls.has(id)) return staticEls.get(id);
      return queryFromList(staticEls.get('cc-root')._children, `#${id}`)[0] || null;
    },
    querySelector(sel) {
      if (sel.startsWith('#')) return this.getElementById(sel.slice(1));
      const all = this.querySelectorAll(sel);
      return all[0] || null;
    },
    querySelectorAll(sel) {
      if (sel === '[data-workspace]') return workspaceBtns;
      const fromStatic = [...staticEls.values()].filter((e) => matchesSelector(e, sel));
      const fromRoot = queryFromList(staticEls.get('cc-root')._children, sel);
      const fromPalette = queryFromList(staticEls.get('palette-list')._children, sel);
      return [...fromStatic, ...fromRoot, ...fromPalette];
    },
    createElement(tag) {
      const el = makeElement('', tag);
      if (tag === 'a') {
        el.click = () => { downloaded.push({ download: el.download, href: el.href }); };
      }
      return el;
    },
  };

  const windowObj = {
    location,
    history: {
      replaceState(_state, _title, nextHash) {
        location.hash = nextHash;
      },
    },
    addEventListener(type, fn) {
      const list = winListeners.get(type) || [];
      list.push(fn);
      winListeners.set(type, list);
    },
    dispatch(type, event = {}) {
      const ev = {
        defaultPrevented: false,
        propagationStopped: false,
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() { this.propagationStopped = true; },
        ...event,
      };
      for (const fn of winListeners.get(type) || []) {
        fn(ev);
      }
      return ev;
    },
    matchMedia: () => ({ matches: false }),
    postMessage() {},
  };

  const wrappedFetch = async (url, options = {}) => {
    const method = (options.method || 'GET').toUpperCase();
    requests.push({ url: String(url), method, options });
    return fetchImpl(String(url), { ...options, method });
  };

  class MockURL extends URL {
    static createObjectURL() { return 'blob:mock'; }
    static revokeObjectURL() {}
  }

  const sandbox = {
    window: windowObj,
    document,
    localStorage: mockStorage(storage),
    sessionStorage: mockStorage(session),
    fetch: wrappedFetch,
    URL: MockURL,
    URLSearchParams,
    Blob,
    console,
    Date,
    Math,
    JSON,
    Number,
    String,
    Array,
    Object,
    Set,
    Map,
    Promise,
    Error,
    RegExp,
    parseInt,
    parseFloat,
    isFinite,
    encodeURIComponent,
    setTimeout: (fn) => { fn(); return 0; },
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
  };

  vm.runInNewContext(SCRIPT_SOURCE, sandbox, { filename: 'command_center.js' });

  return {
    document,
    window: windowObj,
    location,
    requests,
    downloaded,
    get(id) { return document.getElementById(id); },
    async clickWorkspace(ws) {
      const btn = workspaceBtns.find((b) => b.dataset.workspace === ws);
      assert.ok(btn, `workspace button ${ws} exists`);
      await btn.click();
    },
    async flush(turns = 4) {
      for (let i = 0; i < turns; i += 1) {
        await new Promise((resolve) => setImmediate(resolve));
      }
    },
    assertNoWrites() {
      for (const req of requests) {
        assert.ok(
          !['PUT', 'DELETE', 'PATCH'].includes(req.method),
          `unexpected write method ${req.method} to ${req.url}`,
        );
        assert.ok(!req.url.includes('allow_write=true'), `unexpected allow_write=true: ${req.url}`);
        assert.ok(!req.url.includes('dry_run=false'), `unexpected dry_run=false: ${req.url}`);
      }
    },
  };
}

function baseOverview(overrides = {}) {
  return {
    schema_version: 'command-center-overview/v2',
    health: { status: 'ok', version: '0.3.0', backend: 'bm25', tools_enabled: false, auth_enabled: false },
    data_mode: 'unavailable',
    command_center_status: { ok: true, data_mode: 'unavailable', real_results: { status: 'unavailable' } },
    command_center_registry: {},
    research_ops: { counts: { simulation_reports: 2, output_artifacts: 4, rag_artifacts: 1 }, artifact_groups: [], simulations: [] },
    recent_runs: [],
    visualizers: [
      { id: 'holo-atlas', label: 'Holo-atlas (combined 3D)', route: '/holo-atlas', description: '3D', available: true, data_ready: false, data_hint: 'no outputs' },
    ],
    claim_scope: 'research_operations_inventory_not_clinical_or_physical_proof',
    scientific_pass: false,
    ...overrides,
  };
}

test('missing integration fields render UNKNOWN rather than OFFLINE, and configured/unavailable follow backend contract', async () => {
  const hMissing = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse(baseOverview());
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25', version: '0.3.0' });
    throw new Error(`unexpected ${url}`);
  });
  await hMissing.flush();
  await hMissing.clickWorkspace('agents');
  const htmlMissing = hMissing.get('cc-root').innerHTML;
  assert.match(htmlMissing, /<span class="k">Airtable<\/span>\s*<span class="v"[^>]*>UNKNOWN<\/span>/);
  assert.match(htmlMissing, /<span class="k">Linear<\/span>\s*<span class="v"[^>]*>UNKNOWN<\/span>/);
  assert.match(htmlMissing, /<span class="k">Chat Tools<\/span>\s*<span class="v"[^>]*>UNKNOWN<\/span>/);
  assert.doesNotMatch(htmlMissing, />OFFLINE</);
  hMissing.assertNoWrites();

  const hConfigured = createHarness(async (url) => {
    if (url === '/command-center/overview') {
      return makeResponse(baseOverview({
        integrations: {
          airtable: { enabled: false, api_key_set: true, base_id_set: true },
          linear_configured: true,
          tools_enabled: true,
          tools_allowlist: ['tool_a', 'tool_b'],
        },
      }));
    }
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25', version: '0.3.0' });
    throw new Error(`unexpected ${url}`);
  });
  await hConfigured.flush();
  await hConfigured.clickWorkspace('agents');
  const htmlCfg = hConfigured.get('cc-root').innerHTML;
  assert.match(htmlCfg, /<span class="k">Airtable<\/span>\s*<span class="v"[^>]*>CONFIGURED<\/span>/);
  assert.match(htmlCfg, /Credentials set · AIRTABLE_ENABLED=false · allow_write=false/);
  assert.match(htmlCfg, /<span class="k">Linear<\/span>\s*<span class="v"[^>]*>CONFIGURED<\/span>/);
  assert.match(htmlCfg, /<span class="k">Chat Tools<\/span>\s*<span class="v"[^>]*>CONFIGURED<\/span>/);
  assert.match(htmlCfg, /2 allowlisted/);
  hConfigured.assertNoWrites();

  const hUnavail = createHarness(async (url) => {
    if (url === '/command-center/overview') {
      return makeResponse(baseOverview({
        integrations: {
          airtable: { enabled: false, api_key_set: false, base_id_set: true },
          linear_configured: false,
          tools_enabled: false,
          tools_allowlist: [],
        },
      }));
    }
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25', version: '0.3.0' });
    throw new Error(`unexpected ${url}`);
  });
  await hUnavail.flush();
  await hUnavail.clickWorkspace('agents');
  const htmlUnavail = hUnavail.get('cc-root').innerHTML;
  assert.match(htmlUnavail, /<span class="k">Airtable<\/span>\s*<span class="v"[^>]*>UNAVAILABLE<\/span>/);
  assert.match(htmlUnavail, /<span class="k">Linear<\/span>\s*<span class="v"[^>]*>UNAVAILABLE<\/span>/);
  assert.match(htmlUnavail, /<span class="k">Chat Tools<\/span>\s*<span class="v"[^>]*>UNAVAILABLE<\/span>/);
  hUnavail.assertNoWrites();
});

test('API failures surface truthful readiness, overview, graph (no retry loop), tools, and airtable error states', async () => {
  // Overview 500
  const hOvErr = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse({ detail: 'boom' }, { ok: false, status: 500, statusText: 'Server Error' });
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true });
    throw new Error(`unexpected ${url}`);
  });
  await hOvErr.flush();
  assert.match(hOvErr.get('backend-pill').innerHTML, /BACKEND UNAVAILABLE/);
  assert.match(hOvErr.get('cc-root').innerHTML, /Could not reach Command Centre API/);
  // Navigating to another overview-dependent workspace while the backend is
  // down must sync the shell title and keep failing closed, not leave the
  // previous workspace claimed as current.
  await hOvErr.clickWorkspace('workbench');
  assert.equal(hOvErr.get('cc-view-title').textContent, 'Signal Reader & Topology Sandbox');
  assert.match(hOvErr.get('cc-root').innerHTML, /Could not reach Command Centre API/);

  // /ready 503
  const hReady503 = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse(baseOverview());
    if (url === '/ready') return makeResponse({ ready: false, missing_assets: ['command_center.js'] }, { ok: false, status: 503, statusText: 'Unavailable' });
    throw new Error(`unexpected ${url}`);
  });
  await hReady503.flush();
  assert.match(hReady503.get('backend-pill').innerHTML, /DEGRADED · NOT READY/);
  assert.match(hReady503.get('cc-root').innerHTML, /NOT READY/);

  // /ready 404 -> UNKNOWN (not NOT READY)
  const hReady404 = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse(baseOverview());
    if (url === '/ready') return makeResponse('not found', { ok: false, status: 404, statusText: 'Not Found' });
    throw new Error(`unexpected ${url}`);
  });
  await hReady404.flush();
  assert.match(hReady404.get('backend-pill').innerHTML, /BACKEND ONLINE · INVENTORY ONLY/);
  assert.match(hReady404.get('cc-root').innerHTML, /Readiness probe[\s\S]*UNKNOWN/);

  // Graph 503 must not loop, plus tools/airtable 500
  let graphCalls = 0;
  const hSub = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse(baseOverview());
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25' });
    if (url === '/research-ops/graph') {
      graphCalls += 1;
      return makeResponse({ detail: 'graph down' }, { ok: false, status: 503, statusText: 'Unavailable' });
    }
    if (url === '/tools/list') return makeResponse({ detail: 'tools err' }, { ok: false, status: 500, statusText: 'Server Error' });
    if (url === '/airtable/sync/runs?allow_write=false') return makeResponse({ detail: 'airtable err' }, { ok: false, status: 500, statusText: 'Server Error' });
    throw new Error(`unexpected ${url}`);
  });
  await hSub.flush();
  await hSub.clickWorkspace('graph');
  await hSub.flush();
  assert.equal(graphCalls, 1, 'failed graph load must not loop');
  assert.match(hSub.get('cc-root').innerHTML, /Concept graph unavailable/);
  assert.ok(hSub.get('btn-retry-graph'));

  await hSub.clickWorkspace('agents');
  await hSub.get('btn-load-tools').click();
  await hSub.flush();
  assert.match(hSub.get('cc-root').innerHTML, /Tool list unavailable/);
  assert.match(hSub.get('cc-root').innerHTML, /Loaded Tool Specs<\/span>\s*<span class="v tabular">UNAVAILABLE<\/span>/);

  await hSub.get('btn-airtable-dry').click();
  await hSub.flush();
  assert.match(hSub.get('cc-root').innerHTML, /Airtable dry-run unavailable/);
  hSub.assertNoWrites();
});

test('stale out-of-order responses are discarded for overview and synthetic workbench', async () => {
  const ov1 = deferred();
  const ov2 = deferred();
  let ovCount = 0;
  const hOv = createHarness((url) => {
    if (url === '/command-center/overview') {
      ovCount += 1;
      return ovCount === 1 ? ov1.promise : ov2.promise;
    }
    if (url === '/ready') return Promise.resolve(makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25' }));
    throw new Error(`unexpected ${url}`);
  });
  await hOv.get('btn-refresh').click();
  ov2.resolve(makeResponse(baseOverview({ health: { status: 'ok', version: '2.0-new', backend: 'bm25', tools_enabled: false, auth_enabled: false } })));
  await hOv.flush();
  assert.match(hOv.get('cc-root').innerHTML, /2\.0-new/);
  ov1.resolve(makeResponse(baseOverview({ health: { status: 'ok', version: '1.0-stale', backend: 'bm25', tools_enabled: false, auth_enabled: false } })));
  await hOv.flush();
  assert.match(hOv.get('cc-root').innerHTML, /2\.0-new/);
  assert.doesNotMatch(hOv.get('cc-root').innerHTML, /1\.0-stale/);

  const syn1 = deferred();
  const syn2 = deferred();
  let synCount = 0;
  const hSyn = createHarness((url) => {
    if (url === '/command-center/overview') return Promise.resolve(makeResponse(baseOverview()));
    if (url === '/ready') return Promise.resolve(makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25' }));
    if (url.startsWith('/command-center/workbench/synthetic?')) {
      synCount += 1;
      return synCount === 1 ? syn1.promise : syn2.promise;
    }
    throw new Error(`unexpected ${url}`);
  });
  await hSyn.flush();
  await hSyn.clickWorkspace('workbench');
  const originalSynth = {
    params_sha256_prefix: undefined,
    disclaimer: 'SYNTHETIC_ONLY',
    primary: {
      n_samples: 8,
      channels: [{ id: 'FP1-F7', samples: [0, 1, 0, -1, 0, 1, 0, -1] }],
      persistence_diagram: [],
      proxies: { betti_0_proxy: 1, betti_1_proxy: 0, betti_2_proxy: 0, r_proxy: 0.5, q_net_proxy: 0.1, q_abs_proxy: 0.2 },
    },
  };
  syn1.resolve(makeResponse(originalSynth));
  await hSyn.flush();
  assert.ok(hSyn.get('btn-synth-download'));
  hSyn.get('btn-synth-download').click();
  assert.equal(hSyn.downloaded[0].download, 'nts_synthetic_workbench_unknown.json');

  const r1 = deferred();
  const r2 = deferred();
  let rCall = 0;
  const hRetryRace = createHarness((url) => {
    if (url === '/command-center/overview') return Promise.resolve(makeResponse(baseOverview()));
    if (url === '/ready') return Promise.resolve(makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25' }));
    if (url.startsWith('/command-center/workbench/synthetic?')) {
      rCall += 1;
      if (rCall === 1) return Promise.resolve(makeResponse({ detail: 'init fail' }, { ok: false, status: 503 }));
      return rCall === 2 ? r1.promise : r2.promise;
    }
    throw new Error(`unexpected ${url}`);
  });
  await hRetryRace.flush();
  await hRetryRace.clickWorkspace('workbench');
  await hRetryRace.flush();
  const retryBtn = hRetryRace.get('btn-retry-synth');
  assert.ok(retryBtn);
  retryBtn.click();
  retryBtn.click();
  r2.resolve(makeResponse({ ...originalSynth, params_sha256_prefix: 'new_sha', disclaimer: 'NEW_SYNTH_MARKER' }));
  await hRetryRace.flush();
  assert.match(hRetryRace.get('cc-root').innerHTML, /NEW_SYNTH_MARKER/);
  r1.resolve(makeResponse({ ...originalSynth, params_sha256_prefix: 'old_sha', disclaimer: 'STALE_SYNTH_MARKER' }));
  await hRetryRace.flush();
  assert.match(hRetryRace.get('cc-root').innerHTML, /NEW_SYNTH_MARKER/);
  assert.doesNotMatch(hRetryRace.get('cc-root').innerHTML, /STALE_SYNTH_MARKER/);
  hRetryRace.assertNoWrites();
});

test('palette keyboard navigation handles Ctrl+K, ArrowDown/Up, workbench keyword, Enter close, and reopen guard', async () => {
  const h = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse(baseOverview());
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25' });
    if (url.startsWith('/command-center/workbench/synthetic?')) {
      return makeResponse({
        params_sha256_prefix: 'abc123',
        disclaimer: 'SYNTHETIC_ONLY',
        primary: {
          n_samples: 8,
          channels: [{ id: 'FP1-F7', samples: [0, 1, 0, -1, 0, 1, 0, -1] }],
          persistence_diagram: [],
          proxies: { betti_0_proxy: 1, betti_1_proxy: 0, betti_2_proxy: 0, r_proxy: 0.5, q_net_proxy: 0.1, q_abs_proxy: 0.2 },
        },
      });
    }
    throw new Error(`unexpected ${url}`);
  });
  await h.flush();

  await h.window.dispatch('keydown', { key: 'k', ctrlKey: true });
  assert.equal(h.get('palette-dialog').open, true);

  // ArrowDown / ArrowUp wraps active option cleanly
  await h.get('palette-input').dispatch('keydown', { key: 'ArrowDown' });
  assert.match(h.get('palette-list').innerHTML, /palette-item active[\s\S]*Brain Atlas/);
  await h.get('palette-input').dispatch('keydown', { key: 'ArrowUp' });
  assert.match(h.get('palette-list').innerHTML, /palette-item active[\s\S]*Overview/);

  // Filter workbench and press Enter -> navigates & closes, immediate reopen suppressed
  h.get('palette-input').value = 'workbench';
  await h.get('palette-input').dispatch('input');
  assert.match(h.get('palette-list').innerHTML, /Signal &amp; Topology Sandbox/);
  await h.get('palette-input').dispatch('keydown', { key: 'Enter' });
  assert.equal(h.get('palette-dialog').open, false);
  assert.equal(h.location.hash, '#workbench');
  await h.get('btn-palette').click();
  assert.equal(h.get('palette-dialog').open, false);
  h.assertNoWrites();
});

test('dry-run buttons only issue allow_write=false and dry_run=true POST requests', async () => {
  const h = createHarness(async (url) => {
    if (url === '/command-center/overview') return makeResponse(baseOverview());
    if (url === '/ready') return makeResponse({ ready: true, static_assets_ready: true, backend: 'bm25' });
    if (url === '/airtable/sync/runs?allow_write=false') {
      return makeResponse({ total: 0, created: 0, updated: 0, skipped: 0, errors: [], dry_run: true, planned: [] });
    }
    if (url === '/cmd/orchestrate?dry_run=true') {
      return makeResponse({ run_id: 'dry-run-1' });
    }
    throw new Error(`unexpected ${url}`);
  });
  await h.flush();
  await h.clickWorkspace('agents');
  await h.get('btn-airtable-dry').click();
  await h.flush();
  await h.get('btn-run-dry').click();
  await h.flush();
  assert.ok(h.requests.some((r) => r.method === 'POST' && r.url === '/airtable/sync/runs?allow_write=false'));
  assert.ok(h.requests.some((r) => r.method === 'POST' && r.url === '/cmd/orchestrate?dry_run=true'));
  h.assertNoWrites();
});
