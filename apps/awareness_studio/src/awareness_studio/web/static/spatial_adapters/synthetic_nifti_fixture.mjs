/**
 * Pure-JS NIfTI-1 Binary Fixture Builder & Header Extractor (Synthetic Only).
 *
 * Generates genuine 348-byte little-endian NIfTI-1 (`magic = "n+1\\0"`) binary
 * buffers with Float32 voxel payloads in NIfTI i-fastest order for offline tests
 * of affine, sform/qform quaternions, qfac handedness, xyzt_units, masks, and
 * 4D frame bounds without ever accessing real participant recordings.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */

export const NIFTI1_HEADER_BYTES = 348;
export const NIFTI1_VOXEL_OFFSET = 352;
export const NIFTI1_DATATYPE_FLOAT32 = 16;

const XY_UNIT_CODES = Object.freeze({ m: 1, mm: 2, um: 3 });
const XY_CODE_TO_UNIT = Object.freeze({ 0: 'unspecified', 1: 'm', 2: 'mm', 3: 'um' });
const T_UNIT_CODES = Object.freeze({ unspecified: 0, s: 8, ms: 16, us: 24 });
const T_CODE_TO_UNIT = Object.freeze({ 0: 'unspecified', 8: 's', 16: 'ms', 24: 'us' });

const isFiniteNumber = (v) => typeof v === 'number' && Number.isFinite(v);

/**
 * Convert an orthogonal/scaled 4x4 affine matrix into NIfTI-1 quaternion
 * parameters following the standard `nifti_mat44_to_quatern` convention,
 * separating positive voxel spacings (`dx, dy, dz`) and `qfac` (+/-1).
 */
export function affineToNiftiQuatern(affine) {
  if (!Array.isArray(affine) || affine.length !== 4) {
    throw new TypeError('affineToNiftiQuatern expects a 4x4 matrix');
  }
  const r = [
    [affine[0][0], affine[0][1], affine[0][2]],
    [affine[1][0], affine[1][1], affine[1][2]],
    [affine[2][0], affine[2][1], affine[2][2]],
  ];
  const dx = Math.hypot(r[0][0], r[1][0], r[2][0]);
  const dy = Math.hypot(r[0][1], r[1][1], r[2][1]);
  let dz = Math.hypot(r[0][2], r[1][2], r[2][2]);
  if (![dx, dy, dz].every((s) => Number.isFinite(s) && s > 0)) {
    throw new RangeError('Affine columns must have positive finite norms');
  }

  const p = [
    [r[0][0] / dx, r[0][1] / dy, r[0][2] / dz],
    [r[1][0] / dx, r[1][1] / dy, r[1][2] / dz],
    [r[2][0] / dx, r[2][1] / dy, r[2][2] / dz],
  ];
  const detP =
    p[0][0] * (p[1][1] * p[2][2] - p[1][2] * p[2][1]) -
    p[0][1] * (p[1][0] * p[2][2] - p[1][2] * p[2][0]) +
    p[0][2] * (p[1][0] * p[2][1] - p[1][1] * p[2][0]);

  let qfac = 1;
  if (detP < 0) {
    qfac = -1;
    p[0][2] = -p[0][2];
    p[1][2] = -p[1][2];
    p[2][2] = -p[2][2];
  }

  const trace = p[0][0] + p[1][1] + p[2][2] + 1;
  let a, b, c, d;
  if (trace > 0.5) {
    a = 0.5 * Math.sqrt(trace);
    b = 0.25 * (p[2][1] - p[1][2]) / a;
    c = 0.25 * (p[0][2] - p[2][0]) / a;
    d = 0.25 * (p[1][0] - p[0][1]) / a;
  } else {
    let xd = 1 + p[0][0] - (p[1][1] + p[2][2]);
    let yd = 1 + p[1][1] - (p[0][0] + p[2][2]);
    let zd = 1 + p[2][2] - (p[0][0] + p[1][1]);
    if (xd > 1) {
      b = 0.5 * Math.sqrt(xd);
      c = 0.25 * (p[0][1] + p[1][0]) / b;
      d = 0.25 * (p[0][2] + p[2][0]) / b;
      a = 0.25 * (p[2][1] - p[1][2]) / b;
    } else if (yd > 1) {
      c = 0.5 * Math.sqrt(yd);
      b = 0.25 * (p[0][1] + p[1][0]) / c;
      d = 0.25 * (p[1][2] + p[2][1]) / c;
      a = 0.25 * (p[0][2] - p[2][0]) / c;
    } else {
      zd = Math.max(zd, 1e-12);
      d = 0.5 * Math.sqrt(zd);
      b = 0.25 * (p[0][2] + p[2][0]) / d;
      c = 0.25 * (p[1][2] + p[2][1]) / d;
      a = 0.25 * (p[1][0] - p[0][1]) / d;
    }
    if (a < 0) {
      b = -b;
      c = -c;
      d = -d;
    }
  }

  return {
    quatern: [b, c, d],
    qoffset: [affine[0][3], affine[1][3], affine[2][3]],
    pixdim: [qfac, dx, dy, dz],
  };
}

/**
 * Reconstruct 4x4 homogeneous qform matrix from NIfTI-1 quaternion, qoffset,
 * and `pixdim[0..3]`.
 */
export function niftiQuaternToAffine4x4(quatern, qoffset, pixdim) {
  const [qb, qc, qd] = quatern;
  const qa = Math.sqrt(Math.max(0, 1 - (qb * qb + qc * qc + qd * qd)));
  const qfac = pixdim[0] < 0 ? -1 : 1;
  const [dx, dy, dz] = [Math.abs(pixdim[1]), Math.abs(pixdim[2]), Math.abs(pixdim[3])];

  const r = [
    [qa * qa + qb * qb - qc * qc - qd * qd, 2 * (qb * qc - qa * qd), 2 * (qb * qd + qa * qc)],
    [2 * (qb * qc + qa * qd), qa * qa + qc * qc - qb * qb - qd * qd, 2 * (qc * qd - qa * qb)],
    [2 * (qb * qd - qa * qc), 2 * (qc * qd + qa * qb), qa * qa + qd * qd - qb * qb - qc * qc],
  ];

  return [
    [r[0][0] * dx, r[0][1] * dy, r[0][2] * dz * qfac, qoffset[0]],
    [r[1][0] * dx, r[1][1] * dy, r[1][2] * dz * qfac, qoffset[1]],
    [r[2][0] * dx, r[2][1] * dy, r[2][2] * dz * qfac, qoffset[2]],
    [0, 0, 0, 1],
  ];
}

/**
 * Build a genuine little-endian NIfTI-1 `.nii` binary ArrayBuffer containing
 * synthetic deterministic Float32 voxel values (no real participant data).
 */
export function buildSyntheticNifti1Buffer(options = {}) {
  const {
    shape = [4, 5, 6, 2],
    affine = [
      [-3, 0, 0, 96],
      [0, 3, 0, -96],
      [0, 0, 3.5, -50],
      [0, 0, 0, 1],
    ],
    qformAffine = null,
    sformCode = 1,
    qformCode = 1,
    spatialUnit = 'mm',
    temporalUnit = 's',
    tr = 2.0,
    sclSlope = 1.0,
    sclInter = 0.0,
    nanVoxelIndices = [],
    descrip = 'NTS synthetic NIfTI-1 test fixture',
  } = options;

  if (!Array.isArray(shape) || ![3, 4].includes(shape.length)) {
    throw new TypeError('NIfTI fixture shape must have length 3 or 4');
  }
  const [nx, ny, nz] = shape;
  const nt = shape.length === 4 ? shape[3] : 1;
  const ndim = shape.length;
  const voxelCount = nx * ny * nz * nt;

  const qSource = qformAffine || affine;
  const qParams = affineToNiftiQuatern(qSource);

  const xyCode = Object.hasOwn(XY_UNIT_CODES, spatialUnit) ? XY_UNIT_CODES[spatialUnit] : 0;
  const tCode = Object.hasOwn(T_UNIT_CODES, temporalUnit) ? T_UNIT_CODES[temporalUnit] : 0;

  const totalBytes = NIFTI1_VOXEL_OFFSET + voxelCount * 4;
  const buffer = new ArrayBuffer(totalBytes);
  const view = new DataView(buffer);
  const u8 = new Uint8Array(buffer);

  view.setInt32(0, NIFTI1_HEADER_BYTES, true); // sizeof_hdr
  const dims = [ndim, nx, ny, nz, nt, 1, 1, 1];
  dims.forEach((d, idx) => view.setInt16(40 + idx * 2, d, true));

  view.setInt16(70, NIFTI1_DATATYPE_FLOAT32, true);
  view.setInt16(72, 32, true);

  const pixdims = [qParams.pixdim[0], qParams.pixdim[1], qParams.pixdim[2], qParams.pixdim[3], tr, 0, 0, 0];
  pixdims.forEach((p, idx) => view.setFloat32(76 + idx * 4, p, true));

  view.setFloat32(108, NIFTI1_VOXEL_OFFSET, true); // vox_offset
  view.setFloat32(112, sclSlope, true);
  view.setFloat32(116, sclInter, true);
  view.setUint8(123, xyCode | tCode);

  const nanSet = new Set(nanVoxelIndices);
  let minVal = Infinity;
  let maxVal = -Infinity;
  for (let t = 0; t < nt; t += 1) {
    for (let z = 0; z < nz; z += 1) {
      for (let y = 0; y < ny; y += 1) {
        for (let x = 0; x < nx; x += 1) {
          const linearIdx = x + nx * (y + ny * (z + nz * t));
          const val = nanSet.has(linearIdx)
            ? Number.NaN
            : 10 + x + 2 * y + 3 * z + 0.5 * t;
          view.setFloat32(NIFTI1_VOXEL_OFFSET + linearIdx * 4, val, true);
          const scaled = sclSlope !== 0 ? val * sclSlope + sclInter : val;
          if (Number.isFinite(scaled)) {
            if (scaled < minVal) minVal = scaled;
            if (scaled > maxVal) maxVal = scaled;
          }
        }
      }
    }
  }

  view.setFloat32(124, Number.isFinite(minVal) ? minVal : 0, true); // cal_min
  view.setFloat32(128, Number.isFinite(maxVal) ? maxVal : 1, true); // cal_max

  const ascii = new TextEncoder().encode(descrip.slice(0, 79));
  u8.set(ascii, 148);

  view.setInt16(252, qformCode, true);
  view.setInt16(254, sformCode, true);
  qParams.quatern.forEach((v, idx) => view.setFloat32(256 + idx * 4, v, true));
  qParams.qoffset.forEach((v, idx) => view.setFloat32(268 + idx * 4, v, true));

  for (let col = 0; col < 4; col += 1) {
    view.setFloat32(280 + col * 4, affine[0][col], true); // srow_x
    view.setFloat32(296 + col * 4, affine[1][col], true); // srow_y
    view.setFloat32(312 + col * 4, affine[2][col], true); // srow_z
  }

  u8.set([0x6e, 0x2b, 0x31, 0x00], 344); // "n+1\0"

  return buffer;
}

/**
 * Parse a little-endian NIfTI-1 binary ArrayBuffer into both a volumetric
 * overlay descriptor and (when scanner-anatomical code === 1) a
 * `native-voxel-volume` input ready for `native_volume/adapter.mjs`.
 */
export function parseSyntheticNifti1Buffer(arrayBuffer, metadata = {}) {
  if (!(arrayBuffer instanceof ArrayBuffer)) {
    return { ok: false, code: 'INVALID_NIFTI_BUFFER', reason: 'Expected ArrayBuffer containing NIfTI-1 binary bytes.' };
  }
  if (arrayBuffer.byteLength < NIFTI1_HEADER_BYTES) {
    return { ok: false, code: 'TRUNCATED_NIFTI_HEADER', reason: `Buffer too short (${arrayBuffer.byteLength} bytes < 348).` };
  }

  const view = new DataView(arrayBuffer);
  if (view.getInt32(0, true) !== NIFTI1_HEADER_BYTES) {
    return { ok: false, code: 'INVALID_NIFTI_SIZEOF_HDR', reason: 'Only little-endian NIfTI-1 sizeof_hdr=348 is supported.' };
  }
  const magic = String.fromCharCode(
    view.getUint8(344),
    view.getUint8(345),
    view.getUint8(346),
    view.getUint8(347)
  );
  if (magic !== 'n+1\0') {
    return { ok: false, code: 'INVALID_NIFTI_MAGIC', reason: `Expected NIfTI-1 single-file magic "n+1\\0", got ${JSON.stringify(magic)}.` };
  }

  const hdrDims = Array.from({ length: 8 }, (_, i) => view.getInt16(40 + i * 2, true));
  const ndim = hdrDims[0];
  if (![3, 4].includes(ndim)) {
    return { ok: false, code: 'UNSUPPORTED_NIFTI_NDIM', reason: `Unsupported NIfTI dim[0]=${ndim}; expected 3 or 4.` };
  }
  const shape = ndim === 4 ? hdrDims.slice(1, 5) : hdrDims.slice(1, 4);
  if (shape.some((n) => !Number.isSafeInteger(n) || n <= 0)) {
    return { ok: false, code: 'INVALID_NIFTI_SHAPE', reason: 'NIfTI voxel dimensions must be positive integers.' };
  }

  const datatype = view.getInt16(70, true);
  const bitpix = view.getInt16(72, true);
  if (datatype !== NIFTI1_DATATYPE_FLOAT32 || bitpix !== 32) {
    return { ok: false, code: 'UNSUPPORTED_NIFTI_DATATYPE', reason: `Expected FLOAT32 (16/32), got ${datatype}/${bitpix}.` };
  }

  const pixdim = Array.from({ length: 8 }, (_, i) => view.getFloat32(76 + i * 4, true));
  const voxOffset = Math.trunc(view.getFloat32(108, true));
  const voxelCount = shape.reduce((a, b) => a * b, 1);
  if (voxOffset < NIFTI1_HEADER_BYTES || arrayBuffer.byteLength < voxOffset + voxelCount * 4) {
    return { ok: false, code: 'TRUNCATED_NIFTI_VOXELS', reason: 'NIfTI buffer ends before declared voxel payload completes.' };
  }

  const sclSlope = view.getFloat32(112, true);
  const sclInter = view.getFloat32(116, true);
  const xyztUnits = view.getUint8(123);
  const spatialUnit = XY_CODE_TO_UNIT[xyztUnits & 0x07] || 'unsupported';
  const temporalUnit = T_CODE_TO_UNIT[xyztUnits & 0x38] || 'unsupported';

  const qformCode = view.getInt16(252, true);
  const sformCode = view.getInt16(254, true);
  const quatern = [view.getFloat32(256, true), view.getFloat32(260, true), view.getFloat32(264, true)];
  const qoffset = [view.getFloat32(268, true), view.getFloat32(272, true), view.getFloat32(276, true)];
  const qform = niftiQuaternToAffine4x4(quatern, qoffset, pixdim);

  const srowX = [0, 1, 2, 3].map((c) => view.getFloat32(280 + c * 4, true));
  const srowY = [0, 1, 2, 3].map((c) => view.getFloat32(296 + c * 4, true));
  const srowZ = [0, 1, 2, 3].map((c) => view.getFloat32(312 + c * 4, true));
  const sform = [srowX, srowY, srowZ, [0, 0, 0, 1]];

  const values = new Float32Array(voxelCount);
  const applyScale = isFiniteNumber(sclSlope) && sclSlope !== 0;
  let finiteMin = Infinity;
  let finiteMax = -Infinity;
  const spatialSize = shape[0] * shape[1] * shape[2];
  const spatialMask = new Array(spatialSize).fill(true);

  for (let i = 0; i < voxelCount; i += 1) {
    const raw = view.getFloat32(voxOffset + i * 4, true);
    const scaled = applyScale ? raw * sclSlope + (isFiniteNumber(sclInter) ? sclInter : 0) : raw;
    values[i] = scaled;
    if (Number.isFinite(scaled)) {
      if (scaled < finiteMin) finiteMin = scaled;
      if (scaled > finiteMax) finiteMax = scaled;
    } else {
      spatialMask[i % spatialSize] = false;
    }
  }

  const calMin = view.getFloat32(124, true);
  const calMax = view.getFloat32(128, true);
  const displayRange =
    Number.isFinite(calMin) && Number.isFinite(calMax) && calMax > calMin
      ? [calMin, calMax]
      : Number.isFinite(finiteMin) && Number.isFinite(finiteMax) && finiteMax > finiteMin
        ? [finiteMin, finiteMax]
        : [0, 1];

  const preferredKind =
    metadata.preferredTransform ||
    (sformCode > 0 ? 'sform' : qformCode > 0 ? 'qform' : null);
  const selectedAffine = preferredKind === 'qform' ? qform : sform;
  const selectedCode = preferredKind === 'qform' ? qformCode : sformCode;

  const det3 =
    selectedAffine[0][0] * (selectedAffine[1][1] * selectedAffine[2][2] - selectedAffine[1][2] * selectedAffine[2][1]) -
    selectedAffine[0][1] * (selectedAffine[1][0] * selectedAffine[2][2] - selectedAffine[1][2] * selectedAffine[2][0]) +
    selectedAffine[0][2] * (selectedAffine[1][0] * selectedAffine[2][1] - selectedAffine[1][1] * selectedAffine[2][0]);

  const handedness = det3 > 0 ? 'RIGHT_HANDED' : det3 < 0 ? 'LEFT_HANDED' : 'SINGULAR';
  const hdr = {
    dims: hdrDims,
    pixdim,
    xyzt_units: xyztUnits,
    sform_code: sformCode,
    qform_code: qformCode,
    srow_x: srowX,
    srow_y: srowY,
    srow_z: srowZ,
  };

  const volumeDescriptor = {
    id: metadata.id || metadata.sourceId || 'synthetic-nifti1',
    dataset: metadata.dataset || 'synthetic-nifti1',
    subjectId: Object.hasOwn(metadata, 'subjectId') ? metadata.subjectId : 'sub-01',
    sessionId: Object.hasOwn(metadata, 'sessionId') ? metadata.sessionId : 'ses-01',
    scope: metadata.scope || (metadata.subjectId === null ? 'reference' : 'participant'),
    modality: metadata.modality || (ndim === 4 ? 'bold' : 'anat_t1w'),
    hdr,
    dims: hdrDims,
    pixdim,
    xyztUnits,
    sform,
    qform,
    sformCode,
    qformCode,
    preferredTransform: metadata.preferredTransform ?? null,
    coordinateFrame: metadata.coordinateFrame ?? undefined,
    orientation: metadata.orientation ?? 'RAS+',
    orientationEvidence: metadata.orientationEvidence ?? {
      source: 'nifti1_binary_header',
      worldAxisCodes: ['R', 'A', 'S'],
    },
    frameIndex: metadata.frameIndex ?? 0,
    mask: metadata.mask !== undefined ? metadata.mask : spatialMask,
  };

  const nativeVoxelVolume =
    selectedCode === 1
      ? {
          kind: 'native-voxel-volume',
          sourceId: metadata.sourceId || volumeDescriptor.id,
          space: { kind: 'native', id: metadata.nativeSpaceId || 'scanner-anatomical-nifti1' },
          shape,
          values,
          affine: selectedAffine,
          transform: { kind: preferredKind, code: selectedCode },
          spatialUnit: spatialUnit === 'm' ? 'meter' : spatialUnit === 'um' ? 'micron' : spatialUnit,
          valueUnit: metadata.valueUnit || 'arbitrary_scaled',
          displayRange,
        }
      : null;

  return {
    ok: true,
    hdr,
    shape,
    values,
    sform,
    qform,
    sformCode,
    qformCode,
    spatialUnit,
    temporalUnit,
    qfac: qParamsLikeQfac(pixdim[0]),
    handedness,
    volumeDescriptor,
    nativeVoxelVolume,
  };
}

function qformCodeIsScannerNative(hdr) {
  return hdr.sform_code === 1 || hdr.qform_code === 1;
}

function qParamsLikeQfac(pixdim0) {
  return pixdim0 < 0 ? -1 : 1;
}

/**
 * Deterministic suite of real NIfTI-1 binary synthetic buffers covering left/right
 * handedness, 4D temporal bounds, high-res overlap, sform/qform conflict,
 * MNI template separation, and missing units.
 */
export function buildSyntheticNiftiDatasetFixtures() {
  const scannerBold4d = buildSyntheticNifti1Buffer({
    shape: [4, 5, 4, 3],
    affine: [
      [-3, 0, 0, 96],
      [0, 3, 0, -96],
      [0, 0, 3.5, -50],
      [0, 0, 0, 1],
    ],
    sformCode: 1,
    qformCode: 1,
    spatialUnit: 'mm',
    temporalUnit: 's',
    tr: 2.0,
    nanVoxelIndices: [0],
    descrip: 'Synthetic 4D BOLD LAS-storage -> RAS+ world',
  });

  const scannerStruct3dRightHanded = buildSyntheticNifti1Buffer({
    shape: [8, 10, 8],
    affine: [
      [1.5, 0, 0, 84],
      [0, 1.5, 0, -96],
      [0, 0, 1.75, -50],
      [0, 0, 0, 1],
    ],
    sformCode: 1,
    qformCode: 1,
    spatialUnit: 'mm',
    temporalUnit: 'unspecified',
    tr: 0,
    descrip: 'Synthetic 3D structural right-handed overlapping grid',
  });

  const mniTemplate = buildSyntheticNifti1Buffer({
    shape: [6, 7, 6],
    affine: [
      [2, 0, 0, -90],
      [0, 2, 0, -126],
      [0, 0, 2, -72],
      [0, 0, 0, 1],
    ],
    sformCode: 4,
    qformCode: 4,
    spatialUnit: 'mm',
    temporalUnit: 'unspecified',
    tr: 0,
    descrip: 'Synthetic MNI152 template sform_code=4',
  });

  const conflictingSformQform = buildSyntheticNifti1Buffer({
    shape: [4, 5, 4],
    affine: [
      [-3, 0, 0, 96],
      [0, 3, 0, -96],
      [0, 0, 3.5, -50],
      [0, 0, 0, 1],
    ],
    qformAffine: [
      [-3, 0, 0, 60],
      [0, 3, 0, -96],
      [0, 0, 3.5, -50],
      [0, 0, 0, 1],
    ],
    sformCode: 1,
    qformCode: 1,
    spatialUnit: 'mm',
    temporalUnit: 'unspecified',
  });

  const disjointWorld = buildSyntheticNifti1Buffer({
    shape: [4, 4, 4],
    affine: [
      [-2, 0, 0, 500],
      [0, 2, 0, 500],
      [0, 0, 2, 500],
      [0, 0, 0, 1],
    ],
    sformCode: 1,
    qformCode: 1,
    spatialUnit: 'mm',
    temporalUnit: 'unspecified',
  });

  const missingUnits = buildSyntheticNifti1Buffer({
    shape: [4, 4, 4],
    spatialUnit: 'unspecified',
    temporalUnit: 'unspecified',
    sformCode: 1,
    qformCode: 1,
  });

  return {
    scannerBold4d,
    scannerStruct3dRightHanded,
    mniTemplate,
    conflictingSformQform,
    disjointWorld,
    missingUnits,
    qformCodeIsScannerNative,
  };
}
