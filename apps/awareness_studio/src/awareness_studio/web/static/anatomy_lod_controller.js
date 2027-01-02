/* Optional renderer-side visibility & LOD budget controller building on #706's
 * anatomy_hierarchy_lod.js and anatomy_mesh_metadata.js.
 *
 * Capabilities:
 *   - Deterministic coarse / medium / fine visibility planning using real GLB counts
 *     when available (never silently labeling heuristic estimates as measured).
 *   - Always keeps selected structure IDs visible across LOD changes, preserving
 *     anatomical identity and attribution metadata.
 *   - Reports budget_exhausted and fallback_applied when budgets cannot be met.
 *   - Pauses animation loop when hidden (`setViewVisible(false)`) or on WebGL
 *     context loss (`handleContextLost(event)`).
 *   - Respects reduced motion (`setReducedMotion(true)`).
 *   - Deduplicates shared materials (`acquireSharedMaterial`) and disposes owned
 *     resources cleanly (`dispose`).
 *   - Separates CPU planning timings from WebGL/browser render telemetry; never
 *     invents GPU FPS.
 *
 * Isolated UMD module: zero external dependencies.
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.lod_controller.v1';

  function nowMs() {
    if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
      return performance.now();
    }
    return Date.now();
  }

  function getGovernanceEnvelope() {
    return Object.freeze({
      governance_status: 'HOLD / CONDITIONAL',
      scientific_pass: false,
      asankhata_firewall_intact: true,
      diagnostic_mode: 'DIAGNOSTIC_FLOAT_ONLY',
      clinical_claim_allowed: false,
      empirical_validation: false,
    });
  }

  function resolveDep(injected, globalName, relPath) {
    if (injected) return injected;
    if (typeof require === 'function') {
      try {
        return require(relPath);
      } catch (_err) {
        // Fallback to global below.
      }
    }
    return root && root[globalName] ? root[globalName] : null;
  }

  function percentile(values, p) {
    if (!Array.isArray(values) || values.length === 0) return null;
    const sorted = values.filter(v => Number.isFinite(v) && v >= 0).sort((a, b) => a - b);
    if (sorted.length === 0) return null;
    const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1));
    return sorted[idx];
  }

  function createLODRendererController(options) {
    const opts = options && typeof options === 'object' ? options : {};
    const hierarchyLod = resolveDep(opts.hierarchyLod, 'NTSAnatomyHierarchyLOD', './anatomy_hierarchy_lod.js');
    const meshMetaApi = resolveDep(opts.meshMetadata, 'NTSAnatomyMeshMetadata', './anatomy_mesh_metadata.js');

    if (!hierarchyLod || typeof hierarchyLod.planGeometryLoad !== 'function') {
      throw new Error('NTSAnatomyLODController requires NTSAnatomyHierarchyLOD.planGeometryLoad.');
    }
    if (!meshMetaApi || typeof meshMetaApi.extractPerMeshMetadata !== 'function') {
      throw new Error('NTSAnatomyLODController requires NTSAnatomyMeshMetadata.extractPerMeshMetadata.');
    }

    const extracted = meshMetaApi.extractPerMeshMetadata({
      manifestData: opts.manifestData,
      glbBuffer: opts.glbBuffer,
      glbMeshStats: opts.glbMeshStats,
      hierarchyLod,
    });
    if (!extracted.ok) {
      throw new Error(`Failed to extract per-mesh metadata: ${extracted.error}`);
    }

    const glbStats = opts.glbMeshStats || (
      opts.glbBuffer && typeof hierarchyLod.parseGlbMeshStats === 'function'
        ? hierarchyLod.parseGlbMeshStats(opts.glbBuffer)
        : null
    );

    const renderer = opts.renderer || null;
    const controls = opts.controls || null;
    const onRender = typeof opts.onRender === 'function' ? opts.onRender : null;

    const meshMap = new Map();
    const sharedMaterials = new Map();
    const ownedMaterials = new Set();
    const ownedGeometries = new Set();

    let currentTier = 'fine';
    let lastPlan = null;
    let lastCpuPlanMs = 0;
    let viewVisible = true;
    let reducedMotion = Boolean(opts.reducedMotion);
    let contextLost = false;
    let disposed = false;
    let animRunning = false;
    let savedAutoRotate = controls ? Boolean(controls.autoRotate) : false;
    let savedEnableDamping = controls ? Boolean(controls.enableDamping) : false;

    const tick = () => {
      if (disposed || !viewVisible || contextLost) return;
      if (controls && typeof controls.update === 'function') controls.update();
      if (onRender) onRender();
    };

    const syncLoopState = () => {
      if (!renderer || typeof renderer.setAnimationLoop !== 'function') return;
      const shouldRun = !disposed && viewVisible && !contextLost;
      if (shouldRun && !animRunning) {
        renderer.setAnimationLoop(tick);
        animRunning = true;
      } else if (!shouldRun && animRunning) {
        renderer.setAnimationLoop(null);
        animRunning = false;
      }
    };

    function registerMesh(structureId, mesh) {
      if (disposed) return false;
      if (!mesh || typeof mesh !== 'object') return false;
      const key = String(structureId);
      const list = meshMap.get(key);
      if (list) {
        if (!list.includes(mesh)) list.push(mesh);
      } else {
        meshMap.set(key, [mesh]);
      }
      return true;
    }

    function registerMeshesFromMap(entriesMap) {
      if (!entriesMap) return 0;
      let count = 0;
      const iter = entriesMap instanceof Map ? entriesMap.entries() : Object.entries(entriesMap);
      for (const [id, mesh] of iter) {
        if (registerMesh(id, mesh)) count += 1;
      }
      return count;
    }

    function trackOwnedGeometry(geometry) {
      if (geometry && typeof geometry.dispose === 'function') {
        ownedGeometries.add(geometry);
      }
      return geometry;
    }

    function acquireSharedMaterial(key, factory) {
      if (disposed) throw new Error('Cannot acquire material from disposed LOD controller.');
      const k = String(key);
      if (sharedMaterials.has(k)) {
        return sharedMaterials.get(k);
      }
      if (typeof factory !== 'function') {
        throw new Error(`Material factory required for new key "${k}".`);
      }
      const mat = factory();
      sharedMaterials.set(k, mat);
      if (mat && typeof mat.dispose === 'function') {
        ownedMaterials.add(mat);
      }
      return mat;
    }

    function applyTier(tier, tierOpts) {
      if (disposed) {
        return Object.freeze({ ok: false, error: 'controller_disposed', governance: getGovernanceEnvelope() });
      }
      const cfg = tierOpts && typeof tierOpts === 'object' ? tierOpts : {};
      const selectedIds = Array.isArray(cfg.selectedIds)
        ? cfg.selectedIds.map(id => String(id))
        : [];
      const selectedSet = new Set(selectedIds);
      const t0 = nowMs();

      const planOptions = {
        tier: tier || 'fine',
      };
      if (glbStats && glbStats.ok) planOptions.glbMeshStats = glbStats;
      if (Number.isFinite(cfg.maxTriangles)) planOptions.maxTriangles = cfg.maxTriangles;
      if (Number.isFinite(cfg.maxMeshes)) planOptions.maxMeshes = cfg.maxMeshes;
      if (Array.isArray(cfg.selectedCategories) && cfg.selectedCategories.length > 0) {
        planOptions.selectedCategories = cfg.selectedCategories;
      }

      const plan = hierarchyLod.planGeometryLoad(opts.manifestData, planOptions);
      const cpuPlanMs = nowMs() - t0;
      lastCpuPlanMs = cpuPlanMs;

      if (!plan || !plan.ok) {
        return Object.freeze({
          ok: false,
          error: (plan && plan.error) || 'planGeometryLoad failed',
          cpu_plan_ms: cpuPlanMs,
          governance: getGovernanceEnvelope(),
        });
      }

      const loadedIds = new Set();
      if (Array.isArray(plan.loaded_ids)) {
        for (const id of plan.loaded_ids) loadedIds.add(String(id));
      } else if (Array.isArray(plan.loaded_structures)) {
        for (const s of plan.loaded_structures) loadedIds.add(String(s.id));
      }

      // Always keep selected structures visible for anatomical continuity, even if over budget.
      let forcedSelectedCount = 0;
      for (const sid of selectedSet) {
        if (!loadedIds.has(sid) && extracted.by_id[sid]) {
          loadedIds.add(sid);
          forcedSelectedCount += 1;
        }
      }

      // Deterministic ordering by structure ID
      const orderedVisibleIds = Array.from(loadedIds).sort((a, b) => {
        const na = Number(a);
        const nb = Number(b);
        if (Number.isFinite(na) && Number.isFinite(nb) && na !== nb) return na - nb;
        return a.localeCompare(b);
      });

      let visibleTriangles = 0;
      let visibleMeshCount = 0;
      let hiddenMeshCount = 0;
      let sceneAppliedCount = 0;

      for (const entry of extracted.entries) {
        const idStr = String(entry.id);
        const isVisible = loadedIds.has(idStr);
        if (isVisible) {
          visibleTriangles += entry.triangles;
          visibleMeshCount += 1;
        } else {
          hiddenMeshCount += 1;
        }
        const meshesForId = meshMap.get(idStr);
        if (meshesForId) {
          for (const mesh of meshesForId) {
            mesh.visible = isVisible;
            sceneAppliedCount += 1;
          }
        }
      }

      const fallbackApplied = Boolean(
        plan.budget_exhausted || forcedSelectedCount > 0
      );

      currentTier = plan.tier;
      lastPlan = Object.freeze({
        ok: true,
        schema_version: SCHEMA_VERSION,
        tier: plan.tier,
        fidelity_label: plan.fidelity_label,
        ordered_visible_ids: Object.freeze(orderedVisibleIds),
        visible_mesh_count: visibleMeshCount,
        hidden_mesh_count: hiddenMeshCount,
        scene_applied_count: sceneAppliedCount,
        visible_triangles: visibleTriangles,
        total_triangles: extracted.total_triangles,
        is_heuristic_budget: Boolean(plan.is_heuristic_budget),
        triangle_count_source: extracted.triangle_count_source,
        budget_exhausted: Boolean(plan.budget_exhausted),
        exhaustion_reason: plan.exhaustion_reason || null,
        forced_selected_count: forcedSelectedCount,
        fallback_applied: fallbackApplied,
        cpu_plan_ms: cpuPlanMs,
        gpu_fps_measured: false,
        governance: getGovernanceEnvelope(),
      });
      return lastPlan;
    }

    function setViewVisible(visible) {
      viewVisible = Boolean(visible);
      syncLoopState();
      return Object.freeze({ view_visible: viewVisible, animation_running: animRunning });
    }

    function setReducedMotion(enabled) {
      reducedMotion = Boolean(enabled);
      if (controls) {
        if (reducedMotion) {
          savedAutoRotate = Boolean(controls.autoRotate);
          savedEnableDamping = Boolean(controls.enableDamping);
          controls.autoRotate = false;
          controls.enableDamping = false;
        } else {
          controls.autoRotate = savedAutoRotate;
          controls.enableDamping = savedEnableDamping;
        }
      }
      return Object.freeze({ reduced_motion: reducedMotion });
    }

    function handleContextLost(event) {
      if (event && typeof event.preventDefault === 'function') {
        event.preventDefault();
      }
      contextLost = true;
      syncLoopState();
      return Object.freeze({ context_lost: true, animation_running: animRunning });
    }

    function handleContextRestored() {
      contextLost = false;
      syncLoopState();
      return Object.freeze({ context_lost: false, animation_running: animRunning });
    }

    function sampleRenderMetrics(frameTimesMs, envInfo) {
      const info = renderer && renderer.info ? renderer.info : null;
      const glRenderer = (envInfo && envInfo.webglRenderer) || null;
      const softwareRendering = typeof glRenderer === 'string'
        ? /swiftshader|llvmpipe|software|mesa/i.test(glRenderer)
        : null;
      const samples = Array.isArray(frameTimesMs) ? frameTimesMs : [];
      return Object.freeze({
        schema_version: SCHEMA_VERSION,
        tier: currentTier,
        cpu_plan_ms: lastCpuPlanMs,
        frame_sample_count: samples.length,
        frame_time_p50_ms: percentile(samples, 50),
        frame_time_p95_ms: percentile(samples, 95),
        draw_calls: info && info.render ? info.render.calls : null,
        triangles_rendered: info && info.render ? info.render.triangles : null,
        geometries_in_memory: info && info.memory ? info.memory.geometries : null,
        textures_in_memory: info && info.memory ? info.memory.textures : null,
        owned_shared_materials: sharedMaterials.size,
        owned_geometries: ownedGeometries.size,
        webgl_renderer: glRenderer,
        software_rendering: softwareRendering,
        // Never label headless software WebGL or CPU planning as hardware GPU FPS.
        gpu_fps_measured: softwareRendering === false && samples.length > 0,
        governance: getGovernanceEnvelope(),
      });
    }

    function getState() {
      return Object.freeze({
        tier: currentTier,
        view_visible: viewVisible,
        reduced_motion: reducedMotion,
        context_lost: contextLost,
        animation_running: animRunning,
        disposed,
        registered_meshes: meshMap.size,
        shared_material_count: sharedMaterials.size,
        owned_geometry_count: ownedGeometries.size,
        metadata: Object.freeze({
          mesh_count: extracted.mesh_count,
          measured_mesh_count: extracted.measured_mesh_count,
          estimated_mesh_count: extracted.estimated_mesh_count,
          total_triangles: extracted.total_triangles,
          total_vertices: extracted.total_vertices,
          triangle_count_source: extracted.triangle_count_source,
        }),
        last_plan: lastPlan,
        governance: getGovernanceEnvelope(),
      });
    }

    function dispose() {
      if (disposed) return;
      disposed = true;
      animRunning = false;
      if (renderer && typeof renderer.setAnimationLoop === 'function') {
        renderer.setAnimationLoop(null);
      }
      for (const mat of ownedMaterials) {
        if (mat && typeof mat.dispose === 'function') mat.dispose();
      }
      for (const geo of ownedGeometries) {
        if (geo && typeof geo.dispose === 'function') geo.dispose();
      }
      ownedMaterials.clear();
      ownedGeometries.clear();
      sharedMaterials.clear();
      meshMap.clear();
    }

    if (reducedMotion) setReducedMotion(true);
    syncLoopState();

    return Object.freeze({
      SCHEMA_VERSION,
      registerMesh,
      registerMeshesFromMap,
      trackOwnedGeometry,
      acquireSharedMaterial,
      applyTier,
      setViewVisible,
      setReducedMotion,
      handleContextLost,
      handleContextRestored,
      sampleRenderMetrics,
      getState,
      dispose,
    });
  }

  /* Minimal opt-in integration hook for #740 (`brain_anatomy.html`) without
   * altering shared files directly.
   */
  function attachAnatomyLODController(hostApi, options) {
    const controller = createLODRendererController(options);
    const canvas = options && options.canvas ? options.canvas : null;
    const onLost = e => {
      controller.handleContextLost(e);
      if (hostApi && typeof hostApi.onContextLost === 'function') hostApi.onContextLost();
    };
    const onRestored = () => {
      controller.handleContextRestored();
      if (hostApi && typeof hostApi.onContextRestored === 'function') hostApi.onContextRestored();
    };
    if (canvas && typeof canvas.addEventListener === 'function') {
      canvas.addEventListener('webglcontextlost', onLost);
      canvas.addEventListener('webglcontextrestored', onRestored);
    }
    return Object.freeze({
      controller,
      detach() {
        if (canvas && typeof canvas.removeEventListener === 'function') {
          canvas.removeEventListener('webglcontextlost', onLost);
          canvas.removeEventListener('webglcontextrestored', onRestored);
        }
        controller.dispose();
      },
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    getGovernanceEnvelope,
    createLODRendererController,
    attachAnatomyLODController,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyLODController = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
