import test from 'node:test';
import assert from 'node:assert/strict';
import {adaptSensorTopology,adaptMapperGraph,createTopologySelection,mapperMemberKey,TOPOLOGY_LIMITS}
  from '../src/awareness_studio/web/static/native_topology/adapter.mjs';

const row=(subject='sub-a',window=0)=>({subject,condition:'awake',window,start_s:window*10});
const sensor=()=>({status:'available',source:'vortex-export',coords:[[0,0],[1,0],[0,1]],
  tri:[[0,1,2]],subjects:[{id:'sub-a',conditions:{awake:{wind:[-1],h1:[[0.1,0.4]],
    per_window:[{window:0,start_s:0},{window:1,start_s:10}]}}}]});
const sb=()=>({source:'vortex-export',sourceId:'recording-set-1',
  frame:{kind:'sensor-2d',id:'standard-1020-export',unit:'normalized'}});
const mapper=()=>({status:'available',source:'mapper-export',features:['mean_plv'],
  nodes:[{id:'b',size:1,members:[row()]},{id:'a',size:2,members:[row('sub-a',1),row()]}],
  edges:[{source:'b',target:'a'}]});
const mb=()=>({source:'mapper-export',sourceId:'recording-set-1',frame:{kind:'feature-space',id:'mapper-fit-1'}});
const adaptS=x=>adaptSensorTopology(x,{subject:'sub-a',condition:'awake'},sb());

test('sensor winding and last-window H1 retain separate scopes',()=>{
  const s=adaptS(sensor());assert.equal(s.status,'AVAILABLE');
  assert.deepEqual(s.wind,[-1]);assert.equal(s.windingScope,'condition');
  assert.deepEqual(s.h1Window,{window:1,start_s:10});assert.equal(s.h1Scope,'last-window');
  assert.equal(s.frame.kind,'sensor-2d');assert.equal(s.coords[1][0],1);
});
test('missing binding, nulls, duplicate labels and malformed geometry abstain',()=>{
  assert.equal(adaptSensorTopology(sensor(),{subject:'sub-a',condition:'awake'},null).status,'UNAVAILABLE');
  for(const mutate of [
    x=>x.subjects.push(x.subjects[0]),x=>x.coords[1]=null,x=>x.tri=[[0,1,9]],
    x=>x.tri=[[0,1,1]],x=>x.tri.push([2,1,0]),x=>x.coords[2]=[2,0],
    x=>x.subjects[0].conditions.awake.wind=[null],
    x=>x.subjects[0].conditions.awake.h1=[[1,0]],
    x=>x.subjects[0].conditions.awake.per_window.reverse()
  ]) {const x=sensor();mutate(x);assert.equal(adaptS(x).status,'UNAVAILABLE');}
});
test('Mapper validates member identity and edges and has deterministic order',()=>{
  const m=mapper(),a=adaptMapperGraph(m,mb());assert.equal(a.status,'AVAILABLE');
  m.nodes.reverse();m.nodes[0].members.reverse();m.edges[0]={source:'a',target:'b'};
  assert.deepEqual(adaptMapperGraph(m,mb()),a);
  for(const mutate of [
    x=>x.nodes.push(x.nodes[0]),x=>x.nodes[0].members=[null],
    x=>x.edges.push({source:'a',target:'missing'}),x=>x.edges.push({source:'a',target:'b'}),
    x=>x.nodes[0].members[0].start_s=99,x=>x.features=['x','x']
  ]) {const x=mapper();mutate(x);assert.equal(adaptMapperGraph(x,mb()).status,'UNAVAILABLE');}
  assert.equal(adaptMapperGraph(mapper(),{...mb(),frame:{kind:'sensor-2d',id:'wrong'}}).status,'UNAVAILABLE');
  assert.equal(adaptMapperGraph(mapper(),{...mb(),source:'other'}).status,'UNAVAILABLE');
});
test('links do not overlay frames, cross sources or reuse stale selections',()=>{
  const s=adaptS(sensor()),m=adaptMapperGraph(mapper(),mb()),link=createTopologySelection();
  const ticket=link.replace(m,s);
  assert.equal(link.select(ticket,'a',mapperMemberKey(row())).h1MatchesWindow,false);
  assert.equal(link.select(ticket,'a',mapperMemberKey(row('sub-a',1))).h1MatchesWindow,true);
  assert.equal(link.select(ticket,'a',mapperMemberKey(row('sub-b'))),null);
  const next=link.replace(m,{...s,sourceId:'other-set'});
  assert.equal(link.select(ticket,'a',mapperMemberKey(row())),null);
  assert.equal(link.select(next,'a',mapperMemberKey(row())),null);
  link.destroy();assert.equal(link.replace(m,s),null);
  assert.equal(link.select(next,'a',mapperMemberKey(row())),null);
});
test('oversized sparse and malformed nested exports abstain before copying',()=>{
  const s=sensor();s.coords=new Array(TOPOLOGY_LIMITS.channels+1);
  assert.equal(adaptS(s).status,'UNAVAILABLE');
  const t=sensor();t.tri=['012'];assert.equal(adaptS(t).status,'UNAVAILABLE');
  const m=mapper();m.nodes=new Array(TOPOLOGY_LIMITS.nodes+1);
  assert.equal(adaptMapperGraph(m,mb()).status,'UNAVAILABLE');
  const e=mapper();e.edges=new Array(TOPOLOGY_LIMITS.edges+1);
  assert.equal(adaptMapperGraph(e,mb()).status,'UNAVAILABLE');
  const p=mapper();p.nodes[0].size=TOPOLOGY_LIMITS.members+1;
  p.nodes[0].members=new Array(p.nodes[0].size);
  assert.equal(adaptMapperGraph(p,mb()).status,'UNAVAILABLE');
});
test('repeated replacements and destruction invalidate all selection tickets',()=>{
  const link=createTopologySelection(),s=adaptS(sensor()),m=adaptMapperGraph(mapper(),mb());
  let old=link.replace(m,s);
  for(let i=0;i<100;i++) {
    const current=link.replace(m,s);
    assert.equal(link.select(old,'a',mapperMemberKey(row())),null);
    assert.ok(link.select(current,'a',mapperMemberKey(row())));old=current;
  }
  link.destroy();assert.equal(link.select(old,'a',mapperMemberKey(row())),null);
});
