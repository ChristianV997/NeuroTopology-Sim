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
  for (const id of ['anatomy-context-status','anatomy-context-detail','part-select','anatomy-frame']) elements.set(id,element());
  elements.get('anatomy-frame').contentWindow = {};
  const doc = {getElementById:id=>elements.get(id), createElement:element};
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
  assert.equal(elements.get('anatomy-context-detail').children.length,1);
  selection.value=''; selection.listeners.get('change')();
  assert.equal(elements.get('anatomy-context-detail').children.length,0);
  stop();
});
