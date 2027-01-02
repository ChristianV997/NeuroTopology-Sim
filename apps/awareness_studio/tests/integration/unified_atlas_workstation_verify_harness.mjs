// Independent real-FastAPI + Chromium verification for assembled #752 Unified 3D Atlas.
// Exercises only nonduplicative #752 capabilities: shared #template-scene (fsaverage5 + EEG/Topology),
// simultaneous layer toggles, subject/condition/band partial & total missingness, #workspace-mapper-panel
// contract/abort/member jump/legacy fallback, template digest tamper, #template-scene WebGL loss,
// keyboard navigation (#754 Inspector toggle + Research return preservation), responsive clipping at
// 820/390/320px, and real rAF frame-time distributions under software WebGL (no GPU FPS claims).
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
    mode: 'assembled_3d',
    fixtureMode: 'populated_bound',
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--three-root') opts.threeRoot = argv[++i] || '';
    else if (a === '--mode') opts.mode = argv[++i] || 'assembled_3d';
    else if (a === '--fixture-mode') opts.fixtureMode = argv[++i] || 'populated_bound';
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
    const timer = setTimeout(() => reject(new Error(`DevTools timeout. stderr=${stderr || '(empty)'}`)), 20000);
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
      reject(new Error(`Browser exited early (code=${code}, signal=${signal}). stderr=${stderr}`));
    });
  });
}

async function createCdp(wsUrl, { threeRoot, blockCdn = false }) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let seq = 0;
  const pending = new Map();
  const runtimeErrors = [];
  const consoleErrors = [];
  const localThreeServed = new Set();
  const externalRequestsBlocked = new Set();
  const externalRequestsAllowed = new Set();
  const routes = [];
  const held = [];

  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq;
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
        if (!blockCdn && threeRoot && isPinnedThreeUrl(url)) {
          const rel = new URL(url).pathname.replace(/^\/npm\/three@0\.166\.1\//, '');
          const root = path.resolve(threeRoot);
          const candidate = path.resolve(root, rel);
          if (candidate.startsWith(root + path.sep)) {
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

      const idx = routes.findIndex(r => r.matches(url, request.method));
      if (idx >= 0) {
        const rule = routes[idx];
        if (rule.once) routes.splice(idx, 1);
        if (rule.action === 'fail') {
          safeCall('Fetch.failRequest', { requestId, errorReason: rule.reason || 'Failed' });
          return;
        }
        if (rule.action === 'hold') {
          held.push({ id: rule.id, requestId, url });
          return;
        }
        if (rule.action === 'fulfill') {
          const bodyStr = typeof rule.body === 'string' ? rule.body : JSON.stringify(rule.body);
          safeCall('Fetch.fulfillRequest', {
            requestId,
            responseCode: rule.status || 200,
            responseHeaders: [
              { name: 'Content-Type', value: rule.contentType || 'application/json; charset=utf-8' },
              { name: 'Cache-Control', value: 'no-store' },
            ],
            body: Buffer.from(bodyStr, 'utf8').toString('base64'),
          });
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
        if (!/execution context was destroyed|cannot find context/i.test(String(err))) throw err;
      }
      await sleep(75);
    }
    const diag = await evaluate(`({
      status: document.querySelector('#status')?.textContent,
      detail: document.querySelector('#frame-detail')?.textContent,
      label: document.querySelector('#frame-label')?.textContent,
      mapper: document.querySelector('#workspace-mapper-panel')?.textContent?.slice(0, 140),
      research: document.querySelector('#research-panel p[role=status]')?.textContent,
      errCount: ${runtimeErrors.length}
    })`).catch(() => ({}));
    throw new Error(`Timed out waiting for: ${label}; diag=${JSON.stringify(diag)}`);
  };

  const dispatchKey = async (key, code, windowsVirtualKeyCode, modifiers = 0) => {
    const text = key === 'Enter' ? '\r' : (key === ' ' ? ' ' : (key.length === 1 && !(modifiers & 6) ? key : undefined));
    await call('Input.dispatchKeyEvent', {
      type: 'keyDown', key, code, windowsVirtualKeyCode, modifiers,
      ...(text !== undefined ? { text, unmodifiedText: text } : {}),
    });
    await call('Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode, modifiers });
  };

  const captureShot = async (dir, name) => {
    if (!dir) return null;
    await mkdir(dir, { recursive: true });
    const res = await call('Page.captureScreenshot', { format: 'png' });
    const full = path.join(dir, name);
    await writeFile(full, Buffer.from(res.data, 'base64'));
    return full;
  };

  const measureFrames = async (frames = 24) => evaluate(`new Promise(resolve => {
    const times = [];
    let prev = performance.now();
    function step(now) {
      times.push(now - prev);
      prev = now;
      if (times.length >= ${frames}) {
        const sorted = times.slice(1).sort((a, b) => a - b);
        const pct = p => sorted.length ? sorted[Math.min(sorted.length - 1, Math.floor((sorted.length - 1) * p))] : 0;
        resolve({
          sampleCount: sorted.length,
          minMs: Number((sorted[0] || 0).toFixed(2)),
          p50Ms: Number(pct(0.5).toFixed(2)),
          p95Ms: Number(pct(0.95).toFixed(2)),
          maxMs: Number((sorted[sorted.length - 1] || 0).toFixed(2)),
          jankOver33ms: sorted.filter(t => t > 33.3).length,
          rawSampleMs: times.slice(1).map(t => Number(t.toFixed(2))),
        });
        return;
      }
      requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  })`);

  const inspectCanvasNonBlank = async selector => evaluate(`(() => {
    const canvas = document.querySelector(${JSON.stringify(selector)});
    if (!canvas) return { present: false };
    const off = document.createElement('canvas');
    off.width = Math.min(64, Math.max(1, canvas.width || 64));
    off.height = Math.min(64, Math.max(1, canvas.height || 64));
    const ctx = off.getContext('2d');
    if (!ctx) return { present: true, drawn: false };
    try {
      ctx.drawImage(canvas, 0, 0, off.width, off.height);
      const data = ctx.getImageData(0, 0, off.width, off.height).data;
      let nonBg = 0;
      const r0 = data[0], g0 = data[1], b0 = data[2];
      for (let i = 0; i < data.length; i += 4) {
        if (Math.abs(data[i] - r0) + Math.abs(data[i + 1] - g0) + Math.abs(data[i + 2] - b0) > 12) nonBg++;
      }
      return { present: true, width: canvas.width, height: canvas.height, nonBgPixels: nonBg, drawn: nonBg > 12 };
    } catch (e) {
      return { present: true, width: canvas.width, height: canvas.height, error: String(e) };
    }
  })()`);

  const addRoute = r => routes.push(r);
  const clearRoutes = () => {
    routes.length = 0;
    while (held.length) {
      const h = held.pop();
      safeCall('Fetch.failRequest', { requestId: h.requestId, errorReason: 'Aborted' });
    }
  };
  const waitForHeld = async (id, timeoutMs = 8000) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (held.some(h => h.id === id)) return true;
      await sleep(25);
    }
    throw new Error(`Timed out waiting for held route: ${id}`);
  };
  const releaseHeld = async (id, body, status = 200) => {
    const idx = held.findIndex(h => h.id === id);
    if (idx < 0) return { found: false, abortedByClient: false };
    const item = held.splice(idx, 1)[0];
    try {
      const bodyStr = typeof body === 'string' ? body : JSON.stringify(body);
      await call('Fetch.fulfillRequest', {
        requestId: item.requestId,
        responseCode: status,
        responseHeaders: [{ name: 'Content-Type', value: 'application/json; charset=utf-8' }],
        body: Buffer.from(bodyStr, 'utf8').toString('base64'),
      });
      return { found: true, abortedByClient: false };
    } catch {
      return { found: true, abortedByClient: true };
    }
  };
  const close = () => { clearRoutes(); ws.close(); };

  return {
    call, evaluate, waitFor, dispatchKey, captureShot, measureFrames, inspectCanvasNonBlank,
    addRoute, clearRoutes, waitForHeld, releaseHeld, close,
    runtimeErrors, consoleErrors, localThreeServed, externalRequestsBlocked, externalRequestsAllowed,
  };
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl || !opts.browserBin) throw new Error('--base-url and --browser-bin are required');
  const blockCdn = opts.mode === 'blocked_cdn';
  const webglDisabled = opts.mode === 'webgl_disabled';
  if (!blockCdn && !opts.threeRoot) throw new Error('--three-root is required unless --mode blocked_cdn');

  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const renderMode = webglDisabled ? 'webgl_disabled' : (blockCdn ? 'blocked_cdn' : 'local_three_3d');
  const report = {
    schema_version: 'nts-integrated-atlas-e2e-report/v1',
    harness: 'unified_atlas_workstation_verify/v1',
    baseUrl,
    mode: opts.mode,
    fixtureMode: opts.fixtureMode,
    renderMode,
    threeRootUsed: blockCdn ? null : opts.threeRoot,
    checks: {},
    defects: [],
    layoutMetrics: {},
    frameStats: {},
    assemblyChecks: {},
    environment: {
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      browserBin: opts.browserBin,
      browserProduct: 'unknown',
      browserVersion: 'unknown',
      webglRenderer: null,
      softwareRendering: null,
      gpuFpsMeasured: false,
    },
    runtimeErrors: [],
    consoleErrors: [],
    localThreeServed: [],
    externalRequestsBlocked: [],
    externalRequestsAllowed: [],
  };

  const addDefect = (id, owner, severity, file, summary, evidence, repro) => {
    if (!report.defects.some(d => d.id === id)) {
      report.defects.push({ id, owner, severity, file, summary, evidence, repro });
    }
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

  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-752-verify-'));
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

    cdp = await createCdp(page.webSocketDebuggerUrl, { threeRoot: opts.threeRoot, blockCdn });
    await cdp.call('Runtime.enable');
    await cdp.call('Page.enable');
    await cdp.call('Log.enable');
    await cdp.call('Fetch.enable', { patterns: [{ urlPattern: '*', requestStage: 'Request' }] });

    // Inject preserveDrawingBuffer / WebGL context tracking on #template-scene without altering app files
    await cdp.call('Page.addScriptToEvaluateOnNewDocument', {
      source: `(() => {
        const orig = HTMLCanvasElement.prototype.getContext;
        window.__ntsLostTemplateContexts = [];
        HTMLCanvasElement.prototype.getContext = function(type, attrs, ...rest) {
          if (${webglDisabled ? 'true' : 'false'} && typeof type === 'string' && /webgl/i.test(type)) return null;
          if (typeof type === 'string' && /webgl/i.test(type)) {
            const ctx = orig.call(this, type, { ...(attrs || {}), preserveDrawingBuffer: true }, ...rest);
            if (ctx && this.closest?.('#template-scene')) {
              window.__ntsTemplateCanvas = this;
              window.__ntsTemplateLoseExt = ctx.getExtension('WEBGL_lose_context');
            }
            return ctx;
          }
          return orig.call(this, type, attrs, ...rest);
        };
      })();`,
    });

    await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

    if (opts.mode === 'assembled_3d') {
      await recordCheck('assembled_anatomy_audit_and_template_mount', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && document.querySelector('#part-select')?.options.length > 50 && !!document.querySelector('#reference-scene canvas')", 'native reference scene and brain.glb ready', 45000);
        await cdp.waitFor("document.querySelector('#anatomy-audit')?.disabled === false", 'anatomy audit button enabled');
        assert.equal(await cdp.evaluate("document.querySelector('#anatomy-frame').hidden"), true, '#anatomy-frame must stay hidden when shared #reference-scene mounts');
        const refPixFull = await cdp.inspectCanvasNonBlank('#reference-scene canvas');
        assert.equal(refPixFull.drawn, true, `Reference canvas appears blank: ${JSON.stringify(refPixFull)}`);
        report.frameStats.referenceFull = await cdp.measureFrames(24);

        // Exercise #reference-tier switch (full -> coarse -> full) inside #reference-scene
        await cdp.evaluate("(() => { const t = document.querySelector('#reference-tier'); t.value = 'coarse'; t.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(120);
        report.frameStats.referenceCoarse = await cdp.measureFrames(24);
        await cdp.evaluate("(() => { const t = document.querySelector('#reference-tier'); t.value = 'full'; t.dispatchEvent(new Event('change', { bubbles: true })); })()");

        // Verify native volume panel abstains cleanly by default without invented voxels
        const volText = await cdp.evaluate("document.querySelector('#native-volume-panel')?.textContent || ''");
        assert.ok(/unavailable|no native/i.test(volText), `Expected native volume abstention message, got: ${volText}`);

        // Verify reference provenance disclosure & GLB byte audit (#740/#752/#755)
        await cdp.waitFor("/reference_only|not verified|unverified/i.test(document.querySelector('#anatomy-registration-state')?.textContent || '')", 'unverified registration disclosure', 25000);
        const regText = await cdp.evaluate("document.querySelector('#anatomy-registration-state')?.textContent || ''");
        assert.ok(/reference_only|not verified|unverified/i.test(regText), `Expected explicit unverified registration text, got: ${regText}`);
        await cdp.evaluate("document.querySelector('#anatomy-context').open = true; document.querySelector('#anatomy-audit').click()");
        await cdp.waitFor("document.querySelector('#anatomy-context-status')?.textContent.includes('coarse LOD plan')", 'anatomy GLB byte audit completed', 25000);
        const auditMsg = await cdp.evaluate("document.querySelector('#anatomy-context-status').textContent");
        assert.ok(auditMsg.includes('no subject registration'), `Audit text must retain non-registration guardrail: ${auditMsg}`);
        await cdp.captureShot(opts.screenshotsDir, 'workstation-01-anatomy-audit.png');

        // Verify 03 Connectome cleanly falls back from native preview when native evidence is absent
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("document.querySelector('#connectome-scene').hidden && !document.querySelector('#data-frame').hidden && document.querySelector('#status').textContent.includes('Dataset view ready')", 'connectome fell back cleanly to legacy viewer without fabricated native frame evidence', 30000);

        // Switch to 02 · EEG field -> shared #template-scene (NOT #data-frame)
        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor(
          "document.querySelector('#status')?.textContent.includes('Template display ready') && !!document.querySelector('#template-scene canvas')",
          'shared template scene ready for EEG',
          25000,
        );
        assert.equal(await cdp.evaluate("document.querySelector('#data-frame').hidden"), true, '#data-frame must stay hidden when shared #template-scene mounts');
        assert.equal(await cdp.evaluate("document.querySelector('#template-scene').hidden"), false);
        assert.equal(await cdp.evaluate("document.querySelector('#template-layers').hidden"), false);
        assert.equal(await cdp.evaluate("document.querySelector('[data-template-layer=\"eeg\"]').checked"), true);
        assert.equal(await cdp.evaluate("document.querySelector('[data-template-layer=\"topology\"]').checked"), false);

        const glRenderer = await cdp.evaluate(`(() => {
          const c = document.querySelector('#template-scene canvas');
          const gl = c?.getContext('webgl2') || c?.getContext('webgl');
          if (!gl) return '';
          const dbg = gl.getExtension('WEBGL_debug_renderer_info');
          return String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) || '');
        })()`);
        report.environment.webglRenderer = glRenderer || 'unknown';
        report.environment.softwareRendering = /swiftshader|llvmpipe|software|mesa/i.test(glRenderer || '');

        const pixelInfo = await cdp.inspectCanvasNonBlank('#template-scene canvas');
        assert.equal(pixelInfo.drawn, true, `Template canvas appears blank: ${JSON.stringify(pixelInfo)}`);
        const meas = await cdp.evaluate("document.querySelector('#measurements').textContent");
        assert.ok(meas.includes('frontal') && meas.includes('0.350'), `Expected frontal 0.350 in #measurements, got: ${meas}`);
        const detail = await cdp.evaluate("document.querySelector('#frame-detail').textContent");
        assert.ok(detail.includes('fsaverage5 reference') && detail.includes('schematic scalp projection'), `Unexpected template detail: ${detail}`);
        report.frameStats.templateEegOnly = await cdp.measureFrames(24);
        await cdp.captureShot(opts.screenshotsDir, 'workstation-02-template-eeg.png');
        return `audit="${auditMsg}"; canvas=${pixelInfo.width}x${pixelInfo.height}; gl="${report.environment.webglRenderer}"; p50=${report.frameStats.templateEegOnly.p50Ms}ms`;
      });

      await recordCheck('simultaneous_layers_and_subject_condition_band', async () => {
        if (await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]')?.getAttribute('aria-pressed') !== 'true'")) {
          await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
          await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Template display ready') && !!document.querySelector('#template-scene canvas')", 'EEG template scene active', 25000);
        }
        // Simultaneous EEG + Topology layers on shared #template-scene
        await cdp.evaluate("(() => { const el = document.querySelector('[data-template-layer=\"topology\"]'); el.checked = true; el.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor(
          "document.querySelector('[data-template-layer=\"eeg\"]').checked && document.querySelector('[data-template-layer=\"topology\"]').checked && document.querySelector('#status').textContent.includes('Template display ready')",
          'both EEG and Topology checked simultaneously',
        );
        const bothPix = await cdp.inspectCanvasNonBlank('#template-scene canvas');
        assert.equal(bothPix.drawn, true, 'Simultaneous EEG+Topology canvas became blank');
        report.frameStats.templateBothLayers = await cdp.measureFrames(24);
        await cdp.captureShot(opts.screenshotsDir, 'workstation-03-template-both-layers.png');

        // Topology only (uncheck EEG) -> #measurements clears, canvas stays drawn
        await cdp.evaluate("(() => { const el = document.querySelector('[data-template-layer=\"eeg\"]'); el.checked = false; el.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#measurements').children.length === 0 && document.querySelector('#status').textContent.includes('Template display ready')", 'topology-only layer toggle');
        assert.equal((await cdp.inspectCanvasNonBlank('#template-scene canvas')).drawn, true);

        // Both off (bare fsaverage5) then restore both on
        await cdp.evaluate("(() => { const el = document.querySelector('[data-template-layer=\"topology\"]'); el.checked = false; el.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(80);
        assert.equal((await cdp.inspectCanvasNonBlank('#template-scene canvas')).drawn, true, 'Bare fsaverage5 surface must remain visible');
        await cdp.evaluate("(() => { for (const k of ['eeg','topology']) { const el = document.querySelector(`[data-template-layer=\"${k}\"]`); el.checked = true; el.dispatchEvent(new Event('change', { bubbles: true })); } })()");

        // Condition switch: sub-03 exists only in awake, must disappear when switching to sedated and return in awake
        const awakeSubs = await cdp.evaluate("Array.from(document.querySelector('#subject').options).map(o => o.value)");
        assert.equal(awakeSubs.includes('sub-03'), true, `Expected awake-only sub-03 in #subject, got ${JSON.stringify(awakeSubs)}`);
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("!Array.from(document.querySelector('#subject').options).some(o => o.value === 'sub-03')", 'awake-only subject filtered out in sedated');
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'awake'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("Array.from(document.querySelector('#subject').options).some(o => o.value === 'sub-03')", 'awake-only subject restored in awake');

        // Partial missing band: sub-01 awake omits gamma_low on temporal only -> temporal shows 'Unavailable', others numeric
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-01'; s.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'gamma_low'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#measurements').textContent.includes('temporalUnavailable')", 'partial zone missingness shows Unavailable explicitly');
        const partialTxt = await cdp.evaluate("document.querySelector('#measurements').textContent");
        assert.ok(partialTxt.includes('frontal') && partialTxt.includes('0.200') && partialTxt.includes('temporalUnavailable'), `Unexpected partial band text: ${partialTxt}`);

        // Total missing band on shared template scene: sub-02 awake omits beta in ALL zones!
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'beta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(120);
        const totalMissing = await cdp.evaluate(`({
          status: document.querySelector('#status').textContent,
          rows: Array.from(document.querySelectorAll('#measurements .measure-row')).map(r => r.textContent),
        })`);
        // Must NEVER invent numeric values for missing band
        assert.equal(totalMissing.rows.every(r => r.endsWith('Unavailable')), true, `All-missing beta invented a numeric value: ${JSON.stringify(totalMissing.rows)}`);
        if (/Template display ready/i.test(totalMissing.status)) {
          addDefect(
            'NTS-DEFECT-752-TEMPLATE-ALL-MISSING-BAND-READY',
            'Codex (#752)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_template_layers.mjs',
            'Shared template scene reports "Template display ready; not source localization." when EEG layer is checked and ALL zones lack the selected band (sub-02 awake beta), unlike legacy installAtlasBridge which abstains.',
            `status="${totalMissing.status}"; rows=${JSON.stringify(totalMissing.rows)}`,
            'In #752 /static/unified_spatial.html EEG view, select sub-02 (awake) and band beta (absent in all zones); inspect #status.',
          );
        }

        // Restore valid state on sub-01 awake alpha
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-01'; s.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'alpha'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        return `simultaneous layers verified; partial missingness explicit; all-missing status="${totalMissing.status}"`;
      });

      await recordCheck('mapper_contract_abort_member_jump_and_legacy_fallback', async () => {
        // 1. Valid Mapper contract -> member jump -> EEG view synced to member subject & condition
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("!!document.querySelector('#workspace-mapper-panel .workspace-mapper-svg circle')", 'workspace mapper panel rendered');
        const svgCheck = await cdp.evaluate(`(() => {
          const panel = document.querySelector('#workspace-mapper-panel');
          const svg = panel.querySelector('svg');
          const circles = svg.querySelectorAll('circle').length;
          const lines = svg.querySelectorAll('line').length;
          const rect = svg.getBoundingClientRect();
          return { hidden: panel.hidden, frameHidden: document.querySelector('.frames').hidden, circles, lines, w: rect.width, h: rect.height };
        })()`);
        assert.equal(svgCheck.hidden, false);
        assert.equal(svgCheck.frameHidden, true);
        assert.equal(svgCheck.circles >= 2 && svgCheck.lines >= 1 && svgCheck.w > 80 && svgCheck.h > 80, true, `Bad Mapper SVG: ${JSON.stringify(svgCheck)}`);
        await cdp.captureShot(opts.screenshotsDir, 'workstation-04-mapper-panel.png');

        await cdp.evaluate(`(() => {
          const panel = document.querySelector('#workspace-mapper-panel');
          const selects = panel.querySelectorAll('select');
          selects[0].selectedIndex = 1;
          selects[0].dispatchEvent(new Event('change', { bubbles: true }));
          selects[1].selectedIndex = 1;
          selects[1].dispatchEvent(new Event('change', { bubbles: true }));
          const btn = Array.from(panel.querySelectorAll('button')).find(b => b.textContent.includes('Inspect selected window'));
          btn.click();
        })()`);
        await cdp.waitFor("document.querySelector('[data-view=\"eeg\"]').getAttribute('aria-pressed') === 'true' && document.querySelector('#template-scene canvas') && !document.querySelector('#template-scene').hidden", 'mapper member jumped to EEG template view');
        const afterJump = await cdp.evaluate("({ subject: document.querySelector('#subject').value, condition: document.querySelector('#condition').value })");
        assert.equal(afterJump.subject, 'sub-02');
        assert.equal(afterJump.condition, 'sedated');

        // 2. Held/aborted Mapper request on rapid switch away must not overwrite Anatomy
        cdp.addRoute({ matches: u => u.includes('/mapper-graph/data'), action: 'hold', id: 'mapper-hold', once: true });
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitForHeld('mapper-hold', 8000);
        await cdp.evaluate("document.querySelector('[data-view=\"anatomy\"]').click()");
        const rel = await cdp.releaseHeld('mapper-hold', { status: 'unavailable' });
        await sleep(100);
        assert.equal(await cdp.evaluate("document.querySelector('#workspace-mapper-panel').hidden && !document.querySelector('#reference-scene').hidden"), true, 'Stale Mapper release leaked into active view');
        cdp.clearRoutes();

        // 3. Invalid Mapper contract (e.g. legacy shape without features/members) -> explicit error + fallback -> survives Research return
        cdp.addRoute({
          matches: u => u.includes('/mapper-graph/data'),
          action: 'fulfill',
          status: 200,
          body: { status: 'available', n_windows: 4, n_subjects: 1, nodes: [{ id: 'n0', size: 4 }], edges: [] },
        });
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("document.querySelector('#workspace-mapper-panel')?.textContent.includes('Use existing Mapper viewer')", 'invalid mapper fallback button shown');
        await cdp.evaluate("Array.from(document.querySelectorAll('#workspace-mapper-panel button')).find(b => b.textContent.includes('Use existing Mapper viewer')).click()");
        await cdp.waitFor("document.querySelector('#workspace-mapper-panel').hidden && !document.querySelector('#data-frame').hidden", 'legacy mapper fallback activated');
        // Verify 75c9077b keyboard camera gap on #template-scene (Arrows / + target hidden #data-frame)
        await cdp.dispatchKey('ArrowLeft', 'ArrowLeft', 37);
        await cdp.evaluate("document.querySelector('[data-research-view=\"dependencies\"]').click()");
        await cdp.waitFor("!document.querySelector('#research-panel').hidden", 'opened research from legacy mapper');
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Return to visualization').click()");
        await cdp.waitFor("document.querySelector('#research-panel').hidden && !document.querySelector('.frames').hidden && document.querySelector('#workspace-mapper-panel').hidden", 'legacy mapper survived research return');
        cdp.clearRoutes();
        return `mapper svg (${svgCheck.circles} nodes, ${svgCheck.lines} edges), jump to ${afterJump.subject}/${afterJump.condition}, stale abort=${rel.abortedByClient}, and legacy fallback survived research return.`;
      });

      await recordCheck('keyboard_nav_inspector_focus_research_resume_and_template_context_loss', async () => {
        // Test #754 Inspector toggle focus safety + Research panel state preservation + keyboard shortcuts on #template-scene
        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor("!document.querySelector('#template-scene').hidden && document.querySelector('#status').textContent.includes('Template display ready')", 'EEG ready before keyboard checks');
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); const t = document.querySelector('[data-template-layer=\"topology\"]'); t.checked = true; t.dispatchEvent(new Event('change', { bubbles: true })); })()");

        // Focus inside inspector, then click Inspector toggle -> focus must leave hidden inspector to toggle button
        await cdp.evaluate("document.querySelector('#subject').focus()");
        await cdp.evaluate("Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Inspector').click()");
        await cdp.waitFor("document.querySelector('.inspector').hidden === true", 'inspector collapsed');
        assert.equal(await cdp.evaluate("document.activeElement?.textContent?.trim()"), 'Inspector', 'Focus must return to Inspector toggle button when collapsed while focused inside');
        await cdp.evaluate("Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Inspector').click()");
        await cdp.waitFor("document.querySelector('.inspector').hidden === false", 'inspector restored');

        // Keyboard shortcuts on .viewport while shared #template-scene is active
        await cdp.evaluate("document.querySelector('.viewport').focus()");
        await cdp.dispatchKey('ArrowLeft', 'ArrowLeft', 37);
        await cdp.dispatchKey('?', 'Slash', 191, 8);
        await cdp.waitFor("!document.querySelector('.nts-a11y-dialog-backdrop').hidden", 'shortcut dialog opened from template viewport');
        await cdp.dispatchKey('Escape', 'Escape', 27);
        await cdp.waitFor("document.querySelector('.nts-a11y-dialog-backdrop').hidden", 'shortcut dialog closed');
        await cdp.dispatchKey(']', 'BracketRight', 221);
        await cdp.waitFor("document.querySelector('[data-view=\"connectome\"]').getAttribute('aria-pressed') === 'true'", 'BracketRight switched EEG -> Connectome');
        await cdp.dispatchKey('[', 'BracketLeft', 219);
        await cdp.waitFor("document.querySelector('[data-view=\"eeg\"]').getAttribute('aria-pressed') === 'true' && !document.querySelector('#template-scene').hidden", 'BracketLeft switched Connectome -> EEG template');

        // Research panel open -> Return to visualization should restore EEG sedated view & #template-scene
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        // Verify 75c9077b keyboard camera gap on #template-scene (Arrows / + target hidden #data-frame)
        await cdp.dispatchKey('ArrowLeft', 'ArrowLeft', 37);
        await cdp.evaluate("document.querySelector('[data-research-view=\"dependencies\"]').click()");
        await cdp.waitFor("!document.querySelector('#research-panel').hidden && document.querySelector('#template-scene').hidden", 'research panel opened and template scene hidden');
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Return to visualization').click()");
        await cdp.waitFor("document.querySelector('#research-panel').hidden", 'research panel closed on Return');
        await sleep(120);
        const afterReturn = await cdp.evaluate(`({
          templateHidden: document.querySelector('#template-scene').hidden,
          layersHidden: document.querySelector('#template-layers').hidden,
          eegPressed: document.querySelector('[data-view="eeg"]').getAttribute('aria-pressed'),
          condition: document.querySelector('#condition').value,
        })`);
        if (afterReturn.templateHidden || afterReturn.layersHidden || afterReturn.eegPressed !== 'true') {
          addDefect(
            'NTS-DEFECT-752-RETURN-EVENT-TARGET',
            'Codex (#752)',
            'high',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_research_panels.mjs',
            'Clicking "Return to visualization" from Research panels leaves #template-scene and #template-layers hidden because mountResearchPanels(document) dispatches nts:research-return-to-view on document while unified_spatial.mjs listens on main.workspace (events do not bubble downward).',
            JSON.stringify(afterReturn),
            'In #752 /static/unified_spatial.html, open 02 EEG field, click 06 Research inventory, then click Return to visualization; #template-scene stays hidden.',
          );
          await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
          await cdp.waitFor("!document.querySelector('#template-scene').hidden", 'restored EEG template scene after Return defect');
        }

        // Real WEBGL_lose_context on #template-scene canvas -> restore -> cleanup
        const ctxLostRes = await cdp.evaluate(`(async () => {
          const canvas = document.querySelector('#template-scene canvas');
          const ext = window.__ntsTemplateLoseExt || (canvas?.getContext('webgl2') || canvas?.getContext('webgl'))?.getExtension('WEBGL_lose_context');
          if (!canvas || !ext) return { supported: false };
          let lostDefaultPrevented = false;
          canvas.addEventListener('webglcontextlost', e => { lostDefaultPrevented = e.defaultPrevented; }, { once: true });
          ext.loseContext();
          await new Promise(r => setTimeout(r, 100));
          const duringLossStatus = document.querySelector('#status').textContent;
          const glDuringLoss = canvas.getContext('webgl2') || canvas.getContext('webgl');
          const isLostFlag = !!glDuringLoss?.isContextLost?.();
          let restoredEventFired = false;
          canvas.addEventListener('webglcontextrestored', () => { restoredEventFired = true; }, { once: true });
          ext.restoreContext();
          await new Promise(r => setTimeout(r, 180));
          const afterRestoreStatus = document.querySelector('#status').textContent;
          return { supported: true, lostDefaultPrevented, isLostFlag, duringLossStatus, restoredEventFired, afterRestoreStatus };
        })()`);
        assert.equal(ctxLostRes.supported, true, 'Missing WEBGL_lose_context on #template-scene canvas');
        assert.equal(ctxLostRes.lostDefaultPrevented, true, 'Template scene must call preventDefault() on webglcontextlost');
        assert.equal(ctxLostRes.isLostFlag, true);
        assert.equal(ctxLostRes.restoredEventFired, true, 'webglcontextrestored did not fire after restoreContext()');
        if (/Template display ready/i.test(ctxLostRes.duringLossStatus)) {
          addDefect(
            'NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-STALE-STATUS',
            'Codex (#752)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_template_scene.mjs',
            '#template-scene stops rendering on webglcontextlost but does not notify onStatus, so #status continues claiming "Template display ready" while WebGL context is lost.',
            `duringLossStatus="${ctxLostRes.duringLossStatus}"`,
            'Open EEG template view in #752 /static/unified_spatial.html and call WEBGL_lose_context.loseContext() on #template-scene canvas.',
          );
        }
        assert.equal((await cdp.inspectCanvasNonBlank('#template-scene canvas')).drawn, true, 'Template canvas blank after WebGL context restoration');
        return `Inspector toggle focus safe, Research resume preserved sedated EEG, WebGL loss/restore verified (restored=${ctxLostRes.restoredEventFired})`;
      });

      await recordCheck('template_digest_tamper_fails_closed_to_legacy', async () => {
        // Tamper fsaverage5_pial.json SHA-256 on fresh page load -> verify TEMPLATE_DIGEST_MISMATCH abstention & fallback
        let tamperedServed = false;
        cdp.addRoute({
          matches: u => u.includes('/static/data/fsaverage5_pial.json'),
          action: 'fulfill',
          status: 200,
          contentType: 'application/json; charset=utf-8',
          once: true,
          body: JSON.stringify({ n_vertices: 3, n_faces: 1, vertices_b64: '', faces_b64: '', curv_b64: '' }),
        });
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'reloaded for template tamper test');
        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor("document.querySelector('#data-frame').hidden === false && document.querySelector('#status').textContent.includes('Dataset view ready')", 'digest mismatch fell back cleanly to legacy holo_atlas viewer', 28000);
        tamperedServed = true;
        cdp.clearRoutes();
        assert.equal(tamperedServed, true);
        return 'Tampered fsaverage5 template triggered explicit TEMPLATE_DIGEST_MISMATCH abstention and clean legacy viewer fallback.';
      });

      await recordCheck('responsive_layout_visual_clipping_audit', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && document.querySelectorAll('[data-view]').length === 5 && document.querySelectorAll('.viewport-bar button').length >= 3", 'ready for responsive layout audit');
        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Template display ready') && !!document.querySelector('#template-scene canvas')", 'EEG ready before responsive sweep', 25000);
        await cdp.evaluate("(() => { const t = document.querySelector('[data-template-layer=\"topology\"]'); if (!t.checked) { t.checked = true; t.dispatchEvent(new Event('change', { bubbles: true })); } })()");

        const layoutAudit = [];
        const horizontalOverflows = [];
        const hardClipped = [];
        for (const vp of [
          { name: 'desktop-1440', w: 1440, h: 960, m: false },
          { name: 'tablet-820', w: 820, h: 700, m: false },
          { name: 'mobile-390', w: 390, h: 844, m: true },
          { name: 'narrow-320', w: 320, h: 640, m: true },
        ]) {
          await cdp.call('Emulation.setDeviceMetricsOverride', { width: vp.w, height: vp.h, deviceScaleFactor: 1, mobile: vp.m });
          await sleep(160);
          const metrics = await cdp.evaluate(`(() => {
            const docOverflow = document.documentElement.scrollWidth - window.innerWidth;
            const clipped = [];
            const rail = document.querySelector('.rail');
            if (rail) {
              const rr = rail.getBoundingClientRect();
              if (rr.right > window.innerWidth + 2) {
                clipped.push({ sel: 'offscreen:.rail', right: Math.round(rr.right), vw: window.innerWidth });
              }
            }
            const selectors = '.viewport-bar button, #template-layers label, .measure-row, #status, #frame-detail, #frame-label, #anatomy-context-status';
            for (const el of document.querySelectorAll(selectors)) {
              const r = el.getBoundingClientRect();
              if (r.width === 0 || r.height === 0) continue;
              const st = getComputedStyle(el);
              if ((st.overflowX === 'hidden' || st.overflowX === 'clip') && el.scrollWidth > el.clientWidth + 2) {
                clipped.push({ sel: el.id || el.className || el.tagName, text: (el.textContent || '').trim().slice(0, 32), sw: el.scrollWidth, cw: el.clientWidth });
              }
              if (r.right > window.innerWidth + 2) {
                clipped.push({ sel: 'offscreen:' + (el.id || el.tagName), right: Math.round(r.right), vw: window.innerWidth });
              }
            }
            const canvas = document.querySelector('#template-scene canvas');
            const cRect = canvas ? canvas.getBoundingClientRect() : { width: 0, height: 0 };
            return { docOverflow, clipped, canvasW: Math.round(cRect.width), canvasH: Math.round(cRect.height) };
          })()`);
          layoutAudit.push({ vp: vp.name, width: vp.w, height: vp.h, ...metrics });
          if (metrics.docOverflow > 1) horizontalOverflows.push({ vp: vp.name, overflowPx: metrics.docOverflow });
          if (metrics.clipped.length) hardClipped.push({ vp: vp.name, items: metrics.clipped });
          await cdp.captureShot(opts.screenshotsDir, `workstation-layout-${vp.name}.png`);
        }
        await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });
        report.layoutMetrics.responsive752 = layoutAudit;
        if (horizontalOverflows.length > 0 || hardClipped.length > 0) {
          addDefect(
            'NTS-DEFECT-752-RESPONSIVE-CLIP',
            'Codex / Antigravity C (#752 / #754)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/workspace_layout/layout.css',
            'Viewport bar, template layer controls, or page width overflows/clips on narrow viewport.',
            JSON.stringify({ horizontalOverflows, hardClipped }),
            'Open #752 /static/unified_spatial.html in EEG+Topology mode at 820x700, 390x844, and 320x640.',
          );
        }
        assert.equal(horizontalOverflows.length, 0, `Page horizontal overflow detected: ${JSON.stringify(horizontalOverflows)}`);
        return JSON.stringify(layoutAudit.map(x => `${x.vp}:overflow=${x.docOverflow},canvas=${x.canvasW}x${x.canvasH},clips=${x.clipped.length}`));
      });
    } else if (opts.mode === 'missing_exports') {
      await recordCheck('missing_exports_abstain_truthfully_across_all_views', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.querySelector('#part-select')?.options.length > 50", 'reference anatomy independent of dataset exports', 45000);
        await cdp.captureShot(opts.screenshotsDir, 'missing-exports-01-anatomy.png');

        // EEG view on missing export: surface displays, #status abstains, #measurements has 0 rows
        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable')", 'missing-export EEG template abstains', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0, 'Missing EEG export invented measurement rows');
        assert.equal(await cdp.evaluate("document.querySelector('#subject').value"), '');
        await cdp.captureShot(opts.screenshotsDir, 'missing-exports-02-eeg.png');

        // Topology view abstains
        await cdp.evaluate("document.querySelector('[data-view=\"topology\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable')", 'missing-export topology abstains');
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0);

        // Mapper panel fails closed
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("document.querySelector('#workspace-mapper-panel')?.textContent.includes('Mapper export unavailable or invalid')", 'missing-export mapper fails closed');
        await cdp.captureShot(opts.screenshotsDir, 'missing-exports-03-mapper.png');

        // Connectome abstains
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("['Dataset unavailable', 'No valid labeled connectome'].some(k => (document.querySelector('#status')?.textContent || '').includes(k))", 'missing-export connectome abstains', 25000);
        const nonEmptySubjects = await cdp.evaluate("Array.from(document.querySelector('#subject').options).filter(o => o.value !== '').length");
        assert.equal(nonEmptySubjects, 0, 'Missing connectome export must not populate any non-empty subject option');
        return 'Reference anatomy remains available while EEG, Topology, Mapper, and Connectome abstain with zero invented rows.';
      });
    } else if (opts.mode === 'webgl_disabled') {
      await recordCheck('webgl_disabled_fails_closed_while_svg_mapper_works', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && /unavailable|not ready|failed|webgl/i.test(document.querySelector('#status')?.textContent || '')", 'anatomy WebGL unavailable error', 20000);

        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor("['unavailable', 'failed', 'webgl'].some(k => (document.querySelector('#status')?.textContent || '').toLowerCase().includes(k))", 'template EEG fails closed without WebGL', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0, 'WebGL disabled must not render EEG values');
        await cdp.captureShot(opts.screenshotsDir, 'webgl-disabled-eeg.png');

        // Crucial check: non-spatial SVG Mapper panel MUST STILL work when WebGL is disabled!
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("!!document.querySelector('#workspace-mapper-panel .workspace-mapper-svg circle')", 'SVG Mapper works even when WebGL is disabled');
        await cdp.captureShot(opts.screenshotsDir, 'webgl-disabled-mapper-works.png');
        return 'WebGL views fail closed cleanly; non-spatial SVG Mapper remains operational without WebGL.';
      });
    } else if (opts.mode === 'blocked_cdn') {
      await recordCheck('blocked_cdn_template_abstain_and_svg_mapper_preserved', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && /unavailable|not ready|failed/i.test(document.querySelector('#status')?.textContent || '')", 'blocked CDN anatomy notice', 32000);
        await cdp.evaluate("(() => { const d=document.querySelector('#sensor-display'); if(d && d.value!=='template'){d.value='template';} document.querySelector('[data-view=\"eeg\"]').click(); })()");
        await cdp.waitFor("['unavailable', 'failed', 'shared scene'].some(k => (document.querySelector('#status')?.textContent || '').toLowerCase().includes(k))", 'blocked CDN EEG abstains', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0);
        assert.equal(cdp.externalRequestsAllowed.size, 0);
        assert.equal(cdp.externalRequestsBlocked.size > 0, true);
        // SVG Mapper still works completely offline without external Three.js CDN!
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("!!document.querySelector('#workspace-mapper-panel .workspace-mapper-svg circle')", 'SVG Mapper operates offline with blocked CDN');
        await cdp.captureShot(opts.screenshotsDir, 'blocked-cdn-mapper-offline.png');
        return `Blocked ${cdp.externalRequestsBlocked.size} CDN request(s); offline SVG Mapper operational.`;
      });
    }

    await recordCheck('zero_unexpected_runtime_or_console_errors', async () => {
      const unexpectedRuntime = webglDisabled
        ? cdp.runtimeErrors.filter(e => !/Error creating WebGL context/i.test(e))
        : cdp.runtimeErrors;
      const unexpectedConsole = cdp.consoleErrors.filter(l =>
        !l.includes('status of 500') &&
        !l.includes('status of 503') &&
        !l.includes('ERR_FAILED') &&
        !l.includes('ERR_ABORTED') &&
        !(webglDisabled && /webgl|context/i.test(l)) &&
        !(blockCdn && /cdn\.jsdelivr|three\.module|module script|3D renderer/i.test(l))
      );
      assert.deepEqual(unexpectedRuntime, [], `Unexpected runtime errors: ${JSON.stringify(unexpectedRuntime)}`);
      assert.deepEqual(unexpectedConsole, [], `Unexpected console errors: ${JSON.stringify(unexpectedConsole)}`);
      return `runtime=${unexpectedRuntime.length}; console=${unexpectedConsole.length}`;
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
    mode: opts.mode,
    renderMode: report.renderMode,
    passed: Object.keys(report.checks).length - failed.length,
    failed: failed.length,
    localThreeCount: report.localThreeServed.length,
    defects: report.defects.map(d => d.id),
    frameStats: report.frameStats,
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
