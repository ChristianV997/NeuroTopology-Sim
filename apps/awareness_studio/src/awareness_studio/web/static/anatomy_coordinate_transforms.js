/* Strict coordinate-frame, unit, orientation, affine transform, and
 * registration-contract validation for the Unified 3D Atlas.
 * Isolated module: zero external dependencies.
 *
 * Fail-closed contract:
 *   - Never silently overlays MNI152NLin2009cAsym, MNI152NLin6Asym, fsaverage,
 *     fsaverage5, GLB_SCENE_LOCAL, or SUBJECT_NATIVE_T1W coordinates.
 *   - Never infers registration from matching structure labels or units.
 *   - Rejects missing, singular, non-finite, wrong-direction, wrong-unit,
 *     wrong-orientation, stale-digest, expired, or unsupported nonlinear warp
 *     contracts with explicit machine-readable abstention codes.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.coordinate_transforms.v2';

  const COORDINATE_FRAMES = Object.freeze([
    'MNI152NLin2009cAsym',
    'MNI152NLin6Asym',
    'fsaverage',
    'fsaverage5',
    'GLB_SCENE_LOCAL',
    'SUBJECT_NATIVE_T1W',
  ]);

  const SUPPORTED_UNITS = Object.freeze(['mm', 'm']);
  const SUPPORTED_ORIENTATIONS = Object.freeze(['RAS+', 'LPS+']);
  const SUPPORTED_DIRECTIONS = Object.freeze(['forward', 'inverse']);
  const SUPPORTED_TRANSFORM_MODELS = Object.freeze(['affine_4x4']);

  const UNIT_TO_MM = Object.freeze({ mm: 1, m: 1000 });
  const DET_EPSILON = 1e-12;
  const BOTTOM_ROW_EPSILON = 1e-9;
  const MAX_ANISOTROPY_RATIO = 2.0;

  const ABSTENTION_CODES = Object.freeze({
    INVALID_COORDINATE_SPEC: 'INVALID_COORDINATE_SPEC',
    UNSUPPORTED_FRAME: 'UNSUPPORTED_FRAME',
    UNSUPPORTED_UNITS: 'UNSUPPORTED_UNITS',
    UNSUPPORTED_ORIENTATION: 'UNSUPPORTED_ORIENTATION',
    INVALID_ATLAS_IDENTITY: 'INVALID_ATLAS_IDENTITY',
    ATLAS_IDENTITY_MISMATCH: 'ATLAS_IDENTITY_MISMATCH',
    MISSING_TRANSFORM_CROSS_FRAME: 'MISSING_TRANSFORM_CROSS_FRAME',
    UNIT_MISMATCH: 'UNIT_MISMATCH',
    ORIENTATION_MISMATCH: 'ORIENTATION_MISMATCH',
    INVALID_TRANSFORM_CONTRACT: 'INVALID_TRANSFORM_CONTRACT',
    DIRECTION_MISMATCH: 'DIRECTION_MISMATCH',
    TRANSFORM_FRAME_MISMATCH: 'TRANSFORM_FRAME_MISMATCH',
    TRANSFORM_UNIT_MISMATCH: 'TRANSFORM_UNIT_MISMATCH',
    TRANSFORM_ORIENTATION_MISMATCH: 'TRANSFORM_ORIENTATION_MISMATCH',
    TRANSFORM_ATLAS_MISMATCH: 'TRANSFORM_ATLAS_MISMATCH',
    INVALID_AFFINE_MATRIX: 'INVALID_AFFINE_MATRIX',
    SINGULAR_TRANSFORM: 'SINGULAR_TRANSFORM',
    INVALID_POINT_INPUT: 'INVALID_POINT_INPUT',
    UNSUPPORTED_NONLINEAR_WARP: 'UNSUPPORTED_NONLINEAR_WARP',
    STALE_ASSET_DIGEST: 'STALE_ASSET_DIGEST',
    INVALID_REGISTRATION_STATUS: 'INVALID_REGISTRATION_STATUS',
    EXPIRED_REGISTRATION_CONTRACT: 'EXPIRED_REGISTRATION_CONTRACT',
    MISSING_REGISTRATION_PROVENANCE: 'MISSING_REGISTRATION_PROVENANCE',
    LABEL_OR_UNIT_MATCH_NOT_REGISTRATION: 'LABEL_OR_UNIT_MATCH_NOT_REGISTRATION',
    IMPROPER_REFLECTION_CHIRALITY_FLIP: 'IMPROPER_REFLECTION_CHIRALITY_FLIP',
    PLAUSIBLE_SCALE_UNIT_MISMATCH: 'PLAUSIBLE_SCALE_UNIT_MISMATCH',
    ORIENTATION_AXIS_SWAP_MISMATCH: 'ORIENTATION_AXIS_SWAP_MISMATCH',
    ANISOTROPIC_SCALE_DISTORTION: 'ANISOTROPIC_SCALE_DISTORTION',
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

  function isNonEmptyString(value) {
    return typeof value === 'string' && value.trim().length > 0;
  }

  function isSha256Hex(value) {
    return typeof value === 'string' && /^[a-f0-9]{64}$/i.test(value.trim());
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

  function validateAtlasIdentityShape(identity, label) {
    if (!identity || typeof identity !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        `${label} is missing atlas_identity object.`
      );
    }
    if (!isNonEmptyString(identity.atlas_id)) {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        `${label}.atlas_identity.atlas_id must be a non-empty string.`
      );
    }
    if (!isNonEmptyString(identity.atlas_version)) {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        `${label}.atlas_identity.atlas_version must be a non-empty string.`
      );
    }
    if (
      identity.sha256 !== undefined &&
      identity.sha256 !== null &&
      !isSha256Hex(identity.sha256)
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        `${label}.atlas_identity.sha256 must be a 64-character hex digest when provided.`
      );
    }
    return Object.freeze({ ok: true });
  }

  function atlasIdentitiesMatch(a, b) {
    if (!a || !b) return false;
    if (a.atlas_id !== b.atlas_id) return false;
    if (a.atlas_version !== b.atlas_version) return false;
    if (a.sha256 && b.sha256 && a.sha256.toLowerCase() !== b.sha256.toLowerCase()) {
      return false;
    }
    if ((a.sha256 && !b.sha256) || (!a.sha256 && b.sha256)) {
      return false;
    }
    return true;
  }

  function checkTransformModelSupported(obj, label) {
    if (obj.is_nonlinear === true) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_NONLINEAR_WARP,
        `${label} declares is_nonlinear=true; nonlinear warps are unsupported by this client-side affine validator.`,
        { supported_models: SUPPORTED_TRANSFORM_MODELS.slice() }
      );
    }
    if (obj.nonlinear_field !== undefined && obj.nonlinear_field !== null) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_NONLINEAR_WARP,
        `${label} includes a nonlinear_field payload; nonlinear warps are unsupported.`,
        { supported_models: SUPPORTED_TRANSFORM_MODELS.slice() }
      );
    }
    if (obj.warp_type !== undefined && obj.warp_type !== null) {
      const wt = String(obj.warp_type).trim().toLowerCase();
      if (wt !== 'affine_4x4' && wt !== 'affine' && wt !== 'rigid') {
        return fail(
          ABSTENTION_CODES.UNSUPPORTED_NONLINEAR_WARP,
          `${label}.warp_type "${String(obj.warp_type)}" is unsupported; only explicit 4x4 affine transforms are accepted.`,
          { supported_models: SUPPORTED_TRANSFORM_MODELS.slice(), warp_type: String(obj.warp_type) }
        );
      }
    }
    if (obj.transform_model !== undefined && obj.transform_model !== null) {
      if (!SUPPORTED_TRANSFORM_MODELS.includes(obj.transform_model)) {
        return fail(
          ABSTENTION_CODES.UNSUPPORTED_NONLINEAR_WARP,
          `${label}.transform_model "${String(obj.transform_model)}" is unsupported; expected "affine_4x4".`,
          { supported_models: SUPPORTED_TRANSFORM_MODELS.slice(), transform_model: String(obj.transform_model) }
        );
      }
    }
    return Object.freeze({ ok: true });
  }

  function validateCoordinateSpec(spec, label = 'spec') {
    if (!spec || typeof spec !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_COORDINATE_SPEC,
        `${label} must be a non-null object.`
      );
    }
    if (!COORDINATE_FRAMES.includes(spec.coordinate_frame)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_FRAME,
        `${label}.coordinate_frame "${String(spec.coordinate_frame)}" is not supported.`,
        { supported_frames: COORDINATE_FRAMES.slice() }
      );
    }
    if (!SUPPORTED_UNITS.includes(spec.units)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_UNITS,
        `${label}.units "${String(spec.units)}" is not supported.`,
        { supported_units: SUPPORTED_UNITS.slice() }
      );
    }
    if (!SUPPORTED_ORIENTATIONS.includes(spec.orientation)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_ORIENTATION,
        `${label}.orientation "${String(spec.orientation)}" is not supported.`,
        { supported_orientations: SUPPORTED_ORIENTATIONS.slice() }
      );
    }
    const idCheck = validateAtlasIdentityShape(spec.atlas_identity, label);
    if (!idCheck.ok) return idCheck;

    return Object.freeze({
      ok: true,
      normalized: Object.freeze({
        coordinate_frame: spec.coordinate_frame,
        units: spec.units,
        orientation: spec.orientation,
        atlas_identity: Object.freeze({
          atlas_id: spec.atlas_identity.atlas_id.trim(),
          atlas_version: spec.atlas_identity.atlas_version.trim(),
          sha256: spec.atlas_identity.sha256
            ? spec.atlas_identity.sha256.trim().toLowerCase()
            : null,
        }),
      }),
      governance: getGovernanceEnvelope(),
    });
  }

  function flattenMatrix4x4(matrix) {
    if (!Array.isArray(matrix)) return null;
    if (matrix.length === 16) {
      return matrix.every((v) => typeof v === 'number' && Number.isFinite(v))
        ? matrix.slice()
        : null;
    }
    if (
      matrix.length === 4 &&
      matrix.every((row) => Array.isArray(row) && row.length === 4)
    ) {
      const flat = [];
      for (let r = 0; r < 4; r += 1) {
        for (let c = 0; c < 4; c += 1) {
          const v = matrix[r][c];
          if (typeof v !== 'number' || !Number.isFinite(v)) return null;
          flat.push(v);
        }
      }
      return flat;
    }
    return null;
  }

  function determinant3x3(m) {
    return (
      m[0] * (m[5] * m[10] - m[6] * m[9]) -
      m[1] * (m[4] * m[10] - m[6] * m[8]) +
      m[2] * (m[4] * m[9] - m[5] * m[8])
    );
  }

  function invertAffine4x4(matrix) {
    const m = flattenMatrix4x4(matrix);
    if (!m) {
      return fail(
        ABSTENTION_CODES.INVALID_AFFINE_MATRIX,
        'Matrix must be a finite 4x4 array or 16-element row-major array.'
      );
    }
    const bottomOk =
      Math.abs(m[12]) <= BOTTOM_ROW_EPSILON &&
      Math.abs(m[13]) <= BOTTOM_ROW_EPSILON &&
      Math.abs(m[14]) <= BOTTOM_ROW_EPSILON &&
      Math.abs(m[15] - 1) <= BOTTOM_ROW_EPSILON;
    if (!bottomOk) {
      return fail(
        ABSTENTION_CODES.INVALID_AFFINE_MATRIX,
        'Homogeneous affine bottom row must equal [0, 0, 0, 1].'
      );
    }
    const det = determinant3x3(m);
    if (!Number.isFinite(det) || Math.abs(det) <= DET_EPSILON) {
      return fail(
        ABSTENTION_CODES.SINGULAR_TRANSFORM,
        'Affine 3x3 linear submatrix is singular or near-singular.',
        { determinant: det, epsilon: DET_EPSILON }
      );
    }
    const invDet = 1 / det;
    const i00 = (m[5] * m[10] - m[6] * m[9]) * invDet;
    const i01 = (m[2] * m[9] - m[1] * m[10]) * invDet;
    const i02 = (m[1] * m[6] - m[2] * m[5]) * invDet;

    const i10 = (m[6] * m[8] - m[4] * m[10]) * invDet;
    const i11 = (m[0] * m[10] - m[2] * m[8]) * invDet;
    const i12 = (m[2] * m[4] - m[0] * m[6]) * invDet;

    const i20 = (m[4] * m[9] - m[5] * m[8]) * invDet;
    const i21 = (m[1] * m[8] - m[0] * m[9]) * invDet;
    const i22 = (m[0] * m[5] - m[1] * m[4]) * invDet;

    const tx = m[3];
    const ty = m[7];
    const tz = m[11];

    const itx = -(i00 * tx + i01 * ty + i02 * tz);
    const ity = -(i10 * tx + i11 * ty + i12 * tz);
    const itz = -(i20 * tx + i21 * ty + i22 * tz);

    const inv = Object.freeze([
      i00, i01, i02, itx,
      i10, i11, i12, ity,
      i20, i21, i22, itz,
      0, 0, 0, 1,
    ]);
    return Object.freeze({
      ok: true,
      determinant: det,
      inverse: inv,
      inverse_rows: Object.freeze([
        Object.freeze([i00, i01, i02, itx]),
        Object.freeze([i10, i11, i12, ity]),
        Object.freeze([i20, i21, i22, itz]),
        Object.freeze([0, 0, 0, 1]),
      ]),
    });
  }

  function applyAffinePoint(matrix, point) {
    const m = flattenMatrix4x4(matrix);
    if (!m) {
      throw new TypeError('applyAffinePoint requires a finite 4x4 row-major affine matrix.');
    }
    if (
      !Array.isArray(point) ||
      point.length !== 3 ||
      !point.every((v) => typeof v === 'number' && Number.isFinite(v))
    ) {
      throw new TypeError('applyAffinePoint requires a finite [x, y, z] point.');
    }
    const [x, y, z] = point;
    return [
      m[0] * x + m[1] * y + m[2] * z + m[3],
      m[4] * x + m[5] * y + m[6] * z + m[7],
      m[8] * x + m[9] * y + m[10] * z + m[11],
    ];
  }

  function validateTransformContract(transform) {
    if (!transform || typeof transform !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_TRANSFORM_CONTRACT,
        'Transform contract must be a non-null object.'
      );
    }
    const modelCheck = checkTransformModelSupported(transform, 'transform');
    if (!modelCheck.ok) return modelCheck;

    if (!isNonEmptyString(transform.transform_id)) {
      return fail(
        ABSTENTION_CODES.INVALID_TRANSFORM_CONTRACT,
        'transform_id must be a non-empty string.'
      );
    }
    if (!COORDINATE_FRAMES.includes(transform.source_frame)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_FRAME,
        `transform.source_frame "${String(transform.source_frame)}" is not supported.`
      );
    }
    if (!COORDINATE_FRAMES.includes(transform.target_frame)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_FRAME,
        `transform.target_frame "${String(transform.target_frame)}" is not supported.`
      );
    }
    if (!SUPPORTED_UNITS.includes(transform.source_units)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_UNITS,
        `transform.source_units "${String(transform.source_units)}" is not supported.`
      );
    }
    if (!SUPPORTED_UNITS.includes(transform.target_units)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_UNITS,
        `transform.target_units "${String(transform.target_units)}" is not supported.`
      );
    }
    if (!SUPPORTED_ORIENTATIONS.includes(transform.source_orientation)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_ORIENTATION,
        `transform.source_orientation "${String(transform.source_orientation)}" is not supported.`
      );
    }
    if (!SUPPORTED_ORIENTATIONS.includes(transform.target_orientation)) {
      return fail(
        ABSTENTION_CODES.UNSUPPORTED_ORIENTATION,
        `transform.target_orientation "${String(transform.target_orientation)}" is not supported.`
      );
    }
    if (!SUPPORTED_DIRECTIONS.includes(transform.direction)) {
      return fail(
        ABSTENTION_CODES.DIRECTION_MISMATCH,
        `transform.direction "${String(transform.direction)}" must be "forward" or "inverse".`
      );
    }
    const srcAtlasCheck = validateAtlasIdentityShape(
      transform.source_atlas_identity,
      'transform.source_atlas_identity'
    );
    if (!srcAtlasCheck.ok) return srcAtlasCheck;
    const dstAtlasCheck = validateAtlasIdentityShape(
      transform.target_atlas_identity,
      'transform.target_atlas_identity'
    );
    if (!dstAtlasCheck.ok) return dstAtlasCheck;

    const invRes = invertAffine4x4(transform.matrix);
    if (!invRes.ok) return invRes;

    const flat = flattenMatrix4x4(transform.matrix);
    const det = invRes.determinant;

    // 1. Chirality check: reject improper reflections between right-handed frames (RAS+ / LPS+).
    if (det < 0) {
      return fail(
        ABSTENTION_CODES.IMPROPER_REFLECTION_CHIRALITY_FLIP,
        `Transform determinant (${det}) is negative (improper reflection), which flips left/right chirality and is mathematically invertible but anatomically invalid between right-handed frames.`,
        {
          determinant: det,
          is_mathematically_invertible: true,
          is_chirality_preserving: false,
          anatomical_registration_verified: false,
        }
      );
    }

    // 2. Unit-scale consistency check: catch plausible-looking 1000x mm<->m mismatches.
    const expectedScaleRatio =
      UNIT_TO_MM[transform.source_units] / UNIT_TO_MM[transform.target_units];
    const observedLinearScale = Math.cbrt(Math.abs(det));
    if (
      observedLinearScale < expectedScaleRatio * 0.5 ||
      observedLinearScale > expectedScaleRatio * 2.0
    ) {
      return fail(
        ABSTENTION_CODES.PLAUSIBLE_SCALE_UNIT_MISMATCH,
        `Observed linear scale (${observedLinearScale.toExponential(4)}) is inconsistent with declared units ${transform.source_units} -> ${transform.target_units} (expected ratio ${expectedScaleRatio}).`,
        {
          expected_scale_ratio: expectedScaleRatio,
          observed_linear_scale: observedLinearScale,
          determinant: det,
          is_mathematically_invertible: true,
          is_chirality_preserving: true,
          anatomical_registration_verified: false,
        }
      );
    }

    // 2b. Anisotropic scale check: catch volume-preserving stretches like diag(10, 0.1, 1).
    const colNorms = [
      Math.hypot(flat[0], flat[4], flat[8]),
      Math.hypot(flat[1], flat[5], flat[9]),
      Math.hypot(flat[2], flat[6], flat[10]),
    ];
    const minColNorm = Math.min(colNorms[0], colNorms[1], colNorms[2]);
    const maxColNorm = Math.max(colNorms[0], colNorms[1], colNorms[2]);
    const anisotropyRatio = minColNorm > 0 ? maxColNorm / minColNorm : Infinity;
    if (!Number.isFinite(anisotropyRatio) || anisotropyRatio > MAX_ANISOTROPY_RATIO) {
      return fail(
        ABSTENTION_CODES.ANISOTROPIC_SCALE_DISTORTION,
        `Transform column-scale anisotropy ratio (${anisotropyRatio}) exceeds MAX_ANISOTROPY_RATIO (${MAX_ANISOTROPY_RATIO}); volume-preserving stretches can be invertible yet anatomically invalid.`,
        {
          column_norms: colNorms,
          anisotropy_ratio: anisotropyRatio,
          max_anisotropy_ratio: MAX_ANISOTROPY_RATIO,
          determinant: det,
          is_mathematically_invertible: true,
          is_chirality_preserving: true,
          anatomical_registration_verified: false,
        }
      );
    }

    // 3. Orientation axis-swap & sign dominance check:
    //    RAS+ -> RAS+ / LPS+ -> LPS+ expects positive diagonal dominance (+, +, +).
    //    RAS+ <-> LPS+ expects (-, -, +) diagonal dominance (180-deg Z rotation).
    const sameOrientation = transform.source_orientation === transform.target_orientation;
    const expectedDiagSigns = sameOrientation ? [1, 1, 1] : [-1, -1, 1];
    const diagIndices = [0, 5, 10];
    const rowOffsets = [0, 4, 8];
    for (let axis = 0; axis < 3; axis += 1) {
      const diagVal = flat[diagIndices[axis]];
      const rOff = rowOffsets[axis];
      const offDiagMax = Math.max(
        Math.abs(axis === 0 ? 0 : flat[rOff]),
        Math.abs(axis === 1 ? 0 : flat[rOff + 1]),
        Math.abs(axis === 2 ? 0 : flat[rOff + 2])
      );
      if (Math.abs(diagVal) <= offDiagMax || Math.sign(diagVal) !== expectedDiagSigns[axis]) {
        return fail(
          ABSTENTION_CODES.ORIENTATION_AXIS_SWAP_MISMATCH,
          `Linear submatrix axis ${axis} (diagonal=${diagVal}, maxOffDiag=${offDiagMax}) contradicts declared orientation mapping ${transform.source_orientation} -> ${transform.target_orientation}.`,
          {
            axis,
            diagonal_value: diagVal,
            max_off_diagonal: offDiagMax,
            expected_sign: expectedDiagSigns[axis],
            source_orientation: transform.source_orientation,
            target_orientation: transform.target_orientation,
            is_mathematically_invertible: true,
            is_chirality_preserving: true,
            anatomical_registration_verified: false,
          }
        );
      }
    }

    return Object.freeze({
      ok: true,
      transform_id: transform.transform_id.trim(),
      transform_model: 'affine_4x4',
      source_frame: transform.source_frame,
      target_frame: transform.target_frame,
      source_units: transform.source_units,
      target_units: transform.target_units,
      source_orientation: transform.source_orientation,
      target_orientation: transform.target_orientation,
      direction: transform.direction,
      source_atlas_identity: Object.freeze({
        atlas_id: transform.source_atlas_identity.atlas_id.trim(),
        atlas_version: transform.source_atlas_identity.atlas_version.trim(),
        sha256: transform.source_atlas_identity.sha256
          ? transform.source_atlas_identity.sha256.trim().toLowerCase()
          : null,
      }),
      target_atlas_identity: Object.freeze({
        atlas_id: transform.target_atlas_identity.atlas_id.trim(),
        atlas_version: transform.target_atlas_identity.atlas_version.trim(),
        sha256: transform.target_atlas_identity.sha256
          ? transform.target_atlas_identity.sha256.trim().toLowerCase()
          : null,
      }),
      matrix: Object.freeze(flat),
      inverse: invRes.inverse,
      determinant: det,
      observed_linear_scale: observedLinearScale,
      expected_scale_ratio: expectedScaleRatio,
      column_norms: Object.freeze(colNorms),
      anisotropy_ratio: anisotropyRatio,
      is_mathematically_invertible: true,
      is_chirality_preserving: true,
      anatomical_registration_verified: false,
      governance: getGovernanceEnvelope(),
    });
  }

  function resolveEffectiveMatrix(validatedTransform, source, target) {
    const matchesForward =
      validatedTransform.source_frame === source.coordinate_frame &&
      validatedTransform.target_frame === target.coordinate_frame;
    const matchesReverse =
      validatedTransform.source_frame === target.coordinate_frame &&
      validatedTransform.target_frame === source.coordinate_frame;

    if (validatedTransform.direction === 'forward') {
      if (!matchesForward) {
        return fail(
          ABSTENTION_CODES.TRANSFORM_FRAME_MISMATCH,
          `Forward transform maps ${validatedTransform.source_frame} -> ${validatedTransform.target_frame}, not ${source.coordinate_frame} -> ${target.coordinate_frame}.`
        );
      }
      if (
        validatedTransform.source_units !== source.units ||
        validatedTransform.target_units !== target.units
      ) {
        return fail(
          ABSTENTION_CODES.TRANSFORM_UNIT_MISMATCH,
          `Forward transform units (${validatedTransform.source_units} -> ${validatedTransform.target_units}) do not match (${source.units} -> ${target.units}).`
        );
      }
      if (
        validatedTransform.source_orientation !== source.orientation ||
        validatedTransform.target_orientation !== target.orientation
      ) {
        return fail(
          ABSTENTION_CODES.TRANSFORM_ORIENTATION_MISMATCH,
          `Forward transform orientations (${validatedTransform.source_orientation} -> ${validatedTransform.target_orientation}) do not match (${source.orientation} -> ${target.orientation}).`
        );
      }
      if (
        !atlasIdentitiesMatch(validatedTransform.source_atlas_identity, source.atlas_identity) ||
        !atlasIdentitiesMatch(validatedTransform.target_atlas_identity, target.atlas_identity)
      ) {
        return fail(
          ABSTENTION_CODES.TRANSFORM_ATLAS_MISMATCH,
          'Forward transform atlas identities do not match source/target atlas identities.'
        );
      }
      return Object.freeze({
        ok: true,
        applied_direction: 'forward',
        forward_matrix: validatedTransform.matrix,
        inverse_matrix: validatedTransform.inverse,
      });
    }

    if (!matchesReverse) {
      return fail(
        ABSTENTION_CODES.DIRECTION_MISMATCH,
        `Transform declared as "inverse" maps ${validatedTransform.source_frame} -> ${validatedTransform.target_frame} and cannot be applied in forward order without matching source/target endpoints (${source.coordinate_frame} -> ${target.coordinate_frame}).`
      );
    }
    if (
      validatedTransform.source_units !== target.units ||
      validatedTransform.target_units !== source.units
    ) {
      return fail(
        ABSTENTION_CODES.TRANSFORM_UNIT_MISMATCH,
        `Inverse transform units (${validatedTransform.source_units} -> ${validatedTransform.target_units}) do not invert (${source.units} -> ${target.units}).`
      );
    }
    if (
      validatedTransform.source_orientation !== target.orientation ||
      validatedTransform.target_orientation !== source.orientation
    ) {
      return fail(
        ABSTENTION_CODES.TRANSFORM_ORIENTATION_MISMATCH,
        `Inverse transform orientations (${validatedTransform.source_orientation} -> ${validatedTransform.target_orientation}) do not invert (${source.orientation} -> ${target.orientation}).`
      );
    }
    if (
      !atlasIdentitiesMatch(validatedTransform.source_atlas_identity, target.atlas_identity) ||
      !atlasIdentitiesMatch(validatedTransform.target_atlas_identity, source.atlas_identity)
    ) {
      return fail(
        ABSTENTION_CODES.TRANSFORM_ATLAS_MISMATCH,
        'Inverse transform atlas identities do not match inverted source/target atlas identities.'
      );
    }
    return Object.freeze({
      ok: true,
      applied_direction: 'inverse',
      forward_matrix: validatedTransform.inverse,
      inverse_matrix: validatedTransform.matrix,
    });
  }

  function validateSpatialOverlay(sourceSpec, targetSpec, transformContract) {
    const srcRes = validateCoordinateSpec(sourceSpec, 'sourceSpec');
    if (!srcRes.ok) return srcRes;
    const dstRes = validateCoordinateSpec(targetSpec, 'targetSpec');
    if (!dstRes.ok) return dstRes;

    const src = srcRes.normalized;
    const dst = dstRes.normalized;

    const sameFrame = src.coordinate_frame === dst.coordinate_frame;
    const sameUnits = src.units === dst.units;
    const sameOrientation = src.orientation === dst.orientation;
    const sameAtlas = atlasIdentitiesMatch(src.atlas_identity, dst.atlas_identity);

    if (transformContract === undefined || transformContract === null) {
      if (!sameFrame) {
        return fail(
          ABSTENTION_CODES.MISSING_TRANSFORM_CROSS_FRAME,
          `Refusing to silently overlay ${src.coordinate_frame} onto ${dst.coordinate_frame} without an explicit transform contract (matching labels or units do not imply registration).`,
          { source_frame: src.coordinate_frame, target_frame: dst.coordinate_frame }
        );
      }
      if (!sameUnits) {
        return fail(
          ABSTENTION_CODES.UNIT_MISMATCH,
          `Refusing to overlay ${src.units} onto ${dst.units} without an explicit unit transform contract.`,
          { source_units: src.units, target_units: dst.units }
        );
      }
      if (!sameOrientation) {
        return fail(
          ABSTENTION_CODES.ORIENTATION_MISMATCH,
          `Refusing to overlay ${src.orientation} onto ${dst.orientation} without an explicit orientation transform contract.`,
          { source_orientation: src.orientation, target_orientation: dst.orientation }
        );
      }
      if (!sameAtlas) {
        return fail(
          ABSTENTION_CODES.ATLAS_IDENTITY_MISMATCH,
          `Refusing to overlay atlas "${src.atlas_identity.atlas_id}@${src.atlas_identity.atlas_version}" onto "${dst.atlas_identity.atlas_id}@${dst.atlas_identity.atlas_version}" without an explicit registration contract.`
        );
      }
      const identity = Object.freeze([
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
        0, 0, 0, 1,
      ]);
      return Object.freeze({
        ok: true,
        schema_version: SCHEMA_VERSION,
        overlay_mode: 'IDENTITY_SAME_FRAME',
        transform_id: null,
        applied_direction: 'identity',
        source: src,
        target: dst,
        effective_matrix: identity,
        inverse_matrix: identity,
        determinant: 1,
        column_norms: Object.freeze([1, 1, 1]),
        anisotropy_ratio: 1,
        is_mathematically_invertible: true,
        is_chirality_preserving: true,
        anatomical_registration_verified: false,
        registration_inferred: false,
        governance: getGovernanceEnvelope(),
      });
    }

    const txRes = validateTransformContract(transformContract);
    if (!txRes.ok) return txRes;

    const effRes = resolveEffectiveMatrix(txRes, src, dst);
    if (!effRes.ok) return effRes;

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      overlay_mode: 'EXPLICIT_AFFINE_TRANSFORM',
      transform_id: txRes.transform_id,
      transform_model: txRes.transform_model,
      applied_direction: effRes.applied_direction,
      source: src,
      target: dst,
      effective_matrix: effRes.forward_matrix,
      inverse_matrix: effRes.inverse_matrix,
      determinant: txRes.determinant,
      column_norms: txRes.column_norms,
      anisotropy_ratio: txRes.anisotropy_ratio,
      is_mathematically_invertible: txRes.is_mathematically_invertible,
      is_chirality_preserving: txRes.is_chirality_preserving,
      anatomical_registration_verified: false,
      registration_inferred: false,
      governance: getGovernanceEnvelope(),
    });
  }

  function validateRegistrationContract(registrationContract, options = {}) {
    const {
      sourceAsset,
      targetAsset,
      transformContract,
      evaluationTimeIso,
      expectedSourceSha256,
      expectedTargetSha256,
    } = options;

    if (!registrationContract || typeof registrationContract !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_TRANSFORM_CONTRACT,
        'registrationContract must be a non-null object.'
      );
    }
    if (!isNonEmptyString(registrationContract.contract_id)) {
      return fail(
        ABSTENTION_CODES.INVALID_TRANSFORM_CONTRACT,
        'registrationContract.contract_id must be a non-empty string.'
      );
    }
    const modelCheck = checkTransformModelSupported(registrationContract, 'registrationContract');
    if (!modelCheck.ok) return modelCheck;

    if (
      !sourceAsset ||
      !targetAsset ||
      !isNonEmptyString(sourceAsset.asset_id) ||
      !isNonEmptyString(targetAsset.asset_id)
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_COORDINATE_SPEC,
        'validateRegistrationContract requires sourceAsset and targetAsset with asset_id.'
      );
    }
    if (
      registrationContract.source_asset_id !== sourceAsset.asset_id ||
      registrationContract.target_asset_id !== targetAsset.asset_id
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_TRANSFORM_CONTRACT,
        'registrationContract source_asset_id/target_asset_id do not match provided assets.',
        {
          contract_source_asset_id: registrationContract.source_asset_id || null,
          source_asset_id: sourceAsset.asset_id,
          contract_target_asset_id: registrationContract.target_asset_id || null,
          target_asset_id: targetAsset.asset_id,
        }
      );
    }

    // Enforce exact SHA-256 digest binding for source and target assets.
    const contractSrcSha = registrationContract.source_asset_sha256;
    const contractDstSha = registrationContract.target_asset_sha256;
    if (!isSha256Hex(contractSrcSha) || !isSha256Hex(contractDstSha)) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        'registrationContract must pin 64-character hex source_asset_sha256 and target_asset_sha256 digests.'
      );
    }
    const actualSrcSha = sourceAsset.atlas_identity && sourceAsset.atlas_identity.sha256;
    const actualDstSha = targetAsset.atlas_identity && targetAsset.atlas_identity.sha256;
    if (
      !isSha256Hex(actualSrcSha) ||
      actualSrcSha.trim().toLowerCase() !== contractSrcSha.trim().toLowerCase()
    ) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        'Source asset SHA-256 digest is missing or does not match registrationContract.source_asset_sha256.',
        {
          expected_sha256: contractSrcSha.trim().toLowerCase(),
          actual_sha256: typeof actualSrcSha === 'string' ? actualSrcSha.toLowerCase() : null,
        }
      );
    }
    if (
      !isSha256Hex(actualDstSha) ||
      actualDstSha.trim().toLowerCase() !== contractDstSha.trim().toLowerCase()
    ) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        'Target asset SHA-256 digest is missing or does not match registrationContract.target_asset_sha256.',
        {
          expected_sha256: contractDstSha.trim().toLowerCase(),
          actual_sha256: typeof actualDstSha === 'string' ? actualDstSha.toLowerCase() : null,
        }
      );
    }
    if (
      expectedSourceSha256 !== undefined &&
      expectedSourceSha256 !== null &&
      (!isSha256Hex(expectedSourceSha256) ||
        expectedSourceSha256.trim().toLowerCase() !== actualSrcSha.trim().toLowerCase())
    ) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        'Source asset SHA-256 does not match caller-supplied expectedSourceSha256.'
      );
    }
    if (
      expectedTargetSha256 !== undefined &&
      expectedTargetSha256 !== null &&
      (!isSha256Hex(expectedTargetSha256) ||
        expectedTargetSha256.trim().toLowerCase() !== actualDstSha.trim().toLowerCase())
    ) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        'Target asset SHA-256 does not match caller-supplied expectedTargetSha256.'
      );
    }

    // Require explicit provenance fields.
    const prov = registrationContract.provenance;
    if (
      !prov ||
      typeof prov !== 'object' ||
      !isNonEmptyString(prov.method) ||
      !isNonEmptyString(prov.software) ||
      !isNonEmptyString(prov.created_at) ||
      !isNonEmptyString(prov.verified_by)
    ) {
      return fail(
        ABSTENTION_CODES.MISSING_REGISTRATION_PROVENANCE,
        'registrationContract.provenance requires non-empty method, software, created_at, and verified_by.'
      );
    }
    const createdMs = Date.parse(prov.created_at);
    if (!Number.isFinite(createdMs)) {
      return fail(
        ABSTENTION_CODES.MISSING_REGISTRATION_PROVENANCE,
        'registrationContract.provenance.created_at must be a valid ISO timestamp.'
      );
    }

    // Require explicit validity status and check expiry.
    const validity = registrationContract.validity;
    if (!validity || typeof validity !== 'object' || validity.status !== 'VALID') {
      return fail(
        ABSTENTION_CODES.INVALID_REGISTRATION_STATUS,
        `registrationContract.validity.status must be "VALID" (got "${validity ? String(validity.status) : 'missing'}").`
      );
    }
    const evalIso = evaluationTimeIso || new Date().toISOString();
    const evalMs = Date.parse(evalIso);
    if (!Number.isFinite(evalMs)) {
      return fail(
        ABSTENTION_CODES.INVALID_REGISTRATION_STATUS,
        'evaluationTimeIso must be a valid ISO timestamp.'
      );
    }
    if (validity.expires_at !== undefined && validity.expires_at !== null) {
      const expMs = Date.parse(validity.expires_at);
      if (!Number.isFinite(expMs)) {
        return fail(
          ABSTENTION_CODES.INVALID_REGISTRATION_STATUS,
          'registrationContract.validity.expires_at must be a valid ISO timestamp when provided.'
        );
      }
      if (evalMs > expMs) {
        return fail(
          ABSTENTION_CODES.EXPIRED_REGISTRATION_CONTRACT,
          `registrationContract "${registrationContract.contract_id}" expired at ${validity.expires_at}.`,
          { expires_at: validity.expires_at, evaluated_at: evalIso }
        );
      }
    }

    if (!transformContract || typeof transformContract !== 'object') {
      return fail(
        ABSTENTION_CODES.MISSING_TRANSFORM_CROSS_FRAME,
        'registrationContract requires an explicit affine transformContract.'
      );
    }
    if (
      !isNonEmptyString(registrationContract.transform_id) ||
      registrationContract.transform_id !== transformContract.transform_id
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_TRANSFORM_CONTRACT,
        'registrationContract.transform_id must match transformContract.transform_id.'
      );
    }

    const overlay = validateSpatialOverlay(
      {
        coordinate_frame: sourceAsset.coordinate_frame,
        units: sourceAsset.units,
        orientation: sourceAsset.orientation,
        atlas_identity: sourceAsset.atlas_identity,
      },
      {
        coordinate_frame: targetAsset.coordinate_frame,
        units: targetAsset.units,
        orientation: targetAsset.orientation,
        atlas_identity: targetAsset.atlas_identity,
      },
      transformContract
    );
    if (!overlay.ok) return overlay;

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      contract_id: registrationContract.contract_id.trim(),
      source_asset_id: sourceAsset.asset_id.trim(),
      target_asset_id: targetAsset.asset_id.trim(),
      source_asset_sha256: contractSrcSha.trim().toLowerCase(),
      target_asset_sha256: contractDstSha.trim().toLowerCase(),
      transform_model: 'affine_4x4',
      transform_id: overlay.transform_id,
      applied_direction: overlay.applied_direction,
      provenance: Object.freeze({
        method: prov.method.trim(),
        software: prov.software.trim(),
        created_at: prov.created_at.trim(),
        verified_by: prov.verified_by.trim(),
      }),
      validity: Object.freeze({
        status: 'VALID',
        expires_at: validity.expires_at ? validity.expires_at.trim() : null,
        evaluated_at: evalIso,
      }),
      overlay,
      registration_inferred: false,
      governance: getGovernanceEnvelope(),
    });
  }

  function transformPointCloud(points, sourceSpec, targetSpec, transformContract) {
    if (!Array.isArray(points)) {
      return fail(
        ABSTENTION_CODES.INVALID_POINT_INPUT,
        'points must be an array of [x, y, z] numeric tuples.'
      );
    }
    for (let i = 0; i < points.length; i += 1) {
      const p = points[i];
      if (
        !Array.isArray(p) ||
        p.length !== 3 ||
        !p.every((v) => typeof v === 'number' && Number.isFinite(v))
      ) {
        return fail(
          ABSTENTION_CODES.INVALID_POINT_INPUT,
          `points[${i}] must be a finite [x, y, z] tuple.`
        );
      }
    }

    const overlay = validateSpatialOverlay(sourceSpec, targetSpec, transformContract);
    if (!overlay.ok) return overlay;

    const transformed = [];
    let roundtripMaxError = 0;
    for (let i = 0; i < points.length; i += 1) {
      const srcPt = points[i];
      const dstPt = applyAffinePoint(overlay.effective_matrix, srcPt);
      const backPt = applyAffinePoint(overlay.inverse_matrix, dstPt);
      const dx = backPt[0] - srcPt[0];
      const dy = backPt[1] - srcPt[1];
      const dz = backPt[2] - srcPt[2];
      const err = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (err > roundtripMaxError) roundtripMaxError = err;
      transformed.push(Object.freeze(dstPt));
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      overlay_mode: overlay.overlay_mode,
      transform_id: overlay.transform_id,
      applied_direction: overlay.applied_direction,
      source: overlay.source,
      target: overlay.target,
      point_count: transformed.length,
      points: Object.freeze(transformed),
      roundtrip_max_error: roundtripMaxError,
      governance: getGovernanceEnvelope(),
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    COORDINATE_FRAMES,
    SUPPORTED_UNITS,
    SUPPORTED_ORIENTATIONS,
    SUPPORTED_DIRECTIONS,
    SUPPORTED_TRANSFORM_MODELS,
    ABSTENTION_CODES,
    DET_EPSILON,
    MAX_ANISOTROPY_RATIO,
    getGovernanceEnvelope,
    validateCoordinateSpec,
    validateTransformContract,
    validateRegistrationContract,
    invertAffine4x4,
    applyAffinePoint,
    validateSpatialOverlay,
    transformPointCloud,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyTransforms = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
