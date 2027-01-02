// Real-browser CDP benchmark & verification harness for #740 LOD renderer controller.
// Serves a minimal synthetic harness document via CDP Fetch at /__lod_bench__ while loading
// real FastAPI /static/anatomy/brain.glb, manifest.json, anatomy_hierarchy_lod.js,
// anatomy_mesh_metadata.js, anatomy_lod_controller.js, and pinned local three@0.166.1.
// Zero production file edits and zero external network traffic.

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
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (a === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (a === '--three-root') opts.threeRoot = argv[++i] || '';
    else if (a === '--report-out') opts.reportOut = argv[++i] || '';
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

const BENCH_HTML = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NTS LOD Benchmark (synthetic harness)</title>
<script type="importmap">
{
  "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.166.1/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.166.1/examples/jsm/"
  }
}
</script>
<script src="/static/anatomy_hierarchy_lod.js"></script>
<script src="/static/anatomy_mesh_metadata.js"></script>
<script src="/static/anatomy_lod_controller.js"></script>
</head>
<body>
<canvas id="bench-canvas" width="960" height="640"></canvas>
<script type="module">
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';

window.__runLodBench = async function () {
  const [manifestResp, glbResp] = await Promise.all([
    fetch('/static/anatomy/manifest.json'),
    fetch('/static/anatomy/brain.glb'),
  ]);
  const manifest = await manifestResp.json();
  const glbBuffer = await glbResp.arrayBuffer();

  const glbStats = window.NTSAnatomyHierarchyLOD.parseGlbMeshStats(glbBuffer);
  const meta = window.NTSAnatomyMeshMetadata.extractPerMeshMetadata({
    manifestData: manifest,
    glbMeshStats: glbStats,
    hierarchyLod: window.NTSAnatomyHierarchyLOD,
  });

  const canvas = document.getElementById('bench-canvas');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setSize(960, 640, false);
  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  const webglRenderer = String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) || '');

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 960 / 640, 0.01, 50);
  camera.position.set(0.25, 1.5, 0.4);
  camera.lookAt(0, 1.5, 0);
  scene.add(new THREE.AmbientLight(0xffffff, 0.8));

  const draco = new DRACOLoader();
  draco.setDecoderPath('https://cdn.jsdelivr.net/npm/three@0.166.1/examples/jsm/libs/draco/gltf/');
  const loader = new GLTFLoader();
  loader.setDRACOLoader(draco);
  const gltf = await loader.parseAsync(glbBuffer.slice(0), '');
  scene.add(gltf.scene);

  const controls = { autoRotate: true, enableDamping: true, update() {} };
  const ctrl = window.NTSAnatomyLODController.createLODRendererController({
    manifestData: manifest,
    glbMeshStats: glbStats,
    hierarchyLod: window.NTSAnatomyHierarchyLOD,
    meshMetadata: window.NTSAnatomyMeshMetadata,
    renderer,
    controls,
    onRender: () => renderer.render(scene, camera),
  });

  const sharedMat = ctrl.acquireSharedMaterial('bench-cortex', () => new THREE.MeshStandardMaterial({ color: 0x7eb8da, roughness: 0.7 }));
  const byName = new Map();
  for (const node of manifest.nodes) {
    byName.set(String(node.id), node.id);
    if (node.name) byName.set(String(node.name).trim(), node.id);
    if (node.label) byName.set(String(node.label).trim(), node.id);
  }
  const registeredIds = new Set();
  gltf.scene.traverse(obj => {
    if (!obj.isMesh) return;
    const rawId = obj.userData?.bx_id ?? obj.userData?.id ?? obj.parent?.userData?.bx_id ?? obj.parent?.userData?.id;
    const id = rawId !== undefined
      ? rawId
      : (byName.get(String(obj.name || '').trim()) ?? byName.get(String(obj.parent?.name || '').trim()));
    if (id !== undefined) {
      ctrl.registerMesh(id, obj);
      registeredIds.add(String(id));
    }
    obj.material = sharedMat;
  });
  const registered = registeredIds.size;

  // Add synthetic overlay marker (non-anatomical benchmark marker)
  const overlayGeo = ctrl.trackOwnedGeometry(new THREE.SphereGeometry(0.005, 8, 8));
  const overlayMat = ctrl.acquireSharedMaterial('bench-overlay', () => new THREE.MeshBasicMaterial({ color: 0x3dff7a }));
  const overlay = new THREE.Mesh(overlayGeo, overlayMat);
  overlay.position.set(0, 1.55, 0);
  scene.add(overlay);

  const tierMetrics = {};
  for (const tier of ['coarse', 'medium', 'fine']) {
    const plan = ctrl.applyTier(tier, { selectedIds: [38] });
    // Warm-up frame + 5 timed render frames
    renderer.render(scene, camera);
    const frameTimes = [];
    for (let i = 0; i < 5; i++) {
      const t0 = performance.now();
      renderer.render(scene, camera);
      frameTimes.push(+(performance.now() - t0).toFixed(3));
    }
    tierMetrics[tier] = {
      plan: {
        visible_mesh_count: plan.visible_mesh_count,
        hidden_mesh_count: plan.hidden_mesh_count,
        visible_triangles: plan.visible_triangles,
        budget_exhausted: plan.budget_exhausted,
        fallback_applied: plan.fallback_applied,
        is_heuristic_budget: plan.is_heuristic_budget,
        cpu_plan_ms: +plan.cpu_plan_ms.toFixed(3),
      },
      metrics: ctrl.sampleRenderMetrics(frameTimes, { webglRenderer }),
    };
  }

  // Verify selected-part continuity under tight budget
  const tight = ctrl.applyTier('coarse', { selectedIds: [38], maxTriangles: 5000 });
  const selectedMeshEntry = gltf.scene.getObjectByProperty('visible', true);

  // Verify hidden-view pause, reduced motion, and context loss cleanup
  const paused = ctrl.setViewVisible(false);
  const rmState = ctrl.setReducedMotion(true);
  const lossExt = gl.getExtension('WEBGL_lose_context');
  let prevented = false;
  canvas.addEventListener('webglcontextlost', e => { ctrl.handleContextLost(e); prevented = e.defaultPrevented; }, { once: true });
  if (lossExt) lossExt.loseContext();
  else canvas.dispatchEvent(new Event('webglcontextlost', { cancelable: true }));
  await new Promise(r => setTimeout(r, 150));
  const afterLoss = ctrl.getState();

  ctrl.dispose();
  draco.dispose();
  renderer.dispose();
  const afterDispose = ctrl.getState();

  return {
    meta: {
      mesh_count: meta.mesh_count,
      measured_mesh_count: meta.measured_mesh_count,
      total_triangles: meta.total_triangles,
      total_vertices: meta.total_vertices,
      all_counts_measured: meta.all_counts_measured,
      triangle_count_source: meta.triangle_count_source,
      registered_scene_meshes: registered,
    },
    webglRenderer,
    softwareRendering: /swiftshader|llvmpipe|software|mesa/i.test(webglRenderer),
    tierMetrics,
    tightBudget: {
      fallback_applied: tight.fallback_applied,
      forced_selected_count: tight.forced_selected_count,
      any_mesh_visible: Boolean(selectedMeshEntry),
    },
    lifecycle: {
      paused_anim_running: paused.animation_running,
      reduced_motion_auto_rotate: controls.autoRotate,
      reduced_motion_enabled: rmState.reduced_motion,
      context_lost_prevented: prevented,
      context_lost_state: afterLoss.context_lost,
      context_lost_anim_running: afterLoss.animation_running,
      disposed: afterDispose.disposed,
      disposed_anim_running: afterDispose.animation_running,
    },
  };
};
</script>
</body>
</html>`;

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
    '--window-size=1024,768',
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

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl || !opts.browserBin || !opts.threeRoot) {
    throw new Error('--base-url, --browser-bin, and --three-root are required');
  }
  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-lod-bench-'));
  let browser, browserExited = false, ws;
  const localThreeServed = new Set();
  const externalRequestsBlocked = new Set();
  const externalRequestsAllowed = new Set();
  const runtimeErrors = [];

  try {
    browser = launchBrowser(opts.browserBin, profileDir);
    browser.once('exit', () => { browserExited = true; });
    const endpoint = await waitForDevTools(browser);
    const ver = await (await fetch(`http://${endpoint.host}/json/version`)).json();
    const pages = await (await fetch(`http://${endpoint.host}/json/list`)).json();
    const page = pages.find(p => p.type === 'page');
    assert.ok(page, 'No page target found');

    ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      ws.addEventListener('open', resolve, { once: true });
      ws.addEventListener('error', reject, { once: true });
    });

    let nextId = 0;
    const pending = new Map();
    const call = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++nextId;
      pending.set(id, { resolve, reject, method });
      ws.send(JSON.stringify({ id, method, params }));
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
      if (msg.method === 'Fetch.requestPaused') {
        const { requestId, request } = msg.params;
        const url = request.url;
        if (url === `${baseUrl}/__lod_bench__`) {
          safeCall('Fetch.fulfillRequest', {
            requestId,
            responseCode: 200,
            responseHeaders: [{ name: 'Content-Type', value: 'text/html; charset=utf-8' }],
            body: Buffer.from(BENCH_HTML, 'utf8').toString('base64'),
          });
          return;
        }
        if (!isLoopback(url)) {
          if (isPinnedThreeUrl(url)) {
            const rel = new URL(url).pathname.replace(/^\/npm\/three@0\.166\.1\//, '');
            const root = path.resolve(opts.threeRoot);
            const candidate = path.resolve(root, rel);
            if (candidate.startsWith(root + path.sep)) {
              readFile(candidate).then(bytes => {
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
              }).catch(() => {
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
        safeCall('Fetch.continueRequest', { requestId });
      }
    });

    await call('Runtime.enable');
    await call('Page.enable');
    await call('Fetch.enable', { patterns: [{ urlPattern: '*', requestStage: 'Request' }] });
    await call('Page.navigate', { url: `${baseUrl}/__lod_bench__` });

    const evalExpr = async expr => {
      const r = await call('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(`${r.exceptionDetails.text}: ${r.exceptionDetails.exception?.description || ''}`);
      return r.result?.value;
    };

    const deadline = Date.now() + 20000;
    while (Date.now() < deadline) {
      if (await evalExpr("typeof window.__runLodBench === 'function'")) break;
      await sleep(80);
    }
    const bench = await evalExpr('window.__runLodBench()');

    assert.equal(bench.meta.mesh_count, 373);
    assert.equal(bench.meta.total_triangles, 1041413);
    assert.equal(bench.meta.all_counts_measured, true);
    assert.ok(bench.tierMetrics.coarse.plan.visible_mesh_count > 0);
    assert.ok(bench.tierMetrics.coarse.plan.visible_mesh_count < bench.tierMetrics.fine.plan.visible_mesh_count, 'Coarse tier must display fewer meshes than fine tier');
    assert.ok(bench.tierMetrics.coarse.metrics.draw_calls < bench.tierMetrics.fine.metrics.draw_calls, 'Coarse tier must issue fewer draw calls than fine tier');
    assert.equal(bench.tightBudget.fallback_applied, true);
    assert.equal(bench.tightBudget.forced_selected_count, 1);
    assert.equal(bench.lifecycle.paused_anim_running, false);
    assert.equal(bench.lifecycle.reduced_motion_auto_rotate, false);
    assert.equal(bench.lifecycle.context_lost_prevented, true);
    assert.equal(bench.lifecycle.context_lost_state, true);
    assert.equal(bench.lifecycle.context_lost_anim_running, false);
    assert.equal(bench.lifecycle.disposed, true);
    assert.deepEqual(runtimeErrors, []);

    const report = {
      schema_version: 'nts-anatomy-lod-perf-report/v1',
      governance: {
        standing: 'HOLD / CONDITIONAL',
        scientific_pass: false,
        asankhata_firewall_intact: true,
        diagnostic_mode: 'DIAGNOSTIC_FLOAT_ONLY',
      },
      browser: ver.Browser || 'unknown',
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      ...bench,
      runtimeErrors,
      localThreeServed: [...localThreeServed].sort(),
      externalRequestsBlocked: [...externalRequestsBlocked].sort(),
      externalRequestsAllowed: [...externalRequestsAllowed].sort(),
    };

    if (opts.reportOut) {
      await mkdir(path.dirname(path.resolve(opts.reportOut)), { recursive: true });
      await writeFile(opts.reportOut, JSON.stringify(report, null, 2), 'utf8');
    }
    console.log(JSON.stringify({
      browser: report.browser,
      softwareRendering: report.softwareRendering,
      meshCount: report.meta.mesh_count,
      totalTriangles: report.meta.total_triangles,
      registered: report.meta.registered_scene_meshes,
      coarseDrawCalls: report.tierMetrics.coarse.metrics.draw_calls,
      mediumDrawCalls: report.tierMetrics.medium.metrics.draw_calls,
      fineDrawCalls: report.tierMetrics.fine.metrics.draw_calls,
      localThreeCount: report.localThreeServed.length,
    }));
  } finally {
    ws?.close();
    if (browser && !browserExited && browser.pid) {
      const exited = new Promise(resolve => browser.once('exit', resolve));
      browser.kill();
      await Promise.race([exited, sleep(4000)]);
    }
    if (browserExited || !browser?.pid) {
      await rm(profileDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
    }
  }
}

run().catch(err => {
  console.error(err);
  process.exit(1);
});
