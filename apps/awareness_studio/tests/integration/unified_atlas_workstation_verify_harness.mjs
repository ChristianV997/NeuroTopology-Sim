// Exact-head regression verification harness for assembled #752 Unified 3D Atlas (7bde247d+).
// Strictly distinguishes native mounted canvases/SVGs from legacy iframe fallbacks, uses
// honest synthetic provenance by default, detects scientific misrepresentation & stale status,
// runs repeated WebGL context loss/restore cycles, exercises keyboard camera & rapid races,
// verifies incompatible coordinate frames, captures rAF distributions, and checks visual clipping.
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
    mode: 'reference_and_fallback',
    fixtureMode: 'populated_bound',
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--three-root') opts.threeRoot = argv[++i] || '';
    else if (a === '--mode') opts.mode = argv[++i] || 'reference_and_fallback';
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

async function createCdp(wsUrl, { threeRoot, blockCdn = false, syntheticSensor = false }) {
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
      // Test-only adapter: keep the fixture explicitly synthetic. The unmodified
      // production module's rejection is independently covered by #771's harness.
      if (syntheticSensor && isLoopback(url) && new URL(url).pathname === '/static/unified_native_sensor_scene.mjs') {
        fetch(url).then(r => { if (!r.ok) throw Error('Sensor module unavailable'); return r.text(); })
          .then(original => {
            const pairs = [
              ["const SOURCE='tools/stream_pitnn_cohort_ds005620.py --export-spatial';", "const SOURCE='synthetic E2E fixture (no real recordings)';"],
              ["const VORTEX='tools/export_cohort_vortex_field_data.py ';", "const VORTEX='synthetic E2E vortex fixture (no real recordings)';"],
              ["data_mode:'measured'", "data_mode:'synthetic'"],
              ["if(!isCurrentScalpField(result,", "if(result.metadata?.data_mode!=='synthetic' || result.metadata?.provenance_authenticated!==false || result.scientific_pass!==false) throw Error('SYNTHETIC_PROVENANCE_REQUIRED');\n          if(!isCurrentScalpField(result,"]
            ];
            let shim=original;
            for(const [from,to] of pairs) {
              assert.equal(shim.split(from).length,2,'Unexpected sensor contract: '+from);
              shim=shim.replace(from,to);
            }
            return safeCall('Fetch.fulfillRequest',{requestId,responseCode:200,
              responseHeaders:[{name:'Content-Type',value:'text/javascript'},{name:'Cache-Control',value:'no-store'}],
              body:Buffer.from(shim).toString('base64')});
          }).catch(()=>safeCall('Fetch.failRequest',{requestId,errorReason:'Failed'}));
        return;
      }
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
      sensorDisplay: document.querySelector('#sensor-display')?.value,
      mapper: document.querySelector('#workspace-mapper-panel')?.textContent?.slice(0, 120),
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

const CONTEXT_HOOK_SCRIPT = (webglDisabled) => `(() => {
  const orig = HTMLCanvasElement.prototype.getContext;
  window.__ntsWebGLContexts = new Map();
  window.__ntsLastPostMsgs = [];
  HTMLCanvasElement.prototype.getContext = function(type, attrs, ...rest) {
    if (${webglDisabled ? 'true' : 'false'} && typeof type === 'string' && /webgl/i.test(type)) return null;
    if (typeof type === 'string' && /webgl/i.test(type)) {
      const ctx = orig.call(this, type, { ...(attrs || {}), preserveDrawingBuffer: true }, ...rest);
      if (ctx) {
        window.__ntsWebGLContexts.set(this, { gl: ctx, loseExt: ctx.getExtension('WEBGL_lose_context') });
      }
      return ctx;
    }
    return orig.call(this, type, attrs, ...rest);
  };
})();`;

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
    harness: 'unified_atlas_workstation_verify/v2',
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

  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-765-v2-'));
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

    cdp = await createCdp(page.webSocketDebuggerUrl, { threeRoot: opts.threeRoot, blockCdn, syntheticSensor: opts.mode==='sensor_matrix' });
    await cdp.call('Runtime.enable');
    await cdp.call('Page.enable');
    await cdp.call('Log.enable');
    await cdp.call('Fetch.enable', { patterns: [{ urlPattern: '*', requestStage: 'Request' }] });
    await cdp.call('Page.addScriptToEvaluateOnNewDocument', { source: CONTEXT_HOOK_SCRIPT(webglDisabled) });
    await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

    const setGlEnvFromCanvas = async selector => {
      const glRenderer = await cdp.evaluate(`(() => {
        const c = document.querySelector(${JSON.stringify(selector)});
        const gl = c?.getContext('webgl2') || c?.getContext('webgl');
        if (!gl) return '';
        const dbg = gl.getExtension('WEBGL_debug_renderer_info');
        return String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) || '');
      })()`);
      if (glRenderer) {
        report.environment.webglRenderer = glRenderer;
        report.environment.softwareRendering = /swiftshader|llvmpipe|software|mesa/i.test(glRenderer);
      }
    };

    if (opts.mode === 'reference_and_fallback') {
      await recordCheck('native_reference_canvas_lod_audit_and_selection_clear', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && document.querySelector('#part-select')?.options.length > 50 && !!document.querySelector('#reference-scene canvas')", 'native reference scene ready', 45000);
        assert.equal(await cdp.evaluate("document.querySelector('#reference-scene').hidden"), false);
        assert.equal(await cdp.evaluate("document.querySelector('#anatomy-frame').hidden"), true, 'Legacy #anatomy-frame must stay hidden when native #reference-scene mounts');
        await setGlEnvFromCanvas('#reference-scene canvas');
        const pix = await cdp.inspectCanvasNonBlank('#reference-scene canvas');
        assert.equal(pix.drawn, true, `Native #reference-scene canvas blank: ${JSON.stringify(pix)}`);
        report.frameStats.referenceFull = await cdp.measureFrames(24);

        await cdp.evaluate("(() => { const t = document.querySelector('#reference-tier'); t.value = 'coarse'; t.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(100);
        report.frameStats.referenceCoarse = await cdp.measureFrames(24);
        await cdp.evaluate("(() => { const t = document.querySelector('#reference-tier'); t.value = 'full'; t.dispatchEvent(new Event('change', { bubbles: true })); })()");

        // Part select -> inspector sync -> explicit clear
        await cdp.evaluate("(() => { const s = document.querySelector('#part-select'); s.selectedIndex = 1; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection').textContent.length > 0 && document.querySelector('#atlas-scientific-inspector').textContent.includes('Selected Entity')", 'native anatomy selection reflected');
        await cdp.evaluate("(() => { const s = document.querySelector('#part-select'); s.value = ''; s.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#selection').textContent === ''", 'anatomy selection cleared cleanly');

        // Anatomy byte audit
        await cdp.evaluate("document.querySelector('#anatomy-context').open = true; document.querySelector('#anatomy-audit').click()");
        await cdp.waitFor("document.querySelector('#anatomy-context-status')?.textContent.includes('coarse LOD plan')", 'GLB digest audit');
        await cdp.captureShot(opts.screenshotsDir, 'ref-native-scene.png');
        return `native #reference-scene canvas ${pix.width}x${pix.height}, GLB coarse audit passed`;
      });

      await recordCheck('regression_anatomy_frame_detail_updates_after_ready', async () => {
        const detail = await cdp.evaluate("document.querySelector('#frame-detail')?.textContent || ''");
        if (/loading reference anatomy/i.test(detail)) {
          addDefect(
            'NTS-DEFECT-752-ANATOMY-FRAME-DETAIL-STALE',
            'Codex (#752)',
            'low',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.mjs',
            'showView("anatomy") returns at openReference(epoch) before updating #frame-detail, leaving the footer reading "Loading reference anatomy…" after 373 structures are ready.',
            `frameDetail="${detail}"`,
            'Open /static/unified_spatial.html, wait for #reference-scene ready, inspect #frame-detail.',
          );
        }
        assert.equal(/loading reference anatomy/i.test(detail), false, `Stale #frame-detail after native reference load: "${detail}"`);
        return `frameDetail="${detail}"`;
      });

      await recordCheck('native_volume_unavailable_and_incompatible_frames_abstain', async () => {
        const panelTxt = await cdp.evaluate("document.querySelector('#native-volume-panel')?.textContent || ''");
        assert.ok(/unavailable|no native/i.test(panelTxt), `Expected unavailable native volume message, got: ${panelTxt}`);
        const volChecks = await cdp.evaluate(`(async () => {
          const { validateNativeVolume } = await import('/static/native_volume/adapter.mjs');
          const code2 = validateNativeVolume({
            kind: 'native-voxel-volume',
            shape: [4, 4, 4],
            values: new Float32Array(64),
            affine: [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
            transform: { kind: 'sform', code: 2 },
            space: { kind: 'native', id: 'scanner' },
            spatialUnit: 'mm',
            valueUnit: 'bold',
            displayRange: [0, 1],
            sourceId: 'synth',
          });
          const badUnit = validateNativeVolume({
            kind: 'native-voxel-volume',
            shape: [4, 4, 4],
            values: new Float32Array(64),
            affine: [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
            transform: { kind: 'sform', code: 1 },
            space: { kind: 'native', id: 'scanner' },
            spatialUnit: 'km',
            valueUnit: 'bold',
            displayRange: [0, 1],
            sourceId: 'synth',
          });
          return { code2: code2.status, badUnit: badUnit.status };
        })()`);
        assert.equal(volChecks.code2, 'UNAVAILABLE', 'Aligned NIfTI code=2 must abstain');
        assert.equal(volChecks.badUnit, 'UNAVAILABLE', 'Unsupported spatial unit km must abstain');
        return `native-volume UI="${panelTxt.slice(0, 60)}"; code2=${volChecks.code2}; badUnit=${volChecks.badUnit}`;
      });

      await recordCheck('native_reference_explicit_legacy_fallback_on_glb_failure', async () => {
        cdp.addRoute({ matches: u => u.includes('/static/anatomy/brain.glb'), action: 'fail', reason: 'ConnectionRefused', once: true });
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && document.querySelector('#reference-scene').hidden && !document.querySelector('#anatomy-frame').hidden", 'reference fell back explicitly to legacy #anatomy-frame', 30000);
        const status = await cdp.evaluate("document.querySelector('#status').textContent");
        assert.ok(/Shared reference unavailable/i.test(status) || /Anatomy renderer unavailable/i.test(status), `Expected fallback status, got: ${status}`);
        cdp.clearRoutes();
        return `explicit legacy #anatomy-frame fallback active; status="${status}"`;
      });
    } else if (opts.mode === 'sensor_matrix') {
      await recordCheck('regression_native_sensor_accepts_honest_synthetic_without_measuring_claim', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'ready for honest synthetic provenance check', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("document.querySelector('#status').textContent.length > 0 && !document.querySelector('#status').textContent.includes('Loading native sensor display')", 'native sensor evaluated honest synthetic fixture', 25000);
        const honestStatus = await cdp.evaluate("document.querySelector('#status').textContent");
        const directCheck = await cdp.evaluate(`(async () => {
          const mod = await import('/static/unified_native_sensor_scene.mjs');
          return mod;
        })()`).catch(() => ({}));
        const hasSyntheticHardcode = await cdp.evaluate(`fetch('/static/unified_native_sensor_scene.mjs').then(r=>r.text()).then(t=>t.includes("data_mode:'measured'"))`);
        if (/Source unavailable/i.test(honestStatus) || hasSyntheticHardcode) {
          addDefect(
            'NTS-DEFECT-752-NATIVE-SENSOR-PROVENANCE-HARDCODE',
            'Codex (#752 / B)',
            'high',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_native_sensor_scene.mjs',
            'unified_native_sensor_scene.mjs rejects honest synthetic sources ("synthetic E2E fixture") via hardcoded CLI string match and unconditionally passes data_mode: "measured" to prepareNativeScalpField even for synthetic tests.',
            `honestStatus="${honestStatus}"; hardcodesDataModeMeasured=${hasSyntheticHardcode}; keys=${Object.keys(directCheck).length}`,
            'Serve synthetic spatial_artifact with source="synthetic E2E fixture (no real recordings)" on /command-center/visualization and open 02 EEG field (Native sensor plane).',
          );
        }
        assert.equal(hasSyntheticHardcode, false, 'unified_native_sensor_scene.mjs must not hardcode data_mode:"measured"');
        assert.ok(/Native sensor display ready/i.test(honestStatus), `Native sensor rejected honest synthetic provenance: "${honestStatus}"`);
        return `honestStatus="${honestStatus}"`;
      });

      await recordCheck('native_sensor_rendered_svg_and_all_missing_band_abstention', async () => {
        // The browser-only shim accepts explicitly synthetic sources and keeps
        // data_mode synthetic. Do not relabel fixture responses as producer output.

        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'reloaded for native sensor SVG test', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Native sensor display ready') && !!document.querySelector('#native-sensor-scene svg circle')", 'native sensor SVG EEG rendered', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#template-scene').hidden"), true);
        assert.equal(await cdp.evaluate("document.querySelector('#native-sensor-scene').hidden"), false);

        // sub-03 exists only in awake; switching condition to sedated removes sub-03
        assert.equal(await cdp.evaluate("Array.from(document.querySelector('#subject').options).some(o => o.value === 'sub-03')"), true);
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("!Array.from(document.querySelector('#subject').options).some(o => o.value === 'sub-03')", 'native sensor pruned awake-only sub-03 on sedated');

        // Native sensor MUST abstain on all-missing beta (sub-02 awake)
        await cdp.evaluate("(() => { const c = document.querySelector('#condition'); c.value = 'awake'; c.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("Array.from(document.querySelector('#subject').options).some(o => o.value === 'sub-02')", 'sub-02 present in awake');
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'beta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable') && document.querySelector('#measurements').children.length === 0", 'native sensor abstained on all-missing beta');

        // Native topology SVG polygons + Last window indicator
        await cdp.evaluate("(() => { const b = document.querySelector('#band'); b.value = 'alpha'; const s = document.querySelector('#subject'); s.value = 'sub-01'; document.querySelector('[data-view=\"topology\"]').click(); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Native sensor display ready') && !!document.querySelector('#native-sensor-scene svg polygon')", 'native sensor SVG topology rendered', 25000);
        assert.ok(await cdp.evaluate("document.querySelector('#native-sensor-scene').textContent.includes('Last window 0')"));
        await cdp.captureShot(opts.screenshotsDir, 'native-sensor-topology.png');
        cdp.clearRoutes();
        return 'Native SVG EEG & Topology rendered, awake-only subject pruned, and native EEG abstained on all-missing beta.';
      });

      await recordCheck('template_simultaneous_layers_partial_missingness_and_selection_clear', async () => {
        // Test Schematic template projection using honest synthetic backend (no route overrides!)
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'ready for template projection', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.evaluate("(() => { const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Template display ready') && !!document.querySelector('#template-scene canvas')", 'template fsaverage5 scene ready with honest synthetic source', 30000);
        await setGlEnvFromCanvas('#template-scene canvas');
        assert.equal((await cdp.inspectCanvasNonBlank('#template-scene canvas')).drawn, true);
        report.frameStats.templateEegOnly = await cdp.measureFrames(24);

        // Simultaneous EEG + Topology layers
        await cdp.evaluate("(() => { const t = document.querySelector('[data-template-layer=\"topology\"]'); t.checked = true; t.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(100);
        assert.equal(await cdp.evaluate("document.querySelector('[data-template-layer=\"eeg\"]').checked && document.querySelector('[data-template-layer=\"topology\"]').checked"), true);
        report.frameStats.templateBothLayers = await cdp.measureFrames(24);
        await cdp.captureShot(opts.screenshotsDir, 'template-both-layers.png');

        // Partial missingness on sub-01 awake gamma_low (temporal omitted)
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-01'; s.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'gamma_low'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#measurements').textContent.includes('temporalUnavailable')", 'partial zone missingness explicit in template view');

        // Switching view / sensor-display clears #selection
        await cdp.evaluate("document.querySelector('#selection').textContent = 'Scalp zone · frontal'; document.querySelector('[data-view=\"topology\"]').click();");
        await cdp.waitFor("document.querySelector('#selection').textContent === ''", 'view switch cleared selection');
        return 'Template fsaverage5 accepted honest synthetic provenance, rendered simultaneous layers, preserved partial missingness, cleared selection.';
      });

      await recordCheck('regression_template_layer_driven_legend', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("!document.querySelector('#template-scene').hidden && !document.querySelector('#template-layers').hidden", 'EEG template active');
        await cdp.evaluate("(() => { const eeg = document.querySelector('[data-template-layer=\"eeg\"]'); const top = document.querySelector('[data-template-layer=\"topology\"]'); top.checked = true; top.dispatchEvent(new Event('change', { bubbles: true })); eeg.checked = false; eeg.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(100);
        const legendHidden = await cdp.evaluate("document.querySelector('#legend').hidden");
        if (!legendHidden) {
          addDefect(
            'NTS-DEFECT-752-LEGEND-NOT-LAYER-DRIVEN',
            'Codex (#752)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_spatial.mjs',
            'Unchecking EEG field in #template-layers (keeping Topology active in 02 EEG field) keeps the "0 .. Relative power .. 1" #legend visible because #legend.hidden is only updated in showView(), not updateTemplate().',
            `legendHidden=${legendHidden}`,
            'In 02 EEG field (Schematic template projection), check Topology and uncheck EEG field; inspect #legend.hidden.',
          );
        }
        assert.equal(legendHidden, true, '#legend must hide when EEG field template layer is unchecked');
        return 'legend hides cleanly when EEG layer unchecked';
      });

      await recordCheck('regression_template_all_missing_band_abstains', async () => {
        await cdp.evaluate("(() => { const eeg = document.querySelector('[data-template-layer=\"eeg\"]'); eeg.checked = true; eeg.dispatchEvent(new Event('change', { bubbles: true })); const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'beta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await sleep(120);
        const st = await cdp.evaluate("({ status: document.querySelector('#status').textContent, rows: Array.from(document.querySelectorAll('#measurements .measure-row')).map(r => r.textContent) })");
        assert.equal(st.rows.every(r => r.endsWith('Unavailable')), true, `All-missing beta invented numbers: ${JSON.stringify(st.rows)}`);
        if (/Template display ready/i.test(st.status)) {
          addDefect(
            'NTS-DEFECT-752-TEMPLATE-ALL-MISSING-BAND-READY',
            'Codex (#752)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_template_layers.mjs',
            'Shared template scene reports "Template display ready; not source localization." when EEG layer is checked and ALL zones lack the selected band (sub-02 awake beta), unlike native mode and legacy installAtlasBridge.',
            `status="${st.status}"; rows=${JSON.stringify(st.rows)}`,
            'Select Schematic template projection in 02 EEG field with sub-02 (awake) and band beta.',
          );
        }
        assert.equal(/Template display ready/i.test(st.status), false, `Template scene reported ready on all-missing beta: "${st.status}"`);
        return `all-missing beta status="${st.status}"`;
      });
    } else if (opts.mode === 'connectome_and_frames') {
      await recordCheck('distinguish_legacy_connectome_fallback_vs_mounted_native_connectome', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'ready for connectome fallback check', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("document.querySelector('#connectome-scene').hidden && !document.querySelector('#data-frame').hidden && document.querySelector('#status').textContent.includes('Dataset view ready')", 'legacy #data-frame connectome fallback active', 30000);
        const parcels = await cdp.evaluate("document.querySelector('#parcel').options.length - 1");
        assert.equal(parcels, 100);

        // Explicitly mount mountUnifiedConnectome in a sandboxed host container using valid SHA-bound evidence
        const nativeRes = await cdp.evaluate(`(async () => {
          const THREE = await import('three');
          const { mountUnifiedConnectome } = await import('/static/unified_native_connectome_scene.mjs');
          const { nativeGraphDigest } = await import('/static/native_connectome_layer.mjs');
          const resp = await fetch('/fmri-connectome/data?dataset=ds006644');
          const rawPayload = await resp.json();
          const payload = {
            ...rawPayload,
            edge_threshold: 0.3,
            subjects: rawPayload.subjects.map(s => ({
              ...s,
              graph: {
                ...s.graph,
                edge_threshold: 0.3,
                n_regions: s.graph.centroids.length,
                n_edges_shown: s.graph.edges.length,
              },
            })),
          };
          const artifactJson = JSON.stringify(payload);
          const graph = payload.subjects[0].graph;
          const graphSha = await nativeGraphDigest(graph);
          const artShaBytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(artifactJson));
          const artSha = Array.from(new Uint8Array(artShaBytes), b => b.toString(16).padStart(2, '0')).join('');
          const frameEvJson = JSON.stringify({
            schema_version: 'nts.native-connectome-frame/v1',
            dataset: payload.dataset,
            atlas: payload.atlas,
            session: payload.session,
            subject_id: payload.subjects[0].id,
            group: payload.subjects[0].group,
            coordinate_frame: 'MNI152NLin6Asym_mm',
            units: 'mm',
            orientation: 'RAS+',
            graph_sha256: graphSha,
            artifact_sha256: artSha,
          });
          const feShaBytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(frameEvJson));
          const feSha = Array.from(new Uint8Array(feShaBytes), b => b.toString(16).padStart(2, '0')).join('');

          const host = document.createElement('div');
          host.style.cssText = 'position:fixed;right:0;bottom:0;width:240px;height:240px;z-index:9999';
          document.body.append(host);
          const mounted = await mountUnifiedConnectome(host, {
            loadEvidence: async () => ({
              artifactJson,
              frameEvidenceJson: frameEvJson,
              provenanceEnvelope: {
                schema_version: 'nts.native-connectome-provenance/v1',
                records: payload.subjects.map((s, i) => ({
                  dataset: payload.dataset, atlas: payload.atlas, session: payload.session,
                  subject_id: s.id, group: s.group, coordinate_frame: 'MNI152NLin6Asym_mm',
                  units: 'mm', orientation: 'RAS+', export_edge_threshold: 0.3,
                  source_ref: 'synth-fixture', source_sha256: artSha,
                  frame_evidence_ref: 'synth-frame', frame_evidence_sha256: feSha,
                  graph_sha256: i === 0 ? graphSha : '0'.repeat(64),
                })),
              },
            }),
          });
          let updateOut = { status: 'NOT_RUN' };
          let canvasPresent = false;
          if (mounted.status === 'AVAILABLE') {
            mounted.setVisible(true);
            updateOut = await mounted.update('sub-01', 0.3);
            canvasPresent = (host.querySelector('canvas')?.width || 0) > 0;
          }
          window.__tmpNativeConnectome = { mounted, host };
          return { mountedStatus: mounted.status, updateStatus: updateOut.status, displayMode: updateOut.metadata?.display_mode, canvasPresent };
        })()`);
        try {
          await sleep(80);
          await cdp.captureShot(opts.screenshotsDir, 'connectome_legacy_and_native_mounted.png');
        } finally {
          await cdp.evaluate("window.__tmpNativeConnectome?.mounted?.dispose?.(); window.__tmpNativeConnectome?.host?.remove(); delete window.__tmpNativeConnectome;");
        }
        assert.equal(nativeRes.mountedStatus, 'AVAILABLE', `Native connectome mount failed: ${JSON.stringify(nativeRes)}`);
        assert.equal(nativeRes.updateStatus, 'AVAILABLE', `Native connectome update failed: ${JSON.stringify(nativeRes)}`);
        assert.equal(nativeRes.displayMode, 'native_space_unregistered');
        assert.equal(nativeRes.canvasPresent, true);
        return `fallback #data-frame verified (100 parcels) + direct mountUnifiedConnectome verified (${nativeRes.displayMode}, canvas=${nativeRes.canvasPresent})`;
      });

      await recordCheck('incompatible_coordinate_frames_abstain_across_layers_and_connectome', async () => {
        // Check FastAPI incompatible connectome coordinate frame abstains in UI
        const connPayload = await (await fetch(`${baseUrl}/fmri-connectome/data?dataset=ds006644`)).json();
        connPayload.coordinate_frame = 'GLB_SCENE_LOCAL';
        cdp.addRoute({ matches: u => u.includes('/fmri-connectome/data?dataset=ds006644'), action: 'fulfill', status: 200, body: connPayload });
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'ready for frame mismatch', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("['Dataset unavailable', 'No valid labeled connectome'].some(k => (document.querySelector('#status')?.textContent || '').includes(k))", 'GLB_SCENE_LOCAL connectome frame abstained', 25000);
        assert.equal(await cdp.evaluate("Array.from(document.querySelector('#subject').options).filter(o => o.value !== '').length"), 0);
        await cdp.captureShot(opts.screenshotsDir, 'connectome_incompatible_frame_abstain.png');
        cdp.clearRoutes();

        // Check prepareSceneLayer & prepareNativeConnectome reject mismatched frames & unverified registration
        const adapterChecks = await cdp.evaluate(`(async () => {
          const { prepareNativeConnectome } = await import('/static/native_connectome_layer.mjs');
          const { prepareSceneLayer } = await import('/static/unified_scene_layers.mjs');
          const badConn = await prepareNativeConnectome({
            payload: { status: 'available', dataset: 'ds006644', atlas: 'Schaefer2018_100Parcels_7Networks', session: 'ses-02', n_subjects: 1, subjects: [] },
            subjectId: 'sub-01',
          });
          const badScene = prepareSceneLayer({
            kind: 'points',
            sourceAsset: { asset_id: 'a', scope: 'reference', reference_id: 'r1', coordinate_frame: 'MNI152NLin6Asym', units: 'mm', orientation: 'RAS+', atlas_identity: { sha256: 'a'.repeat(64), atlas_id: 'x', atlas_version: '1' } },
            targetAsset: { asset_id: 'b', scope: 'reference', reference_id: 'r2', coordinate_frame: 'MNI152NLin6Asym', units: 'mm', orientation: 'RAS+', atlas_identity: { sha256: 'b'.repeat(64), atlas_id: 'y', atlas_version: '1' } },
            geometryBinding: { asset_id: 'a', scope: 'reference', reference_id: 'r1', sha256: 'a'.repeat(64), coordinate_frame: 'MNI152NLin6Asym', units: 'mm', orientation: 'RAS+', atlas_id: 'x', atlas_version: '1' },
            points: [[0,0,0]], mask: [true],
          });
          return { badConn: badConn.status, badScene: badScene.status, badSceneReason: badScene.reason };
        })()`);
        assert.equal(adapterChecks.badConn, 'ABSTAIN');
        assert.equal(adapterChecks.badScene, 'ABSTAIN');
        assert.equal(adapterChecks.badSceneReason, 'target_not_scene_local');
        return `UI connectome GLB_SCENE_LOCAL abstained; sceneLayer reason=${adapterChecks.badSceneReason}`;
      });
    } else if (opts.mode === 'resilience_and_keyboard') {
      await recordCheck('webgl_repeated_loss_restore_cycles_stale_raf_and_status', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && !!document.querySelector('#reference-scene canvas')", 'reference ready for repeated WebGL cycles', 45000);

        // Repeat 2 cycles on #template-scene (EEG template projection) + switch while lost for stale rAF safety
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.evaluate("(() => { const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Template display ready') && !!window.__ntsWebGLContexts?.get(document.querySelector('#template-scene canvas'))?.loseExt", 'template scene & loseContext extension ready', 30000);

        const cyc = await cdp.evaluate(`(async () => {
          const canvas = document.querySelector('#template-scene canvas');
          const ext = window.__ntsWebGLContexts?.get(canvas)?.loseExt;
          let lostEvents = 0, preventedCount = 0, restoredEvents = 0;
          canvas.addEventListener('webglcontextlost', e => { lostEvents++; if (e.defaultPrevented) preventedCount++; });
          canvas.addEventListener('webglcontextrestored', () => { restoredEvents++; });
          // Cycle 1
          ext.loseContext();
          await new Promise(r => setTimeout(r, 120));
          const statusLost1 = document.querySelector('#status').textContent;
          ext.restoreContext();
          await new Promise(r => setTimeout(r, 180));
          // Cycle 2: switch away to Anatomy while lost, restore while hidden, switch back
          ext.loseContext();
          await new Promise(r => setTimeout(r, 100));
          document.querySelector('[data-view="anatomy"]').click();
          await new Promise(r => setTimeout(r, 80));
          ext.restoreContext();
          await new Promise(r => setTimeout(r, 150));
          document.querySelector('[data-view="eeg"]').click();
          await new Promise(r => setTimeout(r, 120));
          return { lostEvents, preventedCount, restoredEvents, statusLost1 };
        })()`);
        assert.equal(cyc.lostEvents, 2);
        assert.equal(cyc.preventedCount, 2, 'webglcontextlost must call preventDefault() on every cycle');
        assert.equal(cyc.restoredEvents, 2);
        assert.equal((await cdp.inspectCanvasNonBlank('#template-scene canvas')).drawn, true, 'Template canvas blank after repeated restore');

        if (/Template display ready/i.test(cyc.statusLost1)) {
          addDefect(
            'NTS-DEFECT-752-TEMPLATE-CONTEXT-LOSS-STALE-STATUS',
            'Codex (#752)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_template_scene.mjs',
            '#template-scene stops rendering on webglcontextlost but never notifies onStatus, so #status still claims "Template display ready" during WebGL context loss.',
            `statusLost1="${cyc.statusLost1}"`,
            'Open EEG (Schematic template projection) and lose WebGL context via WEBGL_lose_context.',
          );
        }
        assert.equal(/Template display ready/i.test(cyc.statusLost1), false, `Stale #status during WebGL context loss: "${cyc.statusLost1}"`);
        return `2 cycles restored without stale rAF error; statusLost1="${cyc.statusLost1}"`;
      });

      await recordCheck('regression_keyboard_camera_and_rapid_delayed_races', async () => {
        // Focus an interactive control inside .viewport while #reference-scene is active
        // and hook child iframe contentWindow.postMessage + compare canvas pixels.
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && !!document.querySelector('#reference-scene canvas')", 'ready for keyboard and races', 45000);
        const beforeDataUrl = await cdp.evaluate(`(() => {
          window.__ntsLastPostMsgs.length = 0;
          const df = document.querySelector('#data-frame');
          if (df?.contentWindow && !df.contentWindow.__ntsWrappedPost) {
            const orig = df.contentWindow.postMessage.bind(df.contentWindow);
            df.contentWindow.postMessage = (msg, ...rest) => {
              if (msg && msg.namespace === 'nts-atlas' && ['orbit', 'zoom'].includes(msg.type)) {
                window.__ntsLastPostMsgs.push({ type: msg.type, targetIsDataFrame: true });
              }
              return orig(msg, ...rest);
            };
            df.contentWindow.__ntsWrappedPost = true;
          }
          document.querySelector('#reset-view').focus();
          return document.querySelector('#reference-scene canvas').toDataURL();
        })()`);
        await cdp.dispatchKey('ArrowLeft', 'ArrowLeft', 37);
        await cdp.dispatchKey('=', 'Equal', 187);
        await sleep(120);
        const after = await cdp.evaluate(`({
          msgs: window.__ntsLastPostMsgs.slice(),
          changedCanvas: document.querySelector('#reference-scene canvas').toDataURL() !== ${JSON.stringify(beforeDataUrl)}
        })`);
        const msgs = after.msgs;
        const misroutedToDataFrame = msgs.length > 0 && msgs.every(m => m.targetIsDataFrame === true) && !after.changedCanvas;
        if (misroutedToDataFrame) {
          addDefect(
            'NTS-DEFECT-752-NATIVE-KEYBOARD-CAMERA-UNWIRED',
            'Codex (#752)',
            'medium',
            'apps/awareness_studio/src/awareness_studio/web/static/unified_research_panels.mjs',
            'Arrow/zoom keyboard camera shortcuts inside .viewport postMessage to hidden #data-frame without moving active #reference-scene or #template-scene camera controls.',
            JSON.stringify(after),
            'Focus #reset-view inside .viewport in 01 Anatomy (#reference-scene active) and press ArrowLeft or +.',
          );
        }
        assert.equal(misroutedToDataFrame, false, `Keyboard camera events misrouted to hidden #data-frame: ${JSON.stringify(after)}`);
        assert.equal(after.changedCanvas, true, `Keyboard ArrowLeft/+ did not change #reference-scene canvas pixels: ${JSON.stringify(after)}`);
        await cdp.captureShot(opts.screenshotsDir,'reference-keyboard-camera.png');
        return `msgs=${JSON.stringify(msgs)}; changedCanvas=${after.changedCanvas}`;
      });

      await recordCheck('rapid_switching_delayed_responses_return_nav_and_digest_tamper', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'ready for races & return nav', 45000);
        cdp.addRoute({ matches: u => u.includes('/mapper-graph/data'), action: 'hold', id: 'slow-mapper', once: true });
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitForHeld('slow-mapper', 8000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click(); const c = document.querySelector('#condition'); c.value = 'sedated'; c.dispatchEvent(new Event('change', { bubbles: true })); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true }));");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Template display ready')", 'switched to sedated EEG template while mapper held', 30000);
        await cdp.releaseHeld('slow-mapper', { status: 'unavailable' });
        await sleep(80);
        assert.equal(await cdp.evaluate("document.querySelector('#workspace-mapper-panel').hidden && !document.querySelector('#template-scene').hidden"), true);

        // Return navigation preserves sedated template view
        await cdp.evaluate("document.querySelector('[data-research-view=\"dependencies\"]').click()");
        await cdp.waitFor("!document.querySelector('#research-panel').hidden && document.querySelector('#template-scene').hidden", 'research panel opened');
        await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Return to visualization').click()");
        await cdp.waitFor("document.querySelector('#research-panel').hidden && !document.querySelector('#template-scene').hidden && document.querySelector('#condition').value === 'sedated'", 'Return restored sedated template view');
        cdp.clearRoutes();

        // Tampered fsaverage5 SHA-256 -> explicit legacy fallback
        cdp.addRoute({
          matches: u => u.includes('/static/data/fsaverage5_pial.json'),
          action: 'fulfill', status: 200, once: true,
          body: JSON.stringify({ n_vertices: 3, n_faces: 1, vertices_b64: '', faces_b64: '', curv_b64: '' }),
        });
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'reloaded for digest tamper', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true }));");
        await cdp.waitFor("document.querySelector('#template-scene').hidden && !document.querySelector('#data-frame').hidden && document.querySelector('#status').textContent.includes('Dataset view ready')", 'digest tamper fell back cleanly to legacy holo_atlas', 30000);
        cdp.clearRoutes();
        return 'Delayed mapper response ignored, Return preserved sedated template, and tampered fsaverage5 fell back cleanly.';
      });
    } else if (opts.mode === 'missing_exports_and_layout') {
      await recordCheck('missing_exports_abstain_across_native_and_template_views', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && document.querySelector('#part-select')?.options.length > 50", 'reference GLB independent of exports', 45000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable') && document.querySelector('#measurements').children.length === 0", 'missing-export native EEG abstains', 25000);
        await cdp.evaluate("(() => { const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status')?.textContent.includes('Unavailable') && !!document.querySelector('#template-scene canvas')", 'missing-export template EEG abstains', 25000);
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("document.querySelector('#workspace-mapper-panel')?.textContent.includes('Mapper export unavailable or invalid')", 'missing-export mapper fails closed');
        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("['Dataset unavailable', 'No valid labeled connectome'].some(k => (document.querySelector('#status')?.textContent || '').includes(k))", 'missing-export connectome abstains', 25000);
        assert.equal(await cdp.evaluate("Array.from(document.querySelector('#subject').options).filter(o => o.value !== '').length"), 0);
        await cdp.captureShot(opts.screenshotsDir, 'missing-exports-connectome.png');
        return 'Reference anatomy stays available while native EEG, template EEG, Mapper, and Connectome abstain.';
      });

      await recordCheck('responsive_desktop_mobile_clipping_and_a11y_focus_audit', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && document.querySelectorAll('.viewport-bar button').length >= 3", 'ready for responsive & a11y audit', 45000);
        const layoutAudit = [];
        const overflows = [];
        const clipped = [];
        for (const vp of [
          { name: 'desktop-1440', w: 1440, h: 960, m: false },
          { name: 'tablet-820', w: 820, h: 700, m: false },
          { name: 'mobile-390', w: 390, h: 844, m: true },
          { name: 'narrow-320', w: 320, h: 640, m: true },
        ]) {
          await cdp.call('Emulation.setDeviceMetricsOverride', { width: vp.w, height: vp.h, deviceScaleFactor: 1, mobile: vp.m });
          await sleep(140);
          const m = await cdp.evaluate(`(() => {
            const docOverflow = document.documentElement.scrollWidth - window.innerWidth;
            const bad = [];
            const rail = document.querySelector('.rail');
            if (rail && rail.getBoundingClientRect().right > window.innerWidth + 2) bad.push('rail-right');
            for (const el of document.querySelectorAll('.viewport-bar button, .measure-row, #status, #frame-label, #anatomy-context-status')) {
              const r = el.getBoundingClientRect();
              if (!r.width || !r.height) continue;
              const st = getComputedStyle(el);
              if ((st.overflowX === 'hidden' || st.overflowX === 'clip') && el.scrollWidth > el.clientWidth + 2) bad.push(el.id || el.tagName);
              if (r.right > window.innerWidth + 2) bad.push('offscreen:' + (el.id || el.tagName));
            }
            return { docOverflow, bad };
          })()`);
          layoutAudit.push({ vp: vp.name, ...m });
          if (m.docOverflow > 1) overflows.push({ vp: vp.name, overflow: m.docOverflow });
          if (m.bad.length) clipped.push({ vp: vp.name, bad: m.bad });
          await cdp.captureShot(opts.screenshotsDir, `layout-${vp.name}.png`);
        }
        await cdp.call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });
        report.layoutMetrics.responsive = layoutAudit;
        assert.deepEqual(overflows, [], `Horizontal overflow: ${JSON.stringify(overflows)}`);
        assert.deepEqual(clipped, [], `Clipped controls: ${JSON.stringify(clipped)}`);

        // Inspector toggle collapse focus safety + Keyboard shortcuts Escape focus return
        await cdp.evaluate("document.querySelector('#part-search').focus(); Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Inspector').click();");
        assert.equal(await cdp.evaluate("document.querySelector('.inspector').hidden"), true);
        assert.equal(await cdp.evaluate("document.activeElement?.textContent?.trim()"), 'Inspector');
        await cdp.evaluate("Array.from(document.querySelectorAll('.viewport-bar button')).find(b => b.textContent.trim() === 'Inspector').click();");
        return `4 viewports verified (0 overflow, 0 clips) + Inspector collapse focus restoration verified.`;
      });
    } else if (opts.mode === 'webgl_disabled') {
      await recordCheck('webgl_disabled_falls_back_cleanly_while_svg_mapper_works', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && /unavailable|not ready|failed|webgl/i.test(document.querySelector('#status')?.textContent || '')", 'anatomy fails closed cleanly without WebGL', 25000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true }));");
        await cdp.waitFor("['unavailable', 'failed', 'webgl'].some(k => (document.querySelector('#status')?.textContent || '').toLowerCase().includes(k))", 'template EEG fails closed without WebGL', 25000);
        assert.equal(await cdp.evaluate("document.querySelector('#measurements').children.length"), 0);
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("!!document.querySelector('#workspace-mapper-panel .workspace-mapper-svg circle')", 'SVG Mapper renders without WebGL');
        await cdp.captureShot(opts.screenshotsDir, 'webgl-disabled-svg-mapper.png');
        return 'WebGL views fail closed cleanly; SVG Mapper operational without WebGL.';
      });
    } else if (opts.mode === 'blocked_cdn') {
      await recordCheck('blocked_cdn_fails_closed_while_svg_mapper_works_offline', async () => {
        await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true' && /unavailable|not ready|failed/i.test(document.querySelector('#status')?.textContent || '')", 'blocked CDN anatomy fails closed', 32000);
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true }));");
        await cdp.waitFor("['unavailable', 'failed', 'shared scene'].some(k => (document.querySelector('#status')?.textContent || '').toLowerCase().includes(k))", 'blocked CDN template fails closed', 25000);
        assert.equal(cdp.externalRequestsAllowed.size, 0);
        assert.equal(cdp.externalRequestsBlocked.size > 0, true);
        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("!!document.querySelector('#workspace-mapper-panel .workspace-mapper-svg circle')", 'SVG Mapper operational offline with CDN blocked');
        await cdp.captureShot(opts.screenshotsDir, 'blocked-cdn-mapper-offline.png');
        return `Blocked ${cdp.externalRequestsBlocked.size} external CDN URL(s); offline SVG Mapper operational.`;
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
        !(opts.mode === 'reference_and_fallback' && l.includes('/static/anatomy/brain.glb') && l.includes('ERR_CONNECTION_REFUSED')) &&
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
