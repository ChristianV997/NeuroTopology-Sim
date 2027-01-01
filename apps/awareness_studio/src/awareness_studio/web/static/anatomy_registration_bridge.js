/* Compact, zero-coupling integration facade connecting the isolated anatomy
 * provenance, coordinate-transform validation, and hierarchy/LOD modules so
 * Codex (#704/#705) can mount registration checks without editing shared files.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.registration_bridge.v1';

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

  function createAtlasRegistrationContext(options = {}) {
    const { provenance, transforms, hierarchyLod } = resolveDeps(options.deps);
    const manifestData = options.manifestData || null;

    let targetDescriptorRes;
    if (options.targetAsset) {
      targetDescriptorRes = provenance.validateAnatomyAssetDescriptor(options.targetAsset);
    } else {
      targetDescriptorRes = provenance.buildBrainGlbReferenceDescriptor(manifestData);
    }
    if (!targetDescriptorRes.ok) {
      return targetDescriptorRes;
    }

    const targetAsset = targetDescriptorRes.descriptor;
    const hierarchy = manifestData ? hierarchyLod.buildHierarchyIndex(manifestData) : null;
    if (hierarchy && !hierarchy.ok) {
      return hierarchy;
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

    function planLOD(lodOptions) {
      if (!hierarchy) {
        return Object.freeze({
          ok: false,
          abstention_code: 'MANIFEST_NOT_LOADED',
          reason: 'No manifestData was provided when creating the atlas registration context.',
          governance: getGovernanceEnvelope(),
        });
      }
      return hierarchyLod.planGeometryLoad(hierarchy, lodOptions);
    }

    function measurePerformance(perfOptions) {
      if (!hierarchy) {
        return Object.freeze({
          ok: false,
          abstention_code: 'MANIFEST_NOT_LOADED',
          reason: 'No manifestData was provided when creating the atlas registration context.',
          governance: getGovernanceEnvelope(),
        });
      }
      return hierarchyLod.measureLODPerformance(hierarchy, perfOptions);
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      target_asset: targetAsset,
      asset_metrics: targetDescriptorRes.asset_metrics || null,
      source_provenance: targetDescriptorRes.source_provenance || null,
      hierarchy,
      validateOverlay,
      validateAssetOverlay,
      transformPoints,
      selectStructures,
      planLOD,
      measurePerformance,
      getGovernanceEnvelope,
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    getGovernanceEnvelope,
    createAtlasRegistrationContext,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyRegistrationBridge = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
