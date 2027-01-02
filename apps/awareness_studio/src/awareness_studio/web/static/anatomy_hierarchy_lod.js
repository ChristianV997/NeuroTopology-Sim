/* Anatomical hierarchy, hemisphere normalization, deterministic structure
 * selection, related-structure lookup, pure-JS GLB mesh stats & coordinate-
 * semantics audit, and selective geometry / LOD loading planner with explicit
 * heuristic vs parsed-GLB budgets. Isolated module: zero external deps.
 *
 * Accepts the committed anatomy/manifest.json schema (`{ nodes, categories }`)
 * as well as synthetic fixtures using `{ structures, categories }`.
 *
 * Geometry honesty rules:
 *   - When callers supply `glbMeshStats` (from parseGlbMeshStats) or
 *     `meshStatsById`, triangle/vertex budgets use real per-mesh counts and
 *     set `is_heuristic_budget: false`.
 *   - When omitted, heuristic defaults (500 tris / 320 verts per mesh) are used
 *     and explicitly flagged `is_heuristic_budget: true` and
 *     `triangle_count_source: "heuristic_estimate_no_gltf_parsed"`.
 *   - Elapsed millisecond timings measure CPU-side selection/planning ONLY —
 *     never GPU/WebGL FPS (`gpu_fps_measured: false`).
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.hierarchy_lod.v2';

  const GLB_MAGIC = 0x46546c67; // 'glTF' little-endian
  const GLB_JSON_CHUNK_TYPE = 0x4e4f534a; // 'JSON' little-endian

  const HCP_DERIVED_SOURCES = Object.freeze([
    'CIT168 (Pauli 2018)',
    'CIT168 amygdala (Tyszka 2016)',
    'Najdenovska 2018',
    'Neudorfer 2020',
  ]);

  const GENERIC_TA2_ROOT_TERMS = Object.freeze(new Set([
    'scene collection',
    'bonus collection',
    'regions of human body',
    'main divisions',
    'head',
    'nervous system',
    'central nervous system',
    'brain',
  ]));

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

  function fail(code, message, details) {
    return Object.freeze({
      ok: false,
      abstention_code: code,
      reason: message,
      details: details ? Object.freeze({ ...details }) : Object.freeze({}),
      governance: getGovernanceEnvelope(),
    });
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

  function decodeUtf8Bytes(bytes) {
    if (typeof TextDecoder === 'function') {
      return new TextDecoder('utf-8', { fatal: false }).decode(bytes);
    }
    if (typeof Buffer !== 'undefined') {
      return Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength).toString('utf8');
    }
    let out = '';
    for (let i = 0; i < bytes.length; i += 1) {
      out += String.fromCharCode(bytes[i]);
    }
    return out;
  }

  function parseGlbJsonChunk(glbBufferOrJson) {
    if (!glbBufferOrJson) {
      return fail('INVALID_GLB_INPUT', 'Expected a GLB ArrayBuffer/Uint8Array/Buffer or parsed glTF JSON object.');
    }
    if (
      typeof glbBufferOrJson === 'object' &&
      !(glbBufferOrJson instanceof ArrayBuffer) &&
      !ArrayBuffer.isView(glbBufferOrJson)
    ) {
      if (!Array.isArray(glbBufferOrJson.nodes) || !Array.isArray(glbBufferOrJson.meshes)) {
        return fail('INVALID_GLTF_JSON', 'Parsed glTF JSON must contain nodes[] and meshes[] arrays.');
      }
      return { ok: true, gltf: glbBufferOrJson };
    }

    let view;
    let byteArray;
    if (glbBufferOrJson instanceof ArrayBuffer) {
      view = new DataView(glbBufferOrJson);
      byteArray = new Uint8Array(glbBufferOrJson);
    } else {
      view = new DataView(
        glbBufferOrJson.buffer,
        glbBufferOrJson.byteOffset,
        glbBufferOrJson.byteLength
      );
      byteArray = new Uint8Array(
        glbBufferOrJson.buffer,
        glbBufferOrJson.byteOffset,
        glbBufferOrJson.byteLength
      );
    }

    if (view.byteLength < 20) {
      return fail('INVALID_GLB_HEADER', `GLB payload too short (${view.byteLength} bytes; minimum 20).`);
    }
    const magic = view.getUint32(0, true);
    const version = view.getUint32(4, true);
    const totalLength = view.getUint32(8, true);
    if (magic !== GLB_MAGIC) {
      return fail('INVALID_GLB_HEADER', `Invalid GLB magic 0x${magic.toString(16)}; expected 0x46546c67.`);
    }
    if (version !== 2) {
      return fail('INVALID_GLB_HEADER', `Unsupported glTF version ${version}; expected 2.`);
    }
    if (totalLength > view.byteLength) {
      return fail('INVALID_GLB_HEADER', `GLB declared length (${totalLength}) exceeds buffer length (${view.byteLength}).`);
    }
    const jsonChunkLength = view.getUint32(12, true);
    const jsonChunkType = view.getUint32(16, true);
    if (jsonChunkType !== GLB_JSON_CHUNK_TYPE) {
      return fail('INVALID_GLB_HEADER', `First GLB chunk type 0x${jsonChunkType.toString(16)} is not JSON (0x4e4f534a).`);
    }
    if (20 + jsonChunkLength > view.byteLength) {
      return fail('INVALID_GLB_HEADER', 'GLB JSON chunk length exceeds buffer bounds.');
    }
    let gltf;
    try {
      const jsonText = decodeUtf8Bytes(byteArray.subarray(20, 20 + jsonChunkLength));
      gltf = JSON.parse(jsonText);
    } catch (err) {
      return fail('INVALID_GLTF_JSON', `Failed to parse GLB JSON chunk: ${err.message}`);
    }
    if (!gltf || typeof gltf !== 'object' || !Array.isArray(gltf.nodes) || !Array.isArray(gltf.meshes)) {
      return fail('INVALID_GLTF_JSON', 'GLB JSON chunk must contain nodes[] and meshes[] arrays.');
    }
    return { ok: true, gltf };
  }

  function parseGlbMeshStats(glbBufferOrJson) {
    const parsed = parseGlbJsonChunk(glbBufferOrJson);
    if (!parsed.ok) return parsed;
    const gltf = parsed.gltf;
    const accessors = Array.isArray(gltf.accessors) ? gltf.accessors : [];

    const byId = {};
    const statsList = [];
    const seenIds = new Set();
    const duplicateIds = [];
    const seenDupes = new Set();
    let nodesWithoutBxId = 0;
    let nodesWithTransform = 0;
    let nodesWithChildren = 0;
    let nonIndexedPrimitives = 0;
    let totalTriangles = 0;
    let totalVertices = 0;
    let minTriangles = Infinity;
    let maxTriangles = 0;
    const globalMin = [Infinity, Infinity, Infinity];
    const globalMax = [-Infinity, -Infinity, -Infinity];

    for (let i = 0; i < gltf.nodes.length; i += 1) {
      const gn = gltf.nodes[i];
      if (!gn || typeof gn !== 'object') continue;
      const hasTransform = Boolean(gn.matrix || gn.translation || gn.rotation || gn.scale);
      if (hasTransform) nodesWithTransform += 1;
      if (Array.isArray(gn.children) && gn.children.length > 0) nodesWithChildren += 1;

      const bxId =
        gn.extras && Number.isInteger(gn.extras.bx_id) ? gn.extras.bx_id : null;
      if (bxId === null) {
        nodesWithoutBxId += 1;
        continue;
      }
      if (seenIds.has(bxId)) {
        if (!seenDupes.has(bxId)) {
          seenDupes.add(bxId);
          duplicateIds.push(bxId);
        }
        continue;
      }
      seenIds.add(bxId);

      const meshIndex = Number.isInteger(gn.mesh) ? gn.mesh : null;
      const mesh = meshIndex !== null ? gltf.meshes[meshIndex] : null;
      const primitives = mesh && Array.isArray(mesh.primitives) ? mesh.primitives : [];

      let triangles = 0;
      let vertices = 0;
      const minP = [Infinity, Infinity, Infinity];
      const maxP = [-Infinity, -Infinity, -Infinity];
      let hasBounds = false;

      for (let pIdx = 0; pIdx < primitives.length; pIdx += 1) {
        const prim = primitives[pIdx];
        if (!prim || typeof prim !== 'object') continue;
        let primVerts = 0;
        if (prim.attributes && Number.isInteger(prim.attributes.POSITION)) {
          const posAcc = accessors[prim.attributes.POSITION];
          if (posAcc && typeof posAcc.count === 'number') {
            primVerts = posAcc.count;
            vertices += posAcc.count;
            if (Array.isArray(posAcc.min) && posAcc.min.length === 3 && Array.isArray(posAcc.max) && posAcc.max.length === 3) {
              hasBounds = true;
              for (let k = 0; k < 3; k += 1) {
                if (posAcc.min[k] < minP[k]) minP[k] = posAcc.min[k];
                if (posAcc.max[k] > maxP[k]) maxP[k] = posAcc.max[k];
                if (posAcc.min[k] < globalMin[k]) globalMin[k] = posAcc.min[k];
                if (posAcc.max[k] > globalMax[k]) globalMax[k] = posAcc.max[k];
              }
            }
          }
        }
        if (Number.isInteger(prim.indices)) {
          const idxAcc = accessors[prim.indices];
          if (idxAcc && typeof idxAcc.count === 'number') {
            triangles += Math.floor(idxAcc.count / 3);
          }
        } else {
          nonIndexedPrimitives += 1;
          triangles += Math.floor(primVerts / 3);
        }
      }

      const centroid = hasBounds
        ? Object.freeze([
            (minP[0] + maxP[0]) / 2,
            (minP[1] + maxP[1]) / 2,
            (minP[2] + maxP[2]) / 2,
          ])
        : null;

      const entry = Object.freeze({
        id: bxId,
        node_index: i,
        mesh_index: meshIndex,
        node_name: typeof gn.name === 'string' ? gn.name : '',
        triangles,
        vertices,
        bbox_min: hasBounds ? Object.freeze([minP[0], minP[1], minP[2]]) : null,
        bbox_max: hasBounds ? Object.freeze([maxP[0], maxP[1], maxP[2]]) : null,
        centroid,
        has_node_transform: hasTransform,
      });

      byId[bxId] = entry;
      statsList.push(entry);
      totalTriangles += triangles;
      totalVertices += vertices;
      if (triangles < minTriangles) minTriangles = triangles;
      if (triangles > maxTriangles) maxTriangles = triangles;
    }

    duplicateIds.sort((a, b) => a - b);
    if (duplicateIds.length > 0) {
      return fail(
        'DUPLICATE_GLB_NODE_ID',
        `GLB contains duplicate extras.bx_id values: ${duplicateIds.join(', ')}.`,
        { duplicate_ids: duplicateIds }
      );
    }

    const hasGlobalBounds = Number.isFinite(globalMin[0]);
    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      glb_node_count: gltf.nodes.length,
      glb_mesh_count: gltf.meshes.length,
      indexed_structure_count: statsList.length,
      nodes_without_bx_id: nodesWithoutBxId,
      nodes_with_transform: nodesWithTransform,
      nodes_with_children: nodesWithChildren,
      non_indexed_primitives: nonIndexedPrimitives,
      total_triangles: totalTriangles,
      total_vertices: totalVertices,
      min_triangles: statsList.length > 0 ? minTriangles : 0,
      max_triangles: statsList.length > 0 ? maxTriangles : 0,
      avg_triangles: statsList.length > 0 ? Math.round(totalTriangles / statsList.length) : 0,
      bbox_min: hasGlobalBounds ? Object.freeze([globalMin[0], globalMin[1], globalMin[2]]) : null,
      bbox_max: hasGlobalBounds ? Object.freeze([globalMax[0], globalMax[1], globalMax[2]]) : null,
      mesh_stats_by_id: Object.freeze(byId),
      stats: Object.freeze(statsList),
      governance: getGovernanceEnvelope(),
    });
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

  function auditGlbAndManifestSemantics(glbBufferOrJson, manifestData) {
    const rawNodes = extractRawNodes(manifestData);
    if (!rawNodes) {
      return fail(
        'MANIFEST_SCHEMA_INVALID',
        'auditGlbAndManifestSemantics requires manifestData with "nodes" (or fallback "structures") array.'
      );
    }
    const glbStats = parseGlbMeshStats(glbBufferOrJson);
    if (!glbStats.ok) return glbStats;

    const manifestById = new Map();
    const duplicateManifestIds = [];
    const seenManifestDupes = new Set();
    for (let i = 0; i < rawNodes.length; i += 1) {
      const n = rawNodes[i];
      if (!n || !Number.isInteger(n.id)) continue;
      if (manifestById.has(n.id)) {
        if (!seenManifestDupes.has(n.id)) {
          seenManifestDupes.add(n.id);
          duplicateManifestIds.push(n.id);
        }
        continue;
      }
      manifestById.set(n.id, normalizeStructureNode(n));
    }
    duplicateManifestIds.sort((a, b) => a - b);

    const missingInGlb = [];
    for (const id of manifestById.keys()) {
      if (!Object.prototype.hasOwnProperty.call(glbStats.mesh_stats_by_id, id)) {
        missingInGlb.push(id);
      }
    }
    missingInGlb.sort((a, b) => a - b);

    const unmatchedInManifest = [];
    for (const s of glbStats.stats) {
      if (!manifestById.has(s.id)) unmatchedInManifest.push(s.id);
    }
    unmatchedInManifest.sort((a, b) => a - b);

    const sideX = { left: { sum: 0, n: 0 }, right: { sum: 0, n: 0 }, midline: { sum: 0, n: 0 } };
    const lobeZ = { 'Frontal lobe': { sum: 0, n: 0 }, 'Occipital lobe': { sum: 0, n: 0 } };
    const regionY = { 'Frontal lobe': { sum: 0, n: 0 }, Brainstem: { sum: 0, n: 0 }, Cerebellum: { sum: 0, n: 0 } };
    const categoryTriangles = {};

    for (const s of glbStats.stats) {
      const mn = manifestById.get(s.id);
      if (!mn) continue;
      categoryTriangles[mn.category] = (categoryTriangles[mn.category] || 0) + s.triangles;
      if (!s.centroid) continue;
      const [cx, cy, cz] = s.centroid;
      if (sideX[mn.hemisphere]) {
        sideX[mn.hemisphere].sum += cx;
        sideX[mn.hemisphere].n += 1;
      }
      if (lobeZ[mn.region]) {
        lobeZ[mn.region].sum += cz;
        lobeZ[mn.region].n += 1;
      }
      if (regionY[mn.region]) {
        regionY[mn.region].sum += cy;
        regionY[mn.region].n += 1;
      }
    }

    const meanOf = (bucket) => (bucket.n > 0 ? Number((bucket.sum / bucket.n).toFixed(5)) : null);
    const leftMeanX = meanOf(sideX.left);
    const rightMeanX = meanOf(sideX.right);
    const midlineMeanX = meanOf(sideX.midline);
    const frontalMeanZ = meanOf(lobeZ['Frontal lobe']);
    const occipitalMeanZ = meanOf(lobeZ['Occipital lobe']);
    const frontalMeanY = meanOf(regionY['Frontal lobe']);
    const brainstemMeanY = meanOf(regionY.Brainstem);
    const cerebellumMeanY = meanOf(regionY.Cerebellum);

    let inferredSceneAxes = 'UNDETERMINED_SCENE_LOCAL';
    if (
      leftMeanX !== null &&
      rightMeanX !== null &&
      leftMeanX > rightMeanX &&
      frontalMeanZ !== null &&
      occipitalMeanZ !== null &&
      frontalMeanZ > occipitalMeanZ &&
      frontalMeanY !== null &&
      brainstemMeanY !== null &&
      frontalMeanY > brainstemMeanY
    ) {
      inferredSceneAxes = 'GLTF_Y_UP_LSA_SCENE_LOCAL';
    } else if (
      leftMeanX !== null &&
      rightMeanX !== null &&
      rightMeanX > leftMeanX &&
      frontalMeanZ !== null &&
      occipitalMeanZ !== null &&
      frontalMeanZ > occipitalMeanZ &&
      frontalMeanY !== null &&
      brainstemMeanY !== null &&
      frontalMeanY > brainstemMeanY
    ) {
      inferredSceneAxes = 'GLTF_Y_UP_RSA_SCENE_LOCAL';
    }

    const alignmentOk =
      duplicateManifestIds.length === 0 &&
      missingInGlb.length === 0 &&
      unmatchedInManifest.length === 0 &&
      glbStats.nodes_without_bx_id === 0;

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      alignment_ok: alignmentOk,
      manifest_count: rawNodes.length,
      glb_node_count: glbStats.glb_node_count,
      glb_mesh_count: glbStats.glb_mesh_count,
      nodes_with_transform: glbStats.nodes_with_transform,
      nodes_with_children: glbStats.nodes_with_children,
      nodes_without_bx_id: glbStats.nodes_without_bx_id,
      non_indexed_primitives: glbStats.non_indexed_primitives,
      duplicate_manifest_ids: Object.freeze(duplicateManifestIds),
      duplicate_glb_ids: Object.freeze([]),
      missing_in_glb: Object.freeze(missingInGlb),
      unmatched_in_manifest: Object.freeze(unmatchedInManifest),
      total_triangles: glbStats.total_triangles,
      total_vertices: glbStats.total_vertices,
      min_triangles: glbStats.min_triangles,
      max_triangles: glbStats.max_triangles,
      avg_triangles: glbStats.avg_triangles,
      bbox_min: glbStats.bbox_min,
      bbox_max: glbStats.bbox_max,
      axis_means: Object.freeze({
        left_mean_x_m: leftMeanX,
        right_mean_x_m: rightMeanX,
        midline_mean_x_m: midlineMeanX,
        frontal_mean_z_m: frontalMeanZ,
        occipital_mean_z_m: occipitalMeanZ,
        frontal_mean_y_m: frontalMeanY,
        brainstem_mean_y_m: brainstemMeanY,
        cerebellum_mean_y_m: cerebellumMeanY,
      }),
      category_triangles: Object.freeze({ ...categoryTriangles }),
      inferred_scene_axes: inferredSceneAxes,
      registration_inferred: false,
      registration_warning:
        'Observed glTF scene-local axis signs and meter bounding boxes are descriptive only. Matching structure labels or meter units DO NOT establish registration to MNI152NLin2009cAsym, MNI152NLin6Asym, fsaverage, fsaverage5, or SUBJECT_NATIVE_T1W.',
      glb_mesh_stats: glbStats,
      governance: getGovernanceEnvelope(),
    });
  }

  function buildHierarchyIndex(manifestData, options = {}) {
    const rawNodes = extractRawNodes(manifestData);
    if (!rawNodes) {
      return fail(
        'MANIFEST_SCHEMA_INVALID',
        'Expected manifest object with "nodes" (or fallback "structures") array.'
      );
    }

    const strictUniqueIds = options.strictUniqueIds !== false;
    const seenIds = new Set();
    const duplicateIds = [];
    const seenDupes = new Set();
    for (let i = 0; i < rawNodes.length; i += 1) {
      const entry = rawNodes[i];
      if (!entry || !Number.isInteger(entry.id)) continue;
      if (seenIds.has(entry.id)) {
        if (!seenDupes.has(entry.id)) {
          seenDupes.add(entry.id);
          duplicateIds.push(entry.id);
        }
      } else {
        seenIds.add(entry.id);
      }
    }
    duplicateIds.sort((a, b) => a - b);
    if (strictUniqueIds && duplicateIds.length > 0) {
      return fail(
        'DUPLICATE_STRUCTURE_ID',
        `Manifest contains duplicate structure IDs: ${duplicateIds.join(', ')}.`,
        { duplicate_ids: duplicateIds }
      );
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
    const byId = {};

    for (let i = 0; i < nodes.length; i += 1) {
      const n = nodes[i];
      if (n.id !== null && !Object.prototype.hasOwnProperty.call(byId, n.id)) {
        byId[n.id] = n;
      }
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
      duplicate_ids: Object.freeze(duplicateIds),
      hemisphere_counts: Object.freeze({ ...hemisphereCounts }),
      source_counts: Object.freeze({ ...sourceCounts }),
      categories: Object.freeze(frozenTree),
      ta2_index: Object.freeze(frozenTa2),
      by_id: Object.freeze(byId),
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
      return fail(
        'MANIFEST_SCHEMA_INVALID',
        'selectStructures requires a hierarchy index, manifest, or structure array.'
      );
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

  function findRelatedStructures(indexOrInput, structureId, options = {}) {
    const index =
      indexOrInput && indexOrInput.by_id && Array.isArray(indexOrInput.structures)
        ? indexOrInput
        : buildHierarchyIndex(indexOrInput);
    if (!index || !index.ok) return index;

    if (!Number.isInteger(structureId) || !Object.prototype.hasOwnProperty.call(index.by_id, structureId)) {
      return fail(
        'STRUCTURE_NOT_FOUND',
        `Structure ID ${String(structureId)} was not found in the hierarchy index.`
      );
    }

    const selected = index.by_id[structureId];
    const maxPerGroup =
      Number.isInteger(options.maxPerGroup) && options.maxPerGroup > 0
        ? options.maxPerGroup
        : 24;

    const oppositeHemi =
      selected.hemisphere === 'left'
        ? 'right'
        : selected.hemisphere === 'right'
          ? 'left'
          : null;
    const targetLabelNorm = selected.label.trim().toLowerCase();

    let bilateralPartner = null;
    const sameRegionIds = [];
    const sameCategoryIds = [];
    const sharedTa2Set = new Set();

    const specificTerms = selected.ta2.filter(
      (t) => !GENERIC_TA2_ROOT_TERMS.has(t.trim().toLowerCase())
    );
    const specificTermNormSet = new Set(specificTerms.map((t) => t.trim().toLowerCase()));
    const matchedTermsSet = new Set();

    for (let i = 0; i < index.structures.length; i += 1) {
      const n = index.structures[i];
      if (n.id === selected.id) continue;

      if (
        !bilateralPartner &&
        oppositeHemi &&
        n.hemisphere === oppositeHemi &&
        n.category === selected.category &&
        n.label.trim().toLowerCase() === targetLabelNorm
      ) {
        bilateralPartner = n;
      }

      if (n.region === selected.region) {
        sameRegionIds.push(n.id);
      }
      if (n.category === selected.category) {
        sameCategoryIds.push(n.id);
      }
      for (let j = 0; j < n.ta2.length; j += 1) {
        const term = n.ta2[j];
        const norm = term.trim().toLowerCase();
        if (specificTermNormSet.has(norm)) {
          sharedTa2Set.add(n.id);
          matchedTermsSet.add(term);
        }
      }
    }

    sameRegionIds.sort((a, b) => a - b);
    sameCategoryIds.sort((a, b) => a - b);
    const sharedTa2Ids = Array.from(sharedTa2Set).sort((a, b) => a - b);
    const sharedTa2Terms = Array.from(matchedTermsSet).sort();

    return Object.freeze({
      ok: true,
      selected,
      bilateral_partner: bilateralPartner,
      same_region_count: sameRegionIds.length,
      same_region_ids: Object.freeze(sameRegionIds.slice(0, maxPerGroup)),
      same_category_count: sameCategoryIds.length,
      same_category_ids: Object.freeze(sameCategoryIds.slice(0, maxPerGroup)),
      shared_ta2_terms: Object.freeze(sharedTa2Terms),
      shared_ta2_count: sharedTa2Ids.length,
      shared_ta2_ids: Object.freeze(sharedTa2Ids.slice(0, maxPerGroup)),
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
      return fail(
        'MANIFEST_SCHEMA_INVALID',
        'planGeometryLoad requires a hierarchy index, manifest, or structure array.'
      );
    }

    const tierName = typeof options.tier === 'string' ? options.tier.trim().toLowerCase() : 'medium';
    if (!Object.prototype.hasOwnProperty.call(LOD_TIERS, tierName)) {
      return fail(
        'UNSUPPORTED_LOD_TIER',
        `LOD tier "${String(options.tier)}" must be one of coarse, medium, fine.`
      );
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

    const glbMeshStats = options.glbMeshStats || null;
    const meshStatsById =
      options.meshStatsById ||
      (glbMeshStats && glbMeshStats.mesh_stats_by_id ? glbMeshStats.mesh_stats_by_id : null);
    const usingParsedGlb = !options.meshStatsById && Boolean(glbMeshStats && glbMeshStats.mesh_stats_by_id);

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
    const skippedOversizedIds = [];
    let loadedTriangles = 0;
    let loadedVertices = 0;
    let exactStatsCount = 0;
    let heuristicStatsCount = 0;
    let hitMeshLimit = false;
    let hitTriangleLimit = false;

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
        if (!fitsMeshBudget) hitMeshLimit = true;
        if (!fitsTriangleBudget) {
          hitTriangleLimit = true;
          skippedOversizedIds.push(n.id);
        }
        deferredIds.push(n.id);
      }
    }

    const totalCandidates = structures.length;
    const coverageRatio = totalCandidates > 0 ? loadedIds.length / totalCandidates : 1;
    let triangleCountSource = 'heuristic_estimate_no_gltf_parsed';
    if (loadedIds.length > 0 && exactStatsCount === loadedIds.length) {
      triangleCountSource = usingParsedGlb ? 'parsed_glb_mesh_stats' : 'caller_supplied_gltf_stats';
    } else if (exactStatsCount > 0) {
      triangleCountSource = 'mixed_gltf_and_heuristic';
    } else if (loadedIds.length === 0 && (usingParsedGlb || meshStatsById)) {
      triangleCountSource = usingParsedGlb ? 'parsed_glb_mesh_stats' : 'caller_supplied_gltf_stats';
    }

    const isHeuristicBudget =
      triangleCountSource === 'heuristic_estimate_no_gltf_parsed' ||
      triangleCountSource === 'mixed_gltf_and_heuristic';

    let exhaustionReason = 'none';
    if (maxMeshes === 0 || maxTriangles === 0) {
      exhaustionReason = 'zero_budget';
    } else if (hitMeshLimit && hitTriangleLimit) {
      exhaustionReason = 'mesh_and_triangle_budget';
    } else if (hitMeshLimit) {
      exhaustionReason = 'mesh_budget';
    } else if (hitTriangleLimit) {
      exhaustionReason = 'triangle_budget';
    }
    const budgetExhausted = exhaustionReason !== 'none';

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
      skipped_oversized_ids: Object.freeze(skippedOversizedIds),
      estimated_triangles: loadedTriangles,
      estimated_vertices: loadedVertices,
      triangle_count_source: triangleCountSource,
      is_heuristic_budget: isHeuristicBudget,
      exact_stats_meshes: exactStatsCount,
      heuristic_stats_meshes: heuristicStatsCount,
      mesh_budget_utilization: maxMeshes > 0 ? loadedIds.length / maxMeshes : 0,
      triangle_budget_utilization: maxTriangles > 0 ? loadedTriangles / maxTriangles : 0,
      coverage_ratio: coverageRatio,
      truncated_by_budget: deferredIds.length > 0,
      budget_exhausted: budgetExhausted,
      exhaustion_reason: exhaustionReason,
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
          is_heuristic_budget: lastPlan.is_heuristic_budget,
          budget_exhausted: lastPlan.budget_exhausted,
          exhaustion_reason: lastPlan.exhaustion_reason,
          coverage_ratio: lastPlan.coverage_ratio,
          mesh_budget_utilization: lastPlan.mesh_budget_utilization,
          triangle_budget_utilization: lastPlan.triangle_budget_utilization,
          iterations,
          total_elapsed_ms: elapsedMs,
          mean_elapsed_ms: elapsedMs / iterations,
          gpu_fps_measured: false,
        })
      );
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      measurement_scope: 'cpu_selection_and_lod_planning_only_not_gpu_fps',
      gpu_fps_measured: false,
      tiers: Object.freeze(results),
      governance: getGovernanceEnvelope(),
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    PRIMARY_COARSE_CATEGORIES,
    GENERIC_TA2_ROOT_TERMS,
    DEFAULT_HEURISTIC_TRIANGLES_PER_MESH,
    DEFAULT_HEURISTIC_VERTICES_PER_MESH,
    LOD_TIERS,
    getGovernanceEnvelope,
    normalizeHemisphere,
    parseGlbMeshStats,
    auditGlbAndManifestSemantics,
    buildHierarchyIndex,
    selectStructures,
    findRelatedStructures,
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
