// Optional offline smoke test. Requires Node with built-in WebSocket and CHROME_BIN.
import http from 'node:http';
import { spawn } from 'node:child_process';
import { readFile, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const root = fileURLToPath(new URL('../src/awareness_studio/web/static/', import.meta.url));
if (!process.env.CHROME_BIN || !globalThis.WebSocket) {
  throw new Error('Set CHROME_BIN and use Node with built-in WebSocket support');
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const overview = {schema_version:'command-center-overview/v2', health:{status:'ok', backend:'bm25',
  tools_enabled:false, auth_enabled:false}, data_mode:'unavailable',
  command_center_status:{ok:true, data_mode:'unavailable', real_results:{status:'unavailable'}},
  command_center_registry:{}, research_ops:{simulations:[],artifact_groups:[],command_center_payloads:[],guardrails:[]},
  recent_runs:[], visualizers:[], integrations:{airtable:{api_key_set:false,base_id_set:false},linear_configured:false}};
const workflow = {schema_version:'nts-research-workflow-ui/v1',standing:'HOLD / CONDITIONAL',
  scientific_pass:false,asankhata_firewall_intact:true,numerical_mode:'DIAGNOSTIC_FLOAT_ONLY',
  stages:[{id:'prepare',label:'Prepare',description:'Inputs'},{id:'compare',label:'Compare',description:'Splits'},
    {id:'review',label:'Review',description:'Outputs'}],
  lanes:[{id:'bundle',label:'Input bundle',kind:'workflow',stage:'prepare',status:'CODE_PRESENT',description:'Inspect inputs',requirements:[]},
    {id:'matched',label:'Matched comparison',kind:'workflow',stage:'compare',status:'NOT_IN_CHECKOUT',description:'Inspect folds',requirements:[]},
    {id:'report',label:'Report',kind:'workflow',stage:'review',status:'CODE_PRESENT',description:'Inspect reports',requirements:[]}],gates:[]};
let workflowRequests = 0;
const server = http.createServer(async (req, res) => {
  const pathname = new URL(req.url, 'http://localhost').pathname;
  try {
    if (pathname === '/command-center' || pathname === '/') {
      res.setHeader('Content-Type','text/html'); return res.end(await readFile(path.join(root,'command_center.html')));
    }
    if (pathname.startsWith('/static/') && /^\/static\/[\w.-]+$/.test(pathname)) {
      const ext = path.extname(pathname);
      res.setHeader('Content-Type', ext === '.js' ? 'text/javascript' : ext === '.css' ? 'text/css' : 'application/octet-stream');
      return res.end(await readFile(path.join(root,path.basename(pathname))));
    }
    if (pathname.endsWith('/research-workflow')) workflowRequests++;
    const payload = pathname.endsWith('/research-workflow') ? { ...workflow,
      lanes: workflowRequests > 1 ? [...workflow.lanes, {id:'extra', label:'Extra input', stage:'prepare', status:'CODE_PRESENT', description:'Refresh marker'}] : workflow.lanes } :
      pathname.endsWith('/overview') ? overview : pathname.endsWith('/ready') ? {ready:true} : {};
    res.setHeader('Content-Type','application/json'); res.end(JSON.stringify(payload));
  } catch { res.writeHead(404).end(); }
});
let browser, ws, profile, browserExited = false, stderr = '';
try {
  await new Promise(r => server.listen(0,'127.0.0.1',r));
  profile = await mkdtemp(path.join(tmpdir(),'nts-browser-'));
  browser = spawn(process.env.CHROME_BIN, ['--headless=new','--remote-debugging-port=0',
    '--user-data-dir='+profile,'--no-first-run','about:blank'], {stdio:['ignore','ignore','pipe']});
  browser.once('exit', () => { browserExited = true; });
  browser.stderr.on('data', b => { stderr = (stderr + b.toString()).slice(-8192); });
  const endpoint = await new Promise((resolve,reject) => {
    const timer = setTimeout(() => reject(new Error('DevTools startup timeout. Browser stderr: '+(stderr || '(empty)'))), 15000);
    const inspect = () => {
      const m = /DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);
      if (m) { clearTimeout(timer); resolve(new URL(m[1])); }
    };
    browser.stderr.on('data', inspect);
    browser.once('error', e => { clearTimeout(timer); reject(e); });
    browser.once('exit', (code, signal) => {
      clearTimeout(timer);
      reject(new Error('Browser exited before DevTools (code='+code+', signal='+signal+'). stderr: '+(stderr || '(empty)')));
    });
  });
  const pages = await (await fetch('http://'+endpoint.host+'/json/list')).json();
  const page = pages.find(p => p.type === 'page');
  assert.ok(page, 'page target');
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r,j) => { ws.onopen=r; ws.onerror=j; });
  let id=0; const pending=new Map(), errors=[];
  ws.onmessage = e => {
    const m=JSON.parse(e.data);
    if (m.id && pending.has(m.id)) {
      const {resolve,reject}=pending.get(m.id); pending.delete(m.id);
      m.error ? reject(new Error(m.error.message)) : resolve(m.result);
    }
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.text + ': ' + (m.params.exceptionDetails.exception?.description ?? ''));
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') errors.push(m.params.entry.text);
  };
  const call=(method,params={}) => new Promise((resolve,reject) => {
    const n=++id; pending.set(n,{resolve,reject}); ws.send(JSON.stringify({id:n,method,params}));
  });
  const evaluate=async expression => {
    const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(r.exceptionDetails) throw new Error(r.exceptionDetails.text);
    return r.result.value;
  };
  await call('Runtime.enable'); await call('Page.enable'); await call('Log.enable');
  const waitFor = async (expr, label) => {
    for (let i=0; i<100; i++) { if (await evaluate(expr)) return; await sleep(100); }
    throw new Error('Timed out: '+label);
  };
  await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/command-center#spatial'});
  await waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'spatial command');
  assert.ok(await evaluate("!!window.NTSSpatialCommand && !!window.NTSSpatialViewport"), 'spatial modules loaded');
  assert.ok(await evaluate("document.querySelector('.spatial-panel').textContent.includes('Input bundle')"), 'initial side inventory');
  assert.ok(await evaluate(`(() => { const c = document.querySelector('.spatial-canvas canvas');
    if (!c || !c.width || !c.height) return false;
    const p = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
    let cyan = 0; for (let i=0;i<p.length;i+=4) if (p[i+1]>100 && p[i+2]>130 && p[i+3]>0) cyan++;
    return cyan > 500; })()`), 'synthetic mesh actually painted');
  if (process.env.NTS_SMOKE_SCREENSHOT) {
    await call('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
    const shot = await call('Page.captureScreenshot', { format: 'png' });
    const { writeFile } = await import('node:fs/promises');
    await writeFile(process.env.NTS_SMOKE_SCREENSHOT, Buffer.from(shot.data, 'base64'));
  }
  const clickText = async text => {
    assert.ok(await evaluate("(() => { const b=Array.from(document.querySelectorAll('.spatial-command button')).find(b => b.textContent === "+JSON.stringify(text)+"); if (!b || b.disabled) return false; b.click(); return true; })()"), 'enabled button '+text);
  };
  await clickText('Workflow');
  assert.ok(await evaluate("document.querySelector('.spatial-overlay').textContent.includes('WORKFLOW SPACE')"), 'workflow mode');
  await clickText('Zoom in'); await clickText('Zoom out'); await clickText('Reset view');
  await clickText('Synthetic connectome');
  assert.ok(await evaluate("document.querySelector('.spatial-overlay').textContent.includes('SYNTHETIC')"), 'synthetic scene mode');
  await evaluate("document.querySelectorAll('.spatial-node')[1].click()");
  assert.ok(await evaluate("document.querySelector('.spatial-panel').textContent.includes('Matched comparison') && document.querySelectorAll('.spatial-node')[1].getAttribute('aria-pressed') === 'true'"), 'side selection');
  const before = workflowRequests;
  await clickText('Refresh inventory');
  await waitFor("document.querySelector('.spatial-inventory').textContent.includes('Prepare · 2/2')", 'fresh inventory response');
  assert.ok(workflowRequests > before, 'refresh requested inventory');
  for (const width of [390, 1280]) {
    await call('Emulation.setDeviceMetricsOverride',{width,height:844,deviceScaleFactor:1,mobile:width===390});
    for (const theme of ['light','dark']) {
      await evaluate("document.querySelector('#theme-"+theme+"').click()");
      await waitFor("document.documentElement.classList.contains('"+theme+"')", 'theme '+theme);
      assert.ok(await evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2"), 'horizontal overflow '+width+' '+theme);
    }
  }
  await clickText('Open workflow details');
  await waitFor("!!document.querySelector('#research-workflow-root')", 'workflow navigation');
  assert.equal(await evaluate("!!document.querySelector('#spatial-command-root')"),false);
  await evaluate("document.querySelector('[data-workspace=spatial]').click()");
  await waitFor("!!document.querySelector('#spatial-command-root .spatial-command')", 'return to spatial');
  await evaluate("location.hash='#overview'");
  await waitFor("!document.querySelector('#spatial-command-root') && document.querySelector('#cc-root')?.textContent.length > 0", 'overview navigation');
  assert.deepEqual(errors, []);
  console.log('Synthetic browser navigation smoke passed');
} finally {
  ws?.close();
  if(browser && !browserExited && browser.pid) {
    const exited = new Promise(r => browser.once('exit', r));
    browser.kill();
    await Promise.race([exited,sleep(3000)]);
  }
  await new Promise(r=>server.close(r));
  if(profile && (!browser || !browser.pid || browserExited)) {
    await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200});
  } else if(profile) {
    console.error('Browser did not exit; leaving its temporary profile for manual cleanup: '+profile);
  }
}
