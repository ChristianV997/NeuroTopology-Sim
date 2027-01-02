import test from 'node:test';
import assert from 'node:assert/strict';
import * as SpatialAdaptersBarrel from '../src/awareness_studio/web/static/spatial_adapters/index.mjs';
import {
  CONNECTOME_COORDINATE_STATUSES,
  GOVERNANCE_ENVELOPE,
  classifyConnectomeCoordinates,
  evaluateConnectomeInteroperability,
  filterConnectomeEdges,
  parseSchaefer100Metadata,
  selectConnectomeParcel,
} from '../src/awareness_studio/web/static/spatial_adapters/connectome_atlas_adapter.mjs';
import { nativeGraphDigest } from '../src/awareness_studio/web/static/native_connectome_layer.mjs';
import {
  analyzeAffine4x4Mm,
  classifyNiftiSpaceCode,
  decodeNiftiXyztUnits,
  prepareVolumetricOverlay,
  validateVolumeDescriptor,
} from '../src/awareness_studio/web/static/spatial_adapters/volumetric_overlay_adapter.mjs';

const SHA_A = 'a'.repeat(64);
const SHA_B = 'b'.repeat(64);
const VALID_TIME = '2027-01-02T12:00:00Z';

function makeSchaeferLabels() {
  const networks = ['Vis', 'SomMot', 'DorsAttn', 'SalVentAttn', 'Limbic', 'Cont', 'Default'];
  const labels = [];
  for (let i = 0; i < 100; i += 1) {
    const hemi = i < 50 ? 'LH' : 'RH';
    const net = networks[i % networks.length];
    labels.push(`7Networks_${hemi}_${net}_${(i % 50) + 1}`);
  }
  return labels;
}

function makeSchaefer100Graph({ withFrame = true } = {}) {
  const centroids = Array.from({ length: 100 }, (_, i) => [
    i < 50 ? -15 - (i % 5) * 4 : 15 + (i % 5) * 4,
    -40 + (i % 10) * 8,
    -10 + Math.floor(i / 10) * 5,
  ]);
  const graph = {
    centroids,
    labels: makeSchaeferLabels(),
    edges: [
      { source: 0, target: 1, weight: 0.72 },
      { source: 0, target: 50, weight: -0.58 },
      { source: 1, target: 2, weight: 0.35 },
      { source: 2, target: 3, weight: 0.12 },
    ],
    n_regions: 100,
    n_edges_shown: 4,
    edge_threshold: 0.3,
  };
  if (withFrame) graph.coordinate_frame = 'MNI152NLin6Asym_mm';
  return graph;
}

async function makeDs006644Fixture({ withFrame = true } = {}) {
  const g1 = makeSchaefer100Graph({ withFrame });
  const g2 = makeSchaefer100Graph({ withFrame });
  const payload = {
    status: 'available',
    dataset: 'ds006644',
    atlas: 'Schaefer2018_100Parcels_7Networks',
    session: 'ses-02',
    n_subjects: 2,
    edge_threshold: 0.3,
    subjects: [
      { id: 'sub-01', group: 'verum', scalars: { betti1: 4, modularity: 0.52 }, graph: g1 },
      { id: 'sub-02', group: 'placebo', scalars: { betti1: 3, modularity: 0.48 }, graph: g2 },
    ],
  };
  if (withFrame) payload.coordinate_frame = 'MNI152NLin6Asym_mm';
  const graphSha = await nativeGraphDigest(g1);
  return { payload, graphSha };
}

function makeGlbRegistrationFixtures({
  subjectId = 'sub-01',
  sourceFrame = 'MNI152NLin6Asym',
  sourceUnits = 'mm',
  sourceOrientation = 'RAS+',
  targetFrame = 'GLB_SCENE_LOCAL',
  targetScope = 'reference',
  expiresAt = '2028-01-01T00:00:00Z',
} = {}) {
  const sourceAsset = {
    asset_id: 'ds006644-sub01-schaefer100',
    scope: 'participant',
    dataset_id: 'ds006644',
    subject_id: subjectId,
    session_id: 'ses-02',
    condition: 'verum',
    coordinate_frame: sourceFrame,
    units: sourceUnits,
    orientation: sourceOrientation,
    atlas_identity: {
      atlas_id: 'Schaefer2018_100Parcels_7Networks',
      atlas_version: '2018.1mm',
      sha256: SHA_A,
    },
  };
  const targetAsset = {
    asset_id: 'nts-ref-brain-glb',
    scope: targetScope,
    ...(targetScope === 'reference'
      ? { reference_id: 'z-anatomy-modified' }
      : {
          dataset_id: 'ds006644',
          subject_id: subjectId,
          session_id: 'ses-02',
          condition: 'verum',
        }),
    coordinate_frame: targetFrame,
    units: 'm',
    orientation: 'RAS+',
    atlas_identity: {
      atlas_id: 'z-anatomy-bodyparts3d-modified',
      atlas_version: '373-mesh',
      sha256: SHA_B,
    },
  };
  const geometryBinding = {
    asset_id: sourceAsset.asset_id,
    sha256: SHA_A,
    scope: 'participant',
    dataset_id: 'ds006644',
    subject_id: subjectId,
    session_id: 'ses-02',
    condition: 'verum',
    coordinate_frame: sourceFrame,
    units: sourceUnits,
    orientation: sourceOrientation,
    atlas_id: 'Schaefer2018_100Parcels_7Networks',
    atlas_version: '2018.1mm',
  };
  const transformContract = {
    transform_id: 'mni-to-glb-rigid-scale-v1',
    transform_model: 'affine_4x4',
    source_frame: sourceFrame,
    target_frame: targetFrame,
    source_units: sourceUnits,
    target_units: 'm',
    source_orientation: sourceOrientation,
    target_orientation: 'RAS+',
    direction: 'forward',
    source_atlas_identity: { ...sourceAsset.atlas_identity },
    target_atlas_identity: { ...targetAsset.atlas_identity },
    matrix: [
      [0.001, 0, 0, 0],
      [0, 0.001, 0, 1.4],
      [0, 0, 0.001, 0],
      [0, 0, 0, 1],
    ],
  };
  const registrationContract = {
    contract_id: 'reg-ds006644-sub01-glb-v1',
    source_asset_id: sourceAsset.asset_id,
    target_asset_id: targetAsset.asset_id,
    source_asset_sha256: SHA_A,
    target_asset_sha256: SHA_B,
    transform_id: transformContract.transform_id,
    transform_model: 'affine_4x4',
    provenance: {
      method: 'synthetic_landmark_affine',
      software: 'test-harness',
      created_at: '2027-01-01T00:00:00Z',
      verified_by: 'synthetic_test_only',
    },
    validity: {
      status: 'VALID',
      expires_at: expiresAt,
    },
  };
  return { sourceAsset, targetAsset, geometryBinding, transformContract, registrationContract };
}

function makeNativeVolumeFixture(overrides = {}) {
  return {
    id: 'sub-01-bold',
    dataset: 'ds000245',
    subjectId: 'sub-01',
    sessionId: 'ses-01',
    modality: 'bold',
    dims: [64, 64, 36, 120],
    pixdim: [-1, 3.0, 3.0, 3.5, 2.0, 0, 0, 0],
    xyztUnits: 2 + 8, // mm + s
    sformCode: 1,
    qformCode: 1,
    sform: [
      [-3.0, 0, 0, 96.0],
      [0, 3.0, 0, -96.0],
      [0, 0, 3.5, -50.0],
      [0, 0, 0, 1],
    ],
    qform: [
      [-3.0, 0, 0, 96.0],
      [0, 3.0, 0, -96.0],
      [0, 0, 3.5, -50.0],
      [0, 0, 0, 1],
    ],
    orientation: 'RAS+',
    orientationEvidence: { source: 'nifti_sform_verified', worldAxisCodes: ['R', 'A', 'S'] },
    frameIndex: 5,
    mask: { shape: [64, 64, 36], validVoxelCount: 42000, maskId: 'brain_mask_v1' },
    ...overrides,
  };
}

// ---------------------------------------------------------------- Connectome tests

test('Schaefer-100 metadata parser distinguishes canonical Yeo-7 labels from verification', () => {
  const meta = parseSchaefer100Metadata(makeSchaeferLabels());
  assert.equal(meta.valid, true);
  assert.equal(meta.parcelCount, 100);
  assert.equal(meta.lhCount, 50);
  assert.equal(meta.rhCount, 50);
  assert.equal(meta.namingConvention, 'YEO_7NETWORKS');
  assert.equal(meta.correspondenceType, 'LABEL_DECLARED_ONLY');
  assert.equal(meta.verifiedAgainstNiftiMask, false);
  assert.equal(meta.networks.Default > 0, true);
});

test('declared vs convention-inferred vs registered connectome provenance is never conflated', async () => {
  const legacy = await makeDs006644Fixture({ withFrame: false });
  const legacyClass = classifyConnectomeCoordinates({
    dataset: 'ds006644',
    payload: legacy.payload,
    graph: legacy.payload.subjects[0].graph,
  });
  assert.equal(legacyClass.coordinateStatus, CONNECTOME_COORDINATE_STATUSES.CONVENTION_INFERRED_UNDECLARED);
  assert.equal(legacyClass.declaredFrame, null);
  assert.equal(legacyClass.pipelineConventionFrame, 'MNI152NLin6Asym');

  // Legacy undeclared export abstains by default AND offers opt-in native MNI fallback.
  const legacyRes = await evaluateConnectomeInteroperability({
    payload: legacy.payload,
    subjectId: 'sub-01',
    targetFrame: 'MNI152NLin6Asym',
  });
  assert.equal(legacyRes.status, 'ABSTAIN');
  assert.equal(legacyRes.code, 'UNDECLARED_COORDINATE_FRAME_CONVENTION_ONLY');
  assert.equal(legacyRes.nativeSpaceOption.available, true);
  assert.equal(legacyRes.nativeSpaceOption.requiresExplicitDeclaration, true);

  // Explicit opt-in renders in native MNI while still refusing to claim verified anatomy.
  const optedIn = await evaluateConnectomeInteroperability({
    payload: legacy.payload,
    subjectId: 'sub-01',
    targetFrame: 'MNI152NLin6Asym',
    acceptConventionDeclaredFrame: true,
    clampThresholdToExportFloor: true,
    threshold: 0.15,
  });
  assert.equal(optedIn.status, 'RENDERABLE');
  assert.equal(optedIn.thresholdClamped, true);
  assert.equal(optedIn.provenance.effectiveThreshold, 0.3);
  assert.equal(optedIn.edges.map((e) => e.weight).includes(0.12), false);
  assert.equal(optedIn.provenance.anatomicalRegistrationVerified, false);
  assert.equal(optedIn.governance.scientific_pass, false);
});

test('never rescales MNI or KMeans connectome onto fsaverage or unregistered GLB; offers native view', async () => {
  const { payload, graphSha } = await makeDs006644Fixture({ withFrame: true });
  const provenance = {
    source_ref: 'synthetic-ds006644-fixture',
    source_sha256: SHA_A,
    graph_sha256: graphSha,
    dataset: 'ds006644',
    atlas: 'Schaefer2018_100Parcels_7Networks',
    session: 'ses-02',
    subject_id: 'sub-01',
    group: 'verum',
    coordinate_frame: 'MNI152NLin6Asym_mm',
    units: 'mm',
    orientation: 'RAS+',
  };

  for (const forbiddenTarget of ['fsaverage', 'fsaverage5', 'MNI152NLin2009cAsym', 'SUBJECT_NATIVE_T1W']) {
    const res = await evaluateConnectomeInteroperability({
      payload,
      provenance,
      subjectId: 'sub-01',
      targetFrame: forbiddenTarget,
      mask: Array(100).fill(true),
    });
    assert.equal(res.status, 'ABSTAIN');
    assert.equal(res.nativeSpaceOption.available, true);
    assert.equal(res.nativeSpaceOption.viewMode, 'NATIVE_MNI152NLin6Asym');
  }

  // Missing registration contract for GLB_SCENE_LOCAL must abstain with native MNI fallback.
  const mask = Array(100).fill(true);
  const reg = makeGlbRegistrationFixtures({ subjectId: 'sub-01' });
  const noContract = await evaluateConnectomeInteroperability({
    payload,
    provenance,
    subjectId: 'sub-01',
    targetFrame: 'GLB_SCENE_LOCAL',
    mask,
    sourceAsset: reg.sourceAsset,
    targetAsset: reg.targetAsset,
    geometryBinding: reg.geometryBinding,
    evaluationTimeIso: VALID_TIME,
  });
  assert.equal(noContract.status, 'ABSTAIN');
  assert.equal(noContract.nativeSpaceOption.available, true);

  // Full verified affine registration contract renders mapped GLB coordinates + signed edges + parcel selection.
  mask[50] = false; // Exclude right-hemisphere node 50 to test edge pruning on masked endpoints!
  const glbOk = await evaluateConnectomeInteroperability({
    payload,
    provenance,
    subjectId: 'sub-01',
    targetFrame: 'GLB_SCENE_LOCAL',
    mask,
    ...reg,
    evaluationTimeIso: VALID_TIME,
  });
  assert.equal(glbOk.status, 'RENDERABLE');
  assert.equal(glbOk.mode, 'REGISTERED_GLB_SCENE_OVERLAY');
  assert.equal(glbOk.nodes.length, 99);
  assert.equal(glbOk.edgeSummary.omittedByMask, 1); // edge 0 <-> 50 omitted because node 50 is masked out!
  assert.deepEqual(glbOk.edges.map((e) => e.weight), [0.72, 0.35]);
  assert.equal(glbOk.provenance.anatomicalRegistrationVerified, false);

  // Parcel selection computes incident signed edges and fails closed on subject conflict or mismatch.
  const sel0 = selectConnectomeParcel(glbOk, 0);
  assert.equal(sel0.status, 'SELECTED');
  assert.equal(sel0.selected.degree, 1);
  assert.equal(sel0.incidentEdges[0].weight, 0.72);
  assert.equal(selectConnectomeParcel(glbOk, { index: 0, label: 'wrong-label' }).status, 'ABSTAIN');
  assert.equal(selectConnectomeParcel(glbOk, { index: 0, label: glbOk.nodes[0].label, subjectId: 'sub-02' }).status, 'ABSTAIN');
  assert.equal(selectConnectomeParcel(glbOk, null).status, 'CLEARED');
});

test('ds005917 native KMeans connectome abstains from atlas/MNI/GLB fusion and supports native view only', async () => {
  const ds5917Payload = {
    status: 'available',
    dataset: 'ds005917',
    n_subjects: 1,
    n_subjects_with_graph_structure: 1,
    subjects: [
      {
        id: 'sub-ket01',
        conditions: {
          drug: {
            scalars: { betti1: 2 },
            graph: {
              centroids: [[0, 1, 2], [3, 4, 5], [6, 7, 8]],
              labels: ['km-0', 'km-1', 'km-2'],
              edges: [{ source: 0, target: 1, weight: 0.61 }, { source: 1, target: 2, weight: -0.45 }],
              edge_threshold: 0.3,
            },
          },
          placebo: { scalars: {}, graph: null },
        },
      },
    ],
  };

  for (const frame of ['MNI152NLin6Asym', 'GLB_SCENE_LOCAL', 'fsaverage5']) {
    const res = await evaluateConnectomeInteroperability({
      dataset: 'ds005917',
      payload: ds5917Payload,
      subjectId: 'sub-ket01',
      condition: 'drug',
      targetFrame: frame,
    });
    assert.equal(res.status, 'ABSTAIN');
    assert.equal(res.code, 'UNNORMALIZED_NATIVE_PARCELS_NOT_ATLAS_COMPATIBLE');
    assert.equal(res.nativeSpaceOption.available, true);
    assert.equal(res.nativeSpaceOption.viewMode, 'NATIVE_KMEANS_SUBJECT_SPACE');
  }

  const nativeOk = await evaluateConnectomeInteroperability({
    dataset: 'ds005917',
    payload: ds5917Payload,
    subjectId: 'sub-ket01',
    condition: 'drug',
    targetFrame: 'SUBJECT_NATIVE_KMEANS',
  });
  assert.equal(nativeOk.status, 'RENDERABLE');
  assert.equal(nativeOk.mode, 'NATIVE_KMEANS_ONLY');
  assert.equal(nativeOk.edges.length, 2);
});

test('connectome fails closed on wrong subject, missing/corrupt masks, and threshold below export floor', async () => {
  const { payload, graphSha } = await makeDs006644Fixture({ withFrame: true });
  const provenance = {
    source_ref: 'fixture',
    source_sha256: SHA_A,
    graph_sha256: graphSha,
    dataset: 'ds006644',
    atlas: 'Schaefer2018_100Parcels_7Networks',
    session: 'ses-02',
    subject_id: 'sub-01',
    group: 'verum',
    coordinate_frame: 'MNI152NLin6Asym_mm',
    units: 'mm',
    orientation: 'RAS+',
  };

  // Wrong subject / group conflict / session mismatch.
  assert.equal((await evaluateConnectomeInteroperability({ payload, subjectId: 'sub-99' })).code, 'SUBJECT_NOT_FOUND');
  assert.equal((await evaluateConnectomeInteroperability({ payload, subjectId: 'sub-01', expectedGroup: 'placebo' })).code, 'SUBJECT_GROUP_CONFLICT');
  assert.equal((await evaluateConnectomeInteroperability({ payload, subjectId: 'sub-01', expectedSession: 'ses-01' })).code, 'SESSION_MISMATCH');

  // Missing or sparse or all-false masks.
  assert.equal((await evaluateConnectomeInteroperability({ payload, provenance, subjectId: 'sub-01', targetFrame: 'MNI152NLin6Asym', requireMask: true })).code, 'MISSING_OR_INVALID_MASK');
  assert.equal((await evaluateConnectomeInteroperability({ payload, provenance, subjectId: 'sub-01', targetFrame: 'MNI152NLin6Asym', mask: Array(99).fill(true) })).code, 'MISSING_OR_INVALID_MASK');
  const sparseMask = Array(100).fill(true);
  delete sparseMask[10];
  assert.equal((await evaluateConnectomeInteroperability({ payload, provenance, subjectId: 'sub-01', targetFrame: 'MNI152NLin6Asym', mask: sparseMask })).code, 'MISSING_OR_INVALID_MASK');
  assert.equal((await evaluateConnectomeInteroperability({ payload, provenance, subjectId: 'sub-01', targetFrame: 'MNI152NLin6Asym', mask: Array(100).fill(false) })).code, 'NO_UNMASKED_PARCELS');

  // Threshold below export floor without clamp.
  assert.equal((await evaluateConnectomeInteroperability({ payload, provenance, subjectId: 'sub-01', targetFrame: 'MNI152NLin6Asym', threshold: 0.1 })).code, 'THRESHOLD_BELOW_EXPORT_FLOOR');
  // Corrupted digest withholds even native fallback.
  const badDigest = await evaluateConnectomeInteroperability({
    payload,
    provenance: { ...provenance, graph_sha256: SHA_B },
    subjectId: 'sub-01',
    targetFrame: 'MNI152NLin6Asym',
  });
  assert.equal(badDigest.code, 'GRAPH_DIGEST_MISMATCH');
  assert.equal(badDigest.nativeSpaceOption.available, false);
  // Direct helper validation check.
  assert.throws(() => filterConnectomeEdges([{ source: 0, target: 0, weight: 0.5 }], 10), RangeError);
});

// ---------------------------------------------------------------- Volumetric tests

test('NIfTI unit decoding, space codes, and 4D native volume validation preserve affine & handedness', () => {
  assert.deepEqual(decodeNiftiXyztUnits({ xyztUnits: 2 + 8 }), {
    ok: true,
    spatialUnit: 'mm',
    temporalUnit: 's',
    spatialScaleToMm: 1,
  });
  assert.equal(decodeNiftiXyztUnits({ xyztUnits: 0 }).code, 'MISSING_SPATIAL_UNITS');
  assert.equal(classifyNiftiSpaceCode(0, 0).code, 'UNKNOWN_NIFTI_SPACE_CODE');

  // Radiological LAS+ storage mapped via negative X column into RAS+ world (det < 0 is valid NIfTI!).
  const affineInfo = analyzeAffine4x4Mm(
    [
      [-3.0, 0, 0, 96],
      [0, 3.0, 0, -96],
      [0, 0, 3.5, -50],
      [0, 0, 0, 1],
    ],
    'mm'
  );
  assert.equal(affineInfo.ok, true);
  assert.equal(affineInfo.voxelStorageHandedness, 'LEFT_HANDED');
  assert.deepEqual(affineInfo.voxelSizesMm, [3, 3, 3.5]);

  const valid = validateVolumeDescriptor(makeNativeVolumeFixture(), { requireMask: true });
  assert.equal(valid.status, 'READY');
  assert.equal(valid.volume.coordinateFrame, 'SUBJECT_NATIVE_T1W');
  assert.equal(valid.volume.trSeconds, 2.0);
  assert.equal(valid.volume.niivueConfig.frameIndex, 5);
  assert.equal(valid.volume.provenance.anatomicalRegistrationVerified, false);
});

test('volumetric validation rejects missing/singular affine, units, orientation, invalid 4D frame, and missing masks', () => {
  const cases = [
    [{ sform: [[0, 0, 0, 0], [0, 3, 0, 0], [0, 0, 3, 0], [0, 0, 0, 1]], qform: null, qformCode: 0 }, 'DEGENERATE_VOXEL_SPACING'],
    [{ sform: [[1, 2, 0, 0], [2, 4, 0, 0], [0, 0, 3, 0], [0, 0, 0, 1]], pixdim: null, trSeconds: 2.0, qform: null, qformCode: 0 }, 'SINGULAR_AFFINE'],
    [{ sform: [[-3, 0, 0, 96], [0, 3, 0, -96], [0, 0, 3.5, -50], [0, 0, 0, 1]], qform: [[-3, 0, 0, 70], [0, 3, 0, -96], [0, 0, 3.5, -50], [0, 0, 0, 1]] }, 'SFORM_QFORM_CONFLICT'],
    [{ xyztUnits: 0 }, 'MISSING_SPATIAL_UNITS'],
    [{ xyztUnits: 2 }, 'MISSING_TEMPORAL_UNITS'], // 4D BOLD missing temporal unit!
    [{ sformCode: 0, qformCode: 0 }, 'UNKNOWN_NIFTI_SPACE_CODE'],
    [{ orientation: 'UNSPECIFIED' }, 'MISSING_OR_INVALID_ORIENTATION'],
    [{ orientationEvidence: null }, 'MISSING_ORIENTATION_EVIDENCE'],
    [{ orientation: 'RAS+', orientationEvidence: { source: 'hdr', worldAxisCodes: ['L', 'P', 'S'] } }, 'ORIENTATION_EVIDENCE_CONFLICT'],
    [{ frameIndex: 120 }, 'INVALID_4D_FRAME_INDEX'],
    [{ mask: { shape: [64, 64, 35], validVoxelCount: 100 } }, 'MASK_SHAPE_MISMATCH'],
    [{ mask: { shape: [64, 64, 36], validVoxelCount: 0 } }, 'EMPTY_VOLUME_MASK'],
    [{ mask: undefined }, 'MISSING_VOLUME_MASK'],
  ];

  for (const [patch, expectedCode] of cases) {
    const res = validateVolumeDescriptor(makeNativeVolumeFixture(patch), { requireMask: true });
    assert.equal(res.status, 'ABSTAIN', `Expected ABSTAIN for ${expectedCode}, got ${res.status}`);
    assert.equal(res.code, expectedCode);
  }
});

test('volumetric overlay refuses mismatched frames, wrong subjects, and fsaverage/GLB rescaling with native fallback', () => {
  const baseSub01 = makeNativeVolumeFixture({ subjectId: 'sub-01', dataset: 'ds000245' });
  const overlaySub02 = makeNativeVolumeFixture({ id: 'sub-02-mask', subjectId: 'sub-02', dataset: 'ds000245' });

  // Wrong subject overlay abstains and offers standalone base native viewing.
  const wrongSubj = prepareVolumetricOverlay({ baseVolume: baseSub01, overlayVolume: overlaySub02 });
  assert.equal(wrongSubj.status, 'ABSTAIN');
  assert.equal(wrongSubj.code, 'WRONG_SUBJECT_OVERLAY');
  assert.equal(wrongSubj.nativeSpaceOption.available, true);
  assert.equal(wrongSubj.nativeSpaceOption.viewMode, 'NATIVE_VOLUME_VIEWER');

  // Mismatched coordinate frame (MNI vs SUBJECT_NATIVE_T1W) without cross-frame contract abstains.
  const mniAtlas = makeNativeVolumeFixture({
    id: 'mni-schaefer-vol',
    dataset: 'ds006644',
    subjectId: null,
    scope: 'reference',
    modality: 'atlas_parcellation',
    dims: [91, 109, 91],
    pixdim: [1, 2, 2, 2, 0, 0, 0, 0],
    xyztUnits: 2,
    sformCode: 4,
    qformCode: 4,
    coordinateFrame: 'MNI152NLin6Asym',
    sform: [
      [2, 0, 0, -90],
      [0, 2, 0, -126],
      [0, 0, 2, -72],
      [0, 0, 0, 1],
    ],
    qform: [
      [2, 0, 0, -90],
      [0, 2, 0, -126],
      [0, 0, 2, -72],
      [0, 0, 0, 1],
    ],
    mask: { shape: [91, 109, 91], validVoxelCount: 220000 },
    frameIndex: 0,
  });
  const unregisteredParticipantOnRef = prepareVolumetricOverlay({ baseVolume: mniAtlas, overlayVolume: baseSub01 });
  assert.equal(unregisteredParticipantOnRef.status, 'ABSTAIN');
  assert.equal(unregisteredParticipantOnRef.code, 'UNREGISTERED_PARTICIPANT_ON_REFERENCE_VOLUME');
  assert.equal(unregisteredParticipantOnRef.nativeSpaceOption.available, true);

  const mni2009cRef = makeNativeVolumeFixture({
    id: 'mni2009c-ref',
    dataset: 'reference',
    subjectId: null,
    scope: 'reference',
    modality: 'atlas_parcellation',
    dims: [91, 109, 91],
    pixdim: [1, 2, 2, 2, 0, 0, 0, 0],
    xyztUnits: 2,
    sformCode: 4,
    qformCode: 4,
    coordinateFrame: 'MNI152NLin2009cAsym',
    sform: [
      [2, 0, 0, -90],
      [0, 2, 0, -126],
      [0, 0, 2, -72],
      [0, 0, 0, 1],
    ],
    qform: [
      [2, 0, 0, -90],
      [0, 2, 0, -126],
      [0, 0, 2, -72],
      [0, 0, 0, 1],
    ],
    mask: { shape: [91, 109, 91], validVoxelCount: 220000 },
    frameIndex: 0,
  });
  const frameMismatch = prepareVolumetricOverlay({ baseVolume: mniAtlas, overlayVolume: mni2009cRef });
  assert.equal(frameMismatch.status, 'ABSTAIN');
  assert.equal(frameMismatch.code, 'MISMATCHED_COORDINATE_FRAMES');
  assert.equal(frameMismatch.nativeSpaceOption.available, true);

  // Wrong session on same subject abstains cleanly.
  const wrongSession = prepareVolumetricOverlay({
    baseVolume: baseSub01,
    overlayVolume: makeNativeVolumeFixture({ id: 'sub-01-ses02', subjectId: 'sub-01', sessionId: 'ses-02' }),
  });
  assert.equal(wrongSession.status, 'ABSTAIN');
  assert.equal(wrongSession.code, 'SESSION_MISMATCH_OVERLAY');

  // Refusal to arbitrarily rescale volumetric data to fsaverage5 or unregistered GLB_SCENE_LOCAL.
  const toFsavg = prepareVolumetricOverlay({ baseVolume: baseSub01, targetFrame: 'fsaverage5' });
  assert.equal(toFsavg.status, 'ABSTAIN');
  assert.equal(toFsavg.code, 'VOLUME_TO_SURFACE_RESCALING_FORBIDDEN');
  assert.equal(toFsavg.nativeSpaceOption.available, true);

  const toGlbUnreg = prepareVolumetricOverlay({ baseVolume: mniAtlas, targetFrame: 'GLB_SCENE_LOCAL' });
  assert.equal(toGlbUnreg.status, 'ABSTAIN');
  assert.equal(toGlbUnreg.code, 'VOLUME_TO_GLB_UNREGISTERED_RESCALING_FORBIDDEN');
  assert.equal(toGlbUnreg.nativeSpaceOption.available, true);

  // Verified GLB_SCENE_LOCAL volumetric bounding-box registration succeeds cleanly.
  const glbReg = makeGlbRegistrationFixtures({
    sourceFrame: 'MNI152NLin6Asym',
    sourceUnits: 'mm',
    sourceOrientation: 'RAS+',
    targetFrame: 'GLB_SCENE_LOCAL',
  });
  const toGlbReg = prepareVolumetricOverlay({
    baseVolume: mniAtlas,
    targetFrame: 'GLB_SCENE_LOCAL',
    sourceAsset: glbReg.sourceAsset,
    targetAsset: glbReg.targetAsset,
    registrationContract: glbReg.registrationContract,
    transformContract: glbReg.transformContract,
    evaluationTimeIso: VALID_TIME,
  });
  assert.equal(toGlbReg.status, 'RENDERABLE');
  assert.equal(toGlbReg.mode, 'REGISTERED_VOLUME_BOUNDS_IN_GLB');
  assert.equal(toGlbReg.targetBoundsInGlb.length, 8);
  assert.equal(toGlbReg.anatomicalRegistrationVerified, false);

  // Missing overlay mask abstains when requireOverlayMask is true.
  const missingOverlayMask = prepareVolumetricOverlay({
    baseVolume: baseSub01,
    overlayVolume: makeNativeVolumeFixture({ mask: undefined }),
    requireBaseMask: true,
    requireOverlayMask: true,
  });
  assert.equal(missingOverlayMask.status, 'ABSTAIN');
  assert.equal(missingOverlayMask.code, 'OVERLAY_MISSING_VOLUME_MASK');

  // Same subject, same frame, finer 1.5mm structural overlay onto 3mm base computes exact voxel-to-voxel matrix.
  const overlay15mm = makeNativeVolumeFixture({
    id: 'sub-01-highres',
    modality: 'anat_t1w',
    dims: [128, 128, 72],
    pixdim: [-1, 1.5, 1.5, 1.75, 0, 0, 0, 0],
    xyztUnits: 2,
    sform: [
      [-1.5, 0, 0, 96.0],
      [0, 1.5, 0, -96.0],
      [0, 0, 1.75, -50.0],
      [0, 0, 0, 1],
    ],
    qform: [
      [-1.5, 0, 0, 96.0],
      [0, 1.5, 0, -96.0],
      [0, 0, 1.75, -50.0],
      [0, 0, 0, 1],
    ],
    frameIndex: 0,
    mask: { shape: [128, 128, 72], validVoxelCount: 300000 },
  });
  const okOverlay = prepareVolumetricOverlay({
    baseVolume: baseSub01,
    overlayVolume: overlay15mm,
    requireBaseMask: true,
    requireOverlayMask: true,
  });
  assert.equal(okOverlay.status, 'RENDERABLE');
  assert.equal(okOverlay.mode, 'WORLD_AFFINE_VOLUME_OVERLAY');
  assert.equal(okOverlay.sameVoxelGrid, false);
  assert.equal(okOverlay.overlayVoxelToBaseVoxel[0][0], 0.5);
  assert.equal(okOverlay.anatomicalRegistrationVerified, false);
  assert.deepEqual(okOverlay.governance, GOVERNANCE_ENVELOPE);

  // Disjoint world bounding boxes fail closed even when frames match.
  const shiftedOverlay = makeNativeVolumeFixture({
    id: 'sub-01-disjoint',
    modality: 'anat_t1w',
    dims: [10, 10, 10],
    pixdim: [-1, 2, 2, 2, 0, 0, 0, 0],
    xyztUnits: 2,
    sform: [
      [-2, 0, 0, 500],
      [0, 2, 0, 500],
      [0, 0, 2, 500],
      [0, 0, 0, 1],
    ],
    qform: [
      [-2, 0, 0, 500],
      [0, 2, 0, 500],
      [0, 0, 2, 500],
      [0, 0, 0, 1],
    ],
    frameIndex: 0,
    mask: { shape: [10, 10, 10], validVoxelCount: 500 },
  });
  assert.equal(prepareVolumetricOverlay({ baseVolume: baseSub01, overlayVolume: shiftedOverlay }).code, 'NO_SPATIAL_OVERLAP');
  assert.equal(typeof SpatialAdaptersBarrel.evaluateConnectomeInteroperability, 'function');
  assert.equal(typeof SpatialAdaptersBarrel.prepareVolumetricOverlay, 'function');
});
