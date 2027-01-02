// Native voxel display only. The caller supplies decoded, scaled NIfTI values
// and the selected header transform; this module never fetches or registers.
const axes = {k:[0,1,2], j:[0,2,1], i:[1,2,0]};
const spatialUnits = {mm:1, meter:1000, micron:0.001};
const numericArray = a => ArrayBuffer.isView(a) && !(a instanceof DataView) &&
  !(typeof BigInt64Array !== 'undefined' && (a instanceof BigInt64Array || a instanceof BigUint64Array));
const nonempty = s => typeof s==='string' && s.trim().length>0;
const unavailable = reason => ({status:'UNAVAILABLE',reason});

// Affine maps zero-based voxel centres into the declared NIfTI world frame.
// Return millimetres, including translation. No identity fallback is permitted.
export function validateNativeVolume(input) {
  if (!input || input.kind!=='native-voxel-volume') return unavailable('No native voxel volume supplied.');
  const {shape,values,affine,transform,space,spatialUnit,valueUnit,displayRange,sourceId}=input;
  if (!nonempty(sourceId) || !nonempty(valueUnit) || !space || space.kind!=='native' || !nonempty(space.id))
    return unavailable('Source, value units and native coordinate frame are required.');
  if (!Array.isArray(shape) || ![3,4].includes(shape.length) ||
      !Array.from(shape).every(n=>Number.isSafeInteger(n) && n>0 && n<=8192))
    return unavailable('A supported 3D or 4D voxel shape is required.');
  // Bound the largest canvas allocation; this is a display resource limit.
  if (Math.max(shape[0]*shape[1],shape[0]*shape[2],shape[1]*shape[2])>4194304)
    return unavailable('Voxel plane exceeds the display allocation limit.');
  const count=shape.reduce((a,b)=>a*b,1);
  if (!Number.isSafeInteger(count) || !numericArray(values) || values.length!==count)
    return unavailable('Decoded voxel count does not match the shape.');
  // NIfTI code 1 is scanner anatomical. Other codes can describe aligned
  // or template spaces and cannot establish a native frame for this view.
  if (!transform || !['sform','qform'].includes(transform.kind) || transform.code!==1)
    return unavailable('A scanner-anatomical NIfTI sform or qform is required.');
  const scale=Object.hasOwn(spatialUnits,spatialUnit)?spatialUnits[spatialUnit]:null;
  if (!scale || !Array.isArray(affine) || affine.length!==4 ||
      !Array.from(affine).every(r=>Array.isArray(r) && r.length===4 && Array.from(r).every(Number.isFinite)) ||
      affine[3].some((v,i)=>v!==[0,0,0,1][i]))
    return unavailable('A finite homogeneous affine and supported spatial units are required.');
  const mm=affine.map((row,i)=>row.map(v=>i<3?v*scale:v));
  if (!mm.every(r=>r.every(Number.isFinite))) return unavailable('Affine is outside the supported numeric range.');
  const magnitude=Math.max(...mm.slice(0,3).flatMap(r=>r.slice(0,3).map(Math.abs)));
  if (!magnitude) return unavailable('Affine is singular.');
  const [[a,b,c],[d,e,f],[g,h,i]]=mm.slice(0,3).map(r=>r.slice(0,3).map(v=>v/magnitude));
  const det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g);
  if (!Number.isFinite(det) || Math.abs(det)<=Number.EPSILON*16)
    return unavailable('Affine is singular or numerically ill-conditioned.');
  for(const x of [0,shape[0]-1]) for(const y of [0,shape[1]-1]) for(const z of [0,shape[2]-1])
    if(!voxelToWorld(mm,[x,y,z]).every(Number.isFinite)) return unavailable('World coordinates overflow.');
  if (!Array.isArray(displayRange) || displayRange.length!==2 || !displayRange.every(Number.isFinite) ||
      displayRange[0]>=displayRange[1] || !Number.isFinite(displayRange[1]-displayRange[0]))
    return unavailable('A finite increasing display range is required.');
  return {status:'AVAILABLE',volume:{shape:[...shape.slice(0,3),shape[3]??1],values,
    affineMM:mm,transform:{kind:transform.kind,code:transform.code},space:{id:space.id,kind:'native'},
    sourceId,valueUnit,displayRange:[...displayRange]}};
}

export function voxelToWorld(affine,ijk) {
  return affine.slice(0,3).map(r=>r[0]*ijk[0]+r[1]*ijk[1]+r[2]*ijk[2]+r[3]);
}

// Voxel-index planes, not world-aligned anatomical planes for oblique affines.
export function sliceIndex(plane,column,row,slice,frame,shape) {
  if (!Object.hasOwn(axes,plane)) return null;
  const [u,v,w]=axes[plane], ijk=[0,0,0];
  ijk[u]=column;ijk[v]=row;ijk[w]=slice;
  if (![...ijk,frame].every((n,k)=>Number.isSafeInteger(n) && n>=0 && n<shape[k])) return null;
  const [x,y,z]=ijk;
  return {ijk,index:x+shape[0]*(y+shape[1]*(z+shape[2]*frame))};
}

// Mounts a local, accessible display. The caller owns loading, provenance and
// disposal of decoded values. Registration is intentionally unsupported.
export function mountNativeVolume(root) {
  const doc=root.ownerDocument;
  const el=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const container=el('section'), title=el('h2','Native voxel volume'), status=el('p');
  status.setAttribute('role','status');container.setAttribute('aria-label','Native voxel volume');
  const note=el('p','Voxel-index planes · no cross-subject or template registration.');
  const plane=el('select'), slice=el('input'), frame=el('input');
  for(const [id,label] of [['k','k plane (i × j)'],['j','j plane (i × k)'],['i','i plane (j × k)']]) {
    const o=el('option',label);o.value=id;plane.append(o);
  }
  slice.type=frame.type='range';slice.min=frame.min='0';slice.step=frame.step='1';
  const controls=el('div');
  for(const [label,control] of [['Voxel plane',plane],['Slice index',slice],['Frame index',frame]]) {
    const lab=el('label',label+' ');lab.append(control);controls.append(lab);
  }
  const canvas=el('canvas');canvas.tabIndex=0;
  canvas.style.maxWidth='100%';canvas.style.height='auto';canvas.style.imageRendering='pixelated';
  canvas.setAttribute('aria-label','Voxel slice. Use arrow keys to move the selected voxel.');
  const detail=el('p');detail.setAttribute('aria-live','polite');
  const registration=el('p','Registered view unavailable: no validated registration supplied.');
  container.append(title,note,status,controls,canvas,detail,registration);root.append(container);
  let volume=null, selected=[0,0], disposed=false;
  const hide=()=>{controls.hidden=true;canvas.hidden=true;detail.textContent='';};
  function render() {
    if(!volume || disposed) return;
    const p=plane.value || 'k', [u,v,w]=axes[p], shape=volume.shape;
    slice.max=String(shape[w]-1);frame.max=String(shape[3]-1);
    const s=Number(slice.value), t=Number(frame.value);
    selected=[Math.min(selected[0],shape[u]-1),Math.min(selected[1],shape[v]-1)];
    canvas.width=shape[u];canvas.height=shape[v];
    const ctx=canvas.getContext('2d');
    if(!ctx) {status.textContent='Unavailable: 2D canvas is not supported.';canvas.hidden=true;detail.textContent='';return false;}
    canvas.hidden=false;
    const image=ctx.createImageData(canvas.width,canvas.height), [lo,hi]=volume.displayRange;
    for(let row=0;row<shape[v];row++) for(let col=0;col<shape[u];col++) {
      const hit=sliceIndex(p,col,row,s,t,shape), value=volume.values[hit.index], n=4*(col+shape[u]*row);
      if(!Number.isFinite(value)) {image.data.set([160,40,130,255],n);continue;}
      const gray=Math.round(255*Math.max(0,Math.min(1,(value-lo)/(hi-lo))));
      image.data.set([gray,gray,gray,255],n);
    }
    ctx.putImageData(image,0,0);
    const hit=sliceIndex(p,selected[0],selected[1],s,t,shape);
    if(!hit) {detail.textContent='Selection unavailable.';return;}
    const world=voxelToWorld(volume.affineMM,hit.ijk).map(n=>n.toFixed(3));
    const value=volume.values[hit.index];
    detail.textContent='Voxel ['+hit.ijk.join(', ')+'] · '+volume.space.id+' ['+world.join(', ')+'] mm · frame '+t+
      ' · '+(Number.isFinite(value)?value+' '+volume.valueUnit:'missing value');
    status.textContent=volume.sourceId+' · '+volume.transform.kind+' · slice '+s+' / '+slice.max+' · frame '+t+' / '+frame.max;
    return true;
  }
  function resetPlane() {selected=[0,0];slice.value='0';render();}
  function key(e) {
    const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
    if(!delta || !volume || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const [u,v]=axes[plane.value || 'k'];
    selected=[Math.max(0,Math.min(volume.shape[u]-1,selected[0]+delta[0])),
      Math.max(0,Math.min(volume.shape[v]-1,selected[1]+delta[1]))];
    e.preventDefault();render();
  }
  function click(e) {
    if(!volume) return;
    const rect=canvas.getBoundingClientRect();
    if(!rect.width || !rect.height) return;
    const [u,v]=axes[plane.value || 'k'];
    selected=[Math.max(0,Math.min(volume.shape[u]-1,Math.floor((e.clientX-rect.left)/rect.width*volume.shape[u]))),
      Math.max(0,Math.min(volume.shape[v]-1,Math.floor((e.clientY-rect.top)/rect.height*volume.shape[v])))];
    render();
  }
  plane.addEventListener('change',resetPlane);slice.addEventListener('input',render);
  frame.addEventListener('input',render);canvas.addEventListener('keydown',key);canvas.addEventListener('click',click);
  hide();status.textContent='Unavailable: no native voxel volume supplied.';
  return {
    setVolume(input) {
      if(disposed) return unavailable('View destroyed.');
      const result=validateNativeVolume(input);volume=result.status==='AVAILABLE'?result.volume:null;
      if(!volume) {hide();canvas.width=canvas.height=0;status.textContent='Unavailable: '+result.reason;return result;}
      controls.hidden=false;canvas.hidden=false;plane.value='k';slice.value=frame.value='0';selected=[0,0];
      if(render()===false) {volume=null;hide();return unavailable('2D canvas is not supported.');}
      return {status:'AVAILABLE'};
    },
    destroy() {
      if(disposed) return;disposed=true;volume=null;
      plane.removeEventListener('change',resetPlane);slice.removeEventListener('input',render);
      frame.removeEventListener('input',render);canvas.removeEventListener('keydown',key);canvas.removeEventListener('click',click);
      container.remove();
    }
  };
}
