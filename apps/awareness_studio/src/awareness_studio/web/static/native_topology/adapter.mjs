// Adapts existing vortex and Mapper exports. It does not estimate topology,
// register coordinates or infer correspondence between the two spaces.
const fail=reason=>({status:'UNAVAILABLE',reason});
const text=x=>typeof x==='string' && x.trim().length>0;
const finite=x=>typeof x==='number' && Number.isFinite(x);
const conditions=new Set(['awake','sedated']);
const identity=m=>m && text(m.subject) && conditions.has(m.condition) &&
  Number.isSafeInteger(m.window) && m.window>=0 && finite(m.start_s) && m.start_s>=0;
const memberKey=m=>JSON.stringify([m.subject,m.condition,m.window,m.start_s]);
const dense=a=>Array.isArray(a) && Array.from(a).every(x=>x!==undefined && x!==null);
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
  if(!selection || !text(selection.subject) || !conditions.has(selection.condition) || !dense(payload.subjects))
    return fail('Subject and condition required.');
  const matches=payload.subjects.filter(s=>s.id===selection.subject);
  if(matches.length!==1) return fail('Subject missing or ambiguous.');
  const entry=matches[0].conditions?.[selection.condition];
  const {coords,tri}=payload;
  if(!entry || !dense(coords) || coords.length<3 ||
    !coords.every(c=>dense(c) && c.length===2 && c.every(finite)) ||
    !dense(tri) || !tri.length || !dense(entry.wind) || entry.wind.length!==tri.length ||
    !entry.wind.every(w=>[-1,0,1].includes(w)))
    return fail('Invalid sensor geometry or signed winding.');
  const seen=new Set();
  for(const t of tri) {
    if(!dense(t) || t.length!==3 || !t.every(i=>Number.isSafeInteger(i) && i>=0 && i<coords.length) ||
       new Set(t).size!==3) return fail('Invalid triangle indices.');
    const key=[...t].sort((a,b)=>a-b).join(',');
    if(seen.has(key)) return fail('Duplicate triangle.');
    seen.add(key);
    const [a,b,c]=t.map(i=>coords[i]);
    const area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
    if(!finite(area) || area===0) return fail('Degenerate sensor triangle.');
  }
  if(!dense(entry.h1) || !entry.h1.every(pair=>dense(pair) && pair.length===2 &&
    pair.every(finite) && pair[1]>=pair[0]) || !dense(entry.per_window) || !entry.per_window.length ||
    !entry.per_window.every(w=>Number.isSafeInteger(w.window) && w.window>=0 && finite(w.start_s) && w.start_s>=0) ||
    new Set(entry.per_window.map(w=>w.window)).size!==entry.per_window.length ||
    !entry.per_window.every((w,i,a)=>i===0 || (w.window>a[i-1].window && w.start_s>a[i-1].start_s)))
    return fail('Invalid H1 diagram or window identity.');
  const last=entry.per_window.at(-1);
  return {status:'AVAILABLE',kind:'sensor-topology',sourceId:binding.sourceId,source:payload.source,
    frame:{...binding.frame},subject:selection.subject,condition:selection.condition,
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
  if(!dense(payload.features) || !payload.features.length || !payload.features.every(text) ||
    new Set(payload.features).size!==payload.features.length ||
    !dense(payload.nodes) || !payload.nodes.length || !dense(payload.edges))
    return fail('Invalid Mapper features or graph.');
  const nodes=new Map(), membership=new Map(), rows=new Map();
  for(const n of payload.nodes) {
    if(!n || !text(n.id) || nodes.has(n.id) || !Number.isSafeInteger(n.size) || n.size<1 ||
       !dense(n.members) || n.members.length!==n.size || !n.members.every(identity))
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
  for(const e of payload.edges) {
    if(!e || e.source===e.target || !nodes.has(e.source) || !nodes.has(e.target))
      return fail('Dangling or self-linked Mapper edge.');
    const pair=[e.source,e.target].sort(cmp), key=JSON.stringify(pair);
    if(seen.has(key) || ![...membership.get(pair[0])].some(k=>membership.get(pair[1]).has(k)))
      return fail('Duplicate edge or no shared exported member.');
    seen.add(key);edges.push({source:pair[0],target:pair[1]});
  }
  edges.sort((a,b)=>cmp(a.source,b.source)||cmp(a.target,b.target));
  return {status:'AVAILABLE',kind:'feature-mapper',sourceId:binding.sourceId,source:payload.source,
    frame:{...binding.frame},features:[...payload.features],
    nodes:[...nodes.values()].sort((a,b)=>cmp(a.id,b.id)),edges};
}

// A selection is a link to a declared row, never a spatial overlay. Replacing
// either export invalidates prior tickets even if node IDs happen to recur.
export function createTopologySelection() {
  let generation=0, graph=null, sensor=null, disposed=false;
  return {
    replace(mapper,topology) {
      if(disposed) return null;
      generation++;
      graph=mapper?.status==='AVAILABLE' && mapper.kind==='feature-mapper'?mapper:null;
      sensor=topology?.status==='AVAILABLE' && topology.kind==='sensor-topology'?topology:null;
      return generation;
    },
    select(ticket,nodeId,rowKey) {
      if(disposed || ticket!==generation || !graph || !sensor || graph.sourceId!==sensor.sourceId) return null;
      const node=graph.nodes.find(n=>n.id===nodeId), row=node?.members.find(m=>memberKey(m)===rowKey);
      if(!row || row.subject!==sensor.subject || row.condition!==sensor.condition) return null;
      // H1 is only for the last window; winding covers the condition.
      return {member:{...row},sensorScope:'condition',h1MatchesWindow:
        row.window===sensor.h1Window.window && row.start_s===sensor.h1Window.start_s};
    },
    destroy(){disposed=true;generation++;graph=sensor=null;}
  };
}

export {memberKey as mapperMemberKey};
