// Synthetic, offline tests of extracted production handlers in the proposed snapshot.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.env.COMMAND_CENTER_JS || __dirname + '/../src/awareness_studio/web/static/command_center.js', 'utf8');
function section(start, end) {
  const a = source.indexOf(start), b = source.indexOf(end, a + start.length);
  assert.ok(a >= 0 && b > a, `missing section ${start}`);
  return source.slice(a,b);
}
function harness() {
  const handlers = {}, pending = [], notices = [], timers = new Map();
  let timerId = 0;
  const state = {baseUrl:'https://one.test', selectedRunId:'', chatOutput:'', chatSources:[]};
  const reqSeq = Object.fromEntries(['overview','synth','graph','preview','tools','airtable','chat','lit','datasets','run','runFile','runStream','dryRun'].map(k=>[k,0]));
  const storage = new Map([['key','first-key'],['origin','https://one.test']]);
  const fields = {'#backend-url-input':{value:'https://one.test'}, '#api-key-input':{value:'first-key'},
    '#preview-title':{}, '#preview-body':{}, '#preview-dialog':{open:false, showModal(){this.open=true;},close(){this.open=false;}},
    '#backend-dialog':{close(){}}, '#chat-question':{value:'question'}, '#chat-mode':{value:'EXPLAIN'},
    '#chat-stream':{checked:false}, '#lit-query':{value:'query'}, '#lit-source':{value:'pubmed'},
    '#lit-card':{checked:false}, '#ds-query':{value:'query'}};
  const $ = id => fields[id] || (id === '#preview-dialog' ? null :
    {addEventListener: (_, fn) => {handlers[id] = fn;}});
  const $$ = sel => sel === "[data-open-run]" ? ['A','B'].map(openRun=>({dataset:{openRun},
    addEventListener:(_,fn)=>{handlers[openRun]=fn;}})) : sel === "[data-run-file]" ?
    [{dataset:{runFile:'report.txt'},addEventListener:(_,fn)=>{handlers.file=fn;}}] : [];
  const ctx = {$,$$,state,reqSeq,URL,window:{location:{origin:'https://ui.test'}},
    synthTimer:null, renderedWorkspace:null, loadSynth(){},
    setTimeout:fn=>{timers.set(++timerId,fn);return timerId;},clearTimeout:id=>timers.delete(id),
    SESSION_API_KEY:'key',SESSION_KEY_ORIGIN:'origin',STORAGE_BASE_URL:'base',
    sessionStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},
    localStorage:{setItem(){}},syncAtlasLink(){},render(){},loadOverview(){},toast:m=>notices.push(m),
    fetchJson:path=>new Promise((resolve,reject)=>pending.push({path,resolve,reject})),
    apiUrl:p=>state.baseUrl+p};
  vm.runInNewContext(section('  const VIEW_META = {', '  const state = {') +
    section('  function normalizeBackendUrl(', '  function syncAtlasLink()') +
    section('  function scheduleSynth()', '  async function loadGraph()') +
    section("    $$('[data-open-run]')", "    $('#btn-stream-run')") +
    section("    $('#chat-form')?.addEventListener", "    $('#graph-search')?.addEventListener") +
    section("  $('#backend-form')", "  $$('[data-close-dialog]')") +
    section('  function render() {', '    if (!state.overview').replace('  function render() {','  function checkWorkspace() {') + '}', ctx);
  return {handlers,pending,notices,state,fields,storage,ctx,timers};
}
const event = {preventDefault(){}};
for (const [form, field, result] of [['#chat-form','chatOutput',{answer:'old'}],
  ['#lit-form','litResults',{source:'old'}],['#ds-form','dsResults',{source:'old'}]]) {
  test(`${form} ignores old response after backend switch`,async()=>{
    const h=harness(), work=h.handlers[form](event);
    h.fields['#backend-url-input'].value='https://two.test'; h.fields['#api-key-input'].value='';
    h.handlers['#backend-form'](event);
    h.pending[0].resolve(result); await work;
    assert.equal(h.state[field], field==='chatOutput' ? '' : null);
    assert.equal(h.state.baseUrl,'https://two.test');
    assert.equal(h.storage.has('key'),false);
  });
  test(`${form} ignores older response and error in same session`,async()=>{
    const h=harness(), first=h.handlers[form](event), second=h.handlers[form](event);
    const fresh=field==='chatOutput'?{answer:'fresh'}:{source:'fresh'};
    h.pending[1].resolve(fresh); await second;
    h.pending[0].reject(new Error('old error')); await first;
    assert.equal(field==='chatOutput'?h.state[field]:h.state[field].source,'fresh');
    assert.equal(h.notices.some(n=>n.includes('old error')),false);
  });
}
test('rotation at same URL invalidates pending requests',async()=>{
  const h=harness(), work=h.handlers['#ds-form'](event);
  h.fields['#api-key-input'].value='second-key'; h.handlers['#backend-form'](event);
  h.pending[0].resolve({source:'old credential'}); await work;
  assert.equal(h.state.dsResults,null); assert.equal(h.storage.get('key'),'second-key');
});
test('stream body settling after credential rotation cannot restore chat',async()=>{
  const h=harness(); let finish, started;
  const reading=new Promise(r=>{started=r;});
  h.fields['#chat-stream'].checked=true;
  h.ctx.fetch=async()=>({ok:true,text:()=>{started();return new Promise(r=>{finish=r;});}});
  const work=h.handlers['#chat-form'](event); await reading;
  h.fields['#api-key-input'].value='second-key'; h.handlers['#backend-form'](event);
  finish('data: {"token":"old"}\n\ndata: [DONE]\n'); await work;
  assert.equal(h.state.chatOutput,'');
});
test('run selection binds artifacts to latest selection',async()=>{
  const h=harness(), a=h.handlers.A(), b=h.handlers.B();
  h.pending[1].resolve({artifacts:{b:'B'}}); await b;
  h.pending[0].resolve({artifacts:{a:'A'}}); await a;
  assert.equal(h.state.selectedRunId,'B'); assert.equal(h.state.selectedRunArtifacts.b,'B');
});

test('navigation invalidates pending run-file previews even on return to agents',async()=>{
  const h=harness(); h.state.workspace='agents'; h.ctx.checkWorkspace(); h.state.selectedRunId='A';
  const work=h.handlers.file(); h.state.workspace='overview'; h.ctx.checkWorkspace();
  h.state.workspace='agents'; h.ctx.checkWorkspace();
  h.pending[0].resolve({content:'old'}); await work;
  assert.equal(h.fields['#preview-dialog'].open,false);
});

test('backend reset cancels scheduled synthetic work',()=>{
  const h=harness(); h.ctx.scheduleSynth(); assert.equal(h.timers.size,1);
  h.ctx.resetBackendState(); assert.equal(h.timers.size,0);
});
test('URL validation preserves HTTP(S) origins and path prefixes',()=>{
  const h=harness();
  for (const [input,expected] of [['',''],['http://localhost:8000/','http://localhost:8000'],
    ['https://EXAMPLE.test:443/api/','https://example.test/api'],['http://[::1]:8000/','http://[::1]:8000']])
    assert.equal(h.ctx.normalizeBackendUrl(input),expected);
  for (const input of ['https://user:pass@example.test','https://example.test/?x=1',
    'https://example.test/#x','javascript:alert(1)','https://example.test\\evil','https://exa mple.test'])
    assert.throws(()=>h.ctx.normalizeBackendUrl(input));
});
