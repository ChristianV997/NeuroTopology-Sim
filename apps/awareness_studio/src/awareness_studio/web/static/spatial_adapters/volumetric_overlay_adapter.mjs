import '../anatomy_coordinate_transforms.js';

/**
 * Volumetric & NiiVue Overlay Interoperability Adapter for NeuroTopology-Sim.
 *
 * Validates NIfTI / NiiVue 3D/4D headers (affine, voxel/world units, orientation
 * evidence, sform/qform agreement, 4D temporal bounds, and brain masks) and
 * gates volumetric overlays against target coordinate frames without false
 * spatial fusion or arbitrary rescaling to GLB or fsaverage surfaces.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */

export const GOVERNANCE_ENVELOPE = Object.freeze({
  standing: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  clinical_claim_allowed: false,
});

export const NIFTI_SPATIAL_UNITS = Object.freeze({
  0: 'unspecified',
  1: 'm',
  2: 'mm',
  3: 'um',
  m: 'm',
  meter: 'm',
  meters: 'm',
  mm: 'mm',
  millimeter: 'mm',
  millimeters: 'mm',
  um: 'um',
  micron: 'um',
  microns: 'um',
});

export const SPATIAL_UNIT_TO_MM = Object.freeze({
  m: 1000,
  mm: 1,
  um: 0.001,
});

export const NIFTI_TEMPORAL_UNITS = Object.freeze({
  0: 'unspecified',
  8: 's',
  16: 'ms',
  24: 'us',
  32: 'Hz',
  40: 'ppm',
  48: 'rads',
  s: 's',
  sec: 's',
  second: 's',
  seconds: 's',
  ms: 'ms',
  msec: 'ms',
  us: 'us',
  usec: 'us',
  hz: 'Hz',
  Hz: 'Hz',
});

export const TEMPORAL_UNIT_TO_S = Object.freeze({
  s: 1,
  ms: 0.001,
  us: 0.000001,
});

export const NIFTI_SPACE_CODES = Object.freeze({
  0: 'UNKNOWN',
  1: 'SCANNER_ANATOMICAL',
  2: 'ALIGNED_ANATOMICAL',
  3: 'TALAIRACH',
  4: 'MNI_152',
  5: 'TEMPLATE_OTHER',
});

const ALLOWED_ORIENTATIONS = new Set(['RAS+', 'LPS+']);
const nonEmptyText = (v) => typeof v === 'string' && v.trim().length > 0 && v === v.trim();
const isFiniteNumber = (v) => typeof v === 'number' && Number.isFinite(v);
const hasOwnIndex = (arr, i) => Object.prototype.hasOwnProperty.call(arr, i);

function abstain(code, reason, details = {}, nativeSpaceOption = null) {
  return {
    status: 'ABSTAIN',
    code,
    reason,
    details,
    nativeSpaceOption:
      nativeSpaceOption || {
        available: false,
        reason: 'Separate native volumetric viewer unavailable because base volume metadata failed validation.',
      },
    governance: GOVERNANCE_ENVELOPE,
  };
}

/**
 * Decode NIfTI-1 xyzt_units packed byte or explicit unit strings.
 * Bits 0..2 encode spatial units (1=m, 2=mm, 3=um); bits 3..5 encode temporal
 * units (8=s, 16=ms, 24=us, 32=Hz, ...).
 */
export function decodeNiftiXyztUnits({ xyztUnits, spatialUnit, temporalUnit } = {}) {
  let resolvedSpatial = null;
  let resolvedTemporal = null;

  if (Number.isInteger(xyztUnits) && xyztUnits >= 0 && xyztUnits <= 255) {
    const xyzCode = xyztUnits & 0x07;
    const tCode = xyztUnits & 0x38;
    resolvedSpatial = NIFTI_SPATIAL_UNITS[xyzCode] || 'unsupported';
    resolvedTemporal = NIFTI_TEMPORAL_UNITS[tCode] || 'unsupported';
  }

  if (spatialUnit !== undefined && spatialUnit !== null) {
    const mapped = NIFTI_SPATIAL_UNITS[spatialUnit];
    if (!mapped) {
      return {
        ok: false,
        code: 'UNSUPPORTED_SPATIAL_UNITS',
        reason: `Unsupported voxel spatial unit '${String(spatialUnit)}'.`,
      };
    }
    if (resolvedSpatial && resolvedSpatial !== 'unspecified' && resolvedSpatial !== mapped) {
      return {
        ok: false,
        code: 'CONFLICTING_SPATIAL_UNITS',
        reason: `xyzt_units spatial unit '${resolvedSpatial}' conflicts with declared spatialUnit '${mapped}'.`,
      };
    }
    resolvedSpatial = mapped;
  }

  if (temporalUnit !== undefined && temporalUnit !== null) {
    const mapped = NIFTI_TEMPORAL_UNITS[temporalUnit];
    if (!mapped) {
      return {
        ok: false,
        code: 'UNSUPPORTED_TEMPORAL_UNITS',
        reason: `Unsupported temporal unit '${String(temporalUnit)}'.`,
      };
    }
    if (resolvedTemporal && resolvedTemporal !== 'unspecified' && resolvedTemporal !== mapped) {
      return {
        ok: false,
        code: 'CONFLICTING_TEMPORAL_UNITS',
        reason: `xyzt_units temporal unit '${resolvedTemporal}' conflicts with declared temporalUnit '${mapped}'.`,
      };
    }
    resolvedTemporal = mapped;
  }

  if (!resolvedSpatial || !Object.hasOwn(SPATIAL_UNIT_TO_MM, resolvedSpatial)) {
    return {
      ok: false,
      code: 'MISSING_SPATIAL_UNITS',
      reason: 'NIfTI voxel/world spatial units (mm, m, or um) are required; unspecified xyzt_units=0 abstains.',
    };
  }

  return {
    ok: true,
    spatialUnit: resolvedSpatial,
    temporalUnit: resolvedTemporal || 'unspecified',
    spatialScaleToMm: SPATIAL_UNIT_TO_MM[resolvedSpatial],
  };
}

export function classifyNiftiSpaceCode(sformCode = 0, qformCode = 0) {
  const sName = NIFTI_SPACE_CODES[sformCode];
  const qName = NIFTI_SPACE_CODES[qformCode];
  if (sformCode != null && !sName) {
    return { ok: false, code: 'INVALID_SFORM_CODE', reason: `Unknown NIfTI sform_code ${String(sformCode)}.` };
  }
  if (qformCode != null && !qName) {
    return { ok: false, code: 'INVALID_QFORM_CODE', reason: `Unknown NIfTI qform_code ${String(qformCode)}.` };
  }
  const activeS = Number.isInteger(sformCode) ? sformCode : 0;
  const activeQ = Number.isInteger(qformCode) ? qformCode : 0;
  if (activeS === 0 && activeQ === 0) {
    return {
      ok: false,
      code: 'UNKNOWN_NIFTI_SPACE_CODE',
      reason: 'Both sform_code and qform_code are 0 (UNKNOWN); NIfTI-1 prohibits assuming spatial orientation or coordinates.',
    };
  }
  return {
    ok: true,
    sformCode: activeS,
    qformCode: activeQ,
    sformClass: NIFTI_SPACE_CODES[activeS],
    qformClass: NIFTI_SPACE_CODES[activeQ],
  };
}

function normalize4x4(matrix) {
  let rows = matrix;
  if (Array.isArray(matrix) && matrix.length === 16 && matrix.every(isFiniteNumber)) {
    rows = [
      matrix.slice(0, 4),
      matrix.slice(4, 8),
      matrix.slice(8, 12),
      matrix.slice(12, 16),
    ];
  }
  if (!Array.isArray(rows) || rows.length !== 4) return null;
  const out = [];
  for (let r = 0; r < 4; r += 1) {
    const row = rows[r];
    if (!Array.isArray(row) || row.length !== 4) return null;
    const copy = [];
    for (let c = 0; c < 4; c += 1) {
      if (!isFiniteNumber(row[c])) return null;
      copy.push(row[c]);
    }
    out.push(copy);
  }
  if (out[3][0] !== 0 || out[3][1] !== 0 || out[3][2] !== 0 || out[3][3] !== 1) return null;
  return out;
}

function invertHomogeneous4x4(m) {
  const a00 = m[0][0], a01 = m[0][1], a02 = m[0][2], tx = m[0][3];
  const a10 = m[1][0], a11 = m[1][1], a12 = m[1][2], ty = m[1][3];
  const a20 = m[2][0], a21 = m[2][1], a22 = m[2][2], tz = m[2][3];

  const c00 = a11 * a22 - a12 * a21;
  const c01 = -(a10 * a22 - a12 * a20);
  const c02 = a10 * a21 - a11 * a20;
  const c10 = -(a01 * a22 - a02 * a21);
  const c11 = a00 * a22 - a02 * a20;
  const c12 = -(a00 * a21 - a01 * a20);
  const c20 = a01 * a12 - a02 * a11;
  const c21 = -(a00 * a12 - a02 * a10);
  const c22 = a00 * a11 - a01 * a10;

  const det = a00 * c00 + a01 * c01 + a02 * c02;
  const maxEntry = Math.max(
    Math.abs(a00), Math.abs(a01), Math.abs(a02),
    Math.abs(a10), Math.abs(a11), Math.abs(a12),
    Math.abs(a20), Math.abs(a21), Math.abs(a22)
  );
  if (!Number.isFinite(det) || maxEntry === 0 || Math.abs(det) <= 1e-10 * Math.pow(maxEntry, 3)) {
    return null;
  }

  const inv = [
    [c00 / det, c10 / det, c20 / det, 0],
    [c01 / det, c11 / det, c21 / det, 0],
    [c02 / det, c12 / det, c22 / det, 0],
    [0, 0, 0, 1],
  ];
  for (let r = 0; r < 3; r += 1) {
    inv[r][3] = -(inv[r][0] * tx + inv[r][1] * ty + inv[r][2] * tz);
  }
  return inv;
}

function mul4x4(a, b) {
  const out = Array.from({ length: 4 }, () => [0, 0, 0, 0]);
  for (let r = 0; r < 4; r += 1) {
    for (let c = 0; c < 4; c += 1) {
      let s = 0;
      for (let k = 0; k < 4; k += 1) s += a[r][k] * b[k][c];
      out[r][c] = s;
    }
  }
  return out;
}

function apply4x4(m, v) {
  return [
    m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2] + m[0][3],
    m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2] + m[1][3],
    m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2] + m[2][3],
  ];
}

function maxMatrixAbsDiff(a, b) {
  let maxDiff = 0;
  for (let r = 0; r < 4; r += 1) {
    for (let c = 0; c < 4; c += 1) {
      maxDiff = Math.max(maxDiff, Math.abs(a[r][c] - b[r][c]));
    }
  }
  return maxDiff;
}

function deriveWorldAxisSignMatch(declaredOrientation, axisCodes) {
  if (!Array.isArray(axisCodes) || axisCodes.length !== 3) return { checked: false, ok: true };
  const normalized = axisCodes.map((s) => (typeof s === 'string' ? s.trim().toUpperCase() : ''));
  const hasRorL = ['R', 'L'].includes(normalized[0]);
  const hasAorP = ['A', 'P'].includes(normalized[1]);
  const hasSorI = ['S', 'I'].includes(normalized[2]);
  if (!hasRorL || !hasAorP || !hasSorI) {
    return { checked: true, ok: false, reason: `Malformed axis orientation codes [${normalized.join(', ')}].` };
  }
  if (declaredOrientation === 'RAS+') {
    const ok = normalized[0] === 'R' && normalized[1] === 'A' && normalized[2] === 'S';
    return {
      checked: true,
      ok,
      reason: ok ? null : `World axis codes [${normalized.join(', ')}] contradict declared orientation 'RAS+'.`,
    };
  }
  const ok = normalized[0] === 'L' && normalized[1] === 'P' && normalized[2] === 'S';
  return {
    checked: true,
    ok,
    reason: ok ? null : `World axis codes [${normalized.join(', ')}] contradict declared orientation 'LPS+'.`,
  };
}

/**
 * Analyze a 4x4 voxel-to-world affine matrix scaled to millimetres. Note that
 * NIfTI allows det < 0 for radiological voxel storage (e.g. LAS+ -> RAS+), so
 * nonzero invertibility and positive voxel norms are required without rejecting
 * valid left-handed storage order.
 */
export function analyzeAffine4x4Mm(rawAffine, spatialUnit = 'mm') {
  const scale = SPATIAL_UNIT_TO_MM[spatialUnit];
  if (!scale) {
    return { ok: false, code: 'UNSUPPORTED_SPATIAL_UNITS', reason: `Unsupported spatial unit '${String(spatialUnit)}'.` };
  }
  const norm = normalize4x4(rawAffine);
  if (!norm) {
    return {
      ok: false,
      code: 'INVALID_OR_MISSING_AFFINE',
      reason: 'A finite 4x4 homogeneous affine matrix (bottom row [0,0,0,1]) is required.',
    };
  }
  const affineMM = norm.map((row, r) => (r < 3 ? row.map((v) => v * scale) : row.slice()));
  if (!affineMM.every((row) => row.every(Number.isFinite))) {
    return { ok: false, code: 'AFFINE_OVERFLOW', reason: 'Scaled millimetre affine exceeded finite numeric bounds.' };
  }

  const voxelSizesMm = [0, 1, 2].map((col) =>
    Math.hypot(affineMM[0][col], affineMM[1][col], affineMM[2][col])
  );
  if (voxelSizesMm.some((sz) => !Number.isFinite(sz) || sz <= 1e-6)) {
    return {
      ok: false,
      code: 'DEGENERATE_VOXEL_SPACING',
      reason: 'Affine linear column norm is zero or degenerate; voxel spacing must be strictly positive.',
    };
  }

  const inverseAffineMM = invertHomogeneous4x4(affineMM);
  if (!inverseAffineMM) {
    return {
      ok: false,
      code: 'SINGULAR_AFFINE',
      reason: 'Voxel-to-world 4x4 affine is singular or numerically ill-conditioned.',
    };
  }

  const det =
    affineMM[0][0] * (affineMM[1][1] * affineMM[2][2] - affineMM[1][2] * affineMM[2][1]) -
    affineMM[0][1] * (affineMM[1][0] * affineMM[2][2] - affineMM[1][2] * affineMM[2][0]) +
    affineMM[0][2] * (affineMM[1][0] * affineMM[2][1] - affineMM[1][1] * affineMM[2][0]);

  return {
    ok: true,
    affineMM,
    inverseAffineMM,
    voxelSizesMm,
    determinantMm3: det,
    voxelStorageHandedness: det > 0 ? 'RIGHT_HANDED' : 'LEFT_HANDED',
  };
}

/**
 * Extract NIfTI/NiiVue transform matrix from explicit affine or sform/qform,
 * enforcing agreement between nonzero sform and qform unless preference is set.
 */
export function extractAffineFromNiftiHeader(source = {}, options = {}) {
  const { preferredTransform = null, affineDisagreementTolerance = 0.5 } = options;
  const hdr = source.hdr || source;
  const explicitSform =
    normalize4x4(source.sform) ||
    (Array.isArray(hdr.srow_x) && Array.isArray(hdr.srow_y) && Array.isArray(hdr.srow_z)
      ? normalize4x4([hdr.srow_x, hdr.srow_y, hdr.srow_z, [0, 0, 0, 1]])
      : null);
  const explicitQform = normalize4x4(source.qform);
  const genericAffine = normalize4x4(source.affine) || normalize4x4(hdr.affine) || normalize4x4(source.matRAS);

  const sformCode = source.sformCode ?? hdr.sform_code ?? (explicitSform && source.transformCode) ?? 0;
  const qformCode = source.qformCode ?? hdr.qform_code ?? (explicitQform && source.transformCode) ?? 0;
  const codeStatus = classifyNiftiSpaceCode(sformCode, qformCode);
  if (!codeStatus.ok) return codeStatus;

  if (explicitSform && explicitQform && codeStatus.sformCode > 0 && codeStatus.qformCode > 0) {
    const diff = maxMatrixAbsDiff(explicitSform, explicitQform);
    if (diff > affineDisagreementTolerance && !preferredTransform) {
      return {
        ok: false,
        code: 'SFORM_QFORM_CONFLICT',
        reason: `Active NIfTI sform and qform differ by ${diff.toFixed(4)} (> ${affineDisagreementTolerance}) with no preferredTransform declared.`,
      };
    }
  }

  let selectedMatrix = null;
  let selectedKind = null;
  let selectedCode = 0;
  if (preferredTransform === 'qform' && explicitQform && codeStatus.qformCode > 0) {
    selectedMatrix = explicitQform;
    selectedKind = 'qform';
    selectedCode = codeStatus.qformCode;
  } else if (preferredTransform === 'sform' && explicitSform && codeStatus.sformCode > 0) {
    selectedMatrix = explicitSform;
    selectedKind = 'sform';
    selectedCode = codeStatus.sformCode;
  } else if (explicitSform && codeStatus.sformCode > 0) {
    selectedMatrix = explicitSform;
    selectedKind = 'sform';
    selectedCode = codeStatus.sformCode;
  } else if (explicitQform && codeStatus.qformCode > 0) {
    selectedMatrix = explicitQform;
    selectedKind = 'qform';
    selectedCode = codeStatus.qformCode;
  } else if (genericAffine) {
    selectedMatrix = genericAffine;
    selectedKind = codeStatus.sformCode > 0 ? 'sform' : 'qform';
    selectedCode = codeStatus.sformCode > 0 ? codeStatus.sformCode : codeStatus.qformCode;
  }

  if (!selectedMatrix || selectedCode === 0) {
    return {
      ok: false,
      code: 'INVALID_OR_MISSING_AFFINE',
      reason: 'Volume must supply a nonzero sform/qform code with a valid 4x4 affine matrix.',
    };
  }

  return {
    ok: true,
    matrix: selectedMatrix,
    selectedKind,
    selectedCode,
    spaceClass: NIFTI_SPACE_CODES[selectedCode],
    codeStatus,
  };
}

export function validateVolumetricMask(mask, spatialDims) {
  if (!Array.isArray(spatialDims) || spatialDims.length < 3) {
    return { ok: false, code: 'INVALID_VOLUME_SHAPE', reason: 'Spatial voxel dimensions [nx, ny, nz] required.' };
  }
  const [nx, ny, nz] = spatialDims;
  const expectedVoxels = nx * ny * nz;

  if (Array.isArray(mask)) {
    if (mask.length !== expectedVoxels) {
      return {
        ok: false,
        code: 'MASK_SHAPE_MISMATCH',
        reason: `Volumetric mask length ${mask.length} does not match volume voxel count ${expectedVoxels}.`,
      };
    }
    let validCount = 0;
    for (let i = 0; i < mask.length; i += 1) {
      if (!hasOwnIndex(mask, i) || typeof mask[i] !== 'boolean') {
        return {
          ok: false,
          code: 'INVALID_VOLUME_MASK',
          reason: `Sparse or non-boolean volumetric mask entry at voxel ${i}; missing masks never become zero.`,
        };
      }
      if (mask[i]) validCount += 1;
    }
    if (validCount === 0) {
      return { ok: false, code: 'EMPTY_VOLUME_MASK', reason: 'Volumetric brain mask contains 0 active voxels.' };
    }
    return {
      ok: true,
      maskType: 'dense_boolean_array',
      shape: [nx, ny, nz],
      validVoxelCount: validCount,
      coverageFraction: validCount / expectedVoxels,
    };
  }

  if (mask && typeof mask === 'object') {
    const shape = mask.shape;
    if (
      !Array.isArray(shape) ||
      shape.length !== 3 ||
      shape[0] !== nx ||
      shape[1] !== ny ||
      shape[2] !== nz
    ) {
      return {
        ok: false,
        code: 'MASK_SHAPE_MISMATCH',
        reason: `Mask descriptor shape does not match volume [${nx}, ${ny}, ${nz}].`,
      };
    }
    if (!Number.isSafeInteger(mask.validVoxelCount) || mask.validVoxelCount <= 0 || mask.validVoxelCount > expectedVoxels) {
      return {
        ok: false,
        code: 'EMPTY_VOLUME_MASK',
        reason: 'Mask validVoxelCount must be a positive integer within volume voxel count.',
      };
    }
    return {
      ok: true,
      maskType: 'summary_descriptor',
      shape: [nx, ny, nz],
      validVoxelCount: mask.validVoxelCount,
      coverageFraction: mask.validVoxelCount / expectedVoxels,
      maskId: nonEmptyText(mask.maskId) ? mask.maskId : null,
    };
  }

  return {
    ok: false,
    code: 'MISSING_VOLUME_MASK',
    reason: 'Volumetric mask is required and cannot be silently omitted or zero-filled.',
  };
}

function inferDefaultCoordinateFrame(spaceClass, declaredFrame) {
  if (nonEmptyText(declaredFrame)) return declaredFrame;
  if (spaceClass === 'SCANNER_ANATOMICAL' || spaceClass === 'ALIGNED_ANATOMICAL') {
    return 'SUBJECT_NATIVE_T1W';
  }
  return null;
}

/**
 * Validate a single NIfTI/NiiVue 3D/4D volume descriptor, enforcing affine
 * invertibility, voxel/world units, orientation evidence, 4D temporal bounds,
 * and optional brain mask.
 */
export function validateVolumeDescriptor(input, options = {}) {
  try {
    if (!input || typeof input !== 'object') {
      return abstain('MISSING_VOLUME', 'Volume descriptor object is required.');
    }

    const { requireMask = false, affineDisagreementTolerance = 0.5 } = options;
    const hdr = input.hdr || {};
    const dims = Array.isArray(input.dims) ? input.dims : Array.isArray(input.shape) ? input.shape : hdr.dims;

    // Accept either [nx, ny, nz(, nt)] or NIfTI-1 8-element hdr.dims [ndim, nx, ny, nz, nt, ...].
    let spatialDims;
    let nt = 1;
    if (Array.isArray(dims) && dims.length >= 5 && hdr.dims === dims) {
      const ndim = dims[0];
      if (!Number.isSafeInteger(ndim) || ndim < 3 || ndim > 4) {
        return abstain('INVALID_VOLUME_SHAPE', 'NIfTI hdr.dims[0] must be 3 or 4.');
      }
      spatialDims = [dims[1], dims[2], dims[3]];
      nt = ndim >= 4 ? dims[4] : 1;
    } else if (Array.isArray(dims) && (dims.length === 3 || dims.length === 4)) {
      spatialDims = [dims[0], dims[1], dims[2]];
      nt = dims.length === 4 ? dims[3] : 1;
    } else {
      return abstain('INVALID_VOLUME_SHAPE', 'Volume requires 3D or 4D voxel dimensions.');
    }

    if (
      ![...spatialDims, nt].every((n) => Number.isSafeInteger(n) && n > 0 && n <= 8192)
    ) {
      return abstain('INVALID_VOLUME_SHAPE', 'Voxel dimensions must be positive integers <= 8192.');
    }

    const frameIndex = input.frameIndex ?? 0;
    if (!Number.isSafeInteger(frameIndex) || frameIndex < 0 || frameIndex >= nt) {
      return abstain(
        'INVALID_4D_FRAME_INDEX',
        `Requested frameIndex ${String(frameIndex)} is outside valid 4D frame bounds [0, ${nt - 1}].`,
        { frameIndex, frameCount: nt }
      );
    }

    const unitsCheck = decodeNiftiXyztUnits({
      xyztUnits: input.xyztUnits ?? hdr.xyzt_units,
      spatialUnit: input.spatialUnit,
      temporalUnit: input.temporalUnit,
    });
    if (!unitsCheck.ok) {
      return abstain(unitsCheck.code, unitsCheck.reason);
    }

    const pixdim = Array.isArray(input.pixdim) ? input.pixdim : Array.isArray(hdr.pixdim) ? hdr.pixdim : null;
    let trSeconds = input.trSeconds ?? null;
    if (nt > 1 || input.modality === 'bold') {
      if (!Object.hasOwn(TEMPORAL_UNIT_TO_S, unitsCheck.temporalUnit)) {
        return abstain(
          'MISSING_TEMPORAL_UNITS',
          '4D/BOLD NIfTI volume requires explicit temporal units (s, ms, or us).'
        );
      }
      const rawTr = isFiniteNumber(trSeconds)
        ? trSeconds / TEMPORAL_UNIT_TO_S[unitsCheck.temporalUnit]
        : pixdim && isFiniteNumber(pixdim[4])
          ? pixdim[4]
          : null;
      if (!isFiniteNumber(rawTr) || rawTr <= 0) {
        return abstain(
          'INVALID_TEMPORAL_REPETITION',
          '4D/BOLD NIfTI volume requires strictly positive pixdim[4] / TR.'
        );
      }
      trSeconds = isFiniteNumber(trSeconds)
        ? trSeconds
        : rawTr * TEMPORAL_UNIT_TO_S[unitsCheck.temporalUnit];
    }

    const orientation = input.orientation;
    if (!nonEmptyText(orientation) || !ALLOWED_ORIENTATIONS.has(orientation)) {
      return abstain(
        'MISSING_OR_INVALID_ORIENTATION',
        `Explicit anatomical orientation evidence ('RAS+' or 'LPS+') is required; received '${String(orientation)}'.`
      );
    }
    const orientationEvidence = input.orientationEvidence;
    const hasEvidence =
      (nonEmptyText(orientationEvidence) && orientationEvidence !== 'UNSPECIFIED') ||
      (orientationEvidence && typeof orientationEvidence === 'object' && nonEmptyText(orientationEvidence.source));
    if (!hasEvidence) {
      return abstain(
        'MISSING_ORIENTATION_EVIDENCE',
        'Volume orientation must cite explicit evidence (e.g. orientationEvidence.source or header verification method).'
      );
    }
    const axisCheck = deriveWorldAxisSignMatch(
      orientation,
      input.worldAxisCodes || orientationEvidence?.worldAxisCodes
    );
    if (!axisCheck.ok) {
      return abstain('ORIENTATION_EVIDENCE_CONFLICT', axisCheck.reason);
    }

    const affineExtract = extractAffineFromNiftiHeader(input, {
      preferredTransform: input.preferredTransform,
      affineDisagreementTolerance,
    });
    if (!affineExtract.ok) {
      return abstain(affineExtract.code, affineExtract.reason);
    }

    const affineAnalysis = analyzeAffine4x4Mm(affineExtract.matrix, unitsCheck.spatialUnit);
    if (!affineAnalysis.ok) {
      return abstain(affineAnalysis.code, affineAnalysis.reason);
    }

    if (pixdim && pixdim.length >= 4 && [1, 2, 3].every((k) => isFiniteNumber(pixdim[k]) && pixdim[k] > 0)) {
      for (let axis = 0; axis < 3; axis += 1) {
        const expectedMm = pixdim[axis + 1] * unitsCheck.spatialScaleToMm;
        const relDiff = Math.abs(affineAnalysis.voxelSizesMm[axis] - expectedMm) / expectedMm;
        if (relDiff > 0.05) {
          return abstain(
            'PIXDIM_AFFINE_SPACING_CONFLICT',
            `Affine column ${axis} norm (${affineAnalysis.voxelSizesMm[axis].toFixed(3)} mm) disagrees with pixdim[${axis + 1}] (${expectedMm.toFixed(3)} mm).`
          );
        }
      }
    }

    // Refuse Talairach silently posing as MNI or native space.
    if (affineExtract.spaceClass === 'TALAIRACH') {
      return abstain(
        'UNSUPPORTED_TALAIRACH_SPACE',
        'NIfTI space code 3 (TALAIRACH) is distinct from MNI152 and GLB_SCENE_LOCAL and cannot be fused implicitly.'
      );
    }
    if (
      affineExtract.spaceClass === 'MNI_152' &&
      nonEmptyText(input.coordinateFrame) &&
      !input.coordinateFrame.startsWith('MNI152')
    ) {
      return abstain(
        'SPACE_CODE_FRAME_CONFLICT',
        `NIfTI sform/qform code 4 (MNI_152) conflicts with declared coordinateFrame '${input.coordinateFrame}'.`
      );
    }
    if (
      (affineExtract.spaceClass === 'SCANNER_ANATOMICAL' || affineExtract.spaceClass === 'ALIGNED_ANATOMICAL') &&
      nonEmptyText(input.coordinateFrame) &&
      input.coordinateFrame.startsWith('MNI')
    ) {
      return abstain(
        'SPACE_CODE_FRAME_CONFLICT',
        `NIfTI native space code (${affineExtract.spaceClass}) contradicts template declaration '${input.coordinateFrame}'.`
      );
    }

    const coordinateFrame = inferDefaultCoordinateFrame(affineExtract.spaceClass, input.coordinateFrame);
    if (!coordinateFrame) {
      return abstain(
        'AMBIGUOUS_TEMPLATE_VARIANT',
        `NIfTI code ${affineExtract.selectedCode} (${affineExtract.spaceClass}) requires explicit coordinateFrame variant (e.g. 'MNI152NLin6Asym' vs 'MNI152NLin2009cAsym').`
      );
    }

    let maskSummary = null;
    if (requireMask || input.mask !== undefined) {
      const maskCheck = validateVolumetricMask(input.mask, spatialDims);
      if (!maskCheck.ok) {
        return abstain(maskCheck.code, maskCheck.reason);
      }
      maskSummary = maskCheck;
    }

    const corners = [];
    for (const x of [0, spatialDims[0] - 1]) {
      for (const y of [0, spatialDims[1] - 1]) {
        for (const z of [0, spatialDims[2] - 1]) {
          corners.push(apply4x4(affineAnalysis.affineMM, [x, y, z]));
        }
      }
    }
    if (corners.some((pt) => !pt.every(Number.isFinite))) {
      return abstain('WORLD_BOUNDS_OVERFLOW', 'World bounding-box corners overflowed finite precision.');
    }

    const minMm = [0, 1, 2].map((ax) => Math.min(...corners.map((c) => c[ax])));
    const maxMm = [0, 1, 2].map((ax) => Math.max(...corners.map((c) => c[ax])));

    const dataset = nonEmptyText(input.dataset) ? input.dataset : null;
    const subjectId = nonEmptyText(input.subjectId) ? input.subjectId : null;
    const nativeViewerRoute =
      dataset === 'ds000245' && subjectId
        ? `/volumetric?subject=${encodeURIComponent(subjectId)}`
        : '/volumetric';

    const volumeRecord = {
      id: nonEmptyText(input.id) ? input.id : subjectId || 'volume',
      dataset,
      subjectId,
      sessionId: nonEmptyText(input.sessionId) ? input.sessionId : null,
      condition: nonEmptyText(input.condition) ? input.condition : null,
      scope: input.scope || (subjectId ? 'participant' : 'reference'),
      spatialDims,
      frameCount: nt,
      activeFrameIndex: frameIndex,
      trSeconds,
      spatialUnit: 'mm',
      declaredSpatialUnit: unitsCheck.spatialUnit,
      temporalUnit: unitsCheck.temporalUnit,
      orientation,
      orientationEvidence,
      coordinateFrame,
      niftiTransformKind: affineExtract.selectedKind,
      niftiSpaceCode: affineExtract.selectedCode,
      niftiSpaceClass: affineExtract.spaceClass,
      affineMM: affineAnalysis.affineMM,
      inverseAffineMM: affineAnalysis.inverseAffineMM,
      voxelSizesMm: affineAnalysis.voxelSizesMm,
      voxelStorageHandedness: affineAnalysis.voxelStorageHandedness,
      worldBoundsMm: { min: minMm, max: maxMm, corners },
      maskSummary,
      niivueConfig: {
        frameIndex,
        niftiHdrUnitsValid: true,
        voxelSizesMm: affineAnalysis.voxelSizesMm,
        sformCode: affineExtract.codeStatus.sformCode,
        qformCode: affineExtract.codeStatus.qformCode,
      },
      provenance: {
        headerTransformDeclared: true,
        affineInvertibleVerified: true,
        unitsNormalizedToMm: true,
        orientationEvidenceProvided: true,
        anatomicalRegistrationVerified: false,
        headerAuthenticated: false,
      },
    };

    return {
      status: 'READY',
      volume: volumeRecord,
      nativeSpaceOption: {
        available: true,
        viewMode: 'NATIVE_VOLUME_VIEWER',
        viewerRoute: nativeViewerRoute,
        coordinateFrame,
        subjectId,
        note: 'View volume standalone in native voxel/world coordinates without cross-frame fusion.',
      },
      governance: GOVERNANCE_ENVELOPE,
    };
  } catch (_) {
    return abstain('INVALID_VOLUME_CONTRACT', 'Unexpected failure validating NIfTI/NiiVue volume descriptor.');
  }
}

function worldBoxesOverlap(a, b) {
  for (let axis = 0; axis < 3; axis += 1) {
    if (a.max[axis] < b.min[axis] || b.max[axis] < a.min[axis]) return false;
  }
  return true;
}

/**
 * Validate volumetric display or multi-layer volumetric overlay interoperability
 * against another volume, MNI atlas, fsaverage surface, or GLB_SCENE_LOCAL.
 */
export function prepareVolumetricOverlay(request = {}) {
  try {
    if (!request || typeof request !== 'object') {
      return abstain('INVALID_REQUEST', 'Volumetric overlay request must be an object.');
    }

    const {
      baseVolume,
      overlayVolume,
      targetFrame,
      targetAsset,
      sourceAsset,
      registrationContract,
      transformContract,
      evaluationTimeIso,
      requireBaseMask = false,
      requireOverlayMask = false,
      requireSubjectMatch = true,
      gridToleranceMm = 1e-3,
    } = request;

    const baseRes = validateVolumeDescriptor(baseVolume, { requireMask: requireBaseMask });
    if (baseRes.status !== 'READY') {
      return abstain(
        baseRes.code,
        `Base volume validation failed: ${baseRes.reason}`,
        { stage: 'baseVolume' },
        baseRes.nativeSpaceOption
      );
    }
    const base = baseRes.volume;
    const baseNativeOption = baseRes.nativeSpaceOption;

    // 1. Refuse volumetric projection onto cortical fsaverage templates.
    if (targetFrame === 'fsaverage' || targetFrame === 'fsaverage5') {
      return abstain(
        'VOLUME_TO_SURFACE_RESCALING_FORBIDDEN',
        `Volumetric NIfTI data in ${base.coordinateFrame} cannot be rescaled or fused directly onto surface template '${targetFrame}' without validated surface-projection vertices.`,
        { sourceFrame: base.coordinateFrame, targetFrame },
        baseNativeOption
      );
    }

    // 2. Unified-atlas GLB_SCENE_LOCAL volumetric bounding target requires verified affine contract.
    if (targetFrame === 'GLB_SCENE_LOCAL') {
      const tx = globalThis.NTSAnatomyTransforms;
      if (!tx) {
        return abstain(
          'TRANSFORM_VALIDATOR_UNAVAILABLE',
          'NTSAnatomyTransforms is required to validate cross-frame GLB registration.',
          {},
          baseNativeOption
        );
      }
      if (!sourceAsset || !targetAsset || !registrationContract || !transformContract || !nonEmptyText(evaluationTimeIso)) {
        return abstain(
          'VOLUME_TO_GLB_UNREGISTERED_RESCALING_FORBIDDEN',
          `Cannot fuse ${base.coordinateFrame} volume (${base.id}) into GLB_SCENE_LOCAL without explicit SHA-pinned registrationContract, transformContract, sourceAsset, targetAsset, and evaluationTimeIso. Never rescale NIfTI bounds arbitrarily to fit GLB.`,
          { sourceFrame: base.coordinateFrame, targetFrame: 'GLB_SCENE_LOCAL' },
          baseNativeOption
        );
      }
      if (targetAsset.coordinate_frame !== 'GLB_SCENE_LOCAL') {
        return abstain(
          'TARGET_NOT_SCENE_LOCAL',
          `Expected targetAsset.coordinate_frame='GLB_SCENE_LOCAL', got '${String(targetAsset.coordinate_frame)}'.`,
          {},
          baseNativeOption
        );
      }
      if (base.subjectId && sourceAsset.subject_id && base.subjectId !== sourceAsset.subject_id) {
        return abstain(
          'SUBJECT_IDENTITY_CONFLICT',
          `Base volume subject '${base.subjectId}' conflicts with sourceAsset.subject_id '${sourceAsset.subject_id}'.`,
          {},
          baseNativeOption
        );
      }
      if (sourceAsset.coordinate_frame !== base.coordinateFrame) {
        return abstain(
          'SOURCE_FRAME_CONFLICT',
          `Base volume frame '${base.coordinateFrame}' conflicts with sourceAsset frame '${sourceAsset.coordinate_frame}'.`,
          {},
          baseNativeOption
        );
      }

      const regCheck = tx.validateRegistrationContract(registrationContract, {
        sourceAsset,
        targetAsset,
        transformContract,
        evaluationTimeIso,
        expectedSourceSha256: sourceAsset.atlas_identity?.sha256,
        expectedTargetSha256: targetAsset.atlas_identity?.sha256,
      });
      if (!regCheck.ok) {
        return abstain(
          regCheck.code || 'INVALID_REGISTRATION_CONTRACT',
          `Volumetric GLB registration contract failed: ${regCheck.reason}. Offer separate native volumetric viewer instead.`,
          { upstreamCode: regCheck.code },
          baseNativeOption
        );
      }

      const worldCornersSrcUnit = base.worldBoundsMm.corners.map((p) =>
        sourceAsset.units === 'm' ? p.map((v) => v / 1000) : p
      );
      const xform = tx.transformPointCloud(worldCornersSrcUnit, sourceAsset, targetAsset, transformContract);
      if (!xform.ok) {
        return abstain(
          xform.code || 'TRANSFORM_FAILED',
          `Failed transforming volumetric world bounds into GLB_SCENE_LOCAL: ${xform.reason}`,
          {},
          baseNativeOption
        );
      }

      return {
        status: 'RENDERABLE',
        mode: 'REGISTERED_VOLUME_BOUNDS_IN_GLB',
        targetFrame: 'GLB_SCENE_LOCAL',
        baseVolume: base,
        targetBoundsInGlb: xform.points.map((p) => [...p]),
        targetUnits: targetAsset.units,
        targetOrientation: targetAsset.orientation,
        registration: {
          contractId: regCheck.contract_id,
          transformId: regCheck.transform_id,
          evaluatedAt: regCheck.validity.evaluated_at,
          provenance: regCheck.provenance,
        },
        anatomicalRegistrationVerified: false,
        nativeSpaceOption: baseNativeOption,
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    // 3. Base-only native / aligned NiiVue display (no secondary overlay).
    if (overlayVolume === undefined || overlayVolume === null) {
      if (targetFrame && targetFrame !== base.coordinateFrame) {
        return abstain(
          'COORDINATE_FRAME_MISMATCH',
          `Base volume is in '${base.coordinateFrame}' rather than requested targetFrame '${targetFrame}'; cannot fuse without an explicit transform.`,
          { baseFrame: base.coordinateFrame, targetFrame },
          baseNativeOption
        );
      }
      return {
        status: 'RENDERABLE',
        mode: 'NATIVE_VOLUME_SINGLE',
        targetFrame: base.coordinateFrame,
        baseVolume: base,
        overlayVolume: null,
        nativeSpaceOption: baseNativeOption,
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    // 4. Volume-on-Volume overlay validation (e.g. BOLD stats/mask overlay onto anatomical base).
    const overlayRes = validateVolumeDescriptor(overlayVolume, { requireMask: requireOverlayMask });
    if (overlayRes.status !== 'READY') {
      return abstain(
        `OVERLAY_${overlayRes.code}`,
        `Overlay volume validation failed: ${overlayRes.reason} Base volume remains available standalone.`,
        { stage: 'overlayVolume', baseSubjectId: base.subjectId },
        baseNativeOption
      );
    }
    const overlay = overlayRes.volume;

    // Wrong subject / session / dataset protection.
    const eitherParticipantScoped = base.scope === 'participant' || overlay.scope === 'participant';
    if (requireSubjectMatch && eitherParticipantScoped) {
      if (base.subjectId && overlay.subjectId && base.subjectId !== overlay.subjectId) {
        return abstain(
          'WRONG_SUBJECT_OVERLAY',
          `Refusing volumetric overlay of '${overlay.subjectId}' onto '${base.subjectId}'; subject identities do not match.`,
          { baseSubjectId: base.subjectId, overlaySubjectId: overlay.subjectId },
          baseNativeOption
        );
      }
      if (!overlay.subjectId && overlay.scope === 'participant') {
        return abstain(
          'MISSING_OVERLAY_SUBJECT_IDENTITY',
          'Participant-scoped overlay volume must declare subjectId matching base volume.',
          {},
          baseNativeOption
        );
      }
      if (base.sessionId && overlay.sessionId && base.sessionId !== overlay.sessionId) {
        return abstain(
          'SESSION_MISMATCH_OVERLAY',
          `Overlay session '${overlay.sessionId}' conflicts with base session '${base.sessionId}'.`,
          { baseSessionId: base.sessionId, overlaySessionId: overlay.sessionId },
          baseNativeOption
        );
      }
      if (
        base.scope === 'reference' &&
        overlay.scope === 'participant' &&
        !registrationContract &&
        (['SCANNER_ANATOMICAL', 'ALIGNED_ANATOMICAL'].includes(overlay.niftiSpaceClass) ||
          overlay.coordinateFrame !== base.coordinateFrame)
      ) {
        return abstain(
          'UNREGISTERED_PARTICIPANT_ON_REFERENCE_VOLUME',
          `Cannot overlay participant-native volume (${overlay.subjectId}, ${overlay.niftiSpaceClass}) onto reference template (${base.coordinateFrame}) without a verified registrationContract.`,
          { baseFrame: base.coordinateFrame, overlayFrame: overlay.coordinateFrame },
          overlayRes.nativeSpaceOption
        );
      }
    }

    // Same coordinate frame + same world orientation required unless cross-frame contract is verified.
    let overlayAffineInBaseWorldMm = overlay.affineMM;
    let crossFrameRegistration = null;
    if (overlay.coordinateFrame !== base.coordinateFrame || overlay.orientation !== base.orientation) {
      if (overlay.coordinateFrame !== base.coordinateFrame && !registrationContract) {
        return abstain(
          'MISMATCHED_COORDINATE_FRAMES',
          `Cannot fuse overlay in '${overlay.coordinateFrame}' onto base in '${base.coordinateFrame}' without an explicit cross-frame registration contract.`,
          { baseFrame: base.coordinateFrame, overlayFrame: overlay.coordinateFrame },
          baseNativeOption
        );
      }
      if (overlay.coordinateFrame === base.coordinateFrame && overlay.orientation !== base.orientation) {
        return abstain(
          'ORIENTATION_MISMATCH',
          `Overlay world orientation '${overlay.orientation}' conflicts with base '${base.orientation}'.`,
          { baseOrientation: base.orientation, overlayOrientation: overlay.orientation },
          baseNativeOption
        );
      }

      const tx = globalThis.NTSAnatomyTransforms;
      if (!tx || !sourceAsset || !targetAsset || !transformContract || !nonEmptyText(evaluationTimeIso)) {
        return abstain(
          'MISSING_CROSS_FRAME_REGISTRATION',
          'Cross-frame volume overlay requires NTSAnatomyTransforms, sourceAsset, targetAsset, registrationContract, transformContract, and evaluationTimeIso.',
          {},
          baseNativeOption
        );
      }
      if (sourceAsset.coordinate_frame !== overlay.coordinateFrame || targetAsset.coordinate_frame !== base.coordinateFrame) {
        return abstain(
          'REGISTRATION_FRAME_CONFLICT',
          'Cross-frame registration assets do not match overlay and base volume coordinate frames.',
          {},
          baseNativeOption
        );
      }
      const regCheck = tx.validateRegistrationContract(registrationContract, {
        sourceAsset,
        targetAsset,
        transformContract,
        evaluationTimeIso,
        expectedSourceSha256: sourceAsset.atlas_identity?.sha256,
        expectedTargetSha256: targetAsset.atlas_identity?.sha256,
      });
      if (!regCheck.ok) {
        return abstain(
          regCheck.code || 'INVALID_REGISTRATION_CONTRACT',
          `Cross-frame volume registration failed: ${regCheck.reason}`,
          {},
          baseNativeOption
        );
      }
      const unitScaleSrcToMm = SPATIAL_UNIT_TO_MM[sourceAsset.units];
      const unitScaleDstToMm = SPATIAL_UNIT_TO_MM[targetAsset.units];
      const tNorm = normalize4x4(transformContract.matrix);
      if (!tNorm || !unitScaleSrcToMm || !unitScaleDstToMm) {
        return abstain('INVALID_CROSS_FRAME_TRANSFORM', 'Cross-frame transform matrix or units invalid.', {}, baseNativeOption);
      }
      // Convert base-target matrix M_{world_src->world_dst} to mm-in-mm space.
      const regMm = [
        [
          (tNorm[0][0] * unitScaleDstToMm) / unitScaleSrcToMm,
          (tNorm[0][1] * unitScaleDstToMm) / unitScaleSrcToMm,
          (tNorm[0][2] * unitScaleDstToMm) / unitScaleSrcToMm,
          tNorm[0][3] * unitScaleDstToMm,
        ],
        [
          (tNorm[1][0] * unitScaleDstToMm) / unitScaleSrcToMm,
          (tNorm[1][1] * unitScaleDstToMm) / unitScaleSrcToMm,
          (tNorm[1][2] * unitScaleDstToMm) / unitScaleSrcToMm,
          tNorm[1][3] * unitScaleDstToMm,
        ],
        [
          (tNorm[2][0] * unitScaleDstToMm) / unitScaleSrcToMm,
          (tNorm[2][1] * unitScaleDstToMm) / unitScaleSrcToMm,
          (tNorm[2][2] * unitScaleDstToMm) / unitScaleSrcToMm,
          tNorm[2][3] * unitScaleDstToMm,
        ],
        [0, 0, 0, 1],
      ];
      overlayAffineInBaseWorldMm = mul4x4(regMm, overlay.affineMM);
      crossFrameRegistration = {
        contractId: regCheck.contract_id,
        transformId: regCheck.transform_id,
        evaluatedAt: regCheck.validity.evaluated_at,
        provenance: regCheck.provenance,
      };
    }

    // Recompute overlay world box in base world space to verify physical overlap.
    const overlayCornersInBaseWorld = [];
    for (const x of [0, overlay.spatialDims[0] - 1]) {
      for (const y of [0, overlay.spatialDims[1] - 1]) {
        for (const z of [0, overlay.spatialDims[2] - 1]) {
          overlayCornersInBaseWorld.push(apply4x4(overlayAffineInBaseWorldMm, [x, y, z]));
        }
      }
    }
    const overlayWorldBox = {
      min: [0, 1, 2].map((ax) => Math.min(...overlayCornersInBaseWorld.map((c) => c[ax]))),
      max: [0, 1, 2].map((ax) => Math.max(...overlayCornersInBaseWorld.map((c) => c[ax]))),
    };
    if (!worldBoxesOverlap(base.worldBoundsMm, overlayWorldBox)) {
      return abstain(
        'NO_SPATIAL_OVERLAP',
        'Base and overlay volumes have disjoint physical world bounding boxes; check affine origins or registration.',
        { baseWorldBoundsMm: base.worldBoundsMm, overlayWorldBox },
        baseNativeOption
      );
    }

    const overlayVoxelToBaseVoxel = mul4x4(base.inverseAffineMM, overlayAffineInBaseWorldMm);
    const sameDims = [0, 1, 2].every((i) => base.spatialDims[i] === overlay.spatialDims[i]);
    const sameAffine = maxMatrixAbsDiff(base.affineMM, overlayAffineInBaseWorldMm) <= gridToleranceMm;
    const sameVoxelGrid = sameDims && sameAffine;

    return {
      status: 'RENDERABLE',
      mode: sameVoxelGrid
        ? 'VOXEL_ALIGNED_OVERLAY'
        : crossFrameRegistration
          ? 'CROSS_FRAME_REGISTERED_VOLUME_OVERLAY'
          : 'WORLD_AFFINE_VOLUME_OVERLAY',
      targetFrame: base.coordinateFrame,
      baseVolume: base,
      overlayVolume: overlay,
      sameVoxelGrid,
      overlayVoxelToBaseVoxel,
      overlayWorldBoundsInBaseMm: overlayWorldBox,
      registration: crossFrameRegistration,
      anatomicalRegistrationVerified: false,
      nativeSpaceOption: baseNativeOption,
      governance: GOVERNANCE_ENVELOPE,
    };
  } catch (_) {
    return abstain('INVALID_VOLUMETRIC_OVERLAY_CONTRACT', 'Unexpected failure validating volumetric overlay interoperability.');
  }
}
