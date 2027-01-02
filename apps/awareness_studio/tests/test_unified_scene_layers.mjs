import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareSceneLayer } from '../src/awareness_studio/web/static/unified_scene_layers.mjs';

const identity = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];
const asset = (id, frame = 'MNI152NLin6Asym', sha = 'a'.repeat(64)) => ({
  asset_id: id, scope: 'participant', dataset_id: 'ds-fixture', subject_id: 'sub-01', session_id: 'ses-01', condition:'awake',
  coordinate_frame: frame, units: 'mm', orientation: 'RAS+',
  atlas_identity: { atlas_id: id, atlas_version: 'v1', sha256: sha }
});
const source = () => asset('source');
const target = () => ({ ...asset('target', 'GLB_SCENE_LOCAL', 'b'.repeat(64)),
  scope: 'reference', reference_id: 'scene', dataset_id:null, subject_id: null, session_id: null, condition:null });
const binding = a => ({asset_id:a.asset_id, sha256:a.atlas_identity.sha256, scope:a.scope,
  coordinate_frame:a.coordinate_frame, units:a.units, orientation:a.orientation,
  atlas_id:a.atlas_identity.atlas_id, atlas_version:a.atlas_identity.atlas_version,
  dataset_id:a.dataset_id, subject_id:a.subject_id, session_id:a.session_id, condition:a.condition, reference_id:a.reference_id});
const requestFor = (a, extra) => ({kind:'points', sourceAsset:a, targetAsset:target(), geometryBinding:binding(a), ...extra});
function registered() {
  const src = source(), dst = target();
  const transformContract = { transform_id: 'tx1', transform_model: 'affine_4x4', direction: 'forward',
    source_frame: src.coordinate_frame, target_frame: dst.coordinate_frame,
    source_units: src.units, target_units: dst.units, source_orientation: src.orientation,
    target_orientation: dst.orientation, source_atlas_identity: src.atlas_identity,
    target_atlas_identity: dst.atlas_identity, matrix: [...identity] };
  transformContract.matrix[3] = 4;
  return { kind: 'points', sourceAsset: src, targetAsset: dst, geometryBinding:binding(src), points: [[1,2,3], null], mask: [true,false],
    transformContract, evaluationTimeIso: '2027-01-01T00:00:00Z', registrationContract: {
      contract_id: 'reg1', transform_id: 'tx1', transform_model: 'affine_4x4',
      source_asset_id: src.asset_id, target_asset_id: dst.asset_id,
      source_asset_sha256: src.atlas_identity.sha256, target_asset_sha256: dst.atlas_identity.sha256,
      provenance: { method: 'synthetic affine', software: 'fixture', created_at: '2026-12-01T00:00:00Z', verified_by: 'fixture' },
      validity: { status: 'VALID', expires_at: '2028-01-01T00:00:00Z' }
    } };
}
test('same bound asset retains only explicitly valid points and indices', () => {
  const a = target();
  const r = prepareSceneLayer({ kind: 'points', sourceAsset: a, targetAsset: a, geometryBinding:binding(a),
    points: [[1,2,3], null, [4,5,6]], mask: [true,false,true] });
  assert.equal(r.status, 'RENDERABLE');
  assert.deepEqual(r.points, [[1,2,3],[4,5,6]]);
  assert.deepEqual(r.sourceIndices, [0,2]);
  assert.equal(r.anatomicalRegistrationVerified, false);
  assert.equal(r.scientific_pass, false);
});
test('explicit declared registration maps coordinates without certifying anatomy', () => {
  const r = prepareSceneLayer(registered());
  assert.equal(r.status, 'RENDERABLE', JSON.stringify(r));
  assert.deepEqual(r.points, [[5,2,3]]);
  assert.equal(r.registration.contractId, 'reg1');
  assert.equal(r.target.units, 'mm');
  assert.equal(r.anatomicalRegistrationVerified, false);
});
test('missing, stale, expired and mismatched registration abstain', () => {
  for (const mutate of [r => { delete r.registrationContract; },
    r => { r.registrationContract.source_asset_sha256 = 'c'.repeat(64); },
    r => { r.evaluationTimeIso = '2029-01-01T00:00:00Z'; },
    r => { r.transformContract.target_atlas_identity = r.sourceAsset.atlas_identity; },
    r => { r.transformContract.matrix[0] = NaN; }]) {
    const r = registered(); mutate(r);
    assert.equal(prepareSceneLayer(r).status, 'ABSTAIN');
    assert.deepEqual(prepareSceneLayer(r).points, []);
  }
});
test('GLB orientation or frame is never inferred from a reference asset', () => {
  const r = registered();
  r.targetAsset.coordinate_frame = 'GLB_SCENE_LOCAL';
  delete r.targetAsset.orientation;
  assert.equal(prepareSceneLayer(r).status, 'ABSTAIN');
  const b = registered(); delete b.registrationContract; delete b.transformContract;
  b.targetAsset.coordinate_frame = b.sourceAsset.coordinate_frame;
  assert.equal(prepareSceneLayer(b).status, 'ABSTAIN');
});
test('participant and session identity cannot be crossed by a supplied affine', () => {
  for (const key of ['dataset_id', 'subject_id', 'session_id', 'condition']) {
    const r = registered(); r.targetAsset = { ...source(), coordinate_frame:'GLB_SCENE_LOCAL', [key]: 'different' };
    assert.equal(prepareSceneLayer(r).reason, 'participant_session_conflict');
  }
});
test('mask and point boundaries reject holes, malformed values and empty layers', () => {
  const a = source();
  for (const [points, mask] of [[[[1,2,3]], [1]], [[[1,2,Infinity]], [true]],
    [[[1,,3]], [true]], [[,[1,2,3]], [false,true]], [[[1,2,3]], [,]],
    [[[1,2,3]], [false]], [[[1,2,3]], []]]) {
    const t = target();
    assert.equal(prepareSceneLayer({kind:'points', sourceAsset:t, targetAsset:t, geometryBinding:binding(t), points, mask}).status, 'ABSTAIN');
  }
});
test('Schaefer graph requires explicit bridge frame and valid graph', () => {
  const a = source();
  const graph = { coordinate_frame:'MNI152NLin6Asym_mm',
    centroids: Array.from({length:100}, (_,i) => [i,0,0]),
    labels: Array.from({length:100}, (_,i) => `parcel-${i}`), edges: [] };
  const request = registered(); request.kind='schaefer100'; request.graph=graph; request.mask=Array(100).fill(true);
  assert.equal(prepareSceneLayer(request).status, 'RENDERABLE');
  delete graph.coordinate_frame;
  assert.equal(prepareSceneLayer(request).status, 'ABSTAIN');
  graph.coordinate_frame = 'MNI152NLin6Asym_mm'; graph.labels[1] = graph.labels[0];
  assert.equal(prepareSceneLayer(request).status, 'ABSTAIN');
});
test('geometry binding and scene frame are mandatory, including dataset and condition', () => {
  for (const key of ['asset_id','sha256','dataset_id','subject_id','session_id','condition',
    'coordinate_frame','units','orientation','atlas_id','atlas_version']) {
    const r=registered(); r.geometryBinding[key]='wrong';
    assert.equal(prepareSceneLayer(r).reason, 'geometry_identity_conflict');
  }
  const r=registered(); r.targetAsset.coordinate_frame='MNI152NLin2009cAsym';
  assert.equal(prepareSceneLayer(r).reason, 'target_not_scene_local');
});
