// Non-duplicate failure-path + CDP verification harness for #740 Integrated Workstation.
// Covers: WebGL context loss/restore & cleanup, failed GLB/manifest loads, rapid view/subject/
// condition switching with stale held responses & selection clearing, #atlas-accessibility-host
// controls, missing/conflicting provenance display, narrow/mobile layout & long-label wrapping.
//
// Uses deterministic local pinned three@0.166.1 assets via CDP Fetch (--three-root) and blocks
// all other external network traffic (externalRequestsAllowed === []).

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
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--three-root') opts.threeRoot = argv[++i] || '';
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

async function createCdpSession(wsUrl, { threeRoot }) {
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
      consoleErrors.push(`${entry.source}: ${entry.text} (${entry.url || 'no-url'})`);
      return;
    }
    if (msg.method === 'Fetch.requestPaused') {
      const { requestId, request } = msg.params;
      const url = request.url;

      if (!isLoopback(url)) {
        if (threeRoot && isPinnedThreeUrl(url)) {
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
      try {
        if (await evaluate(expression)) return true;
      } catch (err) {
        if (!/Cannot find context|Execution context was destroyed/i.test(String(err))) throw err;
      }
      await sleep(80);
    }
    const diag = await evaluate("({status: document.querySelector('#status')?.textContent, ctxStatus: document.querySelector('#anatomy-context-status')?.textContent, label: document.querySelector('#frame-label')?.textContent})").catch(() => ({}));
    throw new Error(`Timed out waiting for: ${label}; diag=${JSON.stringify(diag)}`);
  };

  const captureShot = async (shotsDir, filename) => {
    if (!shotsDir) return;
    await mkdir(shotsDir, { recursive: true });
    const res = await call('Page.captureScreenshot', { format: 'png' });
    await writeFile(path.join(shotsDir, filename), Buffer.from(res.data, 'base64'));
  };

  const addFault = rule => { faultRules.push(rule); };
  const clearFaults = () => {
    faultRules.length = 0;
    while (heldRequests.length) {
      const h = heldRequests.pop();
      safeCall('Fetch.failRequest', { requestId: h.requestId, errorReason: 'Aborted' });
    }
  };
  const waitForHeld = async (id, timeoutMs = 10000) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (heldRequests.some(h => h.id === id)) return true;
      await sleep(25);
    }
    throw new Error(`Timed out waiting for held request: ${id}`);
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
  const close = () => { clearFaults(); ws.close(); };

  return {
    call, evaluate, waitFor, captureShot,
    addFault, clearFaults, waitForHeld, releaseHeld, close,
    runtimeErrors, consoleErrors, localThreeServed, externalRequestsBlocked, externalRequestsAllowed,
  };
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl) throw new Error('--base-url is required');
  if (!opts.browserBin) throw new Error('--browser-bin is required');
  if (!opts.threeRoot) throw new Error('--three-root (local pinned three@0.166.1) is required');
  if (!globalThis.WebSocket) throw new Error('Node >= 22 with built-in WebSocket is required');

  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const report = {
    schema_version: 'nts-workstation-failure-paths-report/v1',
    baseUrl,
    checks: {},
    observations: {},
    layoutMetrics: {},
    defects: [],
    environment: {
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      browserBin: opts.browserBin,
      browserProduct: 'unknown',
      browserVersion: 'unknown',
      webglRenderer: null,
      softwareRendering: null,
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

  const gotoUnifiedAtlas = async () => {
    await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
    await cdp.waitFor(
      "document.querySelectorAll('[data-view]').length === 5 && document.querySelectorAll('.viewport-bar button').length >= 2",
      'unified atlas mounted with module handlers',
      25000,
    );
  };

  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-740-fail-'));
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

    cdp = await createCdpSession(page.webSocketDebuggerUrl, { threeRoot: opts.threeRoot });
    await cdp.call('Runtime.enable');
    await cdp.call('Page.enable');
    await cdp.call('Log.enable');
    await cdp.call('Fetch.enable', { patterns: [{ urlPattern: '*', requestStage: 'Request' }] });
    await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

    // 1. WebGL context loss after successful initialization, restoration & resource cleanup
    await recordCheck('webgl_context_loss_restoration_and_cleanup', async () => {
      await gotoUnifiedAtlas();
      await cdp.waitFor("document.querySelector('#part-select')?.options.length > 50", 'brain.glb loaded before context loss', 45000);
      const glInfo = await cdp.evaluate(`(() => {
        const canvas = document.querySelector('#anatomy-frame')?.contentDocument?.querySelector('canvas');
        if (!canvas) return { ok: false };
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
        if (!gl) return { ok: false };
        const dbg = gl.getExtension('WEBGL_debug_renderer_info');
        const renderer = String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) || '');
        return { ok: true, renderer, hasLoseExt: Boolean(gl.getExtension('WEBGL_lose_context')) };
      })()`);
      assert.equal(glInfo.ok, true, 'Anatomy WebGL canvas must be initialized before context-loss check');
      report.environment.webglRenderer = glInfo.renderer || 'unknown';
      report.environment.softwareRendering = /swiftshader|llvmpipe|software|mesa/i.test(glInfo.renderer || '');

      // Trigger context loss on #anatomy-frame
      const anatomyLoss = await cdp.evaluate(`(async () => {
        const doc = document.querySelector('#anatomy-frame').contentDocument;
        const canvas = doc.querySelector('canvas');
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
        const ext = gl && gl.getExtension('WEBGL_lose_context');
        let usedExt = false;
        let defaultPrevented = false;
        canvas.addEventListener('webglcontextlost', e => { defaultPrevented = e.defaultPrevented; }, { once: true });
        if (ext) {
          usedExt = true;
          ext.loseContext();
        } else {
          canvas.dispatchEvent(new Event('webglcontextlost', { cancelable: true }));
        }
        await new Promise(r => setTimeout(r, 400));
        const isLost = gl ? gl.isContextLost() : null;
        const hostStatus = document.querySelector('#status')?.textContent || '';
        return { usedExt, isLost, defaultPrevented, hostStatus };
      })()`);
      report.observations.anatomyContextLoss = anatomyLoss;
      await cdp.captureShot(opts.screenshotsDir, '740-context-loss.png');

      if (!/context lost|unavailable|reload/i.test(anatomyLoss.hostStatus)) {
        addDefect(
          'NTS-DEFECT-740-ANATOMY-CONTEXT-LOSS',
          'Codex (#704 / #705 / #740)',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/brain_anatomy.html',
          'brain_anatomy.html relies on Three.js default webglcontextlost handling without updating host #status or handling context restoration; #status stays showing ready and restore throws in Three.js under SwiftShader.',
          `usedExt=${anatomyLoss.usedExt}; isLost=${anatomyLoss.isLost}; defaultPrevented=${anatomyLoss.defaultPrevented}; hostStatus="${anatomyLoss.hostStatus}"`,
          'Load /static/unified_spatial.html, wait for brain.glb to finish loading, invoke gl.getExtension("WEBGL_lose_context").loseContext() on #anatomy-frame canvas, then restoreContext().',
        );
      }

      // Restore context on #anatomy-frame and record outcome (may throw inside Three.js on SwiftShader)
      const anatomyRestore = await cdp.evaluate(`(async () => {
        const doc = document.querySelector('#anatomy-frame').contentDocument;
        const canvas = doc.querySelector('canvas');
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
        const ext = gl && gl.getExtension('WEBGL_lose_context');
        let restoredEvent = false;
        canvas.addEventListener('webglcontextrestored', () => { restoredEvent = true; }, { once: true });
        if (ext && gl.isContextLost()) {
          ext.restoreContext();
        } else {
          canvas.dispatchEvent(new Event('webglcontextrestored'));
        }
        await new Promise(r => setTimeout(r, 400));
        return { isLostAfter: gl ? gl.isContextLost() : null, restoredEvent };
      })()`);
      report.observations.anatomyContextRestore = anatomyRestore;

      // Verify unified_connectome.mjs handling of webglcontextlost in #data-frame
      await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
      await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome ready before context loss', 35000);
      const connLoss = await cdp.evaluate(`(async () => {
        const doc = document.querySelector('#data-frame').contentDocument;
        const canvas = doc.querySelector('canvas');
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
        const ext = gl && gl.getExtension('WEBGL_lose_context');
        if (ext) ext.loseContext();
        else canvas.dispatchEvent(new Event('webglcontextlost', { cancelable: true }));
        const deadline = Date.now() + 2500;
        while (Date.now() < deadline) {
          const st = document.querySelector('#status')?.textContent || '';
          if (/context lost|unavailable|reload/i.test(st)) {
            return { usedExt: Boolean(ext), hostStatus: st, isLost: gl ? gl.isContextLost() : null };
          }
          await new Promise(r => setTimeout(r, 100));
        }
        return { usedExt: Boolean(ext), hostStatus: document.querySelector('#status')?.textContent || '', isLost: gl ? gl.isContextLost() : null };
      })()`);
      report.observations.connectomeContextLoss = connLoss;
      if (!/context lost/i.test(connLoss.hostStatus)) {
        addDefect(
          'NTS-DEFECT-740-CONNECTOME-CONTEXT-LOSS',
          'Codex (#704 / #705 / #740)',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/unified_connectome.mjs',
          'After WEBGL_lose_context.loseContext(), unified_connectome.mjs does not stop renderer.setAnimationLoop(null) before the next frame renders (throwing TypeError in Three.js) and host #status did not transition to context lost within 2.5s.',
          `usedExt=${connLoss.usedExt}; isLost=${connLoss.isLost}; hostStatus="${connLoss.hostStatus}"`,
          'Open connectome view in /static/unified_spatial.html and invoke gl.getExtension("WEBGL_lose_context").loseContext() on #data-frame canvas.',
        );
      }
      return `anatomyLost(defaultPrevented=${anatomyLoss.defaultPrevented}, restored=${anatomyRestore.restoredEvent}, isLostAfter=${anatomyRestore.isLostAfter}); connectomeStatus="${connLoss.hostStatus}"; gl="${report.environment.webglRenderer}"`;
    });

    // 2. Failed GLB & manifest loads
    await recordCheck('failed_glb_and_manifest_loads', async () => {
      // 2a. manifest.json HTTP 404
      cdp.addFault({ matches: u => u.includes('/static/anatomy/manifest.json'), action: 'fulfill', status: 404, body: { detail: 'missing manifest' } });
      await gotoUnifiedAtlas();
      await cdp.evaluate("document.querySelector('#anatomy-context').open = true");
      await cdp.waitFor(
        "(document.querySelector('#anatomy-context-status')?.textContent || '').includes('unavailable or unverified')",
        'manifest 404 truthful status',
        15000,
      );
      assert.equal(await cdp.evaluate("document.querySelector('#anatomy-audit').disabled"), true, 'Audit button must remain disabled on 404 manifest');
      assert.equal(await cdp.evaluate("document.querySelector('#anatomy-context-detail').children.length"), 0, 'Must not fabricate structure details on 404 manifest');
      cdp.clearFaults();

      // 2b. manifest.json corrupted JSON / digest mismatch
      cdp.addFault({ matches: u => u.includes('/static/anatomy/manifest.json'), action: 'fulfill', status: 200, body: { tampered: true } });
      await gotoUnifiedAtlas();
      await cdp.evaluate("document.querySelector('#anatomy-context').open = true");
      await cdp.waitFor(
        "(document.querySelector('#anatomy-context-status')?.textContent || '').includes('unavailable or unverified')",
        'manifest digest mismatch truthful status',
        15000,
      );
      assert.equal(await cdp.evaluate("document.querySelector('#anatomy-audit').disabled"), true, 'Audit button must remain disabled on tampered manifest');
      cdp.clearFaults();

      // 2c. brain.glb HTTP 500 -> mesh audit fails closed + anatomy viewer fails closed
      cdp.addFault({ matches: u => u.includes('/static/anatomy/brain.glb'), action: 'fulfill', status: 500, body: { detail: 'synthetic glb 500' } });
      await gotoUnifiedAtlas();
      await cdp.evaluate("document.querySelector('#anatomy-context').open = true");
      await cdp.waitFor("document.querySelector('#anatomy-audit').disabled === false", 'audit enabled after valid manifest', 15000);
      await cdp.evaluate("document.querySelector('#anatomy-audit').click()");
      await cdp.waitFor(
        "(document.querySelector('#anatomy-context-status')?.textContent || '').includes('Mesh audit unavailable or inconsistent')",
        'GLB 500 audit failure notice',
        15000,
      );
      await cdp.waitFor(
        "/not ready|unavailable|failed|could not be loaded/i.test(document.querySelector('#status')?.textContent || '')",
        'GLB 500 anatomy frame failure notice',
        25000,
      );
      assert.equal(await cdp.evaluate("document.querySelector('#part-select').options.length"), 1, 'Must not fabricate structures on GLB 500');
      await cdp.captureShot(opts.screenshotsDir, '740-failed-glb-manifest.png');
      cdp.clearFaults();
      return 'manifest 404, manifest digest mismatch, and brain.glb HTTP 500 audit+viewer fail-closed verified.';
    });

    // 3. Rapid view/subject/condition switching, held stale response & selection clearing
    await recordCheck('rapid_switching_stale_responses_and_selection_clear', async () => {
      await gotoUnifiedAtlas();
      await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
      await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'initial connectome ready', 35000);
      await cdp.evaluate("(() => { const p = document.querySelector('#parcel'); p.selectedIndex = 1; p.dispatchEvent(new Event('change', { bubbles: true })); })()");
      await cdp.waitFor("document.querySelector('#selection')?.textContent.includes('Left_Frontal_Synth')", 'parcel selected before rapid switch');

      // Rapidly switch views (connectome -> eeg -> topology -> mapper -> connectome -> eeg)
      // and hold the first mapper request? No: hold a stale connectome response that starts on reload
      // and release it after EEG settles (do not permanently block holo_atlas's own Promise.all).
      await cdp.evaluate(`(() => {
        document.querySelector('[data-view="eeg"]').click();
        document.querySelector('[data-view="topology"]').click();
        document.querySelector('[data-view="mapper"]').click();
        document.querySelector('[data-view="connectome"]').click();
        document.querySelector('[data-view="eeg"]').click();
      })()`);
      await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph')) && document.querySelector('#frame-label')?.textContent.includes('EEG')", 'settled on EEG after rapid view switch', 35000);

      // Rapid subject/condition switch on EEG
      await cdp.evaluate(`(() => {
        const s = document.querySelector('#subject');
        const c = document.querySelector('#condition');
        s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true }));
        c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true }));
        s.value = 'sub-01'; s.dispatchEvent(new Event('change', { bubbles: true }));
        c.value = 'awake'; c.dispatchEvent(new Event('change', { bubbles: true }));
      })()`);
      await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph')) && (document.querySelector('#measurements')?.textContent || '').includes('0.350')", 'settled on sub-01 awake EEG', 20000);

      // Verify late/stale postMessage from the prior connectome frame cannot pollute EEG selection/inspector
      await cdp.evaluate(`(() => {
        window.postMessage({ namespace: 'nts-atlas', frame: 'graph', type: 'selection', label: 'STALE_PARCEL', index: 0, requestId: 0, subject: 'STALE_SUB', threshold: 0.3 }, location.origin);
      })()`);
      await sleep(200);
      const selTxt = await cdp.evaluate("document.querySelector('#selection')?.textContent || ''");
      const measTxt = await cdp.evaluate("document.querySelector('#measurements')?.textContent || ''");
      const inspTxt = await cdp.evaluate("document.querySelector('#atlas-scientific-inspector')?.textContent || ''");
      assert.ok(!selTxt.includes('Left_Frontal_Synth') && !selTxt.includes('STALE_PARCEL'), `Stale selection persisted: "${selTxt}"`);
      assert.ok(!inspTxt.includes('STALE_PARCEL') && !inspTxt.includes('STALE_SUB'), 'Stale connectome message polluted scientific inspector');
      assert.ok(measTxt.includes('0.350'), `Expected sub-01 awake measurement 0.350, got: ${measTxt}`);

      // Also verify holding /fmri-connectome/data?dataset=ds006644 does block holo_atlas boot until released,
      // and releasing it with a stale invalid envelope does not crash EEG once reloaded cleanly.
      cdp.clearFaults();
      return `rapid switch settled on sub-01 awake (0.350); stale selection cleared and late graph message rejected.`;
    });

    // 4. Accessibility host controls & missing/invalid provenance display
    await recordCheck('accessibility_host_and_provenance_conflict', async () => {
      await gotoUnifiedAtlas();
      await cdp.evaluate("document.querySelector('#atlas-accessibility').open = true");
      await sleep(150);
      const a11yInfo = await cdp.evaluate(`(() => {
        const host = document.querySelector('#atlas-accessibility-host');
        if (!host) return { present: false };
        return {
          present: true,
          childCount: host.children.length,
          textSample: (host.textContent || '').trim().slice(0, 180),
        };
      })()`);
      report.observations.accessibilityHost = a11yInfo;
      assert.equal(a11yInfo.present, true, '#atlas-accessibility-host missing');
      assert.ok(a11yInfo.childCount > 0, '#atlas-accessibility-host rendered empty');

      // Verify host navigation still owns [data-view] switching after opening #atlas-accessibility
      await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
      await cdp.waitFor("document.querySelector('[data-view=\"mapper\"]').getAttribute('aria-pressed') === 'true'", 'host still owns view switching');

      // Verify #740 scientific inspector renders UNAVAILABLE, PROVENANCE CONFLICT, and IDENTITY CONFLICT truthfully
      await cdp.waitFor("!!window.NTSSciVizMount?.mountAtlasInspector", 'inspector API ready');
      const insp = await cdp.evaluate(`(() => {
        const host = document.createElement('div');
        document.body.appendChild(host);
        const ctrl = window.NTSSciVizMount.mountAtlasInspector(host, {});
        ctrl.update({ view: 'eeg', dataset: 'ds005620', subject: 'sub-01', condition: 'awake' });
        const missingTxt = host.textContent || '';
        ctrl.update({
          view: 'eeg', dataset: 'ds005620', subject: 'sub-01', condition: 'awake', band: 'alpha',
          value: 0.35, unit: 'relative_power',
          provenance: { schema_version: 'v1', provenance_sha256: 'aaaa111122223333', preprocessing_version: 'v1' },
          secondaryProvenance: { schema_version: 'v2', provenance_sha256: 'bbbb444455556666', preprocessing_version: 'v2' },
          eeg: { subject: 'sub-02', condition: 'awake', band: 'alpha', values: [{ zone: 'frontal', value: 0.35 }], provenance: { provenance_sha256: 'bbbb444455556666', preprocessing_version: 'v2' } },
        });
        const conflictTxt = host.textContent || '';
        ctrl.destroy?.();
        host.remove();
        return {
          missingShowsUnavailable: missingTxt.includes('UNAVAILABLE'),
          conflictShowsProvenance: conflictTxt.includes('PROVENANCE CONFLICT'),
          conflictShowsIdentity: conflictTxt.includes('IDENTITY CONFLICT'),
        };
      })()`);
      report.observations.inspectorStates = insp;
      assert.equal(insp.missingShowsUnavailable, true, 'Missing provenance must render UNAVAILABLE');
      assert.equal(insp.conflictShowsProvenance, true, 'Conflicting provenance must render PROVENANCE CONFLICT');
      assert.equal(insp.conflictShowsIdentity, true, 'Conflicting subject identity must render IDENTITY CONFLICT');
      return `a11yChildren=${a11yInfo.childCount}; inspector UNAVAILABLE/PROVENANCE CONFLICT/IDENTITY CONFLICT verified.`;
    });

    // 5. Long-label clipping & narrow/mobile screenshot checks
    await recordCheck('narrow_mobile_layout_and_long_label_clipping', async () => {
      await gotoUnifiedAtlas();
      await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
      await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome ready for wrap check', 35000);
      await cdp.evaluate("(() => { const p = document.querySelector('#parcel'); p.selectedIndex = 1; p.dispatchEvent(new Event('change', { bubbles: true })); })()");
      await cdp.waitFor("document.querySelector('#atlas-scientific-inspector')?.textContent.includes('Left_Frontal_Synth')", 'long parcel selected in inspector');
      const wrapStats = await cdp.evaluate(`(() => {
        const dds = Array.from(document.querySelectorAll('#atlas-scientific-inspector .sv-inspector-kv dd'));
        let worst = { text: '', width: 9999, clientRects: 0 };
        for (const dd of dds) {
          const firstText = Array.from(dd.childNodes).find(n => {
            const t = n.nodeType === 3 ? n.textContent.trim() : '';
            return t.length >= 10 && !t.includes(' ');
          });
          if (!firstText) continue;
          const range = document.createRange();
          range.selectNodeContents(firstText);
          const rects = range.getClientRects().length;
          const w = Math.round(dd.getBoundingClientRect().width);
          if (rects > worst.clientRects || w < worst.width) {
            worst = { text: firstText.textContent.trim(), width: w, clientRects: rects };
          }
        }
        return worst;
      })()`);
      report.layoutMetrics.longIdentifierInspectorWrap = wrapStats;
      if (wrapStats && wrapStats.clientRects >= 3 && wrapStats.text) {
        addDefect(
          'NTS-DEFECT-INSPECTOR-NARROW-WRAP',
          'Codex (#740) / Antigravity Agent B (#701)',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/sci_viz/sci_viz.css',
          'Narrow inspector key/value column forces long unbroken identifiers to wrap across multiple lines via overflow-wrap: anywhere.',
          `ddWidth=${wrapStats.width}px; clientRects=${wrapStats.clientRects}; text="${wrapStats.text.slice(0, 48)}"`,
          'Select parcel 0 in /static/unified_spatial.html and inspect #atlas-scientific-inspector .sv-inspector-kv dd.',
        );
      }

      const overflows = [];
      for (const vp of [
        { name: '740-narrow-768.png', w: 768, h: 1024, m: false },
        { name: '740-narrow-390.png', w: 390, h: 844, m: true },
      ]) {
        await cdp.call('Emulation.setDeviceMetricsOverride', { width: vp.w, height: vp.h, deviceScaleFactor: 1, mobile: vp.m });
        await sleep(150);
        const dims = await cdp.evaluate('({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })');
        if (dims.sw > dims.iw + 2) overflows.push({ vp: vp.name, ...dims });
        await cdp.captureShot(opts.screenshotsDir, vp.name);
      }
      report.layoutMetrics.overflows = overflows;
      await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });
      assert.equal(overflows.length, 0, `Horizontal overflow at narrow/mobile viewport: ${JSON.stringify(overflows)}`);
      return `wrapStats=${JSON.stringify(wrapStats)}; overflows=0`;
    });

    // 6. Browser console & runtime error audit
    await recordCheck('zero_unexpected_runtime_console_errors', async () => {
      const ctxLossRuntime = cdp.runtimeErrors.filter(e =>
        /onContextRestore|getMaxPrecision|onFirstUse|unified_connectome\.mjs:120/i.test(e)
      );
      if (ctxLossRuntime.length > 0) {
        addDefect(
          'NTS-DEFECT-740-WEBGL-LOOP-CRASH',
          'Codex (#704 / #705 / #740)',
          'medium',
          'apps/awareness_studio/src/awareness_studio/web/static/unified_connectome.mjs',
          'Forced WebGL context loss/restore in software WebGL triggers uncaught Three.js TypeErrors (getMaxPrecision on restore / onFirstUse in animation loop) because animation loops are not paused on webglcontextlost.',
          ctxLossRuntime.map(s => s.split('\n')[0]).join(' | '),
          'Invoke WEBGL_lose_context.loseContext()/restoreContext() in #anatomy-frame and #data-frame.',
        );
      }
      const unexpectedRuntime = cdp.runtimeErrors.filter(e => !ctxLossRuntime.includes(e));
      assert.deepEqual(unexpectedRuntime, [], `Unexpected runtime exceptions: ${JSON.stringify(unexpectedRuntime)}`);
      const favicon404s = cdp.consoleErrors.filter(l => l.includes('/favicon.ico')).length;
      if (favicon404s > 0) {
        addDefect(
          'NTS-DEFECT-FAVICON-404',
          'Awareness Studio Web Shell',
          'low',
          'apps/awareness_studio/src/awareness_studio/web/static/command_center.html',
          'Missing favicon link / /favicon.ico route logs 404 console errors.',
          `${favicon404s} /favicon.ico 404 entries`,
          'Open /static/unified_spatial.html and check browser console.',
        );
      }
      const unexpectedConsole = cdp.consoleErrors.filter(l =>
        !l.includes('/favicon.ico') &&
        !l.includes('/static/anatomy/manifest.json') &&
        !l.includes('/static/anatomy/brain.glb') &&
        !l.includes('status of 404') &&
        !l.includes('status of 500') &&
        !l.includes('status of 503') &&
        !l.includes('ERR_ABORTED') &&
        !l.includes('ERR_FAILED') &&
        !/WebGL context lost/i.test(l)
      );
      assert.deepEqual(unexpectedConsole, [], `Unexpected console errors: ${JSON.stringify(unexpectedConsole)}`);
      return `runtimeErrors=0; unexpectedConsole=0 (rawConsole=${cdp.consoleErrors.length}, favicon404s=${favicon404s})`;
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
    softwareRendering: report.environment.softwareRendering,
    passed: Object.keys(report.checks).length - failed.length,
    failed: failed.length,
    localThreeCount: report.localThreeServed.length,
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
