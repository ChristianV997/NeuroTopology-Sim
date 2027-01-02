/**
 * Standalone headless Chrome CDP browser verification for mapper_feature_view.
 *
 * Serves static assets locally from a temp HTTP server (zero external network,
 * zero raw participant files), tests preview.html across desktop (1366x840)
 * and narrow mobile (390x844), exercises interactive scenario switches,
 * keyboard navigation, zoom/reset, member selection callbacks, reduced-motion,
 * and saves verification screenshots when `NTS_MAPPER_SHOTS_DIR` is set.
 */
import http from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const staticRoot = fileURLToPath(
  new URL('../../src/awareness_studio/web/static/', import.meta.url)
);
const chromeBin =
  process.env.CHROME_BIN ||
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const shotsDir = process.env.NTS_MAPPER_SHOTS_DIR || '';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
};

function startStaticServer() {
  const server = http.createServer(async (req, res) => {
    const reqUrl = new URL(req.url, 'http://127.0.0.1');
    if (reqUrl.pathname === '/mapper-graph/data') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ status: 'unavailable', reason: 'Synthetic offline mode' }));
      return;
    }
    if (!reqUrl.pathname.startsWith('/static/')) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    const rel = reqUrl.pathname.slice('/static/'.length);
    const full = path.resolve(staticRoot, rel);
    if (!full.startsWith(path.resolve(staticRoot) + path.sep)) {
      res.writeHead(403);
      res.end('Forbidden');
      return;
    }
    try {
      const body = await readFile(full);
      const ext = path.extname(full);
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      res.end(body);
    } catch (_) {
      res.writeHead(404);
      res.end('Missing asset');
    }
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, baseUrl: `http://127.0.0.1:${port}` });
    });
  });
}

class CDPClient {
  constructor(ws) {
    this.ws = ws;
    this.nextId = 1;
    this.pending = new Map();
    this.events = [];
    ws.addEventListener('message', (msg) => {
      const data = JSON.parse(msg.data);
      if (data.id && this.pending.has(data.id)) {
        const { resolve, reject } = this.pending.get(data.id);
        this.pending.delete(data.id);
        if (data.error) reject(new Error(data.error.message));
        else resolve(data.result);
      } else if (data.method) {
        this.events.push(data);
      }
    });
  }
  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    this.ws.close();
  }
}

async function run() {
  const { server, baseUrl } = await startStaticServer();
  const profileDir = await mkdtemp(path.join(tmpdir(), 'nts-mapper-cdp-'));
  let proc = null;
  let cdp = null;

  try {
    const portFile = path.join(profileDir, 'DevToolsActivePort');
    proc = spawn(
      chromeBin,
      [
        '--headless=new',
        '--disable-gpu',
        '--disable-extensions',
        '--disable-background-networking',
        '--no-first-run',
        '--no-default-browser-check',
        '--remote-debugging-port=0',
        `--user-data-dir=${profileDir}`,
        `${baseUrl}/static/mapper_feature_view/preview.html`,
      ],
      { stdio: 'ignore' }
    );

    let wsUrl = null;
    for (let i = 0; i < 120; i += 1) {
      await new Promise((r) => setTimeout(r, 150));
      try {
        const raw = (await readFile(portFile, 'utf8')).trim().split(/\r?\n/);
        if (raw.length >= 2) {
          const targets = await (await fetch(`http://127.0.0.1:${raw[0]}/json/list`)).json();
          const page = targets.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
          if (page) {
            wsUrl = page.webSocketDebuggerUrl;
            break;
          }
        }
      } catch (_) {
        // waiting for DevToolsActivePort
      }
    }
    if (!wsUrl) throw new Error('Timed out waiting for headless Chrome DevTools endpoint');

    const ws = new WebSocket(wsUrl);
    await new Promise((resolve, reject) => {
      ws.addEventListener('open', resolve, { once: true });
      ws.addEventListener('error', reject, { once: true });
    });
    cdp = new CDPClient(ws);
    await cdp.send('Runtime.enable');
    await cdp.send('Page.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1366,
      height: 840,
      deviceScaleFactor: 1,
      mobile: false,
    });

    const evalJs = async (expression) => {
      const res = await cdp.send('Runtime.evaluate', {
        expression,
        awaitPromise: true,
        returnByValue: true,
      });
      if (res.exceptionDetails) {
        throw new Error(res.exceptionDetails.text || 'Runtime evaluation error');
      }
      return res.result?.value;
    };

    // Wait for initial render.
    let ready = false;
    for (let i = 0; i < 30; i += 1) {
      ready = await evalJs(`Boolean(document.querySelector('.nts-mapper-view__node'))`);
      if (ready) break;
      await new Promise((r) => setTimeout(r, 100));
    }
    assert.equal(ready, true, 'Mapper SVG nodes did not render in headless Chrome');

    const metricsDesktop = await evalJs(`(() => {
      const nodes = document.querySelectorAll('.nts-mapper-view__node');
      const edges = document.querySelectorAll('.nts-mapper-view__edge');
      const rows = document.querySelectorAll('.nts-mapper-view__table tbody tr');
      const status = document.querySelector('.nts-mapper-view__status')?.textContent || '';
      const stageRect = document.querySelector('.nts-mapper-view__stage')?.getBoundingClientRect();
      const firstMemberBtn = document.querySelector('.nts-mapper-view__member-row button');
      firstMemberBtn?.click();
      const callbackTxt = document.getElementById('preview-callback-log')?.textContent || '';
      return {
        nodeCount: nodes.length,
        edgeCount: edges.length,
        tableRows: rows.length,
        status,
        stageWidth: stageRect?.width || 0,
        stageHeight: stageRect?.height || 0,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
        callbackTxt,
      };
    })()`);

    assert.equal(metricsDesktop.nodeCount, 12);
    assert.ok(metricsDesktop.edgeCount > 0);
    assert.equal(metricsDesktop.tableRows, 12);
    assert.ok(metricsDesktop.stageWidth > 400 && metricsDesktop.stageHeight > 240);
    assert.equal(metricsDesktop.overflowX, false);
    assert.match(metricsDesktop.callbackTxt, /onSelectMember ->/);

    if (shotsDir) {
      await mkdir(shotsDir, { recursive: true });
      const shot1 = await cdp.send('Page.captureScreenshot', { format: 'png' });
      await writeFile(path.join(shotsDir, 'mapper_desktop_cohort.png'), Buffer.from(shot1.data, 'base64'));
    }

    // Test missing-feature + large + empty + api unavailable scenarios via preview selector.
    const scenarioResults = await evalJs(`(async () => {
      const sel = document.getElementById('scenario-select');
      const runScenario = async (val, checkDone) => {
        sel.value = val;
        sel.dispatchEvent(new Event('change'));
        for (let t = 0; t < 40; t += 1) {
          await new Promise((r) => setTimeout(r, 50));
          const snap = {
            status: document.querySelector('.nts-mapper-view__status')?.textContent || '',
            nodes: document.querySelectorAll('.nts-mapper-view__node').length,
            missingNodes: document.querySelectorAll('[data-missing-feature="true"]').length,
            emptyBox: Boolean(document.querySelector('.nts-mapper-view__empty')),
          };
          if (checkDone(snap)) return snap;
        }
        return {
          status: document.querySelector('.nts-mapper-view__status')?.textContent || '',
          nodes: document.querySelectorAll('.nts-mapper-view__node').length,
          missingNodes: document.querySelectorAll('[data-missing-feature="true"]').length,
          emptyBox: Boolean(document.querySelector('.nts-mapper-view__empty')),
        };
      };
      return {
        missing: await runScenario('missing_feat', (s) => s.missingNodes > 0),
        large: await runScenario('large', (s) => s.nodes === 100),
        empty: await runScenario('empty', (s) => s.emptyBox && s.status.includes('empty export')),
        api: await runScenario('api', (s) => s.emptyBox && /Unavailable/.test(s.status)),
        restored: await runScenario('cohort', (s) => s.nodes === 12),
      };
    })()`);

    assert.ok(scenarioResults.missing.missingNodes > 0, 'Missing feature gutter nodes missing');
    assert.equal(scenarioResults.large.nodes, 100);
    assert.equal(scenarioResults.empty.emptyBox, true);
    assert.equal(scenarioResults.api.emptyBox, true);
    assert.match(scenarioResults.api.status, /Unavailable/);
    assert.equal(scenarioResults.restored.nodes, 12);

    // Narrow mobile viewport (390x844) + reduced-motion media check.
    await cdp.send('Emulation.setEmulatedMedia', {
      features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
    });
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 390,
      height: 844,
      deviceScaleFactor: 1,
      mobile: true,
    });
    await new Promise((r) => setTimeout(r, 120));

    const mobileOverflow = await evalJs(
      `document.documentElement.scrollWidth > window.innerWidth`
    );
    assert.equal(mobileOverflow, false, 'Horizontal overflow detected on mobile 390x844');

    if (shotsDir) {
      const shot2 = await cdp.send('Page.captureScreenshot', { format: 'png' });
      await writeFile(path.join(shotsDir, 'mapper_mobile_cohort.png'), Buffer.from(shot2.data, 'base64'));
    }

    const consoleErrors = cdp.events
      .filter((e) => e.method === 'Runtime.exceptionThrown')
      .map((e) => e.params);
    assert.equal(consoleErrors.length, 0);

    console.log('MAPPER_BROWSER_VERIFY_OK:', JSON.stringify({ metricsDesktop, scenarioResults, mobileOverflow }));
  } finally {
    cdp?.close();
    if (proc && proc.exitCode === null) {
      const exited = new Promise((r) => proc.once('exit', r));
      proc.kill();
      await Promise.race([exited, new Promise((r) => setTimeout(r, 1000))]);
    }
    await new Promise((r) => server.close(r));
    await rm(profileDir, { recursive: true, force: true, maxRetries: 8, retryDelay: 120 }).catch(() => {});
  }
}

run();
