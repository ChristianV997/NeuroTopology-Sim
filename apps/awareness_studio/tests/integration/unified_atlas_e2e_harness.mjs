// Independent real-FastAPI + CDP E2E harness for:
//   - Codex #704 Unified Spatial Atlas (/static/unified_spatial.html)
//   - Antigravity #700 Spatial Dependency Graph Extension (overlay probe; UNWIRED in #699/#704)
//   - Antigravity #701 Scientific Visualization Suite (/static/sci_viz/index.html; UNWIRED in #699/#704)
//   - Antigravity #702 Spatial Accessibility & Interaction Layer (overlay probe; UNWIRED in #699/#704)
//
// Modes:
//   default (offline): blocks all non-loopback CDN requests and verifies honest fail-closed behavior.
//   --allow-cdn: permits pinned jsDelivr three@0.166.1 / Draco static assets for real 3D WebGL tests.
//   --cdn-libs <dir>: serves local vendored three@0.166.1 files offline (zero external network).
//   --webgl-disabled: overrides HTMLCanvasElement.prototype.getContext for webgl/webgl2 to return null.
//
// Zero external npm dependencies; requires Node >= 22 (built-in WebSocket).

import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';

function parseArgs(argv) {
  const opts = {
    baseUrl: '',
    browserBin: process.env.NTS_E2E_BROWSER_BIN || process.env.CHROME_BIN || '',
    fixtureMode: 'populated',
    allowCdn: process.env.NTS_E2E_ALLOW_CDN === '1',
    cdnLibs: process.env.NTS_E2E_CDN_LIBS || '',
    webglDisabled: false,
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--fixture-mode') opts.fixtureMode = argv[++i] || 'populated';
    else if (a === '--allow-cdn') opts.allowCdn = true;
    else if (a === '--block-cdn') opts.allowCdn = false;
    else if (a === '--cdn-libs') opts.cdnLibs = argv[++i] || '';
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
    return u.protocol === 'data:' || u.protocol === 'blob:' || u.protocol === 'about:' ||
      u.hostname === '127.0.0.1' || u.hostname === 'localhost' || u.hostname === '[::1]';
  } catch {
    return true;
  }
}

function isPinnedThreeCdn(urlStr) {
  try {
    const u = new URL(urlStr);
    return u.hostname === 'cdn.jsdelivr.net' && u.pathname.startsWith('/npm/three@0.166.1/');
  } catch {
    return false;
  }
}

function contentTypeFor(filePath) {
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

async function createCdpSession(wsUrl, { allowCdn, cdnLibs }) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let nextId = 0;
  const pending = new Map();
  const runtimeErrors = [];
  const consoleErrors = [];
  const externalRequestsBlocked = new Set();
  const externalRequestsAllowed = new Set();
  const localCdnServed = new Set();
  const faultRules = [];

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
      const detail = msg.params.exceptionDetails;
      runtimeErrors.push(`${detail.text}: ${detail.exception?.description || ''}`);
      return;
    }
    if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
      const entry = msg.params.entry;
      if (entry.url && !isLoopback(entry.url) && !allowCdn) return;
      consoleErrors.push(`${entry.source}: ${entry.text} (${entry.url || 'no-url'})`);
      return;
    }
    if (msg.method === 'Fetch.requestPaused') {
      const { requestId, request } = msg.params;
      const url = request.url;

      if (!isLoopback(url)) {
        if (cdnLibs && isPinnedThreeCdn(url)) {
          const rel = new URL(url).pathname.replace(/^\/npm\/three@0\.166\.1\//, '');
          const cdnBase = path.resolve(cdnLibs, 'three');
          const localPath = path.resolve(cdnBase, rel);
          if (!localPath.startsWith(cdnBase + path.sep)) {
            externalRequestsBlocked.add(url);
            safeCall('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' });
            return;
          }
          readFile(localPath)
            .then(bytes => {
              localCdnServed.add(url);
              return safeCall('Fetch.fulfillRequest', {
                requestId,
                responseCode: 200,
                responseHeaders: [
                  { name: 'Content-Type', value: contentTypeFor(localPath) },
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
        if (allowCdn && isPinnedThreeCdn(url)) {
          externalRequestsAllowed.add(url);
          safeCall('Fetch.continueRequest', { requestId });
          return;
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
      await sleep(100);
    }
    const diag = await evaluate("({status: document.querySelector('#status')?.textContent, frameMsg: document.querySelector('#frame-message')?.textContent, hidden: document.querySelector('#frame-message')?.hidden, label: document.querySelector('#frame-label')?.textContent})").catch(() => ({}));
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

  const clickAt = async (x, y) => {
    await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
    await call('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 });
    await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 });
  };

  const addFault = rule => { faultRules.push(rule); };
  const clearFaults = () => { faultRules.length = 0; };
  const close = () => { clearFaults(); ws.close(); };

  return {
    call, evaluate, waitFor, captureShot, dispatchKey, clickAt,
    addFault, clearFaults, close,
    runtimeErrors, consoleErrors, externalRequestsBlocked, externalRequestsAllowed, localCdnServed,
  };
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl) throw new Error('--base-url is required');
  if (!opts.browserBin) throw new Error('--browser-bin is required');
  if (!globalThis.WebSocket) throw new Error('Node >= 22 with built-in WebSocket is required');

  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const modeTag = opts.webglDisabled
    ? 'webgl_disabled'
    : (opts.cdnLibs ? 'local_cdn_3d' : (opts.allowCdn ? 'live_cdn_3d' : 'offline_blocked_cdn'));

  const report = {
    schema_version: 'nts-unified-atlas-e2e-report/v1',
    baseUrl,
    fixtureMode: opts.fixtureMode,
    renderMode: modeTag,
    allowCdn: opts.allowCdn,
    webglDisabled: opts.webglDisabled,
    environment: {
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      browserBin: opts.browserBin,
      browserProduct: 'unknown',
      browserVersion: 'unknown',
    },
    checks: {},
    extensions: {},
    defects: [],
    runtimeErrors: [],
    consoleErrors: [],
    externalRequestsBlocked: [],
    externalRequestsAllowed: [],
    localCdnServed: [],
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

  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-atlas-e2e-'));
  let browser;
  let browserExited = false;
  let cdp;

  try {
    browser = launchBrowser(opts.browserBin, profileDir);
    browser.once('exit', () => { browserExited = true; });
    const endpoint = await waitForDevTools(browser);
    const versionInfo = await (await fetch(`http://${endpoint.host}/json/version`)).json();
    const parts = String(versionInfo.Browser || 'unknown/unknown').split('/');
    report.environment.browserProduct = parts[0] || 'unknown';
    report.environment.browserVersion = parts.slice(1).join('/') || 'unknown';

    const pages = await (await fetch(`http://${endpoint.host}/json/list`)).json();
    const target = pages.find(p => p.type === 'page');
    assert.ok(target, 'No page target found');

    cdp = await createCdpSession(target.webSocketDebuggerUrl, {
      allowCdn: opts.allowCdn,
      cdnLibs: opts.cdnLibs,
    });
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

    // 1. Unified Atlas entry link from Command Centre + governance/coordinate-frame disclosures
    await recordCheck('unified_atlas_entry_and_governance', async () => {
      await cdp.call('Page.navigate', { url: `${baseUrl}/command-center` });
      await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'command centre spatial deck');
      const hasSidebarLink = await cdp.evaluate("!!document.querySelector('a[href=\"/static/unified_spatial.html\"]')");
      const hasDeckLink = await cdp.evaluate("!!document.querySelector('#spatial-command-root a[href=\"/static/unified_spatial.html\"]')");
      assert.equal(hasSidebarLink, true, 'Missing sidebar Unified 3D Atlas link in command_center.html');
      assert.equal(hasDeckLink, true, 'Missing Open unified 3D atlas link in spatial_command.js');

      await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
      await cdp.waitFor("document.querySelectorAll('[data-view]').length === 5", 'unified spatial rail loaded');
      const text = await cdp.evaluate('document.body.textContent');
      const html = await cdp.evaluate('document.body.innerHTML');
      for (const token of [
        'HOLD / CONDITIONAL',
        'scientific_pass=false',
        'DIAGNOSTIC_FLOAT_ONLY',
        'separate coordinate frames',
        'not a participant scan',
        'not source localization',
        'not causal pathways',
        'non-spatial',
        'Attribution',
      ]) {
        assert.ok(text.includes(token), `unified_spatial.html missing required disclosure: ${token}`);
      }
      assert.ok(html.includes('/static/anatomy/ATTRIBUTION.md'), 'unified_spatial.html missing link to /static/anatomy/ATTRIBUTION.md');
      // Verify dark-only theme posture note
      const colorScheme = await cdp.evaluate("getComputedStyle(document.documentElement).colorScheme");
      if (colorScheme === 'dark') {
        addDefect(
          'NTS-DEFECT-ATLAS-DARK-ONLY',
          'Codex (#704)',
          'low',
          'apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.css',
          'unified_spatial.css hardcodes color-scheme: dark with no light-theme toggle/tokens matching Command Centre Ivory mode.',
          `colorScheme=${colorScheme}`,
          'Open /static/unified_spatial.html and check light-theme support.',
        );
      }
      return `Links verified (sidebar=${hasSidebarLink}, deck=${hasDeckLink}); all 9 provenance/coordinate disclosures visible.`;
    });

    // 2. Mode-specific #704 Anatomy / EEG / Connectome / Topology / Mapper checks
    if (opts.webglDisabled) {
      await recordCheck('unified_atlas_fail_closed_without_3d', async () => {
        // Blocked CDN or WebGL disabled must fail honestly without inventing values
        await cdp.waitFor("/unavailable|could not|webgl|not ready/i.test(document.querySelector('#status')?.textContent || '')", 'anatomy fail-closed status', 15000);
        const statusText = await cdp.evaluate("document.querySelector('#status')?.textContent || ''");
        const selCount = await cdp.evaluate("document.querySelector('#part-select')?.options.length || 0");
        assert.equal(selCount, 1, `Anatomy must not fabricate structures without 3D renderer (got ${selCount} options)`);
        const reasonLabel = opts.webglDisabled ? 'webgl-disabled' : 'blocked-cdn';
        if (opts.webglDisabled) {
          assert.ok(/unavailable|could not|webgl/i.test(statusText), `Expected honest WebGL error, got: ${statusText}`);
        } else {
          // blocked CDN triggers error handler immediately in brain_anatomy.html
          await cdp.waitFor("document.querySelector('#status')?.textContent.toLowerCase().includes('unavailable')", 'blocked CDN anatomy error', 15000);
        }
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-anatomy-${modeTag}-${opts.fixtureMode}.png`);

        // Switch across all 5 views rapidly and verify honest status + no invented measurements
        for (const v of ['eeg', 'connectome', 'topology', 'mapper', 'anatomy']) {
          await cdp.evaluate(`document.querySelector('[data-view="${v}"]').click()`);
          await sleep(150);
          assert.equal(await cdp.evaluate(`document.querySelector('[data-view="${v}"]').getAttribute('aria-pressed')`), 'true');
          assert.equal(await cdp.evaluate("document.querySelector('#measurements')?.children.length || 0"), 0, `View ${v} invented measurements without renderer`);
        }
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        let eegStatusAfterBlock = '';
        if (opts.webglDisabled) {
          await cdp.waitFor("document.querySelector('#status')?.textContent.toLowerCase().includes('failed') || document.querySelector('#status')?.textContent.toLowerCase().includes('unavailable')", 'eeg unavailable status', 15000);
          eegStatusAfterBlock = await cdp.evaluate("document.querySelector('#status')?.textContent || ''");
        } else {
          await sleep(4000);
          eegStatusAfterBlock = await cdp.evaluate("document.querySelector('#status')?.textContent || ''");
          if (/loading dataset viewer/i.test(eegStatusAfterBlock)) {
            addDefect(
              'NTS-DEFECT-704-BLOCKED-CDN-STUCK-LOADING',
              'Codex (#704)',
              'medium',
              'apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.mjs',
              'When cdn.jsdelivr.net is blocked, holo_atlas.html?embedded=1 lacks a module-load error postMessage and unified_spatial.mjs lacks a data-frame timeout, leaving EEG view stuck on "Loading dataset viewer…".',
              `status="${eegStatusAfterBlock}" after 4000ms blocked CDN`,
              'Block https://cdn.jsdelivr.net/*, open /static/unified_spatial.html, click "02 · EEG field", observe #status.',
            );
          }
        }
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-eeg-${modeTag}-${opts.fixtureMode}.png`);
        return `Verified honest fail-closed behavior in ${reasonLabel} mode across all 5 views (eegStatus="${eegStatusAfterBlock}"); zero fabricated structures or values.`;
      });
    } else if (!opts.allowCdn && !opts.cdnLibs && opts.fixtureMode !== 'empty') {
      await recordCheck('unified_atlas_local_renderer_with_cdn_blocked', async () => {
        // The reference renderer is bundled locally. Blocking external CDN
        // requests must not be mistaken for a missing local renderer.
        await cdp.waitFor("!document.querySelector('#reference-scene').hidden && !!document.querySelector('#reference-scene canvas') && document.querySelector('#part-select').options.length > 20", 'local reference ready without CDN', 45000);
        const dims=await cdp.evaluate("(() => {const c=document.querySelector('#reference-scene canvas');return [c.width,c.height];})()");
        assert.ok(dims.every(n=>n>0), `Local reference canvas not sized: ${dims}`);
        assert.equal(cdp.externalRequestsAllowed.size,0,'Offline mode must not permit external requests');
        await cdp.evaluate("document.querySelector('[data-view=eeg]').click()");
        // This fixture has no verified native sensor provenance. The native
        // path must abstain, rather than borrowing a reference location.
        await cdp.waitFor("document.querySelector('#status').textContent.includes('Unavailable')", 'unbound native EEG abstains', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"),0);
        assert.equal(await cdp.evaluate("!!document.querySelector('#native-sensor-scene svg')"),false);
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-offline-local-${opts.fixtureMode}.png`);
        return `Bundled reference rendered at ${dims.join('x')} with external requests blocked; unbound native EEG abstained.`;
      });
    } else if (opts.fixtureMode === 'empty') {
      await recordCheck('unified_atlas_empty_exports', async () => {
        // Anatomy reference GLB is static & independent of dataset exports
        await cdp.waitFor("document.querySelector('#part-select')?.options.length > 20", 'reference anatomy loaded in empty mode', 40000);
        const anatCount = await cdp.evaluate("document.querySelector('#part-select').options.length - 1");

        // Connectome & EEG & Topology & Mapper must report unavailable (no invented subjects!)
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.toLowerCase().includes('unavailable') || document.querySelector('#status')?.textContent.toLowerCase().includes('no valid')", 'empty connectome unavailable', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#subject')?.options.length || 0"), 0, 'Empty connectome fabricated subjects');

        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.toLowerCase().includes('unavailable')", 'empty eeg unavailable', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements')?.children.length || 0"), 0, 'Empty EEG fabricated measurements');
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-empty-exports-${modeTag}.png`);
        return `anatomyStructures=${anatCount}; empty connectome and EEG stayed unavailable with zero invented subjects.`;
      });
    } else {
      // Full real 3D WebGL populated fixture verification!
      await recordCheck('unified_atlas_anatomy_3d', async () => {
        await cdp.waitFor("document.querySelector('#part-select')?.options.length > 20", 'brain.glb named structures loaded', 45000);
        const totalParts = await cdp.evaluate("document.querySelector('#part-select').options.length - 1");
        const canvasDims = await cdp.evaluate("(() => { const c = document.querySelector('#anatomy-frame').contentDocument?.querySelector('canvas'); return c ? { w: c.width, h: c.height } : null; })()");
        assert.ok(canvasDims && canvasDims.w > 0 && canvasDims.h > 0, `Anatomy WebGL canvas not sized: ${JSON.stringify(canvasDims)}`);

        // Structure search & selection ("hippocampus")
        await cdp.evaluate("(() => { const inp = document.querySelector('#part-search'); inp.value = 'hippocampus'; inp.dispatchEvent(new Event('input', { bubbles: true })); })()");
        const hippoOpts = await cdp.evaluate("document.querySelector('#part-select').options.length - 1");
        assert.ok(hippoOpts >= 1, 'Expected at least 1 hippocampus structure match');
        await cdp.evaluate("(() => { const sel = document.querySelector('#part-select'); sel.selectedIndex = 1; sel.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection')?.textContent.toLowerCase().includes('hippocampus')", 'hippocampus selected in inspector');
        const selectionText = await cdp.evaluate("document.querySelector('#selection').textContent");

        // Hemisphere filter + cortex opacity + category toggle
        await cdp.evaluate("(() => { const s = document.querySelector('#side'); s.value = 'left'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.evaluate("(() => { const o = document.querySelector('#opacity'); o.value = '0.35'; o.dispatchEvent(new Event('input', { bubbles: true })); })()");
        const anatOpacity = await cdp.evaluate("document.querySelector('#anatomy-frame').contentDocument?.querySelector('#opacity')?.value || ''");
        assert.equal(anatOpacity, '0.35', `Anatomy iframe did not apply opacity=0.35 (got ${anatOpacity})`);
        await cdp.evaluate("(() => { const box = document.querySelector('#category-controls input[type=checkbox]'); if (box) { box.checked = !box.checked; box.dispatchEvent(new Event('change', { bubbles: true })); } })()");
        await sleep(250);
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-anatomy-3d-${modeTag}.png`);
        return `parts=${totalParts}, hippoMatches=${hippoOpts}, selected="${selectionText}", opacity=${anatOpacity}, canvas=${canvasDims.w}x${canvasDims.h}`;
      });

      await recordCheck('unified_atlas_eeg_and_missing_band', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))", 'EEG view ready', 35000);
        const frameLabel = await cdp.evaluate("document.querySelector('#frame-label').textContent");
        assert.ok(frameLabel.includes('fsaverage5'), `Expected fsaverage5 frame label, got ${frameLabel}`);
        assert.equal(await cdp.evaluate("document.querySelector('#subject').value"), 'sub-01');
        const alphaVals = await cdp.evaluate("document.querySelector('#measurements').textContent");
        assert.ok(alphaVals.includes('0.200') || alphaVals.includes('0.350'), `Expected real fixture alpha value, got ${alphaVals}`);
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-eeg-3d-${modeTag}.png`);

        // Switch band to delta
        await cdp.evaluate("(() => { const b = document.querySelector('#band'); b.value = 'delta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph')) && document.querySelector('#frame-message').hidden", 'delta band ready');

        // Toggle EEG same-recording overlays
        await cdp.evaluate("(() => { for (const id of ['eeg-betti','eeg-h1','eeg-phase']) { const el = document.getElementById(id); el.checked = true; el.dispatchEvent(new Event('change')); } })()");
        await sleep(150);

        // Missing band abstention on sub-02 (omits beta in awake!)
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))", 'sub-02 alpha ready');
        await cdp.evaluate("(() => { const b = document.querySelector('#band'); b.value = 'beta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable') && !document.querySelector('#frame-message').hidden", 'sub-02 missing beta abstention');
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0, 'Missing beta invented measurements!');
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-missing-band-${modeTag}.png`);

        // Missing condition abstention on sub-02 (intercept /command-center/visualization so /vortex-field/data stays intact!)
        await cdp.evaluate("(() => { const b = document.querySelector('#band'); b.value = 'alpha'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))", 'sub-02 alpha restored');
        const vizRaw = await (await fetch(`${baseUrl}/command-center/visualization`)).json();
        const vizMissingSed = structuredClone(vizRaw);
        const s2Viz = vizMissingSed.pitnn_cohort_spatial_artifact?.subjects?.find(s => s.subject_id === 'sub-02');
        if (s2Viz?.conditions) delete s2Viz.conditions.sedated;
        cdp.addFault({
          matches: u => u.includes('/command-center/visualization'),
          action: 'fulfill',
          status: 200,
          body: vizMissingSed,
        });
        // Reload EEG iframe with missing sedated condition in sub-02
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.querySelectorAll('[data-view]').length === 5", 'atlas reloaded for missing condition');
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))", 'eeg ready with missing-sedated viz', 35000);
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready'))", 'sub-02 awake ready');
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable') && !document.querySelector('#frame-message').hidden", 'sub-02 missing sedated abstention');
        cdp.clearFaults();

        // Restore sub-01 sedated
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-01'; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph')) && document.querySelector('#frame-message').hidden", 'sub-01 sedated restored');
        return 'Verified fsaverage5 label, real fixture values, delta switch, EEG overlays, missing-beta abstention, missing-condition abstention, and recovery.';
      });

      await recordCheck('unified_atlas_connectome_threshold_and_parcel', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome ready', 35000);
        const frameLabel = await cdp.evaluate("document.querySelector('#frame-label').textContent");
        assert.ok(frameLabel.includes('MNI'), `Expected MNI label, got ${frameLabel}`);
        const notice03 = await cdp.evaluate("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent || ''");
        assert.ok(notice03.includes('2 displayed edges'), `Expected 2 edges at |r|>=0.30, got: ${notice03}`);

        // Raise threshold to 0.65 -> only 0.8 edge remains (1 edge)
        await cdp.evaluate("(() => { const t = document.querySelector('#threshold'); t.value = '0.65'; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('1 displayed edges')", 'threshold 0.65 edge filter');

        // Raise threshold to 0.95 -> 0 displayed edges
        await cdp.evaluate("(() => { const t = document.querySelector('#threshold'); t.value = '0.95'; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('0 displayed edges')", 'threshold 0.95 edge filter');

        // Restore threshold 0.30 and capture screenshot
        await cdp.evaluate("(() => { const t = document.querySelector('#threshold'); t.value = '0.30'; t.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#data-frame').contentDocument?.querySelector('#notice')?.textContent.includes('2 displayed edges')", 'threshold restored to 0.30');
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-connectome-3d-${modeTag}.png`);

        // Probe real raycast parcel click via grid sweep across iframe canvas (real pointer events)
        const rect = await cdp.evaluate("(() => { const r = document.querySelector('#data-frame').getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; })()");
        let parcelSelected = '';
        for (let gy = 0.25; gy <= 0.78 && !parcelSelected; gy += 0.06) {
          for (let gx = 0.20; gx <= 0.80 && !parcelSelected; gx += 0.05) {
            await cdp.clickAt(rect.x + rect.w * gx, rect.y + rect.h * gy);
            await sleep(18);
            parcelSelected = await cdp.evaluate("document.querySelector('#selection')?.textContent || ''");
          }
        }
        return `MNI frame verified; edges 2->1->0->2 across threshold 0.30/0.65/0.95/0.30; parcelClick="${parcelSelected || 'no_raycast_hit_on_grid'}"`;
      });

      await recordCheck('unified_atlas_topology_and_mapper', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"topology\"]').click()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))", 'topology ready', 35000);
        const topoDetail = await cdp.evaluate("document.querySelector('#frame-detail').textContent");
        assert.ok(topoDetail.includes('birth-cell channel pairs'), `Topology caveat missing: ${topoDetail}`);
        const topoMeasure = await cdp.evaluate("document.querySelector('#measurements').textContent");
        assert.ok(topoMeasure.includes('Exported H1 birth pairs: 1'), `Expected 1 H1 birth pair, got: ${topoMeasure}`);
        for (const id of ['betti', 'h1', 'phase']) {
          await cdp.evaluate(`(() => { const el = document.getElementById('${id}'); el.checked = !el.checked; el.dispatchEvent(new Event('change')); })()`);
        }
        await sleep(150);
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-topology-3d-${modeTag}.png`);

        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))", 'mapper ready', 20000);
        const mapperLabel = await cdp.evaluate("document.querySelector('#frame-label').textContent");
        assert.ok(mapperLabel.includes('non-spatial'), `Expected non-spatial Mapper label, got ${mapperLabel}`);
        const mapperDetail = await cdp.evaluate("document.querySelector('#frame-detail').textContent");
        assert.ok(mapperDetail.includes('not anatomical'), `Mapper caveat missing: ${mapperDetail}`);
        await cdp.captureShot(opts.screenshotsDir, `unified-atlas-mapper-3d-${modeTag}.png`);
        return `Topology (${topoMeasure}) & layer toggles verified; Mapper non-spatial caveat verified.`;
      });
    }

    // 3. Same-origin postMessage boundaries + stale/forged message rejection
    await recordCheck('unified_atlas_postmessage_boundaries', async () => {
      const before = await cdp.evaluate("({ sel: document.querySelector('#selection').textContent, meas: document.querySelector('#measurements').textContent, status: document.querySelector('#status').textContent })");
      await cdp.evaluate(`(() => {
        // Forged messages from window itself (wrong source), wrong namespace, stale subject, NaN values
        window.postMessage({ namespace: 'wrong-ns', frame: 'data', type: 'state', state: { view: 'eeg', subject: 'sub-01' }, available: true, values: [{ zone: 'FORGED', value: 0.99 }] }, location.origin);
        window.postMessage({ namespace: 'nts-atlas', frame: 'anatomy', type: 'selected', id: 'FORGED_ID' }, location.origin);
        window.postMessage({ namespace: 'nts-atlas', frame: 'data', type: 'state', state: { view: 'eeg', subject: 'stale-other-subj' }, available: true, values: [{ zone: 'STALE', value: 0.88 }] }, location.origin);
        window.postMessage({ namespace: 'nts-atlas', frame: 'graph', type: 'selection', label: 'FORGED_PARCEL' }, location.origin);
      })()`);
      await sleep(200);
      const after = await cdp.evaluate("({ sel: document.querySelector('#selection').textContent, meas: document.querySelector('#measurements').textContent, status: document.querySelector('#status').textContent })");
      assert.equal(after.sel, before.sel, 'Forged postMessage altered #selection!');
      assert.equal(after.meas, before.meas, 'Forged postMessage altered #measurements!');
      assert.equal(after.meas.includes('FORGED') || after.meas.includes('STALE'), false, 'Forged/stale values leaked into DOM');
      return 'Rejected wrong-namespace, wrong-source, forged-parcel, and stale-subject postMessage payloads.';
    });

    // 4. Malformed / aborted backend export tests for #704
    await recordCheck('unified_atlas_malformed_and_aborted_exports', async () => {
      cdp.clearFaults();
      cdp.addFault({
        matches: u => u.includes('/fmri-connectome/data?dataset=ds006644'),
        action: 'fulfill',
        status: 200,
        body: { status: 'available', subjects: [{ id: 'bad-graph', graph: { centroids: [['NaN', 0, 0]], labels: ['X'], edges: [] } }] },
      });
      await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
      await cdp.waitFor("document.querySelectorAll('[data-view]').length === 5", 'atlas reloaded for malformed connectome');
      await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
      await sleep(600);
      assert.equal(await cdp.evaluate("document.querySelector('#subject')?.options.length || 0"), 0, 'Malformed connectome must not populate subjects');
      assert.equal(await cdp.evaluate("document.querySelector('#status')?.textContent.includes('Dataset view ready')"), false, 'Malformed connectome must not show ready');

      // Aborted / 503 on /vortex-field/data
      cdp.clearFaults();
      cdp.addFault({ matches: u => u.includes('/vortex-field/data'), action: 'fail', reason: 'ConnectionRefused' });
      await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
      await sleep(600);
      assert.equal(await cdp.evaluate("document.querySelector('#measurements')?.children.length || 0"), 0, 'Aborted EEG fetch must not invent values');
      assert.equal(await cdp.evaluate("(document.querySelector('#status')?.textContent.includes('Template display ready') || document.querySelector('#status')?.textContent.includes('Dataset view ready') || document.querySelector('#status')?.textContent.includes('Feature-space graph'))"), false, 'Aborted EEG fetch must not report ready');
      cdp.clearFaults();
      return 'Malformed connectome graph and aborted /vortex-field/data both failed closed without inventing subjects or values.';
    });

    // 5. Rapid view switching, desktop/mobile responsiveness, keyboard focus, reduced motion
    await recordCheck('unified_atlas_rapid_switch_responsive_keyboard', async () => {
      const seq = ['anatomy', 'eeg', 'connectome', 'topology', 'mapper', 'eeg', 'connectome', 'anatomy'];
      for (const v of seq) {
        await cdp.evaluate(`document.querySelector('[data-view="${v}"]').click()`);
        await sleep(30);
      }
      await sleep(250);
      assert.equal(await cdp.evaluate("document.querySelector('[data-view=\"anatomy\"]').getAttribute('aria-pressed')"), 'true');
      if (opts.webglDisabled) {
        await cdp.waitFor("/unavailable|not ready|could not/i.test(document.querySelector('#status').textContent) && document.querySelector('#part-select').options.length===1", 'anatomy remains unavailable after switching', 45000);
        assert.equal(await cdp.evaluate("!!document.querySelector('#reference-scene canvas')"), false, 'Disabled WebGL must not render a native scene');
      } else {
        await cdp.waitFor("!document.querySelector('#reference-scene').hidden && !!document.querySelector('#reference-scene canvas')", 'reference restored after switching', 45000);
        assert.equal(await cdp.evaluate("document.querySelector('#anatomy-frame').hidden"), true);
      }
      assert.equal(await cdp.evaluate("document.querySelector('#data-frame').hidden"), true);

      const overflows = [];
      for (const vp of [
        { width: 1440, height: 900, mobile: false, label: 'desktop-1440' },
        { width: 1280, height: 800, mobile: false, label: 'desktop-1280' },
        { width: 390, height: 844, mobile: true, label: 'mobile-390' },
        { width: 360, height: 740, mobile: true, label: 'mobile-360' },
      ]) {
        await cdp.call('Emulation.setDeviceMetricsOverride', { width: vp.width, height: vp.height, deviceScaleFactor: 1, mobile: vp.mobile });
        await sleep(80);
        const m = await cdp.evaluate('({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })');
        if (m.sw > m.iw + 2) overflows.push({ ...vp, ...m });
      }
      await cdp.call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
      await cdp.captureShot(opts.screenshotsDir, `unified-atlas-mobile-390-${modeTag}-${opts.fixtureMode}.png`);
      await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });
      assert.equal(overflows.length, 0, `Unified atlas horizontal overflow: ${JSON.stringify(overflows)}`);

      // Real keyboard Tab focus + Enter/Space view switching + reduced motion
      await cdp.dispatchKey('Tab', 'Tab', 9);
      await cdp.dispatchKey('Tab', 'Tab', 9);
      const focusStyle = await cdp.evaluate(`(() => {
        const el = document.activeElement;
        if (!el || el === document.body) return null;
        const cs = getComputedStyle(el);
        return { tag: el.tagName, outlineStyle: cs.outlineStyle, outlineWidth: cs.outlineWidth };
      })()`);
      assert.ok(focusStyle && focusStyle.outlineStyle !== 'none' && parseFloat(focusStyle.outlineWidth) > 0, `Missing visible focus ring: ${JSON.stringify(focusStyle)}`);

      await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').focus()");
      await cdp.dispatchKey('Enter', 'Enter', 13);
      await cdp.waitFor("document.querySelector('[data-view=\"mapper\"]').getAttribute('aria-pressed') === 'true'", 'keyboard Enter switched to mapper');

      await cdp.call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
      assert.equal(await cdp.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches"), true);
      await cdp.call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
      return `Rapid 8-view switch clean; 4 viewports zero overflow; focus ring ${focusStyle.tag} ${focusStyle.outlineWidth}; Enter & reduced-motion verified.`;
    });

    // 6. Interactive real-browser extension checks (#700, #701, #702) — assert visible state & UNWIRED status!
    await recordCheck('extensions_700_701_702_interactive', async () => {
      // Check wiring presence in command_center.html first
      const ccHtml = await (await fetch(`${baseUrl}/command-center`)).text();
      const ccWired700 = ccHtml.includes('spatial_graph_extension.js');
      const ccWired701 = ccHtml.includes('sci_viz/');
      const ccWired702 = ccHtml.includes('spatial_interaction_adapter.js');

      // 6a: #700 spatial_graph_extension
      const probe700 = await fetch(`${baseUrl}/static/spatial_graph_extension.js`);
      if (probe700.status === 200) {
        await cdp.call('Page.navigate', { url: `${baseUrl}/command-center#spatial` });
        await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'command center ready for #700');
        const r700 = await cdp.evaluate(`(async () => {
          const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = '/static/spatial_graph_extension.css'; document.head.append(css);
          for (const f of ['spatial_graph_fixtures.js','spatial_graph_layout.js','spatial_graph_renderer.js','spatial_graph_extension.js']) {
            await new Promise((ok, bad) => { const s = document.createElement('script'); s.src = '/static/' + f; s.onload = ok; s.onerror = () => bad(new Error(f)); document.head.append(s); });
          }
          const host = document.createElement('div'); host.id = 'nts-e2e-ext700'; host.style.width = '760px'; host.style.minHeight = '460px'; host.style.marginBottom = '24px'; host.style.overflow = 'hidden';
          document.querySelector('#cc-root').prepend(host);
          const ctrl = window.NTSSpatialGraphExtension.mount(host, { initialMode: 'workflow' });
          const initialText = host.textContent || '';
          const modeBtns = Array.from(host.querySelectorAll('button')).map(b => b.textContent.trim());
          ctrl.setMode('evidence');
          const evState = ctrl.getState();
          ctrl.setMode('computational');
          const compState = ctrl.getState();
          ctrl.setZoom(0.6); const lodCluster = ctrl.getState().semanticLevel;
          ctrl.setZoom(1.2); const lodStage = ctrl.getState().semanticLevel;
          ctrl.setZoom(1.8); const lodDetail = ctrl.getState().semanticLevel;
          ctrl.setRepositoryMetadata({ scientific_pass: true });
          const abstainNoStages = ctrl.getState().visibleNodeCount;
          ctrl.setRepositoryMetadata({ scientific_pass: true, stages: [{ id: 's1', label: 'BadGov', stage: 'prepare' }] });
          const nodesWithBadGov = ctrl.getState().visibleNodeCount;
          const visibleCanvas = !!host.querySelector('canvas');
          const hasHold = initialText.includes('HOLD / CONDITIONAL');
          const hasSynthetic = initialText.includes('SYNTHETIC');
          return { host, cleanup: () => ctrl.destroy(), hasHold, hasSynthetic, visibleCanvas, modeBtns, evMode: evState.mode, compMode: compState.mode, lodCluster, lodStage, lodDetail, abstainNoStages, nodesWithBadGov };
        })().then(async res => {
          window.__ntsExt700 = res;
          return { hasHold: res.hasHold, hasSynthetic: res.hasSynthetic, visibleCanvas: res.visibleCanvas, evMode: res.evMode, compMode: res.compMode, lodCluster: res.lodCluster, lodStage: res.lodStage, lodDetail: res.lodDetail, abstainNoStages: res.abstainNoStages, nodesWithBadGov: res.nodesWithBadGov };
        })`);
        await cdp.captureShot(opts.screenshotsDir, `ext-700-spatial-graph-${modeTag}.png`);
        await cdp.evaluate("window.__ntsExt700?.cleanup(); window.__ntsExt700?.host?.remove(); delete window.__ntsExt700;");
        assert.ok(r700.hasHold && r700.evMode === 'evidence' && r700.compMode === 'computational', `#700 visible/mode check failed: ${JSON.stringify(r700)}`);
        assert.equal(r700.abstainNoStages, 0, `#700 failed to abstain on empty malformed metadata: ${r700.abstainNoStages}`);
        if (r700.nodesWithBadGov > 0) {
          addDefect(
            'NTS-DEFECT-700-GOV-FLAG-CHECK',
            'Agent A (#700)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/spatial_graph_fixtures.js',
            'fromRepositoryMetadata() checks only for non-empty items/stages and does not reject payloads with scientific_pass: true.',
            `abstainNoStages=${r700.abstainNoStages}, nodesWithBadGov=${r700.nodesWithBadGov}`,
            'Call NTSSpatialGraphExtension.setRepositoryMetadata({ scientific_pass: true, stages: [{ id: "s1", label: "BadGov", stage: "prepare" }] }) and inspect getState().visibleNodeCount.',
          );
        }
        report.extensions.pr700_spatial_graph = {
          status: 'VERIFIED_OVERLAY_VISIBLE',
          command_center_wiring: ccWired700 ? 'WIRED' : 'UNWIRED',
          detail: r700,
        };
      } else {
        report.extensions.pr700_spatial_graph = { status: 'NOT_PRESENT_IN_CHECKOUT', command_center_wiring: 'NOT_PRESENT' };
      }

      // 6b: #701 sci_viz standalone page + programmatic SVG clipping measurement
      const probe701 = await fetch(`${baseUrl}/static/sci_viz/index.html`);
      if (probe701.status === 200) {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/sci_viz/index.html` });
        await cdp.waitFor("!!document.querySelector('#sv-panel-paired svg')", '#701 sci_viz panels loaded', 15000);
        const r701 = await cdp.evaluate(`(() => {
          const text = document.body.textContent || '';
          const panels = ['sv-panel-surfaces','sv-panel-paired'].every(id => !!document.getElementById(id)) &&
            !!document.getElementById('sv-pres-reconstruction') && !!document.getElementById('sv-pres-flips');
          const unavailCount = (text.match(/UNAVAILABLE/g) || []).length;
          // Measure SVG clipping programmatically against viewBox!
          const svg = document.querySelector('#sv-panel-paired svg');
          const vb = svg.viewBox.baseVal;
          const clipped = [];
          for (const t of svg.querySelectorAll('text')) {
            const bb = t.getBBox();
            if (bb.x < vb.x - 0.5 || bb.x + bb.width > vb.x + vb.width + 0.5) {
              clipped.push({ text: t.textContent, x: +bb.x.toFixed(1), right: +(bb.x + bb.width).toFixed(1), viewBoxWidth: vb.width });
            }
          }
          // Check overlap between first label and zero-line/left whisker boundary (leftX=250)
          const firstRow = svg.querySelector('g');
          let labelOverlap = null;
          if (firstRow) {
            const lbl = firstRow.querySelector('text');
            const bb = lbl.getBBox();
            if (bb.x + bb.width > 246) labelOverlap = { text: lbl.textContent, right: +(bb.x + bb.width).toFixed(1), plotLeftX: 250 };
          }
          // Keyboard focus tooltip check
          const focusable = document.querySelector('#sv-pres-reconstruction');
          focusable.focus();
          const hasTooltip = !!document.querySelector('[role="tooltip"]') || focusable.hasAttribute('data-tooltip');
          const sw1280 = document.documentElement.scrollWidth;
          return { panels, hasHold: text.includes('HOLD / CONDITIONAL'), hasSciFalse: text.includes('scientific_pass=false'), unavailCount, clipped, labelOverlap, hasTooltip, sw1280 };
        })()`);
        await cdp.captureShot(opts.screenshotsDir, `ext-701-sci-viz-desktop-${modeTag}.png`);
        if (r701.clipped.length > 0 || r701.labelOverlap) {
          addDefect(
            'NTS-DEFECT-SCIVIZ-SVG-CLIP',
            'Agent B (#701)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/sci_viz/charts.js',
            'Paired-comparison forest-plot SVG clips right-edge delta text beyond viewBox width=680 (and/or label text crosses plot margin leftX=250).',
            JSON.stringify({ clipped: r701.clipped, labelOverlap: r701.labelOverlap }),
            'Open /static/sci_viz/index.html at 1280x800 or 1440x960 and inspect #sv-panel-paired svg text getBBox() vs viewBox.',
          );
        }
        report.extensions.pr701_sci_viz = {
          status: 'VERIFIED_STANDALONE_VISIBLE',
          command_center_wiring: ccWired701 ? 'WIRED' : 'UNWIRED',
          detail: r701,
        };
      } else {
        report.extensions.pr701_sci_viz = { status: 'NOT_PRESENT_IN_CHECKOUT', command_center_wiring: 'NOT_PRESENT' };
      }

      // 6c: #702 spatial_interaction_adapter live keyboard/listbox/XR-resilience check
      const probe702 = await fetch(`${baseUrl}/static/spatial_interaction_adapter.js`);
      if (probe702.status === 200) {
        await cdp.call('Page.navigate', { url: `${baseUrl}/command-center#spatial` });
        await cdp.waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'command center ready for #702');
        const r702 = await cdp.evaluate(`(async () => {
          const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = '/static/spatial_interaction_a11y.css'; document.head.append(css);
          for (const f of ['spatial_a11y_preferences.js','spatial_sr_bridge.js','spatial_keyboard_nav.js','spatial_xr_resilience.js','spatial_interaction_adapter.js']) {
            await new Promise((ok, bad) => { const s = document.createElement('script'); s.src = '/static/' + f; s.onload = ok; s.onerror = () => bad(new Error(f)); document.head.append(s); });
          }
          const shell = document.querySelector('#spatial-command-root .spatial-command');
          const stages = [
            { id: 'prepare', label: 'Prepare', index: '01', description: 'Inputs' },
            { id: 'compare', label: 'Compare', index: '02', description: 'Compare' },
            { id: 'review', label: 'Review', index: '03', description: 'Review' },
          ];
          const selectedLog = [];
          const adapter = window.NTSSpatialInteractionAdapter.attach(shell, {
            viewport: null,
            xr: window.NTSSpatialXR,
            stages,
            initialMode: 'workflow',
            initialStage: 'prepare',
            onSelectStage: id => selectedLog.push(id),
          });
          await new Promise(r => setTimeout(r, 80));
          const hasLayer = !!shell.querySelector('.nts-a11y-layer');
          const hasListbox = !!shell.querySelector('[role="listbox"]');
          const xrStatus = shell.querySelector('.nts-a11y-xr-status')?.getAttribute('data-xr-status');
          const xrBtnDisabled = shell.querySelector('.nts-a11y-xr-btn')?.disabled;
          const hasBoundary = shell.querySelector('.nts-a11y-boundary')?.textContent.includes('HOLD / CONDITIONAL');
          const hasLiveRegion = !!shell.querySelector('[aria-live="polite"]');
          // Verify #699 viewport lacks orbitBy -> UNWIRED!
          const tempDiv = document.createElement('div');
          const vp = window.NTSSpatialViewport?.mount?.(tempDiv);
          const orbitByWired = typeof vp?.orbitBy === 'function';
          vp?.destroy?.();
          // Toggle reduced motion + high contrast buttons
          const rmBtn = Array.from(shell.querySelectorAll('.nts-a11y-btn')).find(b => b.textContent.includes('Reduced motion'));
          rmBtn?.click();
          const rmPressed = rmBtn?.getAttribute('aria-pressed');
          const rmAttr = shell.querySelector('.nts-a11y-layer')?.getAttribute('data-a11y-reduced-motion');
          window.__ntsExt702 = { adapter, selectedLog };
          return { hasLayer, hasListbox, xrStatus, xrBtnDisabled, hasBoundary, hasLiveRegion, orbitByWired, rmPressed, rmAttr };
        })()`);

        // Real keyboard shortcut tests: '2' selects Compare, '?' opens dialog, 'Escape' closes & restores focus
        await cdp.evaluate("document.querySelector('#spatial-command-root .nts-a11y-layer').focus?.(); document.querySelector('#spatial-command-root .nts-a11y-btn').focus()");
        await cdp.dispatchKey('2', 'Digit2', 50);
        await sleep(100);
        const selAfter2 = await cdp.evaluate("window.__ntsExt702?.selectedLog?.slice() || []");
        await cdp.dispatchKey('?', 'Slash', 191, 8);
        await sleep(150);
        const dialogOpen = await cdp.evaluate("(() => { const bd = document.querySelector('#spatial-command-root .nts-a11y-dialog-backdrop'); return !!bd && !bd.hidden; })()");
        await cdp.dispatchKey('Escape', 'Escape', 27);
        await sleep(100);
        const dialogClosed = await cdp.evaluate("(() => { const bd = document.querySelector('#spatial-command-root .nts-a11y-dialog-backdrop'); return !!bd && bd.hidden === true; })()");
        assert.equal(dialogOpen, true, '#702 shortcut dialog did not open on ?');
        assert.equal(dialogClosed, true, '#702 shortcut dialog did not close on Escape');
        await cdp.captureShot(opts.screenshotsDir, `ext-702-a11y-layer-${modeTag}.png`);
        await cdp.evaluate("window.__ntsExt702?.adapter?.destroy(); delete window.__ntsExt702;");

        assert.ok(r702.hasLayer && r702.hasListbox && r702.hasBoundary && r702.hasLiveRegion, `#702 missing visible a11y elements: ${JSON.stringify(r702)}`);
        assert.equal(r702.xrStatus, 'desktop_only', `Expected desktop_only XR resilience status, got ${r702.xrStatus}`);
        assert.equal(r702.xrBtnDisabled, true, '#702 XR button must be disabled in desktop headless browser');
        assert.equal(r702.rmPressed, 'true', '#702 Reduced motion button did not toggle aria-pressed');

        report.extensions.pr702_spatial_a11y = {
          status: 'VERIFIED_OVERLAY_VISIBLE',
          command_center_wiring: ccWired702 ? 'WIRED' : 'UNWIRED',
          viewport_orbitBy_wiring: r702.orbitByWired ? 'WIRED' : 'UNWIRED',
          detail: { ...r702, selAfter2, dialogOpen, dialogClosed },
        };
      } else {
        report.extensions.pr702_spatial_a11y = { status: 'NOT_PRESENT_IN_CHECKOUT', command_center_wiring: 'NOT_PRESENT' };
      }

      return `pr700=${report.extensions.pr700_spatial_graph.status}(${report.extensions.pr700_spatial_graph.command_center_wiring}), pr701=${report.extensions.pr701_sci_viz.status}(${report.extensions.pr701_sci_viz.command_center_wiring}), pr702=${report.extensions.pr702_spatial_a11y.status}(${report.extensions.pr702_spatial_a11y.command_center_wiring}, orbitBy=${report.extensions.pr702_spatial_a11y.viewport_orbitBy_wiring || 'n/a'})`;
    });

    // 7. Zero unexpected runtime/console errors
    await recordCheck('zero_runtime_console_errors', async () => {
      const webglRuntimeErrors = opts.webglDisabled
        ? cdp.runtimeErrors.filter(line => /Error creating WebGL context/i.test(line))
        : [];
      if (webglRuntimeErrors.length > 0) {
        addDefect(
          'NTS-DEFECT-704-WEBGL-UNCAUGHT',
          'Codex (#704)',
          'low',
          'apps/awareness_studio/src/awareness_studio/web/static/brain_anatomy.html',
          'new THREE.WebGLRenderer(...) is not wrapped in try/catch, emitting uncaught WebGL context errors when WebGL is disabled (global error handler still posts fallback error to parent).',
          webglRuntimeErrors[0],
          'Disable WebGL (getContext -> null) and open /static/unified_spatial.html with pinned three@0.166.1 available.',
        );
      }
      const unexpectedRuntime = opts.webglDisabled
        ? cdp.runtimeErrors.filter(line => !/Error creating WebGL context/i.test(line))
        : cdp.runtimeErrors;
      assert.deepEqual(unexpectedRuntime, [], `Runtime exceptions: ${JSON.stringify(unexpectedRuntime)}`);
      const unexpected = cdp.consoleErrors.filter(line =>
        !line.includes('/favicon.ico') &&
        !line.includes('ERR_CONNECTION_REFUSED') &&
        !line.includes('ERR_FAILED') &&
        !line.includes('ERR_ABORTED') &&
        !(opts.webglDisabled && /webgl|context/i.test(line)) &&
        !(!opts.allowCdn && !opts.cdnLibs && /cdn\.jsdelivr|three\.module|module script|3D renderer/i.test(line))
      );
      assert.deepEqual(unexpected, [], `Unexpected console errors: ${JSON.stringify(unexpected)}`);
      return `runtimeErrors=${unexpectedRuntime.length} (raw=${cdp.runtimeErrors.length}), unexpectedConsole=${unexpected.length} (raw=${cdp.consoleErrors.length})`;
    });

    report.runtimeErrors = cdp.runtimeErrors;
    report.consoleErrors = cdp.consoleErrors;
    report.externalRequestsBlocked = [...cdp.externalRequestsBlocked].sort();
    report.externalRequestsAllowed = [...cdp.externalRequestsAllowed].sort();
    report.localCdnServed = [...cdp.localCdnServed].sort();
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
    defects: report.defects.map(d => d.id),
    extensions: Object.fromEntries(Object.entries(report.extensions).map(([k, v]) => [k, `${v.status}:${v.command_center_wiring}`])),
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
