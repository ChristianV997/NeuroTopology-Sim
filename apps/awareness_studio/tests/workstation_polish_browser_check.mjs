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

// Synthetic fixtures aligned with #752 (7bde247d) contracts, preserving finite 0.000 vs null missingness.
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
const topology = { wind: tri.map((_, i) => (i % 2 ? 1 : -1)), h1: [[0.1, 0.5]], per_window: [{ window: 0, start_s: 0 }] };
const vf = {
  status: 'available',
  source: 'tools/export_cohort_vortex_field_data.py + synthetic fixture',
  coords,
  tri,
  n_channels: 20,
  n_subjects: 1,
  subjects: [{ id: 'eeg-fixture', conditions: { awake: topology, sedated: topology } }],
  cohort_average: { awake: avg, sedated: avg },
};
const cc = {
  pitnn_cohort_spatial_artifact: {
    status: 'available',
    source: 'tools/stream_pitnn_cohort_ds005620.py --export-spatial',
    subject_count: 1,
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
    if (!/^[a-zA-Z0-9_./-]+$/.test(rel) || rel.split('/').includes('..')) { res.writeHead(404).end(); return; }
    try {
      const bytes = await readFile(path.join(threeRoot, rel));
      res.setHeader('Content-Type', rel.endsWith('.wasm') ? 'application/wasm' : rel.endsWith('.js') ? 'text/javascript' : 'application/octet-stream');
      return res.end(bytes);
    } catch {
      res.writeHead(404).end();
      return;
    }
  }
  if (!url.pathname.startsWith('/static/')) { res.writeHead(404).end(); return; }
  const rel = decodeURIComponent(url.pathname.slice(8));
  if (!/^[a-zA-Z0-9_./-]+$/.test(rel) || rel.split('/').includes('..')) { res.writeHead(400).end(); return; }
  try {
    let bytes = await readFile(path.join(staticRoot, rel));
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
      '--window-size=1440,900',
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
  const measureLayout = () => evaluate(`(() => {
    const ws = document.querySelector('main.workspace');
    const vp = ws.querySelector('.viewport');
    const insp = ws.querySelector('.inspector');
    const rail = ws.querySelector('.rail');
    const vpR = vp.getBoundingClientRect();
    const inspR = insp.getBoundingClientRect();
    const railR = rail.getBoundingClientRect();
    const outOfBounds = [];
    for (const el of ws.querySelectorAll('.viewport-bar button, .inspector select, .inspector button')) {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[hidden], .nts-wp-collapsed')) continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      if (r.right > window.innerWidth + 1 || r.left < -1) {
        outOfBounds.push(el.id || el.textContent?.trim().slice(0, 24) || el.tagName);
      }
    }
    return {
      innerWidth: window.innerWidth,
      innerHeight: window.innerHeight,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
      vpWidth: Math.round(vpR.width),
      vpHeight: Math.round(vpR.height),
      inspectorWidth: Math.round(inspR.width),
      railTop: Math.round(railR.top),
      vpTop: Math.round(vpR.top),
      outOfBounds,
    };
  })()`);

  await call('Runtime.enable');
  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await call('Page.navigate', { url: 'http://127.0.0.1:' + server.address().port + '/static/unified_spatial.html' });

  await wait("document.documentElement?.dataset?.atlasControlsReady === 'true' && document.querySelector('#part-select')?.options.length > 10", 'baseline controls ready');
  await wait("!document.querySelector('#reference-scene').hidden && document.querySelector('#reference-scene canvas')?.width > 0", 'reference anatomy canvas ready');

  // Capture BEFORE baseline metrics & screenshots prior to mounting workstation_polish.
  const before1440 = await measureLayout();
  await saveShot('before_desktop_1440x900.png');
  await call('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  const before1280 = await measureLayout();
  await saveShot('before_desktop_1280x800.png');
  await call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  const beforeMobile = await measureLayout();
  await saveShot('before_mobile_390x844.png');

  await call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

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

  // 1. Desktop 1440x900 Anatomy: generous viewport, collapsed groups, selection highlight, provenance/reg, resizer & Inspector collapse.
  await evaluate("const s = document.querySelector('#part-select'); s.selectedIndex = 1; s.dispatchEvent(new Event('change'));");
  await wait("document.querySelector('#selection')?.dataset.hasSelection === 'true'", 'anatomy selection highlight');
  await wait("Boolean(document.querySelector('#atlas-scientific-inspector')?.textContent.includes('Selected Entity'))", 'scientific inspector populated');
  const after1440Anatomy = await measureLayout();
  const desktopAnatomy = await evaluate(`(() => {
    const ws = document.querySelector('main.workspace');
    const catBtn = ws.querySelector('button[data-wp-section="structure-groups"]');
    const resizer = ws.querySelector('.nts-wp-resizer');
    const legend = document.querySelector('#legend');
    const lockBadge = document.querySelector('#atlas-scientific-inspector .sv-inspector-header .sv-badge--lock');
    return {
      tier: ws.dataset.wpViewportTier,
      catExpanded: catBtn?.getAttribute('aria-expanded'),
      catControlsDisplay: getComputedStyle(document.querySelector('#category-controls')).display,
      catMeta: catBtn?.querySelector('.nts-wp-disclosure-meta')?.textContent,
      legendCardText: document.querySelector('#nts-wp-legend-card')?.textContent || '',
      eegScaleAttr: legend?.dataset.wpEegLegend,
      eegScaleDisplay: legend ? getComputedStyle(legend).display : null,
      resizerRole: resizer?.getAttribute('role'),
      resizerDisplay: resizer ? getComputedStyle(resizer).display : null,
      duplicateLockDisplay: lockBadge ? getComputedStyle(lockBadge).display : 'none',
    };
  })()`);
  assert.equal(desktopAnatomy.tier, 'desktop');
  assert.ok(after1440Anatomy.vpWidth >= 900, `Expected desktop viewport width >=900, got ${after1440Anatomy.vpWidth}`);
  assert.ok(after1440Anatomy.vpHeight >= 720, `Expected desktop viewport height >=720, got ${after1440Anatomy.vpHeight}`);
  assert.equal(after1440Anatomy.overflowX, false);
  assert.deepEqual(after1440Anatomy.outOfBounds, []);
  assert.equal(desktopAnatomy.catExpanded, 'false');
  assert.equal(desktopAnatomy.catControlsDisplay, 'none', 'Collapsed Structure groups must visually hide checkboxes');
  assert.match(desktopAnatomy.legendCardText, /Reference anatomy/i);
  assert.match(desktopAnatomy.legendCardText, /Reference mesh index/i);
  assert.equal(desktopAnatomy.eegScaleAttr, 'hidden');
  assert.equal(desktopAnatomy.eegScaleDisplay, 'none');
  assert.equal(desktopAnatomy.resizerRole, 'separator');
  assert.notEqual(desktopAnatomy.resizerDisplay, 'none');
  assert.equal(desktopAnatomy.duplicateLockDisplay, 'none');
  await saveShot('after_desktop_1440x900_anatomy.png');

  // Keyboard resize on #nts-wp-resizer + host Inspector collapse compatibility.
  const widthBeforeResize = after1440Anatomy.inspectorWidth;
  await evaluate("const r = document.querySelector('.nts-wp-resizer'); r.focus(); r.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }));");
  const widthAfterExpand = (await measureLayout()).inspectorWidth;
  assert.ok(widthAfterExpand >= widthBeforeResize + 12, `Expected ArrowLeft to widen inspector (${widthBeforeResize} -> ${widthAfterExpand})`);
  await evaluate("document.querySelector('.nts-wp-resizer').dispatchEvent(new KeyboardEvent('keydown', { key: '0', bubbles: true }));");

  const collapsedMetrics = await evaluate(`(() => {
    const btn = [...document.querySelectorAll('.viewport-bar button')].find((b) => b.textContent.includes('Inspector'));
    btn.click();
    const ws = document.querySelector('main.workspace');
    const resizer = ws.querySelector('.nts-wp-resizer');
    const metrics = {
      closedClass: ws.classList.contains('workspace-inspector-closed'),
      resizerHiddenAttr: resizer?.getAttribute('aria-hidden'),
      resizerDisplay: resizer ? getComputedStyle(resizer).display : null,
      expandedVpWidth: Math.round(ws.querySelector('.viewport').getBoundingClientRect().width),
    };
    btn.click();
    return metrics;
  })()`);
  assert.equal(collapsedMetrics.closedClass, true);
  assert.equal(collapsedMetrics.resizerHiddenAttr, 'true');
  assert.equal(collapsedMetrics.resizerDisplay, 'none');
  assert.ok(collapsedMetrics.expandedVpWidth > after1440Anatomy.vpWidth + 150, 'Closing Inspector must expand viewport width cleanly');

  // 2. Native EEG -> Template EEG -> Layer-driven EEG scale toggle across views.
  await evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
  await wait("document.querySelector('#status').textContent.includes('Native sensor display ready') && document.querySelector('#native-sensor-scene svg') && document.querySelectorAll('#measurements .measure-row').length >= 3", 'native EEG ready');
  const nativeEeg = await evaluate(`(() => {
    const rows = [...document.querySelectorAll('#measurements .measure-row')];
    const zeroRow = rows.find((r) => r.dataset.valueState === 'zero');
    const missRow = rows.find((r) => r.dataset.valueState === 'missing');
    const legend = document.querySelector('#legend');
    return {
      cardText: document.querySelector('#nts-wp-legend-card')?.textContent || '',
      legendVisible: legend?.dataset.wpEegLegend,
      legendDisplay: legend ? getComputedStyle(legend).display : null,
      scaleMode: legend?.dataset.wpScaleMode,
      zeroText: zeroRow?.textContent || '',
      missText: missRow?.textContent || '',
      zeroBorder: zeroRow ? getComputedStyle(zeroRow).borderTopStyle : null,
      missBorder: missRow ? getComputedStyle(missRow).borderTopStyle : null,
      missHatch: missRow ? getComputedStyle(missRow).backgroundImage : '',
    };
  })()`);
  assert.match(nativeEeg.cardText, /Native-space data/i);
  assert.match(nativeEeg.cardText, /relative power/i);
  assert.equal(nativeEeg.legendVisible, 'visible');
  assert.notEqual(nativeEeg.legendDisplay, 'none');
  assert.equal(nativeEeg.scaleMode, 'native-hsl');
  assert.ok(nativeEeg.zeroText.includes('0.000'));
  assert.ok(nativeEeg.missText.includes('Unavailable'));
  assert.equal(nativeEeg.zeroBorder, 'solid');
  assert.equal(nativeEeg.missBorder, 'dashed');
  assert.match(nativeEeg.missHatch, /linear-gradient/i);
  await saveShot('after_desktop_1440x900_eeg_native.png');

  // Switch EEG display to Template fsaverage5 & check schematic banner + layer-driven toggle.
  await evaluate("const sd = document.querySelector('#sensor-display'); sd.value = 'template'; sd.dispatchEvent(new Event('change'));");
  await wait("document.querySelector('#template-scene canvas')?.width > 0 && !document.querySelector('#template-layers').hidden", 'template EEG canvas ready');
  const templateEeg = await evaluate(`(() => {
    const legend = document.querySelector('#legend');
    return {
      cardText: document.querySelector('#nts-wp-legend-card')?.textContent || '',
      legendVisible: legend?.dataset.wpEegLegend,
      scaleMode: legend?.dataset.wpScaleMode,
      templateCanvasW: document.querySelector('#template-scene canvas')?.width || 0,
    };
  })()`);
  assert.match(templateEeg.cardText, /Schematic template/i);
  assert.match(templateEeg.cardText, /not source localization/i);
  assert.equal(templateEeg.legendVisible, 'visible');
  assert.equal(templateEeg.scaleMode, 'template-ramp');
  assert.ok(templateEeg.templateCanvasW > 0);
  await saveShot('after_desktop_1440x900_eeg_template.png');

  // Layer-driven A: uncheck EEG template layer while in EEG view -> EEG scale hides.
  await evaluate("const c = document.querySelector('#template-layers [data-template-layer=\"eeg\"]'); c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); window.__ntsPolish.refresh();");
  const eegUnchecked = await evaluate("({ vis: document.querySelector('#legend')?.dataset.wpEegLegend, disp: getComputedStyle(document.querySelector('#legend')).display })");
  assert.equal(eegUnchecked.vis, 'hidden');
  assert.equal(eegUnchecked.disp, 'none');

  // Layer-driven B: Topology view with EEG layer checked -> EEG scale MUST appear even on Topology!
  await evaluate("document.querySelector('[data-view=\"topology\"]').click()");
  await wait("document.querySelector('#template-layers [data-template-layer=\"eeg\"]') && document.querySelector('#nts-wp-legend-card')?.textContent.includes('winding')", 'topology template ready');
  await evaluate("const e = document.querySelector('#template-layers [data-template-layer=\"eeg\"]'); e.checked = true; e.dispatchEvent(new Event('change', { bubbles: true })); window.__ntsPolish.refresh();");
  const topoWithEeg = await evaluate(`({
    vis: document.querySelector('#legend')?.dataset.wpEegLegend,
    disp: getComputedStyle(document.querySelector('#legend')).display,
    cardText: document.querySelector('#nts-wp-legend-card')?.textContent || '',
  })`);
  assert.equal(topoWithEeg.vis, 'visible');
  assert.notEqual(topoWithEeg.disp, 'none');
  assert.match(topoWithEeg.cardText, /relative power/i);
  assert.match(topoWithEeg.cardText, /winding/i);

  // 3. Non-spatial Mapper view.
  await evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
  await wait("document.querySelectorAll('.workspace-mapper-svg circle').length === 2", 'mapper svg nodes');
  const mapperMetrics = await measureLayout();
  const mapperCard = await evaluate("({ card: document.querySelector('#nts-wp-legend-card')?.textContent || '', legendVis: document.querySelector('#legend')?.dataset.wpEegLegend })");
  assert.match(mapperCard.card, /Non-spatial Mapper/i);
  assert.match(mapperCard.card, /window/i);
  assert.equal(mapperCard.legendVis, 'hidden');
  assert.equal(mapperMetrics.overflowX, false);
  assert.deepEqual(mapperMetrics.outOfBounds, []);
  await saveShot('after_desktop_1440x900_mapper.png');

  // 4. Desktop 1280x800 Connectome view: Native-space data, Pearson r, duplicate ramp suppressed, zero clipping.
  await call('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  await evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
  await wait("document.querySelector('#status')?.textContent.includes('Dataset view ready')", 'connectome ready at 1280x800');
  await evaluate("const p = document.querySelector('#parcel'); if (p && p.options.length > 1) { p.selectedIndex = 1; p.dispatchEvent(new Event('change')); } window.__ntsPolish.refresh();");
  const after1280Connectome = await measureLayout();
  const connectomeInfo = await evaluate(`(() => {
    const corrRamp = document.querySelector('#atlas-scientific-inspector .sv-corr-ramp');
    return {
      cardText: document.querySelector('#nts-wp-legend-card')?.textContent || '',
      dupCorrDisplay: corrRamp ? getComputedStyle(corrRamp).display : 'none',
    };
  })()`);
  assert.ok(after1280Connectome.vpWidth >= 740, `Expected 1280x800 viewport width >=740, got ${after1280Connectome.vpWidth}`);
  assert.ok(after1280Connectome.vpHeight >= 560, `Expected 1280x800 viewport height >=560, got ${after1280Connectome.vpHeight}`);
  assert.equal(after1280Connectome.overflowX, false);
  assert.deepEqual(after1280Connectome.outOfBounds, []);
  assert.match(connectomeInfo.cardText, /Native-space data/i);
  assert.match(connectomeInfo.cardText, /Pearson r/i);
  assert.equal(connectomeInfo.dupCorrDisplay, 'none');
  await saveShot('after_desktop_1280x800_connectome.png');

  // 5. Tablet 900x800: rail stays horizontal above viewport (no min-width:851px regression), resizer hidden, zero clipping.
  await call('Emulation.setDeviceMetricsOverride', { width: 900, height: 800, deviceScaleFactor: 1, mobile: false });
  await evaluate("window.__ntsPolish.refresh()");
  const tabletMetrics = await measureLayout();
  const tabletExtras = await evaluate(`({
    tier: document.querySelector('main.workspace').dataset.wpViewportTier,
    resizerDisp: getComputedStyle(document.querySelector('.nts-wp-resizer')).display,
  })`);
  assert.equal(tabletExtras.tier, 'tablet');
  assert.equal(tabletExtras.resizerDisp, 'none');
  assert.equal(tabletMetrics.overflowX, false);
  assert.deepEqual(tabletMetrics.outOfBounds, []);
  assert.ok(tabletMetrics.railTop < tabletMetrics.vpTop, `Tablet rail (${tabletMetrics.railTop}) must sit above viewport (${tabletMetrics.vpTop})`);
  await saveShot('after_tablet_900x800.png');

  // 6. Narrow Mobile 390x844 Anatomy + prefers-reduced-motion.
  await call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await evaluate("document.querySelector('[data-view=\"anatomy\"]').click(); window.__ntsPolish.refresh();");
  await wait("document.querySelector('main.workspace').dataset.wpViewportTier === 'mobile' && !document.querySelector('#reference-scene').hidden && document.querySelector('#frame-label')?.textContent.includes('Reference anatomy')", 'mobile anatomy tier');
  const mobileMetrics = await measureLayout();
  const mobileExtras = await evaluate(`(() => {
    const firstRailBtn = document.querySelector('.rail button');
    return {
      reducedMotion: document.querySelector('main.workspace').dataset.wpReducedMotion,
      railBtnHeight: Math.round(firstRailBtn.getBoundingClientRect().height),
      railTransitionDuration: getComputedStyle(firstRailBtn).transitionDuration,
    };
  })()`);
  assert.equal(mobileMetrics.overflowX, false);
  assert.deepEqual(mobileMetrics.outOfBounds, []);
  assert.equal(mobileExtras.reducedMotion, 'true');
  assert.ok(mobileExtras.railBtnHeight >= 40, `Expected mobile touch height >=40px, got ${mobileExtras.railBtnHeight}`);
  assert.equal(mobileExtras.railTransitionDuration, '0s');
  await saveShot('after_mobile_390x844.png');

  // 7. Clean teardown leaves #752 intact.
  const afterDestroy = await evaluate(`(() => {
    window.__ntsPolish.destroy();
    const ws = document.querySelector('main.workspace');
    return {
      hasPolishClass: ws.classList.contains('nts-workstation-polish'),
      hasLegendCard: Boolean(document.querySelector('#nts-wp-legend-card')),
      hasResizer: Boolean(document.querySelector('.nts-wp-resizer')),
      eegLegendAttr: document.querySelector('#legend')?.dataset.wpEegLegend ?? null,
      referenceScenePresent: Boolean(document.querySelector('#reference-scene')),
    };
  })()`);
  assert.equal(afterDestroy.hasPolishClass, false);
  assert.equal(afterDestroy.hasLegendCard, false);
  assert.equal(afterDestroy.hasResizer, false);
  assert.equal(afterDestroy.eegLegendAttr, null);
  assert.equal(afterDestroy.referenceScenePresent, true);
  assert.deepEqual(runtimeErrors, [], 'Unexpected browser runtime errors: ' + runtimeErrors.join('; '));

  console.log(JSON.stringify({
    status: 'PASS',
    before: { '1440x900': before1440, '1280x800': before1280, '390x844': beforeMobile },
    after: {
      '1440x900_anatomy': after1440Anatomy,
      '1440x900_mapper': mapperMetrics,
      '1280x800_connectome': after1280Connectome,
      '900x800_tablet': tabletMetrics,
      '390x844_mobile': mobileMetrics,
    },
    resizerWidths: { before: widthBeforeResize, afterArrowLeft: widthAfterExpand, collapsedViewportW: collapsedMetrics.expandedVpWidth },
  }));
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
