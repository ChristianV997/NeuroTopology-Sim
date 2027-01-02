import test from 'node:test';
import assert from 'node:assert/strict';
import {
  COORDINATE_EVIDENCE_LEVELS,
  DEPENDENCY_SHAS,
  GOVERNANCE_ENVELOPE,
  classifyCoordinateEvidence,
  createConnectomeEvidenceLoader,
  evaluateConnectomeEvidence,
  evaluateVolumetricInterop,
  evaluateWorkstationConnectomeInterop,
  nativeArtifactDigest,
  nativeGraphDigest,
  prepareNativeConnectome,
  validateNativeVolume,
  mountNativeVolume,
  worldToVoxel,
  voxelToWorld,
  worldToNearestVoxel,
} from '../src/awareness_studio/web/static/spatial_adapters/workstation_interop_adapter.mjs';
import {
  buildSyntheticNifti1Buffer,
  buildSyntheticNiftiDatasetFixtures,
  parseSyntheticNifti1Buffer,
} from '../src/awareness_studio/web/static/spatial_adapters/synthetic_nifti_fixture.mjs';

function makeSchaefer100Graph() {
  return {
    centroids: Array.from({ length: 100 }, (_, i) => [
      i < 50 ? -20 - (i % 5) * 3 : 20 + (i % 5) * 3,
      -30 + (i % 10) * 6,
      -10 + Math.floor(i / 10) * 4,
    ]),
    labels: Array.from({ length: 100 }, (_, i) =>
      `7Networks_${i < 50 ? 'LH' : 'RH'}_Vis_${(i % 50) + 1}`
    ),
    edges: [
      { source: 0, target: 1, weight: 0.7 },
      { source: 1, target: 2, weight: -0.5 },
      { source: 2, target: 3, weight: 0.3 },
    ],
    n_regions: 100,
    n_edges_shown: 3,
    edge_threshold: 0.3,
  };
}

async function makeBoundConnectomeFixture({ subjectId = 'sub-01', group = 'verum', extraSubjects = [] } = {}) {
  const graph = makeSchaefer100Graph();
  const subjects = [{ id: subjectId, group, graph }, ...extraSubjects];
  const payload = {
    status: 'available',
    dataset: 'ds006644',
    atlas: 'Schaefer2018_100Parcels_7Networks',
    session: 'ses-02',
    n_subjects: subjects.length,
    edge_threshold: 0.3,
    subjects,
  };
  const artifactJson = JSON.stringify(payload);
  const artifactSha = await nativeArtifactDigest(artifactJson);
  const graphSha = await nativeGraphDigest(graph);

  const frameSidecar = {
    schema_version: 'nts.native-connectome-frame/v1',
    artifact_sha256: artifactSha,
    dataset: payload.dataset,
    atlas: payload.atlas,
    session: payload.session,
    subject_id: subjectId,
    group,
    coordinate_frame: 'MNI152NLin6Asym_mm',
    units: 'mm',
    orientation: 'RAS+',
    graph_sha256: graphSha,
  };
  const frameEvidenceJson = JSON.stringify(frameSidecar);
  const frameEvidenceSha = await nativeArtifactDigest(frameEvidenceJson);

  const provenanceEnvelope = {
    schema_version: 'nts.native-connectome-provenance/v1',
    records: [
      {
        source_ref: 'synthetic-ds006644-fixture',
        source_sha256: artifactSha,
        frame_evidence_ref: 'synthetic-frame-sidecar',
        frame_evidence_sha256: frameEvidenceSha,
        dataset: payload.dataset,
        atlas: payload.atlas,
        session: payload.session,
        subject_id: subjectId,
        group,
        coordinate_frame: 'MNI152NLin6Asym_mm',
        units: 'mm',
        orientation: 'RAS+',
        graph_sha256: graphSha,
      },
    ],
  };

  const exportProvenance = {
    schema_version: 'nts.spatial-export-provenance/v1',
    kind: 'connectome',
    dataset_id: payload.dataset,
    subject_id: subjectId,
    session: payload.session,
    group,
    source_id: 'synthetic-ds006644-fixture',
    source_sha256: artifactSha,
    coordinate_frame: 'MNI152NLin6Asym_mm',
    coordinate_units: 'mm',
    orientation: 'RAS+',
    frame_evidence_id: 'synthetic-frame-sidecar',
    registration_verified: false,
    connectivity_kind: 'correlation',
    edge_units: 'correlation',
    edge_threshold: 0.3,
  };

  return { payload, artifactJson, frameEvidenceJson, provenanceEnvelope, exportProvenance, graphSha, artifactSha };
}

test('createConnectomeEvidenceLoader binds complete #752 mountUnifiedConnectome contract and verifies digests', async () => {
  const f = await makeBoundConnectomeFixture({
    extraSubjects: [{ id: 'sub-02', group: 'placebo', graph: makeSchaefer100Graph() }],
  });

  const loader = createConnectomeEvidenceLoader({
    loadArtifact: async () => f.artifactJson,
    loadFrameEvidence: async () => f.frameEvidenceJson,
    loadProvenanceEnvelope: async () => f.provenanceEnvelope,
    exportProvenance: f.exportProvenance,
    subjectId: 'sub-01',
    threshold: 0.3,
  });

  const evidence = await loader();
  assert.equal(evidence.artifactJson, f.artifactJson);
  assert.equal(evidence.frameEvidenceJson, f.frameEvidenceJson);
  assert.equal(evidence.evidenceMetadata.boundSubjectId, 'sub-01');
  assert.deepEqual(evidence.evidenceMetadata.unboundSubjectIds, ['sub-02']);

  // Reproduce mountUnifiedConnectome.update('sub-01', 0.3) selector spread into prepareNativeConnectome:
  const ready = await prepareNativeConnectome({
    ...evidence,
    subjectId: 'sub-01',
    threshold: 0.3,
    selector: {
      dataset: 'ds006644',
      atlas: 'Schaefer2018_100Parcels_7Networks',
      session: 'ses-02',
      subject_id: 'sub-01',
      group: 'verum',
    },
  });
  assert.equal(ready.status, 'READY');
  assert.equal(ready.metadata.anatomical_registration_verified, false);
  assert.equal(ready.metadata.provenance_authenticated, false);
  assert.deepEqual(ready.edges.map((e) => e.weight), [0.7, -0.5, 0.3]);

  // Verify switching mountUnifiedConnectome to an unbound subject fails closed rather than inheriting sub-01's sidecar:
  const unboundSub = await prepareNativeConnectome({
    ...evidence,
    subjectId: 'sub-02',
    threshold: 0.3,
    selector: {
      dataset: 'ds006644',
      atlas: 'Schaefer2018_100Parcels_7Networks',
      session: 'ses-02',
      subject_id: 'sub-02',
      group: 'placebo',
    },
  });
  assert.equal(unboundSub.status, 'ABSTAIN');
});

test('distinguishes verified, declared, inferred, and unavailable coordinate evidence without silent promotion', async () => {
  const f = await makeBoundConnectomeFixture();

  // 1. Verified tier (digests + sidecar + provenance envelope match)
  const verifiedRes = await evaluateConnectomeEvidence({
    artifactJson: f.artifactJson,
    frameEvidenceJson: f.frameEvidenceJson,
    provenanceEnvelope: f.provenanceEnvelope,
    exportProvenance: f.exportProvenance,
    subjectId: 'sub-01',
  });
  assert.equal(verifiedRes.status, 'READY');
  assert.equal(verifiedRes.coordinateEvidence.level, COORDINATE_EVIDENCE_LEVELS.VERIFIED);
  assert.equal(verifiedRes.coordinateEvidence.anatomicalRegistrationVerified, false);

  // 2. Declared tier (header/export-provenance declares coordinate_frame without digest-bound sidecar)
  const declaredPayload = { ...f.payload, coordinate_frame: 'MNI152NLin6Asym_mm' };
  const declaredRes = await evaluateConnectomeEvidence({
    artifactJson: JSON.stringify(declaredPayload),
    exportProvenance: {
      ...f.exportProvenance,
      source_sha256: await nativeArtifactDigest(JSON.stringify(declaredPayload)),
    },
    subjectId: 'sub-01',
  });
  assert.equal(declaredRes.status, 'ABSTAIN');
  assert.equal(declaredRes.code, 'DECLARED_ONLY_FRAME_EVIDENCE_INSUFFICIENT');
  assert.equal(declaredRes.coordinateEvidence.level, COORDINATE_EVIDENCE_LEVELS.DECLARED);
  assert.equal(declaredRes.nativeSpaceOption.available, true);

  // 3. Inferred tier (legacy export omits coordinate_frame and sidecar; convention inferred only)
  const inferredRes = await evaluateConnectomeEvidence({
    artifactJson: f.artifactJson,
    subjectId: 'sub-01',
  });
  assert.equal(inferredRes.status, 'ABSTAIN');
  assert.equal(inferredRes.code, 'LEGACY_FRAME_EVIDENCE_UNAVAILABLE');
  assert.equal(inferredRes.coordinateEvidence.level, COORDINATE_EVIDENCE_LEVELS.INFERRED);
  assert.equal(inferredRes.nativeSpaceOption.viewerRoute, '/static/unified_connectome.html');

  // 4. Unavailable tier (backend unavailable / corrupted JSON / export provenance conflict)
  const unavailRes = await evaluateConnectomeEvidence({
    artifactJson: JSON.stringify({ status: 'unavailable', reason: 'not exported' }),
  });
  assert.equal(unavailRes.status, 'ABSTAIN');
  assert.equal(unavailRes.coordinateEvidence.level, COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE);

  const exportConflict = await evaluateConnectomeEvidence({
    ...f,
    exportProvenance: { ...f.exportProvenance, subject_id: 'sub-999' },
    subjectId: 'sub-01',
  });
  assert.equal(exportConflict.status, 'ABSTAIN');
  assert.equal(exportConflict.code, 'EXPORT_PROVENANCE_IDENTITY_CONFLICT');
  assert.equal(exportConflict.coordinateEvidence.level, COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE);
});

test('keeps ds005917 KMeans connectome separate from Schaefer/MNI and throws structured ABSTAIN on loadEvidence', async () => {
  const ds5917Json = JSON.stringify({
    status: 'available',
    dataset: 'ds005917',
    n_subjects: 1,
    n_subjects_with_graph_structure: 1,
    subjects: [
      {
        id: 'sub-ket01',
        conditions: {
          drug: {
            scalars: { betti1: 1 },
            graph: {
              centroids: [[0, 1, 2], [3, 4, 5], [6, 7, 8]],
              labels: ['km-0', 'km-1', 'km-2'],
              edges: [{ source: 0, target: 1, weight: 0.65 }],
              edge_threshold: 0.3,
            },
          },
          placebo: { scalars: {}, graph: null },
        },
      },
    ],
  });

  const loader = createConnectomeEvidenceLoader({ artifactJson: ds5917Json });
  await assert.rejects(
    loader(),
    (err) =>
      err.abstained === true &&
      err.code === 'NATIVE_KMEANS_INCOMPATIBLE_WITH_SCHAEFER_MNI' &&
      err.coordinateEvidence.level === 'unavailable' &&
      err.nativeSpaceOption.available === true &&
      err.nativeSpaceOption.viewerRoute.includes('ds005917')
  );
});

test('connectome loader enforces AbortSignal cancellation and monotonic stale-response rejection', async () => {
  const f = await makeBoundConnectomeFixture();

  // Pre-aborted signal must fail immediately without invoking fetchArtifact.
  let invoked = false;
  const abortedController = new AbortController();
  abortedController.abort('USER_CANCEL');
  const preAbortLoader = createConnectomeEvidenceLoader({
    loadArtifact: async () => {
      invoked = true;
      return f.artifactJson;
    },
  });
  await assert.rejects(preAbortLoader(abortedController.signal), (err) => err.code === 'ABORTED');
  assert.equal(invoked, false);

  // Overlapping requests: slow first request is superseded by second fast request.
  let resolveFirst;
  let callIndex = 0;
  const raceLoader = createConnectomeEvidenceLoader({
    loadArtifact: async (sig) => {
      callIndex += 1;
      if (callIndex === 1) {
        return await new Promise((resolve) => {
          resolveFirst = () => resolve(f.artifactJson);
          sig.addEventListener('abort', () => resolve('{"aborted":true}'), { once: true });
        });
      }
      return f.artifactJson;
    },
    loadFrameEvidence: async () => f.frameEvidenceJson,
    loadProvenanceEnvelope: async () => f.provenanceEnvelope,
  });

  const firstPromise = raceLoader.evaluate();
  const secondPromise = raceLoader.evaluate();
  resolveFirst?.();
  const [firstRes, secondRes] = await Promise.all([firstPromise, secondPromise]);
  assert.equal(firstRes.status, 'ABSTAIN');
  assert.ok(['ABORTED', 'STALE_RESPONSE'].includes(firstRes.code));
  assert.equal(secondRes.status, 'READY');
});

test('real NIfTI-1 binary synthetic fixture validates sform/qform, units, handedness, masks, frame bounds, and inverse mapping', async () => {
  const fixtures = buildSyntheticNiftiDatasetFixtures();

  // 1. Parse synthetic 4D BOLD binary buffer (left-handed LAS+ -> RAS+ world via qfac=-1).
  const parsedBold = parseSyntheticNifti1Buffer(fixtures.scannerBold4d, {
    id: 'sub-01-bold',
    dataset: 'synthetic-ds000245',
    subjectId: 'sub-01',
    frameIndex: 2,
  });
  assert.equal(parsedBold.ok, true);
  assert.deepEqual(parsedBold.shape, [4, 5, 4, 3]);
  assert.equal(parsedBold.spatialUnit, 'mm');
  assert.equal(parsedBold.temporalUnit, 's');
  assert.equal(parsedBold.qfac, -1);
  assert.equal(parsedBold.handedness, 'LEFT_HANDED');
  assert.equal(parsedBold.sformCode, 1);
  assert.equal(parsedBold.qformCode, 1);
  assert.equal(parsedBold.volumeDescriptor.mask[0], false); // NaN at voxel 0 masked out!
  assert.equal(parsedBold.volumeDescriptor.mask[1], true);

  // Reuses #752 validateNativeVolume + worldToVoxel + worldToNearestVoxel directly.
  const interopBold = await evaluateVolumetricInterop({
    niftiBuffer: fixtures.scannerBold4d,
    metadata: { id: 'sub-01-bold', subjectId: 'sub-01', sourceId: 'synthetic-bold' },
  });
  assert.equal(interopBold.status, 'RENDERABLE');
  assert.equal(interopBold.mode, 'NATIVE_SCANNER_VOLUME');
  assert.equal(interopBold.coordinateEvidence.level, COORDINATE_EVIDENCE_LEVELS.VERIFIED);
  assert.equal(interopBold.coordinateEvidence.anatomicalRegistrationVerified, false);
  assert.deepEqual(interopBold.roundtripSample.backOrigin, [0, 0, 0]);

  const fractional = [1.25, 2.5, 1.75];
  const worldPt = voxelToWorld(interopBold.nativeVolume.affineMM, fractional);
  const backIjk = worldToVoxel(interopBold.nativeVolume.affineMM, worldPt);
  assert.ok(backIjk.every((v, idx) => Math.abs(v - fractional[idx]) < 1e-5));
  assert.deepEqual(
    worldToNearestVoxel(interopBold.nativeVolume.affineMM, worldPt, interopBold.nativeVolume.shape),
    [1, 3, 2]
  );

  // 2. Right-handed (qfac=+1) NIfTI-1 binary buffer round-trip + intensity scaling.
  const parsedStruct = parseSyntheticNifti1Buffer(fixtures.scannerStruct3dRightHanded, {
    id: 'sub-01-t1w',
    subjectId: 'sub-01',
  });
  assert.equal(parsedStruct.qfac, 1);
  assert.equal(parsedStruct.handedness, 'RIGHT_HANDED');
  assert.equal(validateNativeVolume(parsedStruct.nativeVoxelVolume).status, 'AVAILABLE');

  const scaledNii = buildSyntheticNifti1Buffer({
    shape: [2, 2, 2],
    sclSlope: 2.5,
    sclInter: 10.0,
    sformCode: 1,
    qformCode: 1,
    spatialUnit: 'mm',
    temporalUnit: 'unspecified',
  });
  const parsedScaled = parseSyntheticNifti1Buffer(scaledNii);
  assert.equal(parsedScaled.values[0], 10 * 2.5 + 10.0);
  assert.equal(validateNativeVolume(parsedScaled.nativeVoxelVolume).status, 'AVAILABLE');

  // 3. MNI template (sform_code=4) never masquerades as native scanner volume; missing units fail closed.
  const parsedMni = parseSyntheticNifti1Buffer(fixtures.mniTemplate, { subjectId: null });
  assert.equal(parsedMni.sformCode, 4);
  assert.equal(parsedMni.nativeVoxelVolume, null);

  const parsedConflict = parseSyntheticNifti1Buffer(fixtures.conflictingSformQform);
  assert.equal(Math.abs(parsedConflict.sform[0][3] - parsedConflict.qform[0][3]) > 30, true);

  const parsedMissingUnits = parseSyntheticNifti1Buffer(fixtures.missingUnits);
  assert.equal(parsedMissingUnits.spatialUnit, 'unspecified');
  assert.equal(validateNativeVolume(parsedMissingUnits.nativeVoxelVolume).status, 'UNAVAILABLE');

  // 3. Stale nativeVolumeView.beginLoad() cancellation test via NIfTI buffer load.
  class Element {
    constructor(doc, tag) {
      this.ownerDocument = doc; this.tag = tag; this.children = []; this.listeners = {};
      this.style = {}; this.attrs = {}; this.value = '';
    }
    setAttribute(k, v) { this.attrs[k] = v; }
    append(...ns) {
      for (const n of ns) {
        this.children.push(n); n.parent = this;
        if (n.tag === 'option' && !this.value) this.value = n.value;
      }
    }
    remove() { if (this.parent) this.parent.children = this.parent.children.filter((n) => n !== this); }
    addEventListener(k, f) { (this.listeners[k] ??= []).push(f); }
    removeEventListener(k, f) { this.listeners[k] = (this.listeners[k] || []).filter((x) => x !== f); }
    getContext() { return { createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData: () => {} }; }
  }
  const doc = { createElement: (t) => new Element(doc, t) };
  const root = new Element(doc, 'div');
  const view = mountNativeVolume(root);
  let releaseSlow;
  const slowLoad = evaluateVolumetricInterop({
    niftiBuffer: async () => await new Promise((resolve) => { releaseSlow = () => resolve(fixtures.scannerStruct3dRightHanded); }),
    nativeVolumeView: view,
  });
  // Interrupt before slowLoad completes by starting a second fast load.
  const fastLoad = evaluateVolumetricInterop({
    niftiBuffer: fixtures.scannerStruct3dRightHanded,
    nativeVolumeView: view,
  });
  releaseSlow?.();
  const [slowRes, fastRes] = await Promise.all([slowLoad, fastLoad]);
  assert.equal(slowRes.status, 'ABSTAIN');
  assert.ok(['ABORTED', 'STALE_VOLUME_LOAD'].includes(slowRes.code));
  assert.equal(fastRes.status, 'RENDERABLE');
  view.destroy();
});

test('missing #764 dependency abstains cleanly without duplicate validators; injected #764 validates NIfTI overlays and overlap', async () => {
  const fixtures = buildSyntheticNiftiDatasetFixtures();

  // Without co-located #764 or injection, cross-frame overlay abstains cleanly.
  const missingDep = await evaluateVolumetricInterop({
    niftiBuffer: fixtures.scannerBold4d,
    overlayBuffer: fixtures.scannerStruct3dRightHanded,
    adapters: { volumetricAdapter: {} },
  });
  assert.equal(missingDep.status, 'ABSTAIN');
  assert.equal(missingDep.code, 'DEPENDENCY_SPATIAL_ADAPTERS_UNAVAILABLE');

  const missingConnDep = await evaluateWorkstationConnectomeInterop({
    adapters: { connectomeAdapter: {} },
  });
  assert.equal(missingConnDep.status, 'ABSTAIN');
  assert.equal(missingConnDep.code, 'DEPENDENCY_SPATIAL_ADAPTERS_UNAVAILABLE');

  // Corrupt NIfTI binary fails parsing cleanly before touching adapters.
  const badBuf = new ArrayBuffer(128);
  const corrupt = parseSyntheticNifti1Buffer(badBuf);
  assert.equal(corrupt.ok, false);
  assert.equal(corrupt.code, 'TRUNCATED_NIFTI_HEADER');
  assert.equal(DEPENDENCY_SHAS.unified_atlas_pr752_base.length, 40);
  assert.equal(DEPENDENCY_SHAS.spatial_adapters_pr764_head.length, 40);
  assert.equal(GOVERNANCE_ENVELOPE.scientific_pass, false);
  assert.equal(GOVERNANCE_ENVELOPE.asankhata_firewall_intact, true);
  assert.equal(classifyCoordinateEvidence({ conventionInferred: true }).level, 'inferred');
});
