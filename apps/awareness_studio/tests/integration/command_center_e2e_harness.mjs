// End-to-end CDP browser harness for the REAL NeuroTopology-Sim FastAPI Command Centre.
// Complements (does not duplicate) apps/awareness_studio/tests/spatial_browser_smoke.mjs,
// which runs against a mock Node HTTP server.
//
// Requires Node >= 22 (built-in WebSocket) and a local Chromium/Chrome/Edge executable.
// Zero external npm dependencies; all non-loopback requests are aborted cleanly.

import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';

function parseArgs(argv) {
  const opts = {
    baseUrl: '',
    browserBin: process.env.NTS_E2E_BROWSER_BIN || process.env.CHROME_BIN || '',
    fixtureMode: 'empty',
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--fixture-mode') opts.fixtureMode = argv[++i] || 'empty';
    else if (a === '--report-out') opts.reportOut = argv[++i] || '';
    else if (a === '--screenshots-dir') opts.screenshotsDir = argv[++i] || '';
  }
  return opts;
}

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

const validWorkflow = (label, extra = {}) => ({
  schema_version: 'nts-research-workflow-ui/v1',
  standing: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  stages: [
    { id: 'prepare', label: 'Prepare', description: 'Review inputs and provenance.' },
    { id: 'compare', label: 'Compare', description: 'Run approved comparisons separately.' },
    { id: 'review', label: 'Review', description: 'Inspect outputs and limitations.' },
  ],
  lanes: [
    {
      id: 'fixture-lane-1',
      label,
      kind: 'workflow',
      stage: 'prepare',
      status: 'CODE_PRESENT',
      description: 'Synthetic E2E lane fixture.',
      requirements: ['tools/synthetic_marker.py'],
    },
    {
      id: 'fixture-lane-2',
      label: 'Compare fixture',
      kind: 'workflow',
      stage: 'compare',
      status: 'NOT_IN_CHECKOUT',
      description: 'Synthetic compare lane fixture.',
      requirements: ['tools/compare_marker.py'],
    },
  ],
  gates: [
    {
      id: 'execution',
      label: 'Execution',
      status: 'NOT_ASSESSED',
      detail: 'Code presence does not establish execution.',
    },
  ],
  ...extra,
});

function isLoopback(urlStr) {
  try {
    const u = new URL(urlStr);
    return u.protocol === 'data:' || u.protocol === 'blob:' || u.protocol === 'about:' ||
      u.hostname === '127.0.0.1' || u.hostname === 'localhost' || u.hostname === '[::1]';
  } catch {
    return true;
  }
}

function fulfillJson(payload, status = 200) {
  const body = typeof payload === 'string' ? payload : JSON.stringify(payload);
  return {
    responseCode: status,
    responseHeaders: [
      { name: 'Content-Type', value: 'application/json; charset=utf-8' },
      { name: 'Cache-Control', value: 'no-store' },
    ],
    body: Buffer.from(body, 'utf8').toString('base64'),
  };
}

function launchBrowser(browserBin, profileDir) {
  const args = [
    '--headless=new',
    '--remote-debugging-port=0',
    `--user-data-dir=${profileDir}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-networking',
    '--disable-component-update',
    '--disable-gpu-sandbox',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
  ];
  if (process.platform === 'linux' && (process.env.CI === 'true' || (typeof process.getuid === 'function' && process.getuid() === 0))) {
    args.push('--no-sandbox');
  }
  args.push('about:blank');
  return spawn(browserBin, args, { stdio: ['ignore', 'ignore', 'pipe'] });
}

async function waitForDevTools(browser) {
  let stderr = '';
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      reject(new Error(`DevTools startup timeout. stderr: ${stderr || '(empty)'}`));
    }, 20000);
    const onData = buf => {
      stderr = (stderr + buf.toString('utf8')).slice(-16384);
      const match = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
      if (match) {
        clearTimeout(timer);
        browser.stderr.off('data', onData);
        resolve(new URL(match[1]));
      }
    };
    browser.stderr.on('data', onData);
    browser.once('error', err => { clearTimeout(timer); reject(err); });
    browser.once('exit', (code, signal) => {
      clearTimeout(timer);
      reject(new Error(`Browser exited before DevTools (code=${code}, signal=${signal}). stderr: ${stderr || '(empty)'}`));
    });
  });
}

async function createCdpSession(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let nextId = 0;
  const pending = new Map();
  const runtimeErrors = [];
  const consoleErrors = [];
  const sameOriginResponses = [];
  const sameOriginFailures = [];
  const externalRequestsBlocked = new Set();
  const faultRules = [];
  const heldRequests = [];
  let onFetchError = null;

  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject, method });
    try {
      ws.send(JSON.stringify({ id, method, params }));
    } catch (err) {
      pending.delete(id);
      reject(err);
    }
  });

  const safeCall = (method, params = {}) => call(method, params).catch(err => {
    if (onFetchError) onFetchError(err);
    return null;
  });

  ws.addEventListener('message', event => {
    const msg = JSON.parse(String(event.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject, method } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(`${method}: ${msg.error.message}`));
      else resolve(msg.result);
      return;
    }
    if (msg.method === 'Runtime.exceptionThrown') {
      const detail = msg.params.exceptionDetails;
      runtimeErrors.push(`${detail.text}: ${detail.exception?.description || ''}`);
      return;
    }
    if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
      const entry = msg.params.entry;
      // Ignore intentional fault-injection HTTP/network noise and aborted external CDNs.
      if (entry.url && !isLoopback(entry.url)) return;
      consoleErrors.push(`${entry.source}: ${entry.text} (${entry.url || 'no-url'})`);
      return;
    }
    if (msg.method === 'Network.responseReceived') {
      const { url, status, mimeType } = msg.params.response;
      if (isLoopback(url) && !url.endsWith('/favicon.ico')) {
        sameOriginResponses.push({ url, status, mimeType, type: msg.params.type });
      }
      return;
    }
    if (msg.method === 'Network.loadingFailed') {
      const { errorText, canceled } = msg.params;
      if (!canceled && errorText && !String(errorText).includes('ERR_BLOCKED_BY_CLIENT.Inspector')) {
        sameOriginFailures.push({ requestId: msg.params.requestId, errorText });
      }
      return;
    }
    if (msg.method === 'Fetch.requestPaused') {
      const { requestId, request } = msg.params;
      const url = request.url;

      if (!isLoopback(url)) {
        externalRequestsBlocked.add(url);
        safeCall('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' });
        return;
      }

      const idx = faultRules.findIndex(r => r.matches(url, request.method));
      if (idx >= 0) {
        const rule = faultRules[idx];
        if (rule.once) faultRules.splice(idx, 1);
        rule.hits = (rule.hits || 0) + 1;
        if (rule.action === 'fail') {
          safeCall('Fetch.failRequest', { requestId, errorReason: rule.reason || 'ConnectionRefused' });
          return;
        }
        if (rule.action === 'fulfill') {
          safeCall('Fetch.fulfillRequest', { requestId, ...fulfillJson(rule.body, rule.status || 200) });
          return;
        }
        if (rule.action === 'hold') {
          heldRequests.push({ id: rule.id, requestId, url });
          return;
        }
      }
      safeCall('Fetch.continueRequest', { requestId });
    }
  });

  const evaluate = async expression => {
    const res = await call('Runtime.evaluate', {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    if (res.exceptionDetails) {
      throw new Error(`JS exception: ${res.exceptionDetails.text} ${res.exceptionDetails.exception?.description || ''}`);
    }
    return res.result?.value;
  };

  const waitFor = async (expression, label, timeoutMs = 12000) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (await evaluate(expression)) return true;
      await sleep(80);
    }
    throw new Error(`Timed out waiting for: ${label}`);
  };

  const captureShot = async (shotsDir, filename) => {
    if (!shotsDir) return;
    await mkdir(shotsDir, { recursive: true });
    const res = await call('Page.captureScreenshot', { format: 'png' });
    await writeFile(path.join(shotsDir, filename), Buffer.from(res.data, 'base64'));
  };

  const clearFaults = () => {
    faultRules.length = 0;
    while (heldRequests.length) {
      const item = heldRequests.pop();
      safeCall('Fetch.failRequest', { requestId: item.requestId, errorReason: 'Aborted' });
    }
  };

  const addFault = rule => {
    faultRules.push({ hits: 0, ...rule });
    return rule;
  };

  const releaseHeld = async (id, body, status = 200) => {
    const idx = heldRequests.findIndex(r => r.id === id);
    if (idx < 0) return { found: false, abortedByClient: false };
    const item = heldRequests.splice(idx, 1)[0];
    try {
      await call('Fetch.fulfillRequest', { requestId: item.requestId, ...fulfillJson(body, status) });
      return { found: true, abortedByClient: false };
    } catch {
      return { found: true, abortedByClient: true };
    }
  };

  const dispatchKey = async (key, code, windowsVirtualKeyCode, modifiers = 0) => {
    await call('Input.dispatchKeyEvent', {
      type: 'keyDown',
      key,
      code,
      windowsVirtualKeyCode,
      modifiers,
    });
    await call('Input.dispatchKeyEvent', {
      type: 'keyUp',
      key,
      code,
      windowsVirtualKeyCode,
      modifiers,
    });
  };

  const close = () => {
    clearFaults();
    ws.close();
  };

  return {
    call,
    evaluate,
    waitFor,
    captureShot,
    addFault,
    clearFaults,
    releaseHeld,
    dispatchKey,
    runtimeErrors,
    consoleErrors,
    sameOriginResponses,
    sameOriginFailures,
    externalRequestsBlocked,
    heldRequests,
    close,
    setFetchErrorHandler: fn => { onFetchError = fn; },
  };
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl) throw new Error('--base-url is required');
  if (!opts.browserBin) throw new Error('--browser-bin (or NTS_E2E_BROWSER_BIN / CHROME_BIN) is required');
  if (!globalThis.WebSocket) throw new Error('Node with built-in WebSocket (Node >= 22) is required');

  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const report = {
    schema_version: 'nts-command-center-e2e-report/v1',
    baseUrl,
    fixtureMode: opts.fixtureMode,
    environment: {
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      browserBin: opts.browserBin,
      browserProduct: 'unknown',
      browserVersion: 'unknown',
    },
    checks: {},
    defects: [],
    runtimeErrors: [],
    consoleErrors: [],
    sameOriginFailures: [],
    externalRequestsBlocked: [],
    overflowDetails: [],
    extensions: {},
  };

  const recordCheck = async (id, fn) => {
    const start = Date.now();
    try {
      const detail = await fn();
      report.checks[id] = { status: 'PASS', durationMs: Date.now() - start, detail: detail ?? '' };
    } catch (err) {
      report.checks[id] = { status: 'FAIL', durationMs: Date.now() - start, detail: err?.stack || String(err) };
    }
  };

  const addDefect = (id, owner, severity, file, summary, evidence) => {
    if (!report.defects.some(d => d.id === id)) {
      report.defects.push({ id, owner, severity, file, summary, evidence });
    }
  };

  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-cc-e2e-'));
  let browser;
  let browserExited = false;
  let cdp;

  try {
    browser = launchBrowser(opts.browserBin, profileDir);
    browser.once('exit', () => { browserExited = true; });
    const endpoint = await waitForDevTools(browser);
    const versionInfo = await (await fetch(`http://${endpoint.host}/json/version`)).json();
    const productParts = String(versionInfo.Browser || 'unknown/unknown').split('/');
    report.environment.browserProduct = productParts[0] || 'unknown';
    report.environment.browserVersion = productParts.slice(1).join('/') || 'unknown';

    const pages = await (await fetch(`http://${endpoint.host}/json/list`)).json();
    const target = pages.find(p => p.type === 'page');
    assert.ok(target, 'No page target found in headless browser');

    cdp = await createCdpSession(target.webSocketDebuggerUrl);
    await cdp.call('Runtime.enable');
    await cdp.call('Page.enable');
    await cdp.call('Log.enable');
    await cdp.call('Network.enable');
    await cdp.call('Fetch.enable', { patterns: [{ urlPattern: '*', requestStage: 'Request' }] });
    await cdp.call('Emulation.setDeviceMetricsOverride', {
      width: 1280, height: 800, deviceScaleFactor: 1, mobile: false,
    });

    // 1. Initial load, real FastAPI assets & MIME check
    await recordCheck('asset_loading', async () => {
      cdp.sameOriginResponses.length = 0;
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center` });
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'initial spatial command mount');
      await cdp.waitFor("document.querySelector('#backend-pill') && !document.querySelector('#backend-pill').textContent.includes('CONNECTING')", 'backend pill settled');
      await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Prepare')", 'initial inventory loaded from real FastAPI');

      const badResponses = cdp.sameOriginResponses.filter(r => r.status >= 400);
      assert.deepEqual(badResponses, [], `Unexpected HTTP >=400 same-origin responses: ${JSON.stringify(badResponses)}`);

      const expectedAssets = [
        { needle: '/static/design_tokens.css', mime: 'css' },
        { needle: '/static/command_center.css', mime: 'css' },
        { needle: '/static/research_workflow_view.css', mime: 'css' },
        { needle: '/static/spatial_command.css', mime: 'css' },
        { needle: '/static/spatial_connectome.js', mime: 'javascript' },
        { needle: '/static/spatial_viewport.js', mime: 'javascript' },
        { needle: '/static/spatial_xr.js', mime: 'javascript' },
        { needle: '/static/spatial_command.js', mime: 'javascript' },
        { needle: '/static/research_workflow_view.js', mime: 'javascript' },
        { needle: '/static/command_center.js', mime: 'javascript' },
        { needle: '/command-center/overview', mime: 'json' },
        { needle: '/command-center/research-workflow', mime: 'json' },
        { needle: '/ready', mime: 'json' },
      ];
      for (const exp of expectedAssets) {
        const hit = cdp.sameOriginResponses.find(r => r.url.includes(exp.needle));
        assert.ok(hit, `Missing same-origin load for ${exp.needle}`);
        assert.equal(hit.status, 200, `${exp.needle} returned ${hit.status}`);
        assert.ok(String(hit.mimeType).toLowerCase().includes(exp.mime), `${exp.needle} unexpected MIME ${hit.mimeType}`);
      }
      await cdp.captureShot(opts.screenshotsDir, `spatial-dark-desktop-${opts.fixtureMode}.png`);
      return `Verified ${expectedAssets.length} core assets & endpoints (200 OK + MIME types).`;
    });

    // 2. Navigation across ALL existing views + new spatial interfaces + Atlas sub-routes
    await recordCheck('navigation_all_views', async () => {
      const clickNav = async ws => {
        const ok = await cdp.evaluate(`(() => {
          const btn = document.querySelector('[data-workspace="${ws}"]');
          if (!btn) return false;
          btn.click();
          return true;
        })()`);
        assert.ok(ok, `Missing nav button for workspace ${ws}`);
      };

      // Default workspace lands on #spatial
      const startHash = await cdp.evaluate('location.hash');
      assert.equal(startHash, '#spatial', `Expected default hash #spatial, got ${startHash}`);
      assert.equal(await cdp.evaluate("document.querySelector('[data-workspace=spatial]')?.getAttribute('aria-current')"), 'page');

      // research-workflow
      await clickNav('research-workflow');
      await cdp.waitFor("!!document.querySelector('#research-workflow-root .nts-workflow')", 'research-workflow mount');
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded')", 'research-workflow loaded');
      assert.equal(await cdp.evaluate("!!document.querySelector('#spatial-command-root')"), false, 'spatial root unmounted');
      assert.equal(await cdp.evaluate('location.hash'), '#research-workflow');
      await cdp.captureShot(opts.screenshotsDir, `research-workflow-dark-desktop-${opts.fixtureMode}.png`);

      // overview
      await clickNav('overview');
      await cdp.waitFor("document.querySelector('#cc-view-title')?.textContent === 'Overview'", 'overview title');
      assert.equal(await cdp.evaluate("!!document.querySelector('#research-workflow-root')"), false, 'workflow root unmounted');
      await cdp.captureShot(opts.screenshotsDir, `overview-dark-desktop-${opts.fixtureMode}.png`);

      // workbench tabs (synthetic, subjects, quality)
      await clickNav('workbench');
      await cdp.waitFor("!!document.querySelector('#synth-waveform-box svg')", 'synthetic workbench waveforms');
      assert.equal(await cdp.evaluate('location.hash'), '#workbench');
      // Compare toggle & perturbation
      await cdp.evaluate("document.querySelector('#btn-split-compare').click()");
      await cdp.waitFor("document.querySelector('#btn-split-compare')?.getAttribute('aria-pressed') === 'true'", 'split compare toggled');
      await cdp.evaluate("document.querySelector('[data-wb-tab=subjects]').click()");
      await cdp.waitFor("document.querySelector('[data-wb-tab=subjects]')?.classList.contains('active')", 'subjects tab');
      if (opts.fixtureMode === 'populated') {
        await cdp.waitFor("document.querySelector('#cc-root').textContent.includes('sub-01')", 'synthetic empirical subject visible');
      } else {
        await cdp.waitFor("document.querySelector('#cc-root').textContent.includes('No empirical subject summaries')", 'empty subjects notice');
      }
      await cdp.evaluate("document.querySelector('[data-wb-tab=quality]').click()");
      await cdp.waitFor("document.querySelector('[data-wb-tab=quality]')?.classList.contains('active')", 'quality tab');

      // agents
      await clickNav('agents');
      await cdp.waitFor("document.querySelector('#cc-view-title')?.textContent.includes('Runs')", 'agents view');
      assert.ok(await cdp.evaluate("document.querySelector('#cc-root').textContent.includes('Integrations')"));

      // graph + registry tabs
      await clickNav('graph');
      await cdp.waitFor("!!document.querySelector('.graph-stage svg')", 'concept graph SVG');
      for (const tab of ['datasets', 'artifacts', 'commands', 'guardrails', 'graph']) {
        await cdp.evaluate(`document.querySelector('[data-reg-tab="${tab}"]').click()`);
        await cdp.waitFor(`document.querySelector('[data-reg-tab="${tab}"]')?.classList.contains('active')`, `registry tab ${tab}`);
      }

      // atlas + all registered sub-routes (check hash sync and embed iframe or honest empty hint)
      await clickNav('atlas');
      await cdp.waitFor("document.querySelector('#cc-view-title')?.textContent === 'Brain Atlas'", 'atlas view');
      const vizIds = await cdp.evaluate("Array.from(document.querySelectorAll('[data-viz]')).map(b => b.dataset.viz)");
      assert.ok(vizIds.length >= 6, `Expected >=6 atlas tabs, got ${vizIds.join(',')}`);
      for (const vid of vizIds) {
        await cdp.evaluate(`location.hash = '#atlas/${vid}'`);
        await cdp.waitFor(`location.hash === '#atlas/${vid}' && document.querySelector('[data-viz="${vid}"]')?.getAttribute('aria-selected') === 'true'`, `atlas tab ${vid}`);
        const iframeSrc = await cdp.evaluate("document.querySelector('.atlas-frame')?.getAttribute('src') || ''");
        if (iframeSrc) {
          assert.ok(iframeSrc.includes('embed=1&theme='), `Atlas iframe missing embed/theme params: ${iframeSrc}`);
        }
      }

      // Return to #spatial and verify sidebar link to / (and #704 unified atlas links when present)
      assert.equal(await cdp.evaluate("document.querySelector('a[href=\"/\"]')?.textContent.trim()"), 'Research workspace');
      // Rapid view-switching stress check across all workspaces
      for (const ws of ['overview', 'spatial', 'research-workflow', 'workbench', 'agents', 'graph', 'atlas', 'spatial']) {
        await cdp.evaluate(`document.querySelector('[data-workspace="${ws}"]')?.click()`);
        await sleep(35);
      }
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'return to spatial after rapid switch');
      const unifiedSidebar = await cdp.evaluate("!!document.querySelector('a[href=\"/static/unified_spatial.html\"]')");
      const unifiedDeck = await cdp.evaluate("!!document.querySelector('#spatial-command-root a[href=\"/static/unified_spatial.html\"]')");
      report.extensions.pr704_unified_atlas_links = {
        status: (unifiedSidebar && unifiedDeck) ? 'WIRED' : (unifiedSidebar || unifiedDeck ? 'PARTIALLY_WIRED' : 'NOT_PRESENT_IN_CHECKOUT'),
        sidebarLink: unifiedSidebar,
        spatialDeckLink: unifiedDeck,
      };
      return `Navigated all 7 workspaces, all workbench/registry tabs, ${vizIds.length} atlas tabs, and rapid 8-switch cycle (pr704_links=${report.extensions.pr704_unified_atlas_links.status}).`;
    });

    // 3. Governance & provenance retention across views
    await recordCheck('governance_and_provenance', async () => {
      // Wait for #spatial inventory reload after hash return from step 2
      await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Source-file inventory')", 'spatial inventory loaded for governance');
      // #spatial
      const spatialText = await cdp.evaluate("document.querySelector('#spatial-command-root').textContent");
      for (const token of ['HOLD / CONDITIONAL', 'scientific_pass=false', 'DIAGNOSTIC_FLOAT_ONLY', 'SYNTHETIC · NOT ANATOMY']) {
        assert.ok(spatialText.includes(token), `#spatial missing governance token: ${token}`);
      }
      assert.ok(spatialText.includes('not execution'), '#spatial missing non-execution caveat');

      // Verify fixture mode honesty
      const pillText = await cdp.evaluate("document.querySelector('#backend-pill').textContent");
      if (opts.fixtureMode === 'populated') {
        assert.ok(pillText.includes('ARTIFACT-BACKED'), `Expected ARTIFACT-BACKED pill in populated mode, got ${pillText}`);
        assert.ok(spatialText.includes('code present'), 'Populated fixture should show code present lanes');
      } else {
        assert.ok(pillText.includes('BACKEND ONLINE') && pillText.includes('INVENTORY ONLY'), `Expected inventory-only pill in empty mode, got ${pillText}`);
      }

      // #research-workflow
      await cdp.evaluate("document.querySelector('[data-workspace=research-workflow]').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded')", 'workflow loaded for governance');
      const wfText = await cdp.evaluate("document.querySelector('#research-workflow-root').textContent");
      for (const token of ['HOLD / CONDITIONAL', 'Scientific pass: false', 'Firewall intact: true', 'Diagnostic float only', 'Code presence describes the checkout only', 'φ_N', 'φ_F', 'φ_A', 'φ_C', 'φ_R', 'φ_P']) {
        assert.ok(wfText.includes(token), `#research-workflow missing governance/surface token: ${token}`);
      }

      // #overview
      await cdp.evaluate("document.querySelector('[data-workspace=overview]').click()");
      await cdp.waitFor("document.querySelector('#cc-view-title')?.textContent === 'Overview'", 'overview governance');
      const ovText = await cdp.evaluate("document.querySelector('#cc-root').textContent");
      assert.ok(ovText.includes('HOLD / CONDITIONAL') && ovText.includes('DIAGNOSTIC_FLOAT_ONLY') && ovText.includes('NO PROOF'));

      // #graph -> guardrails
      await cdp.evaluate("document.querySelector('[data-workspace=graph]').click()");
      await cdp.waitFor("!!document.querySelector('[data-reg-tab=guardrails]')", 'guardrails tab button');
      await cdp.evaluate("document.querySelector('[data-reg-tab=guardrails]').click()");
      const grText = await cdp.evaluate("document.querySelector('#cc-root').textContent");
      assert.ok(grText.includes('blocked_from_ui'), 'Guardrails tab missing blocked_from_ui');
      assert.ok(
        grText.includes('candidates_to_verify_only') || grText.includes('candidate_only'),
        `Guardrails tab missing dataset_discovery control state: ${grText}`,
      );
      assert.ok(
        grText.includes('research_hypothesis_not_clinical_or_physical_proof') || grText.includes('proxy_only'),
        `Guardrails tab missing metric_interpretation control state: ${grText}`,
      );
      assert.ok(
        grText.includes('research_operations_inventory_not_clinical_or_physical_proof') || grText.includes('inventory_only'),
        `Guardrails tab missing claim_scope control state: ${grText}`,
      );

      // Sidebar persistent flag
      const foot = await cdp.evaluate("document.querySelector('.cc-sidebar-foot').textContent");
      assert.ok(foot.includes('scientific_pass = false'), 'Sidebar footer lost scientific_pass = false');
      return `Verified provenance, governance flags, non-execution caveats, and 6 surfaces (fixture=${opts.fixtureMode}).`;
    });

    // 4. Spatial canvas painting + mocked WebXR safety probe
    await recordCheck('spatial_canvas_and_xr', async () => {
      await cdp.evaluate("location.hash = '#spatial'");
      await cdp.waitFor("!!document.querySelector('#spatial-command-root canvas')", 'spatial canvas');

      const hasColoredPixels = async () => cdp.evaluate(`(() => {
        const c = document.querySelector('#spatial-command-root canvas');
        if (!c || !c.width || !c.height) return 0;
        const p = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        let hit = 0;
        for (let i = 0; i < p.length; i += 4) if ((p[i+1] > 100 && p[i+2] > 130 && p[i+3] > 0) || (p[i] > 180 && p[i+1] > 140 && p[i+3] > 0)) hit++;
        return hit;
      })()`);

      const meshPixels = await hasColoredPixels();
      assert.ok(meshPixels > 500, `Expected connectome mesh painted (>500 pixels), got ${meshPixels}`);
      assert.equal(await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Enter VR')?.disabled"), true, 'Enter VR must start disabled without XR');

      await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Workflow').click()");
      await cdp.waitFor("document.querySelector('.spatial-overlay').textContent.includes('WORKFLOW SPACE')", 'workflow canvas mode');
      const workflowPixels = await hasColoredPixels();
      assert.ok(workflowPixels > 200, `Expected workflow nodes painted (>200 pixels), got ${workflowPixels}`);

      // Isolated detached-container probe: does unlockXR() wrongly re-enable Enter VR after rejected start?
      const xrProbe = await cdp.evaluate(`(async () => {
        const origXR = window.NTSSpatialXR;
        const host = document.createElement('div');
        window.NTSSpatialXR = {
          supported: async () => false,
          start: async () => { throw new Error('WebXR requires a supported secure context'); },
        };
        const cleanup = window.NTSSpatialCommand.mount(host, {
          fetchJson: async () => ({
            schema_version: 'nts-research-workflow-ui/v1',
            standing: 'HOLD / CONDITIONAL',
            scientific_pass: false,
            asankhata_firewall_intact: true,
            numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
            lanes: [{ id: 'p', label: 'P', stage: 'prepare', status: 'CODE_PRESENT', description: 'probe' }],
          }),
          navigate() {},
        });
        await new Promise(r => setTimeout(r, 20));
        const btn = Array.from(host.querySelectorAll('button')).find(b => b.textContent === 'Enter VR');
        const initialDisabled = btn.disabled;
        // Simulate XR capability lost between initial check and user gesture
        window.NTSSpatialXR.supported = async () => true;
        cleanup();

        const host2 = document.createElement('div');
        let calls = 0;
        window.NTSSpatialXR = {
          supported: async () => true,
          start: async () => { calls++; throw new Error('not supported'); },
        };
        const cleanup2 = window.NTSSpatialCommand.mount(host2, {
          fetchJson: async () => ({
            schema_version: 'nts-research-workflow-ui/v1',
            standing: 'HOLD / CONDITIONAL',
            scientific_pass: false,
            asankhata_firewall_intact: true,
            numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
            lanes: [{ id: 'p', label: 'P', stage: 'prepare', status: 'CODE_PRESENT', description: 'probe' }],
          }),
          navigate() {},
        });
        await new Promise(r => setTimeout(r, 20));
        const btn2 = Array.from(host2.querySelectorAll('button')).find(b => b.textContent === 'Enter VR');
        window.NTSSpatialXR.supported = async () => false;
        btn2.click();
        await new Promise(r => setTimeout(r, 30));
        const afterRejectDisabled = btn2.disabled;
        cleanup2();
        window.NTSSpatialXR = origXR;
        return { initialDisabled, calls, afterRejectDisabled };
      })()`);

      if (!xrProbe.afterRejectDisabled) {
        addDefect(
          'NTS-DEFECT-XR-UNLOCK',
          'Codex (#699)',
          'low',
          'apps/awareness_studio/src/awareness_studio/web/static/spatial_command.js',
          'unlockXR() unconditionally sets xr.disabled = false after VR session rejection/end without re-checking NTSSpatialXR.supported().',
          JSON.stringify(xrProbe),
        );
      }
      return `meshPixels=${meshPixels}, workflowPixels=${workflowPixels}, xrProbe=${JSON.stringify(xrProbe)}`;
    });

    // 5. Fault injection: backend unavailable & recovery
    await recordCheck('fault_backend_unavailable_and_recovery', async () => {
      // 5a: /command-center/overview HTTP 503 on fresh load
      cdp.clearFaults();
      cdp.addFault({ matches: u => u.includes('/command-center/overview'), action: 'fulfill', status: 503, body: { detail: 'synthetic outage' } });
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center` });
      await cdp.waitFor("document.querySelector('#backend-pill')?.textContent.includes('BACKEND UNAVAILABLE')", 'backend unavailable pill');
      // Default workspace is the overview-independent spatial deck: it keeps
      // rendering from its own research-workflow endpoint while the pill
      // truthfully reports the overview backend unavailable, and the shell
      // must claim spatial (not overview) as the current workspace.
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'spatial deck renders without overview');
      assert.equal(await cdp.evaluate("document.querySelector('[aria-current=\"page\"]')?.dataset.workspace || ''"), 'spatial');
      assert.equal(await cdp.evaluate("document.querySelector('#cc-view-title')?.textContent"), 'Spatial Deck');
      // Overview-dependent workspaces fail closed with the error card, and
      // navigating there while the backend is down still syncs title/aria.
      await cdp.evaluate("document.querySelector('[data-workspace=overview]').click()");
      await cdp.waitFor("document.querySelector('#cc-root .notice--err')?.textContent.includes('Could not reach Command Centre API')", 'overview fail closed on 503');
      assert.equal(await cdp.evaluate("document.querySelector('[aria-current=\"page\"]')?.dataset.workspace || ''"), 'overview');
      assert.equal(await cdp.evaluate("document.querySelector('#cc-view-title')?.textContent"), 'Overview');
      await cdp.captureShot(opts.screenshotsDir, `fault-unavailable-${opts.fixtureMode}.png`);
      await cdp.evaluate("document.querySelector('[data-workspace=spatial]').click()");
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'back to spatial before recovery');

      // Recovery on Refresh live state. Wait for the pill to clear first:
      // loadOverview() re-renders (remounting the spatial deck) on success,
      // so matching the pre-refresh deck's inventory would race the remount
      // and let its fetch consume the one-shot fault injected below.
      cdp.clearFaults();
      await cdp.evaluate("document.querySelector('#btn-refresh').click()");
      await cdp.waitFor("!document.querySelector('#backend-pill')?.textContent.includes('BACKEND UNAVAILABLE')", 'backend pill recovered after 503');
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'recovered to spatial after 503');
      await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Source-file inventory')", 'inventory restored after 503');

      // 5b: /command-center/research-workflow 503 on #spatial -> clears stale lane data -> recovers
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 503, body: { detail: 'workflow down' }, once: true });
      await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Refresh inventory').click()");
      await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Inventory unavailable')", 'spatial fail closed on 503');
      assert.equal(await cdp.evaluate("document.querySelector('.spatial-panel').textContent.includes('Input bundle')"), false, 'stale spatial lane must clear');
      await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Refresh inventory').click()");
      await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Prepare ·')", 'spatial recovered from 503');

      // 5c: /command-center/research-workflow network fail on #research-workflow -> clears -> recovers
      await cdp.evaluate("document.querySelector('[data-workspace=research-workflow]').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded')", 'workflow loaded before fail');
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fail', reason: 'ConnectionRefused', once: true });
      await cdp.evaluate("document.querySelector('.nw-refresh').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('unavailable or incompatible')", 'workflow fail closed on network abort');
      assert.equal(await cdp.evaluate("document.querySelector('.nw-content').children.length"), 0, 'stale workflow content must clear');
      await cdp.evaluate("document.querySelector('.nw-refresh').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded')", 'workflow recovered from network fail');

      // 5d: /command-center/workbench/synthetic 503 on fresh load -> error card -> Retry recovery
      cdp.clearFaults();
      cdp.addFault({ matches: u => u.includes('/command-center/workbench/synthetic'), action: 'fulfill', status: 503, body: { detail: 'synth outage' }, once: true });
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center#workbench` });
      await cdp.waitFor("document.querySelector('#cc-root .notice--err')?.textContent.includes('Synthetic sandbox unavailable')", 'workbench fail closed on 503');
      await cdp.evaluate("document.querySelector('#btn-retry-synth').click()");
      await cdp.waitFor("!!document.querySelector('#synth-waveform-box svg')", 'workbench recovered via Retry');
      cdp.clearFaults();
      return 'Verified 503/network-abort fail-closed behavior and button-triggered recovery across overview, spatial, research-workflow, and workbench.';
    });

    // 6. Fault injection: malformed inventory, governance flips, XSS escaping & overview validation
    await recordCheck('fault_malformed_and_xss', async () => {
      // Test #spatial rejects invalid JSON + governance flips + lane violations
      await cdp.evaluate("location.hash = '#spatial'");
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'spatial ready for malformed');
      await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Source-file inventory')", 'initial spatial inventory settled before malformed faults');
      const spatialBadCases = [
        { name: 'invalid_json', body: '{not-valid-json' },
        { name: 'wrong_schema', body: validWorkflow('BAD_SCHEMA', { schema_version: 'other/v9' }) },
        { name: 'sci_pass_true', body: validWorkflow('BAD_PASS', { scientific_pass: true }) },
        { name: 'firewall_false', body: validWorkflow('BAD_FW', { asankhata_firewall_intact: false }) },
        { name: 'standing_promoted', body: validWorkflow('BAD_STAND', { standing: 'PROMOTED' }) },
        { name: 'numerical_float64', body: validWorkflow('BAD_NUM', { numerical_mode: 'FLOAT64' }) },
        { name: 'empty_lanes', body: validWorkflow('EMPTY', { lanes: [] }) },
        { name: 'dup_id', body: validWorkflow('DUP', { lanes: [validWorkflow('A').lanes[0], { ...validWorkflow('B').lanes[0] }] }) },
        { name: 'unknown_stage', body: validWorkflow('STAGE', { lanes: [{ id: 'u', label: 'UNKNOWN_STAGE', stage: 'nonexistent', status: 'CODE_PRESENT', description: 'd' }] }) },
        { name: 'bad_status', body: validWorkflow('STATUS', { lanes: [{ id: 's', label: 'BAD_STATUS', stage: 'prepare', status: 'SCIENTIFIC_PASS', description: 'd' }] }) },
      ];
      for (const c of spatialBadCases) {
        cdp.clearFaults();
        cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: c.body });
        await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Refresh inventory').click()");
        await cdp.waitFor("document.querySelector('.spatial-inventory')?.textContent.includes('Inventory unavailable')", `spatial rejected ${c.name}`);
      }
      cdp.clearFaults();

      // Test #research-workflow: governance flips must fail closed; lane-level gaps recorded honestly as defect
      await cdp.evaluate("document.querySelector('[data-workspace=research-workflow]').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded') && !document.querySelector('.nts-workflow')?.hasAttribute('aria-busy')", 'workflow ready for malformed');
      for (const c of spatialBadCases.slice(0, 6)) {
        cdp.clearFaults();
        cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: c.body });
        await cdp.evaluate("document.querySelector('.nw-refresh').click()");
        await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('unavailable or incompatible')", `workflow rejected ${c.name}`);
      }

      const wfAcceptedInvalidLanes = [];
      for (const c of spatialBadCases.slice(6)) {
        cdp.clearFaults();
        cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: c.body });
        await cdp.evaluate("document.querySelector('.nw-refresh').click()");
        await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Loading catalogue') === false && !document.querySelector('.nts-workflow')?.hasAttribute('aria-busy')", `workflow settled ${c.name}`);
        const msg = await cdp.evaluate("document.querySelector('.nw-message')?.textContent || ''");
        if (msg.includes('Catalogue loaded')) {
          wfAcceptedInvalidLanes.push(c.name);
        }
      }
      cdp.clearFaults();
      if (wfAcceptedInvalidLanes.length > 0) {
        addDefect(
          'NTS-DEFECT-WF-LANE-VALIDATION',
          'Codex (#699)',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/research_workflow_view.js',
          'research_workflow_view.js accepts invalid lane payloads (empty lanes, duplicate lane IDs, unknown stage, and disallowed status values like "SCIENTIFIC_PASS") that spatial_command.js rejects.',
          `Accepted in #research-workflow: ${wfAcceptedInvalidLanes.join(', ')}`,
        );
      }

      // XSS escaping check with hostile strings
      const xssPayload = '<img src=x onerror="window.__ntsXss=1">';
      cdp.addFault({
        matches: u => u.includes('/command-center/research-workflow'),
        action: 'fulfill',
        status: 200,
        body: validWorkflow(xssPayload, {
          gates: [{ id: 'g', label: 'XSS gate', status: 'HOLD', detail: xssPayload }],
        }),
        once: true,
      });
      await cdp.evaluate("document.querySelector('.nw-refresh').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded')", 'xss payload rendered');
      const xssCheck = await cdp.evaluate("({ triggered: Boolean(window.__ntsXss), imgs: document.querySelectorAll('#research-workflow-root img').length, literal: document.querySelector('#research-workflow-root').textContent.includes('<img src=x') })");
      assert.equal(xssCheck.triggered, false, 'XSS executed!');
      assert.equal(xssCheck.imgs, 0, 'Hostile <img> element injected!');
      assert.equal(xssCheck.literal, true, 'Hostile text must render literally');

      // Malformed /command-center/overview probe (test on #overview so rendered card is inspected)
      cdp.clearFaults();
      await cdp.evaluate("document.querySelector('[data-workspace=overview]').click()");
      await cdp.waitFor("document.querySelector('#cc-view-title')?.textContent === 'Overview'", 'overview open for malformed probe');
      cdp.addFault({
        matches: u => u.includes('/command-center/overview'),
        action: 'fulfill',
        status: 200,
        body: { scientific_pass: true },
        once: true,
      });
      await cdp.evaluate("document.querySelector('#btn-refresh').click()");
      // loadOverview() validates schema_version/scientific_pass===false and
      // fails closed: pill flips to BACKEND UNAVAILABLE with an error card.
      await cdp.waitFor("document.querySelector('#backend-pill')?.textContent.includes('BACKEND UNAVAILABLE') && !!document.querySelector('#cc-root .notice--err')", 'overview malformed status settled');
      const ovMalformed = await cdp.evaluate("({ pill: document.querySelector('#backend-pill')?.textContent || '', hasErr: !!document.querySelector('#cc-root .notice--err'), claimsNoProof: document.querySelector('#cc-root')?.textContent.includes('NO PROOF') || false, showsConnected: document.querySelector('#cc-root')?.textContent.includes('CONNECTED') || false })");
      if (!ovMalformed.hasErr && ovMalformed.claimsNoProof) {
        addDefect(
          'NTS-DEFECT-OVERVIEW-CONTRACT',
          'Codex (#699)',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/command_center.js',
          'loadOverview() does not validate schema_version or scientific_pass===false on HTTP 200 /command-center/overview responses; malformed payloads ({scientific_pass: true}) still render CONNECTED and hardcoded NO PROOF.',
          JSON.stringify(ovMalformed),
        );
      }

      // Restore clean real FastAPI state
      cdp.clearFaults();
      await cdp.evaluate("document.querySelector('#btn-refresh').click()");
      await cdp.waitFor("!document.querySelector('#backend-pill')?.textContent.includes('BACKEND UNAVAILABLE') && !!document.querySelector('#cc-root') && !document.querySelector('#cc-root .notice--err')", 'restored overview');
      await sleep(200);
      return `spatialBad=10/10 rejected; wfGovernance=6/6 rejected; wfLaneGaps=${wfAcceptedInvalidLanes.join(',') || 'none'}; xssSafe=true; ovMalformed=${JSON.stringify(ovMalformed)}`;
    });

    // 7. Stale out-of-order async response race tests
    await recordCheck('stale_out_of_order_responses', async () => {
      cdp.clearFaults();
      await cdp.evaluate("location.hash = '#spatial'");
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'spatial ready for race');

      // 7a: #spatial race
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'hold', id: 'sp-stale', once: true });
      await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Refresh inventory').click()");
      await sleep(120);
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: validWorkflow('FRESH_SPATIAL_GEN2'), once: true });
      await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Refresh inventory').click()");
      await cdp.waitFor("document.querySelector('.spatial-panel').textContent.includes('FRESH_SPATIAL_GEN2')", 'fresh spatial gen2 rendered');
      const spRelease = await cdp.releaseHeld('sp-stale', validWorkflow('STALE_SPATIAL_GEN1'));
      await sleep(250);
      const spText = await cdp.evaluate("document.querySelector('.spatial-panel').textContent");
      assert.ok(spText.includes('FRESH_SPATIAL_GEN2'), 'Spatial lost FRESH_SPATIAL_GEN2 after stale release');
      assert.equal(spText.includes('STALE_SPATIAL_GEN1'), false, 'Spatial overwritten by STALE_SPATIAL_GEN1');

      // 7b: #research-workflow race
      await cdp.evaluate("document.querySelector('[data-workspace=research-workflow]').click()");
      await cdp.waitFor("document.querySelector('.nw-message')?.textContent.includes('Catalogue loaded')", 'workflow ready for race');
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'hold', id: 'wf-stale', once: true });
      await cdp.evaluate("document.querySelector('.nw-refresh').click()");
      await sleep(120);
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: validWorkflow('FRESH_WF_GEN2'), once: true });
      await cdp.evaluate("document.querySelector('.nw-refresh').click()");
      await cdp.waitFor("document.querySelector('#research-workflow-root').textContent.includes('FRESH_WF_GEN2')", 'fresh wf gen2 rendered');
      const wfRelease = await cdp.releaseHeld('wf-stale', validWorkflow('STALE_WF_GEN1'));
      await sleep(250);
      const wfText = await cdp.evaluate("document.querySelector('#research-workflow-root').textContent");
      assert.ok(wfText.includes('FRESH_WF_GEN2'), 'Workflow lost FRESH_WF_GEN2');
      assert.equal(wfText.includes('STALE_WF_GEN1'), false, 'Workflow overwritten by STALE_WF_GEN1');

      // 7c: #workbench synthetic race (slow seed=1 vs fast seed=9)
      await cdp.evaluate("document.querySelector('[data-workspace=workbench]').click()");
      await cdp.waitFor("!!document.querySelector('#s-seed')", 'workbench loaded for race');
      cdp.addFault({ matches: u => u.includes('/command-center/workbench/synthetic') && u.includes('seed=1'), action: 'hold', id: 'wb-stale', once: true });
      await cdp.evaluate("(() => { const s = document.querySelector('#s-seed'); s.value = '1'; s.dispatchEvent(new Event('input', { bubbles: true })); })()");
      await sleep(250);
      await cdp.evaluate("(() => { const s = document.querySelector('#s-seed'); s.value = '9'; s.dispatchEvent(new Event('input', { bubbles: true })); })()");
      await cdp.waitFor("document.querySelector('#s-seed')?.value === '9'", 'seed 9 set');
      await sleep(450);
      const shaFresh = await cdp.evaluate("document.querySelector('#cc-root').textContent.match(/params_sha256: ([a-f0-9]+)/)?.[1] || ''");
      assert.ok(shaFresh.length > 0, 'Missing fresh params_sha256_prefix');
      const wbRelease = await cdp.releaseHeld('wb-stale', {
        schema_version: 'synthetic-workbench/v1',
        is_synthetic: true,
        params_sha256_prefix: 'STALE000SEED1',
        disclaimer: 'stale',
        primary: { n_samples: 128, channels: [{ id: 'Fz', samples: new Array(128).fill(0) }], proxies: { betti_0_proxy: 0, betti_1_proxy: 0, betti_2_proxy: 0, r_proxy: 0, q_net_proxy: 0, q_abs_proxy: 0 }, persistence_diagram: [] },
        compare: null,
      });
      await sleep(250);
      const shaAfter = await cdp.evaluate("document.querySelector('#cc-root').textContent.match(/params_sha256: ([a-f0-9A-Z]+)/)?.[1] || ''");
      assert.equal(shaAfter, shaFresh, `Workbench overwritten by stale response: ${shaAfter} !== ${shaFresh}`);

      cdp.clearFaults();
      return `spAborted=${spRelease.abortedByClient}, wfAborted=${wfRelease.abortedByClient}, wbAborted=${wbRelease.abortedByClient}, wbSha=${shaFresh}`;
    });

    // 8. Responsive viewports (desktop & mobile), themes, density & mobile drawer
    await recordCheck('responsive_themes_density', async () => {
      const viewports = [
        { width: 1440, height: 900, mobile: false, label: 'desktop-1440' },
        { width: 1280, height: 800, mobile: false, label: 'desktop-1280' },
        { width: 390, height: 844, mobile: true, label: 'mobile-390' },
        { width: 360, height: 740, mobile: true, label: 'mobile-360' },
      ];
      const workspaces = ['spatial', 'research-workflow', 'overview', 'workbench', 'agents', 'graph', 'atlas'];
      const overflows = [];

      for (const vp of viewports) {
        await cdp.call('Emulation.setDeviceMetricsOverride', {
          width: vp.width, height: vp.height, deviceScaleFactor: 1, mobile: vp.mobile,
        });
        for (const theme of ['dark', 'light']) {
          await cdp.evaluate(`document.querySelector('#theme-${theme}').click()`);
          await cdp.waitFor(`document.documentElement.classList.contains('${theme}')`, `theme ${theme}`);
          for (const ws of workspaces) {
            await cdp.evaluate(`location.hash = '#${ws}'`);
            await sleep(90);
            const metrics = await cdp.evaluate('({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })');
            if (metrics.sw > metrics.iw + 2) {
              overflows.push({ viewport: vp.label, theme, workspace: ws, scrollWidth: metrics.sw, innerWidth: metrics.iw });
            }
          }
        }
      }

      // Capture mobile light spatial screenshot
      await cdp.call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
      await cdp.evaluate("document.querySelector('#theme-light').click(); location.hash = '#spatial'");
      await sleep(200);
      await cdp.captureShot(opts.screenshotsDir, `spatial-light-mobile-${opts.fixtureMode}.png`);

      // Mobile drawer open/close
      await cdp.evaluate("document.querySelector('#btn-menu').click()");
      assert.equal(await cdp.evaluate("document.querySelector('#cc-shell').classList.contains('drawer-open')"), true, 'mobile drawer should open');
      await cdp.evaluate("document.querySelector('#btn-menu').click()");
      assert.equal(await cdp.evaluate("document.querySelector('#cc-shell').classList.contains('drawer-open')"), false, 'mobile drawer should close');

      // Density toggle + theme persistence check
      await cdp.evaluate("document.querySelector('#density-compact').click()");
      assert.equal(await cdp.evaluate('document.documentElement.dataset.density'), 'compact');
      await cdp.evaluate("document.querySelector('#density-comfortable').click()");
      assert.equal(await cdp.evaluate('document.documentElement.dataset.density'), 'comfortable');
      assert.equal(await cdp.evaluate("localStorage.getItem('nts.cc.theme')"), 'light');

      // Reset to desktop dark
      await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
      await cdp.evaluate("document.querySelector('#theme-dark').click()");

      report.overflowDetails = overflows;
      if (overflows.length > 0) {
        addDefect(
          'NTS-DEFECT-OVERFLOW',
          'Codex (#699) / Shell',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/command_center.css',
          `Horizontal overflow detected across ${overflows.length} viewport/theme/workspace combination(s).`,
          JSON.stringify(overflows.slice(0, 6)),
        );
      }
      assert.equal(overflows.length, 0, `Horizontal overflow detected: ${JSON.stringify(overflows.slice(0, 8))}`);
      return `Checked ${viewports.length * 2 * workspaces.length} layout combos with zero overflow; drawer, density & theme persistence verified.`;
    });

    // 9. Keyboard focus, palette, dialogs, canvas controls & reduced motion
    await recordCheck('keyboard_focus_and_reduced_motion', async () => {
      await cdp.evaluate("location.hash = '#spatial'");
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'spatial ready for keyboard');

      // Real Ctrl+K opens command palette -> type -> Enter navigates to Research Workflow
      await cdp.dispatchKey('k', 'KeyK', 75, 2); // 2 = Ctrl
      await cdp.waitFor("document.querySelector('#palette-dialog')?.open === true", 'palette opened via Ctrl+K');
      await cdp.evaluate("(() => { const inp = document.querySelector('#palette-input'); inp.value = 'Research Workflow'; inp.dispatchEvent(new Event('input', { bubbles: true })); })()");
      await cdp.dispatchKey('Enter', 'Enter', 13);
      await cdp.waitFor("location.hash === '#research-workflow' && document.querySelector('#palette-dialog')?.open === false", 'palette Enter navigated to research-workflow');

      // Ctrl+K -> Escape closes palette (wait past command_center.js 180ms closePalette debounce)
      await sleep(250);
      await cdp.dispatchKey('k', 'KeyK', 75, 2);
      await cdp.waitFor("document.querySelector('#palette-dialog')?.open === true", 'palette re-opened');
      await cdp.dispatchKey('Escape', 'Escape', 27);
      await cdp.waitFor("document.querySelector('#palette-dialog')?.open === false", 'palette closed via Escape');

      // Backend dialog opens & closes via Escape
      await cdp.evaluate("document.querySelector('#btn-backend-url').click()");
      await cdp.waitFor("document.querySelector('#backend-dialog')?.open === true", 'backend dialog opened');
      await cdp.dispatchKey('Escape', 'Escape', 27);
      await cdp.waitFor("document.querySelector('#backend-dialog')?.open === false", 'backend dialog closed via Escape');

      // Spatial canvas keyboard controls (Workflow mode -> focus canvas -> ArrowRight / + / - / Home / Enter)
      await cdp.evaluate("location.hash = '#spatial'");
      await cdp.waitFor("!!document.querySelector('#spatial-command-root canvas')", 'spatial canvas for keys');
      await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === 'Workflow').click()");
      await cdp.evaluate("document.querySelector('#spatial-command-root canvas').focus()");
      await cdp.dispatchKey('ArrowRight', 'ArrowRight', 39);
      await cdp.dispatchKey('+', 'Equal', 187, 8);
      await cdp.dispatchKey('-', 'Minus', 189);
      await cdp.dispatchKey('Home', 'Home', 36);
      const beforePressed = await cdp.evaluate("Array.from(document.querySelectorAll('.spatial-node')).findIndex(b => b.getAttribute('aria-pressed') === 'true')");
      await cdp.dispatchKey('Enter', 'Enter', 13);
      await cdp.waitFor(`Array.from(document.querySelectorAll('.spatial-node')).findIndex(b => b.getAttribute('aria-pressed') === 'true') !== ${beforePressed}`, 'Enter cycled spatial stage');

      // Real Tab focus check -> verify visible focus outline/shadow on active element
      await cdp.dispatchKey('Tab', 'Tab', 9);
      const focusStyle = await cdp.evaluate(`(() => {
        const el = document.activeElement;
        if (!el || el === document.body) return null;
        const cs = getComputedStyle(el);
        return { tag: el.tagName, text: (el.textContent || '').trim().slice(0, 32), outlineStyle: cs.outlineStyle, outlineWidth: cs.outlineWidth, boxShadow: cs.boxShadow };
      })()`);
      assert.ok(focusStyle, 'Tab failed to focus an interactive element');
      const hasIndicator = (focusStyle.outlineStyle !== 'none' && parseFloat(focusStyle.outlineWidth) > 0) ||
        (focusStyle.boxShadow && focusStyle.boxShadow !== 'none');
      assert.ok(hasIndicator, `Missing visible focus indicator: ${JSON.stringify(focusStyle)}`);

      // Reduced motion check on workbench Play button
      await cdp.call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
      await cdp.evaluate("location.hash = '#workbench'");
      await cdp.waitFor("!!document.querySelector('#btn-synth-play')", 'workbench play button');
      await cdp.evaluate("document.querySelector('#btn-synth-play').click()");
      const playText = await cdp.evaluate("document.querySelector('#btn-synth-play').textContent");
      const toastText = await cdp.evaluate("document.querySelector('#cc-toast').textContent");
      assert.equal(playText, 'Play', 'Reduced motion should prevent auto-playback');
      assert.ok(toastText.includes('prefers-reduced-motion'), `Expected reduced-motion toast, got: ${toastText}`);
      await cdp.call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });

      return `Palette Ctrl+K/Enter/Esc, dialog Esc, canvas Arrow/Home/Enter, Tab focus (${focusStyle.tag} ${focusStyle.outlineWidth}), and reduced-motion verified.`;
    });

    // 10. Feature-detected integration checks for Antigravity extensions #700 and #701
    await recordCheck('optional_extensions', async () => {
      const check700 = await fetch(`${baseUrl}/static/spatial_graph_extension.js`);
      if (check700.status === 200) {
        const res700 = await cdp.evaluate(`(async () => {
          const css = document.createElement('link');
          css.rel = 'stylesheet'; css.href = '/static/spatial_graph_extension.css';
          document.head.append(css);
          for (const s of ['spatial_graph_fixtures.js', 'spatial_graph_layout.js', 'spatial_graph_renderer.js', 'spatial_graph_extension.js']) {
            await new Promise((ok, bad) => {
              const el = document.createElement('script');
              el.src = '/static/' + s; el.onload = ok; el.onerror = () => bad(new Error('load failed: ' + s));
              document.head.append(el);
            });
          }
          const box = document.createElement('div');
          box.style.width = '640px'; box.style.height = '420px';
          document.body.append(box);
          const ctrl = window.NTSSpatialGraphExtension.mount(box, { initialMode: 'workflow' });
          ctrl.setMode('evidence');
          ctrl.setMode('computational');
          const text = box.textContent || '';
          const invalidOk = ctrl.setRepositoryMetadata({ scientific_pass: true });
          const state = ctrl.getState();
          ctrl.destroy();
          box.remove();
          return { mounted: true, hasHold: text.includes('HOLD') || JSON.stringify(state).includes('HOLD'), stateKeys: Object.keys(state || {}), invalidAccepted: invalidOk };
        })()`);
        report.extensions.pr700_spatial_graph = { status: 'VERIFIED_OVERLAY', detail: res700 };
      } else {
        report.extensions.pr700_spatial_graph = { status: 'NOT_PRESENT_IN_CHECKOUT', httpStatus: check700.status };
      }

      const check701 = await fetch(`${baseUrl}/static/sci_viz/index.html`);
      if (check701.status === 200) {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/sci_viz/index.html` });
        await cdp.waitFor("!!document.body && document.body.textContent.trim().length > 80", 'sci_viz rendered');
        const txt = await cdp.evaluate('document.body.textContent');
        const hasHold = txt.includes('HOLD / CONDITIONAL');
        const hasSciFalse = txt.includes('scientific_pass') && txt.includes('false');
        const hasUnavail = txt.includes('UNAVAILABLE');
        await cdp.captureShot(opts.screenshotsDir, `sci-viz-${opts.fixtureMode}.png`);
        report.extensions.pr701_sci_viz = {
          status: hasHold && hasSciFalse ? 'VERIFIED_OVERLAY' : 'FAIL',
          hasHold,
          hasSciFalse,
          hasUnavail,
        };
      } else {
        report.extensions.pr701_sci_viz = { status: 'NOT_PRESENT_IN_CHECKOUT', httpStatus: check701.status };
      }

      const check702 = await fetch(`${baseUrl}/static/spatial_interaction_adapter.js`);
      if (check702.status === 200) {
        const ccHtml = await (await fetch(`${baseUrl}/command-center`)).text();
        report.extensions.pr702_spatial_a11y = {
          status: 'PRESENT_IN_CHECKOUT',
          command_center_wiring: ccHtml.includes('spatial_interaction_adapter.js') ? 'WIRED' : 'UNWIRED',
        };
      } else {
        report.extensions.pr702_spatial_a11y = { status: 'NOT_PRESENT_IN_CHECKOUT', httpStatus: check702.status };
      }

      return `pr700=${report.extensions.pr700_spatial_graph.status}, pr701=${report.extensions.pr701_sci_viz.status}, pr702=${report.extensions.pr702_spatial_a11y.status}`;
    });

    // Zero unexpected runtime/console errors
    await recordCheck('zero_runtime_console_errors', async () => {
      assert.deepEqual(cdp.runtimeErrors, [], `Unhandled runtime exceptions: ${JSON.stringify(cdp.runtimeErrors)}`);
      // Filter expected synthetic 503/network-abort log messages and /favicon.ico 404 (matches tests/pages/test_pages_load.py)
      const unexpectedConsole = cdp.consoleErrors.filter(line =>
        !line.includes('/favicon.ico') &&
        !line.includes('status of 503') &&
        !line.includes('ERR_CONNECTION_REFUSED') &&
        !line.includes('Failed to load resource: net::ERR_FAILED') &&
        !line.includes('Failed to load resource: net::ERR_ABORTED')
      );
      const favicon404s = cdp.consoleErrors.filter(line => line.includes('/favicon.ico')).length;
      if (favicon404s > 0) {
        addDefect(
          'NTS-DEFECT-FAVICON-404',
          'Awareness Studio Web Shell',
          'low',
          'apps/awareness_studio/src/awareness_studio/web/static/command_center.html',
          'Command Centre HTML omits a favicon link and FastAPI does not serve /favicon.ico, causing browser 404 console errors on navigation.',
          `observed ${favicon404s} /favicon.ico 404 console entries`,
        );
      }
      assert.deepEqual(unexpectedConsole, [], `Unexpected console errors: ${JSON.stringify(unexpectedConsole)}`);
      return `runtimeErrors=0, filteredConsoleErrors=${unexpectedConsole.length} (raw=${cdp.consoleErrors.length}, favicon404s=${favicon404s})`;
    });

    report.runtimeErrors = cdp.runtimeErrors;
    report.consoleErrors = cdp.consoleErrors;
    report.sameOriginFailures = cdp.sameOriginFailures;
    report.externalRequestsBlocked = [...cdp.externalRequestsBlocked].sort();
  } finally {
    cdp?.close();
    if (browser && !browserExited && browser.pid) {
      const exited = new Promise(resolve => browser.once('exit', resolve));
      browser.kill();
      await Promise.race([exited, sleep(4000)]);
    }
    if (browserExited || !browser?.pid) {
      await rm(profileDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    }
  }

  if (opts.reportOut) {
    await mkdir(path.dirname(path.resolve(opts.reportOut)), { recursive: true });
    await writeFile(opts.reportOut, JSON.stringify(report, null, 2), 'utf8');
  }

  const failed = Object.entries(report.checks).filter(([, v]) => v.status === 'FAIL');
  console.log(JSON.stringify({
    browser: `${report.environment.browserProduct}/${report.environment.browserVersion}`,
    fixtureMode: report.fixtureMode,
    passed: Object.keys(report.checks).length - failed.length,
    failed: failed.length,
    defects: report.defects.map(d => d.id),
    extensions: report.extensions,
  }));
  if (failed.length > 0) {
    console.error('Failed checks:', JSON.stringify(failed, null, 2));
    process.exitCode = 1;
  }
}

run().catch(err => {
  console.error(err);
  process.exit(1);
});
