import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const staticDir = path.resolve(__dirname, '../src/awareness_studio/web/static');

const hierarchyLod = require(path.join(staticDir, 'anatomy_hierarchy_lod.js'));
const meshMeta = require(path.join(staticDir, 'anatomy_mesh_metadata.js'));
const lodCtrl = require(path.join(staticDir, 'anatomy_lod_controller.js'));

const manifest = JSON.parse(fs.readFileSync(path.join(staticDir, 'anatomy/manifest.json'), 'utf8'));
const glbNodeBuf = fs.readFileSync(path.join(staticDir, 'anatomy/brain.glb'));
const glbBuffer = glbNodeBuf.buffer.slice(glbNodeBuf.byteOffset, glbNodeBuf.byteOffset + glbNodeBuf.byteLength);

function makeFakeRenderer() {
  let loopFn = null;
  let calls = 0;
  return {
    get loopFn() { return loopFn; },
    get setLoopCalls() { return calls; },
    info: {
      render: { calls: 42, triangles: 12345 },
      memory: { geometries: 10, textures: 2 },
    },
    setAnimationLoop(fn) {
      calls += 1;
      loopFn = fn;
    },
  };
}

test('extractPerMeshMetadata extracts real brain.glb counts and preserves attribution', () => {
  const res = meshMeta.extractPerMeshMetadata({ manifestData: manifest, glbBuffer, hierarchyLod });
  assert.equal(res.ok, true);
  assert.equal(res.mesh_count, 373);
  assert.equal(res.measured_mesh_count, 373);
  assert.equal(res.estimated_mesh_count, 0);
  assert.equal(res.all_counts_measured, true);
  assert.equal(res.total_triangles, 1041413);
  assert.equal(res.total_vertices, 677991);
  assert.equal(res.triangle_count_source, 'parsed_glb_json_accessors');
  assert.equal(res.governance.governance_status, 'HOLD / CONDITIONAL');
  assert.equal(res.governance.scientific_pass, false);
  assert.equal(res.governance.asankhata_firewall_intact, true);
  assert.equal(res.governance.diagnostic_mode, 'DIAGNOSTIC_FLOAT_ONLY');

  const first = res.by_id['0'];
  assert.equal(first.is_measured, true);
  assert.equal(first.attribution_source, 'Z-Anatomy / BodyParts3D');
  assert.equal(first.hemisphere, 'left');
});

test('extractPerMeshMetadata marks heuristic estimates honestly when GLB buffer is omitted', () => {
  const res = meshMeta.extractPerMeshMetadata({ manifestData: manifest, hierarchyLod });
  assert.equal(res.ok, true);
  assert.equal(res.measured_mesh_count, 0);
  assert.equal(res.estimated_mesh_count, 373);
  assert.equal(res.all_counts_measured, false);
  assert.equal(res.triangle_count_source, 'heuristic_estimate_no_gltf_parsed');
  assert.equal(res.by_id['0'].is_measured, false);
});

test('LOD controller switches deterministically and preserves selected structures under tight budgets', () => {
  const renderer = makeFakeRenderer();
  const controls = { autoRotate: true, enableDamping: true, update() {} };
  const ctrl = lodCtrl.createLODRendererController({
    manifestData: manifest,
    glbBuffer,
    hierarchyLod,
    meshMetadata: meshMeta,
    renderer,
    controls,
  });

  const meshes = new Map();
  for (const node of manifest.nodes) {
    const m = { visible: false, userData: { id: node.id } };
    meshes.set(String(node.id), m);
  }
  assert.equal(ctrl.registerMeshesFromMap(meshes), 373);

  // Pick the largest mesh (Basilar venous plexus, id=38, 56,192 triangles) and force tight budget
  const tight = ctrl.applyTier('coarse', { selectedIds: [38], maxTriangles: 5000 });
  assert.equal(tight.ok, true);
  assert.equal(meshes.get('38').visible, true, 'Selected structure must stay visible even under tight budget');
  assert.equal(tight.fallback_applied, true);
  assert.equal(tight.is_heuristic_budget, false);
  assert.equal(tight.gpu_fps_measured, false);

  const coarse = ctrl.applyTier('coarse', { selectedIds: [0] });
  const fine = ctrl.applyTier('fine', { selectedIds: [0] });
  assert.equal(coarse.ok, true);
  assert.equal(fine.ok, true);
  assert.ok(coarse.visible_mesh_count <= fine.visible_mesh_count);
  assert.equal(meshes.get('0').visible, true);
  ctrl.dispose();
});

test('hidden-view pause, reduced motion, shared materials, context loss, and dispose work cleanly', () => {
  const renderer = makeFakeRenderer();
  const controls = { autoRotate: true, enableDamping: true, update() {} };
  const ctrl = lodCtrl.createLODRendererController({
    manifestData: manifest,
    glbBuffer,
    hierarchyLod,
    meshMetadata: meshMeta,
    renderer,
    controls,
  });

  assert.equal(ctrl.getState().animation_running, true);
  ctrl.setViewVisible(false);
  assert.equal(ctrl.getState().animation_running, false);
  assert.equal(renderer.loopFn, null);
  ctrl.setViewVisible(true);
  assert.equal(ctrl.getState().animation_running, true);

  ctrl.setReducedMotion(true);
  assert.equal(controls.autoRotate, false);
  assert.equal(controls.enableDamping, false);
  ctrl.setReducedMotion(false);
  assert.equal(controls.autoRotate, true);

  let matCreated = 0;
  let matDisposed = 0;
  const factory = () => {
    matCreated += 1;
    return { dispose() { matDisposed += 1; } };
  };
  const m1 = ctrl.acquireSharedMaterial('cortex', factory);
  const m2 = ctrl.acquireSharedMaterial('cortex', factory);
  assert.strictEqual(m1, m2);
  assert.equal(matCreated, 1);

  let geoDisposed = 0;
  ctrl.trackOwnedGeometry({ dispose() { geoDisposed += 1; } });

  let prevented = false;
  ctrl.handleContextLost({ preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(ctrl.getState().context_lost, true);
  assert.equal(ctrl.getState().animation_running, false);

  ctrl.handleContextRestored();
  assert.equal(ctrl.getState().context_lost, false);
  assert.equal(ctrl.getState().animation_running, true);

  const metrics = ctrl.sampleRenderMetrics([8.2, 12.4, 15.1], {
    webglRenderer: 'ANGLE (SwiftShader)',
  });
  assert.equal(metrics.software_rendering, true);
  assert.equal(metrics.gpu_fps_measured, false);
  assert.equal(metrics.draw_calls, 42);
  assert.equal(metrics.frame_time_p50_ms, 12.4);

  ctrl.dispose();
  assert.equal(matDisposed, 1);
  assert.equal(geoDisposed, 1);
  assert.equal(ctrl.getState().disposed, true);
  assert.equal(ctrl.getState().animation_running, false);
});
