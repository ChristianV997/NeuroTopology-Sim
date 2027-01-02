/**
 * Independent UX & visual-quality audit harness for the Unified 3D Atlas
 * workstation against the live FastAPI server and headless Chromium (CDP).
 *
 * Separate from Codex D's functional E2E harnesses and standalone Node previews:
 * captures screenshots across 1440x900, 1280x800, 900x800, 390x844, and 320x640
 * on real FastAPI routes using pinned local three@0.166.1 and synthetic fixtures.
 * Audits clipping, overflow, obscured controls, duplicate legends, long-label
 * legibility, blank viewport balance, pixel occupancy, selected-state
 * consistency, layer-to-legend parity, missing vs finite-zero rendering, and
 * non-spatial / provenance boundaries.
 *
 * Governance: HOLD / CONDITIONAL; scientific_pass=false;
 * asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
 */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';

export const AUDIT_VIEWPORTS = [
  { name: 'desktop_1440x900', width: 1440, height: 900, mobile: false, expectedTier: 'desktop' },
  { name: 'laptop_1280x800', width: 1280, height: 800, mobile: false, expectedTier: 'desktop' },
  { name: 'tablet_900x800', width: 900, height: 800, mobile: false, expectedTier: 'tablet' },
  { name: 'mobile_390x844', width: 390, height: 844, mobile: true, expectedTier: 'mobile' },
  { name: 'narrow_320x640', width: 320, height: 640, mobile: true, expectedTier: 'mobile' },
];

const MIME_BY_EXT = {
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.wasm': 'application/wasm',
  '.json': 'application/json; charset=utf-8',
};

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

export function parseArgs(argv) {
  const opts = {
    baseUrl: '',
    browserBin: '',
    threeRoot: '',
    surface: 'integrated_as_shipped',
    mode: 'layout_5vp',
    fixtureMode: 'populated',
    reportOut: '',
    screenshotsDir: '',
  };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--base-url') opts.baseUrl = argv[++i] || '';
    else if (k === '--browser-bin') opts.browserBin = argv[++i] || '';
    else if (k === '--three-root') opts.threeRoot = argv[++i] || '';
    else if (k === '--surface') opts.surface = argv[++i] || 'integrated_as_shipped';
    else if (k === '--mode') opts.mode = argv[++i] || 'layout_5vp';
    else if (k === '--fixture-mode') opts.fixtureMode = argv[++i] || 'populated';
    else if (k === '--report-out') opts.reportOut = argv[++i] || '';
    else if (k === '--screenshots-dir') opts.screenshotsDir = argv[++i] || '';
  }
  return opts;
}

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

async function resolveThreeFile(threeRoot, urlStr) {
  const u = new URL(urlStr);
  const rel = u.pathname.slice('/npm/three@0.166.1/'.length);
  const norm = path.posix.normalize(rel);
  if (!norm || norm.startsWith('..') || path.posix.isAbsolute(norm)) {
    throw new Error(`Invalid pinned Three.js asset path: ${urlStr}`);
  }
  const base = path.resolve(threeRoot);
  const full = path.resolve(base, ...norm.split('/'));
  if (!full.startsWith(base + path.sep)) {
    throw new Error(`Invalid pinned Three.js asset path: ${urlStr}`);
  }
  return {
    bytes: await readFile(full),
    mime: MIME_BY_EXT[path.extname(full)] || 'application/octet-stream',
  };
}

async function launchChrome(browserBin, profileDir) {
  const args = [
    '--headless=new',
    '--remote-debugging-port=0',
    `--user-data-dir=${profileDir}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-networking',
    '--disable-component-update',
    '--disable-dev-shm-usage',
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--window-size=1440,900',
    'about:blank',
  ];
  if (process.platform === 'linux') args.push('--no-sandbox');
  const child = spawn(browserBin, args, { stdio: ['ignore', 'ignore', 'pipe'] });
  const wsUrl = await new Promise((resolve, reject) => {
    let stderr = '';
    const timer = setTimeout(() => reject(new Error(`Chrome DevTools timeout: ${stderr}`)), 25000);
    const onErr = err => { clearTimeout(timer); reject(err); };
    const onExit = code => { clearTimeout(timer); reject(new Error(`Chrome exited ${code}: ${stderr}`)); };
    child.once('error', onErr);
    child.once('exit', onExit);
    child.stderr.on('data', chunk => {
      stderr = (stderr + chunk.toString('utf8')).slice(-8192);
      const match = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
      if (match) {
        clearTimeout(timer);
        child.removeListener('error', onErr);
        child.removeListener('exit', onExit);
        resolve(match[1]);
      }
    });
  });
  const parsed = new URL(wsUrl);
  const targets = await (await fetch(`http://${parsed.host}/json/list`)).json();
  const pageTarget = targets.find(t => t.type === 'page') || targets[0];
  if (!pageTarget?.webSocketDebuggerUrl) throw new Error('No inspectable Chromium page target');
  return { child, pageWsUrl: pageTarget.webSocketDebuggerUrl };
}

async function connectCdp(pageWsUrl, threeRoot) {
  const ws = new WebSocket(pageWsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  let seq = 0;
  const pending = new Map();
  const routes = [];
  const runtimeErrors = [];
  const consoleErrors = [];
  const localThreeServed = new Set();
  const externalRequestsBlocked = new Set();
  const externalRequestsAllowed = new Set();

  const call = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`CDP timeout on ${method}`));
    }, 30000);
    pending.set(id, { resolve, reject, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });

  ws.addEventListener('message', async ev => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id);
      clearTimeout(p.timer);
      if (msg.error) p.reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else p.resolve(msg.result);
      return;
    }
    if (msg.method === 'Runtime.exceptionThrown') {
      const d = msg.params?.exceptionDetails;
      runtimeErrors.push(d?.exception?.description || d?.text || 'Unknown exception');
    } else if (msg.method === 'Log.entryAdded') {
      const e = msg.params?.entry;
      if (e?.level === 'error') consoleErrors.push(`${e.source}: ${e.text} (${e.url || 'no-url'})`);
    } else if (msg.method === 'Fetch.requestPaused') {
      const { requestId, request } = msg.params;
      const url = request?.url || '';
      try {
        for (let i = routes.length - 1; i >= 0; i--) {
          const r = routes[i];
          if (!r.matches(url)) continue;
          if (r.once) routes.splice(i, 1);
          if (r.action === 'fulfill') {
            await call('Fetch.fulfillRequest', {
              requestId,
              responseCode: r.status || 200,
              responseHeaders: [
                { name: 'Content-Type', value: r.contentType || 'application/json; charset=utf-8' },
                { name: 'Cache-Control', value: 'no-store' },
              ],
              body: Buffer.from(typeof r.body === 'string' ? r.body : JSON.stringify(r.body), 'utf8').toString('base64'),
            });
            return;
          }
        }
        if (isPinnedThreeCdn(url)) {
          const asset = await resolveThreeFile(threeRoot, url);
          localThreeServed.add(url);
          await call('Fetch.fulfillRequest', {
            requestId,
            responseCode: 200,
            responseHeaders: [
              { name: 'Content-Type', value: asset.mime },
              { name: 'Access-Control-Allow-Origin', value: '*' },
            ],
            body: asset.bytes.toString('base64'),
          });
          return;
        }
        if (isLoopback(url)) {
          await call('Fetch.continueRequest', { requestId });
          return;
        }
        externalRequestsBlocked.add(url);
        await call('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' });
      } catch {
        if (!isLoopback(url)) externalRequestsBlocked.add(url);
        try { await call('Fetch.failRequest', { requestId, errorReason: 'Failed' }); } catch {}
      }
    }
  });

  await call('Page.enable');
  await call('Runtime.enable');
  await call('Log.enable');
  await call('Fetch.enable', { patterns: [{ urlPattern: '*' }] });

  const evaluate = async expression => {
    const res = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (res.exceptionDetails) {
      throw new Error(`JS exception: ${res.exceptionDetails.exception?.description || res.exceptionDetails.text}`);
    }
    return res.result?.value;
  };

  const waitFor = async (predicate, label, timeoutMs = 35000) => {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (await evaluate(`Boolean((() => (${predicate}))())`)) return;
      await sleep(80);
    }
    const diag = await evaluate(`({
      status: document.querySelector('#status')?.textContent || '',
      detail: document.querySelector('#frame-detail')?.textContent || '',
      label: document.querySelector('#frame-label')?.textContent || '',
      msg: document.querySelector('#frame-message')?.textContent || '',
      ready: document.documentElement?.dataset?.atlasControlsReady || '',
    })`);
    throw new Error(`Timed out waiting for: ${label}; diag=${JSON.stringify(diag)}`);
  };

  const setViewport = vp => call('Emulation.setDeviceMetricsOverride', {
    width: vp.width,
    height: vp.height,
    deviceScaleFactor: 1,
    mobile: vp.mobile,
  });

  const captureShot = async (dir, name) => {
    if (!dir) return null;
    await mkdir(dir, { recursive: true });
    const res = await call('Page.captureScreenshot', { format: 'png' });
    const out = path.join(dir, name);
    await writeFile(out, Buffer.from(res.data, 'base64'));
    return out;
  };

  return {
    call,
    evaluate,
    waitFor,
    setViewport,
    captureShot,
    addRoute: rule => routes.push(rule),
    clearRoutes: () => { routes.length = 0; },
    runtimeErrors,
    consoleErrors,
    localThreeServed,
    externalRequestsBlocked,
    externalRequestsAllowed,
    close: () => ws.close(),
  };
}

const PRESERVE_DRAWING_BUFFER_SCRIPT = `(() => {
  const orig = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function(type, attrs, ...rest) {
    if (typeof type === 'string' && /webgl/i.test(type)) {
      return orig.call(this, type, { ...(attrs || {}), preserveDrawingBuffer: true }, ...rest);
    }
    return orig.call(this, type, attrs, ...rest);
  };
})();`;

const VISUAL_PROBE_EXPR = `(() => {
  const visible = el => {
    if (!el || el.hidden) return false;
    const det = el.closest('details');
    if (det && !det.open && !el.closest('summary')) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0.5 && r.height > 0.5;
  };

  const ws = document.querySelector('main.workspace');
  const rail = document.querySelector('.rail');
  const vp = document.querySelector('.viewport');
  const frames = document.querySelector('.frames');
  const insp = document.querySelector('.inspector');

  const docOverflowX = document.documentElement.scrollWidth - window.innerWidth;
  const vpOverflowX = vp ? vp.scrollWidth - vp.clientWidth : 0;
  const inspOverflowX = insp ? insp.scrollWidth - insp.clientWidth : 0;

  // Clipping audit across visible headings, rail buttons, toolbar, footer, inspector controls, rows, and legends.
  const clipped = [];
  const checkEls = document.querySelectorAll(
    '.top h1, .top a, .rail button, .viewport-bar button, #frame-label, #frame-detail, ' +
    '#status, #selection, .inspector h2, .inspector label, .inspector button, .inspector select, ' +
    '.inspector summary, .measure-row, .measure-row span, .measure-row b, ' +
    '#nts-wp-legend-card, #nts-wp-legend-card dt, #nts-wp-legend-card dd, #nts-wp-legend-card p, ' +
    '#atlas-scientific-inspector .sv-kv-row, #atlas-scientific-inspector .sv-kv-value, ' +
    '.workspace-mapper-panel h2, .workspace-mapper-panel p, .research-panel h2, .research-panel .sv-panel-title'
  );
  for (const el of checkEls) {
    if (!visible(el)) continue;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    let anc = el.parentElement;
    let clippedByAnc = null;
    while (anc && anc !== document.body && anc !== document.documentElement) {
      const acs = getComputedStyle(anc);
      if (['auto', 'scroll'].includes(acs.overflowX)) break;
      if (['hidden', 'clip'].includes(acs.overflowX)) {
        const ar = anc.getBoundingClientRect();
        if (r.right > ar.right + 2 || r.left < ar.left - 2) {
          clippedByAnc = anc.tagName.toLowerCase() + (anc.id ? '#' + anc.id : '.' + [...anc.classList].join('.'));
          break;
        }
      }
      anc = anc.parentElement;
    }
    const selfTrunc = cs.overflowX === 'hidden' && cs.textOverflow !== 'ellipsis' && el.scrollWidth > el.clientWidth + 3;
    const offscreen = r.right > window.innerWidth + 2 && !el.closest('.rail');
    if (clippedByAnc || selfTrunc || offscreen) {
      clipped.push({
        selector: el.tagName.toLowerCase() + (el.id ? '#' + el.id : '.' + [...el.classList].join('.')),
        text: (el.textContent || '').trim().slice(0, 60),
        reason: clippedByAnc ? ('anc_clip(' + clippedByAnc + ')') : (selfTrunc ? 'self_overflow_hidden' : 'offscreen_right'),
        rectW: Math.round(r.width),
        scrollW: Math.round(el.scrollWidth),
        clientW: Math.round(el.clientWidth),
      });
    }
  }

  // Sibling overlap check inside measurement rows & sci_viz kv rows.
  const overlappingPairs = [];
  for (const row of document.querySelectorAll('.measure-row, #atlas-scientific-inspector .sv-kv-row, .nts-wp-prov-grid')) {
    if (!visible(row)) continue;
    if (row.classList.contains('nts-wp-prov-grid')) continue;
    const kids = [...row.children].filter(visible);
    if (kids.length >= 2) {
      const a = kids[0].getBoundingClientRect();
      const b = kids[1].getBoundingClientRect();
      if (a.height > 0 && b.height > 0 && a.top < b.bottom - 2 && b.top < a.bottom - 2 && a.right > b.left + 1) {
        overlappingPairs.push({
          left: kids[0].textContent.trim().slice(0, 32),
          right: kids[1].textContent.trim().slice(0, 32),
          overlapPx: Math.round(a.right - b.left),
        });
      }
    }
  }

  // Check visible interactive controls for pointer obstruction inside their own scroll viewport.
  const obscured = [];
  for (const el of document.querySelectorAll('.top a, .rail button, .viewport-bar button, .inspector select, .inspector input, .inspector button')) {
    if (!visible(el) || el.disabled) continue;
    const r = el.getBoundingClientRect();
    if (r.top < 0 || r.bottom > window.innerHeight || r.left < 0 || r.right > window.innerWidth) continue;
    const container = el.closest('.rail, .inspector, .workspace-mapper-panel, .research-panel');
    if (container) {
      const cr = container.getBoundingClientRect();
      if (r.top < cr.top + 1 || r.bottom > cr.bottom - 1 || r.left < cr.left + 1 || r.right > cr.right - 1) continue;
    }
    const cx = Math.min(window.innerWidth - 1, Math.max(1, r.left + r.width / 2));
    const cy = Math.min(window.innerHeight - 1, Math.max(1, r.top + r.height / 2));
    const hit = document.elementFromPoint(cx, cy);
    if (hit && hit !== el && !el.contains(hit) && !hit.contains(el)) {
      obscured.push({
        target: el.id || (el.textContent || '').trim().slice(0, 40),
        hitBy: hit.tagName.toLowerCase() + (hit.id ? '#' + hit.id : '.' + [...hit.classList].join('.')),
      });
    }
  }

  // Duplicate legend / lock-badge / provenance visibility check.
  const visColorRamps = [...document.querySelectorAll('#legend, #atlas-scientific-inspector .sv-color-ramp, #atlas-scientific-inspector .sv-corr-ramp, .nts-wp-corr-bar')].filter(visible);
  const visLockBadges = [...document.querySelectorAll('#atlas-scientific-inspector .sv-badge--lock')].filter(visible);
  const visHeaderLockBadges = [...document.querySelectorAll('#atlas-scientific-inspector .sv-inspector-header .sv-badge--lock')].filter(visible);
  const pressedViews = [...document.querySelectorAll('.rail button[aria-pressed="true"]')].map(b => b.dataset.view || b.dataset.researchView);

  const framesRect = frames ? frames.getBoundingClientRect() : null;
  const vpRect = vp ? vp.getBoundingClientRect() : null;
  const wsRect = ws ? ws.getBoundingClientRect() : null;
  const inspRect = insp ? insp.getBoundingClientRect() : null;
  const activeCanvas = [...document.querySelectorAll('#reference-scene canvas, #template-scene canvas, #connectome-scene canvas')].find(visible)
    || (!document.querySelector('#data-frame')?.hidden ? document.querySelector('#data-frame')?.contentDocument?.querySelector('canvas') : null);
  const activeSvg = [...document.querySelectorAll('#native-sensor-scene svg, .workspace-mapper-panel svg')].find(visible);
  let visualFillRatio = null;
  let renderedNonBgRatio = null;
  if (framesRect && framesRect.width > 0 && framesRect.height > 0) {
    const visualEl = activeCanvas || activeSvg;
    if (visualEl) {
      const vr = visualEl.getBoundingClientRect();
      visualFillRatio = Number(((vr.width * vr.height) / (framesRect.width * framesRect.height)).toFixed(3));
    }
  }
  if (activeCanvas && activeCanvas.width > 0 && activeCanvas.height > 0) {
    try {
      const off = document.createElement('canvas');
      off.width = 96; off.height = 72;
      const octx = off.getContext('2d', { willReadFrequently: true });
      octx.drawImage(activeCanvas, 0, 0, 96, 72);
      const data = octx.getImageData(0, 0, 96, 72).data;
      const bgR = data[0], bgG = data[1], bgB = data[2];
      let nonBg = 0;
      for (let i = 0; i < data.length; i += 4) {
        if (Math.abs(data[i] - bgR) + Math.abs(data[i + 1] - bgG) + Math.abs(data[i + 2] - bgB) > 20) nonBg++;
      }
      renderedNonBgRatio = Number((nonBg / (96 * 72)).toFixed(3));
    } catch {
      renderedNonBgRatio = null;
    }
  }

  // Check whether provenance/scientific inspector is actually visible inside the first fold on desktop.
  const sciInspEl = document.querySelector('#atlas-scientific-inspector');
  const polishCardEl = document.querySelector('#nts-wp-legend-card');
  const sciInspAboveFold = sciInspEl && visible(sciInspEl) ? sciInspEl.getBoundingClientRect().top < window.innerHeight : false;
  const polishCardAboveFold = polishCardEl && visible(polishCardEl) ? polishCardEl.getBoundingClientRect().top < window.innerHeight : false;

  const measureRows = [...document.querySelectorAll('#measurements .measure-row')].map(r => ({
    text: r.textContent.trim(),
    valueState: r.dataset.valueState || null,
    borderStyle: getComputedStyle(r).borderTopStyle,
    bgImg: getComputedStyle(r).backgroundImage,
  }));

  return {
    viewport: { innerW: window.innerWidth, innerH: window.innerHeight },
    tier: ws?.dataset?.wpViewportTier || null,
    docOverflowX: Math.round(docOverflowX),
    vpOverflowX: Math.round(vpOverflowX),
    inspOverflowX: Math.round(inspOverflowX),
    railW: rail ? Math.round(rail.getBoundingClientRect().width) : 0,
    vpRect: vpRect ? { w: Math.round(vpRect.width), h: Math.round(vpRect.height), xRatio: wsRect?.width ? Number((vpRect.width / wsRect.width).toFixed(3)) : null } : null,
    framesRect: framesRect ? { w: Math.round(framesRect.width), h: Math.round(framesRect.height) } : null,
    inspRect: inspRect && visible(insp) ? { w: Math.round(inspRect.width), h: Math.round(inspRect.height) } : null,
    pressedViews,
    inspectorTitle: document.querySelector('#inspector-title')?.textContent?.trim() || '',
    frameLabel: document.querySelector('#frame-label')?.textContent?.trim() || '',
    frameDetail: document.querySelector('#frame-detail')?.textContent?.trim() || '',
    statusText: document.querySelector('#status')?.textContent?.trim() || '',
    selectionText: document.querySelector('#selection')?.textContent?.trim() || '',
    legendVisible: visible(document.querySelector('#legend')),
    legendAttr: document.querySelector('#legend')?.dataset?.wpEegLegend || null,
    polishCardText: polishCardEl && visible(polishCardEl) ? polishCardEl.textContent.trim() : null,
    sciInspAboveFold,
    polishCardAboveFold,
    anatomyContextStatus: document.querySelector('#anatomy-context-status')?.textContent?.trim() || null,
    anatomyRegState: document.querySelector('#anatomy-registration-state')?.textContent?.trim() || null,
    categoryControlsVisible: visible(document.querySelector('#category-controls')),
    eegCheckboxChecked: document.querySelector('[data-template-layer="eeg"]')?.checked ?? null,
    visibleRamps: visColorRamps.map(el => el.id || el.className),
    visibleLockBadges: visLockBadges.length,
    visibleHeaderLockBadges: visHeaderLockBadges.length,
    visualFillRatio,
    renderedNonBgRatio,
    measureRows,
    clipped,
    overlappingPairs,
    obscured,
  };
})()`;

async function mountWorkstationPolishInPage(cdp) {
  await cdp.evaluate(`(async () => {
    if (!document.querySelector('link[href*="workstation_polish.css"]')) {
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = '/static/workstation_polish/workstation_polish.css';
      document.head.append(link);
      await new Promise((res, rej) => { link.onload = res; link.onerror = rej; });
    }
    if (!window.__ntsAuditPolish) {
      const mod = await import('/static/workstation_polish/workstation_polish.mjs');
      window.__ntsAuditPolish = mod.mountWorkstationPolish(document.querySelector('main.workspace'));
    }
    window.__ntsAuditPolish.refresh();
  })()`);
  await sleep(60);
}

function recordIssue(issues, { id, severity, owner, component, summary, evidence, repro }) {
  if (!issues.some(x => x.id === id)) {
    issues.push({ id, severity, owner, component, summary, evidence, repro });
  }
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.baseUrl || !opts.browserBin || !opts.threeRoot) {
    throw new Error('--base-url, --browser-bin, and --three-root are required');
  }
  if (!['integrated_as_shipped', 'integrated_with_polish'].includes(opts.surface)) {
    throw new Error(`Unsupported --surface ${opts.surface}`);
  }
  const baseUrl = opts.baseUrl.replace(/\/+$/, '');
  const polishSurface = opts.surface === 'integrated_with_polish';
  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-visual-audit-'));
  let chrome = null;
  let cdp = null;

  const report = {
    schema_version: 'nts-visual-quality-audit/v1',
    surface: opts.surface,
    mode: opts.mode,
    fixtureMode: opts.fixtureMode,
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
    checks: {},
    viewportMatrix: [],
    issues: [],
    screenshots: [],
    environment: {
      platform: `${process.platform}-${process.arch}`,
      nodeVersion: process.version,
      browserBin: opts.browserBin,
      browserProduct: null,
      browserVersion: null,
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

  async function recordCheck(name, fn) {
    const t0 = Date.now();
    try {
      const detail = await fn();
      report.checks[name] = { status: 'PASS', durationMs: Date.now() - t0, detail };
    } catch (err) {
      report.checks[name] = { status: 'FAIL', durationMs: Date.now() - t0, detail: err?.stack || String(err) };
    }
  }

  try {
    const launched = await launchChrome(opts.browserBin, profileDir);
    chrome = launched.child;
    cdp = await connectCdp(launched.pageWsUrl, opts.threeRoot);
    await cdp.call('Page.addScriptToEvaluateOnNewDocument', { source: PRESERVE_DRAWING_BUFFER_SCRIPT });

    const ver = await cdp.call('Browser.getVersion');
    const parts = String(ver?.product || '').split('/');
    report.environment.browserProduct = parts[0] || ver?.product || null;
    report.environment.browserVersion = parts[1] || null;

    await cdp.setViewport(AUDIT_VIEWPORTS[0]);
    await cdp.call('Page.navigate', { url: `${baseUrl}/static/unified_spatial.html` });
    await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'atlas ready', 45000);

    const glInfo = await cdp.evaluate(`(() => {
      const c = document.createElement('canvas');
      const gl = c.getContext('webgl2') || c.getContext('webgl');
      if (!gl) return null;
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    })()`);
    report.environment.webglRenderer = glInfo;
    report.environment.softwareRendering = Boolean(glInfo && /swiftshader|llvmpipe|software|subzero/i.test(glInfo));

    if (opts.mode === 'unavailable') {
      await recordCheck('unavailable_states_across_views_and_narrow_320', async () => {
        if (polishSurface) await mountWorkstationPolishInPage(cdp);
        await cdp.waitFor("Boolean(document.querySelector('#reference-scene canvas')?.width > 0) && document.querySelector('#part-select').options.length > 10", 'reference ready under missing exports', 45000);
        const snapAnat = await cdp.evaluate(VISUAL_PROBE_EXPR);
        const shotAnat = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_unavail_anatomy_1440.png`);
        if (shotAnat) report.screenshots.push(shotAnat);

        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await cdp.waitFor("/unavailable/i.test(document.querySelector('#status').textContent)", 'EEG abstention visible', 25000);
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        const snapEeg = await cdp.evaluate(VISUAL_PROBE_EXPR);
        assert.equal(snapEeg.docOverflowX <= 0, true);
        assert.equal(snapEeg.measureRows.some(r => /\b0(\.0+)?\b/.test(r.text)), false, 'Unavailable EEG must never coerce to 0');
        const shotEeg = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_unavail_eeg_1440.png`);
        if (shotEeg) report.screenshots.push(shotEeg);
        if (snapEeg.legendVisible) {
          recordIssue(report.issues, {
            id: 'NTS-VIS-COLORBAR-SHOWN-WHEN-EEG-UNAVAILABLE',
            severity: 'medium',
            owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
            component: polishSurface ? 'workstation_polish.mjs' : 'unified_spatial.mjs',
            summary: 'Relative-power colorbar #legend stays visible in 02 EEG field even when the view status is Unavailable and no EEG data is rendered.',
            evidence: `status="${snapEeg.statusText}"; legendVisible=${snapEeg.legendVisible}`,
            repro: 'Open 02 EEG field with missing/unavailable exports at 1440x900.',
          });
        }

        await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
        await cdp.waitFor("['unavailable', 'No valid labeled connectome'].some(k => document.querySelector('#status').textContent.includes(k))", 'Connectome abstention visible', 25000);
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        const snapConn = await cdp.evaluate(VISUAL_PROBE_EXPR);
        assert.equal(snapConn.renderedNonBgRatio === null || snapConn.renderedNonBgRatio === 0, true);

        await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
        await cdp.waitFor("!document.querySelector('#workspace-mapper-panel').hidden", 'Mapper unavailable visible', 20000);
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        const snapMap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        assert.equal(snapMap.clipped.length, 0, `Unavailable Mapper clipped: ${JSON.stringify(snapMap.clipped)}`);

        await cdp.setViewport(AUDIT_VIEWPORTS[4]);
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        await sleep(80);
        const snapNarrow = await cdp.evaluate(VISUAL_PROBE_EXPR);
        assert.equal(snapNarrow.docOverflowX <= 0, true, `320x640 unavailable overflowed: ${snapNarrow.docOverflowX}`);
        const shotNarrow = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_unavail_mapper_320.png`);
        if (shotNarrow) report.screenshots.push(shotNarrow);
        assert.equal(snapEeg.legendVisible, false, `EEG colorbar visible during unavailable state (${opts.surface})`);

        return `anatPx=${snapAnat.renderedNonBgRatio}; eeg="${snapEeg.statusText}"; conn="${snapConn.statusText}"`;
      });
    } else if (opts.mode === 'layout_5vp') {
      await recordCheck('five_viewport_geometry_clipping_overflow_and_balance', async () => {
        await cdp.waitFor("Boolean(document.querySelector('#reference-scene canvas')?.width > 0) && document.querySelector('#part-select').options.length > 10", 'reference ready', 45000);
        if (polishSurface) await mountWorkstationPolishInPage(cdp);

        // Audit all 5 viewports on Anatomy first
        for (const vp of AUDIT_VIEWPORTS) {
          await cdp.setViewport(vp);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(100);
          await cdp.evaluate("(() => { const s = document.querySelector('#part-select'); if (s.options.length > 1) { s.selectedIndex = 1; s.dispatchEvent(new Event('change', { bubbles: true })); } })()");
          await sleep(100);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          const probe = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'anatomy', vpName: vp.name, width: vp.width, height: vp.height, ...probe });
          const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_anatomy_${vp.name}.png`);
          if (shot) report.screenshots.push(shot);

          if (vp.width >= 1200 && probe.vpRect && probe.vpRect.xRatio !== null && probe.vpRect.xRatio < 0.52) {
            recordIssue(report.issues, {
              id: `NTS-VIS-SMALL-VIEWPORT-${vp.name}`,
              severity: 'high',
              owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
              component: polishSurface ? 'workstation_polish.css' : 'workspace_layout/layout.css',
              summary: `Desktop 3D viewport occupies <52% of workspace width at ${vp.name}.`,
              evidence: `xRatio=${probe.vpRect.xRatio} (${probe.vpRect.w}px)`,
              repro: `Open Anatomy at ${vp.width}x${vp.height}.`,
            });
          }
          if (vp.width === 900 && !polishSurface && probe.vpRect && probe.vpRect.w < 500) {
            recordIssue(report.issues, {
              id: 'NTS-VIS-758-TABLET-900-NARROW-VIEWPORT',
              severity: 'medium',
              owner: 'Codex A (#752 / #758)',
              component: 'workspace_layout/layout.css',
              summary: 'At 900x800, layout.css keeps the 3-column desktop rail above max-width:850px while unified_spatial.css expects tablet <=950px, squeezing the 3D viewport below 500px.',
              evidence: `viewport=${probe.vpRect.w}x${probe.vpRect.h}, railW=${probe.railW}, inspW=${probe.inspRect?.w || 0}`,
              repro: 'Open /static/unified_spatial.html at 900x800 without workstation_polish.',
            });
          }
          if (probe.renderedNonBgRatio !== null && probe.renderedNonBgRatio < 0.03) {
            recordIssue(report.issues, {
              id: `NTS-VIS-BLANK-VIEWPORT-ANATOMY-${vp.name}`,
              severity: 'high',
              owner: 'Codex A (#752 / #758)',
              component: 'unified_reference_scene.mjs',
              summary: `Reference anatomy occupies <3% non-background pixels at ${vp.name}.`,
              evidence: `renderedNonBgRatio=${probe.renderedNonBgRatio}`,
              repro: `Open Anatomy at ${vp.width}x${vp.height}.`,
            });
          }
        }

        // Sweep EEG (template), Topology (native SVG), Connectome, Mapper, and Scientific Panels at 1440x900, 1280x800, 900x800, 390x844, 320x640
        for (const vp of AUDIT_VIEWPORTS) {
          await cdp.setViewport(vp);

          await cdp.evaluate("(() => { document.querySelector('[data-view=\"eeg\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
          await cdp.waitFor("document.querySelector('#status').textContent.includes('Template display ready') && Boolean(document.querySelector('#template-scene canvas')?.width > 0)", 'EEG template ready', 35000);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(100);
          const eegProbe = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'eeg_template', vpName: vp.name, width: vp.width, height: vp.height, ...eegProbe });
          if (['desktop_1440x900', 'laptop_1280x800', 'tablet_900x800', 'mobile_390x844', 'narrow_320x640'].includes(vp.name)) {
            const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_eeg_template_${vp.name}.png`);
            if (shot) report.screenshots.push(shot);
          }

          await cdp.evaluate("(() => { document.querySelector('[data-view=\"topology\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'native'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
          await cdp.waitFor("Boolean(document.querySelector('#native-sensor-scene svg'))", 'Topology SVG ready', 25000);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(80);
          const topoProbe = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'topology_native', vpName: vp.name, width: vp.width, height: vp.height, ...topoProbe });
          if (['desktop_1440x900', 'mobile_390x844', 'narrow_320x640'].includes(vp.name)) {
            const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_topology_native_${vp.name}.png`);
            if (shot) report.screenshots.push(shot);
          }

          await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
          await cdp.waitFor("!document.querySelector('#data-frame').hidden && document.querySelector('#status').textContent.includes('Dataset view ready')", 'Connectome ready', 30000);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(100);
          const connProbe = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'connectome', vpName: vp.name, width: vp.width, height: vp.height, ...connProbe });
          if (['desktop_1440x900', 'tablet_900x800', 'narrow_320x640'].includes(vp.name)) {
            const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_connectome_${vp.name}.png`);
            if (shot) report.screenshots.push(shot);
          }

          await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
          await cdp.waitFor("!document.querySelector('#workspace-mapper-panel').hidden && document.querySelectorAll('.workspace-mapper-svg circle').length >= 2", 'Mapper ready', 20000);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(80);
          const mapProbe = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'mapper', vpName: vp.name, width: vp.width, height: vp.height, ...mapProbe });
          if (['desktop_1440x900', 'narrow_320x640'].includes(vp.name)) {
            const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_mapper_${vp.name}.png`);
            if (shot) report.screenshots.push(shot);
          }
          assert.equal(await cdp.evaluate("document.querySelector('#reference-scene').hidden && document.querySelector('#template-scene').hidden && document.querySelector('#connectome-scene').hidden"), true, 'Spatial canvases must remain hidden inside non-spatial Mapper');

          // Audit 07 Scientific panels overflow & clipping at desktop 1280x800 and narrow 320x640
          if (['laptop_1280x800', 'narrow_320x640'].includes(vp.name)) {
            await cdp.evaluate("document.querySelector('[data-research-view=\"measurements\"]').click()");
            await cdp.waitFor("!document.querySelector('#research-panel').hidden && document.querySelector('#research-panel .sv-suite') !== null", 'Scientific panels rendered', 15000);
            if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
            await sleep(80);
            const sciProbe = await cdp.evaluate(VISUAL_PROBE_EXPR);
            report.viewportMatrix.push({ view: 'scientific_panels', vpName: vp.name, width: vp.width, height: vp.height, ...sciProbe });
            const sciShot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_sci_panels_${vp.name}.png`);
            if (sciShot) report.screenshots.push(sciShot);
            await cdp.evaluate("Array.from(document.querySelectorAll('#research-panel button')).find(b => b.textContent === 'Return to visualization').click()");
            await cdp.waitFor("document.querySelector('#research-panel').hidden", 'Return from scientific panels', 15000);
          }
        }

        for (const m of report.viewportMatrix) {
          if (m.docOverflowX > 0) {
            recordIssue(report.issues, {
              id: `NTS-VIS-OVERFLOW-${m.view}-${m.vpName}`,
              severity: 'high',
              owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
              component: polishSurface ? 'workstation_polish.css' : 'unified_spatial.css / layout.css',
              summary: `Horizontal overflow (${m.docOverflowX}px) in ${m.view} at ${m.vpName}.`,
              evidence: `docOverflowX=${m.docOverflowX}`,
              repro: `Open ${m.view} at ${m.width}x${m.height}.`,
            });
          }
          if (m.clipped.length > 0) {
            recordIssue(report.issues, {
              id: `NTS-VIS-CLIPPED-${m.view}-${m.vpName}`,
              severity: 'medium',
              owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
              component: m.clipped[0].selector,
              summary: `Clipped element(s) in ${m.view} at ${m.vpName}: ${m.clipped.map(c => c.text || c.selector).join(', ')}`,
              evidence: JSON.stringify(m.clipped),
              repro: `Open ${m.view} at ${m.width}x${m.height}.`,
            });
          }
          if (m.obscured.length > 0) {
            recordIssue(report.issues, {
              id: `NTS-VIS-OBSCURED-${m.view}-${m.vpName}`,
              severity: 'high',
              owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
              component: 'layout / stacking',
              summary: `Obscured interactive control(s) in ${m.view} at ${m.vpName}.`,
              evidence: JSON.stringify(m.obscured),
              repro: `Open ${m.view} at ${m.width}x${m.height}.`,
            });
          }
        }

        const blocking = report.issues.filter(x => x.severity === 'high' || x.id.startsWith('NTS-VIS-CLIPPED') || x.id.startsWith('NTS-VIS-758-TABLET'));
        assert.deepEqual(blocking, [], `Layout/clipping/obscured UX defects: ${JSON.stringify(blocking)}`);
        return `Audited ${report.viewportMatrix.length} real FastAPI viewport-view frames across 5 viewports cleanly.`;
      });
    } else if (opts.mode === 'semantic_and_layers') {
      await recordCheck('anatomy_footer_inspector_hierarchy_and_selection', async () => {
        await cdp.waitFor("Boolean(document.querySelector('#reference-scene canvas')?.width > 0) && document.querySelector('#part-select').options.length > 10", 'anatomy ready', 45000);
        if (polishSurface) await mountWorkstationPolishInPage(cdp);
        await sleep(250);
        const snap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        if (!polishSurface && snap.frameDetail === 'Loading reference anatomy…') {
          recordIssue(report.issues, {
            id: 'NTS-VIS-758-ANATOMY-FOOTER-STALE',
            severity: 'low',
            owner: 'Codex A (#752 / #758)',
            component: 'unified_spatial.mjs',
            summary: 'Footer #frame-detail stays stuck on "Loading reference anatomy…" after native reference anatomy finishes loading.',
            evidence: `frameDetail="${snap.frameDetail}"`,
            repro: 'Load /static/unified_spatial.html and inspect #frame-detail.',
          });
        }
        if (!polishSurface && snap.categoryControlsVisible) {
          recordIssue(report.issues, {
            id: 'NTS-VIS-758-UNPOLISHED-GROUPS-DOMINATE-INSPECTOR',
            severity: 'medium',
            owner: 'Codex A / #761 Integration',
            component: 'unified_spatial.html / unified_spatial.mjs',
            summary: 'Workstation polish (#761/#770) is unwired on integrated head; 10 expanded Structure groups checkboxes push Provenance & Scientific Inspector below the fold on 1440x900.',
            evidence: `categoryControlsVisible=${snap.categoryControlsVisible}; sciInspAboveFold=${snap.sciInspAboveFold}`,
            repro: 'Open /static/unified_spatial.html at 1440x900.',
          });
        }
        assert.notEqual(snap.frameDetail, 'Loading reference anatomy…', `Stale Anatomy footer: "${snap.frameDetail}"`);
        if (polishSurface) {
          assert.equal(snap.categoryControlsVisible, false, 'Structure groups should start collapsed in polish mode');
          assert.equal(snap.polishCardAboveFold, true, 'Polish provenance/legend card must appear cleanly without scrolling past checkbox list');
        } else {
          assert.equal(snap.categoryControlsVisible, false, 'Integrated shell leaves Structure groups expanded before provenance');
        }
        return `frameDetail="${snap.frameDetail}"; catVisible=${snap.categoryControlsVisible}`;
      });

      await recordCheck('default_eeg_honest_synthetic_provenance', async () => {
        await cdp.evaluate("document.querySelector('[data-view=\"eeg\"]').click()");
        await sleep(350);
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        const snap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_eeg_native_default_1440.png`);
        if (shot) report.screenshots.push(shot);
        if (/Source unavailable/i.test(snap.statusText)) {
          recordIssue(report.issues, {
            id: 'NTS-VIS-758-DEFAULT-EEG-REJECTS-SYNTHETIC',
            severity: 'high',
            owner: 'Codex B / #752 (#758)',
            component: 'unified_native_sensor_scene.mjs',
            summary: 'Default 02 EEG field (Native sensor plane) renders "Unavailable: Source unavailable." for honest synthetic fixtures.',
            evidence: `statusText="${snap.statusText}"`,
            repro: 'Open 02 EEG field with synthetic spatial_artifact.source.',
          });
        }
        assert.equal(/Source unavailable/i.test(snap.statusText), false, `Default native EEG rejected honest synthetic source: "${snap.statusText}"`);
        return `status="${snap.statusText}"`;
      });

      await recordCheck('layer_legend_parity_duplicate_ramps_and_missing_vs_zero', async () => {
        await cdp.evaluate("(() => { document.querySelector('[data-view=\"anatomy\"]').click(); const s = document.querySelector('#part-select'); if (s.options.length > 1) { s.selectedIndex = 1; s.dispatchEvent(new Event('change', { bubbles: true })); } })()");
        await sleep(80);
        await cdp.evaluate("(() => { document.querySelector('[data-view=\"eeg\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
        await cdp.waitFor("document.querySelector('#status').textContent.includes('Template display ready')", 'EEG template ready', 30000);
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');

        const eegSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        assert.deepEqual(eegSnap.pressedViews, ['eeg']);
        assert.equal(eegSnap.selectionText, '', 'Selection must clear when leaving Anatomy');
        assert.ok(eegSnap.measureRows.some(r => r.text.includes('0.000')), 'Finite 0.000 row must remain visible');
        assert.ok(eegSnap.measureRows.some(r => r.text.includes('Unavailable') && !/\b0(\.0+)?\b/.test(r.text)), 'Unavailable row must never display 0');
        assert.ok(eegSnap.visibleRamps.length <= 1, `Duplicate visible ramps: ${JSON.stringify(eegSnap.visibleRamps)}`);
        if (polishSurface) {
          assert.ok(eegSnap.measureRows.some(r => r.valueState === 'zero' && r.borderStyle === 'solid'));
          assert.ok(eegSnap.measureRows.some(r => r.valueState === 'missing' && r.borderStyle === 'dashed' && /linear-gradient/i.test(r.bgImg)));
          assert.equal(eegSnap.visibleHeaderLockBadges, 0, 'Duplicate inspector header lock badge must be hidden when workstation_polish is mounted');
        }

        // Uncheck EEG in 02 EEG template with Topology checked -> relative-power scale must hide
        await cdp.evaluate("(() => { const t = document.querySelector('[data-template-layer=\"topology\"]'); if (!t.checked) t.click(); const e = document.querySelector('[data-template-layer=\"eeg\"]'); if (e.checked) e.click(); })()");
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        await sleep(100);
        const uncheckedSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        if (uncheckedSnap.legendVisible) {
          recordIssue(report.issues, {
            id: 'NTS-VIS-LEGEND-SHOWN-WHEN-EEG-UNCHECKED',
            severity: 'medium',
            owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
            component: polishSurface ? 'workstation_polish.mjs' : 'unified_spatial.mjs',
            summary: '#legend color bar stays visible after unchecking EEG field inside 02 EEG template mode.',
            evidence: `legendVisible=${uncheckedSnap.legendVisible}`,
            repro: 'In 02 EEG field -> Schematic template projection -> check Topology, uncheck EEG field.',
          });
        }
        assert.equal(uncheckedSnap.legendVisible, false, '#legend must hide when EEG layer is unchecked');

        // Enable EEG in 04 Topology template -> relative-power scale must appear
        await cdp.evaluate("(() => { document.querySelector('[data-view=\"topology\"]').click(); const d = document.querySelector('#sensor-display'); if (d.value !== 'template') { d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); } })()");
        await cdp.waitFor("document.querySelector('#status').textContent.includes('Template display ready')", 'Topology template ready', 25000);
        await cdp.evaluate("(() => { const e = document.querySelector('[data-template-layer=\"eeg\"]'); if (!e.checked) e.click(); })()");
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        await sleep(100);
        const topoWithEegSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        if (!topoWithEegSnap.legendVisible) {
          recordIssue(report.issues, {
            id: 'NTS-VIS-LEGEND-HIDDEN-WHEN-EEG-CHECKED-IN-TOPOLOGY',
            severity: 'medium',
            owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
            component: polishSurface ? 'workstation_polish.mjs' : 'unified_spatial.mjs',
            summary: '#legend color bar stays hidden inside 04 Topology (template) even when EEG field is enabled.',
            evidence: `legendVisible=${topoWithEegSnap.legendVisible}`,
            repro: 'In 04 Topology -> Schematic template projection -> check EEG field.',
          });
        }
        assert.equal(topoWithEegSnap.legendVisible, true, '#legend must show when EEG layer is enabled inside Topology');

        // All-missing beta must abstain
        await cdp.evaluate("(() => { const s = document.querySelector('#subject'); s.value = 'sub-02'; s.dispatchEvent(new Event('change', { bubbles: true })); const c = document.querySelector('#condition'); c.value = 'awake'; c.dispatchEvent(new Event('change', { bubbles: true })); const b = document.querySelector('#band'); b.value = 'beta'; b.dispatchEvent(new Event('change', { bubbles: true })); })()");
        if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
        await sleep(100);
        const missSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
        if (/Template display ready/i.test(missSnap.statusText)) {
          recordIssue(report.issues, {
            id: 'NTS-VIS-TEMPLATE-ALL-MISSING-READY-CLAIM',
            severity: 'medium',
            owner: 'Codex A (#752 / #758)',
            component: 'unified_template_layers.mjs',
            summary: 'Template scene claims "Template display ready; not source localization." when all zones lack selected band beta.',
            evidence: `statusText="${missSnap.statusText}"`,
            repro: 'Select sub-02, awake, beta in Schematic template projection.',
          });
        }
        assert.equal(/Template display ready/i.test(missSnap.statusText), false, 'All-missing beta must not claim ready');
        return 'Legend parity, missing vs 0.000, duplicate ramps, and all-missing abstention verified.';
      });
    } else if (opts.mode === 'long_labels') {
      await recordCheck('long_label_stress_desktop_and_narrow', async () => {
        await cdp.waitFor("document.documentElement?.dataset.atlasControlsReady === 'true'", 'ready for long label stress', 45000);
        if (polishSurface) await mountWorkstationPolishInPage(cdp);

        for (const vp of [AUDIT_VIEWPORTS[1], AUDIT_VIEWPORTS[4]]) {
          await cdp.setViewport(vp);
          await cdp.evaluate("(() => { document.querySelector('[data-view=\"eeg\"]').click(); const d = document.querySelector('#sensor-display'); d.value = 'template'; d.dispatchEvent(new Event('change', { bubbles: true })); })()");
          await cdp.waitFor("document.querySelector('#status').textContent.includes('Template display ready')", 'EEG ready long labels', 30000);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(100);
          const eegSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'long_eeg', vpName: vp.name, width: vp.width, height: vp.height, ...eegSnap });

          await cdp.evaluate("document.querySelector('[data-view=\"connectome\"]').click()");
          await cdp.waitFor("!document.querySelector('#data-frame').hidden && document.querySelector('#status').textContent.includes('Dataset view ready')", 'Connectome ready long labels', 25000);
          await cdp.evaluate("(() => { const p = document.querySelector('#parcel'); if (p && p.options.length > 1) { p.selectedIndex = 1; p.dispatchEvent(new Event('change', { bubbles: true })); } })()");
          await sleep(120);
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          const connSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'long_connectome', vpName: vp.name, width: vp.width, height: vp.height, ...connSnap });
          const connShot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_long_connectome_${vp.name}.png`);
          if (connShot) report.screenshots.push(connShot);

          await cdp.evaluate("document.querySelector('[data-view=\"mapper\"]').click()");
          await cdp.waitFor("!document.querySelector('#workspace-mapper-panel').hidden", 'Mapper ready long labels', 20000);
          await cdp.evaluate("(() => { const n = document.querySelector('#workspace-mapper-node'); if (n && n.options.length > 0) { n.selectedIndex = 0; n.dispatchEvent(new Event('change', { bubbles: true })); } })()");
          if (polishSurface) await cdp.evaluate('window.__ntsAuditPolish?.refresh()');
          await sleep(100);
          const mapSnap = await cdp.evaluate(VISUAL_PROBE_EXPR);
          report.viewportMatrix.push({ view: 'long_mapper', vpName: vp.name, width: vp.width, height: vp.height, ...mapSnap });
          const shot = await cdp.captureShot(opts.screenshotsDir, `${opts.surface}_long_labels_${vp.name}.png`);
          if (shot) report.screenshots.push(shot);

          for (const snap of [eegSnap, connSnap, mapSnap]) {
            assert.equal(snap.docOverflowX <= 0, true, `Long label overflowed horizontally at ${vp.name}: ${snap.docOverflowX}`);
            assert.deepEqual(snap.overlappingPairs, [], `Long label row overlap at ${vp.name}: ${JSON.stringify(snap.overlappingPairs)}`);
            if (snap.clipped.length > 0) {
              recordIssue(report.issues, {
                id: `NTS-VIS-LONG-LABEL-CLIP-${vp.name}`,
                severity: 'medium',
                owner: polishSurface ? '#761/#770' : 'Codex A (#752 / #758)',
                component: snap.clipped[0].selector,
                summary: `Long label clipped at ${vp.name}: ${snap.clipped.map(c => c.text).join(', ')}`,
                evidence: JSON.stringify(snap.clipped),
                repro: `Load long_labels fixture at ${vp.width}x${vp.height}.`,
              });
            }
            assert.deepEqual(snap.clipped, [], `Long label clipped at ${vp.name}: ${JSON.stringify(snap.clipped)}`);
          }
        }
        return 'Long unbroken identifiers across EEG, Connectome, and Mapper wrapped/contained cleanly without clipping or overlap at 1280x800 and 320x640.';
      });
    } else {
      throw new Error(`Unsupported --mode ${opts.mode}`);
    }

    await recordCheck('zero_unexpected_runtime_or_console_errors', async () => {
      assert.deepEqual(cdp.runtimeErrors, [], `Unexpected runtime errors: ${JSON.stringify(cdp.runtimeErrors)}`);
      const unexpectedConsole = cdp.consoleErrors.filter(l => !l.includes('status of 503') && !l.includes('status of 500'));
      assert.deepEqual(unexpectedConsole, [], `Unexpected console errors: ${JSON.stringify(unexpectedConsole)}`);
      return `runtime=${cdp.runtimeErrors.length}; console=${unexpectedConsole.length}`;
    });

    report.runtimeErrors = cdp.runtimeErrors;
    report.consoleErrors = cdp.consoleErrors;
    report.localThreeServed = [...cdp.localThreeServed].sort();
    report.externalRequestsBlocked = [...cdp.externalRequestsBlocked].sort();
    report.externalRequestsAllowed = [...cdp.externalRequestsAllowed].sort();
  } finally {
    cdp?.close();
    if (chrome && chrome.pid) {
      const exited = new Promise(r => chrome.once('exit', r));
      chrome.kill();
      await Promise.race([exited, sleep(3000)]);
    }
    await rm(profileDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }).catch(() => {});
    if (opts.reportOut) {
      await mkdir(path.dirname(opts.reportOut), { recursive: true });
      await writeFile(opts.reportOut, JSON.stringify(report, null, 2), 'utf8');
    }
  }

  const failedCount = Object.values(report.checks).filter(c => c.status !== 'PASS').length;
  process.stdout.write(JSON.stringify({
    surface: report.surface,
    mode: report.mode,
    fixtureMode: report.fixtureMode,
    checksPassed: Object.values(report.checks).filter(c => c.status === 'PASS').length,
    checksFailed: failedCount,
    issueCount: report.issues.length,
    screenshotCount: report.screenshots.length,
    externalAllowed: report.externalRequestsAllowed.length,
  }) + '\n');
  if (failedCount > 0) {
    process.stderr.write(`Visual audit failures (${opts.surface}/${opts.mode}): ${JSON.stringify(report.issues, null, 2)}\n`);
    process.exitCode = 1;
  }
}

const isCli = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
if (isCli) {
  run().catch(err => {
    process.stderr.write(`${err?.stack || err}\n`);
    process.exit(1);
  });
}
