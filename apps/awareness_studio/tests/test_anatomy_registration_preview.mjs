import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const STATIC_DIR = path.resolve(__dirname, '../src/awareness_studio/web/static');
const ANATOMY_DIR = path.join(STATIC_DIR, 'anatomy');

const Preview = require(path.join(STATIC_DIR, 'anatomy_registration_preview.js'));
const Transforms = require(path.join(STATIC_DIR, 'anatomy_coordinate_transforms.js'));
const manifestData = JSON.parse(fs.readFileSync(path.join(ANATOMY_DIR, 'manifest.json'), 'utf8'));

test('describeReferenceDisplayState returns REFERENCE_ONLY with allow_overlay=false and missing evidence', () => {
  const ref = Preview.describeReferenceDisplayState(manifestData);
  assert.equal(ref.ok, true);
  assert.equal(ref.display_state, Preview.DISPLAY_STATES.REFERENCE_ONLY);
  assert.equal(ref.allow_overlay, false);
  assert.equal(ref.reference_asset.coordinate_frame, 'GLB_SCENE_LOCAL');
  assert.equal(ref.reference_asset.units, 'm');
  assert.equal(ref.reference_asset.orientation, 'UNSPECIFIED');
  assert.equal(ref.declared_only.anatomical_registration_verified, false);
  assert.equal(ref.declared_only.clinical_claim_allowed, false);
  assert.equal(ref.missing_external_evidence.length, 5);
  assert.equal(ref.governance.scientific_pass, false);
  assert.equal(ref.governance.asankhata_firewall_intact, true);
});

test('previewReferencePoints, previewParcelCentroids, and previewSensorProjections separate DECLARED_TRANSFORM vs UNVERIFIED_REGISTRATION', () => {
  const fx = Preview.buildSyntheticRegistrationFixtures();
  assert.equal(fx.synthetic_fixture, true);

  // Full digest-pinned registrationContract -> DECLARED_TRANSFORM
  const pts = Preview.previewReferencePoints({
    points: [[0, 0, 0], [10, -20, 30]],
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: fx.transformContract,
    registrationContract: fx.registrationContract,
    evaluationTimeIso: '2027-06-01T00:00:00Z',
  });
  assert.equal(pts.ok, true);
  assert.equal(pts.display_state, Preview.DISPLAY_STATES.DECLARED_TRANSFORM);
  assert.equal(pts.allow_overlay, false);
  assert.equal(pts.count, 2);
  assert.equal(pts.geometrically_verified.is_mathematically_invertible, true);
  assert.equal(pts.geometrically_verified.is_chirality_preserving, true);
  assert.equal(pts.geometrically_verified.anisotropy_ratio, 1);
  assert.ok(pts.geometrically_verified.max_inverse_error < 1e-12);
  assert.equal(pts.declared_only.anatomical_registration_verified, false);

  // Raw affine without registrationContract -> UNVERIFIED_REGISTRATION
  const parcels = Preview.previewParcelCentroids({
    parcels: fx.parcels,
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: fx.transformContract,
  });
  assert.equal(parcels.ok, true);
  assert.equal(parcels.display_state, Preview.DISPLAY_STATES.UNVERIFIED_REGISTRATION);
  assert.equal(parcels.allow_overlay, false);
  assert.equal(parcels.count, 2);
  assert.equal(parcels.items[0].id, 'LH_Vis_1');
  assert.equal(parcels.declared_only.anatomical_registration_verified, false);

  // Sensor projections with full pinned contract
  const sensors = Preview.previewSensorProjections({
    sensors: fx.sensors,
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: fx.transformContract,
    registrationContract: fx.registrationContract,
    evaluationTimeIso: '2027-06-01T00:00:00Z',
  });
  assert.equal(sensors.ok, true);
  assert.equal(sensors.display_state, Preview.DISPLAY_STATES.DECLARED_TRANSFORM);
  assert.equal(sensors.items[0].id, 'Fz');
  assert.equal(sensors.items[0].band_value, 0.42);
  assert.ok(sensors.geometrically_verified.max_inverse_error < 1e-12);
});

test('evaluateLandmarkResiduals computes exact residuals and rejects exceeded threshold', () => {
  const fx = Preview.buildSyntheticRegistrationFixtures();

  const okRes = Preview.evaluateLandmarkResiduals({
    landmarks: fx.landmarks,
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: fx.transformContract,
    registrationContract: fx.registrationContract,
    evaluationTimeIso: '2027-06-01T00:00:00Z',
    maxResidualTargetUnits: 0.001,
  });
  assert.equal(okRes.ok, true);
  assert.equal(okRes.display_state, Preview.DISPLAY_STATES.DECLARED_TRANSFORM);
  assert.equal(okRes.landmark_count, 4);
  assert.equal(okRes.within_threshold, true);
  assert.ok(okRes.geometrically_verified.landmark_rms_residual < 1e-12);
  assert.ok(okRes.geometrically_verified.landmark_max_residual < 1e-12);
  assert.equal(okRes.declared_only.anatomical_registration_verified, false);

  // Perturb one landmark by 0.01 m (10 mm) -> exceeds 0.002 m threshold
  const perturbed = fx.landmarks.map((lm, i) =>
    i === 0 ? { ...lm, target_xyz: [lm.target_xyz[0] + 0.01, lm.target_xyz[1], lm.target_xyz[2]] } : lm
  );
  const badRes = Preview.evaluateLandmarkResiduals({
    landmarks: perturbed,
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: fx.transformContract,
    registrationContract: fx.registrationContract,
    evaluationTimeIso: '2027-06-01T00:00:00Z',
    maxResidualTargetUnits: 0.002,
  });
  assert.equal(badRes.ok, false);
  assert.equal(badRes.display_state, Preview.DISPLAY_STATES.UNVERIFIED_REGISTRATION);
  assert.equal(badRes.abstention_code, 'LANDMARK_RESIDUAL_EXCEEDED');
  assert.equal(badRes.allow_overlay, false);
  assert.ok(Math.abs(badRes.details.max_residual - 0.01) < 1e-9);
});

test('invalid thresholds and sparse coordinates abstain; omitted threshold is not a pass', () => {
  const fx = Preview.buildSyntheticRegistrationFixtures();
  const base = { sourceAsset: fx.sourceAsset, targetAsset: fx.targetAsset,
    transformContract: fx.transformContract, landmarks: fx.landmarks };
  for (const threshold of [NaN, Infinity, -1, '1', null]) {
    const result = Preview.evaluateLandmarkResiduals({...base, maxResidualTargetUnits: threshold});
    assert.equal(result.abstention_code, 'INVALID_RESIDUAL_THRESHOLD');
  }
  assert.equal(Preview.evaluateLandmarkResiduals(base).within_threshold, null);
  assert.equal(Preview.previewReferencePoints({...base, points:Array(1)}).abstention_code, 'INVALID_POINT_INPUT');
  assert.equal(Preview.previewReferencePoints({...base, points:[Array(3)]}).abstention_code, 'INVALID_POINT_INPUT');
  assert.equal(Preview.previewParcelCentroids({...base, parcels:[{id:'x',xyz:Array(3)}]}).abstention_code, 'INVALID_PARCEL_INPUT');
  assert.equal(Preview.previewSensorProjections({...base, sensors:[{id:'x',xyz:[0,,0]}]}).abstention_code, 'INVALID_SENSOR_INPUT');
});

test('missing transforms abstain as ABSTAINED_UNREGISTERED and volume-preserving anisotropic scaling fails closed', () => {
  const fx = Preview.buildSyntheticRegistrationFixtures();

  // Missing transform between MNI6 and GLB_SCENE_LOCAL
  const missing = Preview.previewParcelCentroids({
    parcels: fx.parcels,
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
  });
  assert.equal(missing.ok, false);
  assert.equal(missing.display_state, Preview.DISPLAY_STATES.ABSTAINED_UNREGISTERED);
  assert.equal(missing.abstention_code, 'MISSING_TRANSFORM_CROSS_FRAME');
  assert.equal(missing.allow_overlay, false);

  // Volume-preserving anisotropic distortion diag(-0.01, -0.0001, 0.001) has det = +1e-9 (matches mm->m!)
  // yet anisotropy_ratio = 100 >> MAX_ANISOTROPY_RATIO (2.0).
  const anisoTx = {
    ...fx.transformContract,
    matrix: [
      -0.01, 0, 0, 0.005,
      0, -0.0001, 0, 1.58,
      0, 0, 0.001, -0.015,
      0, 0, 0, 1,
    ],
  };
  assert.equal(Transforms.invertAffine4x4(anisoTx.matrix).ok, true);
  const anisoRes = Preview.previewReferencePoints({
    points: [[0, 0, 0]],
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: anisoTx,
  });
  assert.equal(anisoRes.ok, false);
  assert.equal(anisoRes.display_state, Preview.DISPLAY_STATES.ABSTAINED_UNREGISTERED);
  assert.equal(anisoRes.abstention_code, 'ANISOTROPIC_SCALE_DISTORTION');
  assert.equal(anisoRes.details.is_mathematically_invertible, true);
  assert.equal(anisoRes.details.anatomical_registration_verified, false);
  assert.ok(anisoRes.details.singular_value_ratio > 99);

  // Improper reflection rejected via preview adapter
  const reflectTx = {
    ...fx.transformContract,
    matrix: [
      0.001, 0, 0, 0.005,
      0, -0.001, 0, 1.58,
      0, 0, 0.001, -0.015,
      0, 0, 0, 1,
    ],
  };
  const reflectRes = Preview.previewReferencePoints({
    points: [[1, 2, 3]],
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: reflectTx,
  });
  assert.equal(reflectRes.ok, false);
  assert.equal(reflectRes.abstention_code, 'IMPROPER_REFLECTION_CHIRALITY_FLIP');

  // A proper 90-degree rotation is mathematically valid, not verified registration.
  const swapTx = {
    ...fx.transformContract,
    matrix: [
      0, -0.001, 0, 0.005,
      0.001, 0, 0, 1.58,
      0, 0, 0.001, -0.015,
      0, 0, 0, 1,
    ],
  };
  const swapRes = Preview.previewReferencePoints({
    points: [[1, 2, 3]],
    sourceAsset: fx.sourceAsset,
    targetAsset: fx.targetAsset,
    transformContract: swapTx,
  });
  assert.equal(swapRes.ok, true);
  assert.equal(swapRes.display_state, Preview.DISPLAY_STATES.UNVERIFIED_REGISTRATION);
  assert.equal(swapRes.allow_overlay, false);
});
