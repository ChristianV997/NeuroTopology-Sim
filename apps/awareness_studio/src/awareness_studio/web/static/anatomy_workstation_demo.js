/* Standalone interactive workstation demonstration & CLI verifier for the
 * isolated anatomy provenance, coordinate-registration, hierarchy, and LOD
 * modules (#706). Designed to mirror PR #705's `nts-atlas` message namespace
 * without modifying any shared #705 files.
 *
 * Run offline from CLI:
 *   node apps/awareness_studio/src/awareness_studio/web/static/anatomy_workstation_demo.js
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.workstation_demo.v1';

  function loadSibling(globalName, relativePath) {
    if (typeof require === 'function') {
      try {
        return require(relativePath);
      } catch (_err) {
        // Fallback to browser global when included via <script> tags.
      }
    }
    if (root && root[globalName]) return root[globalName];
    return null;
  }

  function runWorkstationDemo(options = {}) {
    const Bridge =
      (options.deps && options.deps.bridge) ||
      loadSibling('NTSAnatomyRegistrationBridge', './anatomy_registration_bridge.js');
    if (!Bridge) {
      throw new Error('anatomy_workstation_demo.js requires anatomy_registration_bridge.js.');
    }

    const { manifestData, glbBuffer, glbJson } = options;
    const ctx = Bridge.createAtlasRegistrationContext({
      manifestData,
      glbBuffer,
      glbJson,
      deps: options.deps,
    });
    if (!ctx.ok) return ctx;

    // 1. Coordinate semantics audit (GLB vs manifest).
    const audit = ctx.auditCoordinateSemantics();
    const auditSummary = audit.ok
      ? Object.freeze({
          ok: true,
          alignment_ok: audit.alignment_ok,
          manifest_count: audit.manifest_count,
          glb_node_count: audit.glb_node_count,
          total_triangles: audit.total_triangles,
          total_vertices: audit.total_vertices,
          inferred_scene_axes: audit.inferred_scene_axes,
          axis_means: audit.axis_means,
          category_triangles: audit.category_triangles,
          registration_inferred: audit.registration_inferred,
          registration_warning: audit.registration_warning,
        })
      : audit;

    // 2. Select anatomy, highlight related structures, inspect source/license.
    const cortexSelection = ctx.selectStructures({
      category: 'cortex',
      hemisphere: 'left',
      coreOnly: true,
    });
    const hcpSelection = ctx.selectStructures({ hcpOnly: true });

    const defaultPrimaryId =
      Number.isInteger(options.selectedStructureId)
        ? options.selectedStructureId
        : cortexSelection.ok && cortexSelection.ids.length > 0
          ? cortexSelection.ids[0]
          : null;
    const hcpSampleId =
      hcpSelection.ok && hcpSelection.ids.length > 0 ? hcpSelection.ids[0] : null;

    const inspectedPrimary =
      defaultPrimaryId !== null ? ctx.inspectStructure(defaultPrimaryId) : null;
    const inspectedHcp = hcpSampleId !== null ? ctx.inspectStructure(hcpSampleId) : null;

    // 3. LOD planning using actual parsed GLB mesh stats (when supplied).
    const lodTier = typeof options.lodTier === 'string' ? options.lodTier : 'coarse';
    const selectedLod = ctx.planLOD({ tier: lodTier });
    const cortexFocusedLod = ctx.planLOD({
      tier: 'medium',
      selectedCategories: ['cortex'],
      maxTriangles: 150000,
    });
    const perfReport = ctx.measurePerformance({ iterations: 3 });

    // 4. Visibly abstain on unregistered overlays matching #705 spaces.
    const mni6Schaefer = {
      coordinate_frame: 'MNI152NLin6Asym',
      units: 'mm',
      orientation: 'RAS+',
      atlas_identity: {
        atlas_id: 'Schaefer2018_100Parcels_7Networks',
        atlas_version: 'ds006644-ses-02',
        sha256: null,
      },
    };
    const fsaverage5Eeg = {
      coordinate_frame: 'fsaverage5',
      units: 'mm',
      orientation: 'RAS+',
      atlas_identity: {
        atlas_id: 'fsaverage5-scalp-projection',
        atlas_version: 'v1',
        sha256: null,
      },
    };
    const subjectNative = {
      coordinate_frame: 'SUBJECT_NATIVE_T1W',
      units: 'mm',
      orientation: 'RAS+',
      atlas_identity: {
        atlas_id: 'synthetic-subject-t1w',
        atlas_version: 'v1',
        sha256: null,
      },
    };
    const nonlinearAttempt = {
      transform_id: 'tx-unsupported-syn-warp',
      transform_model: 'syn_nonlinear',
      source_frame: 'MNI152NLin6Asym',
      target_frame: 'GLB_SCENE_LOCAL',
      source_units: 'mm',
      target_units: 'm',
      source_orientation: 'RAS+',
      target_orientation: 'LPS+',
      direction: 'forward',
      source_atlas_identity: mni6Schaefer.atlas_identity,
      target_atlas_identity: ctx.target_asset.atlas_identity,
      matrix: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
    };

    const abstentions = Object.freeze([
      Object.freeze({
        label: 'Schaefer-100 (MNI152NLin6Asym, mm, RAS+) -> brain.glb',
        banner: ctx.formatOverlayAbstention(ctx.validateOverlay(mni6Schaefer)),
      }),
      Object.freeze({
        label: 'Scalp EEG projection (fsaverage5, mm, RAS+) -> brain.glb',
        banner: ctx.formatOverlayAbstention(ctx.validateOverlay(fsaverage5Eeg)),
      }),
      Object.freeze({
        label: 'Subject-native T1w (SUBJECT_NATIVE_T1W, mm, RAS+) -> brain.glb',
        banner: ctx.formatOverlayAbstention(ctx.validateOverlay(subjectNative)),
      }),
      Object.freeze({
        label: 'Nonlinear ANTs SyN warp attempt -> brain.glb',
        banner: ctx.formatOverlayAbstention(
          ctx.validateOverlay(
            mni6Schaefer,
            {
              coordinate_frame: 'GLB_SCENE_LOCAL',
              units: 'm',
              orientation: 'LPS+',
              atlas_identity: ctx.target_asset.atlas_identity,
            },
            nonlinearAttempt
          )
        ),
      }),
    ]);

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      atlas_namespace: ctx.atlas_namespace,
      disclaimer:
        'Reference anatomy only (CC BY-SA 4.0 + HCP Open Access Data Use Terms for 42 meshes). Not individual anatomy or clinical evidence.',
      audit_summary: auditSummary,
      selections: Object.freeze({
        left_cortex_core_count: cortexSelection.ok ? cortexSelection.count : 0,
        hcp_derived_count: hcpSelection.ok ? hcpSelection.count : 0,
      }),
      inspected_primary: inspectedPrimary,
      inspected_hcp_sample: inspectedHcp,
      lod_plan: selectedLod,
      cortex_focused_lod: cortexFocusedLod,
      performance: perfReport,
      overlay_abstentions: abstentions,
      governance: ctx.getGovernanceEnvelope(),
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    runWorkstationDemo,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyWorkstationDemo = api;
  }

  // Offline CLI runner when invoked directly via Node.
  if (typeof require !== 'undefined' && typeof module !== 'undefined' && require.main === module) {
    const fs = require('node:fs');
    const path = require('node:path');
    const anatomyDir = path.join(__dirname, 'anatomy');
    const manifestData = JSON.parse(
      fs.readFileSync(path.join(anatomyDir, 'manifest.json'), 'utf8')
    );
    const glbBuffer = fs.readFileSync(path.join(anatomyDir, 'brain.glb'));
    const report = runWorkstationDemo({ manifestData, glbBuffer });
    const compact = {
      ok: report.ok,
      schema_version: report.schema_version,
      atlas_namespace: report.atlas_namespace,
      disclaimer: report.disclaimer,
      audit: {
        alignment_ok: report.audit_summary.alignment_ok,
        manifest_count: report.audit_summary.manifest_count,
        glb_node_count: report.audit_summary.glb_node_count,
        total_triangles: report.audit_summary.total_triangles,
        total_vertices: report.audit_summary.total_vertices,
        inferred_scene_axes: report.audit_summary.inferred_scene_axes,
        axis_means: report.audit_summary.axis_means,
        registration_inferred: report.audit_summary.registration_inferred,
      },
      selections: report.selections,
      inspected_primary: report.inspected_primary && report.inspected_primary.ok
        ? {
            id: report.inspected_primary.structure.id,
            label: report.inspected_primary.structure.label,
            hemisphere: report.inspected_primary.structure.hemisphere,
            source: report.inspected_primary.provenance_license.source,
            license: report.inspected_primary.provenance_license.license,
            is_hcp_derived: report.inspected_primary.provenance_license.is_hcp_derived,
            triangles: report.inspected_primary.glb_stats && report.inspected_primary.glb_stats.triangles,
            bilateral_partner_id: report.inspected_primary.related.bilateral_partner
              ? report.inspected_primary.related.bilateral_partner.id
              : null,
            shared_ta2_terms: report.inspected_primary.related.shared_ta2_terms,
          }
        : null,
      inspected_hcp_sample: report.inspected_hcp_sample && report.inspected_hcp_sample.ok
        ? {
            id: report.inspected_hcp_sample.structure.id,
            label: report.inspected_hcp_sample.structure.label,
            source: report.inspected_hcp_sample.provenance_license.source,
            hcp_acknowledgment_required: report.inspected_hcp_sample.provenance_license.hcp_acknowledgment_required,
            triangles: report.inspected_hcp_sample.glb_stats && report.inspected_hcp_sample.glb_stats.triangles,
          }
        : null,
      lod_plan: {
        tier: report.lod_plan.tier,
        loaded_mesh_count: report.lod_plan.loaded_mesh_count,
        estimated_triangles: report.lod_plan.estimated_triangles,
        triangle_count_source: report.lod_plan.triangle_count_source,
        is_heuristic_budget: report.lod_plan.is_heuristic_budget,
        budget_exhausted: report.lod_plan.budget_exhausted,
        exhaustion_reason: report.lod_plan.exhaustion_reason,
      },
      cortex_focused_lod: {
        tier: report.cortex_focused_lod.tier,
        loaded_mesh_count: report.cortex_focused_lod.loaded_mesh_count,
        estimated_triangles: report.cortex_focused_lod.estimated_triangles,
        triangle_count_source: report.cortex_focused_lod.triangle_count_source,
        is_heuristic_budget: report.cortex_focused_lod.is_heuristic_budget,
        budget_exhausted: report.cortex_focused_lod.budget_exhausted,
      },
      gpu_fps_measured: report.performance.gpu_fps_measured,
      measurement_scope: report.performance.measurement_scope,
      overlay_abstentions: report.overlay_abstentions.map((a) => ({
        label: a.label,
        status: a.banner.status,
        code: a.banner.code,
        allow_overlay: a.banner.allow_overlay,
      })),
      governance: report.governance,
    };
    process.stdout.write(`${JSON.stringify(compact, null, 2)}\n`);
    process.exitCode = report.ok ? 0 : 1;
  }
})(typeof window !== 'undefined' ? window : globalThis);
