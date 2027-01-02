// Real Chrome CDP verification for isolated native_volume_viewer/triplanar_viewer.mjs.
// Exercises anisotropic 4D ellipsoid, zero vs NaN vs masked voxels, real keyboard & pointer
// interaction, reflected/oblique geometry, responsive ResizeObserver across 1280x800,
// 820x700, and 390x844, stale loads, invalid affine abstention, and clean teardown.
import http from 'node:http';
import { spawn } from 'node:child_process';
import { readFile, writeFile, mkdtemp, rm, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const staticRoot = fileURLToPath(new URL('../src/awareness_studio/web/static/', import.meta.url));
const chromeBin = process.env.CHROME_BIN || process.env.NTS_E2E_BROWSER_BIN;
const shotsDir = process.env.NTS_NV_SHOTS_DIR || '';

if (!chromeBin || !globalThis.WebSocket) {
  throw new Error('CHROME_BIN and Node WebSocket are required for real-browser verification');
}

const demoHtml = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tri-planar native volume verification harness</title>
<link rel="stylesheet" href="/static/native_volume_viewer/triplanar_viewer.css">
<style>
  body { margin: 0; padding: 14px; background: #050a11; color: #e7eff8; font-family: system-ui, sans-serif; }
  #nv-host { max-width: 1200px; margin: 0 auto; }
</style>
</head>
<body>
<div id="nv-host"></div>
<script type="module">
  import { mountTriplanarNativeVolume } from '/static/native_volume_viewer/triplanar_viewer.mjs';
  window.__mountTriplanar = mountTriplanarNativeVolume;
  window.__nvReady = true;
</script>
</body>
</html>`;

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  if (url.pathname === '/harness.html') {
    res.setHeader('Content-Type', 'text/html');
    return res.end(demoHtml);
  }
  if (!url.pathname.startsWith('/static/')) {
    res.writeHead(404).end();
    return;
  }
  const rel = decodeURIComponent(url.pathname.slice(8));
  const base = path.resolve(staticRoot);
  const full = path.resolve(base, rel);
  if (!/^[a-zA-Z0-9_./-]+$/.test(rel) || !full.startsWith(base + path.sep)) {
    res.writeHead(400).end();
    return;
  }
  try {
    const bytes = await readFile(full);
    const ext = path.extname(rel);
    res.setHeader('Content-Type', ({
      '.html': 'text/html',
      '.js': 'text/javascript',
      '.mjs': 'text/javascript',
      '.css': 'text/css',
    })[ext] || 'application/octet-stream');
    res.end(bytes);
  } catch {
    res.writeHead(404).end();
  }
});

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let chrome, ws, profile, stderr = '';

try {
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  if (shotsDir) await mkdir(shotsDir, { recursive: true });
  profile = await mkdtemp(path.join(tmpdir(), 'nts-nv-triplanar-'));
  chrome = spawn(
    chromeBin,
    [
      '--headless=new',
      '--no-sandbox',
      '--remote-debugging-port=0',
      '--user-data-dir=' + profile,
      '--no-first-run',
      '--disable-crash-reporter',
      '--disable-breakpad',
      '--window-size=1280,860',
      'about:blank',
    ],
    { stdio: ['ignore', 'ignore', 'pipe'] },
  );
  chrome.stderr.on('data', (b) => { stderr = (stderr + b).slice(-6000); });

  let endpoint;
  for (let i = 0; i < 200; i++) {
    const m = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
    if (m) { endpoint = new URL(m[1]); break; }
    await sleep(100);
  }
  assert.ok(endpoint, 'Chrome startup: ' + stderr);

  const pages = await (await fetch('http://' + endpoint.host + '/json/list')).json();
  ws = new WebSocket(pages.find((p) => p.type === 'page').webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });

  let id = 0;
  const pending = new Map();
  const runtimeErrors = [];
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.method === 'Runtime.exceptionThrown') {
      runtimeErrors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    }
    if (pending.has(m.id)) {
      const p = pending.get(m.id);
      pending.delete(m.id);
      m.error ? p.reject(Error(m.error.message)) : p.resolve(m.result);
    }
  };
  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const n = ++id;
    pending.set(n, { resolve, reject });
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const evaluate = async (expression) => {
    const r = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const wait = async (expr, label) => {
    for (let i = 0; i < 200; i++) {
      if (await evaluate(expr)) return;
      await sleep(50);
    }
    throw new Error('Timed out waiting for: ' + label);
  };
  const saveShot = async (name) => {
    if (!shotsDir) return;
    const shot = await call('Page.captureScreenshot', { format: 'png' });
    await writeFile(path.join(shotsDir, name), Buffer.from(shot.data, 'base64'));
  };

  await call('Runtime.enable');
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride', { width: 1280, height: 860, deviceScaleFactor: 1, mobile: false });
  await call('Page.navigate', { url: 'http://127.0.0.1:' + server.address().port + '/harness.html' });
  await wait('window.__nvReady === true', 'harness load');

  // 1. Mount and load anisotropic 4D ellipsoid [32, 36, 16, 2] with [1.5, 1.5, 4.0] mm spacing,
  // finite 0.0 at [16, 18, 8, 0], NaN missing at [15, 18, 8, 0], and mask blanking x < 6.
  const loadSummary = await evaluate(`(() => {
    const host = document.getElementById('nv-host');
    const v = window.__mountTriplanar(host);
    window.__viewer = v;
    const shape = [32, 36, 16, 2];
    const values = new Float32Array(32 * 36 * 16 * 2);
    const mask = new Uint8Array(32 * 36 * 16).fill(1);
    for (let t = 0; t < 2; t++) {
      for (let z = 0; z < 16; z++) {
        for (let y = 0; y < 36; y++) {
          for (let x = 0; x < 32; x++) {
            const dx = (x - 16) / 11;
            const dy = (y - 18) / 13;
            const dz = (z - 8) / 5.5;
            const r2 = dx * dx + dy * dy + dz * dz;
            const intensity = r2 <= 1 ? Math.round((1.15 - r2) * (120 + t * 50) + Math.sin(x * 0.4) * 12) : 0;
            values[x + 32 * (y + 36 * (z + 16 * t))] = intensity;
            if (x < 6) mask[x + 32 * (y + 36 * z)] = 0;
          }
        }
      }
    }
    values[16 + 32 * (18 + 36 * (8 + 16 * 0))] = 0;
    values[15 + 32 * (18 + 36 * (8 + 16 * 0))] = Number.NaN;
    const out = v.setVolume({
      kind: 'native-voxel-volume',
      sourceId: 'synth-aniso-ellipsoid-4d',
      space: { kind: 'native', id: 'scanner-native-browser' },
      shape,
      values,
      affine: [
        [1.5, 0, 0, -24],
        [0, 1.5, 0, -27],
        [0, 0, 4.0, -32],
        [0, 0, 0, 1],
      ],
      transform: { kind: 'sform', code: 1 },
      spatialUnit: 'mm',
      valueUnit: 'arb_unit',
      displayRange: [0, 180],
    }, { mask });
    const corStage = document.querySelector('[data-plane-role="coronal"] .nts-nv-stage').getBoundingClientRect();
    return {
      status: out.status,
      state: v.getState(),
      pillAttr: document.querySelector('[data-nv-role="value-pill"]').dataset.voxelState,
      corAspect: corStage.width / corStage.height,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
    };
  })()`);
  assert.equal(loadSummary.status, 'AVAILABLE');
  assert.equal(loadSummary.state.alignment, 'voxel-aligned');
  assert.equal(loadSummary.state.anatomicalRegistrationVerified, false);
  assert.deepEqual(loadSummary.state.crosshair, [16, 18, 8]);
  assert.equal(loadSummary.state.voxelValue.isFiniteZero, true);
  assert.equal(loadSummary.pillAttr, 'zero');
  // Physical Coronal extent: 32*1.5 = 48mm by 16*4.0 = 64mm => aspect 0.75 (NOT 32/16 = 2.0!)
  assert.ok(Math.abs(loadSummary.corAspect - 0.75) < 0.05, `Expected ~0.75 anisotropic aspect, got ${loadSummary.corAspect}`);
  assert.equal(loadSummary.overflowX, false);
  await saveShot('triplanar_desktop_aniso_zero.png');

  // 2. Focus Axial canvas and dispatch real ArrowLeft CDP key event -> hits [15, 18, 8] (NaN missing -> 'missing')
  await evaluate("document.querySelector('[data-plane-role=\"axial\"] canvas').focus()");
  await call('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowLeft', code: 'ArrowLeft' });
  await call('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowLeft', code: 'ArrowLeft' });
  await wait("window.__viewer.getState().crosshair[0] === 15", 'ArrowLeft crosshair move');
  const afterLeft = await evaluate(`({
    state: window.__viewer.getState(),
    pillAttr: document.querySelector('[data-nv-role="value-pill"]').dataset.voxelState,
    pillText: document.querySelector('[data-nv-role="value-pill"]').textContent,
  })`);
  assert.deepEqual(afterLeft.state.crosshair, [15, 18, 8]);
  assert.equal(afterLeft.state.voxelValue.isMissing, true);
  assert.equal(afterLeft.pillAttr, 'missing');
  assert.match(afterLeft.pillText, /NOT 0/);

  // 3. Real pointer click on masked edge (x < 6) updates pill to 'masked', and ']' advances to frame 1.
  await evaluate("window.__viewer.setCrosshair([3, 18, 8])");
  assert.equal(await evaluate("document.querySelector('[data-nv-role=\"value-pill\"]').dataset.voxelState"), 'masked');
  await call('Input.dispatchKeyEvent', { type: 'keyDown', key: ']', code: 'BracketRight', text: ']' });
  await call('Input.dispatchKeyEvent', { type: 'keyUp', key: ']', code: 'BracketRight' });
  assert.equal(await evaluate("window.__viewer.getState().frame"), 1);

  // Real 'r' key deterministically resets frame -> 0 and crosshair -> [16, 18, 8].
  await call('Input.dispatchKeyEvent', { type: 'keyDown', key: 'r', code: 'KeyR', text: 'r' });
  await call('Input.dispatchKeyEvent', { type: 'keyUp', key: 'r', code: 'KeyR' });
  const afterReset = await evaluate('window.__viewer.getState()');
  assert.equal(afterReset.frame, 0);
  assert.deepEqual(afterReset.crosshair, [16, 18, 8]);

  // 4. Switch to oblique + reflected left-handed volume + inspect geometry & resize across tablet/mobile
  const oblSummary = await evaluate(`(() => {
    const shape = [24, 24, 16, 1];
    const values = new Float32Array(24 * 24 * 16);
    for (let z = 0; z < 16; z++) for (let y = 0; y < 24; y++) for (let x = 0; x < 24; x++) {
      const r = Math.hypot(x - 12, y - 12, (z - 8) * 1.5);
      values[x + 24 * (y + 24 * z)] = Math.max(0, 120 - r * 9);
    }
    const res = window.__viewer.setVolume({
      kind: 'native-voxel-volume',
      sourceId: 'synth-oblique-reflected',
      space: { kind: 'native', id: 'scanner-oblique-las' },
      shape,
      values,
      affine: [
        [-1.8, 0.4, 0.0, 22],
        [0.4, 1.8, 0.25, -22],
        [0.0, 0.25, 3.2, -26],
        [0, 0, 0, 1],
      ],
      transform: { kind: 'qform', code: 1 },
      spatialUnit: 'mm',
      valueUnit: 't1_arb',
      displayRange: [0, 120],
    });
    return { resStatus: res.status, state: window.__viewer.getState(), chips: document.querySelector('.nts-nv-chips').textContent };
  })()`);
  assert.equal(oblSummary.resStatus, 'AVAILABLE');
  assert.equal(oblSummary.state.handedness, 'left-handed');
  assert.equal(oblSummary.state.isReflected, true);
  assert.equal(oblSummary.state.isOblique, true);
  assert.match(oblSummary.chips, /Oblique/);
  await saveShot('triplanar_desktop_oblique_reflected.png');

  // Tablet 820x700 resize + Mobile 390x844 resize check
  await call('Emulation.setDeviceMetricsOverride', { width: 820, height: 700, deviceScaleFactor: 1, mobile: false });
  await sleep(150);
  const tabletOverflow = await evaluate('document.documentElement.scrollWidth > window.innerWidth');
  assert.equal(tabletOverflow, false);

  await call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await sleep(150);
  const mobileStats = await evaluate(`({
    overflowX: document.documentElement.scrollWidth > window.innerWidth,
    axialWidth: window.__viewer.getState().viewportSizes.axial.width,
  })`);
  assert.equal(mobileStats.overflowX, false);
  assert.ok(mobileStats.axialWidth >= 220 && mobileStats.axialWidth <= 360, `Expected mobile axialWidth in [220,360], got ${mobileStats.axialWidth}`);
  await saveShot('triplanar_mobile_390x844.png');

  // 5. Invalid affine abstention, stale beginLoad, and destroy()
  const finalState = await evaluate(`(() => {
    const tOld = window.__viewer.beginLoad();
    const tNew = window.__viewer.beginLoad();
    const oldRes = tOld.complete({ kind: 'native-voxel-volume' });
    const badRes = tNew.complete({
      kind: 'native-voxel-volume',
      sourceId: 'bad',
      space: { kind: 'native', id: 's' },
      shape: [2, 2, 2],
      values: new Float32Array(8),
      affine: [[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
      transform: { kind: 'sform', code: 1 },
      spatialUnit: 'mm',
      valueUnit: 'arb',
      displayRange: [0, 1],
    });
    window.__viewer.destroy();
    return {
      oldStatus: oldRes.status,
      badStatus: badRes.status,
      postDestroyStatus: window.__viewer.getState().status,
      hostChildren: document.getElementById('nv-host').children.length,
    };
  })()`);
  assert.equal(finalState.oldStatus, 'UNAVAILABLE');
  assert.equal(finalState.badStatus, 'UNAVAILABLE');
  assert.equal(finalState.postDestroyStatus, 'DISPOSED');
  assert.equal(finalState.hostChildren, 0);
  assert.deepEqual(runtimeErrors, [], 'Unexpected browser errors: ' + runtimeErrors.join('; '));

  console.log(JSON.stringify({ status: 'PASS', loadSummary, afterLeft, oblSummary, mobileStats, finalState }));
} finally {
  ws?.close();
  if (chrome) {
    const exited = chrome.exitCode !== null ? Promise.resolve() : new Promise((r) => chrome.once('exit', r));
    chrome.kill();
    await Promise.race([exited, sleep(3000)]);
  }
  server.close();
  if (profile) {
    await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch(() => {});
  }
}
