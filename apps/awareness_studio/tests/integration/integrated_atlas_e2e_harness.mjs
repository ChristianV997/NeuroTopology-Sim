// Independent Real-FastAPI + CDP verification harness for #705 Integrated Unified 3D Atlas.
// Complements (never duplicates or modifies) #705 shared files or unified-atlas-browser.yml.
//
// Requires integrated mount controls (#700/#701/#702/#704 wired in unified_spatial.html): fails
// immediately if not mounted (never skips silently). Uses deterministic local three@0.166.1 assets
// via CDP Fetch (--three-root) with zero external network traffic in CI.

import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';

function parseArgs(argv) {
  const opts = {
    baseUrl: '',
    browserBin: process.env.NTS_E2E_BROWSER_BIN || process.env.CHROME_BIN || '',
    threeRoot: process.env.NTS_E2E_THREE_ROOT || '',
    fixtureMode: 'populated_bound',
    blockCdn: false,
    webglDisabled: false,
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--three-root') opts.threeRoot = argv[++i] || '';
    else if (a === '--fixture-mode') opts.fixtureMode = argv[++i] || 'populated_bound';
    else if (a === '--block-cdn') opts.blockCdn = true;
    else if (a === '--webgl-disabled') opts.webglDisabled = true;
    else if (a === '--report-out') opts.reportOut = argv[++i] || '';
    else if (a === '--screenshots-dir') opts.screenshotsDir = argv[++i] || '';
  }
  return opts;
}

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function isLoopback(urlStr) {
  try {
    const u = new URL(urlStr);
    return ['data:', 'blob:', 'about:'].includes(u.protocol) ||
      ['127.0.0.1', 'localhost', '[::1]'].includes(u.hostname);
  } catch {
    return true;
  }
}

function isPinnedThreeUrl(urlStr) {
  try {
    const u = new URL(urlStr);
    return u.hostname === 'cdn.jsdelivr.net' && u.pathname.startsWith('/npm/three@0.166.1/');
  } catch {
    return false;
  }
}

function mimeFor(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  if (ext === '.js' || ext === '.mjs') return 'text/javascript; charset=utf-8';
  if (ext === '.wasm') return 'application/wasm';
  if (ext === '.css') return 'text/css; charset=utf-8';
  if (ext === '.json') return 'application/json; charset=utf-8';
  return 'application/octet-stream';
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
    '--window-size=1440,960',
  ];
  if (process.platform === 'linux' && process.env.CI === 'true') {
    args.push('--no-sandbox');
  }
  args.push('about:blank');
  return spawn(browserBin, args, { stdio: ['ignore', 'ignore', 'pipe'] });
}

async function waitForDevTools(browser) {
  let stderr = '';
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`DevTools startup timeout. stderr: ${stderr || '(empty)'}`)), 20000);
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

async function createCdpSession(wsUrl, { threeRoot, blockCdn }) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let nextId = 0;
  const pending = new Map();
  const runtimeErrors = [];
  const consoleErrors = [];
  const localThreeServed = new Set();
  const externalRequestsBlocked = new Set();
  const externalRequestsAllowed = new Set();
  const faultRules = [];
  const heldRequests = [];

  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject, method });
    try { ws.send(JSON.stringify({ id, method, params })); }
    catch (err) { pending.delete(id); reject(err); }
  });
  const safeCall = (method, params = {}) => call(method, params).catch(() => null);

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
      const d = msg.params.exceptionDetails;
      runtimeErrors.push(`${d.text}: ${d.exception?.description || ''}`);
      return;
    }
    if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
      const entry = msg.params.entry;
      if (entry.url && !isLoopback(entry.url) && blockCdn) return;
      consoleErrors.push(`${entry.source}: ${entry.text} (${entry.url || 'no-url'})`);
      return;
    }
    if (msg.method === 'Fetch.requestPaused') {
      const { requestId, request } = msg.params;
      const url = request.url;

      if (!isLoopback(url)) {
        if (!blockCdn && threeRoot && isPinnedThreeUrl(url)) {
          const rel = new URL(url).pathname.replace(/^\/npm\/three@0\.166\.1\//, '');
          const resolvedRoot = path.resolve(threeRoot);
          const candidate = path.resolve(resolvedRoot, rel);
          if (candidate.startsWith(resolvedRoot + path.sep)) {
            readFile(candidate)
              .then(bytes => {
                localThreeServed.add(url);
                return safeCall('Fetch.fulfillRequest', {
                  requestId,
                  responseCode: 200,
                  responseHeaders: [
                    { name: 'Content-Type', value: mimeFor(candidate) },
                    { name: 'Access-Control-Allow-Origin', value: '*' },
                  ],
                  body: bytes.toString('base64'),
                });
              })
              .catch(() => {
                externalRequestsBlocked.add(url);
                safeCall('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' });
              });
            return;
          }
        }
        externalRequestsBlocked.add(url);
        safeCall('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' });
        return;
      }

      const idx = faultRules.findIndex(r => r.matches(url, request.method));
      if (idx >= 0) {
        const rule = faultRules[idx];
        if (rule.once) faultRules.splice(idx, 1);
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
    const res = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (res.exceptionDetails) {
      throw new Error(`JS exception: ${res.exceptionDetails.text} ${res.exceptionDetails.exception?.description || ''}`);
    }
    return res.result?.value;
  };

  const waitFor = async (expression, label, timeoutMs = 25000) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (await evaluate(expression)) return true;
      await sleep(80);
    }
    const diag = await evaluate("({status: document.querySelector('#status')?.textContent, frameMsg: document.querySelector('#frame-message')?.textContent, label: document.querySelector('#frame-label')?.textContent, researchStatus: document.querySelector('#research-panel p[role=status]')?.textContent})").catch(() => ({}));
    throw new Error(`Timed out waiting for: ${label}; diag=${JSON.stringify(diag)}`);
  };

  const captureShot = async (shotsDir, filename) => {
    if (!shotsDir) return;
    await mkdir(shotsDir, { recursive: true });
    const res = await call('Page.captureScreenshot', { format: 'png' });
    await writeFile(path.join(shotsDir, filename), Buffer.from(res.data, 'base64'));
  };

  const dispatchKey = async (key, code, windowsVirtualKeyCode, modifiers = 0) => {
    const text = key === 'Enter' ? '\r' : (key === ' ' ? ' ' : (key.length === 1 && !(modifiers & 6) ? key : undefined));
    await call('Input.dispatchKeyEvent', {
      type: 'keyDown', key, code, windowsVirtualKeyCode, modifiers,
      ...(text !== undefined ? { text, unmodifiedText: text } : {}),
    });
    await call('Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode, modifiers });
  };

  const addFault = rule => { faultRules.push(rule); };
  const clearFaults = () => {
    faultRules.length = 0;
    while (heldRequests.length) {
      const h = heldRequests.pop();
      safeCall('Fetch.failRequest', { requestId: h.requestId, errorReason: 'Aborted' });
    }
  };
  const releaseHeld = async (id, body, status = 200) => {
    const idx = heldRequests.findIndex(h => h.id === id);
    if (idx < 0) return { found: false, abortedByClient: false };
    const item = heldRequests.splice(idx, 1)[0];
    try {
      await call('Fetch.fulfillRequest', { requestId: item.requestId, ...fulfillJson(body, status) });
      return { found: true, abortedByClient: false };
    } catch {
      return { found: true, abortedByClient: true };
    }
  };
  const waitForHeld = async (id, timeoutMs = 8000) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (heldRequests.some(h => h.id === id)) return true;
      await sleep(25);
    }
    throw new Error(`Timed out waiting for held request: ${id}`);
  };
  const close = () => { clearFaults(); ws.close(); };

  return {
    call, evaluate, waitFor, captureShot, dispatchKey,
    addFault, clearFaults, releaseHeld, waitForHeld, close,
    runtimeErrors, consoleErrors, localThreeServed, externalRequestsBlocked, externalRequestsAllowed,
  };
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl) throw new Error('--base-url is required');
  if (!opts.browserBin) throw new Error('--browser-bin is required');
  if (!opts.blockCdn && !opts.threeRoot) {
    throw new Error('--three-root (local pinned three@0.166.1) is required unless --block-cdn is explicitly set');
  }
  if (!globalThis.WebSocket) throw new Error('Node >= 22 with built-in WebSocket is required');

  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const renderMode = opts.webglDisabled ? 'webgl_disabled' : (opts.blockCdn ? 'blocked_cdn' : 'local_three_3d');

  const report = {
    schema_version: 'nts-integrated-atlas-e2e-report/v1',
    baseUrl,
    fixtureMode: opts.fixtureMode,
    renderMode,
    threeRootUsed: opts.blockCdn ? null : opts.threeRoot,
    checks: {},
    fixedIn705: {},
    defects: [],
    environment: {
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      browserBin: opts.browserBin,
      browserProduct: 'unknown',
      browserVersion: 'unknown',
    },
    runtimeErrors: [],
    consoleErrors: [],
    localThreeServed: [],
    externalRequestsBlocked: [],
    externalRequestsAllowed: [],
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

  const addDefect = (id, owner, severity, file, summary, evidence, repro) => {
    if (!report.defects.some(d => d.id === id)) {
      report.defects.push({ id, owner, severity, file, summary, evidence, repro });
    }
  };

  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-705-e2e-'));
  let browser, browserExited = false, cdp;

  try {
    browser = launchBrowser(opts.browserBin, profileDir);
    browser.once('exit', () => { browserExited = true; });
    const endpoint = await waitForDevTools(browser);
    const ver = await (await fetch(`http://${endpoint.host}/json/version`)).json();
    const parts = String(ver.Browser || 'unknown/unknown').split('/');
    report.environment.browserProduct = parts[0] || 'unknown';
    report.environment.browserVersion = parts.slice(1).join('/') || 'unknown';

    const pages = await (await fetch(`http://${endpoint.host}/json/list`)).json();
    const page = pages.find(p => p.type === 'page');
    assert.ok(page, 'No page target found');

    cdp = await createCdpSession(page.webSocketDebuggerUrl, { threeRoot: opts.threeRoot, blockCdn: opts.blockCdn });
    await cdp.call('Runtime.enable');
    await cdp.call('Page.enable');
    await cdp.call('Log.enable');
    await cdp.call('Fetch.enable', { patterns: [{ urlPattern: '*', requestStage: 'Request' }] });
    if (opts.webglDisabled) {
      await cdp.call('Page.addScriptToEvaluateOnNewDocument', {
        source: `(() => {
          const orig = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function(type, ...args) {
            if (typeof type === 'string' && /webgl/i.test(type)) return null;
            return orig.call(this, type, ...args);
          };
        })();`,
      });
    }
    await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

    // 1. Require integrated atlas navigation & scientific inspector to be mounted (NO silent skip)
    await recordCheck('require_integrated_atlas_mounted', async () => {
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center` });
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'command center spatial deck');
      assert.equal(await cdp.evaluate("!!document.querySelector('a[href=\"/static/unified_spatial.html\"]')"), true, 'Missing sidebar Unified 3D Atlas link');
      assert.equal(await cdp.evaluate("!!document.querySelector('#spatial-command-root a[href=\"/static/unified_spatial.html\"]')"), true, 'Missing deck Unified 3D Atlas link');

      await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
      await cdp.waitFor(
        "document.querySelectorAll('[data-view]').length === 5 && document.querySelectorAll('.viewport-bar button').length >= 2",
        'unified atlas 5 views and a11y controls',
      );
      const mounted = await cdp.evaluate(`({
        depsBtn: !!document.querySelector('[data-research-view="dependencies"]'),
        measBtn: !!document.querySelector('[data-research-view="measurements"]'),
        researchPanel: !!document.querySelector('#research-panel'),
        inspectorHost: !!document.querySelector('#atlas-scientific-inspector'),
        anatomyContext: !!document.querySelector('#anatomy-context') &&
          !!window.NTSAnatomyRegistrationBridge,
        accessibilityCompanion: !!document.querySelector('#atlas-accessibility-host .nts-atlas-a11y'),
        parcelSelect: !!document.querySelector('#parcel'),
        shortcutsBtn: Array.from(document.querySelectorAll('.viewport-bar button')).some(b => b.textContent.trim() === 'Keyboard shortcuts'),
        reduceMotionBtn: Array.from(document.querySelectorAll('.viewport-bar button')).some(b => b.textContent.trim() === 'Reduce motion'),
      })`);
      for (const [k, v] of Object.entries(mounted)) {
        assert.equal(v, true, `Integrated #705 control not mounted: ${k}`);
      }
      const txt = await cdp.evaluate('document.body.textContent');
      for (const g of ['HOLD / CONDITIONAL', 'scientific_pass=false', 'DIAGNOSTIC_FLOAT_ONLY', 'separate coordinate frames']) {
        assert.ok(txt.includes(g), `Missing governance/frame disclosure: ${g}`);
      }
      return `All 7 views, inspector, parcel select, shortcuts, and motion toggle mounted cleanly.`;
    });

    // 2. Mode-dependent 3D checks OR blocked-CDN / WebGL-disabled fail-closed checks
    if (opts.webglDisabled || opts.blockCdn) {
      await recordCheck('atlas_fail_closed_without_renderer', async () => {
        if (opts.webglDisabled) {
          await cdp.waitFor(
            "/unavailable|could not|webgl/i.test(document.querySelector('#status')?.textContent || '')",
            'WebGL error notice',
            10000,
          );
          const status = await cdp.evaluate("document.querySelector('#status')?.textContent || ''");
          assert.ok(/unavailable|could not|webgl/i.test(status), `Expected WebGL error notice, got: ${status}`);
        } else {
          await cdp.waitFor(
            "/unavailable|not ready|failed/i.test(document.querySelector('#status')?.textContent || '')",
            'blocked CDN anatomy notice',
            25000,
          );
        }
        assert.equal(await cdp.evaluate("document.querySelector('#part-select')?.options.length || 0"), 1, 'Must not fabricate structures without renderer');
        await cdp.captureShot(opts.screenshotsDir, `705-atlas-anatomy-${renderMode}.png`);

        // In #705, blocked CDN on holo_atlas triggers immediate fatal error postMessage (or 20s watchData fallback)
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor(
          "document.querySelector('#status')?.textContent.toLowerCase().includes('unavailable') || document.querySelector('#status')?.textContent.toLowerCase().includes('failed')",
          'blocked-CDN or WebGL-disabled EEG fail closed',
          24000,
        );
        const eegStatus = await cdp.evaluate("document.querySelector('#status')?.textContent || ''");
        report.fixedIn705.blockedCdnEegRecovered = !/loading dataset viewer/i.test(eegStatus);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements')?.children.length || 0"), 0, 'Must not invent EEG values');
        await cdp.captureShot(opts.screenshotsDir, `705-atlas-eeg-${renderMode}.png`);

        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor(
          "['unavailable', 'failed', '3d renderer', 'webgl'].some(k => (document.querySelector('#status')?.textContent || '').toLowerCase().includes(k))",
          'connectome fail closed without renderer',
          24000,
        );
        return `Verified honest fail-closed UI in ${renderMode} mode (eegStatus="${eegStatus}").`;
      });
    } else if (opts.fixtureMode === 'legacy_unbound') {
      await recordCheck('legacy_unbound_fixtures_abstain', async () => {
        await cdp.waitFor("document.querySelector('#part-select')?.options.length > 50", 'reference anatomy loaded', 40000);
        // Connectome & EEG in legacy sample_data.py lack Schaefer-100 / subject_id / coordinate_frame -> MUST abstain!
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset unavailable') || document.querySelector('#status')?.textContent.includes('No valid labeled connectome')", 'legacy connectome abstains', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#subject')?.options.length || 0"), 0, 'Legacy 3-centroid connectome must abstain');

        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor(
          "(document.querySelector('#status')?.textContent || '').toLowerCase().includes('unavailable') || (document.querySelector('#frame-detail')?.textContent || '').toLowerCase().includes('unavailable')",
          'legacy unbound EEG abstains',
          25000,
        );
        assert.equal(await cdp.evaluate("document.querySelector('#measurements')?.children.length || 0"), 0, 'Legacy unbound EEG must not fabricate values');
        await cdp.captureShot(opts.screenshotsDir, '705-legacy-unbound-abstention.png');
        return 'Confirmed #705 strictly abstains on legacy unbound sample_data.py artifacts (both Schaefer-100 and ds005620).';
      });
    } else {
      // Full compliant synthetic #705 3D verification using local pinned three@0.166.1
      await recordCheck('anatomy_selection_and_inspector', async () => {
        await cdp.waitFor("document.querySelector('#part-select')?.options.length > 50", 'brain.glb named structures loaded', 45000);
        const total = await cdp.evaluate("document.querySelector('#part-select').options.length - 1");
        assert.ok(await cdp.evaluate("document.querySelector('#anatomy-frame').contentDocument?.querySelector('canvas')?.width > 0"));

        await cdp.evaluate("(() => { const inp = document.querySelector('#part-search'); inp.value = 'hippocampus'; inp.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.evaluate("(() => { const sel = document.querySelector('#part-select'); sel.selectedIndex = 1; sel.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection')?.textContent.toLowerCase().includes('hippocampus')", 'anatomy selection label');
        await cdp.waitFor("document.querySelector('#atlas-scientific-inspector')?.textContent.includes('Selected Entity') && document.querySelector('#atlas-scientific-inspector')?.textContent.toLowerCase().includes('hippocampus')", 'scientific inspector updated for anatomy');
        await cdp.evaluate("(() => { const s = document.querySelector('#side'); s.value = 'left'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.evaluate("(() => { const o = document.querySelector('#opacity'); o.value = '0.35'; o.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.captureShot(opts.screenshotsDir, '705-anatomy-selected.png');
        return `parts=${total}; hippocampus selected; inspector & opacity=0.35 verified.`;
      });

      await recordCheck('connectome_selection_clear_threshold_subject', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome ready', 35000);
        const nParcels = await cdp.evaluate("document.querySelector('#parcel').options.length - 1");
        assert.equal(nParcels, 100, `Expected 100 Schaefer parcels, got ${nParcels}`);
        assert.equal(await cdp.evaluate("document.querySelector('#subject').value"), 'sub-01');
        assert.ok(await cdp.evaluate("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('2 displayed edges')"));

        // Select parcel 1 -> verify #selection & #atlas-scientific-inspector -> clear explicitly
        await cdp.evaluate("(() => { const p = document.querySelector('#parcel'); p.selectedIndex = 1; p.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection')?.textContent.includes('Left_Frontal_Synth')", 'parcel 1 selected');
        await cdp.waitFor("document.querySelector('#atlas-scientific-inspector')?.textContent.includes('Left_Frontal_Synth')", 'inspector updated for connectome parcel');
        await cdp.captureShot(opts.screenshotsDir, '705-connectome-parcel-selected.png');

        await cdp.evaluate("(() => { const p = document.querySelector('#parcel'); p.value = ''; p.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection').textContent === '' && document.querySelector('#parcel').value === ''", 'explicit parcel clear');

        // Re-select parcel 1, then change threshold -> redraw clears old selection & drops edges 2 -> 1
        await cdp.evaluate("(() => { const p = document.querySelector('#parcel'); p.selectedIndex = 1; p.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection')?.textContent.includes('Left_Frontal_Synth')", 'parcel 1 re-selected before threshold');
        await cdp.evaluate("(() => { const t = document.querySelector('#threshold'); t.value = '0.55'; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection').textContent === '' && document.querySelector('#parcel').value === ''", 'threshold redraw cleared selection');
        await cdp.waitFor("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('1 displayed edges')", 'threshold filtered to 1 edge');

        // Switch connectome subject sub-01 -> sub-02 -> sub-01
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('sub-02') && document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome switched to sub-02');
        await cdp.evaluate("(() => { const t = document.querySelector('#threshold'); t.value = '0.30'; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('sub-02')", 'sub-02 threshold restored');
        return `100 parcels, explicit clear, redraw clear on threshold=0.55 (2->1 edges), inspector sync, and sub-01->sub-02 switch verified.`;
      });

      await recordCheck('eeg_missing_band_abstention_and_topology_mapper', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'EEG sub-01 alpha ready', 35000);
        const mText = await cdp.evaluate("document.querySelector('#measurements').textContent");
        assert.ok(mText.includes('0.350') && mText.includes('0.200'), `Unexpected EEG measurements: ${mText}`);
        await cdp.captureShot(opts.screenshotsDir, '705-eeg-sub01-alpha.png');

        // Missing band abstention on sub-02 (omits beta in awake)
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'sub-02 alpha ready');
        await cdp.evaluate("(() => { const b = document.querySelector('#band'); b.value = 'beta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable') && !document.querySelector('#frame-message').hidden", 'sub-02 missing beta abstention');
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0, 'Missing beta fabricated values');
        await cdp.captureShot(opts.screenshotsDir, '705-eeg-missing-beta-abstention.png');

        // Restore alpha on sub-01 + sedated + overlays
        await cdp.evaluate("(() => { const b = document.querySelector('#band'); b.value = 'alpha'; b.dispatchEvent(new Event('change', { bubbles: true })); const s = document.querySelector('#subject'); s.value = 'sub-01'; s.dispatchEvent(new Event('change', { bubbles: true })); const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready') && document.querySelector('#frame-message').hidden", 'sub-01 sedated restored');

        // Topology view
        await cdp.evaluate("document.querySelector('[data-view=\"topology\"]').click()");
        await cdp.waitFor("document.querySelector('#frame-label').textContent.includes('Sensor topology') && document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'topology ready');
        assert.ok(await cdp.evaluate("document.querySelector('#measurements').textContent.includes('Exported H1 birth pairs: 1')"));
        for (const id of ['betti', 'h1', 'phase']) {
          await cdp.evaluate(`(() => { const el = document.getElementById('${id}'); el.checked = !el.checked; el.dispatchEvent(new Event('change')); })()`);
        }
        await sleep(120);
        await cdp.captureShot(opts.screenshotsDir, '705-topology.png');

        // Mapper view
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("document.querySelector('#frame-label').textContent.includes('non-spatial') && document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'mapper ready');
        await cdp.captureShot(opts.screenshotsDir, '705-mapper.png');
        return 'Bound EEG, missing-beta abstention, sedated condition, Topology (H1=1), and Mapper verified.';
      });

      await recordCheck('research_graph_scientific_panels_and_focus_restoration', async () => {
        // 06 Research inventory -> focus lands on #research-panel h2 -> interact with #700 -> Return restores focus!
        await cdp.evaluate("document.querySelector('[data-research-view=\"dependencies\"]').click()");
        await cdp.waitFor("document.querySelector('#research-panel .nts-sge') && !document.querySelector('#research-panel').hidden", 'research graph mounted');
        assert.equal(await cdp.evaluate("document.activeElement === document.querySelector('#research-panel h2')"), true, 'Opening research graph must focus heading');
        assert.equal(await cdp.evaluate("document.querySelector('.viewport').hidden && document.querySelector('.inspector').hidden"), true);
        // Switch #700 modes inside #research-panel
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent.trim() === 'Evidence')?.click()");
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent.trim() === 'Computational DAG')?.click()");
        await cdp.captureShot(opts.screenshotsDir, '705-research-graph-panel.png');

        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Return to visualization').click()");
        await cdp.waitFor("document.querySelector('#research-panel').hidden", 'research graph hidden');
        assert.equal(await cdp.evaluate("document.activeElement === document.querySelector('[data-research-view=\"dependencies\"]')"), true, 'Return must restore focus to dependencies button');

        // 07 Scientific panels -> explicit UNAVAILABLE measurements -> Return restores focus!
        await cdp.evaluate("document.querySelector('[data-research-view=\"measurements\"]').click()");
        await cdp.waitFor("!!document.querySelector('#research-panel .sv-panel') && !document.querySelector('#research-panel').hidden", 'scientific panels mounted');
        assert.equal(await cdp.evaluate("document.activeElement === document.querySelector('#research-panel h2')"), true, 'Opening scientific panels must focus heading');
        const panelTxt = await cdp.evaluate("document.querySelector('#research-panel').textContent");
        assert.ok(panelTxt.includes('UNAVAILABLE') && panelTxt.includes('HOLD / CONDITIONAL'), 'Scientific panel must keep explicit missingness & HOLD posture');
        await cdp.captureShot(opts.screenshotsDir, '705-scientific-panels.png');

        // Check SVG clipping fix from #701 @ 08c6d542 on /static/sci_viz/index.html too
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Return to visualization').click()");
        await cdp.waitFor("document.querySelector('#research-panel').hidden", 'scientific panels hidden');
        assert.equal(await cdp.evaluate("document.activeElement === document.querySelector('[data-research-view=\"measurements\"]')"), true, 'Return must restore focus to measurements button');

        // Keyboard shortcuts modal + Escape/Close focus restoration + Reduce motion + same-origin iframe shortcuts
        await cdp.evaluate("document.querySelector('[data-view=\"anatomy\"]').click()");
        await cdp.evaluate("Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Keyboard shortcuts').click()");
        await cdp.waitFor("document.querySelector('.nts-a11y-dialog-backdrop') && !document.querySelector('.nts-a11y-dialog-backdrop').hidden", 'shortcut dialog open');
        await cdp.dispatchKey('Escape', 'Escape', 27);
        await cdp.waitFor("document.querySelector('.nts-a11y-dialog-backdrop')?.hidden === true", 'shortcut dialog closed on Escape');
        assert.equal(await cdp.evaluate("document.activeElement?.textContent?.trim()"), 'Keyboard shortcuts', 'Escape must restore focus to Keyboard shortcuts button');

        await cdp.evaluate("Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Reduce motion').click()");
        assert.equal(await cdp.evaluate("Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Reduce motion').getAttribute('aria-pressed')"), 'true');

        // Verify iframe same-origin shortcut forwarding ('2' -> EEG view)
        await cdp.evaluate("document.querySelector('#anatomy-frame').contentWindow.focus()");
        await cdp.dispatchKey('2', 'Digit2', 50);
        await cdp.waitFor("document.querySelector('[data-view=\"eeg\"]').getAttribute('aria-pressed') === 'true'", 'iframe key 2 switched to EEG');
        return 'Research graph, scientific panels, focus restoration on return/Escape, Reduce motion, and iframe shortcuts verified.';
      });
    }

    // 3. Stale responses, async race & malformed envelopes
    await recordCheck('stale_responses_and_malformed_envelopes', async () => {
      await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
      await cdp.waitFor("!!document.querySelector('#selection') && !!document.querySelector('[data-research-view=\"dependencies\"]')", 'ready for stale & malformed tests');

      // 3a. postMessage stale requestId / wrong subject / wrong threshold / wrong source / wrong namespace rejection
      const before = await cdp.evaluate("({ sel: document.querySelector('#selection').textContent, meas: document.querySelector('#measurements').textContent })");
      await cdp.evaluate(`(() => {
        window.postMessage({ namespace: 'wrong', frame: 'data', type: 'state', state: { view: 'eeg', requestId: 99999 }, available: true, values: [{ zone: 'FORGED', value: 0.99 }] }, location.origin);
        window.postMessage({ namespace: 'nts-atlas', frame: 'anatomy', type: 'selected', id: 'FORGED_ID' }, location.origin);
        window.postMessage({ namespace: 'nts-atlas', frame: 'graph', type: 'selection', label: 'STALE_PARCEL', index: 0, requestId: -1, subject: 'wrong', threshold: 0.9 }, location.origin);
      })()`);
      await sleep(150);
      const after = await cdp.evaluate("({ sel: document.querySelector('#selection').textContent, meas: document.querySelector('#measurements').textContent })");
      assert.deepEqual(after, before, 'Forged/stale postMessage mutated DOM');

      // 3b. Stale /command-center/research-workflow race in [data-research-view="dependencies"]
      const wfBase = {
        schema_version: 'nts-research-workflow-ui/v1', standing: 'HOLD / CONDITIONAL',
        scientific_pass: false, asankhata_firewall_intact: true, numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
        stages: [{ id: 'prepare', label: 'Prepare', description: 'Inputs' }],
        lanes: [{ id: 'fresh-lane', label: 'FRESH_705_LANE', stage: 'prepare', status: 'CODE_PRESENT', description: 'fresh' }],
        gates: [{ id: 'g', label: 'Exec', status: 'HOLD', detail: 'hold' }],
      };
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'hold', id: 'wf-705-stale', once: true });
      await cdp.evaluate("document.querySelector('[data-research-view=\"dependencies\"]').click()");
      await cdp.waitForHeld('wf-705-stale', 10000);
      cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: wfBase, once: true });
      await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Refresh inventory').click()");
      await cdp.waitFor("/\\bnodes=\\d+\\/3\\b/.test(document.querySelector('#research-panel')?.textContent || '')", 'fresh 705 research graph (1 stage + 1 lane + 1 gate = 3 total)');
      const rel = await cdp.releaseHeld('wf-705-stale', {
        ...wfBase,
        lanes: [
          { id: 'stale-lane-1', label: 'STALE_705_1', stage: 'prepare', status: 'CODE_PRESENT', description: 'stale 1' },
          { id: 'stale-lane-2', label: 'STALE_705_2', stage: 'prepare', status: 'CODE_PRESENT', description: 'stale 2' },
          { id: 'stale-lane-3', label: 'STALE_705_3', stage: 'prepare', status: 'CODE_PRESENT', description: 'stale 3' },
          { id: 'stale-lane-4', label: 'STALE_705_4', stage: 'prepare', status: 'CODE_PRESENT', description: 'stale 4' },
        ],
      });
      await sleep(200);
      const panelText = await cdp.evaluate("document.querySelector('#research-panel').textContent");
      assert.ok(/\bnodes=\d+\/3\b/.test(panelText) && !/\bnodes=\d+\/6\b/.test(panelText), `Stale research workflow overwrote panel (aborted=${rel.abortedByClient}): ${panelText}`);

      // 3c. Malformed research-workflow (scientific_pass=true, dup id, VALIDATED) & malformed overview -> both abstain!
      for (const badWf of [
        { ...wfBase, scientific_pass: true },
        { ...wfBase, lanes: [wfBase.lanes[0], { ...wfBase.lanes[0] }] },
        { ...wfBase, lanes: [{ ...wfBase.lanes[0], status: 'VALIDATED' }] },
      ]) {
        cdp.clearFaults();
        cdp.addFault({ matches: u => u.includes('/command-center/research-workflow'), action: 'fulfill', status: 200, body: badWf });
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Refresh inventory').click()");
        await cdp.waitFor("document.querySelector('#research-panel').textContent.includes('Unavailable or incompatible inventory')", 'malformed research-workflow abstained');
      }
      cdp.clearFaults();

      cdp.addFault({
        matches: u => u.includes('/command-center/overview'),
        action: 'fulfill', status: 200,
        body: { schema_version: 'command-center-overview/v2', scientific_pass: true, claim_scope: 'research_operations_inventory_not_clinical_or_physical_proof', data_mode: 'unavailable' },
      });
      await cdp.evaluate("document.querySelector('[data-research-view=\"measurements\"]').click()");
      await cdp.waitFor("document.querySelector('#research-panel').textContent.includes('Unavailable or incompatible inventory')", 'malformed overview abstained');
      cdp.clearFaults();

      // 3d. Malformed connectome envelope (wrong atlas, 99 centroids) on fresh reload fails closed
      cdp.addFault({
        matches: u => u.includes('/fmri-connectome/data?dataset=ds006644'),
        action: 'fulfill', status: 200,
        body: {
          status: 'available', dataset: 'ds006644', atlas: 'WrongAtlas', session: 'ses-02',
          n_subjects: 1, subjects: [{ id: 'bad-1', group: 'verum', graph: { centroids: [[0, 0, 0]], labels: ['A'], edges: [] } }],
        },
      });
      await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
      await cdp.waitFor("document.querySelectorAll('[data-view]').length === 5", 'reloaded for malformed connectome');
      await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
      await cdp.waitFor(
        "['Dataset unavailable', 'Dataset viewer unavailable', 'No valid labeled connectome'].some(k => (document.querySelector('#status')?.textContent || '').includes(k))",
        'malformed connectome envelope rejected',
        26000,
      );
      assert.equal(await cdp.evaluate("document.querySelector('#subject')?.options.length || 0"), 0, 'Malformed connectome must not populate subjects');
      cdp.clearFaults();
      return `Stale race (aborted=${rel.abortedByClient}), 3 malformed workflows, malformed overview, and malformed connectome envelope rejected.`;
    });

    // 4. Desktop/Mobile overflow + SVG clipping check on #701 standalone + #699 Command Centre regression checks
    await recordCheck('responsive_and_companion_checks', async () => {
      await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
      await cdp.waitFor("document.querySelectorAll('[data-view]').length === 5", 'ready for responsive check');
      const overflows = [];
      for (const vp of [{ w: 1440, h: 900, m: false }, { w: 390, h: 844, m: true }]) {
        await cdp.call('Emulation.setDeviceMetricsOverride', { width: vp.w, height: vp.h, deviceScaleFactor: 1, mobile: vp.m });
        await sleep(100);
        const res = await cdp.evaluate('({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })');
        if (res.sw > res.iw + 2) overflows.push({ ...vp, ...res });
      }
      await cdp.captureShot(opts.screenshotsDir, `705-mobile-390-${renderMode}.png`);
      await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
      assert.equal(overflows.length, 0, `Unified atlas overflow: ${JSON.stringify(overflows)}`);

      // Verify whether #701 paired forest-plot SVG clipping (NTS-DEFECT-SCIVIZ-SVG-CLIP) is fixed in #705
      await cdp.call('Page.navigate', { url: `${baseUrl}/static/sci_viz/index.html` });
      await cdp.waitFor("!!document.querySelector('#sv-panel-paired svg')", 'sci_viz standalone loaded');
      const clipped = await cdp.evaluate(`(() => {
        const svg = document.querySelector('#sv-panel-paired svg');
        const vb = svg.viewBox.baseVal;
        return Array.from(svg.querySelectorAll('text')).map(t => {
          const bb = t.getBBox();
          return { text: t.textContent, x: +bb.x.toFixed(1), right: +(bb.x + bb.width).toFixed(1), vbW: vb.width };
        }).filter(r => r.x < -0.5 || r.right > r.vbW + 0.5);
      })()`);
      report.fixedIn705.sciVizSvgClip = clipped.length === 0;
      if (clipped.length > 0) {
        addDefect('NTS-DEFECT-SCIVIZ-SVG-CLIP', 'Codex (#705) / Agent B (#701)', 'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/sci_viz/charts.js',
          'Paired-comparison forest-plot SVG still clips labels past viewBox.', JSON.stringify(clipped), 'Open /static/sci_viz/index.html');
      }

      // Check Command Centre overview contract fix & remaining #699 defects (initial aria-current, unlockXR, favicon)
      cdp.addFault({ matches: u => u.includes('/command-center/overview'), action: 'fulfill', status: 200, body: { scientific_pass: true } });
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center` });
      await cdp.waitFor("document.querySelector('#backend-pill')?.textContent.includes('BACKEND UNAVAILABLE')", 'overview 200 sci_pass=true rejected in #705');
      report.fixedIn705.overviewContractHardened = true;
      const staleAria = await cdp.evaluate("document.querySelector('[aria-current=\"page\"]')?.dataset.workspace || ''");
      if (staleAria === 'overview') {
        addDefect('NTS-DEFECT-INITIAL-ARIA-CURRENT', 'Codex (#699 / #705)', 'low',
          'apps/awareness_studio/src/awareness_studio/web/static/command_center.html',
          'Initial HTML marks Overview aria-current="page" while JS defaults to spatial; failed/rejected initial /overview leaves Overview highlighted.',
          `aria-current=${staleAria}`, 'Load /command-center when /command-center/overview fails.');
      }
      cdp.clearFaults();

      // Check XR unlock defect in spatial_command.js (force a fresh document load instead of same-doc hash navigation)
      await cdp.call('Page.navigate', { url: 'about:blank' });
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center#spatial` });
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'spatial loaded for XR check');
      const xrAfterRejectDisabled = await cdp.evaluate(`(async () => {
        const orig = window.NTSSpatialXR;
        const h = document.createElement('div');
        window.NTSSpatialXR = { supported: async () => true, start: async () => { throw new Error('denied'); } };
        const clean = window.NTSSpatialCommand.mount(h, { fetchJson: async () => { throw new Error('skip'); }, navigate() {} });
        await new Promise(r => setTimeout(r, 20));
        const btn = Array.from(h.querySelectorAll('button')).find(b => b.textContent === 'Enter VR');
        window.NTSSpatialXR.supported = async () => false;
        btn.click();
        await new Promise(r => setTimeout(r, 20));
        const dis = btn.disabled;
        clean(); window.NTSSpatialXR = orig;
        return dis;
      })()`);
      if (!xrAfterRejectDisabled) {
        addDefect('NTS-DEFECT-XR-UNLOCK', 'Codex (#699 / #705)', 'low',
          'apps/awareness_studio/src/awareness_studio/web/static/spatial_command.js',
          'unlockXR() unconditionally sets xr.disabled = false after VR rejection without re-checking NTSSpatialXR.supported().',
          'xr.disabled === false after rejected start when supported() became false',
          'Mount NTSSpatialCommand, click Enter VR when start() rejects, inspect button.disabled.');
      }

      return `responsive=ok; sciVizSvgClipFixed=${report.fixedIn705.sciVizSvgClip}; overviewHardened=${report.fixedIn705.overviewContractHardened}; xrAfterRejectDisabled=${xrAfterRejectDisabled}`;
    });

    // 5. Runtime / Console audit
    await recordCheck('zero_unexpected_runtime_console_errors', async () => {
      const webglRuntime = opts.webglDisabled
        ? cdp.runtimeErrors.filter(e => /Error creating WebGL context/i.test(e))
        : [];
      if (webglRuntime.length > 0) {
        addDefect('NTS-DEFECT-704-WEBGL-UNCAUGHT', 'Codex (#704 / #705)', 'low',
          'apps/awareness_studio/src/awareness_studio/web/static/brain_anatomy.html',
          'new THREE.WebGLRenderer(...) is not wrapped in try/catch, emitting uncaught WebGL context errors when WebGL is disabled.',
          webglRuntime[0], 'Override WebGL getContext -> null and open /static/unified_spatial.html.');
      }
      const unexpectedRuntime = opts.webglDisabled
        ? cdp.runtimeErrors.filter(e => !/Error creating WebGL context/i.test(e))
        : cdp.runtimeErrors;
      assert.deepEqual(unexpectedRuntime, [], `Unexpected runtime exceptions: ${JSON.stringify(unexpectedRuntime)}`);

      const favicon404s = cdp.consoleErrors.filter(l => l.includes('/favicon.ico')).length;
      if (favicon404s > 0) {
        addDefect('NTS-DEFECT-FAVICON-404', 'Awareness Studio Web Shell', 'low',
          'apps/awareness_studio/src/awareness_studio/web/static/command_center.html',
          'Command Centre HTML omits a favicon link and FastAPI does not serve /favicon.ico, logging 404 console errors.',
          `${favicon404s} /favicon.ico 404 entries`, 'Navigate to /command-center and check console errors.');
      }
      const unexpectedConsole = cdp.consoleErrors.filter(l =>
        !l.includes('/favicon.ico') &&
        !l.includes('status of 503') &&
        !l.includes('ERR_CONNECTION_REFUSED') &&
        !l.includes('ERR_FAILED') &&
        !l.includes('ERR_ABORTED') &&
        !(opts.webglDisabled && /webgl|context/i.test(l)) &&
        !(opts.blockCdn && /cdn\.jsdelivr|three\.module|module script|3D renderer/i.test(l))
      );
      assert.deepEqual(unexpectedConsole, [], `Unexpected console errors: ${JSON.stringify(unexpectedConsole)}`);
      return `runtimeErrors=${unexpectedRuntime.length} (raw=${cdp.runtimeErrors.length}), unexpectedConsole=${unexpectedConsole.length} (favicon404s=${favicon404s})`;
    });

    report.runtimeErrors = cdp.runtimeErrors;
    report.consoleErrors = cdp.consoleErrors;
    report.localThreeServed = [...cdp.localThreeServed].sort();
    report.externalRequestsBlocked = [...cdp.externalRequestsBlocked].sort();
    report.externalRequestsAllowed = [...cdp.externalRequestsAllowed].sort();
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
    renderMode: report.renderMode,
    fixtureMode: report.fixtureMode,
    passed: Object.keys(report.checks).length - failed.length,
    failed: failed.length,
    localThreeCount: report.localThreeServed.length,
    fixedIn705: report.fixedIn705,
    defects: report.defects.map(d => d.id),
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
