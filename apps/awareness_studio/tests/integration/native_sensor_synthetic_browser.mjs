// Test-only CDP harness. The shim labels its input synthetic, never measured.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp, readFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';

const [base, browserBin, threeRoot, mode] = process.argv.slice(2);
assert.equal(new URL(base).hostname, '127.0.0.1');
assert.ok(['unmodified_rejection', 'synthetic_shim'].includes(mode));
const profile = await mkdtemp(path.join(tmpdir(), 'nts-native-synthetic-'));
let browser, ws;
const errors = [], blocked = [], served = new Set();
const sleep = ms => new Promise(r => setTimeout(r, ms));
try {
  const args = ['--headless=new','--remote-debugging-port=0',
    `--user-data-dir=${profile}`,'--no-first-run','--no-default-browser-check',
    '--disable-background-networking','--disable-component-update',
    '--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'];
  if (process.platform === 'linux' && process.env.CI === 'true') args.push('--no-sandbox');
  browser = spawn(browserBin, [...args,'about:blank'], {stdio:['ignore','ignore','pipe']});
  const endpoint = await new Promise((resolve,reject) => {
    let out = '';
    const timer = setTimeout(()=>reject(Error('DevTools timeout: '+out)),20000);
    browser.once('error',e=>{clearTimeout(timer);reject(e);});
    browser.once('exit',code=>{clearTimeout(timer);reject(Error('Browser exited '+code+': '+out));});
    browser.stderr.on('data',b=>{
      out=(out+b).slice(-4096);
      const m=/DevTools listening on (ws:\/\/[^\s]+)/.exec(out);
      if(m){clearTimeout(timer);resolve(new URL(m[1]));}
    });
  });
  const targets=await (await fetch(`http://${endpoint.host}/json/list`)).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
  let id=0;
  const pending=new Map();
  const call=(method,params={})=>new Promise((resolve,reject)=>{
    const n=++id, timer=setTimeout(()=>{pending.delete(n);reject(Error('CDP timeout '+method));},15000);
    pending.set(n,{resolve,reject,timer});ws.send(JSON.stringify({id:n,method,params}));
  });
  const fulfill=(requestId,body,type)=>call('Fetch.fulfillRequest',{requestId,responseCode:200,
    responseHeaders:[{name:'Content-Type',value:type},{name:'Access-Control-Allow-Origin',value:'*'},
      {name:'Cache-Control',value:'no-store'}],body:Buffer.from(body).toString('base64')});
  ws.onmessage=async event=>{
    const m=JSON.parse(String(event.data));
    if(m.id && pending.has(m.id)){
      const p=pending.get(m.id);pending.delete(m.id);clearTimeout(p.timer);
      if(m.error)p.reject(Error(m.error.message));else p.resolve(m.result);
    } else if(m.method==='Runtime.exceptionThrown'){
      errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);
    } else if(m.method==='Fetch.requestPaused'){
      const {requestId,request}=m.params;
      try{
        const u=new URL(request.url);
        if(u.origin===new URL(base).origin){
          if(mode==='synthetic_shim' && u.pathname==='/static/unified_native_sensor_scene.mjs'){
            const original=await (await fetch(u)).text();
            assert.equal(original.includes("tools/stream_pitnn_cohort_ds005620.py --export-spatial"),false,'Scene must not own the measured exporter');
            assert.equal(original.includes("data_mode:'measured'"),false,'Scene must not hardcode measured mode');
            const oldVortex="const VORTEX='tools/export_cohort_vortex_field_data.py ';";
            assert.equal(original.split(oldVortex).length,2,'Unexpected topology source contract');
            const shim=original.replace(oldVortex,"const VORTEX='synthetic E2E vortex fixture (no real recordings)';")
              .replace("if(!isCurrentScalpField(result,",
                "if(result.metadata?.data_mode!=='synthetic' || result.metadata?.provenance_authenticated!==false || result.scientific_pass!==false) throw Error('SYNTHETIC_PROVENANCE_REQUIRED');\n          if(!isCurrentScalpField(result,");
            assert.ok(!shim.includes("data_mode:'measured'"),'Shim must not promote data');
            await fulfill(requestId,shim,'text/javascript');served.add('synthetic-shim');
          }else if(mode==='synthetic_shim' && u.pathname==='/static/native_scalp_field.mjs'){
            const original=await (await fetch(u)).text();
            const old="export const MEASURED_SPATIAL_SOURCE='tools/stream_pitnn_cohort_ds005620.py --export-spatial';";
            const modeLine="return artifact?.source===MEASURED_SPATIAL_SOURCE ? 'measured' : null;";
            assert.equal(original.split(old).length,2,'Unexpected measured-source contract');
            assert.equal(original.split(modeLine).length,2,'Unexpected declared mode contract');
            const shim=original.replace(old,"export const MEASURED_SPATIAL_SOURCE='synthetic E2E fixture (no real recordings)';")
              .replace(modeLine,"return artifact?.source===MEASURED_SPATIAL_SOURCE ? 'synthetic' : null;");
            assert.ok(!shim.includes("tools/stream_pitnn_cohort_ds005620.py --export-spatial"),'Field shim must not keep the measured exporter');
            assert.ok(!shim.includes("? 'measured'"),'Field shim must not declare measured mode');
            await fulfill(requestId,shim,'text/javascript');served.add('synthetic-field-shim');
          }else await call('Fetch.continueRequest',{requestId});
        } else if(u.origin==='https://cdn.jsdelivr.net' && /^\/npm\/three@0\.166\.1\/(build\/three\.module\.js|examples\/jsm\/[\w/.-]+\.js|examples\/jsm\/libs\/draco\/gltf\/draco_(?:wasm_wrapper\.js|decoder\.wasm|decoder\.js))$/.test(u.pathname)){
          const rel=u.pathname.replace(/^\/npm\/three@0\.166\.1\//,'');
          const file=path.resolve(threeRoot,rel);
          assert.ok(file.startsWith(path.resolve(threeRoot)+path.sep));
          await fulfill(requestId,await readFile(file),file.endsWith('.wasm')?'application/wasm':'text/javascript');
          served.add(rel);
        } else {
          blocked.push(request.url);await call('Fetch.failRequest',{requestId,errorReason:'BlockedByClient'});
        }
      }catch(e){errors.push(String(e));await call('Fetch.failRequest',{requestId,errorReason:'Failed'}).catch(()=>{});}
    }
  };
  const evaluate=async expression=>{
    const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
    return r.result?.value;
  };
  const wait=async(expression,label,ms=30000)=>{
    const until=Date.now()+ms;
    while(Date.now()<until){
      try{if(await evaluate(expression))return;}catch(e){if(!/context|navigat/i.test(String(e)))throw e;}
      await sleep(100);
    }
    throw Error(`Timeout ${label}: ${await evaluate("document.querySelector('#status')?.textContent")}`);
  };
  await call('Runtime.enable');await call('Page.enable');
  await call('Fetch.enable',{patterns:[{urlPattern:'*',requestStage:'Request'}]});
  await call('Page.navigate',{url:base+'/static/unified_spatial.html'});
  await wait("document.documentElement?.dataset.atlasControlsReady==='true'",'ready');
  await evaluate("document.querySelector('[data-view=eeg]').click()");
  if(mode==='unmodified_rejection'){
    await wait("document.querySelector('#status').textContent.includes('Unavailable')",'reject synthetic');
    assert.equal(await evaluate("document.querySelector('#measurements').children.length"),0);
    assert.equal(await evaluate("document.querySelector('#native-sensor-scene svg')===null"),true);
  }else{
    await wait("document.querySelector('#status').textContent.includes('Native sensor display ready') && !!document.querySelector('#native-sensor-scene svg circle')",'synthetic EEG');
    assert.ok(served.has('synthetic-shim'));
    assert.ok(await evaluate("document.querySelector('#measurements').textContent.includes('0.350')"));
    await evaluate("(()=>{const b=document.querySelector('#band');b.value='gamma_low';b.dispatchEvent(new Event('change',{bubbles:true}));})()");
    await wait("document.querySelector('#measurements').textContent.includes('Unavailable')",'partial missing');
    await evaluate("(()=>{const s=document.querySelector('#subject');s.value='sub-02';s.dispatchEvent(new Event('change',{bubbles:true}));const b=document.querySelector('#band');b.value='beta';b.dispatchEvent(new Event('change',{bubbles:true}));})()");
    await wait("document.querySelector('#status').textContent.includes('Unavailable') && document.querySelector('#measurements').children.length===0",'all missing');
    await evaluate("document.querySelector('[data-view=topology]').click()");
    await wait("document.querySelector('#status').textContent.includes('Native sensor display ready') && !!document.querySelector('#native-sensor-scene svg polygon')",'topology');
    await evaluate("document.querySelector('[data-view=eeg]').click();document.querySelector('[data-view=anatomy]').click();document.querySelector('[data-view=topology]').click()");
    await wait("document.querySelector('#status').textContent.includes('Native sensor display ready') && !document.querySelector('#native-sensor-scene').hidden",'rapid switch');
  }
  assert.deepEqual(errors,[]);assert.deepEqual(blocked,[]);
  console.log(JSON.stringify({mode,passed:true,localThreeServed:[...served],runtimeErrors:errors.length,externalRequests:blocked.length}));
}finally{
  ws?.close();
  if(browser && browser.exitCode===null){browser.kill();await sleep(500);if(browser.exitCode===null)browser.kill('SIGKILL');}
  await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200}).catch(()=>{});
}
