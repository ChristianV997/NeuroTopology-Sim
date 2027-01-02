// Layout adapter only. The host owns scene lifecycle and navigation.
const mounts = new WeakMap();
const views = new Set(['anatomy','eeg','connectome','topology','mapper','dependencies','measurements']);
const researchViews = new Set(['dependencies','measurements']);
const svgNS = 'http://www.w3.org/2000/svg';

export function mapperContract(p) {
  if (!p || p.status!=='available' || !Array.isArray(p.nodes) || !p.nodes.length ||
      !Array.isArray(p.edges) || !Array.isArray(p.features) ||
      !p.features.every(f=>typeof f==='string' && f.length)) return null;
  const ids=new Set(), membership=new Map();
  for (const n of p.nodes) {
    if (!n || typeof n.id!=='string' || !n.id.trim() || ids.has(n.id) ||
        !Number.isSafeInteger(n.size) || n.size<1 || !Array.isArray(n.members) ||
        n.members.length!==n.size || !n.members.every(m=>m && typeof m.subject==='string' &&
          m.subject.length>0 && ['awake','sedated'].includes(m.condition) &&
          Number.isSafeInteger(m.window) && m.window>=0 && Number.isFinite(m.start_s) && m.start_s>=0))
      return null;
    const keys=new Set(n.members.map(m=>JSON.stringify([m.subject,m.condition,m.window,m.start_s])));
    if(keys.size!==n.members.length) return null;
    ids.add(n.id); membership.set(n.id,keys);
  }
  const edges=new Set();
  if (!p.edges.every(e=>{
    if(!e || e.source===e.target || !ids.has(e.source) || !ids.has(e.target)) return false;
    const key=JSON.stringify([e.source,e.target].sort());
    if(edges.has(key)) return false;
    edges.add(key);
    return [...membership.get(e.source)].some(k=>membership.get(e.target).has(k));
  })) return null;
  return p;
}

// Positions are display coordinates only. Edges and membership come from the export.
export function mapperPositions(nodes) {
  return new Map(nodes.map((n,i)=>{
    const angle=2*Math.PI*i/nodes.length-Math.PI/2;
    return [n.id,[180+135*Math.cos(angle),160+125*Math.sin(angle)]];
  }));
}

export function mountWorkspaceLayout(root, {loadMapper}={}) {
  if (mounts.has(root)) return mounts.get(root);
  const doc=root.ownerDocument, viewport=root.querySelector('.viewport'),
    inspector=root.querySelector('.inspector'), bar=root.querySelector('.viewport-bar'),
    frames=root.querySelector('.frames');
  if (!doc || !viewport || !inspector || !bar || !frames) throw new Error('Workspace shell is incomplete');
  const el=(tag,text)=>{const n=doc.createElement(tag); if(text!==undefined)n.textContent=text; return n;};
  const button=text=>{const b=el('button',text);b.type='button';return b;};
  const toggle=button('Inspector'); toggle.setAttribute('aria-controls','workspace-inspector');
  const oldId=inspector.id; inspector.id=oldId||'workspace-inspector';
  toggle.setAttribute('aria-controls',inspector.id);
  let expanded=true, view=null, suspendedView=null, legacy=false, suspendedLegacy=false;
  let controller=null, epoch=0, disposed=false, graph=null;
  const priorHidden=inspector.hidden;
  function expand(value) {
    if(disposed) return;
    if(!value && inspector.contains(doc.activeElement)) toggle.focus();
    expanded=value; inspector.hidden=!value;
    toggle.setAttribute('aria-expanded',String(value));
    root.classList.toggle('workspace-inspector-closed',!value);
  }
  const onToggle=()=>expand(!expanded);
  toggle.addEventListener('click',onToggle); bar.append(toggle);
  const panel=el('section'); panel.id='workspace-mapper-panel'; panel.className='workspace-mapper-panel';
  panel.hidden=true; panel.setAttribute('aria-label','Non-spatial Mapper');
  viewport.insertBefore(panel,frames.nextSibling);
  const announce=(type,detail)=>root.dispatchEvent(new CustomEvent(type,{detail,bubbles:true}));
  // Mount points only. The host owns the scene and decides when it is registered
  // and safe to display; this adapter never initializes or controls a renderer.
  const scene=el('div'); scene.id='template-scene'; scene.hidden=true;
  scene.setAttribute('aria-label','Template scene'); frames.append(scene);
  const layers=el('fieldset'); layers.id='template-layers'; layers.hidden=true;
  layers.append(el('legend','Template display layers'));
  const layerInputs={};
  for(const [id,name] of [['eeg','EEG field'],['topology','Topology']]) {
    const label=el('label'), input=el('input'); input.type='checkbox';
    input.dataset.templateLayer=id; layerInputs[id]=input;
    label.append(input,doc.createTextNode(' '+name));layers.append(label);
  }
  bar.after(layers);
  const onLayerChange=()=>announce('nts:workspace-template-layers',{
    eeg:layerInputs.eeg.checked===true,topology:layerInputs.topology.checked===true
  });
  Object.values(layerInputs).forEach(input=>input.addEventListener('change',onLayerChange));
  const fetchGraph=loadMapper||((signal)=>fetch('/mapper-graph/data',{signal,credentials:'same-origin',
    headers:{Accept:'application/json'}}).then(r=>{if(!r.ok)throw Error('Mapper unavailable');return r.json();}));
  function stop() {epoch++;controller?.abort();controller=null;graph=null;panel.replaceChildren();}
  function showLegacy() {
    if(disposed || view!=='mapper') return;
    legacy=true;
    focusNavigation('mapper');
    stop(); panel.hidden=true; frames.hidden=false;
    announce('nts:workspace-mapper-fallback',{view:'mapper'});
  }
  function focusNavigation(next) {
    const nav=[...root.querySelectorAll('[data-view], [data-research-view]')]
      .find(b=>b.dataset.view===next || b.dataset.researchView===next);
    nav?.focus();
  }
  function render(data) {
    graph=data;
    const title=el('h2','Mapper · feature-space graph');
    const note=el('p','Non-anatomical layout. Edges indicate overlapping exported window memberships.');
    const svg=doc.createElementNS(svgNS,'svg');svg.setAttribute('viewBox','0 0 360 320');
    svg.setAttribute('aria-hidden','true');svg.classList.add('workspace-mapper-svg');
    const positions=mapperPositions(data.nodes);
    for(const edge of data.edges) {
      const [a,b]=[positions.get(edge.source),positions.get(edge.target)];
      const line=doc.createElementNS(svgNS,'line');
      for(const [k,v] of Object.entries({x1:a[0],y1:a[1],x2:b[0],y2:b[1]}))line.setAttribute(k,String(v));
      svg.append(line);
    }
    const dots=new Map();
    for(const n of data.nodes) {
      const [x,y]=positions.get(n.id), dot=doc.createElementNS(svgNS,'circle');
      dot.setAttribute('cx',String(x));dot.setAttribute('cy',String(y));dot.setAttribute('r','5');
      svg.append(dot);dots.set(n.id,dot);
    }
    const label=el('label','Inspect node '), select=el('select');
    for(const n of data.nodes) {const opt=el('option',n.id+' · '+n.size+' windows');opt.value=n.id;select.append(opt);}
    label.append(select);
    const detail=el('p');detail.setAttribute('role','status');
    const memberLabel=el('label','Exported window '), member=el('select');memberLabel.append(member);
    const link=button('Inspect selected window'); link.disabled=true;
    let current=null;
    function choose() {
      current=data.nodes.find(n=>n.id===select.value)||null;
      dots.forEach((dot,id)=>dot.classList.toggle('selected',id===current?.id));
      member.replaceChildren();link.disabled=!current;
      if(!current) {detail.textContent='Node unavailable';return;}
      detail.textContent=current.id+' · '+current.size+' windows';
      current.members.forEach((m,i)=>{const o=el('option',m.subject+' · '+m.condition+' · window '+m.window);
        o.value=String(i);member.append(o);});
      announce('nts:workspace-mapper-node',{id:current.id});
    }
    select.addEventListener('change',choose);
    // The native select is the keyboard equivalent of a pointer selection.
    for(const [id,dot] of dots) {
      dot.addEventListener('click',()=>{select.value=id;choose();});
    }
    link.addEventListener('click',()=>{
      const m=current?.members[Number(member.value)];
      if(m) announce('nts:workspace-mapper-member',{subject:m.subject,condition:m.condition,window:m.window,start_s:m.start_s});
    });
    panel.replaceChildren(title,note,svg,label,detail,memberLabel,link);choose();
  }
  async function setView(next) {
    if(disposed || !views.has(next)) return false;
    if(next===view && !legacy) return true;
    const restoreFocus=panel.contains(doc.activeElement);
    if(researchViews.has(next)) {
      if(!researchViews.has(view)) {suspendedView=view; suspendedLegacy=legacy;}
      view=next; legacy=false; stop(); panel.hidden=true; frames.hidden=false;
      if(restoreFocus) focusNavigation(next);
      return true;
    }
    view=next; legacy=false; suspendedView=null; suspendedLegacy=false;
    stop();panel.hidden=true;frames.hidden=false;
    if(restoreFocus) focusNavigation(next);
    if(next!=='mapper') return true;
    const seq=epoch;controller=new AbortController();
    panel.hidden=false;frames.hidden=true;
    const status=el('p','Loading exported Mapper graph…');status.setAttribute('role','status');status.tabIndex=-1;panel.append(status);
    try {
      const data=mapperContract(await fetchGraph(controller.signal));
      if(disposed || seq!==epoch) return false;
      if(!data) throw Error('Invalid Mapper export');
      render(data);return !disposed && seq===epoch;
    } catch {
      if(disposed || seq!==epoch) return false;
      const fallback=button('Use existing Mapper viewer');fallback.addEventListener('click',showLegacy);
      const retry=button('Retry Mapper export');
      retry.addEventListener('click',()=>{
        if(disposed || view!=='mapper' || seq!==epoch) return;
        view=null; void setView('mapper');
        // The retry button is removed by setView; keep keyboard focus in the panel.
        panel.querySelector('[role="status"]')?.focus();
      });
      status.textContent='Mapper export unavailable or invalid. No graph shown.';
      panel.replaceChildren(status,retry,fallback);return false;
    }
  }
  // The research host calls this when its Return button closes the panel.
  // A legacy Mapper remains legacy; a cancelled local request is fetched afresh.
  function resumeView() {
    if(disposed || !researchViews.has(view)) return Promise.resolve(false);
    const next=suspendedView||'anatomy', wasLegacy=suspendedLegacy;
    expand(expanded);
    if(next==='mapper' && wasLegacy) {
      view=next; legacy=true; suspendedView=null; suspendedLegacy=false;
      return Promise.resolve(true);
    }
    return setView(next);
  }
  root.classList.add('nts-workspace-layout');expand(true);
  const api={setView, resumeView, setInspector:expand, useLegacyMapper:showLegacy, destroy(){
    if(disposed)return;disposed=true;stop();toggle.removeEventListener('click',onToggle);
    Object.values(layerInputs).forEach(input=>input.removeEventListener('change',onLayerChange));
    toggle.remove();panel.remove();scene.remove();layers.remove();frames.hidden=false;inspector.hidden=priorHidden;inspector.id=oldId;
    root.classList.remove('nts-workspace-layout','workspace-inspector-closed');mounts.delete(root);
  }};
  mounts.set(root,api);return api;
}
