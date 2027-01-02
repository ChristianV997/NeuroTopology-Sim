import http from 'node:http';
import {spawn} from 'node:child_process';
import {readFile,mkdtemp,rm} from 'node:fs/promises';
import path from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';

const root=process.env.NTS_STATIC_ROOT || fileURLToPath(new URL('../src/awareness_studio/web/static/',import.meta.url));
if(!root || !process.env.CHROME_BIN) throw Error('Set NTS_STATIC_ROOT and CHROME_BIN');
const server=http.createServer(async(req,res)=>{
  const url=new URL(req.url,'http://localhost');
  if(url.pathname.endsWith('.html') && !url.pathname.endsWith('/unified_spatial.html')) {
    res.setHeader('Content-Type','text/html');
    return res.end('<!doctype html><html lang="en"><title>Synthetic frame</title><body><button id="frame-button">Fixture control</button><input aria-label="Fixture input"></body></html>');
  }
  if(!url.pathname.startsWith('/static/')) {res.writeHead(503);return res.end('{}');}
  const rel=url.pathname.slice(8);
  const base=path.resolve(root);
  const full=path.resolve(base,rel);
  if(!/^[\w./-]+$/.test(rel)||!full.startsWith(base+path.sep)) {res.writeHead(400);return res.end();}
  try {
    const bytes=process.env.NTS_HOST_OVERLAY && rel==='unified_accessibility_host.mjs'
      ? await readFile(process.env.NTS_HOST_OVERLAY) : await readFile(full);
    res.setHeader('Content-Type',({'.html':'text/html','.css':'text/css','.js':'text/javascript','.mjs':'text/javascript'})[path.extname(rel)]||'application/octet-stream');
    res.end(bytes);
  } catch {res.writeHead(404);res.end();}
});
const sleep=n=>new Promise(r=>setTimeout(r,n));
let chrome,ws,profile,stderr='';
try {
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  profile=await mkdtemp(path.join(tmpdir(),'nts-a11y-'));
  chrome=spawn(process.env.CHROME_BIN,['--headless=new','--no-sandbox','--disable-gpu','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+profile,'--no-first-run','about:blank'],{stdio:['ignore','ignore','pipe']});
  chrome.stderr.on('data',b=>stderr=(stderr+b).slice(-5000));
  let endpoint;
  for(let i=0;i<150;i++){const m=/DevTools listening on (ws:\/\/[^\s]+)/.exec(stderr);if(m){endpoint=new URL(m[1]);break;}await sleep(100);}
  assert.ok(endpoint,'Chrome startup '+stderr);
  const pages=await (await fetch('http://'+endpoint.host+'/json/list')).json();
  ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
  let id=0;const pending=new Map(), errors=[];
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);if(pending.has(m.id)){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}};
  const call=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}));});
  const ev=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
  const wait=async (expression,label)=>{for(let i=0;i<100;i++){if(await ev(expression))return;await sleep(100);}throw Error('Timeout '+label+' '+JSON.stringify(errors));};
  const key=async (key,code,text)=>{await call('Input.dispatchKeyEvent',{type:'keyDown',key,code,...(text?{text}:{})});await call('Input.dispatchKeyEvent',{type:'keyUp',key,code});};
  await call('Runtime.enable');await call('Page.enable');await call('Accessibility.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:375,height:800,deviceScaleFactor:1,mobile:false});
  await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  await call('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/static/unified_spatial.html'});
  await wait("!!document.querySelector('.atlas-access-tools button') && !!document.querySelector('.nts-a11y-dialog-backdrop')",'host mounted');
  await ev("document.querySelector('[data-view=anatomy]').focus()");
  await key('2','Digit2','2');
  await wait("document.querySelector('[data-view=eeg]').getAttribute('aria-pressed')==='true'",'rail keyboard switch');
  await ev("document.querySelector('.viewport').focus()");
  await key('2','Digit2','2');
  await wait("document.querySelector('[data-view=eeg]').getAttribute('aria-pressed')==='true'",'viewport keyboard switch');
  await key('1','Digit1','1');
  await wait("document.querySelector('[data-view=anatomy]').getAttribute('aria-pressed')==='true'",'keyboard return');
  await ev("document.querySelector('[data-view=anatomy]').focus()");
  await key(']','BracketRight',']');
  await wait("document.querySelector('[data-view=eeg]').getAttribute('aria-pressed')==='true'",'rail next');
  await key('[','BracketLeft','[');
  await wait("document.querySelector('[data-view=anatomy]').getAttribute('aria-pressed')==='true'",'rail previous');
  await ev("document.querySelector('#anatomy-frame').contentDocument.querySelector('#frame-button').focus()");
  await key('?','Slash','?');
  await wait("!document.querySelector('.nts-a11y-dialog-backdrop').hidden",'dialog open');
  assert.equal(await ev("document.activeElement.getAttribute('aria-label')"),'Close keyboard shortcuts dialog');
  const ax=await call('Accessibility.getFullAXTree');
  assert.ok(ax.nodes.some(n=>n.role?.value==='dialog' && n.name?.value==='Spatial keyboard shortcuts'),'named dialog in accessibility tree');
  await key('Tab','Tab');
  assert.equal(await ev("document.activeElement.getAttribute('aria-label')"),'Close keyboard shortcuts dialog');
  await key('Escape','Escape');
  await wait("document.querySelector('.nts-a11y-dialog-backdrop').hidden && document.querySelector('#anatomy-frame').contentDocument.activeElement.id==='frame-button'",'focus return to frame');
  assert.equal(await ev("[...document.querySelectorAll('button')].find(b=>b.textContent==='Reduce motion').getAttribute('aria-pressed')"),'true');
  await ev("[...document.querySelectorAll('button')].find(b=>b.textContent==='Reduce motion').focus()");
  await key(' ','Space',' ');
  assert.equal(await ev("[...document.querySelectorAll('button')].find(b=>b.textContent==='Reduce motion').getAttribute('aria-pressed')"),'false');
  await key(' ','Space',' ');
  assert.equal(await ev("[...document.querySelectorAll('button')].find(b=>b.textContent==='Reduce motion').getAttribute('aria-pressed')"),'true');
  const finalAX=await call('Accessibility.getFullAXTree');
  assert.ok(finalAX.nodes.some(n=>n.role?.value==='navigation' && n.name?.value==='Visualization views'),'named view navigation');
  assert.ok(await ev('document.documentElement.scrollWidth<=window.innerWidth'),'narrow viewport horizontal overflow');
  console.log('PASS: keyboard switching, frame help, dialog AX name, Tab trap, Escape focus return, reduced-motion preference, 375px layout');
} finally {
  ws?.close();chrome?.kill();server.close();
  if(profile)try{await rm(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200});}catch(e){console.warn('profile cleanup',e.code);}
}
