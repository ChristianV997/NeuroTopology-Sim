import { createAnatomyScene } from './anatomy_scene.mjs';
import { planRetainedGeometry } from './anatomy_geometry_inventory.mjs';

// Reference-only adapter. The host owns meshes, materials, renderer and camera.
export function createPlannedAnatomyScene({ inventory, hierarchyLod, onSelect=()=>{}, ...options }={}) {
  if (!inventory?.ok || !hierarchyLod?.LOD_TIERS) throw new TypeError('Measured inventory and hierarchy required');
  let meshes=[], selected=null, tier='fine', budget=null, hidden=[], plan=null, lastAbstention=null, disposed=false;
  const byId=new Map(inventory.entries.map(e=>[String(e.id),e]));
  const defaults=t=>t==='full'?{maxStructures:inventory.structure_count,maxTriangles:inventory.triangles}:
    {maxStructures:hierarchyLod.LOD_TIERS[t]?.maxMeshes,maxTriangles:hierarchyLod.LOD_TIERS[t]?.maxTriangles};
  const calculate=(t,s,h,b)=>planRetainedGeometry(inventory,{hierarchyLod,tier:t==='full'?'fine':t,
    ...(b??defaults(t)),selectedIds:s===null?[]:[Number(s)],hiddenIds:h.map(Number)});
  function fail(reason) { lastAbstention=reason||'PLAN_UNAVAILABLE'; return false; }
  function apply(p) {
    plan=p; lastAbstention=null;
    const visible=new Set(p.visible_ids.map(String));
    for(const {id,mesh} of meshes) mesh.visible=visible.has(id);
    raw.render();
  }
  function ancestorHidden(mesh) {
    for(let obj=mesh?.parent;obj;obj=obj.parent)if(obj.visible===false)return true;
    return false;
  }
  const notifyRender=options.onRender??(()=>{}); let pending=false;
  const raw=createAnatomyScene({...options,manifestData:{structures:inventory.entries},hierarchyLod,
    onRender() {
      if(pending)return; pending=true;
      queueMicrotask(()=>{
        pending=false;
        if(disposed)return;
        const state=raw.getState();
        if(state.visible&&!state.context_lost)notifyRender();
      });
    },onSelect(id,detail) {
    const key=String(id), p=calculate(tier,key,hidden,budget);
    if(!p.ok || meshes.some(e=>e.id===key && ancestorHidden(e.mesh))) {
      raw.select(selected); if(plan) apply(plan);
      fail(p.ok?'SELECTED_ANCESTOR_HIDDEN':p.reason); return;
    }
    selected=key; apply(p); onSelect(key,detail);
  }});
  function change(t,s,h,b) {
    if(disposed) return false;
    const p=calculate(t,s,h,b);
    if(!p.ok) return fail(p.reason);
    return p;
  }
  function setMeshes(input) {
    if(disposed) return false;
    if(!Array.isArray(input)) throw new TypeError('Expected reference mesh entries');
    if(!input.length) {
      raw.setMeshes([]); meshes=[]; selected=null; plan=null; lastAbstention=null; return true;
    }
    const counts=new Map(), seen=new Set(), next=[];
    for(const entry of input) {
      const id=String(entry?.id), mesh=entry?.mesh, geo=mesh?.geometry;
      const pos=geo?.getAttribute?.('position')??geo?.attributes?.position;
      const index=geo?.getIndex?.()??geo?.index;
      const n=index?index.count:pos?.count;
      if(!byId.has(id)||!mesh||seen.has(mesh)||!Number.isSafeInteger(n)||n<=0||n%3!==0)
        throw new TypeError('Invalid reference mesh identity or triangles');
      seen.add(mesh); counts.set(id,(counts.get(id)||0)+n/3); next.push({id,mesh});
    }
    if(counts.size!==byId.size || [...byId].some(([id,e])=>counts.get(id)!==e.triangles))
      throw new TypeError('Decoded reference roster or triangle counts differ from inventory');
    if(selected!==null && next.some(e=>e.id===selected && ancestorHidden(e.mesh)))
      return fail('SELECTED_ANCESTOR_HIDDEN');
    const p=change(tier,selected,hidden,budget); if(!p) return false;
    if(!raw.setMeshes(next)) return fail('SCENE_REJECTED');
    meshes=next; apply(p); return true;
  }
  function select(id) {
    const s=id===null?null:String(id);
    if(disposed || (s!==null && !byId.has(s))) return false;
    // The planner may toggle mesh visibility, but does not own ancestor groups.
    // Do not claim a retained selection that an external group still hides.
    if(s!==null && meshes.some(e=>e.id===s && ancestorHidden(e.mesh)))
      return fail('SELECTED_ANCESTOR_HIDDEN');
    const p=change(tier,s,hidden,budget); if(!p) return false;
    if(!raw.select(s)) return false;
    selected=s; apply(p); return true;
  }
  function setTier(t) {
    if(!['coarse','medium','fine','full'].includes(t)) return false;
    const p=change(t,selected,hidden,budget); if(!p) return false;
    if(!raw.setTier(t)) return false;
    tier=t; apply(p); return true;
  }
  function setBudget(b) {
    if(b!==null && (!b || !Number.isSafeInteger(b.maxStructures)||!Number.isSafeInteger(b.maxTriangles)||
        b.maxStructures<0||b.maxTriangles<0)) return fail('INVALID_BUDGET');
    const next=b===null?null:{maxStructures:b.maxStructures,maxTriangles:b.maxTriangles};
    const p=change(tier,selected,hidden,next); if(!p) return false;
    budget=next; apply(p); return true;
  }
  function setHiddenIds(ids) {
    if(!Array.isArray(ids)||!Array.from(ids).every(id=>Number.isSafeInteger(id))) return fail('INVALID_HIDDEN_IDS');
    const next=ids.slice(), p=change(tier,selected,next,budget); if(!p) return false;
    hidden=next; apply(p); return true;
  }
  function getState() {
    let triangles=0, count=0; const visibleIds=new Set(), currentCounts=new Map();
    for(const {id,mesh} of meshes) {
      let shown=true; for(let obj=mesh;obj;obj=obj.parent) if(obj.visible===false){shown=false;break;}
      if(!shown) continue;
      const geo=mesh.geometry, index=geo?.getIndex?.()??geo?.index;
      const n=index?index.count:(geo?.getAttribute?.('position')??geo?.attributes?.position)?.count;
      if(!Number.isSafeInteger(n)||n<0||n%3!==0) return Object.freeze({...raw.getState(),selected,tier,
        plan,displayed:null,last_abstention:'GEOMETRY_CHANGED'});
      currentCounts.set(id,(currentCounts.get(id)||0)+n/3);
      triangles+=n/3; visibleIds.add(id);
    }
    count=visibleIds.size;
    const geometryMatches=[...currentCounts].every(([id,n])=>n===byId.get(id)?.triangles);
    const displayed=Object.freeze({triangles,structures:count,ids:Object.freeze([...visibleIds].map(Number).sort((a,b)=>a-b)),
      matches_plan:geometryMatches && !!plan && triangles===plan.visible_triangles && count===plan.visible_structures &&
        plan.visible_ids.every(id=>visibleIds.has(String(id))), source:'scene_visibility_and_geometry_counts'});
    return Object.freeze({...raw.getState(),selected,tier,plan:plan?Object.freeze({...plan,loaded_ids:plan.visible_ids,
      estimated_triangles:plan.visible_triangles,is_heuristic_budget:false,
      triangle_count_source:plan.count_source}):null,displayed,last_abstention:lastAbstention});
  }
  function dispose() {
    if(disposed)return; disposed=true; raw.dispose();
    for(const {mesh} of meshes) mesh.visible=false;
    meshes=[]; plan=null; selected=null;
  }
  // This adapter is for the reference mesh layer only. Other layers retain their own controller.
  return Object.freeze({setMeshes,select,setTier,setBudget,setHiddenIds,getState,dispose,
    fit:raw.fit,zoomBy:raw.zoomBy,resetCamera:raw.resetCamera,render:raw.render,
    setVisible:raw.setVisible,setReducedMotion:raw.setReducedMotion});
}
