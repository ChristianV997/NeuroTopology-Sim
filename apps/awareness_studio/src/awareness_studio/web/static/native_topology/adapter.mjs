// Adapts existing vortex and Mapper exports. It does not estimate topology,
// register coordinates or infer correspondence between the two spaces.
const fail=reason=>({status:'UNAVAILABLE',reason});
// Display budgets bound validation, copying and per-edge membership checks.
// They are implementation limits, not scientific thresholds.
export const TOPOLOGY_LIMITS=Object.freeze({subjects:4096,channels:1024,triangles:8192,
  pairs:65536,windows:16384,nodes:8192,edges:32768,members:131072,features:256,
  membershipChecks:4194304,text:256});
const text=x=>typeof x==='string' && x.length<=TOPOLOGY_LIMITS.text && x.trim().length>0;
const finite=x=>typeof x==='number' && Number.isFinite(x);
const conditions=new Set(['awake','sedated']);
const identity=m=>m && text(m.subject) && conditions.has(m.condition) &&
  Number.isSafeInteger(m.window) && m.window>=0 && finite(m.start_s) && m.start_s>=0;
const memberKey=m=>JSON.stringify([m.subject,m.condition,m.window,m.start_s]);
const dense=a=>Array.isArray(a) && Array.from(a).every(x=>x!==undefined && x!==null);
const bounded=(a,max)=>Array.isArray(a) && a.length<=max && dense(a);
const cmp=(a,b)=>a<b?-1:a>b?1:0;

// The current vortex payload has 2D sensor coordinates and per-condition
// winding; its H1 diagram is from the last window. Frame metadata must be
// independently supplied by the host, not inferred from coordinate values.
export function adaptSensorTopology(payload,selection,binding) {
  if(payload?.status!=='available' || !text(payload.source)) return fail('Vortex export unavailable.');
  if(!binding || !text(binding.sourceId) || binding.source!==payload.source ||
    binding.frame?.kind!=='sensor-2d' || !text(binding.frame.id) ||
    !['mm','m','normalized'].includes(binding.frame.unit))
    return fail('Declared sensor frame, units and source binding required.');
  if(!selection || !text(selection.subject) || !conditions.has(selection.condition) ||
    !bounded(payload.subjects,TOPOLOGY_LIMITS.subjects))
    return fail('Subject and condition required.');
  const matches=payload.subjects.filter(s=>s?.id===selection.subject);
  if(matches.length!==1) return fail('Subject missing or ambiguous.');
  const entry=matches[0].conditions?.[selection.condition];
  const {coords,tri}=payload;
  if(!entry || !bounded(coords,TOPOLOGY_LIMITS.channels) || coords.length<3 ||
    !coords.every(c=>Array.isArray(c) && c.length===2 && dense(c) && c.every(finite)) ||
    !bounded(tri,TOPOLOGY_LIMITS.triangles) || !tri.length ||
    !Array.isArray(entry.wind) || entry.wind.length!==tri.length || !dense(entry.wind) ||
    !entry.wind.every(w=>[-1,0,1].includes(w)))
    return fail('Invalid sensor geometry or signed winding.');
  const seen=new Set();
  for(const t of tri) {
    if(!Array.isArray(t) || t.length!==3 || !dense(t) || !t.every(i=>Number.isSafeInteger(i) && i>=0 && i<coords.length) ||
       new Set(t).size!==3) return fail('Invalid triangle indices.');
    const key=[...t].sort((a,b)=>a-b).join(',');
    if(seen.has(key)) return fail('Duplicate triangle.');
    seen.add(key);
    const [a,b,c]=t.map(i=>coords[i]);
    const area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
    if(!finite(area) || area===0) return fail('Degenerate sensor triangle.');
  }
  if(!bounded(entry.h1,TOPOLOGY_LIMITS.pairs) || !entry.h1.every(pair=>Array.isArray(pair) && pair.length===2 && dense(pair) &&
    pair.every(finite) && pair[1]>=pair[0]) ||
    !bounded(entry.per_window,TOPOLOGY_LIMITS.windows) || !entry.per_window.length ||
    !entry.per_window.every(w=>Number.isSafeInteger(w.window) && w.window>=0 && finite(w.start_s) && w.start_s>=0) ||
    new Set(entry.per_window.map(w=>w.window)).size!==entry.per_window.length ||
    !entry.per_window.every((w,i,a)=>i===0 || (w.window>a[i-1].window && w.start_s>a[i-1].start_s)))
    return fail('Invalid H1 diagram or window identity.');
  const last=entry.per_window.at(-1);
  return {status:'AVAILABLE',kind:'sensor-topology',sourceId:binding.sourceId,source:payload.source,
    frame:{kind:'sensor-2d',id:binding.frame.id,unit:binding.frame.unit},subject:selection.subject,condition:selection.condition,
    coords:coords.map(c=>[...c]),tri:tri.map(t=>[...t]),wind:[...entry.wind],
    h1:entry.h1.map(p=>[...p]),h1Window:{window:last.window,start_s:last.start_s},
    windingScope:'condition',h1Scope:'last-window'};
}

// Mapper coordinates are feature-space display layout only. No sensor or
// anatomical coordinates are manufactured. Edges must share an exported row.
export function adaptMapperGraph(payload,binding) {
  if(payload?.status!=='available' || !text(payload.source) || !binding ||
     !text(binding.sourceId) || binding.source!==payload.source ||
     binding.frame?.kind!=='feature-space' || !text(binding.frame.id))
    return fail('Mapper source and feature-space frame binding required.');
  if(!bounded(payload.features,TOPOLOGY_LIMITS.features) || !payload.features.length || !payload.features.every(text) ||
    new Set(payload.features).size!==payload.features.length ||
    !bounded(payload.nodes,TOPOLOGY_LIMITS.nodes) || !payload.nodes.length ||
    !bounded(payload.edges,TOPOLOGY_LIMITS.edges))
    return fail('Invalid Mapper features or graph.');
  const nodes=new Map(), membership=new Map(), rows=new Map();
  let totalMembers=0;
  for(const n of payload.nodes) {
    if(!n || !text(n.id) || nodes.has(n.id) || !Number.isSafeInteger(n.size) || n.size<1 ||
       !Array.isArray(n.members) || n.members.length!==n.size ||
       (totalMembers+=n.size)>TOPOLOGY_LIMITS.members || !dense(n.members) || !n.members.every(identity))
      return fail('Invalid or duplicate Mapper node or member.');
    const keys=new Set(n.members.map(memberKey));
    if(keys.size!==n.size) return fail('Duplicate Mapper member.');
    for(const m of n.members) {
      const short=JSON.stringify([m.subject,m.condition,m.window]);
      if(rows.has(short) && rows.get(short)!==m.start_s) return fail('Conflicting window timestamps.');
      rows.set(short,m.start_s);
    }
    membership.set(n.id,keys);
    nodes.set(n.id,{id:n.id,size:n.size,members:n.members.map(m=>({
      subject:m.subject,condition:m.condition,window:m.window,start_s:m.start_s
    })).sort((a,b)=>cmp(memberKey(a),memberKey(b)))});
  }
  const edges=[], seen=new Set();
  let checks=0;
  for(const e of payload.edges) {
    if(!e || e.source===e.target || !nodes.has(e.source) || !nodes.has(e.target))
      return fail('Dangling or self-linked Mapper edge.');
    const pair=[e.source,e.target].sort(cmp), key=JSON.stringify(pair);
    checks+=Math.min(membership.get(pair[0]).size,membership.get(pair[1]).size);
    if(checks>TOPOLOGY_LIMITS.membershipChecks) return fail('Mapper membership work budget exceeded.');
    if(seen.has(key) || !sharesMember(membership.get(pair[0]),membership.get(pair[1])))
      return fail('Duplicate edge or no shared exported member.');
    seen.add(key);edges.push({source:pair[0],target:pair[1]});
  }
  edges.sort((a,b)=>cmp(a.source,b.source)||cmp(a.target,b.target));
  return {status:'AVAILABLE',kind:'feature-mapper',sourceId:binding.sourceId,source:payload.source,
    frame:{kind:'feature-space',id:binding.frame.id},features:[...payload.features],
    nodes:[...nodes.values()].sort((a,b)=>cmp(a.id,b.id)),edges};
}

// Iterate the smaller set without allocating an array for every edge.
function sharesMember(a,b) {
  if(a.size>b.size) [a,b]=[b,a];
  for(const key of a) if(b.has(key)) return true;
  return false;
}

// A selection is a link to a declared row, never a spatial overlay. Replacing
// either export invalidates prior tickets even if node IDs happen to recur.
export function createTopologySelection() {
  let generation=0, graph=null, sensor=null, disposed=false;
  return {
    replace(mapper,topology) {
      if(disposed) return null;
      generation++;
      graph=null;sensor=null;
      if(mapper?.status==='AVAILABLE' && mapper.kind==='feature-mapper' && text(mapper.sourceId) &&
        bounded(mapper.nodes,TOPOLOGY_LIMITS.nodes) &&
        topology?.status==='AVAILABLE' && topology.kind==='sensor-topology' &&
        text(topology.sourceId) && text(topology.subject) && conditions.has(topology.condition) &&
        Number.isSafeInteger(topology.h1Window?.window) && finite(topology.h1Window?.start_s)) {
        const index=new Map();let count=0;
        for(const node of mapper.nodes) {
          if(!node || !text(node.id) || index.has(node.id) || !Array.isArray(node.members) ||
            (count+=node.members.length)>TOPOLOGY_LIMITS.members || !dense(node.members) ||
            !node.members.every(identity)) return generation;
          index.set(node.id,new Map(node.members.map(m=>[memberKey(m),{
            subject:m.subject,condition:m.condition,window:m.window,start_s:m.start_s
          }])));
        }
        graph={sourceId:mapper.sourceId,index};
        sensor={sourceId:topology.sourceId,subject:topology.subject,condition:topology.condition,
          h1Window:{window:topology.h1Window.window,start_s:topology.h1Window.start_s}};
      }
      return generation;
    },
    select(ticket,nodeId,rowKey) {
      if(disposed || ticket!==generation || !graph || !sensor || graph.sourceId!==sensor.sourceId) return null;
      const row=graph.index.get(nodeId)?.get(rowKey);
      if(!row || row.subject!==sensor.subject || row.condition!==sensor.condition) return null;
      // H1 is only for the last window; winding covers the condition.
      return {member:{...row},sensorScope:'condition',h1MatchesWindow:
        row.window===sensor.h1Window.window && row.start_s===sensor.h1Window.start_s};
    },
    destroy(){disposed=true;generation++;graph=sensor=null;}
  };
}

export {memberKey as mapperMemberKey};
