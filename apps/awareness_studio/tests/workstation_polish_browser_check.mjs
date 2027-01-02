// Real Chrome CDP verification mounting workstation_polish directly on the #752 unified_spatial.html
// shell using synthetic fixtures and local pinned three@0.166.1 (no external network requests).
import http from 'node:http';
import { spawn } from 'node:child_process';
import { readFile, writeFile, mkdtemp, rm, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const staticRoot = fileURLToPath(new URL('../src/awareness_studio/web/static/', import.meta.url));
const chromeBin = process.env.CHROME_BIN || process.env.NTS_E2E_BROWSER_BIN;
const threeRoot = process.env.NTS_THREE_ROOT || process.env.NTS_E2E_THREE_ROOT;
const shotsDir = process.env.NTS_POLISH_SHOTS_DIR || '';

if (!chromeBin || !threeRoot || !globalThis.WebSocket) {
  throw new Error('CHROME_BIN, NTS_THREE_ROOT, and Node WebSocket are required');
}

// Synthetic fixtures with both valid finite zero (0.000) and explicit missing zone values.
const coords = Array.from({ length: 20 }, (_, i) => [
  Math.cos((2 * Math.PI * i) / 19) * (i === 19 ? 0 : 1),
  Math.sin((2 * Math.PI * i) / 19) * (i === 19 ? 0 : 1),
]);
const tri = Array.from({ length: 19 }, (_, i) => [19, i, (i + 1) % 19]);
const condition = (label) => ({
  subject_id: 'eeg-fixture',
  condition: label,
  coordinate_frame: 'sensor_2d_projection_of_standard_1020_montage',
  quality_control: { all_finite: true },
  channel_coordinates: coords,
  phase: coords.map(() => 0.2),
  defects: { signed_winding: tri.map((_, i) => (i % 2 ? 1 : -1)), triangle_indices: tri },
  h1_cycles: [{ birth_cell: [0, 1], death_cell: [2, 3], birth: 0.1, death: 0.5 }],
  zone_band_power: {
    frontal: { centroid_xy: [0, 0.8], n_channels: 2, bands_power_rel: { alpha: 0.0, delta: 0.42 } },
    parietal: { centroid_xy: [0, -0.4], n_channels: 2, bands_power_rel: { alpha: 0.68, delta: 0.31 } },
    occipital: { centroid_xy: [0, -0.8], n_channels: 2, bands_power_rel: { alpha: null, delta: 0.19 } },
  },
});
const avg = { wind_mean: tri.map(() => 1), phase_mean: coords.map(() => 0.2) };
const vf = { status: 'available', coords, tri, n_channels: 20, n_subjects: 1, cohort_average: { awake: avg, sedated: avg } };
const cc = {
  pitnn_cohort_spatial_artifact: {
    status: 'available',
    source: 'synthetic fixture',
    coordinate_frame: 'sensor_2d_projection_of_standard_1020_montage',
    subjects: [{ subject_id: 'eeg-fixture', conditions: { awake: condition('awake'), sedated: condition('sedated') } }],
  },
};
const graph = {
  centroids: [[-35, -20, 45], [35, -20, 45], ...Array.from({ length: 98 }, (_, i) => [i, 10, 10])],
  labels: ['Left_SYN_Parcel', 'Right_SYN_Parcel', ...Array.from({ length: 98 }, (_, i) => 'Fixture parcel ' + i)],
  edges: [{ source: 0, target: 1, weight: 0.62 }, { source: 0, target: 2, weight: -0.48 }],
};
const mapperPayload = {
  status: 'available',
  features: ['synthetic_alpha', 'synthetic_winding'],
  nodes: [
    { id: 'cluster-alpha', size: 1, members: [{ subject: 'eeg-fixture', condition: 'awake', window: 0, start_s: 0 }] },
    { id: 'cluster-delta', size: 1, members: [{ subject: 'eeg-fixture', condition: 'awake', window: 0, start_s: 0 }] },
  ],
  edges: [{ source: 'cluster-alpha', target: 'cluster-delta' }],
};

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  if (url.pathname === '/command-center/research-workflow') {
    res.setHeader('Content-Type', 'application/json');
    return res.end(JSON.stringify({
      schema_version: 'nts-research-workflow-ui/v1',
      standing: 'HOLD / CONDITIONAL',
      scientific_pass: false,
      asankhata_firewall_intact: true,
      numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
      lanes: [{ id: 'fixture', label: 'Synthetic fixture', stage: 'prepare', status: 'CODE_PRESENT' }],
    }));
  }
  if (url.pathname === '/command-center/overview') {
    res.setHeader('Content-Type', 'application/json');
    return res.end(JSON.stringify({
      schema_version: 'command-center-overview/v2',
      scientific_pass: false,
      claim_scope: 'research_operations_inventory_not_clinical_or_physical_proof',
      data_mode: 'unavailable',
    }));
  }
  if (url.pathname === '/vortex-field/data' || url.pathname === '/command-center/visualization' || url.pathname === '/mapper-graph/data') {
    res.setHeader('Content-Type', 'application/json');
    const body = url.pathname === '/vortex-field/data' ? vf
      : url.pathname === '/command-center/visualization' ? cc
      : mapperPayload;
    return res.end(JSON.stringify(body));
  }
  if (url.pathname === '/fmri-connectome/data') {
    res.setHeader('Content-Type', 'application/json');
    if (url.searchParams.get('dataset') !== 'ds006644') return res.end(JSON.stringify({ status: 'unavailable' }));
    return res.end(JSON.stringify({
      status: 'available',
      dataset: 'ds006644',
      atlas: 'Schaefer2018_100Parcels_7Networks',
      session: 'ses-02',
      n_subjects: 1,
      subjects: [{ id: 'fixture-01', group: 'verum', graph }],
    }));
  }
  if (url.pathname.startsWith('/vendor/three/')) {
    const rel = url.pathname.slice('/vendor/three/'.length);
    const vendorBase = threeRoot && path.resolve(threeRoot);
    const vendorFull = vendorBase && path.resolve(vendorBase, rel);
    if (!vendorFull || !/^[a-zA-Z0-9_./-]+$/.test(rel) || !vendorFull.startsWith(vendorBase + path.sep)) { res.writeHead(404).end(); return; }
    try {
      const bytes = await readFile(vendorFull);
      res.setHeader('Content-Type', rel.endsWith('.wasm') ? 'application/wasm' : rel.endsWith('.js') ? 'text/javascript' : 'application/octet-stream');
      return res.end(bytes);
    } catch {
      res.writeHead(404).end();
      return;
    }
  }
  if (!url.pathname.startsWith('/static/')) { res.writeHead(404).end(); return; }
  const rel = decodeURIComponent(url.pathname.slice(8));
  const staticBase = path.resolve(staticRoot);
  const staticFull = path.resolve(staticBase, rel);
  if (!/^[a-zA-Z0-9_./-]+$/.test(rel) || !staticFull.startsWith(staticBase + path.sep)) { res.writeHead(400).end(); return; }
  try {
    let bytes = await readFile(staticFull);
    const ext = path.extname(rel);
    res.setHeader('Content-Type', ({
      '.html': 'text/html',
      '.js': 'text/javascript',
      '.mjs': 'text/javascript',
      '.css': 'text/css',
      '.json': 'application/json',
      '.glb': 'model/gltf-binary',
    })[ext] || 'application/octet-stream');
    if (['.html', '.js', '.mjs'].includes(ext)) {
      bytes = bytes.toString('utf8').replaceAll('https://cdn.jsdelivr.net/npm/three@0.166.1/', '/vendor/three/');
    }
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
  profile = await mkdtemp(path.join(tmpdir(), 'nts-polish-e2e-'));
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
      '--window-size=1440,960',
      '--enable-webgl',
      '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader',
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
      await sleep(100);
    }
    throw new Error('Timed out waiting for: ' + label + '; status=' + await evaluate("document.querySelector('#status')?.textContent"));
  };
  const saveShot = async (name) => {
    if (!shotsDir) return;
    const shot = await call('Page.captureScreenshot', { format: 'png' });
    await writeFile(path.join(shotsDir, name), Buffer.from(shot.data, 'base64'));
  };

  await call('Runtime.enable');
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });
  await call('Page.navigate', { url: 'http://127.0.0.1:' + server.address().port + '/static/unified_spatial.html' });

  await wait("document.documentElement?.dataset?.atlasControlsReady === 'true' && document.querySelector('#part-select')?.options.length > 10", 'baseline anatomy ready');

  // Inject workstation_polish.css + mountWorkstationPolish directly onto live #752 DOM.
  await evaluate(`(async () => {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/static/workstation_polish/workstation_polish.css';
    document.head.append(link);
    await new Promise((res, rej) => { link.onload = res; link.onerror = rej; });
    const mod = await import('/static/workstation_polish/workstation_polish.mjs');
    window.__ntsPolish = mod.mountWorkstationPolish(document.querySelector('main.workspace'));
  })()`);

  // 1. Desktop Anatomy: generous viewport proportions, compact collapsed fieldsets, selection highlight, 0 overflow.
  const desktopAnatomy = await evaluate(`(() => {
    const ws = document.querySelector('main.workspace');
    const vp = ws.querySelector('.viewport');
    const catBtn = ws.querySelector('button[data-wp-section="structure-groups"]');
    const sel = document.querySelector('#part-select');
    sel.selectedIndex = 1;
    sel.dispatchEvent(new Event('change'));
    return {
      tier: ws.dataset.wpViewportTier,
      vpWidth: Math.round(vp.getBoundingClientRect().width),
      vpHeight: Math.round(vp.getBoundingClientRect().height),
      catExpanded: catBtn?.getAttribute('aria-expanded'),
      catMeta: catBtn?.querySelector('.nts-wp-disclosure-meta')?.textContent,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
      legendText: document.querySelector('#nts-wp-legend-card')?.textContent,
    };
  })()`);
  await wait("document.querySelector('#selection')?.dataset.hasSelection === 'true'", 'anatomy selection highlight');
  assert.equal(desktopAnatomy.tier, 'desktop');
  assert.ok(desktopAnatomy.vpWidth >= 850, `Expected generous desktop viewport width >=850, got ${desktopAnatomy.vpWidth}`);
  assert.ok(desktopAnatomy.vpHeight >= 750, `Expected generous desktop viewport height >=750, got ${desktopAnatomy.vpHeight}`);
  assert.equal(desktopAnatomy.catExpanded, 'false');
  assert.equal(desktopAnatomy.overflowX, false);
  await saveShot('desktop_anatomy.png');

  // Toggle Structure groups open & test focusable keyboard interaction on button.
  await evaluate("document.querySelector('button[data-wp-section=\"structure-groups\"]').click()");
  assert.equal(await evaluate("document.querySelector('button[data-wp-section=\"structure-groups\"]').getAttribute('aria-expanded')"), 'true');

  // 2. Desktop EEG template view: schematic wording, finite 0.000 vs missing dashed/hatched distinction!
  await evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
  await wait("document.querySelectorAll('#measurements .measure-row').length >= 3", 'eeg measurement rows');
  const eegStats = await evaluate(`(() => {
    const legendText = document.querySelector('#nts-wp-legend-card')?.textContent || '';
    const rows = [...document.querySelectorAll('#measurements .measure-row')];
    const zeroRow = rows.find((r) => r.dataset.valueState === 'zero');
    const missRow = rows.find((r) => r.dataset.valueState === 'missing');
    const zStyle = zeroRow ? getComputedStyle(zeroRow) : null;
    const mStyle = missRow ? getComputedStyle(missRow) : null;
    const canvas = document.querySelector('#template-scene canvas');
    return {
      legendText,
      zeroText: zeroRow?.textContent,
      missText: missRow?.textContent,
      zeroBorderStyle: zStyle?.borderTopStyle,
      missBorderStyle: mStyle?.borderTopStyle,
      missBgImage: mStyle?.backgroundImage,
      templateCanvasW: canvas?.width || 0,
      hasSelectionAttr: document.querySelector('#selection')?.dataset.hasSelection || null,
    };
  })()`);
  assert.match(eegStats.legendText, /schematic/i);
  assert.match(eegStats.legendText, /not source localization/i);
  assert.match(eegStats.legendText, /relative power/i);
  assert.ok(eegStats.zeroText?.includes('0.000'), 'Expected finite 0.000 row');
  assert.ok(eegStats.missText?.includes('Unavailable'), 'Expected Unavailable row');
  assert.equal(eegStats.zeroBorderStyle, 'solid');
  assert.equal(eegStats.missBorderStyle, 'dashed');
  assert.match(eegStats.missBgImage, /linear-gradient/i);
  assert.ok(eegStats.templateCanvasW > 0, 'Shared template Three.js canvas should render');
  await saveShot('desktop_eeg_schematic.png');

  // 3. Topology view: distinct winding + H1 unit (NOT relative power).
  await evaluate("document.querySelector('[data-view=\"topology\"]').click()");
  await wait("document.querySelector('#nts-wp-legend-card')?.textContent.includes('Sensor topology')", 'topology legend update');
  const topoLegend = await evaluate("document.querySelector('#nts-wp-legend-card')?.textContent");
  assert.match(topoLegend, /winding/i);
  assert.match(topoLegend, /H1/i);
  assert.doesNotMatch(topoLegend, /relative power/i);

  // 4. Mapper view: non-spatial SVG rendered cleanly inside polished workspace.
  await evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
  await wait("document.querySelectorAll('.workspace-mapper-svg circle').length === 2", 'mapper svg nodes');
  const mapperLegend = await evaluate("document.querySelector('#nts-wp-legend-card')?.textContent");
  assert.match(mapperLegend, /Non-spatial/i);
  assert.match(mapperLegend, /window/i);
  await saveShot('desktop_mapper_nonspatial.png');

  // 5. Tablet (900x800) Connectome view: responsive rail + zero horizontal overflow.
  await call('Emulation.setDeviceMetricsOverride', { width: 900, height: 800, deviceScaleFactor: 1, mobile: false });
  await evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
  await wait("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome ready on tablet');
  await evaluate("window.__ntsPolish.refresh()");
  const tabletStats = await evaluate(`(() => ({
    tier: document.querySelector('main.workspace').dataset.wpViewportTier,
    overflowX: document.documentElement.scrollWidth > window.innerWidth,
    legend: document.querySelector('#nts-wp-legend-card')?.textContent,
    railTop: document.querySelector('.rail').getBoundingClientRect().top,
    vpTop: document.querySelector('.viewport').getBoundingClientRect().top,
  }))()`);
  assert.equal(tabletStats.tier, 'tablet');
  assert.equal(tabletStats.overflowX, false);
  assert.ok(tabletStats.railTop < tabletStats.vpTop, 'Tablet rail sits cleanly above viewport row');
  assert.match(tabletStats.legend, /Pearson r/i);
  await saveShot('tablet_connectome.png');

  // 6. Mobile (390x844) Anatomy + Emulated prefers-reduced-motion.
  await call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await evaluate("document.querySelector('[data-view=\"anatomy\"]').click(); window.__ntsPolish.refresh();");
  await wait("document.querySelector('main.workspace').dataset.wpViewportTier === 'mobile'", 'mobile tier');
  const mobileStats = await evaluate(`(() => {
    const firstRailBtn = document.querySelector('.rail button');
    return {
      tier: document.querySelector('main.workspace').dataset.wpViewportTier,
      reducedMotion: document.querySelector('main.workspace').dataset.wpReducedMotion,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
      railBtnHeight: Math.round(firstRailBtn.getBoundingClientRect().height),
      railTransitionDuration: getComputedStyle(firstRailBtn).transitionDuration,
    };
  })()`);
  assert.equal(mobileStats.tier, 'mobile');
  assert.equal(mobileStats.reducedMotion, 'true');
  assert.equal(mobileStats.overflowX, false);
  assert.ok(mobileStats.railBtnHeight >= 40, `Expected mobile touch height >=40px, got ${mobileStats.railBtnHeight}`);
  assert.equal(mobileStats.railTransitionDuration, '0s');
  await saveShot('mobile_anatomy.png');

  // 7. Clean teardown leaves #752 intact.
  const afterDestroy = await evaluate(`(() => {
    window.__ntsPolish.destroy();
    const ws = document.querySelector('main.workspace');
    return {
      hasPolishClass: ws.classList.contains('nts-workstation-polish'),
      hasLegendCard: Boolean(document.querySelector('#nts-wp-legend-card')),
      anatomyFramePresent: Boolean(document.querySelector('#anatomy-frame')),
    };
  })()`);
  assert.equal(afterDestroy.hasPolishClass, false);
  assert.equal(afterDestroy.hasLegendCard, false);
  assert.equal(afterDestroy.anatomyFramePresent, true);
  assert.deepEqual(runtimeErrors, [], 'Unexpected browser runtime errors: ' + runtimeErrors.join('; '));

  console.log('Real Chrome multi-viewport workstation_polish check passed cleanly.');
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
