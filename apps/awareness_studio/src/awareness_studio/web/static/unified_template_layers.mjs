// Reference-surface display adapter. No subject-to-template registration is inferred.
// Geometry is in display RAS (x right, y superior, z posterior), in mm.
import {boundSnapshot, projectedBandValues, validRendererExtras} from './unified_atlas_bridge.mjs';

const fail = reason => ({status:'ABSTAIN', reason, group:null});
const finite = n => typeof n === 'number' && Number.isFinite(n);
function decode(b64, Type) {
  if (typeof b64 !== 'string' || !b64.length) throw new Error('missing buffer');
  const binary=atob(b64), bytes=Uint8Array.from(binary,c=>c.charCodeAt(0));
  if (bytes.byteLength % Type.BYTES_PER_ELEMENT) throw new Error('invalid buffer length');
  return new Type(bytes.buffer);
}
export function decodeTemplate(raw) {
  try {
    const n=raw?.n_vertices, f=raw?.n_faces;
    if (!Number.isSafeInteger(n) || n<3 || n>65536 || !Number.isSafeInteger(f) || f<1 || f>200000)
      return fail('INVALID_TEMPLATE_COUNTS');
    const vertices=decode(raw.vertices_b64,Float32Array), faces=decode(raw.faces_b64,Uint16Array);
    const curvature=decode(raw.curv_b64,Float32Array);
    if (vertices.length!==3*n || faces.length!==3*f || curvature.length!==n ||
        !vertices.every(finite) || !curvature.every(finite) || !faces.every(i=>i<n))
      return fail('INVALID_TEMPLATE_BUFFERS');
    const positions=new Float32Array(3*n);
    for(let i=0;i<n;i++) {
      positions[3*i]=vertices[3*i]; positions[3*i+1]=vertices[3*i+2]; positions[3*i+2]=-vertices[3*i+1];
    }
    return {status:'AVAILABLE',positions,faces,curvature};
  } catch { return fail('INVALID_TEMPLATE_BUFFERS'); }
}

export function makeTemplateSurface(THREE, decoded) {
  if (decoded?.status!=='AVAILABLE') return fail(decoded?.reason || 'TEMPLATE_UNAVAILABLE');
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.BufferAttribute(decoded.positions,3));
  geometry.setIndex(new THREE.BufferAttribute(decoded.faces,1));
  geometry.computeVertexNormals(); geometry.computeBoundingSphere();
  const colors=new Float32Array(decoded.curvature.length*3);
  for(let i=0;i<decoded.curvature.length;i++) {
    const shade=Math.max(.22,Math.min(.65,.43+decoded.curvature[i]*.12));
    colors.set([shade*.86,shade*.94,shade],3*i);
  }
  geometry.setAttribute('color',new THREE.BufferAttribute(colors,3));
  const group=new THREE.Group();
  group.add(new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({vertexColors:true,side:THREE.DoubleSide,roughness:.8})));
  return {status:'AVAILABLE',group};
}

// This is a display projection of the declared 2D montage, NOT a source
// localization or an anatomical registration. All linked glyphs use the same
// selected snapshot and display mapping. Never project MNI or GLB coordinates here.
export function projectMontage(points, positions) {
  if (!Array.isArray(points) || !points.length || !positions?.length) return null;
  if (!Array.from(points).every(p=>Array.isArray(p) && p.length===2 && finite(p[0]) && finite(p[1]))) return null;
  const radius=Math.max(...points.map(p=>Math.hypot(...p)))*1.006;
  let superior=0;
  for(let i=1;i<positions.length;i+=3) superior=Math.max(superior,positions[i]);
  if (!(radius>0) || !(superior>0)) return null;
  const r=superior*1.04;
  return points.map(p=>projectPoint(p,radius,r));
}
function projectPoint([x,y],radius,r) {
  return [x*r/radius,Math.sqrt(Math.max(0,radius*radius-x*x-y*y))*r/radius,-y*r/radius];
}

export function selectedDisplayData({artifact,subject,condition,band,coords,triangles,positions}) {
  if (!['delta','theta','alpha','beta','gamma_low'].includes(band)) return fail('INVALID_BAND');
  // The exporter nests snapshots under subjects[].conditions rather than
  // repeating identity inside each snapshot. Bind only the unique enclosing
  // record; reject contradictory inner declarations instead of overwriting them.
  const matches=Array.isArray(artifact?.subjects)?artifact.subjects.filter(s=>s?.subject_id===subject):[];
  const raw=matches.length===1?matches[0].conditions?.[condition]:null;
  if(!raw || (raw.subject_id!==undefined && raw.subject_id!==subject) ||
    (raw.condition!==undefined && raw.condition!==condition)) return fail('UNBOUND_OR_INVALID_SNAPSHOT');
  const normalized={...artifact,subjects:[{subject_id:subject,conditions:{[condition]:{...raw,subject_id:subject,condition}}}]};
  const snap=boundSnapshot(normalized,subject,condition,coords,triangles);
  if (!snap || !validRendererExtras(snap)) return fail('UNBOUND_OR_INVALID_SNAPSHOT');
  const points=projectMontage(snap.channel_coordinates,positions);
  if (!points) return fail('INVALID_DISPLAY_PROJECTION');
  const zones=projectedBandValues(snap.zone_band_power,band);
  const radius=Math.max(...snap.channel_coordinates.map(p=>Math.hypot(...p)))*1.006;
  let superior=0;
  for(let i=1;i<positions.length;i+=3) superior=Math.max(superior,positions[i]);
  const zonePoints=zones.map(z=>{
    const xy=snap.zone_band_power?.[z.zone]?.centroid_xy;
    return {...z,position:xy ? projectPoint(xy,radius,superior*1.04) : null};
  });
  return {status:'AVAILABLE',subject,condition,band,points,zones:zonePoints,
    eegAvailable:zonePoints.some(z=>finite(z.value) && z.position!==null),
    triangles:snap.defects.triangle_indices,winding:snap.defects.signed_winding,
    cycles:snap.h1_cycles ?? null,projection:'SCHEMATIC_MONTAGE_DISPLAY',
    bandScope:'recording',topologyScope:'snapshot'};
}

export function makeTopologyGlyphs(THREE, data) {
  if (data?.status!=='AVAILABLE') return fail(data?.reason || 'DATA_UNAVAILABLE');
  const group=new THREE.Group(), vertices=[], colors=[];
  data.triangles.forEach((tri,i)=>{
    const w=data.winding[i];
    if (!finite(w) || Math.abs(w)<=.06) return;
    const color=new THREE.Color(w>0?0xffa14a:0x45baff);
    for(let j=0;j<3;j++) { vertices.push(...data.points[tri[j]],...data.points[tri[(j+1)%3]]); colors.push(color.r,color.g,color.b,color.r,color.g,color.b); }
  });
  if(vertices.length) {
    const geo=new THREE.BufferGeometry(); geo.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
    geo.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));
    group.add(new THREE.LineSegments(geo,new THREE.LineBasicMaterial({vertexColors:true})));
  }
  return {status:'AVAILABLE',group};
}

export function makeBandMarkers(THREE, data) {
  if (data?.status!=='AVAILABLE') return fail(data?.reason || 'DATA_UNAVAILABLE');
  const group=new THREE.Group();
  for(const z of data.zones) {
    if (!z.position || !finite(z.value)) continue;
    const color=new THREE.Color().setHSL((1-z.value)*.65,.85,.52);
    const mesh=new THREE.Mesh(new THREE.SphereGeometry(2.2,14,10),new THREE.MeshStandardMaterial({color,emissive:color,emissiveIntensity:.25}));
    mesh.position.set(...z.position); mesh.userData={id:z.zone,label:z.zone,value:z.value,unit:'relative power'}; group.add(mesh);
  }
  return {status:'AVAILABLE',group};
}

// Angular interpolation is a display convention, not cortical source estimation.
// Missing zones do not contribute; poorly covered vertices retain curvature shading.
export function paintTemplateSurface(THREE, group, data=null) {
  const mesh=group?.children?.[0], geom=mesh?.geometry;
  const positions=geom?.getAttribute('position'), colors=geom?.getAttribute('color');
  if (!positions || !colors) return false;
  if (!mesh.userData.baseColors) mesh.userData.baseColors=colors.array.slice();
  colors.array.set(mesh.userData.baseColors);
  const zones=data?.status==='AVAILABLE' ? data.zones.filter(z=>finite(z.value) && z.position) : [];
  const dirs=zones.map(z=>({dir:new THREE.Vector3(...z.position).normalize(),value:z.value}));
  const dir=new THREE.Vector3(), color=new THREE.Color(), base=new THREE.Color();
  const palette=[0x071a50,0x147bb2,0x29c7a1,0xf0c64d,0xe34337].map(c=>new THREE.Color(c));
  for(let i=0;i<positions.count && dirs.length;i++) {
    dir.fromBufferAttribute(positions,i).normalize();
    let sum=0, weight=0, best=0;
    for(const z of dirs) {
      const dot=Math.max(0,dir.dot(z.dir)), w=dot**12;
      best=Math.max(best,dot); sum+=w*z.value; weight+=w;
    }
    if (!weight) continue;
    const coverage=Math.max(0,Math.min(1,(best-.1)/.4));
    const t=Math.max(0,Math.min(1,sum/weight))*(palette.length-1);
    const j=Math.min(palette.length-2,Math.floor(t));
    color.copy(palette[j]).lerp(palette[j+1],t-j);
    base.fromArray(mesh.userData.baseColors,3*i).lerp(color,coverage*.9);
    colors.setXYZ(i,base.r,base.g,base.b);
  }
  colors.needsUpdate=true;
  return true;
}

export function makeBirthPairGlyphs(THREE, data) {
  if (data?.status!=='AVAILABLE') return fail(data?.reason || 'DATA_UNAVAILABLE');
  if (!Array.isArray(data.cycles)) return fail('H1_BIRTH_PAIRS_UNAVAILABLE');
  const vertices=[];
  // A birth pair is not a reconstructed cycle. Bound display workload explicitly.
  const cycles=[...data.cycles].sort((a,b)=>(b.death-b.birth)-(a.death-a.birth)).slice(0,24);
  for(const cycle of cycles) {
    const [a,b]=cycle.birth_cell || [];
    if (data.points[a] && data.points[b]) vertices.push(...data.points[a],...data.points[b]);
  }
  const group=new THREE.Group();
  if(vertices.length) {
    const geom=new THREE.BufferGeometry(); geom.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
    group.add(new THREE.LineSegments(geom,new THREE.LineBasicMaterial({color:0xd4a1ff,transparent:true,opacity:.8})));
  }
  return {status:'AVAILABLE',group,displayed:cycles.length,total:data.cycles.length};
}

export function disposeOwnedGroup(group) {
  group?.traverse?.(obj=>{
    obj.geometry?.dispose();
    for(const mat of Array.isArray(obj.material)?obj.material:[obj.material]) mat?.dispose();
  });
  group?.removeFromParent?.();
}
