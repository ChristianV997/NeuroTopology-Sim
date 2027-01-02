import {bindFrameShortcuts} from './unified_frame_shortcuts.mjs';
// Mount the optional research views alongside (not inside) the anatomical renderer.
// Only the declared workflow inventory is mapped; file presence is not evidence.
export function workflowMetadata(payload) {
  const stages = new Set(['prepare','compare','review']);
  const statuses = new Set(['CODE_PRESENT','NOT_IN_CHECKOUT','CHECKOUT_UNAVAILABLE']);
  if (!payload || payload.schema_version !== 'nts-research-workflow-ui/v1' ||
      payload.standing !== 'HOLD / CONDITIONAL' || payload.scientific_pass !== false ||
      payload.asankhata_firewall_intact !== true || payload.numerical_mode !== 'DIAGNOSTIC_FLOAT_ONLY' ||
      !Array.isArray(payload.lanes) || !payload.lanes.length ||
      payload.lanes.some(l => !l || typeof l.id !== 'string' || !/^[a-zA-Z0-9_-]+$/.test(l.id) ||
        ['__proto__','constructor','prototype'].includes(l.id) ||
        typeof l.label !== 'string' || !l.label.trim() || !stages.has(l.stage) || !statuses.has(l.status)) ||
      new Set(payload.lanes.map(l => l.id)).size !== payload.lanes.length) return null;
  // The inventory does not declare dependencies. Do not infer them from stage or file names.
  return {label:'Declared workflow inventory', items:payload.lanes.map(l => ({
    id:l.id, label:l.label, stage:l.stage, status:l.status,
    summary:typeof l.description === 'string' ? l.description : 'No description declared.'
  }))};
}

const mountedRoots=new WeakMap();

export function validOverview(p) {
  return !!p && p.schema_version === 'command-center-overview/v2' && p.scientific_pass === false &&
    p.claim_scope === 'research_operations_inventory_not_clinical_or_physical_proof' &&
    ['artifact_backed','unavailable'].includes(p.data_mode);
}

export function mountResearchPanels(root) {
  if (mountedRoots.has(root)) return mountedRoots.get(root);
  const panel=root.querySelector('#research-panel'), viewport=root.querySelector('.viewport');
  const inspector=root.querySelector('.inspector'), buttons=[...root.querySelectorAll('[data-research-view]')];
  const viewButtons=[...root.querySelectorAll('[data-view]')];
  if (!panel || !viewport || !inspector) return () => {};
  let current=null, generation=0, controller=null, component=null, disposed=false, invoker=null;
  const heading=document.createElement('h2'); heading.tabIndex=-1;
  const status=document.createElement('p'); status.setAttribute('role','status');
  const host=document.createElement('div');
  const refresh=document.createElement('button'); refresh.type='button'; refresh.textContent='Refresh inventory';
  const back=document.createElement('button'); back.type='button'; back.textContent='Return to visualization';
  panel.append(heading,status,refresh,back,host);
  const clear=()=>{component?.destroy?.(); component=null; host.replaceChildren();};
  const cancel=()=>{generation++; controller?.abort(); controller=null; clear();};
  const hide=(event)=>{
    if (!current) return;
    cancel(); current=null; panel.hidden=true; viewport.hidden=false; inspector.hidden=false;
    buttons.forEach(b=>b.setAttribute('aria-pressed','false'));
    root.querySelector('#data-frame')?.contentWindow?.postMessage({namespace:'nts-atlas',type:'visibility',visible:true},location.origin);
    // A view-button click already provides the next focus destination.
    if(!event) {
      root.dispatchEvent(new CustomEvent('nts:research-return-to-view', {bubbles:true}));
      if(invoker?.isConnected) invoker.focus();
    }
    invoker=null;
  };
  const returnToView=()=>hide();
  back.addEventListener('click',returnToView);
  async function open(mode) {
    if (disposed) return;
    const first=current!==mode;
    cancel(); current=mode;
    const seq=generation;
    controller=new AbortController();
    panel.hidden=false; viewport.hidden=true; inspector.hidden=true;
    heading.textContent=mode==='dependencies'?'Research inventory':'Scientific panels';
    if(first) heading.focus();
    root.querySelector('#data-frame')?.contentWindow?.postMessage({namespace:'nts-atlas',type:'visibility',visible:false},location.origin);
    buttons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.researchView===mode)));
    viewButtons.forEach(b=>b.setAttribute('aria-pressed','false'));
    status.textContent='Loading read-only inventory…';
    try {
      const response=await fetch(mode==='dependencies'?'/command-center/research-workflow':'/command-center/overview',
        {signal:controller.signal, credentials:'same-origin', headers:{Accept:'application/json'}});
      if (!response.ok) throw Error('Request failed');
      const payload=await response.json();
      if (disposed || seq!==generation) return;
      if (mode==='dependencies') {
        const metadata=workflowMetadata(payload);
        if (!metadata || !window.NTSSpatialGraphExtension) throw Error('Invalid inventory or graph module unavailable');
        const adapted=window.NTSSpatialGraphFixtures.fromResearchWorkflowUI(payload);
        if (adapted.status !== 'OK') throw Error('Inventory adaptation abstained');
        component=window.NTSSpatialGraphExtension.mount(host,{graph:adapted,
          onViewLink:link=>{if(link?.route==='/command-center#research-workflow') location.assign(link.route);}});
        status.textContent='Repository inventory · stage flow and gates are organizational; only explicitly declared dependencies are shown. Code presence is not evidence.';
      } else {
        if (!validOverview(payload) || !window.NTSSciVizMount) throw Error('Invalid overview or panel module unavailable');
        // Overview is inventory only. No measurement surfaces or paired results are implied.
        component=window.NTSSciVizMount.mountScientificVizSuite(host,{data:{overview:payload}});
        status.textContent='Inventory context only · measurement values are unavailable unless supplied by a validated export.';
      }
    } catch (err) {
      if (disposed || seq!==generation) return;
      clear(); status.textContent='Unavailable or incompatible inventory. No results inferred.';
    }
  }
  const openHandlers=buttons.map(b=>{const fn=()=>{invoker=b; void open(b.dataset.researchView);}; b.addEventListener('click',fn); return fn;});
  viewButtons.forEach(b=>b.addEventListener('click',hide));
  const reload=()=>{if(current) void open(current);};
  refresh.addEventListener('click',reload);
  const viewportBar=root.querySelector('.viewport-bar');
  const announcements=window.NTSSpatialSRBridge?.createAnnouncer(viewportBar || panel);
  const broadcastMotion=mode=>{
    for (const frame of root.querySelectorAll('iframe')) {
      frame.contentWindow?.postMessage({namespace:'nts-atlas',type:'motion',reduced:mode},location.origin);
    }
  };
  const prefs=window.NTSSpatialA11yPrefs?.createPreferencesController(root,{
    onChange:s=>{broadcastMotion(s.reducedMotion); toggle.setAttribute('aria-pressed',String(s.reducedMotion));}
  });
  const motion=mode=>{
    if (prefs) prefs.setOverride('reducedMotion',mode);
    broadcastMotion(mode);
    announcements?.announce('Reduced motion '+(mode?'enabled':'disabled'));
  };
  const toggle=document.createElement('button'); toggle.type='button'; toggle.textContent='Reduce motion';
  toggle.setAttribute('aria-pressed',String(prefs?.getState().reducedMotion===true));
  const toggleMotion=()=>{const v=toggle.getAttribute('aria-pressed')!=='true'; toggle.setAttribute('aria-pressed',String(v)); motion(v);};
  toggle.addEventListener('click',toggleMotion);
  if(prefs) panel.insertBefore(toggle,status);
  // The control is also available while viewing anatomy or a data layer.
  const tools=document.createElement('div'); tools.className='atlas-access-tools';
  if(prefs) { viewportBar?.append(tools); tools.append(toggle); }
  const spatial=root.querySelector('.viewport');
  if(spatial) { spatial.tabIndex=0; spatial.setAttribute('aria-label','Spatial viewport; keyboard shortcuts available'); }
  const views=viewButtons.map((b,i)=>({id:b.dataset.view,label:b.textContent.trim(),index:String(i+1)}));
  const baseFocus=window.NTSSpatialA11yPrefs?.createFocusManager({doc:document});
  let deepFocus=null;
  const focusManager=baseFocus && {...baseFocus,
    saveFocus(fallback) {
      let el=document.activeElement;
      try {
        while(el?.tagName==='IFRAME' && el.contentDocument?.activeElement &&
          el.contentDocument.activeElement!==el.contentDocument.body) el=el.contentDocument.activeElement;
      } catch { /* inaccessible frames use the parent fallback */ }
      deepFocus=el; return baseFocus.saveFocus(fallback);
    },
    restoreFocus(fallback) {
      const el=deepFocus; deepFocus=null;
      if (el?.isConnected && !el.disabled && !el.hidden && typeof el.focus==='function') {
        try { el.focus(); return true; } catch { /* use parent fallback */ }
      }
      return baseFocus.restoreFocus(fallback);
    }
  };
  const helpButton=document.createElement('button'); helpButton.type='button'; helpButton.textContent='Keyboard shortcuts';
  const shortcuts=[
    {keys:'1–5',group:'Views',description:'Select a visualization view'},
    {keys:'[ / ]',group:'Views',description:'Cycle visualization views'},
    {keys:'Arrows',group:'Camera',description:'Orbit when viewport is focused'},
    {keys:'+ / −',group:'Camera',description:'Zoom'},
    {keys:'Home / 0',group:'Camera',description:'Reset camera'},
    {keys:'?',group:'Help',description:'Open keyboard shortcuts'},
    {keys:'Escape',group:'Help',description:'Close this dialog'}
  ];
  // The viewport is hidden while a research panel is open. Keep the dialog
  // outside it so the workspace shortcut remains visible and focusable.
  const help=focusManager && window.NTSSpatialKeyboardNav?.createShortcutDialog(panel.parentElement || panel,{doc:document,focusManager,shortcuts});
  const openHelp=()=>{helpButton.focus(); help?.open(helpButton);};
  if(help) {viewportBar?.append(helpButton); helpButton.addEventListener('click',openHelp);}
  const sendCamera=(type,extra={})=>{
    const event=new CustomEvent('nts:atlas-camera',{detail:{type,...extra},cancelable:true});
    if(!root.dispatchEvent(event))return;
    const frame=root.querySelector('#anatomy-frame').hidden?root.querySelector('#data-frame'):root.querySelector('#anatomy-frame');
    if(frame && !frame.hidden)frame.contentWindow?.postMessage({namespace:'nts-atlas',type,...extra},location.origin);
  };
  const keyboard=spatial && window.NTSSpatialKeyboardNav?.attachKeyboardNav(spatial,{
    stages:views, getSelectedStage:()=>viewButtons.find(b=>b.getAttribute('aria-pressed')==='true')?.dataset.view,
    selectStage:id=>viewButtons.find(b=>b.dataset.view===id)?.click(),
    setMode:()=>false,
    viewport:{reset:()=>root.querySelector('#reset-view').click(),
      zoomBy:f=>sendCamera('zoom',{factor:f}),orbitBy:(yaw,pitch)=>sendCamera('orbit',{yaw,pitch})},
    isReducedMotion:()=>prefs?.getState().reducedMotion===true,
    onAnnounce:(m,o)=>announcements?.announce(m,o),
    onFocusStageList:()=>viewButtons.find(b=>b.getAttribute('aria-pressed')==='true')?.focus(),
    customShortcuts:shortcuts,
    onToggleHelp:()=>help?help.open(helpButton):announcements?.announce('Use 1–5 to select a view, brackets to cycle, arrows to orbit, plus or minus to zoom, Home to reset.'),
    onRequestXR:()=>announcements?.announce('Immersive mode is not available in this atlas.')
  });
  const onWorkspaceHelp=event=>{
    if (event.key==='?' && !spatial?.contains(event.target) &&
      !window.NTSSpatialKeyboardNav?.shouldYieldToNativeControl(event)) keyboard?.handleKeydown(event);
  };
  root.addEventListener('keydown',onWorkspaceHelp);
  const onFrameLoad=e=>e.currentTarget.contentWindow?.postMessage(
    {namespace:'nts-atlas',type:'motion',reduced:prefs?.getState().reducedMotion===true},location.origin);
  const frames=[...root.querySelectorAll('iframe')];
  const nav=window.NTSSpatialKeyboardNav;
  const unbindFrames=nav && keyboard ? frames.map(frame=>bindFrameShortcuts(frame,{
    origin:location.origin,
    isActive:()=>!disposed && !viewport.hidden && !frame.hidden &&
      (root.querySelector('#anatomy-frame').hidden ? frame===root.querySelector('#data-frame') : frame===root.querySelector('#anatomy-frame')),
    shouldYield:nav.shouldYieldToNativeControl,
    handle:keyboard.handleKeydown
  })) : [];
  frames.forEach(f=>f.addEventListener('load',onFrameLoad));
  frames.forEach(f=>{onFrameLoad({currentTarget:f});
    f.contentWindow?.postMessage({namespace:'nts-atlas',type:'describe'},location.origin);});
  const inspectorHost=root.querySelector('#atlas-scientific-inspector');
  const scientificInspector=inspectorHost && window.NTSSciVizMount?.mountAtlasInspector(inspectorHost,{});
  const onSelection=e=>scientificInspector?.setSelection(e.detail);
  root.addEventListener('nts:validated-atlas-selection',onSelection);
  const destroy=()=>{disposed=true; mountedRoots.delete(root); cancel(); buttons.forEach((b,i)=>b.removeEventListener('click',openHandlers[i]));
    unbindFrames.forEach(stop=>stop());
    viewButtons.forEach(b=>b.removeEventListener('click',hide)); refresh.removeEventListener('click',reload);
    frames.forEach(f=>f.removeEventListener('load',onFrameLoad)); root.removeEventListener('nts:validated-atlas-selection',onSelection);
    root.removeEventListener('keydown',onWorkspaceHelp); scientificInspector?.destroy(); keyboard?.destroy(); help?.destroy(); helpButton.removeEventListener('click',openHelp); helpButton.remove(); tools.remove();
    toggle.removeEventListener('click',toggleMotion); toggle.remove(); back.removeEventListener('click',returnToView); back.remove(); heading.remove(); status.remove(); refresh.remove(); host.remove(); prefs?.destroy(); announcements?.destroy();};
  mountedRoots.set(root,destroy); return destroy;
}
if (typeof document!=='undefined') {
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',()=>mountResearchPanels(document),{once:true});
  else mountResearchPanels(document);
}

