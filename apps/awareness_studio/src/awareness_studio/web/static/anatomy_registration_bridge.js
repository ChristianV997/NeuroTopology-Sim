/* Compact, zero-coupling integration facade connecting the isolated anatomy
 * provenance, coordinate-transform validation, registration-contract binding,
 * and hierarchy/GLB-audit/LOD modules so Codex (#704/#705) can mount trustworthy
 * anatomy workstation checks without editing shared files.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.registration_bridge.v2';
  const ATLAS_NAMESPACE = 'nts-atlas';

  function loadSibling(globalName, relativePath) {
    if (typeof require === 'function') {
      try {
        return require(relativePath);
      } catch (_err) {
        // Fallback to browser global below when bundled or loaded via script tag.
      }
    }
    if (root && root[globalName]) return root[globalName];
    return null;
  }

  function resolveDeps(injected) {
    const provenance =
      (injected && injected.provenance) ||
      loadSibling('NTSAnatomyProvenance', './anatomy_asset_provenance.js');
    const transforms =
      (injected && injected.transforms) ||
      loadSibling('NTSAnatomyTransforms', './anatomy_coordinate_transforms.js');
    const hierarchyLod =
      (injected && injected.hierarchyLod) ||
      loadSibling('NTSAnatomyHierarchyLOD', './anatomy_hierarchy_lod.js');

    if (!provenance || !transforms || !hierarchyLod) {
      throw new Error(
        'NTSAnatomyRegistrationBridge requires anatomy_asset_provenance.js, anatomy_coordinate_transforms.js, and anatomy_hierarchy_lod.js.'
      );
    }
    return { provenance, transforms, hierarchyLod };
  }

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

  function formatOverlayAbstention(result) {
    if (!result || result.ok === true) {
      return Object.freeze({
        namespace: ATLAS_NAMESPACE,
        status: 'ALLOWED',
        code: null,
        headline: 'Overlay registration validated',
        detail: 'Explicit transform contract verified. Reference anatomy is not individual anatomy or clinical evidence.',
        allow_overlay: true,
        text_only: true,
        governance: getGovernanceEnvelope(),
      });
    }
    const code = typeof result.abstention_code === 'string' ? result.abstention_code : 'UNREGISTERED_OVERLAY';
    const detail = typeof result.reason === 'string' ? result.reason : 'Overlay abstained because registration could not be verified.';
    return Object.freeze({
      namespace: ATLAS_NAMESPACE,
      status: 'ABSTAINED',
      code,
      headline: `Overlay blocked (${code})`,
      detail,
      allow_overlay: false,
      text_only: true,
      governance: getGovernanceEnvelope(),
    });
  }

  function createAtlasRegistrationContext(options = {}) {
    const { provenance, transforms, hierarchyLod } = resolveDeps(options.deps);
    const manifestData = options.manifestData || null;
    const glbInput = options.glbBuffer || options.glbJson || null;

    let targetDescriptorRes;
    if (options.targetAsset) {
      targetDescriptorRes = provenance.validateAnatomyAssetDescriptor(options.targetAsset);
    } else {
      targetDescriptorRes = provenance.buildBrainGlbReferenceDescriptor(manifestData, {
        manifestSha256: options.manifestSha256,
        glbSha256: options.glbSha256,
      });
    }
    if (!targetDescriptorRes.ok) {
      return targetDescriptorRes;
    }

    const targetAsset = targetDescriptorRes.descriptor;
    const hierarchy = manifestData ? hierarchyLod.buildHierarchyIndex(manifestData) : null;
    if (hierarchy && !hierarchy.ok) {
      return hierarchy;
    }

    let glbAudit = null;
    let glbMeshStats = null;
    if (glbInput) {
      if (manifestData) {
        glbAudit = hierarchyLod.auditGlbAndManifestSemantics(glbInput, manifestData);
        if (!glbAudit.ok) return glbAudit;
        if (!glbAudit.alignment_ok) return Object.freeze({
          ok: false, abstention_code: 'GLB_MANIFEST_ALIGNMENT_FAILED',
          reason: 'Mesh and manifest structure IDs do not align.', governance: getGovernanceEnvelope(),
        });
        glbMeshStats = glbAudit.glb_mesh_stats;
      } else {
        glbMeshStats = hierarchyLod.parseGlbMeshStats(glbInput);
        if (!glbMeshStats.ok) return glbMeshStats;
      }
    }

    function validateOverlay(sourceSpec, targetSpec, transformContract) {
      const effectiveTarget = targetSpec || {
        coordinate_frame: targetAsset.coordinate_frame,
        units: targetAsset.units,
        orientation: targetAsset.orientation,
        atlas_identity: targetAsset.atlas_identity,
      };
      return transforms.validateSpatialOverlay(sourceSpec, effectiveTarget, transformContract);
    }

    function validateAssetOverlay(sourceAsset, transformContract, registrationContract) {
      const pairing = provenance.validateParticipantVsReferencePairing(
        sourceAsset,
        targetAsset,
        registrationContract
      );
      if (!pairing.ok) return pairing;

      const overlay = validateOverlay(
        {
          coordinate_frame: sourceAsset.coordinate_frame,
          units: sourceAsset.units,
          orientation: sourceAsset.orientation,
          atlas_identity: sourceAsset.atlas_identity,
        },
        null,
        transformContract
      );
      if (!overlay.ok) return overlay;

      return Object.freeze({
        ok: true,
        schema_version: SCHEMA_VERSION,
        pairing,
        overlay,
        governance: getGovernanceEnvelope(),
      });
    }

    function validateRegistrationBinding(bindingOptions = {}) {
      const sourceAsset = bindingOptions.sourceAsset;
      const effectiveTarget = bindingOptions.targetAsset || targetAsset;
      const registrationContract = bindingOptions.registrationContract;
      const transformContract = bindingOptions.transformContract;

      const pairing = provenance.validateParticipantVsReferencePairing(
        sourceAsset,
        effectiveTarget,
        registrationContract
      );
      if (!pairing.ok) return pairing;

      const binding = transforms.validateRegistrationContract(registrationContract, {
        sourceAsset,
        targetAsset: effectiveTarget,
        transformContract,
        evaluationTimeIso: bindingOptions.evaluationTimeIso,
        expectedSourceSha256: bindingOptions.expectedSourceSha256,
        expectedTargetSha256: bindingOptions.expectedTargetSha256,
      });
      if (!binding.ok) return binding;

      return Object.freeze({
        ok: true,
        schema_version: SCHEMA_VERSION,
        pairing,
        binding,
        banner: formatOverlayAbstention(binding),
        governance: getGovernanceEnvelope(),
      });
    }

    function transformPoints(points, sourceSpec, targetSpec, transformContract) {
      const effectiveTarget = targetSpec || {
        coordinate_frame: targetAsset.coordinate_frame,
        units: targetAsset.units,
        orientation: targetAsset.orientation,
        atlas_identity: targetAsset.atlas_identity,
      };
      return transforms.transformPointCloud(points, sourceSpec, effectiveTarget, transformContract);
    }

    function selectStructures(filter) {
      if (!hierarchy) {
        return Object.freeze({
          ok: false,
          abstention_code: 'MANIFEST_NOT_LOADED',
          reason: 'No manifestData was provided when creating the atlas registration context.',
          governance: getGovernanceEnvelope(),
        });
      }
      return hierarchyLod.selectStructures(hierarchy, filter);
    }

    function inspectStructure(structureId, inspectOptions = {}) {
      if (!hierarchy) {
        return Object.freeze({
          ok: false,
          abstention_code: 'MANIFEST_NOT_LOADED',
          reason: 'No manifestData was provided when creating the atlas registration context.',
          governance: getGovernanceEnvelope(),
        });
      }
      const related = hierarchyLod.findRelatedStructures(hierarchy, structureId, inspectOptions);
      if (!related.ok) return related;

      const node = related.selected;
      const license = provenance.getStructureLicenseAttribution(node);
      const glbStats =
        glbMeshStats && Object.prototype.hasOwnProperty.call(glbMeshStats.mesh_stats_by_id, node.id)
          ? glbMeshStats.mesh_stats_by_id[node.id]
          : null;

      return Object.freeze({
        ok: true,
        schema_version: SCHEMA_VERSION,
        structure: node,
        glb_stats: glbStats,
        provenance_license: license,
        related: Object.freeze({
          bilateral_partner: related.bilateral_partner,
          same_region_count: related.same_region_count,
          same_region_ids: related.same_region_ids,
          same_category_count: related.same_category_count,
          same_category_ids: related.same_category_ids,
          shared_ta2_terms: related.shared_ta2_terms,
          shared_ta2_count: related.shared_ta2_count,
          shared_ta2_ids: related.shared_ta2_ids,
        }),
        governance: getGovernanceEnvelope(),
      });
    }

    function auditCoordinateSemantics() {
      if (!glbAudit) {
        return Object.freeze({
          ok: false,
          abstention_code: 'GLB_NOT_LOADED',
          reason: 'Provide glbBuffer or glbJson (plus manifestData) to audit GLB/manifest coordinate semantics.',
          governance: getGovernanceEnvelope(),
        });
      }
      return glbAudit;
    }

    function assessOverlayReadiness() {
      return Object.freeze({
        ok: true, schema_version: SCHEMA_VERSION,
        asset_id: targetAsset.asset_id, coordinate_frame: targetAsset.coordinate_frame,
        orientation: targetAsset.orientation, can_support_scientific_overlays: false,
        registration_status: targetDescriptorRes.asset_metrics?.registration_status || 'UNVERIFIED_EXTERNAL_ASSET',
        anatomical_registration_verified: false,
        missing_evidence: provenance.REQUIRED_EXTERNAL_REGISTRATION_EVIDENCE,
        governance: getGovernanceEnvelope(),
      });
    }

    function planLOD(lodOptions = {}) {
      if (!hierarchy) {
        return Object.freeze({
          ok: false,
          abstention_code: 'MANIFEST_NOT_LOADED',
          reason: 'No manifestData was provided when creating the atlas registration context.',
          governance: getGovernanceEnvelope(),
        });
      }
      const effectiveOptions =
        lodOptions.meshStatsById || lodOptions.glbMeshStats || !glbMeshStats
          ? lodOptions
          : { ...lodOptions, glbMeshStats };
      return hierarchyLod.planGeometryLoad(hierarchy, effectiveOptions);
    }

    function measurePerformance(perfOptions = {}) {
      if (!hierarchy) {
        return Object.freeze({
          ok: false,
          abstention_code: 'MANIFEST_NOT_LOADED',
          reason: 'No manifestData was provided when creating the atlas registration context.',
          governance: getGovernanceEnvelope(),
        });
      }
      const effectiveOptions =
        perfOptions.meshStatsById || perfOptions.glbMeshStats || !glbMeshStats
          ? perfOptions
          : { ...perfOptions, glbMeshStats };
      return hierarchyLod.measureLODPerformance(hierarchy, effectiveOptions);
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      atlas_namespace: ATLAS_NAMESPACE,
      target_asset: targetAsset,
      asset_metrics: targetDescriptorRes.asset_metrics || null,
      source_provenance: targetDescriptorRes.source_provenance || null,
      hierarchy,
      glb_audit: glbAudit,
      glb_mesh_stats: glbMeshStats,
      validateOverlay,
      validateAssetOverlay,
      validateRegistrationBinding,
      transformPoints,
      selectStructures,
      inspectStructure,
      auditCoordinateSemantics,
      assessOverlayReadiness,
      planLOD,
      measurePerformance,
      formatOverlayAbstention,
      getGovernanceEnvelope,
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    ATLAS_NAMESPACE,
    getGovernanceEnvelope,
    formatOverlayAbstention,
    createAtlasRegistrationContext,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyRegistrationBridge = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
