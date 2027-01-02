// Real Chromium CDP E2E verification for scene_webgl_lifecycle_adapter.mjs
// with pinned three@0.166.1 and trusted WEBGL_lose_context events.
import assert from 'node:assert/strict';
import http from 'node:http';
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const STATIC_DIR = path.resolve(__dirname, '../../src/awareness_studio/web/static');

function parseArgs(argv) {
  const opts = {
    browserBin: process.env.NTS_E2E_BROWSER_BIN || process.env.CHROME_BIN || '',
    threeRoot: process.env.NTS_E2E_THREE_ROOT || '',
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--three-root') opts.threeRoot = argv[++i] || '';
    else if (a === '--report-out') opts.reportOut = argv[++i] || '';
    else if (a === '--screenshots-dir') opts.screenshotsDir = argv[++i] || '';
  }
  return opts;
}

function findBrowserBin(explicit) {
  if (explicit && existsSync(explicit)) return explicit;
  const candidates = process.platform === 'win32'
    ? [
        `${process.env.ProgramFiles}\\Google\\Chrome\\Application\\chrome.exe`,
        `${process.env['ProgramFiles(x86)']}\\Google\\Chrome\\Application\\chrome.exe`,
        `${process.env.LOCALAPPDATA}\\Google\\Chrome\\Application\\chrome.exe`,
        `${process.env.ProgramFiles}\\Microsoft\\Edge\\Application\\msedge.exe`,
        `${process.env['ProgramFiles(x86)']}\\Microsoft\\Edge\\Application\\msedge.exe`,
      ]
    : ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
  for (const c of candidates) {
    if (c && existsSync(c)) return c;
  }
  return '';
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

function mimeFor(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  if (ext === '.js' || ext === '.mjs') return 'text/javascript; charset=utf-8';
  if (ext === '.html') return 'text/html; charset=utf-8';
  if (ext === '.wasm') return 'application/wasm';
  return 'application/octet-stream';
}

function buildHtml(hasThree) {
  const importMap = hasThree
    ? `<script type="importmap">{"imports":{"three":"/vendor/three/build/three.module.js"}}</script>`
    : '';
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Scene WebGL Lifecycle Adapter Verification</title>
${importMap}
<style>
  body { margin: 0; background: #0b1623; color: #e2e8f0; font-family: system-ui, sans-serif; padding: 14px; }
  #status { padding: 8px 12px; background: #162436; border-radius: 6px; margin-bottom: 10px; font-weight: 600; }
  #frame-detail { font-size: 13px; color: #94a3b8; margin-bottom: 10px; }
  #template-host { width: 400px; height: 260px; border: 1px solid #334155; }
  canvas { width: 100%; height: 100%; display: block; }
</style>
</head>
<body>
  <div id="status">Loading…</div>
  <div id="frame-detail">Initial</div>
  <div id="template-host"></div>
<script type="module">
import {
  SCENE_KINDS,
  WEBGL_STATES,
  createManagedSceneAdapter,
  createAtlasViewportLifecycleCoordinator,
} from '/static/scene_webgl_lifecycle_adapter.mjs';

const HAS_THREE = ${hasThree ? 'true' : 'false'};
const THREE = HAS_THREE ? await import('three') : null;
const statusEl = document.getElementById('status');
const detailEl = document.getElementById('frame-detail');
const hostEl = document.getElementById('template-host');

window.__runSceneAdapterE2E = async function () {
  const coordinator = createAtlasViewportLifecycleCoordinator({ statusElement: statusEl, detailElement: detailEl });
  const abortT = new AbortController();
  const canvas = document.createElement('canvas');
  canvas.width = 400; canvas.height = 260;
  hostEl.append(canvas);

  let renderer, gl, scene, cam, mesh;
  let templateRenders = 0;
  let asyncDelay = 0;
  const controls = { enabled: true, autoRotate: false, update() {} };

  if (HAS_THREE) {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true });
    renderer.setSize(400, 260, false);
    gl = renderer.getContext();
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1623);
    cam = new THREE.PerspectiveCamera(45, 400 / 260, 0.1, 100);
    cam.position.z = 3;
    mesh = new THREE.Mesh(
      new THREE.BoxGeometry(1.1, 1.1, 1.1),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
    );
    scene.add(mesh);
  } else {
    gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true }) || canvas.getContext('webgl', { preserveDrawingBuffer: true });
    renderer = {
      domElement: canvas,
      getContext: () => gl,
      render() {
        gl.viewport(0, 0, 400, 260);
        gl.clearColor(0.2, 0.7, 0.9, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT);
      },
      dispose() {},
    };
  }

  const ext = gl?.getExtension?.('WEBGL_lose_context');
  if (!ext) return { supported: false, reason: 'WEBGL_lose_context unavailable' };

  const templateAdapter = createManagedSceneAdapter({
    sceneKind: SCENE_KINDS.TEMPLATE,
    statusElement: statusEl,
    signal: abortT.signal,
  });

  const wrappedRender = templateAdapter.wrapRenderHook(() => {
    templateRenders += 1;
    if (HAS_THREE) {
      mesh.rotation.y += 0.03;
      renderer.render(scene, cam);
    } else {
      renderer.render();
    }
  });

  templateAdapter.attach({
    renderer,
    controls,
    onRender: wrappedRender,
    async onRestoreResources() {
      if (asyncDelay > 0) await new Promise(r => setTimeout(r, asyncDelay));
      if (HAS_THREE) {
        mesh.material?.dispose?.();
        mesh.material = new THREE.MeshBasicMaterial({ color: 0x22c55e });
      }
    },
  });

  const sensorAdapter = createManagedSceneAdapter({
    sceneKind: SCENE_KINDS.SVG_SENSOR,
    statusElement: statusEl,
  });
  sensorAdapter.attach({});

  const regT = coordinator.registerView('eeg', { sceneKind: SCENE_KINDS.TEMPLATE, adapter: templateAdapter, abortController: abortT });
  coordinator.registerView('svg-sensor', { sceneKind: SCENE_KINDS.SVG_SENSOR, adapter: sensorAdapter });
  coordinator.activateView('eeg', { detailText: 'Schematic fsaverage5 display' });
  const cbs = templateAdapter.createStaleSafeCallbacks();
  cbs.onStatus('Template display ready; synthetic.');

  const waitMs = ms => new Promise(r => setTimeout(r, ms));
  await waitMs(120);

  const countNonBg = () => {
    const px = new Uint8Array(4 * 32 * 32);
    gl.readPixels(184, 114, 32, 32, gl.RGBA, gl.UNSIGNED_BYTE, px);
    let n = 0;
    for (let i = 0; i < px.length; i += 4) if (px[i] > 25 || px[i + 1] > 45 || px[i + 2] > 75) n += 1;
    return n;
  };

  const envInfo = templateAdapter.getState().environment;
  const before = {
    statusText: statusEl.textContent,
    webglReady: statusEl.dataset.webglReady,
    webglState: statusEl.dataset.webglState,
    drawnPixels: countNonBg(),
  };

  // Loss #1: verify visible status changes immediately and stale callback cannot restore READY
  ext.loseContext();
  await waitMs(40);
  const staleAcceptedWhileLost = cbs.onStatus('Template display ready; stale.');
  const rAtLoss = templateRenders;
  // Also invoke wrapped microtask render during loss -> must not crash null.trim!
  const wrappedOkWhileLost = wrappedRender();
  await waitMs(150);
  const duringLoss = {
    statusText: statusEl.textContent,
    webglReady: statusEl.dataset.webglReady,
    webglState: statusEl.dataset.webglState,
    staleAcceptedWhileLost,
    wrappedOkWhileLost,
    framesFrozen: templateRenders === rAtLoss,
    controlsEnabled: controls.enabled,
  };

  // Non-WebGL SVG view still activates cleanly during WebGL loss!
  coordinator.activateView('svg-sensor', { detailText: '2D sensor fallback active' });
  const duringLossSvg = {
    statusText: statusEl.textContent,
    webglReady: statusEl.dataset.webglReady,
    sceneKind: statusEl.dataset.sceneKind,
    staleTemplateEmitAllowed: coordinator.canEmitForView('eeg', regT.generation),
  };

  // Switch back to template view and perform repeated loss mid-async-restore
  coordinator.activateView('eeg', { detailText: 'Restoring EEG view' });
  asyncDelay = 180;
  ext.restoreContext();
  await waitMs(40);
  const midRestoreState = templateAdapter.getState().state;
  ext.loseContext();
  await waitMs(200);
  const afterInterruptedRestore = {
    state: templateAdapter.getState().state,
    webglReady: statusEl.dataset.webglReady,
  };

  // Clean final restore
  asyncDelay = 0;
  const rBeforeRestore = templateRenders;
  ext.restoreContext();
  await waitMs(220);
  const afterRestore = {
    state: templateAdapter.getState().state,
    statusText: statusEl.textContent,
    webglReady: statusEl.dataset.webglReady,
    controlsEnabled: controls.enabled,
    loopActive: templateAdapter.getState().loop_active,
    deltaFrames220ms: templateRenders - rBeforeRestore,
    drawnPixels: countNonBg(),
  };

  // Dispose via coordinator & verify stale status callback dropped
  coordinator.disposeAll();
  const afterDispose = {
    state: templateAdapter.getState().state,
    webglReady: statusEl.dataset.webglReady,
    staleAfterDispose: cbs.onStatus('STALE_AFTER_DISPOSE'),
  };

  return {
    supported: true,
    hasThree: HAS_THREE,
    envInfo,
    before,
    duringLoss,
    duringLossSvg,
    midRestoreState,
    afterInterruptedRestore,
    afterRestore,
    afterDispose,
  };
};
</script>
</body>
</html>`;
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
    '--window-size=640,480',
  ];
  if (process.platform === 'linux' && process.env.CI === 'true') args.push('--no-sandbox');
  args.push('about:blank');
  return spawn(browserBin, args, { stdio: ['ignore', 'ignore', 'pipe'] });
}

async function waitForDevTools(browser) {
  let stderr = '';
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`DevTools timeout. ${stderr}`)), 20000);
    browser.stderr.on('data', b => {
      stderr = (stderr + b.toString('utf8')).slice(-8192);
      const m = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
      if (m) { clearTimeout(t); resolve(new URL(m[1])); }
    });
  });
}

async function connectCdp(browserWsUrl) {
  const targets = await (await fetch(`http://${browserWsUrl.host}/json/list`)).json();
  const pageTarget = targets.find(t => t.type === 'page') || targets[0];
  const ws = new WebSocket(pageTarget.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
  let seq = 0;
  const pending = new Map();
  const runtimeErrors = [];
  const consoleErrors = [];
  ws.addEventListener('message', ev => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject, method } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(`${method}: ${msg.error.message}`));
      else resolve(msg.result);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      runtimeErrors.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
    } else if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
      consoleErrors.push(msg.params.entry.text);
    }
  });
  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, { resolve, reject, method });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const r = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  await call('Page.enable');
  await call('Runtime.enable');
  await call('Log.enable');
  return { call, evaluate, runtimeErrors, consoleErrors, close: () => ws.close() };
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  const browserBin = findBrowserBin(opts.browserBin);
  if (!browserBin) {
    console.log(JSON.stringify({ supported: false, reason: 'NO_CHROMIUM_BINARY_FOUND' }));
    return;
  }
  const threeRoot = opts.threeRoot && existsSync(path.join(opts.threeRoot, 'build/three.module.js'))
    ? path.resolve(opts.threeRoot) : '';
  const html = buildHtml(Boolean(threeRoot));

  const server = http.createServer(async (req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1');
    if (u.pathname === '/favicon.ico') { res.writeHead(204).end(); return; }
    if (u.pathname === '/harness.html') { res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); return res.end(html); }
    if (['/static/webgl_lifecycle_manager.mjs', '/static/scene_webgl_lifecycle_adapter.mjs'].includes(u.pathname)) {
      const f = path.join(STATIC_DIR, u.pathname.replace('/static/', ''));
      res.writeHead(200, { 'Content-Type': 'text/javascript; charset=utf-8' });
      return res.end(await readFile(f));
    }
    if (threeRoot && u.pathname.startsWith('/vendor/three/')) {
      const rel = u.pathname.slice('/vendor/three/'.length);
      const target = path.resolve(threeRoot, rel);
      if (!target.startsWith(path.resolve(threeRoot) + path.sep)) { res.writeHead(403).end(); return; }
      try {
        const b = await readFile(target);
        res.writeHead(200, { 'Content-Type': mimeFor(target) });
        return res.end(b);
      } catch { res.writeHead(404).end(); return; }
    }
    res.writeHead(404).end();
  });

  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const port = server.address().port;
  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-scene-adapter-e2e-'));
  const browser = launchBrowser(browserBin, profileDir);
  let cdp = null;
  try {
    const wsUrl = await waitForDevTools(browser);
    cdp = await connectCdp(wsUrl);
    await cdp.call('Page.navigate', { url: `http://127.0.0.1:${port}/harness.html` });
    for (let i = 0; i < 60; i += 1) {
      if (await cdp.evaluate('typeof window.__runSceneAdapterE2E === "function"')) break;
      await sleep(50);
    }
    const res = await cdp.evaluate('window.__runSceneAdapterE2E()');
    if (res.supported) {
      assert.equal(res.envInfo.physical_gpu_validated, false);
      assert.equal(res.before.webglReady, 'true');
      assert.equal(res.before.webglState, 'context-ready');
      assert.ok(res.before.drawnPixels > 0);

      assert.equal(res.duringLoss.webglState, 'lost');
      assert.equal(res.duringLoss.webglReady, 'false');
      assert.match(res.duringLoss.statusText, /context lost/i);
      assert.equal(res.duringLoss.staleAcceptedWhileLost, false);
      assert.equal(res.duringLoss.wrappedOkWhileLost, false);
      assert.equal(res.duringLoss.framesFrozen, true);
      assert.equal(res.duringLoss.controlsEnabled, false);

      assert.equal(res.duringLossSvg.webglReady, 'true');
      assert.equal(res.duringLossSvg.sceneKind, 'svg_sensor');
      assert.equal(res.duringLossSvg.staleTemplateEmitAllowed, false);

      assert.equal(res.midRestoreState, 'restoring');
      assert.equal(res.afterInterruptedRestore.state, 'lost');
      assert.equal(res.afterInterruptedRestore.webglReady, 'false');

      assert.equal(res.afterRestore.state, 'context-ready');
      assert.equal(res.afterRestore.webglReady, 'true');
      assert.equal(res.afterRestore.controlsEnabled, true);
      assert.equal(res.afterRestore.loopActive, true);
      assert.ok(res.afterRestore.deltaFrames220ms >= 1 && res.afterRestore.deltaFrames220ms <= 30);
      assert.ok(res.afterRestore.drawnPixels > 0);

      assert.equal(res.afterDispose.state, 'disposed');
      assert.equal(res.afterDispose.webglReady, 'false');
      assert.equal(res.afterDispose.staleAfterDispose, false);
      assert.deepEqual(cdp.runtimeErrors, []);
      assert.deepEqual(cdp.consoleErrors, []);

      if (opts.screenshotsDir) {
        await mkdir(opts.screenshotsDir, { recursive: true });
        const s = await cdp.call('Page.captureScreenshot', { format: 'png' });
        await writeFile(path.join(opts.screenshotsDir, 'scene_adapter_after_e2e.png'), Buffer.from(s.data, 'base64'));
      }
    }
    const output = { browserBin, threeTested: Boolean(threeRoot), runtimeErrors: cdp.runtimeErrors, consoleErrors: cdp.consoleErrors, ...res };
    if (opts.reportOut) {
      await mkdir(path.dirname(path.resolve(opts.reportOut)), { recursive: true });
      await writeFile(opts.reportOut, JSON.stringify(output, null, 2), 'utf8');
    }
    console.log(JSON.stringify(output, null, 2));
  } finally {
    cdp?.close();
    browser?.kill();
    await new Promise(r => server.close(r));
    await rm(profileDir, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 }).catch(() => {});
  }
}

run().catch(err => { console.error(err); process.exitCode = 1; });
