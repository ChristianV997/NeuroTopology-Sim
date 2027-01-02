const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('reference fallback describes local assets accurately',()=>{
  const html=fs.readFileSync(require.resolve('../src/awareness_studio/web/static/brain_anatomy.html'),'utf8');
  assert.match(html,/Check the local renderer assets/);
  assert.doesNotMatch(html,/cdn\.jsdelivr\.net/);
});

function setup(overrides={}) {
  const events = {}, messages = [], elements = new Map();
  function element(id) {
    if (elements.has(id)) return elements.get(id);
    const e = {
      id, value: '', textContent: '', hidden: false, style: {}, dataset: {}, options: [], listeners: {},
      contentWindow: {postMessage: m => messages.push(m)},
      addEventListener(t, f) { this.listeners[t] = f; },
      append(...nodes) { this.children=(this.children||[]).concat(nodes); },
      replaceChildren() { this.options = []; this.textContent = ''; },
      add(o) { this.options.push(o); },
      getAttribute(k) { return this[k]; },
      querySelector() { return {checked:false}; },
      set src(v) { this._src = v; }, get src() { return this._src; },
      dispatchEvent(ev) { this.listeners[ev.type]?.(ev); }
    };
    elements.set(id, e);
    return e;
  }
  const buttons = ['anatomy', 'eeg', 'connectome', 'topology', 'mapper'].map(view => ({
    dataset: {view}, setAttribute() {}, addEventListener(t, f) { this.click = f; }
  }));
  const doc = {
    documentElement: {dataset: {}}, getElementById: element,
    querySelectorAll: selector => selector === '[data-view]' ? buttons : [],
    querySelector: () => element('workspace'),
    addEventListener: (t, f) => events['document:' + t] = f,
    dispatchEvent: e => messages.push(e.detail), createElement: () => ({append() {}, className:'',textContent:''})
  };
  const src = fs.readFileSync(require.resolve('../src/awareness_studio/web/static/unified_spatial.mjs'), 'utf8')
    .replace(/^import .*;\r?\n/gm, '');
  const env={
    document: doc, window: {addEventListener: (t, f) => events[t] = f},
    location: {origin: 'http://local'}, setTimeout: () => 1, clearTimeout() {},
    Option: function(label, value) { this.value = value; this.label = label; },
    CustomEvent: function(t, o) { this.detail = o.detail; }, Event: function(t) { this.type = t; },
    boundParcelSelection: () => false,
    mountWorkstationPolish: () => ({refresh() {}}),
    mountWorkspaceLayout: () => ({setView: async () => true}),
    mountUnifiedReference: async () => ({status:'ABSTAIN',reason:'synthetic legacy fallback'}),
    mountUnifiedConnectome: async () => ({status:'ABSTAIN',reason:'synthetic legacy fallback'}),
    mountTriplanarNativeVolume: () => ({setVolume(){}}),
    mountNativeSensorScene: () => ({hide() {}}),
    mountTemplateScene: async () => ({status:'ABSTAIN',reason:'synthetic legacy fallback'}),
    ...overrides
  };
  vm.runInNewContext(src, env);
  const receive = m => events.message({origin: 'http://local', source: element('data-frame').contentWindow,
    data: {namespace: 'nts-atlas', navigationId: Number(new URL(element('data-frame').src, 'http://local').searchParams.get('navigation')), ...m}});
  return {element, buttons, receive, messages, env};
}

test('configured volume keeps handoff metadata and rejects superseded completions',async()=>{
  const pending=[],applied=[],states=[];
  let current=0;
  const view={
    setVolume(v){current++;applied.push(v);},
    beginLoad(){
      const n=++current,controller=new AbortController();
      return {signal:controller.signal,complete(v){
        if(n!==current)return {status:'UNAVAILABLE'};
        applied.push(v);return {status:'AVAILABLE'};
      },fail(){return {status:'UNAVAILABLE'};}};
    }
  };
  const {env,element}=setup({mountTriplanarNativeVolume:(_,opts)=>{states.push(opts.onStateChange);return view;},
    createSpatialEvidenceTransport:()=>({dispose(){},loadVolume:()=>new Promise(r=>pending.push(r))})});
  assert.equal(pending.length,0);
  const identity={dataset:'ds',subjectId:'s1',sessionId:'t1',sourceId:'src',valueUnit:'unit'};
  assert.equal(env.NTSUnifiedSpatialEvidence.configure({volume:identity}),true);
  assert.equal(env.NTSUnifiedSpatialEvidence.clear(),true);
  pending[0]({status:'AVAILABLE',identity,volume:{}});await new Promise(setImmediate);
  assert.deepEqual(applied,[null]);
  assert.equal(env.NTSUnifiedSpatialEvidence.configure({volume:identity}),true);
  const result={status:'AVAILABLE',identity,volume:{},sourceSha256:'digest'};
  pending[1](result);await new Promise(setImmediate);
  assert.equal(applied.at(-1),result);
  states[0]({status:'AVAILABLE',crosshair:[1,2,3],worldMm:[4,5,6],frame:0,voxelValue:{value:0}});
  assert.match(element('native-volume-inspector').textContent,/s1.*voxel \[1, 2, 3\].*0 unit/);
});

test('band changes invalidate old values immediately and reject late replies', async () => {
  const {element, buttons, receive, messages} = setup();
  buttons[1].click();
  await new Promise(setImmediate);
  receive({frame: 'data', type: 'ready', subjects: {eeg: ['sub-1']}, availableViews: ['eeg', 'mapper']});
  const first = messages.filter(x => x?.type === 'configure').at(-1).state;
  receive({frame: 'data', type: 'state', state: first, available: true, values: []});
  element('measurements').textContent = 'old values';
  element('frame-detail').textContent = 'old provenance';
  element('band').value = 'beta';
  element('band').dispatchEvent({type: 'change'});
  assert.equal(element('measurements').textContent, '');
  assert.equal(element('frame-detail').textContent, 'Loading selected view…');
  assert.equal(messages.filter(x => x?.type === 'state' && x.available === false).at(-1).state.band, 'beta');
  receive({frame: 'data', type: 'state', state: first, available: true, values: []});
  assert.notEqual(element('status').textContent, 'Dataset view ready.');
  const next = messages.filter(x => x?.type === 'configure').at(-1).state;
  receive({frame: 'data', type: 'state', state: next, available: true, values: []});
  assert.equal(element('status').textContent, 'Dataset view ready.');
  buttons[4].click();
  assert.notEqual(element('status').textContent, 'Dataset view ready.');
});

test('legacy EEG scale requires a current finite value, including zero', async () => {
  const {element, buttons, receive, messages}=setup();
  buttons[1].click(); await new Promise(setImmediate);
  receive({frame:'data',type:'ready',subjects:{eeg:['sub-1']},availableViews:['eeg']});
  const state=messages.filter(x=>x?.type==='configure').at(-1).state;
  receive({frame:'data',type:'state',state,available:false,values:[]});
  assert.equal(element('legend').hidden,true);
  receive({frame:'data',type:'state',state,available:true,values:[{zone:'frontal',value:0}],source:'fixture'});
  assert.equal(element('legend').hidden,false);
  assert.match(messages.filter(x=>x?.type==='state' && x.available).at(-1).source,/Declared source: fixture.*not authenticated/);
  element('band').value='beta';element('band').dispatchEvent({type:'change'});
  assert.equal(element('legend').hidden,true);
});

test('template context loss clears values and restoration revalidates the current selection', async () => {
  let onContextState, lost=false, available=true, updates=0;
  const mounted={status:'AVAILABLE',get contextLost(){return lost;},subjects:[],
    setVisible(){},setReducedMotion(){},update(){updates++;return {status:'AVAILABLE',
      eegAvailable:available,zones:[{zone:'frontal',value:available?0:null}]};}};
  const {element,buttons,messages}=setup({mountTemplateScene:async (_,options)=>{
    onContextState=options.onContextState;return mounted;
  }});
  element('sensor-display').value='template';
  element('template-layers').querySelector=()=>({checked:true});
  buttons[1].click();await new Promise(setImmediate);
  assert.equal(element('legend').hidden,false);
  lost=true;onContextState('lost');
  assert.equal(element('legend').hidden,true);
  assert.match(element('status').textContent,/context lost/);
  const before=updates;
  element('band').value='beta';element('band').dispatchEvent({type:'change'});
  assert.equal(updates,before);
  available=false;lost=false;onContextState('restored');
  assert.equal(element('legend').hidden,true);
  assert.equal(messages.filter(x=>x?.type==='state').at(-1).values[0].value,null);
  available=true;onContextState('restored');
  assert.equal(element('legend').hidden,false);
});

test('shared context loss cannot mark a switched reference or connectome ready; SVG sensor remains independent', async () => {
  let lost=false,referenceState,connectomeState;
  const reference={status:'AVAILABLE',parts:[],get contextLost(){return lost;},setVisible(){},
    select(){return true;},setSide(){},setOpacity(){},setTier(){},setReducedMotion(){}};
  const graph={status:'AVAILABLE',subjects:['sub-1'],get contextLost(){return lost;},
    setVisible(){},setReducedMotion(){},update:async()=>({status:'AVAILABLE',labels:['parcel']})};
  const {element,buttons,messages}=setup({
    mountUnifiedReference:async(_,o)=>{referenceState=o.onContextState;return reference;},
    mountUnifiedConnectome:async(_,o)=>{connectomeState=o.onContextState;return graph;},
    mountNativeSensorScene:()=>({hide(){},subjects:async()=>['sub-1'],
      update:async()=>({status:'AVAILABLE',result:{zones:[{zone:'frontal',value:0,position:[0,0]}]}})})
  });
  const settle=()=>new Promise(setImmediate);
  await settle();lost=true;referenceState('lost');
  buttons[2].click();await settle();
  assert.equal(typeof connectomeState,'function');
  assert.match(element('status').textContent,/context lost/);
  assert.equal(messages.filter(x=>x?.frame==='graph' && x.available===true).length,0);
  buttons[0].click();await settle();
  assert.match(element('status').textContent,/context lost/);
  element('sensor-display').value='native';buttons[1].click();await settle();
  assert.match(element('status').textContent,/Native sensor display ready/);
  lost=false;buttons[2].click();await settle();
  assert.match(element('status').textContent,/Native atlas preview/);
  lost=true;connectomeState('lost');
  assert.match(element('status').textContent,/context lost/);
  lost=false;connectomeState('restored');await settle();
  assert.match(element('status').textContent,/Native atlas preview/);
});

test('old documents cannot change readiness or fail the current navigation', async () => {
  const {element, buttons, receive, messages} = setup();
  buttons[1].click();
  await new Promise(setImmediate);
  const first = Number(new URL(element('data-frame').src, 'http://local').searchParams.get('navigation'));
  buttons[2].click();
  await new Promise(setImmediate); // Native connectome may abstain before legacy navigation.
  buttons[1].click();
  await new Promise(setImmediate);
  const current = Number(new URL(element('data-frame').src, 'http://local').searchParams.get('navigation'));
  assert.notEqual(first, current);
  const before = messages.filter(m => m?.type === 'configure').length;
  receive({frame:'data', type:'ready', navigationId:first, subjects:{eeg:['stale']}, availableViews:['eeg']});
  receive({frame:'data', type:'error', navigationId:first, fatal:true, message:'stale failure'});
  assert.equal(messages.filter(m => m?.type === 'configure').length, before);
  assert.notEqual(element('status').textContent, 'stale failure');
  receive({frame:'data', type:'ready', navigationId:current, subjects:{eeg:['current']}, availableViews:['eeg']});
  assert.equal(messages.filter(m => m?.type === 'configure').at(-1).state.subject, 'current');
});
