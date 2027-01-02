// Reference display only. The caller supplies pinned asset bytes and a locally
// configured GLTFLoader (including its Draco decoder). No network is initiated here.
const envelope = Object.freeze({ governance_status:'HOLD / CONDITIONAL', scientific_pass:false,
  asankhata_firewall_intact:true, diagnostic_mode:'DIAGNOSTIC_FLOAT_ONLY' });
const mountedLayers = new WeakMap();

function copyBytes(value) {
  if (value instanceof ArrayBuffer) return value.slice(0);
  if (ArrayBuffer.isView(value)) return Uint8Array.from(new Uint8Array(value.buffer,value.byteOffset,value.byteLength)).buffer;
  throw new TypeError('Expected asset bytes');
}

async function digest(bytes, cryptoApi) {
  if (!cryptoApi?.subtle) throw new Error('SHA-256 unavailable');
  const result = await cryptoApi.subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(result), b=>b.toString(16).padStart(2,'0')).join('');
}

function release(root) {
  const geometries = new Set(), materials = new Set(), textures = new Set();
  root?.traverse?.(obj=>{
    if (obj.geometry) geometries.add(obj.geometry);
    for (const mat of Array.isArray(obj.material) ? obj.material : [obj.material]) {
      if (!mat) continue;
      materials.add(mat);
      for (const v of Object.values(mat)) if (v?.isTexture) textures.add(v);
    }
  });
  for (const x of textures) x.dispose?.();
  for (const x of materials) x.dispose?.();
  for (const x of geometries) x.dispose?.();
}

function structureId(object) {
  for (let node=object;node;node=node.parent) {
    if (Number.isSafeInteger(node.userData?.bx_id)) return node.userData.bx_id;
  }
  return null;
}

export async function mountReferenceAnatomy({ glbBytes, manifestBytes, loader, scene, sceneLayer,
  provenance = globalThis.NTSAnatomyProvenance, hierarchyLod = globalThis.NTSAnatomyHierarchyLOD,
  bridge = globalThis.NTSAnatomyRegistrationBridge, cryptoApi = globalThis.crypto, signal } = {}) {
  const pinned = provenance?.COMMITTED_BRAIN_GLB_METADATA;
  if (!pinned || typeof bridge?.createAtlasRegistrationContext !== 'function' || !hierarchyLod ||
      typeof loader?.parseAsync !== 'function' || !scene?.add || !scene?.remove || !sceneLayer?.setMeshes)
    throw new TypeError('Reference provenance, bridge, hierarchy, loader, scene and scene layer are required');
  if (mountedLayers.has(sceneLayer)) throw new Error('Reference scene layer already mounted');
  const glb=copyBytes(glbBytes), manifest=copyBytes(manifestBytes);
  const checkAbort=()=>{if(signal?.aborted) throw new Error('Reference mount aborted');};
  checkAbort();
  const [gHash,mHash]=await Promise.all([digest(glb,cryptoApi),digest(manifest,cryptoApi)]);
  checkAbort();
  if (gHash !== pinned.brain_glb_sha256 || mHash !== pinned.manifest_sha256)
    throw new Error('Reference asset digest mismatch');
  const data=JSON.parse(new TextDecoder().decode(manifest));
  const context=bridge.createAtlasRegistrationContext({manifestData:data,glbBuffer:glb,
    manifestSha256:mHash,glbSha256:gHash,deps:{provenance,hierarchyLod}});
  if (!context.ok || !context.glb_audit?.alignment_ok || !context.glb_mesh_stats?.ok)
    throw new Error('Reference manifest/mesh alignment unavailable');
  const gltf=await loader.parseAsync(glb,'');
  const root=gltf?.scene;
  try {
    checkAbort();
    if (!root || typeof root.traverse !== 'function') throw new Error('Reference scene unavailable');
    const entries=[], seen=new Set(), counts=new Map();
    root.traverse(mesh=>{
      if (!mesh.isMesh) return;
      const id=structureId(mesh), stat=id === null ? null : context.glb_mesh_stats.mesh_stats_by_id[id];
      if (!stat || seen.has(mesh)) throw new Error('Unbound reference mesh');
      const geo=mesh.geometry, pos=geo?.getAttribute?.('position') ?? geo?.attributes?.position;
      const idx=geo?.getIndex?.() ?? geo?.index;
      const count=idx ? idx.count : pos?.count;
      if (!Number.isSafeInteger(count) || count < 0 || count % 3 !== 0) throw new Error('Invalid reference triangles');
      seen.add(mesh); entries.push({id,mesh}); counts.set(id,(counts.get(id)||0)+count/3);
    });
    for (const [id,stat] of Object.entries(context.glb_mesh_stats.mesh_stats_by_id))
      if (!counts.has(Number(id)) || counts.get(Number(id)) !== stat.triangles)
        throw new Error(`Decoded reference triangle count mismatch for ${id}`);
    if (!entries.length) throw new Error('Empty reference scene');
    if (mountedLayers.has(sceneLayer)) throw new Error('Reference scene layer already mounted');
    scene.add(root);
    if (!sceneLayer.setMeshes(entries)) throw new Error('Reference LOD rejected');
    mountedLayers.set(sceneLayer, root);
    let disposed=false;
    return Object.freeze({ root, context, provenance:Object.freeze({asset_id:pinned.asset_id,
      glb_sha256:gHash, manifest_sha256:mHash, coordinate_frame:'GLB_SCENE_LOCAL', units:'m',
      orientation:'UNSPECIFIED', registration_status:'UNREGISTERED_DISPLAY_ASSET',
      license:pinned.license, additional_terms:pinned.additional_terms, attribution:pinned.attribution,
      subject_registration_verified:false, allow_overlay:false, governance:envelope}),
      dispose() { if(disposed) return; disposed=true;
        if (mountedLayers.get(sceneLayer) === root) { mountedLayers.delete(sceneLayer); sceneLayer.setMeshes([]); }
        scene.remove(root); release(root); } });
  } catch (error) {
    if (root) { scene.remove(root); release(root); }
    throw error;
  }
}
