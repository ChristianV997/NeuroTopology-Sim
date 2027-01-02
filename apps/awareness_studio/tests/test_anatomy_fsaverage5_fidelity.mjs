import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const STATIC_DIR = path.resolve(__dirname, '../src/awareness_studio/web/static');
const FsFidelity = require(path.join(STATIC_DIR, 'anatomy_fsaverage5_fidelity.js'));
const Provenance = require(path.join(STATIC_DIR, 'anatomy_asset_provenance.js'));

const fsBytes = fs.readFileSync(path.join(STATIC_DIR, 'data/fsaverage5_pial.json'));
const fsPayload = JSON.parse(fsBytes.toString('utf8'));
const fsSha = crypto.createHash('sha256').update(fsBytes).digest('hex');

function makeSyntheticTwoHemiPayload({ swapX = false, flipHemiBit = false, crossBridge = false } = {}) {
  // Two triangles: left (verts 0,1,2) with negative X; right (verts 3,4,5) with positive X.
  const sx = swapX ? -1 : 1;
  const verts = new Float32Array([
    -30 * sx, 10, 20, -25 * sx, 15, 25, -20 * sx, 5, 18,
    30 * sx, 10, 20, 25 * sx, 15, 25, 20 * sx, 5, 18,
  ]);
  const faces = new Uint16Array(crossBridge ? [0, 1, 3, 3, 4, 5] : [0, 1, 2, 3, 4, 5]);
  const curv = new Float32Array([0.1, -0.1, 0.05, 0.1, -0.1, 0.05]);
  const hemi = new Int8Array(flipHemiBit ? [0, 0, 1, 1, 1, 1] : [0, 0, 0, 1, 1, 1]);
  const b64 = (ta) => Buffer.from(ta.buffer, ta.byteOffset, ta.byteLength).toString('base64');
  return {
    n_vertices: 6,
    n_faces: 2,
    n_left: 3,
    vertices_b64: b64(verts),
    faces_b64: b64(faces),
    curv_b64: b64(curv),
    hemi_b64: b64(hemi),
  };
}

test('real committed fsaverage5_pial.json passes SHA-256, hemisphere separation, zero cross-hemi bridge, and RAS+ audit', () => {
  assert.equal(fsBytes.length, FsFidelity.CANONICAL_FSAVERAGE5_METADATA.bytes);
  assert.equal(fsSha, FsFidelity.CANONICAL_FSAVERAGE5_METADATA.sha256);

  const res = FsFidelity.verifyFsaverage5Payload(fsPayload, { sha256: fsSha });
  assert.equal(res.ok, true);
  assert.equal(res.mesh_audit.n_vertices, 20484);
  assert.equal(res.mesh_audit.n_faces, 40960);
  assert.equal(res.mesh_audit.n_left, 10242);
  assert.equal(res.mesh_audit.n_right, 10242);
  assert.equal(res.mesh_audit.hemi_label_mismatch_count, 0);
  assert.equal(res.mesh_audit.degenerate_faces, 0);
  assert.equal(res.mesh_audit.cross_hemisphere_faces, 0);
  assert.ok(Math.abs(res.mesh_audit.left_mean_x_mm - (-29.551)) < 0.01);
  assert.ok(Math.abs(res.mesh_audit.right_mean_x_mm - 30.024) < 0.01);
  assert.equal(res.descriptor.anatomy_class, 'REFERENCE_TEMPLATE');
  assert.equal(res.descriptor.is_participant_scan, false);
  assert.equal(res.anatomical_registration_verified, false);
  assert.equal(res.governance.scientific_pass, false);
  assert.equal(res.governance.asankhata_firewall_intact, true);
});

test('public anatomical resource catalog records accurate licenses and non-overlay rules', () => {
  const api = FsFidelity.buildIntegrationApi();
  const cat = api.getPublicResourceCatalog();
  assert.ok(cat.fsaverage5_pial && cat.brain_glb_z_anatomy && cat.schaefer2018_100_7networks && cat.mni152_nlin_2009c_asym);
  for (const entry of Object.values(cat)) {
    assert.equal(entry.anatomy_class, 'REFERENCE_TEMPLATE');
    assert.equal(entry.compatible_with_overlay_without_transform, false);
    assert.ok(typeof entry.license === 'string' && entry.license.length > 0);
  }
});

test('rejects stale SHA-256, hemisphere label mismatch, X-sign swap, cross-hemisphere triangle, and display reflections', () => {
  const stale = FsFidelity.verifyFsaverage5Payload(fsPayload, { sha256: 'f'.repeat(64) });
  assert.equal(stale.ok, false);
  assert.equal(stale.abstention_code, 'STALE_ASSET_DIGEST');

  const badHemi = FsFidelity.verifyFsaverage5Payload(
    makeSyntheticTwoHemiPayload({ flipHemiBit: true }),
    { strictCanonicalCounts: false }
  );
  assert.equal(badHemi.ok, false);
  assert.equal(badHemi.abstention_code, 'HEMISPHERE_LABEL_MISMATCH');

  const swappedX = FsFidelity.verifyFsaverage5Payload(
    makeSyntheticTwoHemiPayload({ swapX: true }),
    { strictCanonicalCounts: false }
  );
  assert.equal(swappedX.ok, false);
  assert.equal(swappedX.abstention_code, 'HEMISPHERE_ORIENTATION_CONTRADICTION');

  const crossFace = FsFidelity.verifyFsaverage5Payload(
    makeSyntheticTwoHemiPayload({ crossBridge: true }),
    { strictCanonicalCounts: false }
  );
  assert.equal(crossFace.ok, false);
  assert.equal(crossFace.abstention_code, 'CROSS_HEMISPHERE_FACE_BRIDGE');

  const okRot = FsFidelity.validateDisplayRotationMatrix(FsFidelity.CANONICAL_RAS_TO_THREE_YUP);
  assert.equal(okRot.ok, true);
  assert.equal(okRot.determinant, 1);
  assert.equal(okRot.is_right_handed, true);
  assert.equal(okRot.is_display_rotation_only, true);
  assert.equal(okRot.anatomical_registration_verified, false);

  const mirrorRot = FsFidelity.validateDisplayRotationMatrix([
    -1, 0, 0, 0,
    0, 0, 1, 0,
    0, -1, 0, 0,
    0, 0, 0, 1,
  ]);
  assert.equal(mirrorRot.ok, false);
  assert.equal(mirrorRot.abstention_code, 'IMPROPER_DISPLAY_REFLECTION');
});

test('integration API rejects participant-vs-reference mixing and fsaverage5-to-brain.glb without transform', () => {
  const api = FsFidelity.buildIntegrationApi();
  const verifiedFs = api.verifyFsaverage5(fsPayload, { sha256: fsSha });
  assert.equal(verifiedFs.ok, true);

  const manifestData = JSON.parse(fs.readFileSync(path.join(STATIC_DIR, 'anatomy/manifest.json'), 'utf8'));
  const brainGlbRef = Provenance.buildBrainGlbReferenceDescriptor(manifestData).descriptor;

  // Reject unregistered fsaverage5 <-> brain.glb (missing registration & unspecified orientation)
  const crossRef = api.checkCompatibility({
    sourceAsset: verifiedFs.descriptor,
    targetAsset: brainGlbRef,
  });
  assert.equal(crossRef.ok, false);
  assert.equal(crossRef.abstention_code, 'UNREGISTERED_CROSS_TEMPLATE_OVERLAY');

  // Reject participant scan overlaid on fsaverage5 without explicit registrationContract
  const subj = {
    asset_id: 'syn-subj-001',
    anatomy_class: 'PARTICIPANT_SPECIFIC',
    subject_pseudonym_id: 'SYN-SUBJ-001',
    atlas_identity: { atlas_id: 'subj-native', atlas_version: 'v1', sha256: null },
    coordinate_frame: 'SUBJECT_NATIVE_T1W',
    units: 'mm',
    orientation: 'RAS+',
    license: 'SYNTHETIC-FIXTURE',
    attribution: 'Synthetic subject fixture.',
    hcp_derived_count: 0,
    synthetic_fixture: true,
    governance: api.getGovernanceEnvelope(),
  };
  const crossSubj = api.checkCompatibility({
    sourceAsset: subj,
    targetAsset: verifiedFs.descriptor,
  });
  assert.equal(crossSubj.ok, false);
  assert.equal(crossSubj.abstention_code, 'MISSING_SUBJECT_TEMPLATE_REGISTRATION');
});

test('only actual pinned bytes acquire the canonical identity', async () => {
  const structural = FsFidelity.verifyFsaverage5Payload(fsPayload, { sha256: fsSha });
  assert.equal(structural.descriptor.byte_identity_verified, false);
  assert.equal(structural.descriptor.atlas_identity.sha256, null);
  const verified = await FsFidelity.verifyFsaverage5Bytes(fsBytes);
  assert.equal(verified.ok, true);
  assert.equal(verified.descriptor.byte_identity_verified, true);
  assert.equal(verified.descriptor.atlas_identity.sha256, fsSha);
  const altered = Uint8Array.from(fsBytes);
  altered[0] ^= 1;
  assert.equal((await FsFidelity.verifyFsaverage5Bytes(altered)).abstention_code, 'STALE_ASSET_DIGEST');
  assert.equal((await FsFidelity.verifyFsaverage5Bytes(fsPayload)).ok, false);
  const api = FsFidelity.buildIntegrationApi();
  assert.equal(api.checkCompatibility({ sourceAsset: structural.descriptor, targetAsset: structural.descriptor }).abstention_code,
    'STALE_ASSET_DIGEST');
  assert.equal(api.checkCompatibility({ sourceAsset: verified.descriptor, targetAsset: verified.descriptor }).ok, true);
  assert.equal(api.checkCompatibility({ sourceAsset: { ...verified.descriptor }, targetAsset: verified.descriptor }).ok, false);
});

test('proper rotation alone cannot establish the display convention', () => {
  const identity = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];
  assert.equal(FsFidelity.validateDisplayRotationMatrix(identity).ok, true);
  assert.equal(FsFidelity.validateRasToThreeYUp(identity).ok, false);
  assert.equal(FsFidelity.validateRasToThreeYUp().ok, true);
  const translated = [...FsFidelity.CANONICAL_RAS_TO_THREE_YUP];
  translated[3] = 5;
  assert.equal(FsFidelity.validateDisplayRotationMatrix(translated).ok, false);
  const huge = [1e308,0,0,0, 0,1e308,0,0, 0,0,1e308,0, 0,0,0,1];
  assert.equal(FsFidelity.validateDisplayRotationMatrix(huge).ok, false);
});
