import { validConnectomeEnvelope, validSchaefer100Graph } from './unified_atlas_bridge.mjs';

// Native atlas-space display only. The caller supplies Three and an explicit
// declaration binding the exported geometry to its source. No registration,
// anatomical localization, or physical verification is performed here.
const text = v => typeof v === 'string' && v.length > 0 && v.trim() === v;
const sha = v => typeof v === 'string' && /^[a-f0-9]{64}$/i.test(v);
const fail = reason => ({ status: 'ABSTAIN', reason });
const FRAME = 'MNI152NLin6Asym_mm';
// Exact per-subject lookup. No wildcard, group inference, or legacy fallback.
// The envelope is caller supplied and is not a trusted signature.
export function resolveNativeProvenance(envelope, selector) {
  const fields=['dataset','atlas','session','subject_id','group'];
  if (envelope?.schema_version !== 'nts.native-connectome-provenance/v1' ||
      !Array.isArray(envelope.records) || !selector || !fields.every(k=>text(selector[k]))) return null;
  const seen=new Set(); let match=null;
  for (let i=0;i<envelope.records.length;i++) {
    if (!Object.hasOwn(envelope.records,i)) return null;
    const row=envelope.records[i];
    if (!row || !fields.every(k=>text(row[k]))) return null;
    const key=JSON.stringify(fields.map(k=>row[k]));
    if (seen.has(key)) return null;
    seen.add(key);
    if (fields.every(k=>row[k]===selector[k])) match=row;
  }
  return match ? {...match} : null;
}
// Hash the exact UTF-8 JSON text supplied by the caller. This authenticates
// neither the source nor the frame declaration; the expected digest must come
// from an independently reviewed manifest to establish provenance.
export async function nativeArtifactDigest(artifactJson) {
  if (typeof artifactJson !== 'string' || !globalThis.crypto?.subtle) return null;
  const hash = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(artifactJson));
  return Array.from(new Uint8Array(hash), b=>b.toString(16).padStart(2,'0')).join('');
}
// Ordered v1 graph tuple, not the original recording or file.
export async function nativeGraphDigest(graph) {
  if (!validSchaefer100Graph(graph) || !globalThis.crypto?.subtle) return null;
  const bytes = new TextEncoder().encode(JSON.stringify([FRAME, graph.labels, graph.centroids,
    graph.edges.map(e=>[e.source,e.target,e.weight])]));
  const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), b=>b.toString(16).padStart(2,'0')).join('');
}

export async function prepareNativeConnectome(request = {}) {
 try {
  const { artifactJson, frameEvidenceJson, subjectId, provenance:direct, provenanceEnvelope, selector, threshold = 0.3 } = request;
  if (direct !== undefined && provenanceEnvelope !== undefined) return fail('ambiguous_provenance');
  const provenance=provenanceEnvelope === undefined ? direct : resolveNativeProvenance(provenanceEnvelope, selector);
  if (provenanceEnvelope !== undefined && (!provenance || provenance.subject_id !== subjectId)) return fail('unbound_subject_provenance');
  if (request.payload !== undefined || typeof artifactJson !== 'string' || !provenance ||
      !sha(provenance.source_sha256) || !text(provenance.frame_evidence_ref) ||
      !sha(provenance.frame_evidence_sha256) || typeof frameEvidenceJson !== 'string') return fail('unbound_artifact');
  // Snapshot the declaration and parse only the bytes whose digest is checked.
  const declaration = { ...provenance };
  const payload = JSON.parse(artifactJson);
  const evidence = JSON.parse(frameEvidenceJson);
  if (evidence?.schema_version !== 'nts.native-connectome-frame/v1' ||
      evidence.artifact_sha256?.toLowerCase() !== declaration.source_sha256.toLowerCase() ||
      !['dataset','atlas','session','subject_id','group','coordinate_frame','units','orientation','graph_sha256']
        .every(key => evidence[key] === declaration[key])) return fail('frame_evidence_mismatch');
  if (!validConnectomeEnvelope(payload)) return fail('invalid_connectome_envelope');
  if (!text(subjectId) || !Number.isFinite(threshold) || threshold < 0 || threshold > 1) return fail('invalid_selection_or_threshold');
  const record = payload.subjects.find(s => s.id === subjectId);
  if (!record || !validSchaefer100Graph(record.graph)) return fail('invalid_subject_graph');
  // The exporter discards edges below its threshold before rounding. A lower
  // display threshold cannot recover them, even with a valid graph digest.
  const floor=payload.edge_threshold, graphFloor=record.graph.edge_threshold;
  if (!Number.isFinite(floor) || floor < 0 || floor > 1 || graphFloor !== floor ||
      record.graph.n_regions !== record.graph.centroids.length ||
      record.graph.n_edges_shown !== record.graph.edges.length) return fail('unbound_edge_coverage');
  if (threshold < floor) return fail('threshold_below_export_floor');
  // Legacy exports have no frame. A separately supplied declaration must bind
  // the exact graph and source; a frame inferred from the atlas name is unsafe.
  if (!text(declaration.source_ref) || !sha(declaration.graph_sha256) ||
      declaration.dataset !== payload.dataset || declaration.atlas !== payload.atlas ||
      declaration.session !== payload.session || declaration.subject_id !== record.id ||
      declaration.group !== record.group || declaration.coordinate_frame !== FRAME ||
      declaration.units !== 'mm' || declaration.orientation !== 'RAS+' ||
      (payload.coordinate_frame != null && payload.coordinate_frame !== FRAME) ||
      (record.graph.coordinate_frame != null && record.graph.coordinate_frame !== FRAME)) return fail('unbound_native_space');
  // Snapshot caller-owned values before the asynchronous digest.
  const graph = {centroids:record.graph.centroids.map(p=>p.slice()), labels:record.graph.labels.slice(),
    edges:record.graph.edges.map(e=>({source:e.source,target:e.target,weight:e.weight}))};
  const metadata = { dataset:payload.dataset, atlas:payload.atlas, session:payload.session, subject_id:record.id,
    group:record.group, coordinate_frame:FRAME, units:'mm', orientation:'RAS+', edge_units:'correlation',
    threshold, export_edge_threshold:floor, edge_coverage:'threshold_truncated',
    display_mode:'native_space_unregistered', source_ref:declaration.source_ref, source_sha256:declaration.source_sha256.toLowerCase(),
    frame_evidence_ref:declaration.frame_evidence_ref, frame_evidence_sha256:declaration.frame_evidence_sha256.toLowerCase(),
    graph_sha256:declaration.graph_sha256.toLowerCase(), provenance_authenticated:false, anatomical_registration_verified:false };
  if (await nativeArtifactDigest(artifactJson) !== metadata.source_sha256) return fail('artifact_digest_mismatch');
  if (await nativeArtifactDigest(frameEvidenceJson) !== metadata.frame_evidence_sha256) return fail('frame_evidence_digest_mismatch');
  if (await nativeGraphDigest(graph) !== metadata.graph_sha256) return fail('graph_digest_mismatch');
  const edges = graph.edges.filter(e => Math.abs(e.weight) >= threshold && e.weight !== 0)
    .map(e => ({ source:e.source, target:e.target, weight:e.weight }));
  return { status:'READY', centroids:graph.centroids.map(p=>p.slice()), labels:graph.labels.slice(), edges,
    metadata,
    standing:'HOLD / CONDITIONAL', scientific_pass:false, asankhata_firewall_intact:true,
    numerical_mode:'DIAGNOSTIC_FLOAT_ONLY' };
 } catch (_) { return fail('invalid_connectome_contract'); }
}

/** Mount a group in a caller-owned Three scene. Coordinates are displayed in a
 * fixed RAS -> Three basis (R,S,-A), without warping or fitting to anatomy.
 * The caller owns rendering, camera, pointer conversion and scene lifetime.
 * pick(raycaster) returns a parcel record or null; dispose is idempotent.
 */
export async function mountNativeConnectome(options = {}) {
  const { THREE, parent, ...request } = options ?? {};
  const prepared = await prepareNativeConnectome(request);
  if (prepared.status !== 'READY') return prepared;
  if (!THREE || !parent || typeof parent.add !== 'function' || typeof parent.remove !== 'function') return fail('missing_renderer');
  let group;
  try { group = new THREE.Group(); } catch (_) { return fail('renderer_initialization_failed'); }
  const nodes = [], resources = [];
  let disposed = false;
  const track = value => { resources.push(value); return value; };
  const clear = () => {
    if (disposed) return;
    disposed = true;
    for (const r of resources) { try { r.dispose(); } catch (_) { /* continue cleanup */ } }
    try { parent.remove(group); } catch (_) { /* caller-owned parent */ }
  };
  const vector = p => new THREE.Vector3(p[0], p[2], -p[1]);
  try {
    const positions = prepared.centroids.map(vector);
    const box = new THREE.Box3().setFromPoints(positions);
    const radius = Math.max(0.5, box.getSize(new THREE.Vector3()).length()/170);
    const sphere = track(new THREE.SphereGeometry(radius, 12, 8));
    const nodeMat = track(new THREE.MeshStandardMaterial({color:0x65e2cc}));
    positions.forEach((p,i) => {
      const mesh = new THREE.Mesh(sphere,nodeMat); mesh.position.copy(p);
      mesh.userData.parcelIndex=i; group.add(mesh); nodes.push(mesh);
    });
    const xyz=[], rgb=[];
    const positive = new THREE.Color(0x4adbd0), negative = new THREE.Color(0xff866f);
    prepared.edges.forEach(e=>{
      const c=e.weight>0?positive:negative;
      for (const p of [positions[e.source],positions[e.target]]) { xyz.push(p.x,p.y,p.z); rgb.push(c.r,c.g,c.b); }
    });
    const geometry=track(new THREE.BufferGeometry());
    geometry.setAttribute('position',new THREE.Float32BufferAttribute(xyz,3));
    geometry.setAttribute('color',new THREE.Float32BufferAttribute(rgb,3));
    const lineMat=track(new THREE.LineBasicMaterial({vertexColors:true,transparent:true,opacity:0.52,depthWrite:false}));
    group.add(new THREE.LineSegments(geometry,lineMat));
    parent.add(group);
  } catch (_) {
    clear(); return fail('renderer_initialization_failed');
  }
  return { status:'MOUNTED', group, metadata:prepared.metadata,
    pick(raycaster) {
      if (disposed || !raycaster || typeof raycaster.intersectObjects !== 'function') return null;
      const hit=raycaster.intersectObjects(nodes)[0];
      const i=hit?.object?.userData?.parcelIndex;
      if (!Number.isSafeInteger(i) || i<0 || i>=nodes.length || hit.object!==nodes[i]) return null;
      return {index:i,label:prepared.labels[i],centroid:prepared.centroids[i].slice(), ...prepared.metadata};
    },
    dispose() { if (!disposed) clear(); }
  };
}
