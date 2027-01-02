import test from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto, createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { verifyManifest, mountAnatomyContext } from '../src/awareness_studio/web/static/unified_anatomy_context.mjs';
const require = createRequire(import.meta.url);
const dir = '../src/awareness_studio/web/static/';
const provenance = require(dir+'anatomy_asset_provenance.js');
const bridge = require(dir+'anatomy_registration_bridge.js');

test('committed manifest digest matches; modified and unavailable crypto fail closed', async () => {
  const b = await readFile(new URL(dir+'anatomy/manifest.json', import.meta.url));
  const bytes = Uint8Array.from(b).buffer;
  const expected = provenance.COMMITTED_BRAIN_GLB_METADATA.manifest_sha256;
  assert.equal(createHash('sha256').update(b).digest('hex'), expected);
  assert.equal(await verifyManifest(bytes, expected, webcrypto), true);
  new Uint8Array(bytes)[0] ^= 1;
  assert.equal(await verifyManifest(bytes, expected, webcrypto), false);
  assert.equal(await verifyManifest(bytes, expected, {}), false);
});

function fixture() {
  const elements = new Map();
  function element() {
    return {value:'', textContent:'', children:[], listeners:new Map(),
      replaceChildren(){this.children=[];}, append(x){this.children.push(x);},
      addEventListener(k,f){this.listeners.set(k,f);}, removeEventListener(k){this.listeners.delete(k);}};
  }
  for (const id of ['anatomy-context-status','anatomy-context-detail','part-select','anatomy-frame','anatomy-audit']) elements.set(id,element());
  elements.get('anatomy-frame').contentWindow = {};
  const listeners=new Map();
  const doc = {getElementById:id=>elements.get(id), createElement:element,
    addEventListener:(type,fn)=>listeners.set(type,fn),
    removeEventListener:(type,fn)=>{if(listeners.get(type)===fn)listeners.delete(type);}};
  const env = {location:{origin:'http://localhost'}, crypto:webcrypto, NTSAnatomyProvenance:provenance,
    NTSAnatomyRegistrationBridge:bridge, addEventListener(){}, removeEventListener(){}};
  return {doc,env,elements};
}
test('unverified manifest never populates the inspector', async () => {
  const {doc,env,elements} = fixture();
  env.fetch = async()=>({ok:true,arrayBuffer:async()=>new ArrayBuffer(1)});
  const stop = mountAnatomyContext(doc,env);
  for (let i=0;i<30 && !elements.get('anatomy-context-status').textContent;i++)
    await new Promise(resolve=>setTimeout(resolve,10));
  assert.match(elements.get('anatomy-context-status').textContent,/unverified/);
  assert.equal(elements.get('anatomy-context-detail').children.length,0);
  stop();
  assert.equal(elements.get('part-select').listeners.size,0);
});
test('verified manifest binds selected reference structure without asserting registration', async () => {
  const {doc,env,elements} = fixture();
  const bytes = Uint8Array.from(await readFile(new URL(dir+'anatomy/manifest.json', import.meta.url))).buffer;
  env.fetch = async()=>({ok:true,arrayBuffer:async()=>bytes});
  const stop = mountAnatomyContext(doc,env);
  for (let i=0;i<100 && !elements.get('anatomy-context-status').textContent;i++)
    await new Promise(resolve=>setTimeout(resolve,10));
  assert.match(elements.get('anatomy-context-status').textContent,/no subject registration/);
  const node = JSON.parse(new TextDecoder().decode(bytes)).nodes.find(n=>Number.isSafeInteger(n.id));
  const selection = elements.get('part-select');
  selection.value=String(node.id); selection.listeners.get('change')();
  assert.equal(elements.get('anatomy-context-detail').children.length,2);
  selection.value=''; selection.listeners.get('change')();
  assert.equal(elements.get('anatomy-context-detail').children.length,0);
  stop();
});

test('mesh audit binds actual bytes and abstains on tampering', async () => {
  const {doc,env,elements} = fixture();
  const manifest = Uint8Array.from(await readFile(new URL(dir+'anatomy/manifest.json', import.meta.url))).buffer;
  const mesh = Uint8Array.from(await readFile(new URL(dir+'anatomy/brain.glb', import.meta.url))).buffer;
  let tampered = false;
  env.fetch = async path => ({ok:true, arrayBuffer:async()=> {
    if (path.endsWith('manifest.json')) return manifest;
    if (!tampered) return mesh;
    const copy = mesh.slice(0); new Uint8Array(copy)[0] ^= 1; return copy;
  }});
  const stop = mountAnatomyContext(doc,env);
  const status = elements.get('anatomy-context-status');
  for (let i=0;i<100 && !status.textContent;i++) await new Promise(resolve=>setTimeout(resolve,10));
  assert.match(status.textContent,/Manifest digest matched/);
  const click = elements.get('anatomy-audit').listeners.get('click');
  await click();
  assert.match(status.textContent,/Mesh digest matched.*triangles.*no subject registration/);
  tampered = true;
  await click();
  assert.match(status.textContent,/Mesh audit unavailable/);
  stop();
});

test('registration context rejects an alignment failure even when audit parsed', () => {
  const hierarchy = require(dir+'anatomy_hierarchy_lod.js');
  const manifest = {nodes: []};
  const result = bridge.createAtlasRegistrationContext({manifestData:manifest, glbJson:{}, deps:{
    hierarchyLod:{...hierarchy, buildHierarchyIndex:()=>({ok:true}),
      auditGlbAndManifestSemantics:()=>({ok:true, alignment_ok:false})},
    provenance:{...provenance, buildBrainGlbReferenceDescriptor:()=>({ok:true,descriptor:{}})},
  }});
  assert.equal(result.ok,false);
  assert.equal(result.abstention_code,'GLB_MANIFEST_ALIGNMENT_FAILED');
});
