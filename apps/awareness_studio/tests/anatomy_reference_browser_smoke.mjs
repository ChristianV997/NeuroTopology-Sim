// Local-only committed-reference GLB smoke. Supply an existing Three.js 0.166.1
// package and Chrome executable. No CDN requests or participant data.
import http from 'node:http';
import { readFile, mkdtemp, rm } from 'node:fs/promises';
import { spawn } from 'node:child_process';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
const three = process.env.NTS_THREE_ROOT, chromeBin = process.env.CHROME_BIN;
if (!three || !chromeBin) throw Error('NTS_THREE_ROOT and CHROME_BIN are required');
const root = fileURLToPath(new URL('../src/awareness_studio/web/static/', import.meta.url));
const page = `<!doctype html><meta charset="utf-8"><script type="importmap">{"imports":{"three":"/three/build/three.module.js","three/addons/":"/three/examples/jsm/"}}</script>
<script src="/static/anatomy_asset_provenance.js"></script><script src="/static/anatomy_coordinate_transforms.js"></script>
<script src="/static/anatomy_hierarchy_lod.js"></script><script src="/static/anatomy_registration_bridge.js"></script>
<script type="module">
try {
 const THREE=await import('three');
 const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
 const {DRACOLoader}=await import('three/addons/loaders/DRACOLoader.js');
 const {mountReferenceAnatomy}=await import('/static/anatomy_reference_asset.mjs');
 const {createAnatomyScene}=await import('/static/anatomy_scene.mjs');
 const [glbBytes,manifestBytes]=await Promise.all(['/static/anatomy/brain.glb','/static/anatomy/manifest.json'].map(async p=>{
   const r=await fetch(p);if(!r.ok)throw Error(p+' '+r.status);return r.arrayBuffer();}));
 const manifestData=JSON.parse(new TextDecoder().decode(manifestBytes));
 const scene=new THREE.Scene(), camera=new THREE.PerspectiveCamera(35,1,.001,100);
 const canvas=document.createElement('canvas');document.body.append(canvas);
 const renderer={domElement:canvas}; const controls={target:new THREE.Vector3()};
 const layer=createAnatomyScene({THREE,renderer,camera,controls,manifestData,hierarchyLod:window.NTSAnatomyHierarchyLOD});
 const draco=new DRACOLoader().setDecoderPath('/three/examples/jsm/libs/draco/gltf/');
 const loader=new GLTFLoader().setDRACOLoader(draco);
 const handle=await mountReferenceAnatomy({glbBytes,manifestBytes,loader,scene,sceneLayer:layer});
 const meshes=[],ids=new Set();handle.root.traverse(o=>{if(o.isMesh){meshes.push(o);let n=o;while(n && !Number.isSafeInteger(n.userData?.bx_id))n=n.parent;if(n)ids.add(n.userData.bx_id);}});
 const tier=layer.setTier('coarse'), state=layer.getState();
 const selected=layer.select(0), overlay=handle.provenance.allow_overlay;
 const result={revision:THREE.REVISION,meshCount:meshes.length,structureCount:ids.size,tier,selected,overlay,
   visibleTriangles:state.plan?.estimated_triangles,source:state.plan?.triangle_count_source,
   referenceFrame:handle.provenance.coordinate_frame,orientation:handle.provenance.orientation};
 handle.dispose();layer.dispose();draco.dispose();result.cleaned=scene.children.length===0;
 await fetch('/result',{method:'POST',body:JSON.stringify({ok:true,result})});
} catch(e) { await fetch('/result',{method:'POST',body:JSON.stringify({ok:false,error:String(e.stack||e)})}); }
</script>`;
let finish; const resultPromise=new Promise(resolve=>{finish=resolve;});
const server=http.createServer(async(req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(url.pathname==='/result' && req.method==='POST') {
    let body='';for await(const chunk of req)body+=chunk;
    try{finish(JSON.parse(body));res.end('ok');}catch{res.writeHead(400).end();}return;
  }
  if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end(page);return;}
  const match=/^\/(static|three)\/([a-zA-Z0-9_./-]+)$/.exec(url.pathname);
  if(!match){res.writeHead(404).end();return;}
  const base=path.resolve(match[1]==='three'?three:root);
  const full=path.resolve(base,match[2]);
  if(!full.startsWith(base+path.sep)){res.writeHead(404).end();return;}
  try {
    const bytes=await readFile(full);
    res.setHeader('Content-Type',match[2].endsWith('.wasm')?'application/wasm':/\.(m?js)$/.test(match[2])?'text/javascript':'application/octet-stream');
    res.end(bytes);
  } catch {res.writeHead(404).end();}
});
let browser,profile,timer;
try {
  const pkg=JSON.parse(await readFile(path.join(three,'package.json'),'utf8'));
  assert.equal(pkg.version,'0.166.1','Three.js version must match the pinned viewer');
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  profile=await mkdtemp(path.join(tmpdir(),'nts-reference-smoke-'));
  browser=spawn(chromeBin,['--headless=new','--no-sandbox','--disable-background-networking','--no-first-run',
    '--disable-breakpad','--user-data-dir='+profile,'http://127.0.0.1:'+server.address().port+'/'],{stdio:'ignore'});
  const failure=new Promise((_,reject)=>{
    browser.once('error',reject);
    browser.once('exit',code=>reject(Error('Chrome exited before result: '+code)));
    timer=setTimeout(()=>reject(Error('Timed out waiting for reference decode')),45000);
  });
  const report=await Promise.race([resultPromise,failure]);
  assert.equal(report.ok,true,report.error);
  assert.equal(report.result.revision,'166');assert.equal(report.result.structureCount,373);
  assert.ok(report.result.meshCount>=report.result.structureCount);
  assert.equal(report.result.tier,true);assert.equal(report.result.selected,true);
  assert.equal(report.result.overlay,false);assert.equal(report.result.cleaned,true);
  console.log(JSON.stringify(report.result));
} finally {
  clearTimeout(timer);browser?.kill();server.close();
  if(profile) await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200}).catch(()=>{});
}
