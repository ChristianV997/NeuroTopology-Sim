/* Per-mesh GLB metadata extraction & manifest join for the reference brain atlas.
 * Preserves structure IDs, attribution, hemisphere, and category while strictly
 * distinguishing parsed GLB accessor triangle/vertex counts from heuristic estimates.
 *
 * Isolated UMD module: zero external dependencies.
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.mesh_metadata.v1';
  const DEFAULT_HEURISTIC_TRIS = 500;
  const DEFAULT_HEURISTIC_VERTS = 320;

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

  function resolveHierarchyLod(injected) {
    if (injected && typeof injected.parseGlbMeshStats === 'function') return injected;
    if (typeof require === 'function') {
      try {
        return require('./anatomy_hierarchy_lod.js');
      } catch (_err) {
        // Fallback to global below.
      }
    }
    return root && root.NTSAnatomyHierarchyLOD ? root.NTSAnatomyHierarchyLOD : null;
  }

  function normalizeHemisphere(raw) {
    const val = String(raw || '').trim().toLowerCase();
    if (val === 'left' || val === 'l') return 'left';
    if (val === 'right' || val === 'r') return 'right';
    if (val === 'midline' || val === 'median' || val === 'bilateral' || val === 'center') return 'midline';
    return 'unspecified';
  }

  function extractPerMeshMetadata(options) {
    const opts = options && typeof options === 'object' ? options : {};
    const manifest = opts.manifestData;
    if (!manifest || typeof manifest !== 'object') {
      return Object.freeze({
        ok: false,
        schema_version: SCHEMA_VERSION,
        error: 'manifestData object is required',
        governance: getGovernanceEnvelope(),
      });
    }

    const rawNodes = Array.isArray(manifest.nodes)
      ? manifest.nodes
      : (Array.isArray(manifest.structures) ? manifest.structures : null);
    if (!rawNodes || rawNodes.length === 0) {
      return Object.freeze({
        ok: false,
        schema_version: SCHEMA_VERSION,
        error: 'manifestData must contain a non-empty nodes or structures array',
        governance: getGovernanceEnvelope(),
      });
    }

    const lod = resolveHierarchyLod(opts.hierarchyLod);
    let parsedStats = null;
    if (opts.glbMeshStats && opts.glbMeshStats.ok && opts.glbMeshStats.mesh_stats_by_id) {
      parsedStats = opts.glbMeshStats;
    } else if (opts.glbBuffer) {
      if (!lod || typeof lod.parseGlbMeshStats !== 'function') {
        return Object.freeze({
          ok: false,
          schema_version: SCHEMA_VERSION,
          error: 'NTSAnatomyHierarchyLOD.parseGlbMeshStats is required to parse glbBuffer',
          governance: getGovernanceEnvelope(),
        });
      }
      const parsed = lod.parseGlbMeshStats(opts.glbBuffer);
      if (!parsed || !parsed.ok) {
        return Object.freeze({
          ok: false,
          schema_version: SCHEMA_VERSION,
          error: (parsed && parsed.error) || 'Failed to parse glbBuffer mesh stats',
          governance: getGovernanceEnvelope(),
        });
      }
      parsedStats = parsed;
    }

    const statsById = parsedStats ? parsedStats.mesh_stats_by_id : null;
    const hTris = Number.isFinite(opts.heuristicTrianglesPerMesh)
      ? opts.heuristicTrianglesPerMesh
      : (lod && lod.DEFAULT_HEURISTIC_TRIANGLES_PER_MESH) || DEFAULT_HEURISTIC_TRIS;
    const hVerts = Number.isFinite(opts.heuristicVerticesPerMesh)
      ? opts.heuristicVerticesPerMesh
      : (lod && lod.DEFAULT_HEURISTIC_VERTICES_PER_MESH) || DEFAULT_HEURISTIC_VERTS;

    const entries = [];
    const byId = Object.create(null);
    let measuredCount = 0;
    let estimatedCount = 0;
    let totalTriangles = 0;
    let totalVertices = 0;

    for (let i = 0; i < rawNodes.length; i += 1) {
      const node = rawNodes[i];
      if (!node || typeof node !== 'object') continue;
      const id = node.id;
      const key = String(id);
      const glbStat = statsById ? statsById[key] : null;
      const isMeasured = Boolean(
        glbStat &&
        Number.isFinite(glbStat.triangles) &&
        Number.isFinite(glbStat.vertices)
      );
      const triangles = isMeasured ? glbStat.triangles : hTris;
      const vertices = isMeasured ? glbStat.vertices : hVerts;
      const sourceLabel = isMeasured
        ? 'parsed_glb_json_accessors'
        : 'heuristic_estimate_no_gltf_parsed';

      if (isMeasured) measuredCount += 1;
      else estimatedCount += 1;
      totalTriangles += triangles;
      totalVertices += vertices;

      const entry = Object.freeze({
        id,
        name: typeof node.name === 'string' ? node.name : String(node.label || id),
        label: typeof node.label === 'string' ? node.label : String(node.name || id),
        category: typeof node.category === 'string' ? node.category : 'uncategorized',
        hemisphere: normalizeHemisphere(node.side || node.hemisphere),
        region: typeof node.region === 'string' ? node.region : null,
        core: Boolean(node.core),
        attribution_source: typeof node.source === 'string' ? node.source : 'unspecified',
        node_index: glbStat ? glbStat.node_index : null,
        mesh_index: glbStat ? glbStat.mesh_index : null,
        triangles,
        vertices,
        bbox_min: glbStat && Array.isArray(glbStat.bbox_min) ? Object.freeze([...glbStat.bbox_min]) : null,
        bbox_max: glbStat && Array.isArray(glbStat.bbox_max) ? Object.freeze([...glbStat.bbox_max]) : null,
        centroid: glbStat && Array.isArray(glbStat.centroid) ? Object.freeze([...glbStat.centroid]) : null,
        has_node_transform: glbStat ? Boolean(glbStat.has_node_transform) : false,
        is_measured: isMeasured,
        triangle_count_source: sourceLabel,
      });
      entries.push(entry);
      byId[key] = entry;
    }

    // Deterministic ordering by structure ID (numeric when possible, else lexicographic)
    entries.sort((a, b) => {
      const na = Number(a.id);
      const nb = Number(b.id);
      if (Number.isFinite(na) && Number.isFinite(nb) && na !== nb) return na - nb;
      return String(a.id).localeCompare(String(b.id));
    });

    const allMeasured = entries.length > 0 && estimatedCount === 0;
    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      mesh_count: entries.length,
      measured_mesh_count: measuredCount,
      estimated_mesh_count: estimatedCount,
      all_counts_measured: allMeasured,
      triangle_count_source: allMeasured
        ? 'parsed_glb_json_accessors'
        : (measuredCount > 0 ? 'mixed_parsed_and_heuristic' : 'heuristic_estimate_no_gltf_parsed'),
      total_triangles: totalTriangles,
      total_vertices: totalVertices,
      glb_mesh_count: parsedStats ? parsedStats.glb_mesh_count : null,
      glb_node_count: parsedStats ? parsedStats.glb_node_count : null,
      bbox_min: parsedStats && Array.isArray(parsedStats.bbox_min) ? Object.freeze([...parsedStats.bbox_min]) : null,
      bbox_max: parsedStats && Array.isArray(parsedStats.bbox_max) ? Object.freeze([...parsedStats.bbox_max]) : null,
      entries: Object.freeze(entries),
      by_id: Object.freeze(byId),
      governance: getGovernanceEnvelope(),
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    getGovernanceEnvelope,
    extractPerMeshMetadata,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyMeshMetadata = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
