// Synthetic lifecycle and fetch contracts; not physical GPU validation.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const dir=path.join(__dirname,'../src/awareness_studio/web/static');
const source=fs.readFileSync(path.join(dir,'unified_connectome.mjs'),'utf8').replace(/\r\n/g,'\n');
const html=fs.readFileSync(path.join(dir,'holo_atlas.html'),'utf8').replace(/\r\n/g,'\n');

test('context loss stops frames, motion cannot restart them, restore resumes',()=>{
  const handlers={}, loops=[], sent=[]; let lost=false, resizes=0;
  const canvas={addEventListener(type,fn){handlers[type]=fn;}};
  const renderer={setAnimationLoop(fn){loops.push(fn);},getContext(){return {isContextLost:()=>lost};}};
  const ctx={canvas,renderer,controls:{},scene:{},camera:{},records:[{id:'s'}],
    resize(){resizes++;},send:m=>sent.push(m),fail:m=>sent.push(m),notice:{},draw:()=>{}};
  const start=source.indexOf('  function resumeRendering()');
  const mid=source.indexOf('  new ResizeObserver(resize)',start);
  const events=source.indexOf("  canvas.addEventListener('webglcontextlost'",mid);
  const end=source.indexOf('\n}',events);
  vm.runInNewContext('let contextLost=false;\n'+source.slice(start,mid)+source.slice(events,end),ctx);
  let prevented=false; lost=true;
  handlers.webglcontextlost({preventDefault(){prevented=true;}});
  assert.equal(prevented,true); assert.equal(loops.at(-1),null);
  const n=loops.length; ctx.resumeRendering?.(); assert.equal(loops.length,n);
  handlers.webglcontextrestored(); assert.equal(loops.length,n);
  lost=false; handlers.webglcontextrestored();
  assert.equal(typeof loops.at(-1),'function'); assert.equal(resizes,1);
  assert.ok(sent.some(m=>m?.type==='ready'));
});

test('embedded optional requests time out while required failures propagate',async()=>{
  const start=html.indexOf('  const embedded = document.documentElement.classList.contains');
  const end=html.indexOf('\n  try {\n    const [vf',start);
  let timeout, cleared=0, requests=[];
  class Controller { constructor(){this.signal={};} abort(){this.signal.aborted=true;} }
  const ctx={document:{documentElement:{classList:{contains:()=>true}}},AbortController:Controller,
    setTimeout(fn){timeout=fn;return 1;},clearTimeout(){cleared++;},
    fetch:async(url,opts)=>{requests.push([url,opts]);if(opts){timeout();if(opts.signal.aborted)throw Error('aborted');}throw Error('failed');}};
  const get=vm.runInNewContext(html.slice(start,end)+';getJson',ctx);
  assert.equal((await get('/optional',false)).status,'unavailable');
  await assert.rejects(get('/required',true),/failed/);
  assert.equal(requests[1][1],undefined); assert.equal(cleared,1);
});
