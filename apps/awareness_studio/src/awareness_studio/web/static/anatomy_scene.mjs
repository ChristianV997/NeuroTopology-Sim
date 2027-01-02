// Caller owns Three.js, renderer, controls, meshes and their GPU resources.
// This layer manages visibility, camera and picking for reference scene objects.
const governance = Object.freeze({ governance_status: 'HOLD / CONDITIONAL', scientific_pass: false,
  asankhata_firewall_intact: true, diagnostic_mode: 'DIAGNOSTIC_FLOAT_ONLY' });

function measuredGeometry(mesh) {
  const geometry = mesh?.geometry;
  const position = geometry?.getAttribute?.('position') ?? geometry?.attributes?.position;
  const index = geometry?.getIndex?.() ?? geometry?.index;
  const vertices = position?.count;
  const elements = index ? index.count : vertices;
  if (!Number.isSafeInteger(vertices) || vertices < 0 || !Number.isSafeInteger(elements) || elements < 0) return null;
  // Count geometry triangles, not rendered instances or material draw calls.
  return { vertices, triangles: Math.floor(elements / 3) };
}

export function createAnatomyScene({ THREE, renderer, camera, controls, hierarchyLod, manifestData,
  onSelect = () => {}, onRender = () => {} } = {}) {
  if (!THREE || !renderer?.domElement || !camera || !controls || typeof hierarchyLod?.planGeometryLoad !== 'function')
    throw new TypeError('Three.js, renderer, camera, controls and hierarchy LOD are required');
  const canvas = renderer.domElement;
  const raycaster = new THREE.Raycaster();
  let entries = [], stats = Object.create(null), selected = null, tier = 'fine';
  const layers = new Map();
  let activeLayer = null;
  let visible = true, disposed = false, lost = false, reduced = false, plan = null, down = null;
  let savedMotion = null;
  const home = { position: camera.position?.clone?.(), target: controls.target?.clone?.() };
  const usable = () => !disposed;
  const render = () => {
    if (usable() && visible && !lost && typeof onRender === 'function') onRender();
  };
  const apply = () => {
    if (!usable()) return false;
    const raw = Array.isArray(manifestData?.nodes) ? manifestData.nodes : manifestData?.structures;
    if (!Array.isArray(raw)) { plan = null; return false; }
    const registered = { structures: raw.filter(n => n && Object.hasOwn(stats, String(n.id))) };
    const full=tier==='full';
    const next = hierarchyLod.planGeometryLoad(registered, { tier:full?'fine':tier, meshStatsById: stats,
      ...(full?{maxMeshes:Object.keys(stats).length,maxTriangles:Object.values(stats).reduce((n,s)=>n+s.triangles,0)}:{}) });
    if (!next?.ok) { plan = null; for (const e of entries) e.mesh.visible = false; render(); return false; }
    const ids = new Set(next.loaded_ids.map(String));
    if (selected !== null && Object.hasOwn(stats, selected)) ids.add(selected);
    for (const e of entries) e.mesh.visible = activeLayer === null && ids.has(e.id);
    plan = next;
    render();
    return true;
  };
  function setMeshes(input) {
    if (!usable()) return false;
    if (!Array.isArray(input)) throw new TypeError('Expected an array of {id, mesh}');
    const nextStats = Object.create(null), seen = new Set();
    const next = Array.from(input, e => {
      if (!e || !['string','number'].includes(typeof e.id) || String(e.id).trim() === '' || !e.mesh || seen.has(e.mesh))
        throw new TypeError('Each mesh requires a unique object and a structure ID');
      if (typeof e.id === 'number' && !Number.isSafeInteger(e.id)) throw new TypeError('Numeric IDs must be safe integers');
      const id = String(e.id), measure = measuredGeometry(e.mesh);
      if (!measure) throw new TypeError('Mesh requires measurable BufferGeometry');
      seen.add(e.mesh);
      const s = nextStats[id] ?? (nextStats[id] = { vertices: 0, triangles: 0 });
      s.vertices += measure.vertices; s.triangles += measure.triangles;
      return { id, mesh: e.mesh };
    });
    for (const e of entries) if (!seen.has(e.mesh)) e.mesh.visible = false;
    entries = next; stats = nextStats;
    if (selected !== null && !Object.hasOwn(stats, selected)) selected = null;
    return apply();
  }
  function setTier(value) {
    if (!usable() || !['coarse','medium','fine','full'].includes(value)) return false;
    tier = value; return apply();
  }
  function select(id) {
    if (!usable()) return false;
    const key = id === null ? null : String(id);
    if (key !== null && !(activeLayer === null ? Object.hasOwn(stats, key) :
      layers.get(activeLayer)?.objects.some(e => e.id === key))) return false;
    selected = key; return apply();
  }
  // Layer groups are attached by the caller. No transforms or GPU resources are owned here.
  function setLayer(id, group, { getId = object => object.userData?.structureId } = {}) {
    if (!usable()) return false;
    if (typeof id !== 'string' || !id.trim() || !group || typeof group.traverse !== 'function' || typeof getId !== 'function')
      throw new TypeError('Layer requires an ID, Object3D group and ID resolver');
    for (const [key, layer] of layers) if (key !== id && layer.group === group)
      throw new TypeError('A group cannot belong to two layers');
    const objects = [];
    group.traverse(object => {
      if (!object.isMesh) return;
      const key = getId(object);
      if (key !== null && key !== undefined && String(key).trim()) objects.push({ id: String(key), mesh: object });
    });
    const previous = layers.get(id);
    if (previous && previous.group !== group) previous.group.visible = false;
    layers.set(id, { group, objects });
    group.visible = activeLayer === id;
    render();
    return true;
  }
  function setActiveLayer(id) {
    if (!usable() || (id !== null && !layers.has(id))) return false;
    activeLayer = id;
    selected = null;
    for (const [key, layer] of layers) layer.group.visible = key === id;
    return apply();
  }
  function removeLayer(id) {
    if (!usable() || !layers.has(id)) return false;
    layers.get(id).group.visible = false;
    layers.delete(id);
    if (activeLayer === id) { activeLayer = null; return apply(); }
    render(); return true;
  }
  function activeEntries() {
    return activeLayer === null ? entries : (layers.get(activeLayer)?.objects ?? []);
  }
  function fit({ ids } = {}) {
    if (!usable()) return false;
    const wanted = ids ? new Set(ids.map(String)) : null;
    const meshes = activeEntries().filter(e => wanted ? wanted.has(e.id) : e.mesh.visible !== false).map(e => e.mesh);
    if (!meshes.length) return false;
    const box = new THREE.Box3();
    for (const mesh of meshes) box.expandByObject(mesh);
    if (box.isEmpty()) return false;
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    if (!(sphere.radius > 0) || !Number.isFinite(sphere.radius)) return false;
    const direction = camera.position.clone().sub(controls.target);
    if (direction.lengthSq() === 0) direction.set(0, 0, 1);
    direction.normalize();
    const vfov = THREE.MathUtils.degToRad(camera.fov) / 2;
    const hfov = Math.atan(Math.tan(vfov) * (camera.aspect || 1));
    const distance = sphere.radius / Math.sin(Math.min(vfov, hfov));
    if (!Number.isFinite(distance) || distance <= 0) return false;
    controls.target.copy(sphere.center);
    camera.position.copy(direction.multiplyScalar(distance).add(sphere.center));
    controls.update(); render(); return true;
  }
  function pointerDown(e) { if (e.button === 0) down = [e.clientX, e.clientY, e.pointerId]; }
  function pointerUp(e) {
    const start = down; down = null;
    if (!start || !visible || lost || disposed || e.button !== 0 || e.pointerId !== start[2] ||
        Math.hypot(e.clientX-start[0], e.clientY-start[1]) > 4) return;
    const rect = canvas.getBoundingClientRect();
    if (!(rect.width > 0 && rect.height > 0)) return;
    raycaster.setFromCamera({x: 2*(e.clientX-rect.left)/rect.width-1,
      y: 1-2*(e.clientY-rect.top)/rect.height}, camera);
    const pickable = activeEntries().filter(item => {
      for (let obj = item.mesh; obj; obj = obj.parent) if (obj.visible === false) return false;
      return true;
    });
    const hits = raycaster.intersectObjects(pickable.map(item => item.mesh), false);
    const hit = hits.length && pickable.find(item => item.mesh === hits[0].object);
    if (hit && select(hit.id)) onSelect(hit.id, { layerId: activeLayer });
  }
  const cancel = () => { down = null; };
  const contextLost = e => { e.preventDefault(); lost = true; cancel(); };
  const contextRestored = () => { lost = false; render(); };
  canvas.addEventListener('pointerdown', pointerDown);
  canvas.addEventListener('pointerup', pointerUp);
  canvas.addEventListener('pointercancel', cancel);
  canvas.addEventListener('webglcontextlost', contextLost);
  canvas.addEventListener('webglcontextrestored', contextRestored);
  function setReducedMotion(value) {
    if (!usable()) return;
    const next = Boolean(value);
    if (next === reduced) return;
    reduced = next;
    if (next) {
      savedMotion = { autoRotate: controls.autoRotate, enableDamping: controls.enableDamping };
      controls.autoRotate = false; controls.enableDamping = false;
    } else if (savedMotion) { Object.assign(controls, savedMotion); savedMotion = null; }
    render();
  }
  function zoomBy(factor) {
    if (!usable() || !Number.isFinite(factor) || factor <= 0 || !camera.position || !controls.target) return false;
    const offset = camera.position.clone().sub(controls.target).multiplyScalar(1 / factor);
    camera.position.copy(offset.add(controls.target)); controls.update?.(); render(); return true;
  }
  function resetCamera() {
    if (!usable() || !home.position || !home.target) return false;
    camera.position.copy(home.position); controls.target.copy(home.target); controls.update?.(); render(); return true;
  }
  const onControlsChange = () => render();
  controls.addEventListener?.('change', onControlsChange);
  function dispose() {
    if (disposed) return;
    setReducedMotion(false);
    disposed = true; cancel();
    canvas.removeEventListener('pointerdown', pointerDown);
    canvas.removeEventListener('pointerup', pointerUp);
    canvas.removeEventListener('pointercancel', cancel);
    canvas.removeEventListener('webglcontextlost', contextLost);
    canvas.removeEventListener('webglcontextrestored', contextRestored);
    controls.removeEventListener?.('change', onControlsChange);
    for (const layer of layers.values()) layer.group.visible = false;
    layers.clear(); activeLayer = null;
    entries = []; stats = Object.create(null); plan = null;
  }
  return Object.freeze({ setMeshes, setTier, select, fit, zoomBy, resetCamera, render, setReducedMotion, setLayer, setActiveLayer, removeLayer,
    setVisible(value) { if (usable()) { visible = Boolean(value); cancel(); render(); } },
    getState() { return Object.freeze({ selected, tier, active_layer: activeLayer, visible, context_lost: lost, disposed,
      reduced_motion: reduced, plan, governance }); }, dispose });
}
