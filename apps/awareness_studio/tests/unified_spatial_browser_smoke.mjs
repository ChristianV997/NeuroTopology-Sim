// Browser smoke with real repository anatomy and synthetic API fixtures only.
// CHROME_BIN must point to Chromium/Chrome. Optional NTS_ASSET_ROOT supplies
// unchanged repository static assets when testing an overlay checkout.
import http from 'node:http';
import {spawn} from 'node:child_process';
import {readFile,writeFile,mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const root=fileURLToPath(new URL('../src/awareness_studio/web/static/',import.meta.url));
const extra=process.env.NTS_ASSET_ROOT || root;
const overlay=process.env.NTS_OVERLAY_ROOT;
const integration=process.env.NTS_INTEGRATION_ROOT;
const threeRoot=process.env.NTS_THREE_ROOT;
if(!process.env.CHROME_BIN || !globalThis.WebSocket) throw Error('CHROME_BIN and Node WebSocket required');
// Explicitly synthetic data, used only by this smoke server.
const coords=Array.from({length:20},(_,i)=>[Math.cos(2*Math.PI*i/19)*(i===19?0:1),Math.sin(2*Math.PI*i/19)*(i===19?0:1)]);
const tri=Array.from({length:19},(_,i)=>[19,i,(i+1)%19]);
const condition=(label)=>({
  subject_id:'eeg-fixture',condition:label,coordinate_frame:'sensor_2d_projection_of_standard_1020_montage',quality_control:{all_finite:true},
  channel_coordinates:coords, phase:coords.map(()=>0.2),
  defects:{signed_winding:tri.map((_,i)=>i%2?1:-1),triangle_indices:tri},
  h1_cycles:[{birth_cell:[0,1],death_cell:[2,3],birth:0.1,death:0.5}],
  zone_band_power:{frontal:{centroid_xy:[0,0.8],n_channels:2,bands_power_rel:{alpha:0.3,delta:0.2}}}
});
const avg={wind_mean:tri.map(()=>1),phase_mean:coords.map(()=>0.2)};
const topology={wind:tri.map((_,i)=>i%2?1:-1),h1:[[0.1,0.5]],per_window:[{window:0,start_s:0}]};
const vf={status:'available',source:'synthetic browser vortex fixture (no real recordings)',coords,tri,n_channels:20,n_subjects:1,
  subjects:[{id:'eeg-fixture',conditions:{awake:topology,sedated:topology}}],cohort_average:{awake:avg,sedated:avg}};
const cc={pitnn_cohort_spatial_artifact:{status:'available',source:'synthetic browser fixture (no real recordings)',subject_count:1,
  coordinate_frame:'sensor_2d_projection_of_standard_1020_montage',subjects:[{subject_id:'eeg-fixture',conditions:{awake:condition('awake'),sedated:condition('sedated')}}]}};
const graph={centroids:[[-35,-20,45],[35,-20,45],...Array.from({length:98},(_,i)=>[i,10,10])],
  labels:['Left test','Right test',...Array.from({length:98},(_,i)=>'Fixture parcel '+i)],
  edges:[{source:0,target:1,weight:.6}]};
let connectomeFault=null;
// Synthetic NIfTI bytes, served only by this isolated browser fixture.
const volumeBytes=Buffer.alloc(384), vv=new DataView(volumeBytes.buffer,volumeBytes.byteOffset,volumeBytes.byteLength);
vv.setInt32(0,348,true);vv.setInt16(40,3,true);
for(let i=0;i<3;i++){vv.setInt16(42+2*i,2,true);vv.setFloat32(80+4*i,1,true);vv.setFloat32(280+16*i+4*i,1,true);}
vv.setInt16(70,16,true);vv.setInt16(72,32,true);vv.setFloat32(108,352,true);
vv.setUint8(123,2);vv.setInt16(254,1,true);volumeBytes.set([0x6e,0x2b,0x31,0],344);
for(let i=0;i<8;i++)vv.setFloat32(352+4*i,i,true);
const volumeIdentity={dataset:'fixture',subjectId:'sub-01',sessionId:'ses-01',sourceId:'synthetic',nativeSpaceId:'fixture-native',valueUnit:'arbitrary'};
const volumePrefix='/spatial-evidence/v1/volume/fixture/sub-01/ses-01';
const volumeHash=createHash('sha256').update(volumeBytes).digest('hex');
const server=http.createServer(async(req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(url.pathname===volumePrefix+'/manifest') {
    res.setHeader('Content-Type','application/json');
    return res.end(JSON.stringify({identity:volumeIdentity,sourceBinding:{identity:volumeIdentity,sha256:volumeHash},bytesUrl:volumePrefix+'/bytes'}));
  }
  if(url.pathname===volumePrefix+'/bytes') {res.setHeader('Content-Type','application/octet-stream');return res.end(volumeBytes);}
  if(url.pathname==='/command-center/research-workflow') {
    res.setHeader('Content-Type','application/json');
    return res.end(JSON.stringify({schema_version:'nts-research-workflow-ui/v1',standing:'HOLD / CONDITIONAL',
      scientific_pass:false,asankhata_firewall_intact:true,numerical_mode:'DIAGNOSTIC_FLOAT_ONLY',
      lanes:[{id:'fixture',label:'Synthetic inventory fixture',stage:'prepare',status:'CODE_PRESENT'}]}));
  }
  if(url.pathname==='/command-center/overview') {
    res.setHeader('Content-Type','application/json');
    return res.end(JSON.stringify({schema_version:'command-center-overview/v2',scientific_pass:false,
      claim_scope:'research_operations_inventory_not_clinical_or_physical_proof',data_mode:'unavailable'}));
  }
  if(url.pathname==='/vortex-field/data' || url.pathname==='/command-center/visualization' || url.pathname==='/mapper-graph/data') {
    res.setHeader('Content-Type','application/json');
    return res.end(JSON.stringify(url.pathname==='/vortex-field/data'?vf:url.pathname==='/command-center/visualization'?cc:{status:'unavailable',nodes:[],edges:[]}));
  }
  if(url.pathname==='/fmri-connectome/data') {
    if(url.searchParams.get('dataset')!=='ds006644') {res.setHeader('Content-Type','application/json');return res.end(JSON.stringify({status:'unavailable'}));}
    res.setHeader('Content-Type','application/json');
    const payload={status:'available',dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',session:'ses-02',n_subjects:1,subjects:[{id:'fixture-01',group:'verum',graph}]};
    if(connectomeFault==='count') payload.n_subjects=2;
    if(connectomeFault==='group') payload.subjects[0].group='unknown';
    if(connectomeFault==='graph') {payload.n_subjects=2;payload.subjects.push({id:'bad-fixture',group:'placebo',graph:null});}
    if(connectomeFault==='order') {
      const other=structuredClone(graph); [other.labels[0],other.labels[1]]=[other.labels[1],other.labels[0]];
      payload.n_subjects=2;payload.subjects.push({id:'other-fixture',group:'placebo',graph:other});
    }
    return res.end(JSON.stringify(payload));
  }
  if(url.pathname.startsWith('/vendor/three/')) {
    const rel=url.pathname.slice('/vendor/three/'.length);
    const vendorBase=threeRoot && path.resolve(threeRoot);
    const vendorFull=vendorBase && path.resolve(vendorBase,rel);
    if(!vendorFull || !/^[a-zA-Z0-9_./-]+$/.test(rel) || !vendorFull.startsWith(vendorBase+path.sep)) {res.writeHead(404).end();return;}
    try {
      const bytes=await readFile(vendorFull);
      res.setHeader('Content-Type',rel.endsWith('.wasm')?'application/wasm':rel.endsWith('.js')?'text/javascript':'application/octet-stream');
      res.end(bytes);
    } catch {res.writeHead(404).end();}
    return;
  }
  if(!url.pathname.startsWith('/static/')) {res.writeHead(503); return res.end('{}');}
  const rel=decodeURIComponent(url.pathname.slice(8));
  if(!/^[a-zA-Z0-9_./-]+$/.test(rel)) {res.writeHead(400);return res.end();}
  try {
    let bytes;
    for(const dir of [overlay,integration,root,extra].filter(Boolean)) {
      const base=path.resolve(dir);
      const full=path.resolve(base,rel);
      if(!full.startsWith(base+path.sep)) continue;
      try {bytes=await readFile(full);break;} catch {}
      // The integration overlay may be a flat directory of changed assets.
      if(dir===integration && !rel.includes('/')) {
        try {bytes=await readFile(path.join(base,path.basename(rel)));break;} catch {}
      }
    }
    if(!bytes) throw Error('not found');
    const ext=path.extname(rel);
    res.setHeader('Content-Type',({'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript',
      '.css':'text/css','.json':'application/json','.glb':'model/gltf-binary'})[ext] || 'application/octet-stream');
    // Browser-only synthetic adapter. Production rejects this fixture without
    // the shim; never relabel its data as measured producer output.
    if(rel==='unified_native_sensor_scene.mjs') {
      let s=bytes.toString('utf8');
      assert.equal(s.includes("tools/stream_pitnn_cohort_ds005620.py --export-spatial"),false,'Scene must not own the measured exporter');
      assert.equal(s.includes("data_mode:'measured'"),false,'Scene must not hardcode measured mode');
      const pairs=[
        ["const VORTEX='tools/export_cohort_vortex_field_data.py ';", "const VORTEX='synthetic browser vortex fixture (no real recordings)';"],
        ["if(!isCurrentScalpField(result,", "if(result.metadata?.data_mode!=='synthetic' || result.metadata?.provenance_authenticated!==false || result.scientific_pass!==false) throw Error('SYNTHETIC_PROVENANCE_REQUIRED');\n          if(!isCurrentScalpField(result,"]
      ];
      for(const [from,to] of pairs){assert.equal(s.split(from).length,2,'Unexpected sensor contract');s=s.replace(from,to);}
      bytes=s;
    }
    if(rel==='native_scalp_field.mjs') {
      let s=bytes.toString('utf8');
      const pairs=[
        ["export const MEASURED_SPATIAL_SOURCE='tools/stream_pitnn_cohort_ds005620.py --export-spatial';", "export const MEASURED_SPATIAL_SOURCE='synthetic browser fixture (no real recordings)';"],
        ["return artifact?.source===MEASURED_SPATIAL_SOURCE ? 'measured' : null;", "return artifact?.source===MEASURED_SPATIAL_SOURCE ? 'synthetic' : null;"]
      ];
      for(const [from,to] of pairs){assert.equal(s.split(from).length,2,'Unexpected field contract');s=s.replace(from,to);}
      assert.equal(s.includes("? 'measured'"),false,'Field shim must not declare measured mode');
      bytes=s;
    }
    // Optional CI-only local dependency mirror; no rewrite in the app itself.
    if(threeRoot && ['.html','.js','.mjs'].includes(ext))
      bytes=bytes.toString('utf8').replaceAll('https://cdn.jsdelivr.net/npm/three@0.166.1/','/vendor/three/');
    res.end(bytes);
  } catch {res.writeHead(404).end();}
});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let chrome,ws,profile,stderr='';
try {
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  profile=await mkdtemp(path.join(tmpdir(),'nts-atlas-smoke-'));
  chrome=spawn(process.env.CHROME_BIN,['--headless=new','--no-sandbox','--remote-debugging-port=0','--user-data-dir='+profile,
    '--no-first-run','--disable-crash-reporter','--disable-breakpad','--window-size=1600,1000','--enable-webgl','--use-angle=swiftshader','--enable-unsafe-swiftshader','about:blank'],
    {stdio:['ignore','ignore','pipe']});
  chrome.stderr.on('data',b=>{stderr=(stderr+b).slice(-6000);});
  let endpoint;
  for(let i=0;i<200;i++) {const m=/DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);if(m){endpoint=new URL(m[1]);break;}await sleep(100);}
  assert.ok(endpoint,'Chrome startup: '+stderr);
  const pages=await (await fetch('http://'+endpoint.host+'/json/list')).json();
  ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
  let id=0;const pending=new Map(), errors=[], externalRequests=[];
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.method==='Network.requestWillBeSent' && /^https?:/.test(m.params.request.url) &&
    new URL(m.params.request.url).origin!==serverOrigin) externalRequests.push(m.params.request.url);
    if(m.method==='Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); if(m.method==='Log.entryAdded' && m.params.entry.level==='error') errors.push(m.params.entry.text); if(pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);
    m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}};
  const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}));});
  const evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
  const wait=async (expr,label)=>{for(let i=0;i<160;i++){if(await evaluate(expr))return;await sleep(100);}
    throw Error('Timed out: '+label+'; status='+await evaluate("document.querySelector('#status')?.textContent")+'; frame='+await evaluate("document.querySelector('#data-frame')?.contentDocument?.body?.innerText.slice(0,300)")+'; errors='+errors.slice(-6).join(' | '));};
  const serverOrigin='http://127.0.0.1:'+server.address().port;
  await call('Runtime.enable');await call('Page.enable');await call('Log.enable');await call('Network.enable');
  await call('Page.navigate',{url:serverOrigin+'/static/unified_spatial.html'});
  await wait("document.querySelector('#part-select')?.options.length>10",'named anatomy');
  await wait("!document.querySelector('#reference-scene').hidden && document.querySelector('#reference-scene canvas')?.width>0",'native reference canvas');
  await wait("window.NTSUnifiedSpatialEvidence && document.querySelector('#native-volume-panel .nts-nv-status')?.textContent.includes('Unavailable')",'volume default unavailable');
  await evaluate("document.querySelector('#native-volume-panel').closest('details').open=true;window.NTSUnifiedSpatialEvidence.configure({volume:{dataset:'fixture',subjectId:'sub-01',sessionId:'ses-01'}})");
  await wait("document.querySelector('#native-volume-inspector').textContent.includes('sub-01') && document.querySelectorAll('#native-volume-panel canvas').length===3",'bound synthetic volume');
  await evaluate("document.querySelector('#native-volume-panel canvas').focus();document.querySelector('#native-volume-panel canvas').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}))");
  await wait("document.querySelector('#native-volume-inspector').textContent.includes('voxel [0, 1, 1]')",'linked volume inspector');
  await evaluate("window.NTSUnifiedSpatialEvidence.clear();document.querySelector('#native-volume-panel').closest('details').open=false");
  await wait("document.querySelector('#native-volume-inspector').textContent.includes('unavailable')",'volume clear');
  assert.equal(await evaluate("document.querySelector('#anatomy-frame').hidden"),true);
  if (process.env.NTS_SCREENSHOT) {
    const shot=await call('Page.captureScreenshot',{format:'png'});
    await writeFile(process.env.NTS_SCREENSHOT,Buffer.from(shot.data,'base64'));
  }
  await evaluate("document.querySelector('[data-view=connectome]').click()");
  await wait("document.querySelector('#status').textContent.includes('Dataset view ready')",'legacy connectome fallback');
  assert.equal(await evaluate("document.querySelector('#connectome-scene').hidden && !document.querySelector('#data-frame').hidden"),true);
  assert.ok(await evaluate("document.querySelector('#data-frame').contentDocument.querySelector('canvas')?.width>0"));
  assert.equal(await evaluate("document.querySelector('#subject').value"),'fixture-01');
  await evaluate("document.querySelector('[data-view=eeg]').click()");
  await wait("document.querySelector('#status').textContent.includes('Native sensor display ready') && document.querySelector('#native-sensor-scene svg')",'EEG fixture');
  assert.equal(await evaluate("document.querySelector('#subject').value"),'eeg-fixture');
  await evaluate("document.querySelector('#band').value='beta';document.querySelector('#band').dispatchEvent(new Event('change'))");
  await wait("document.querySelector('#status').textContent.includes('Unavailable') && !document.querySelector('#native-sensor-scene svg')",'missing band abstention');
  await evaluate("document.querySelector('#band').value='delta';document.querySelector('#band').dispatchEvent(new Event('change'))");
  await wait("document.querySelector('#status').textContent.includes('Native sensor display ready') && document.querySelector('#native-sensor-scene svg')",'restore band');
  await evaluate("document.querySelector('#condition').value='sedated';document.querySelector('#condition').dispatchEvent(new Event('change'))");
  await wait("document.querySelector('#condition').value==='sedated' && document.querySelector('#status').textContent.includes('Native sensor display ready')",'condition selection');
  await evaluate("document.querySelector('[data-view=topology]').click()");
  await wait("document.querySelector('#frame-label').textContent.includes('Sensor topology') && document.querySelector('#status').textContent.includes('Native sensor display ready') && document.querySelector('#native-sensor-scene svg polygon')",'native topology');
  await evaluate("document.querySelector('[data-view=anatomy]').click()");
  await wait("!document.querySelector('#reference-scene').hidden && document.querySelector('#reference-scene canvas')?.width>0",'reference return');
  await evaluate("document.querySelector('#part-select').selectedIndex=1;document.querySelector('#part-select').dispatchEvent(new Event('change'))");
  await wait("document.querySelector('#selection').textContent.length>0",'anatomical selection');
  const mounted=await evaluate("!!document.querySelector('[data-research-view=dependencies]')");
  if(process.env.NTS_REQUIRE_INTEGRATED==='1') assert.equal(mounted,true,'integrated research views required');
  if(integration || mounted) {
    await wait("document.querySelector('#atlas-scientific-inspector')?.textContent.includes('Selected Entity')",'selection inspector');
    await evaluate("document.querySelector('[data-research-view=dependencies]').click()");
    await wait("document.querySelector('#research-panel .nts-sge') && !document.querySelector('#research-panel').hidden",'mounted research graph');
    await wait("document.activeElement===document.querySelector('#research-panel h2')",'research panel focus');
    await evaluate("[...document.querySelectorAll('#research-panel button')].find(b=>b.textContent==='Return to visualization').click()");
    await wait("document.querySelector('#research-panel').hidden && document.activeElement===document.querySelector('[data-research-view=dependencies]')",'return focus');
    await evaluate("document.querySelector('[data-research-view=measurements]').click()");
    await wait("document.querySelector('#research-panel #sv-preservation') || document.querySelector('#research-panel .sv-panel')",'scientific panels');
    await evaluate("document.querySelector('[data-view=anatomy]').click();[...document.querySelectorAll('.viewport-bar button')].find(b=>b.textContent==='Keyboard shortcuts').click()");
    await wait("document.querySelector('.nts-a11y-dialog-backdrop') && !document.querySelector('.nts-a11y-dialog-backdrop').hidden",'shortcut dialog');
    await evaluate("document.querySelector('.nts-a11y-dialog button').click()");
    await wait("document.activeElement?.textContent==='Keyboard shortcuts'",'shortcut focus restoration');
    await evaluate("document.querySelector('[data-view=connectome]').click()");
    await wait("document.querySelector('#status').textContent.includes('Dataset view ready')",'return to connectome');
    for (const fault of ['count','group','graph','order']) {
      connectomeFault=fault;
      await evaluate("document.querySelector('#data-frame').contentWindow.location.reload()");
      await wait("!document.querySelector('#frame-message').hidden && document.querySelector('#status').textContent.includes('No valid labeled connectome')",'reject '+fault);
      connectomeFault=null;
      await evaluate("document.querySelector('#data-frame').contentWindow.location.reload()");
      await wait("document.querySelector('#frame-message').hidden && document.querySelector('#status').textContent.includes('Dataset view ready')",'recover '+fault);
    }
    await evaluate("document.querySelector('#parcel').selectedIndex=1;document.querySelector('#parcel').dispatchEvent(new Event('change'))");
    await wait("document.querySelector('#selection').textContent.includes('Left test')",'accessible parcel selection');
    await wait("document.querySelector('#atlas-scientific-inspector')?.textContent.includes('Left test')",'connectome inspector');
    await evaluate("window.__graphAck=false;window.addEventListener('message',e=>{if(e.source===document.querySelector('#data-frame').contentWindow && e.data?.frame==='graph' && e.data?.type==='state' && e.data?.state?.threshold===0.5) window.__graphAck=true;},{once:false});document.querySelector('#threshold').value='0.5';document.querySelector('#threshold').dispatchEvent(new Event('input'))");
    await wait('window.__graphAck===true','redrawn graph acknowledgement');
    await wait("document.querySelector('#selection').textContent==='' && document.querySelector('#parcel').value===''",'redraw clears old selection');
    await evaluate("document.querySelector('#parcel').selectedIndex=1;document.querySelector('#parcel').dispatchEvent(new Event('change'))");
    await wait("document.querySelector('#selection').textContent.includes('Left test')",'selection after redraw');
    await evaluate("document.querySelector('#parcel').value='';document.querySelector('#parcel').dispatchEvent(new Event('change'))");
    await wait("document.querySelector('#selection').textContent===''",'explicit selection clear');
    assert.equal(await evaluate("document.querySelector('#research-panel').hidden"),true);
    // Real keyboard events inside the active same-origin iframe reach the
    // workspace once; editable controls and camera keys remain frame-owned.
    await evaluate("document.querySelector('#data-frame').contentWindow.focus()");
    await call('Input.dispatchKeyEvent',{type:'keyDown',key:'1',code:'Digit1',text:'1'});
    await call('Input.dispatchKeyEvent',{type:'keyUp',key:'1',code:'Digit1'});
    await wait("!document.querySelector('#reference-scene').hidden",'iframe view shortcut');
    await evaluate("document.querySelector('[data-view=connectome]').click()");
    await wait("document.querySelector('#status').textContent.includes('Dataset view ready')",'legacy fallback keyboard target');
    await evaluate("window.__frameInput=document.createElement('input');document.querySelector('#data-frame').contentDocument.body.append(window.__frameInput);window.__frameInput.focus()");
    await call('Input.dispatchKeyEvent',{type:'keyDown',key:'2',code:'Digit2',text:'2'});
    await call('Input.dispatchKeyEvent',{type:'keyUp',key:'2',code:'Digit2'});
    await wait("window.__frameInput.value==='2' && !document.querySelector('#data-frame').hidden",'native iframe input');
    await evaluate("window.__frameInput.remove();document.querySelector('#data-frame').contentWindow.focus()");
    await call('Input.dispatchKeyEvent',{type:'keyDown',key:'?',code:'Slash',text:'?'});
    await call('Input.dispatchKeyEvent',{type:'keyUp',key:'?',code:'Slash'});
    await wait("document.querySelector('.nts-a11y-dialog-backdrop') && !document.querySelector('.nts-a11y-dialog-backdrop').hidden",'iframe help shortcut');
    await call('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape'});
    await call('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape'});
    await wait("document.querySelector('.nts-a11y-dialog-backdrop').hidden && document.activeElement===document.querySelector('#data-frame')",'iframe help escape and focus return');
  }
  assert.deepEqual(externalRequests,[],'Unified atlas must use local dependencies');
  console.log('Anatomy, native connectome, EEG and topology fixture smoke passed without external requests');
} finally {
  ws?.close(); if(chrome){
    const exited=chrome.exitCode!==null?Promise.resolve():new Promise(r=>chrome.once('exit',r));
    chrome.kill(); await Promise.race([exited,sleep(3000)]);
  }
  server.close(); if(profile) {
    try { await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200}); }
    catch(e) { if(!['EBUSY','EPERM','ENOTEMPTY'].includes(e.code)) throw e;
      console.warn('Browser temporary profile cleanup deferred:',e.code); }
  }
}


