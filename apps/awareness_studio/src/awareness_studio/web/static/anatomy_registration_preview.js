/* Isolated registration-preview adapter for explicitly supplied affine
 * transforms over reference-space points, parcel centroids, sensor projections,
 * and corresponding landmarks. Zero external dependencies; does not touch #740
 * shared shell files.
 *
 * Clearly distinguishes:
 *   - DISPLAY_STATES.REFERENCE_ONLY
 *   - DISPLAY_STATES.DECLARED_TRANSFORM (digest-pinned registration contract valid)
 *   - DISPLAY_STATES.UNVERIFIED_REGISTRATION (raw affine only or residual exceeded)
 *   - DISPLAY_STATES.ABSTAINED_UNREGISTERED (missing/invalid transform or contract)
 *
 * Every output separates `geometrically_verified` properties (invertibility,
 * chirality, unit scale, anisotropy, inverse error, residuals) from
 * `declared_only` status (`anatomical_registration_verified: false`).
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.registration_preview.v1';

  const DISPLAY_STATES = Object.freeze({
    REFERENCE_ONLY: 'REFERENCE_ONLY',
    DECLARED_TRANSFORM: 'DECLARED_TRANSFORM',
    UNVERIFIED_REGISTRATION: 'UNVERIFIED_REGISTRATION',
    ABSTAINED_UNREGISTERED: 'ABSTAINED_UNREGISTERED',
  });

  function loadSibling(globalName, relativePath) {
    if (typeof require === 'function') {
      try {
        return require(relativePath);
      } catch (_err) {
        // Fallback to browser global when loaded via script tag.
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
    if (!provenance || !transforms) {
      throw new Error(
        'NTSAnatomyRegistrationPreview requires anatomy_asset_provenance.js and anatomy_coordinate_transforms.js.'
      );
    }
    return { provenance, transforms };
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

  function isFinitePoint3(pt) {
    return (
      Array.isArray(pt) &&
      pt.length === 3 &&
      [0, 1, 2].every((i) => typeof pt[i] === 'number' && Number.isFinite(pt[i]))
    );
  }

  function abstained(code, reason, details, displayState = DISPLAY_STATES.ABSTAINED_UNREGISTERED) {
    return Object.freeze({
      ok: false,
      schema_version: SCHEMA_VERSION,
      display_state: displayState,
      allow_overlay: false,
      abstention_code: code,
      reason,
      details: details ? Object.freeze({ ...details }) : Object.freeze({}),
      declared_only: Object.freeze({
        anatomical_registration_verified: false,
        clinical_claim_allowed: false,
        registration_evidence_status: 'MISSING_OR_REJECTED',
      }),
      governance: getGovernanceEnvelope(),
    });
  }

  function describeReferenceDisplayState(manifestData, options = {}) {
    const { provenance } = resolveDeps(options.deps);
    const built = provenance.buildBrainGlbReferenceDescriptor(manifestData, {
      manifestSha256: options.manifestSha256,
      glbSha256: options.glbSha256,
    });
    if (!built.ok) {
      return abstained(built.abstention_code, built.reason, built.details);
    }
    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      display_state: DISPLAY_STATES.REFERENCE_ONLY,
      allow_overlay: false,
      reference_asset: built.descriptor,
      asset_metrics: built.asset_metrics,
      missing_external_evidence: provenance.REQUIRED_EXTERNAL_REGISTRATION_EVIDENCE,
      declared_only: Object.freeze({
        anatomical_registration_verified: false,
        clinical_claim_allowed: false,
        registration_evidence_status: 'REFERENCE_DISPLAY_ASSET_ONLY',
      }),
      governance: getGovernanceEnvelope(),
    });
  }

  function resolveValidatedOverlay(options) {
    const { transforms } = resolveDeps(options.deps);
    const {
      sourceSpec,
      targetSpec,
      transformContract,
      registrationContract,
      sourceAsset,
      targetAsset,
      evaluationTimeIso,
      expectedSourceSha256,
      expectedTargetSha256,
    } = options;

    if (registrationContract) {
      if (!sourceAsset || !targetAsset) {
        return abstained(
          'INVALID_REGISTRATION_CONTRACT',
          'registrationContract validation requires both sourceAsset and targetAsset.'
        );
      }
      const bound = transforms.validateRegistrationContract(registrationContract, {
        sourceAsset,
        targetAsset,
        transformContract,
        evaluationTimeIso,
        expectedSourceSha256,
        expectedTargetSha256,
      });
      if (!bound.ok) {
        return abstained(bound.abstention_code, bound.reason, bound.details);
      }
      return {
        ok: true,
        transforms,
        overlay: bound.overlay,
        displayState: DISPLAY_STATES.DECLARED_TRANSFORM,
        contractId: bound.contract_id,
      };
    }

    const effSource = sourceSpec || (sourceAsset && {
      coordinate_frame: sourceAsset.coordinate_frame,
      units: sourceAsset.units,
      orientation: sourceAsset.orientation,
      atlas_identity: sourceAsset.atlas_identity,
    });
    const effTarget = targetSpec || (targetAsset && {
      coordinate_frame: targetAsset.coordinate_frame,
      units: targetAsset.units,
      orientation: targetAsset.orientation,
      atlas_identity: targetAsset.atlas_identity,
    });

    const overlay = transforms.validateSpatialOverlay(effSource, effTarget, transformContract);
    if (!overlay.ok) {
      return abstained(overlay.abstention_code, overlay.reason, overlay.details);
    }
    return {
      ok: true,
      transforms,
      overlay,
      displayState: DISPLAY_STATES.UNVERIFIED_REGISTRATION,
      contractId: null,
    };
  }

  function computePointTransform(transforms, overlay, point) {
    const targetPt = transforms.applyAffinePoint(overlay.effective_matrix, point);
    const backPt = transforms.applyAffinePoint(overlay.inverse_matrix, targetPt);
    const invErr = Math.hypot(
      backPt[0] - point[0],
      backPt[1] - point[1],
      backPt[2] - point[2]
    );
    return { targetPt: Object.freeze(targetPt), invErr };
  }

  function buildGeometryBlock(overlay, maxInverseError, extra = {}) {
    return Object.freeze({
      is_mathematically_invertible: overlay.is_mathematically_invertible,
      is_chirality_preserving: overlay.is_chirality_preserving,
      unit_scale_consistent: true,
      anisotropy_ratio: overlay.anisotropy_ratio,
      max_inverse_error: maxInverseError,
      ...extra,
    });
  }

  function buildDeclaredBlock(displayState, contractId) {
    return Object.freeze({
      anatomical_registration_verified: false,
      clinical_claim_allowed: false,
      registration_contract_id: contractId,
      registration_evidence_status:
        displayState === DISPLAY_STATES.DECLARED_TRANSFORM
          ? 'DECLARED_AFFINE_CONTRACT_ONLY'
          : 'UNVERIFIED_DECLARED_AFFINE_ONLY',
    });
  }

  function previewReferencePoints(options = {}) {
    const { points } = options;
    if (!Array.isArray(points) || !Array.from(points).every(isFinitePoint3)) {
      return abstained(
        'INVALID_POINT_INPUT',
        'previewReferencePoints requires points to be an array of finite [x, y, z] tuples.'
      );
    }
    const resolved = resolveValidatedOverlay(options);
    if (!resolved.ok) return resolved;

    const { transforms, overlay, displayState, contractId } = resolved;
    const mapped = [];
    let maxInverseError = 0;
    for (let i = 0; i < points.length; i += 1) {
      const { targetPt, invErr } = computePointTransform(transforms, overlay, points[i]);
      if (invErr > maxInverseError) maxInverseError = invErr;
      mapped.push(
        Object.freeze({
          index: i,
          source_xyz: Object.freeze(points[i].slice()),
          target_xyz: targetPt,
          inverse_error: invErr,
        })
      );
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      preview_kind: 'reference_points',
      display_state: displayState,
      allow_overlay: false,
      source_frame: overlay.source.coordinate_frame,
      target_frame: overlay.target.coordinate_frame,
      target_units: overlay.target.units,
      target_orientation: overlay.target.orientation,
      count: mapped.length,
      items: Object.freeze(mapped),
      geometrically_verified: buildGeometryBlock(overlay, maxInverseError),
      declared_only: buildDeclaredBlock(displayState, contractId),
      governance: getGovernanceEnvelope(),
    });
  }

  function previewParcelCentroids(options = {}) {
    const { parcels } = options;
    if (!Array.isArray(parcels)) {
      return abstained('INVALID_PARCEL_INPUT', 'parcels must be an array.');
    }
    for (let i = 0; i < parcels.length; i += 1) {
      const p = parcels[i];
      if (!p || typeof p.id !== 'string' || !isFinitePoint3(p.xyz)) {
        return abstained(
          'INVALID_PARCEL_INPUT',
          `parcels[${i}] requires string id and finite xyz [x, y, z].`
        );
      }
    }
    const resolved = resolveValidatedOverlay(options);
    if (!resolved.ok) return resolved;

    const { transforms, overlay, displayState, contractId } = resolved;
    const mapped = [];
    let maxInverseError = 0;
    for (let i = 0; i < parcels.length; i += 1) {
      const p = parcels[i];
      const { targetPt, invErr } = computePointTransform(transforms, overlay, p.xyz);
      if (invErr > maxInverseError) maxInverseError = invErr;
      mapped.push(
        Object.freeze({
          id: p.id,
          label: typeof p.label === 'string' ? p.label : p.id,
          network: typeof p.network === 'string' ? p.network : null,
          source_xyz: Object.freeze(p.xyz.slice()),
          target_xyz: targetPt,
          inverse_error: invErr,
        })
      );
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      preview_kind: 'parcel_centroids',
      display_state: displayState,
      allow_overlay: false,
      source_frame: overlay.source.coordinate_frame,
      target_frame: overlay.target.coordinate_frame,
      target_units: overlay.target.units,
      target_orientation: overlay.target.orientation,
      count: mapped.length,
      items: Object.freeze(mapped),
      geometrically_verified: buildGeometryBlock(overlay, maxInverseError),
      declared_only: buildDeclaredBlock(displayState, contractId),
      governance: getGovernanceEnvelope(),
    });
  }

  function previewSensorProjections(options = {}) {
    const { sensors } = options;
    if (!Array.isArray(sensors)) {
      return abstained('INVALID_SENSOR_INPUT', 'sensors must be an array.');
    }
    for (let i = 0; i < sensors.length; i += 1) {
      const s = sensors[i];
      if (!s || typeof s.id !== 'string' || !isFinitePoint3(s.xyz)) {
        return abstained(
          'INVALID_SENSOR_INPUT',
          `sensors[${i}] requires string id and finite xyz [x, y, z].`
        );
      }
    }
    const resolved = resolveValidatedOverlay(options);
    if (!resolved.ok) return resolved;

    const { transforms, overlay, displayState, contractId } = resolved;
    const mapped = [];
    let maxInverseError = 0;
    for (let i = 0; i < sensors.length; i += 1) {
      const s = sensors[i];
      const { targetPt, invErr } = computePointTransform(transforms, overlay, s.xyz);
      if (invErr > maxInverseError) maxInverseError = invErr;
      mapped.push(
        Object.freeze({
          id: s.id,
          label: typeof s.label === 'string' ? s.label : s.id,
          band_value:
            typeof s.band_value === 'number' && Number.isFinite(s.band_value)
              ? s.band_value
              : null,
          source_xyz: Object.freeze(s.xyz.slice()),
          target_xyz: targetPt,
          inverse_error: invErr,
        })
      );
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      preview_kind: 'sensor_projections',
      display_state: displayState,
      allow_overlay: false,
      source_frame: overlay.source.coordinate_frame,
      target_frame: overlay.target.coordinate_frame,
      target_units: overlay.target.units,
      target_orientation: overlay.target.orientation,
      count: mapped.length,
      items: Object.freeze(mapped),
      geometrically_verified: buildGeometryBlock(overlay, maxInverseError),
      declared_only: buildDeclaredBlock(displayState, contractId),
      governance: getGovernanceEnvelope(),
    });
  }

  function evaluateLandmarkResiduals(options = {}) {
    const { landmarks, maxResidualTargetUnits } = options;
    if (maxResidualTargetUnits !== undefined &&
        (typeof maxResidualTargetUnits !== 'number' || !Number.isFinite(maxResidualTargetUnits) || maxResidualTargetUnits < 0)) {
      return abstained('INVALID_RESIDUAL_THRESHOLD', 'Residual threshold must be a finite nonnegative number when supplied.');
    }
    if (!Array.isArray(landmarks) || landmarks.length === 0) {
      return abstained(
        'INVALID_LANDMARK_INPUT',
        'evaluateLandmarkResiduals requires a non-empty landmarks array.'
      );
    }
    for (let i = 0; i < landmarks.length; i += 1) {
      const lm = landmarks[i];
      if (!lm || typeof lm.id !== 'string' || !isFinitePoint3(lm.source_xyz) || !isFinitePoint3(lm.target_xyz)) {
        return abstained(
          'INVALID_LANDMARK_INPUT',
          `landmarks[${i}] requires string id, finite source_xyz, and finite target_xyz.`
        );
      }
    }

    const resolved = resolveValidatedOverlay(options);
    if (!resolved.ok) return resolved;

    const { transforms, overlay, displayState, contractId } = resolved;
    const rows = [];
    let sumRes = 0;
    let sumSqRes = 0;
    let maxRes = 0;
    let maxInverseError = 0;

    for (let i = 0; i < landmarks.length; i += 1) {
      const lm = landmarks[i];
      const { targetPt, invErr } = computePointTransform(transforms, overlay, lm.source_xyz);
      if (invErr > maxInverseError) maxInverseError = invErr;
      const residual = Math.hypot(
        targetPt[0] - lm.target_xyz[0],
        targetPt[1] - lm.target_xyz[1],
        targetPt[2] - lm.target_xyz[2]
      );
      sumRes += residual;
      sumSqRes += residual * residual;
      if (residual > maxRes) maxRes = residual;
      rows.push(
        Object.freeze({
          id: lm.id,
          label: typeof lm.label === 'string' ? lm.label : lm.id,
          source_xyz: Object.freeze(lm.source_xyz.slice()),
          expected_target_xyz: Object.freeze(lm.target_xyz.slice()),
          predicted_target_xyz: targetPt,
          residual_target_units: residual,
          inverse_error: invErr,
        })
      );
    }

    const meanRes = sumRes / rows.length;
    const rmsRes = Math.sqrt(sumSqRes / rows.length);
    const hasThreshold =
      typeof maxResidualTargetUnits === 'number' &&
      Number.isFinite(maxResidualTargetUnits) &&
      maxResidualTargetUnits >= 0;
    const withinThreshold = hasThreshold ? maxRes <= maxResidualTargetUnits : null;

    if (withinThreshold === false) {
      return abstained(
        'LANDMARK_RESIDUAL_EXCEEDED',
        `Maximum landmark residual (${maxRes.toExponential(4)} ${overlay.target.units}) exceeds maxResidualTargetUnits (${maxResidualTargetUnits} ${overlay.target.units}).`,
        {
          landmark_count: rows.length,
          mean_residual: meanRes,
          rms_residual: rmsRes,
          max_residual: maxRes,
          threshold: maxResidualTargetUnits,
          target_units: overlay.target.units,
          max_inverse_error: maxInverseError,
        },
        DISPLAY_STATES.UNVERIFIED_REGISTRATION
      );
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      preview_kind: 'landmark_residuals',
      display_state: displayState,
      allow_overlay: false,
      source_frame: overlay.source.coordinate_frame,
      target_frame: overlay.target.coordinate_frame,
      target_units: overlay.target.units,
      target_orientation: overlay.target.orientation,
      landmark_count: rows.length,
      within_threshold: withinThreshold,
      threshold_target_units: hasThreshold ? maxResidualTargetUnits : null,
      items: Object.freeze(rows),
      geometrically_verified: buildGeometryBlock(overlay, maxInverseError, {
        landmark_mean_residual: meanRes,
        landmark_rms_residual: rmsRes,
        landmark_max_residual: maxRes,
      }),
      declared_only: buildDeclaredBlock(displayState, contractId),
      governance: getGovernanceEnvelope(),
    });
  }

  function buildSyntheticRegistrationFixtures() {
    const srcSha = '1'.repeat(64);
    const dstSha = '2'.repeat(64);
    const sourceAsset = Object.freeze({
      asset_id: 'syn-mni6-schaefer-preview',
      anatomy_class: 'REFERENCE_TEMPLATE',
      atlas_identity: Object.freeze({
        atlas_id: 'Schaefer2018_100Parcels_7Networks_SYNTHETIC',
        atlas_version: 'syn-v1',
        sha256: srcSha,
      }),
      coordinate_frame: 'MNI152NLin6Asym',
      units: 'mm',
      orientation: 'RAS+',
      license: 'CC-BY-4.0',
      attribution: 'Deterministic synthetic preview fixture (NOT empirical data).',
      hcp_derived_count: 0,
      synthetic_fixture: true,
      governance: getGovernanceEnvelope(),
    });

    const targetAsset = Object.freeze({
      asset_id: 'syn-glb-local-lps-preview',
      anatomy_class: 'REFERENCE_TEMPLATE',
      atlas_identity: Object.freeze({
        atlas_id: 'syn-glb-preview-space',
        atlas_version: 'syn-v1',
        sha256: dstSha,
      }),
      coordinate_frame: 'GLB_SCENE_LOCAL',
      units: 'm',
      orientation: 'LPS+',
      license: 'CC-BY-4.0',
      attribution: 'Deterministic synthetic target frame (NOT certified brain.glb registration).',
      hcp_derived_count: 0,
      synthetic_fixture: true,
      governance: getGovernanceEnvelope(),
    });

    // Proper right-handed 180-deg Z rotation + uniform mm->m scaling + translation (synthetic).
    const matrix = Object.freeze([
      -0.001, 0, 0, 0.005,
      0, -0.001, 0, 1.58,
      0, 0, 0.001, -0.015,
      0, 0, 0, 1,
    ]);

    const transformContract = Object.freeze({
      transform_id: 'tx-syn-preview-mni6-to-glb',
      transform_model: 'affine_4x4',
      source_frame: 'MNI152NLin6Asym',
      target_frame: 'GLB_SCENE_LOCAL',
      source_units: 'mm',
      target_units: 'm',
      source_orientation: 'RAS+',
      target_orientation: 'LPS+',
      direction: 'forward',
      source_atlas_identity: sourceAsset.atlas_identity,
      target_atlas_identity: targetAsset.atlas_identity,
      matrix,
    });

    const registrationContract = Object.freeze({
      contract_id: 'reg-syn-preview-001',
      source_asset_id: sourceAsset.asset_id,
      target_asset_id: targetAsset.asset_id,
      source_asset_sha256: srcSha,
      target_asset_sha256: dstSha,
      transform_id: transformContract.transform_id,
      transform_model: 'affine_4x4',
      provenance: Object.freeze({
        method: 'synthetic-known-affine',
        software: 'nts-synthetic-fixture',
        created_at: '2027-01-01T00:00:00Z',
        verified_by: 'synthetic-fixture-only',
      }),
      validity: Object.freeze({
        status: 'VALID',
        expires_at: '2028-01-01T00:00:00Z',
      }),
    });

    const mapPt = ([x, y, z]) => Object.freeze([
      -0.001 * x + 0.005,
      -0.001 * y + 1.58,
      0.001 * z - 0.015,
    ]);

    const landmarks = Object.freeze([
      Object.freeze({
        id: 'syn-ac',
        label: 'Synthetic AC origin',
        source_xyz: Object.freeze([0, 0, 0]),
        target_xyz: mapPt([0, 0, 0]),
      }),
      Object.freeze({
        id: 'syn-frontal-l',
        label: 'Synthetic left frontal pole',
        source_xyz: Object.freeze([-28, 56, 12]),
        target_xyz: mapPt([-28, 56, 12]),
      }),
      Object.freeze({
        id: 'syn-occipital-r',
        label: 'Synthetic right occipital pole',
        source_xyz: Object.freeze([24, -84, -4]),
        target_xyz: mapPt([24, -84, -4]),
      }),
      Object.freeze({
        id: 'syn-vertex',
        label: 'Synthetic superior vertex',
        source_xyz: Object.freeze([0, -18, 72]),
        target_xyz: mapPt([0, -18, 72]),
      }),
    ]);

    const parcels = Object.freeze([
      Object.freeze({ id: 'LH_Vis_1', label: 'Synthetic LH Visual 1', network: 'Vis', xyz: Object.freeze([-16, -78, 4]) }),
      Object.freeze({ id: 'RH_Default_1', label: 'Synthetic RH Default 1', network: 'Default', xyz: Object.freeze([8, 44, 18]) }),
    ]);

    const sensors = Object.freeze([
      Object.freeze({ id: 'Fz', label: 'Synthetic Fz', band_value: 0.42, xyz: Object.freeze([0, 62, 54]) }),
      Object.freeze({ id: 'Oz', label: 'Synthetic Oz', band_value: 0.68, xyz: Object.freeze([0, -96, 8]) }),
    ]);

    return Object.freeze({
      synthetic_fixture: true,
      sourceAsset,
      targetAsset,
      transformContract,
      registrationContract,
      landmarks,
      parcels,
      sensors,
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    DISPLAY_STATES,
    getGovernanceEnvelope,
    describeReferenceDisplayState,
    previewReferencePoints,
    previewParcelCentroids,
    previewSensorProjections,
    evaluateLandmarkResiduals,
    buildSyntheticRegistrationFixtures,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyRegistrationPreview = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
