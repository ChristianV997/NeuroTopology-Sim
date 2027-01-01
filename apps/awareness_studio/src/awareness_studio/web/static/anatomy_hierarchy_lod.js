/* Anatomical hierarchy, hemisphere normalization, deterministic structure
 * selection, and selective geometry / LOD loading planner with budget &
 * performance measurement helpers. Isolated module: zero external deps.
 *
 * Accepts the committed anatomy/manifest.json schema (`{ nodes, categories }`)
 * as well as synthetic fixtures using `{ structures, categories }`.
 *
 * Note on geometry counts:
 *   The committed brain.glb contains 373 meshes, 677,991 vertices, and
 *   1,041,413 triangles measured from its glTF accessors; manifest.json does
 *   not store per-node triangle counts. When callers do not supply
 *   `meshStatsById`, this planner uses explicit heuristic estimates and labels
 *   `triangle_count_source: "heuristic_estimate_no_gltf_parsed"`.
 *   Elapsed millisecond timings measure CPU-side selection/planning only —
 *   never WebGL/GPU frame rates.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.hierarchy_lod.v1';

  const HCP_DERIVED_SOURCES = Object.freeze([
    'CIT168 (Pauli 2018)',
    'CIT168 amygdala (Tyszka 2016)',
    'Najdenovska 2018',
    'Neudorfer 2020',
  ]);

  const PRIMARY_COARSE_CATEGORIES = Object.freeze([
    'cortex',
    'brainstem',
    'cerebellum',
    'diencephalon',
    'deep_grey',
  ]);

  const CATEGORY_PRIORITY = Object.freeze({
    cortex: 1,
    diencephalon: 2,
    deep_grey: 3,
    brainstem: 4,
    cerebellum: 5,
    white_matter: 6,
    ventricles: 7,
    arteries: 8,
    veins_sinuses: 9,
    cranial_nerves: 10,
    meninges_dura: 11,
  });

  const DEFAULT_HEURISTIC_TRIANGLES_PER_MESH = 500;
  const DEFAULT_HEURISTIC_VERTICES_PER_MESH = 320;

  const LOD_TIERS = Object.freeze({
    coarse: Object.freeze({
      tier: 'coarse',
      maxMeshes: 120,
      maxTriangles: 60000,
      coreOnlyDefault: true,
      priorityCategories: PRIMARY_COARSE_CATEGORIES,
      fidelity_label: 'overview_core_primary',
    }),
    medium: Object.freeze({
      tier: 'medium',
      maxMeshes: 270,
      maxTriangles: 160000,
      coreOnlyDefault: false,
      priorityCategories: null,
      fidelity_label: 'standard_all_core_plus_context',
    }),
    fine: Object.freeze({
      tier: 'fine',
      maxMeshes: 373,
      maxTriangles: 350000,
      coreOnlyDefault: false,
      priorityCategories: null,
      fidelity_label: 'full_manifest_selection',
    }),
  });

  function getGovernanceEnvelope() {
    return Object.freeze({
      governance_status: 'HOLD / CONDITIONAL',
      scientific_pass: false,
      asankhata_firewall_intact: true,
      diagnostic_mode: 'DIAGNOSTIC_FLOAT_ONLY',
      clinical_claim_allowed: false,
      empirical_validation: 'NOT_RUN',
    });
  }

  function nowMs() {
    if (typeof performance !== 'undefined' && typeof performance.now === 'function') {
      return performance.now();
    }
    return Date.now();
  }

  function normalizeHemisphere(rawSide) {
    if (typeof rawSide !== 'string') return 'unspecified';
    const s = rawSide.trim().toLowerCase();
    if (s === 'left' || s === 'l') return 'left';
    if (s === 'right' || s === 'r') return 'right';
    if (s === 'median' || s === 'midline' || s === 'm') return 'midline';
    if (s === 'bilateral' || s === 'both') return 'bilateral';
    return 'unspecified';
  }

  function extractRawNodes(manifestData) {
    if (!manifestData || typeof manifestData !== 'object') return null;
    if (Array.isArray(manifestData.nodes)) return manifestData.nodes;
    if (Array.isArray(manifestData.structures)) return manifestData.structures;
    return null;
  }

  function normalizeStructureNode(raw) {
    const id = Number.isInteger(raw.id) ? raw.id : null;
    const rawSide = typeof raw.side === 'string' ? raw.side.trim() : 'unspecified';
    const category =
      typeof raw.category === 'string' && raw.category.trim().length > 0
        ? raw.category.trim()
        : 'uncategorized';
    const region =
      typeof raw.region === 'string' && raw.region.trim().length > 0
        ? raw.region.trim()
        : category;
    const source =
      typeof raw.source === 'string' && raw.source.trim().length > 0
        ? raw.source.trim()
        : 'UNSPECIFIED';
    const name = typeof raw.name === 'string' ? raw.name.trim() : '';
    const label = typeof raw.label === 'string' && raw.label.trim().length > 0
      ? raw.label.trim()
      : name;
    const ta2 = Array.isArray(raw.ta2)
      ? raw.ta2.filter((t) => typeof t === 'string' && t.trim().length > 0).map((t) => t.trim())
      : [];

    return Object.freeze({
      id,
      name,
      label,
      category,
      side: rawSide,
      hemisphere: normalizeHemisphere(rawSide),
      region,
      core: Boolean(raw.core),
      ta2: Object.freeze(ta2),
      source,
      is_hcp_derived: HCP_DERIVED_SOURCES.includes(source),
    });
  }

  function buildHierarchyIndex(manifestData) {
    const rawNodes = extractRawNodes(manifestData);
    if (!rawNodes) {
      return Object.freeze({
        ok: false,
        abstention_code: 'MANIFEST_SCHEMA_INVALID',
        reason: 'Expected manifest object with "nodes" (or fallback "structures") array.',
        governance: getGovernanceEnvelope(),
      });
    }

    const nodes = rawNodes
      .filter((entry) => entry && typeof entry === 'object')
      .map(normalizeStructureNode)
      .sort((a, b) => {
        const ai = a.id === null ? Number.MAX_SAFE_INTEGER : a.id;
        const bi = b.id === null ? Number.MAX_SAFE_INTEGER : b.id;
        if (ai !== bi) return ai - bi;
        return a.label.localeCompare(b.label);
      });

    const categoriesMeta =
      manifestData.categories && typeof manifestData.categories === 'object'
        ? manifestData.categories
        : {};

    const tree = {};
    const hemisphereCounts = {};
    const sourceCounts = {};
    const ta2Index = {};

    for (let i = 0; i < nodes.length; i += 1) {
      const n = nodes[i];
      if (!tree[n.category]) {
        const meta = categoriesMeta[n.category];
        tree[n.category] = {
          category: n.category,
          label: meta && typeof meta.label === 'string' ? meta.label : n.category,
          count: 0,
          core_count: 0,
          regions: {},
        };
      }
      const catBucket = tree[n.category];
      catBucket.count += 1;
      if (n.core) catBucket.core_count += 1;
      if (!catBucket.regions[n.region]) {
        catBucket.regions[n.region] = [];
      }
      catBucket.regions[n.region].push(n.id);

      hemisphereCounts[n.hemisphere] = (hemisphereCounts[n.hemisphere] || 0) + 1;
      sourceCounts[n.source] = (sourceCounts[n.source] || 0) + 1;

      for (let j = 0; j < n.ta2.length; j += 1) {
        const term = n.ta2[j];
        if (!ta2Index[term]) ta2Index[term] = [];
        if (n.id !== null) ta2Index[term].push(n.id);
      }
    }

    const frozenTree = {};
    for (const catKey of Object.keys(tree).sort()) {
      const b = tree[catKey];
      const frozenRegions = {};
      for (const regKey of Object.keys(b.regions).sort()) {
        frozenRegions[regKey] = Object.freeze(b.regions[regKey].slice());
      }
      frozenTree[catKey] = Object.freeze({
        category: b.category,
        label: b.label,
        count: b.count,
        core_count: b.core_count,
        regions: Object.freeze(frozenRegions),
      });
    }

    const frozenTa2 = {};
    for (const term of Object.keys(ta2Index).sort()) {
      frozenTa2[term] = Object.freeze(ta2Index[term].slice());
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      node_count: nodes.length,
      core_count: nodes.filter((n) => n.core).length,
      hcp_derived_count: nodes.filter((n) => n.is_hcp_derived).length,
      category_count: Object.keys(frozenTree).length,
      hemisphere_counts: Object.freeze({ ...hemisphereCounts }),
      source_counts: Object.freeze({ ...sourceCounts }),
      categories: Object.freeze(frozenTree),
      ta2_index: Object.freeze(frozenTa2),
      structures: Object.freeze(nodes),
      governance: getGovernanceEnvelope(),
    });
  }

  function resolveStructuresList(input) {
    if (Array.isArray(input)) {
      return input.map((n) => (n && n.hemisphere ? n : normalizeStructureNode(n)));
    }
    if (input && Array.isArray(input.structures)) {
      return input.structures;
    }
    if (input && (Array.isArray(input.nodes) || Array.isArray(input.structures))) {
      const built = buildHierarchyIndex(input);
      return built.ok ? built.structures : null;
    }
    return null;
  }

  function selectStructures(input, filter = {}) {
    const structures = resolveStructuresList(input);
    if (!structures) {
      return Object.freeze({
        ok: false,
        abstention_code: 'MANIFEST_SCHEMA_INVALID',
        reason: 'selectStructures requires a hierarchy index, manifest, or structure array.',
        governance: getGovernanceEnvelope(),
      });
    }

    const categorySet = filter.categories
      ? new Set(filter.categories)
      : filter.category
        ? new Set([filter.category])
        : null;
    const regionSet = filter.regions
      ? new Set(filter.regions)
      : filter.region
        ? new Set([filter.region])
        : null;
    const hemiFilter =
      typeof filter.hemisphere === 'string' && filter.hemisphere.trim().length > 0
        ? normalizeHemisphere(filter.hemisphere)
        : null;
    const coreOnly = Boolean(filter.coreOnly);
    const hcpOnly = Boolean(filter.hcpOnly);
    const ta2Term =
      typeof filter.ta2Term === 'string' && filter.ta2Term.trim().length > 0
        ? filter.ta2Term.trim().toLowerCase()
        : null;
    const query =
      typeof filter.query === 'string' && filter.query.trim().length > 0
        ? filter.query.trim().toLowerCase()
        : null;
    const idSet = Array.isArray(filter.ids) ? new Set(filter.ids) : null;

    const selected = [];
    for (let i = 0; i < structures.length; i += 1) {
      const n = structures[i];
      if (categorySet && !categorySet.has(n.category)) continue;
      if (regionSet && !regionSet.has(n.region)) continue;
      if (hemiFilter && n.hemisphere !== hemiFilter) continue;
      if (coreOnly && !n.core) continue;
      if (hcpOnly && !n.is_hcp_derived) continue;
      if (idSet && !idSet.has(n.id)) continue;
      if (ta2Term && !n.ta2.some((t) => t.toLowerCase() === ta2Term)) continue;
      if (query) {
        const hay = `${n.label} ${n.name} ${n.region} ${n.category} ${n.ta2.join(' ')}`.toLowerCase();
        if (!hay.includes(query)) continue;
      }
      selected.push(n);
    }

    selected.sort((a, b) => {
      const ai = a.id === null ? Number.MAX_SAFE_INTEGER : a.id;
      const bi = b.id === null ? Number.MAX_SAFE_INTEGER : b.id;
      return ai - bi;
    });

    return Object.freeze({
      ok: true,
      count: selected.length,
      ids: Object.freeze(selected.map((n) => n.id)),
      structures: Object.freeze(selected),
      governance: getGovernanceEnvelope(),
    });
  }

  function getCategoryPriority(category) {
    return Object.prototype.hasOwnProperty.call(CATEGORY_PRIORITY, category)
      ? CATEGORY_PRIORITY[category]
      : 99;
  }

  function lookupMeshStats(node, meshStatsById) {
    if (meshStatsById && typeof meshStatsById === 'object' && node.id !== null) {
      const entry = meshStatsById[node.id] || meshStatsById[String(node.id)];
      if (
        entry &&
        typeof entry.triangles === 'number' &&
        Number.isFinite(entry.triangles) &&
        entry.triangles >= 0
      ) {
        return {
          triangles: Math.round(entry.triangles),
          vertices:
            typeof entry.vertices === 'number' &&
            Number.isFinite(entry.vertices) &&
            entry.vertices >= 0
              ? Math.round(entry.vertices)
              : DEFAULT_HEURISTIC_VERTICES_PER_MESH,
          exact: true,
        };
      }
    }
    return {
      triangles: DEFAULT_HEURISTIC_TRIANGLES_PER_MESH,
      vertices: DEFAULT_HEURISTIC_VERTICES_PER_MESH,
      exact: false,
    };
  }

  function planGeometryLoad(input, options = {}) {
    const structures = resolveStructuresList(input);
    if (!structures) {
      return Object.freeze({
        ok: false,
        abstention_code: 'MANIFEST_SCHEMA_INVALID',
        reason: 'planGeometryLoad requires a hierarchy index, manifest, or structure array.',
        governance: getGovernanceEnvelope(),
      });
    }

    const tierName = typeof options.tier === 'string' ? options.tier.trim().toLowerCase() : 'medium';
    if (!Object.prototype.hasOwnProperty.call(LOD_TIERS, tierName)) {
      return Object.freeze({
        ok: false,
        abstention_code: 'UNSUPPORTED_LOD_TIER',
        reason: `LOD tier "${String(options.tier)}" must be one of coarse, medium, fine.`,
        governance: getGovernanceEnvelope(),
      });
    }

    const tierConfig = LOD_TIERS[tierName];
    const maxMeshes =
      Number.isInteger(options.maxMeshes) && options.maxMeshes >= 0
        ? options.maxMeshes
        : tierConfig.maxMeshes;
    const maxTriangles =
      typeof options.maxTriangles === 'number' &&
      Number.isFinite(options.maxTriangles) &&
      options.maxTriangles >= 0
        ? Math.floor(options.maxTriangles)
        : tierConfig.maxTriangles;

    const selectedCategories =
      Array.isArray(options.selectedCategories) && options.selectedCategories.length > 0
        ? new Set(options.selectedCategories)
        : null;
    const meshStatsById = options.meshStatsById || null;

    // Deterministic priority ranking:
    // 1. Explicitly selected categories (if any) first
    // 2. Core structures before non-core
    // 3. Primary anatomical category order
    // 4. Ascending numeric id
    const ordered = structures.slice().sort((a, b) => {
      const aSel = selectedCategories && selectedCategories.has(a.category) ? 0 : 1;
      const bSel = selectedCategories && selectedCategories.has(b.category) ? 0 : 1;
      if (aSel !== bSel) return aSel - bSel;
      if (a.core !== b.core) return a.core ? -1 : 1;
      const aPrio = getCategoryPriority(a.category);
      const bPrio = getCategoryPriority(b.category);
      if (aPrio !== bPrio) return aPrio - bPrio;
      const ai = a.id === null ? Number.MAX_SAFE_INTEGER : a.id;
      const bi = b.id === null ? Number.MAX_SAFE_INTEGER : b.id;
      return ai - bi;
    });

    const allowedPool = [];
    const filteredOutIds = [];
    const prioritySet =
      tierConfig.priorityCategories && !selectedCategories
        ? new Set(tierConfig.priorityCategories)
        : null;

    for (let i = 0; i < ordered.length; i += 1) {
      const n = ordered[i];
      if (tierName === 'coarse') {
        const inSelected = selectedCategories && selectedCategories.has(n.category);
        const inPriorityCore = n.core && (!prioritySet || prioritySet.has(n.category));
        if (!inSelected && !inPriorityCore) {
          filteredOutIds.push(n.id);
          continue;
        }
      }
      allowedPool.push(n);
    }

    const loadedIds = [];
    const deferredIds = filteredOutIds.slice();
    let loadedTriangles = 0;
    let loadedVertices = 0;
    let exactStatsCount = 0;
    let heuristicStatsCount = 0;

    for (let i = 0; i < allowedPool.length; i += 1) {
      const n = allowedPool[i];
      const stats = lookupMeshStats(n, meshStatsById);
      const fitsMeshBudget = loadedIds.length + 1 <= maxMeshes;
      const fitsTriangleBudget = loadedTriangles + stats.triangles <= maxTriangles;
      if (fitsMeshBudget && fitsTriangleBudget) {
        loadedIds.push(n.id);
        loadedTriangles += stats.triangles;
        loadedVertices += stats.vertices;
        if (stats.exact) exactStatsCount += 1;
        else heuristicStatsCount += 1;
      } else {
        deferredIds.push(n.id);
      }
    }

    const totalCandidates = structures.length;
    const coverageRatio = totalCandidates > 0 ? loadedIds.length / totalCandidates : 1;
    let triangleCountSource = 'heuristic_estimate_no_gltf_parsed';
    if (loadedIds.length > 0 && exactStatsCount === loadedIds.length) {
      triangleCountSource = 'caller_supplied_gltf_stats';
    } else if (exactStatsCount > 0) {
      triangleCountSource = 'mixed_gltf_and_heuristic';
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      tier: tierName,
      fidelity_label: tierConfig.fidelity_label,
      max_meshes_budget: maxMeshes,
      max_triangles_budget: maxTriangles,
      candidate_mesh_count: totalCandidates,
      loaded_mesh_count: loadedIds.length,
      deferred_mesh_count: deferredIds.length,
      loaded_ids: Object.freeze(loadedIds),
      deferred_ids: Object.freeze(deferredIds),
      estimated_triangles: loadedTriangles,
      estimated_vertices: loadedVertices,
      triangle_count_source: triangleCountSource,
      exact_stats_meshes: exactStatsCount,
      heuristic_stats_meshes: heuristicStatsCount,
      mesh_budget_utilization: maxMeshes > 0 ? loadedIds.length / maxMeshes : 0,
      triangle_budget_utilization: maxTriangles > 0 ? loadedTriangles / maxTriangles : 0,
      coverage_ratio: coverageRatio,
      truncated_by_budget: deferredIds.length > 0,
      governance: getGovernanceEnvelope(),
    });
  }

  function measureLODPerformance(input, options = {}) {
    const iterations =
      Number.isInteger(options.iterations) && options.iterations > 0
        ? Math.min(options.iterations, 200)
        : 5;
    const tiers = Array.isArray(options.tiers) && options.tiers.length > 0
      ? options.tiers
      : ['coarse', 'medium', 'fine'];

    const results = [];
    for (let t = 0; t < tiers.length; t += 1) {
      const tier = tiers[t];
      const start = nowMs();
      let lastPlan = null;
      for (let i = 0; i < iterations; i += 1) {
        lastPlan = planGeometryLoad(input, {
          ...options,
          tier,
        });
        if (!lastPlan.ok) return lastPlan;
      }
      const elapsedMs = nowMs() - start;
      results.push(
        Object.freeze({
          tier: lastPlan.tier,
          fidelity_label: lastPlan.fidelity_label,
          loaded_mesh_count: lastPlan.loaded_mesh_count,
          deferred_mesh_count: lastPlan.deferred_mesh_count,
          estimated_triangles: lastPlan.estimated_triangles,
          estimated_vertices: lastPlan.estimated_vertices,
          triangle_count_source: lastPlan.triangle_count_source,
          coverage_ratio: lastPlan.coverage_ratio,
          mesh_budget_utilization: lastPlan.mesh_budget_utilization,
          triangle_budget_utilization: lastPlan.triangle_budget_utilization,
          iterations,
          total_elapsed_ms: elapsedMs,
          mean_elapsed_ms: elapsedMs / iterations,
        })
      );
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      measurement_scope: 'cpu_selection_and_lod_planning_only_not_gpu_fps',
      tiers: Object.freeze(results),
      governance: getGovernanceEnvelope(),
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    PRIMARY_COARSE_CATEGORIES,
    DEFAULT_HEURISTIC_TRIANGLES_PER_MESH,
    DEFAULT_HEURISTIC_VERTICES_PER_MESH,
    LOD_TIERS,
    getGovernanceEnvelope,
    normalizeHemisphere,
    buildHierarchyIndex,
    selectStructures,
    planGeometryLoad,
    measureLODPerformance,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyHierarchyLOD = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
