// Real Chromium CDP verification of WebGL context loss, Three.js null.trim mitigation,
// synchronous status clearing, single-loop restoration, repeated loss mid-restore, and abort cleanup.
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

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function mimeFor(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  if (ext === '.js' || ext === '.mjs') return 'text/javascript; charset=utf-8';
  if (ext === '.html') return 'text/html; charset=utf-8';
  if (ext === '.wasm') return 'application/wasm';
  return 'application/octet-stream';
}

function buildHarnessHtml({ hasThree }) {
  const importMap = hasThree
    ? `<script type="importmap">{"imports":{"three":"/vendor/three/build/three.module.js"}}</script>`
    : '';
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>WebGL Lifecycle Trusted Browser Verification</title>
${importMap}
<style>
  body { margin: 0; background: #0b1623; color: #e2e8f0; font-family: system-ui, sans-serif; padding: 16px; }
  #status { padding: 8px 12px; background: #132236; border-radius: 6px; margin-bottom: 12px; font-weight: 600; }
  #stage { width: 420px; height: 280px; border: 1px solid #334155; position: relative; }
  canvas { width: 100%; height: 100%; display: block; }
</style>
</head>
<body>
  <div id="status" data-state="initializing">initializing</div>
  <div id="stage"></div>
<script type="module">
import {
  WEBGL_STATES,
  installWebGLInfoLogGuard,
  probeWebGLCapabilities,
  createWebGLLifecycleManager,
} from '/static/webgl_lifecycle_manager.mjs';

const HAS_THREE = ${hasThree ? 'true' : 'false'};
let THREE = null;
if (HAS_THREE) {
  THREE = await import('three');
}

const statusEl = document.getElementById('status');
const stage = document.getElementById('stage');

function drawRawTriangle(gl) {
  gl.viewport(0, 0, gl.drawingBufferWidth || 300, gl.drawingBufferHeight || 150);
  gl.clearColor(0.08, 0.22, 0.42, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT);
}

async function runReproNullTrimBaseline() {
  if (!HAS_THREE) return { skipped: true, reason: 'no_local_three' };
  const c = document.createElement('canvas');
  c.width = 64; c.height = 64;
  const r = new THREE.WebGLRenderer({ canvas: c, antialias: false });
  const g = r.getContext();
  const ext = g.getExtension('WEBGL_lose_context');
  if (!ext) { r.dispose(); return { supported: false }; }
  const s = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  cam.position.z = 3;
  // Trigger loss BEFORE compiling a fresh material -> unguarded Three r166 hits gl.getShaderInfoLog(...).trim() on null
  ext.loseContext();
  let caught = null;
  try {
    const mat = new THREE.ShaderMaterial({
      vertexShader: 'void main(){ gl_Position = vec4(position, 1.0); }',
      fragmentShader: 'void main(){ gl_FragColor = vec4(0.1, 0.9, 0.4, 1.0); }',
    });
    const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), mat);
    s.add(m);
    r.render(s, cam);
  } catch (err) {
    caught = String(err?.message || err);
  }
  r.dispose();
  return { supported: true, threw_null_trim: /trim/i.test(caught || ''), message: caught };
}

window.__runWebGLLifecycleVerification = async function () {
  const report = { has_three: HAS_THREE };
  report.baseline_repro = await runReproNullTrimBaseline();

  const canvas = document.createElement('canvas');
  canvas.width = 420;
  canvas.height = 280;
  stage.append(canvas);

  const stateHistory = [];
  const abortCtrl = new AbortController();
  let rendererObj = null;
  let gl = null;
  let scene = null;
  let cam = null;
  let mesh = null;
  let controls = { enabled: true, autoRotate: true, updates: 0, update() { this.updates += 1; } };
  let renderFrames = 0;
  let asyncRestoreDelayMs = 0;

  if (HAS_THREE) {
    rendererObj = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true });
    rendererObj.setSize(420, 280, false);
    gl = rendererObj.getContext();
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1623);
    cam = new THREE.PerspectiveCamera(45, 420 / 280, 0.1, 100);
    cam.position.z = 3;
    mesh = new THREE.Mesh(
      new THREE.BoxGeometry(1.1, 1.1, 1.1),
      new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
    );
    scene.add(mesh);
  } else {
    gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true }) || canvas.getContext('webgl', { preserveDrawingBuffer: true });
    rendererObj = { domElement: canvas, getContext: () => gl, dispose() {} };
  }

  const probe = probeWebGLCapabilities(canvas, gl);
  report.capabilities = probe;
  if (!probe.webgl_supported || !probe.lose_context_extension) {
    return { supported: false, reason: probe.unsupported_reasons.join('; '), report };
  }

  const ext = gl.getExtension('WEBGL_lose_context');
  if (!ext) {
    return { supported: false, reason: 'WEBGL_lose_context unavailable on active context', report };
  }

  const mgr = createWebGLLifecycleManager({
    signal: abortCtrl.signal,
    onStateChange(snap) {
      statusEl.textContent = snap.ready ? 'READY' : (snap.state + ':' + snap.reason);
      statusEl.dataset.state = snap.state;
      stateHistory.push({ state: snap.state, ready: snap.ready, reason: snap.reason });
    },
  });

  mgr.attachRenderer({
    renderer: rendererObj,
    controls,
    onRender() {
      renderFrames += 1;
      if (HAS_THREE) {
        mesh.rotation.y += 0.03;
        rendererObj.render(scene, cam);
      } else {
        drawRawTriangle(gl);
      }
    },
    async onRestoreResources() {
      if (asyncRestoreDelayMs > 0) {
        await new Promise(r => setTimeout(r, asyncRestoreDelayMs));
      }
      if (HAS_THREE) {
        mesh.material?.dispose?.();
        mesh.material = new THREE.MeshBasicMaterial({ color: 0x22c55e });
      }
    },
  });
  mgr.startLoop();

  const waitMs = ms => new Promise(r => setTimeout(r, ms));
  await waitMs(120);

  const countNonBgPixels = () => {
    const px = new Uint8Array(4 * 32 * 32);
    gl.readPixels(194, 124, 32, 32, gl.RGBA, gl.UNSIGNED_BYTE, px);
    let nonZero = 0;
    for (let i = 0; i < px.length; i += 4) {
      if (px[i] > 25 || px[i + 1] > 45 || px[i + 2] > 75) nonZero += 1;
    }
    return nonZero;
  };

  report.before_loss = {
    state: mgr.getState().state,
    status_text: statusEl.textContent,
    render_frames: renderFrames,
    drawn_pixels: countNonBgPixels(),
  };

  // Phase 1: Trusted WEBGL_lose_context.loseContext()
  let defaultPrevented = false;
  canvas.addEventListener('webglcontextlost', e => { defaultPrevented = e.defaultPrevented; }, { once: true });
  ext.loseContext();
  await waitMs(40);
  const framesAtLoss = renderFrames;
  // Also compile a fresh shader material while context is lost -> must NOT throw null.trim!
  let guardedCompileError = null;
  if (HAS_THREE) {
    try {
      const m2 = new THREE.Mesh(
        new THREE.BoxGeometry(0.5, 0.5, 0.5),
        new THREE.ShaderMaterial({
          vertexShader: 'void main(){ gl_Position = vec4(position, 1.0); }',
          fragmentShader: 'void main(){ gl_FragColor = vec4(1.0, 0.2, 0.2, 1.0); }',
        })
      );
      scene.add(m2);
      rendererObj.render(scene, cam);
      scene.remove(m2);
    } catch (e) {
      guardedCompileError = String(e?.message || e);
    }
  }
  await waitMs(160);
  report.during_loss = {
    default_prevented: defaultPrevented,
    gl_is_context_lost: gl.isContextLost(),
    state: mgr.getState().state,
    ready: mgr.getState().ready,
    status_text: statusEl.textContent,
    controls_enabled: controls.enabled,
    frames_frozen: renderFrames === framesAtLoss,
    guarded_compile_error: guardedCompileError,
    null_trim_prevented_count: mgr.getState().null_trim_prevented_count,
  };

  // Phase 2: Restore once -> verify 'restoring' -> 'context-ready', single loop, non-blank
  const framesBeforeRestore = renderFrames;
  ext.restoreContext();
  await waitMs(220);
  const deltaFrames = renderFrames - framesBeforeRestore;
  report.after_first_restore = {
    state: mgr.getState().state,
    ready: mgr.getState().ready,
    status_text: statusEl.textContent,
    controls_enabled: controls.enabled,
    loop_active: mgr.getState().loop_active,
    delta_frames_220ms: deltaFrames,
    drawn_pixels: countNonBgPixels(),
    saw_restoring_state: stateHistory.some(s => s.state === WEBGL_STATES.RESTORING),
  };

  // Phase 3: Repeated context loss DURING async restoration
  asyncRestoreDelayMs = 200;
  ext.loseContext();
  await waitMs(30);
  ext.restoreContext(); // enters async restoring (200ms)
  await waitMs(50);
  const stateMidRestore = mgr.getState().state;
  ext.loseContext(); // repeated loss while restoring awaits!
  await waitMs(220); // first async restore finishes here -> MUST stay 'lost'
  const stateAfterInterruptedRestore = mgr.getState().state;
  const readyAfterInterruptedRestore = mgr.getState().ready;

  // Recover cleanly from repeated loss
  asyncRestoreDelayMs = 0;
  ext.restoreContext();
  await waitMs(120);
  report.repeated_loss_during_restore = {
    mid_restore_state: stateMidRestore,
    state_after_interrupted_restore: stateAfterInterruptedRestore,
    ready_after_interrupted_restore: readyAfterInterruptedRestore,
    final_recovered_state: mgr.getState().state,
    final_recovered_ready: mgr.getState().ready,
  };

  // Phase 4: Navigation / AbortSignal cleanup
  abortCtrl.abort();
  const framesAtDispose = renderFrames;
  await waitMs(100);
  report.after_abort = {
    state: mgr.getState().state,
    ready: mgr.getState().ready,
    status_text: statusEl.textContent,
    frames_frozen: renderFrames === framesAtDispose,
    state_history: stateHistory,
  };

  return { supported: true, report };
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
    const timer = setTimeout(() => reject(new Error(`DevTools timeout. stderr=${stderr}`)), 20000);
    const onData = buf => {
      stderr = (stderr + buf.toString('utf8')).slice(-8192);
      const m = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
      if (m) { clearTimeout(timer); browser.stderr.off('data', onData); resolve(new URL(m[1])); }
    };
    browser.stderr.on('data', onData);
    browser.once('error', e => { clearTimeout(timer); reject(e); });
    browser.once('exit', c => { clearTimeout(timer); reject(new Error(`Browser exited early (${c})`)); });
  });
}

async function connectCdp(browserWsUrl) {
  const listUrl = new URL(browserWsUrl.toString());
  const hostPort = listUrl.host;
  const res = await fetch(`http://${hostPort}/json/list`);
  const targets = await res.json();
  const pageTarget = targets.find(t => t.type === 'page') || targets[0];
  const ws = new WebSocket(pageTarget.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  let seq = 0;
  const pending = new Map();
  const runtimeErrors = [];
  const consoleErrors = [];
  ws.addEventListener('message', event => {
    const msg = JSON.parse(String(event.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject, method } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(`${method}: ${msg.error.message}`));
      else resolve(msg.result);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      const d = msg.params.exceptionDetails;
      runtimeErrors.push(`${d.text}: ${d.exception?.description || ''}`);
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
    ? path.resolve(opts.threeRoot)
    : '';
  const html = buildHarnessHtml({ hasThree: Boolean(threeRoot) });

  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    if (url.pathname === '/favicon.ico') {
      res.writeHead(204).end();
      return;
    }
    if (url.pathname === '/harness.html') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(html);
    }
    if (url.pathname === '/static/webgl_lifecycle_manager.mjs') {
      const bytes = await readFile(path.join(STATIC_DIR, 'webgl_lifecycle_manager.mjs'));
      res.writeHead(200, { 'Content-Type': 'text/javascript; charset=utf-8' });
      return res.end(bytes);
    }
    if (threeRoot && url.pathname.startsWith('/vendor/three/')) {
      const rel = url.pathname.slice('/vendor/three/'.length);
      const target = path.resolve(threeRoot, rel);
      if (!target.startsWith(path.resolve(threeRoot) + path.sep)) { res.writeHead(403).end(); return; }
      try {
        const bytes = await readFile(target);
        res.writeHead(200, { 'Content-Type': mimeFor(target) });
        return res.end(bytes);
      } catch { res.writeHead(404).end(); return; }
    }
    res.writeHead(404).end();
  });

  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-webgl-e2e-'));
  const browser = launchBrowser(browserBin, profileDir);
  let cdp = null;
  try {
    const wsUrl = await waitForDevTools(browser);
    cdp = await connectCdp(wsUrl);
    await cdp.call('Page.navigate', { url: `http://127.0.0.1:${port}/harness.html` });
    for (let i = 0; i < 60; i += 1) {
      if (await cdp.evaluate('typeof window.__runWebGLLifecycleVerification === "function"')) break;
      await sleep(50);
    }
    const res = await cdp.evaluate('window.__runWebGLLifecycleVerification()');
    if (res.supported) {
      const rep = res.report;
      if (threeRoot) {
        assert.equal(rep.baseline_repro.threw_null_trim, true, 'Expected unguarded three@0.166.1 to reproduce null.trim on lost context');
      }
      assert.equal(rep.before_loss.state, 'context-ready');
      assert.equal(rep.before_loss.status_text, 'READY');
      assert.ok(rep.before_loss.drawn_pixels > 0);

      assert.equal(rep.during_loss.default_prevented, true);
      assert.equal(rep.during_loss.gl_is_context_lost, true);
      assert.equal(rep.during_loss.state, 'lost');
      assert.equal(rep.during_loss.ready, false);
      assert.notEqual(rep.during_loss.status_text, 'READY');
      assert.equal(rep.during_loss.controls_enabled, false);
      assert.equal(rep.during_loss.frames_frozen, true);
      assert.equal(rep.during_loss.guarded_compile_error, null);

      assert.equal(rep.after_first_restore.state, 'context-ready');
      assert.equal(rep.after_first_restore.ready, true);
      assert.equal(rep.after_first_restore.saw_restoring_state, true);
      assert.equal(rep.after_first_restore.controls_enabled, true);
      assert.equal(rep.after_first_restore.loop_active, true);
      assert.ok(rep.after_first_restore.delta_frames_220ms >= 1 && rep.after_first_restore.delta_frames_220ms <= 30);
      assert.ok(rep.after_first_restore.drawn_pixels > 0);

      assert.equal(rep.repeated_loss_during_restore.mid_restore_state, 'restoring');
      assert.equal(rep.repeated_loss_during_restore.state_after_interrupted_restore, 'lost');
      assert.equal(rep.repeated_loss_during_restore.ready_after_interrupted_restore, false);
      assert.equal(rep.repeated_loss_during_restore.final_recovered_state, 'context-ready');
      assert.equal(rep.repeated_loss_during_restore.final_recovered_ready, true);

      assert.equal(rep.after_abort.state, 'disposed');
      assert.equal(rep.after_abort.ready, false);
      assert.equal(rep.after_abort.frames_frozen, true);
      assert.deepEqual(cdp.runtimeErrors, []);
      assert.deepEqual(cdp.consoleErrors, []);

      if (opts.screenshotsDir) {
        await mkdir(opts.screenshotsDir, { recursive: true });
        const shot = await cdp.call('Page.captureScreenshot', { format: 'png' });
        await writeFile(path.join(opts.screenshotsDir, 'after_lifecycle.png'), Buffer.from(shot.data, 'base64'));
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
    await new Promise(resolve => server.close(resolve));
    await rm(profileDir, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 }).catch(() => {});
  }
}

run().catch(err => {
  console.error(err);
  process.exitCode = 1;
});
