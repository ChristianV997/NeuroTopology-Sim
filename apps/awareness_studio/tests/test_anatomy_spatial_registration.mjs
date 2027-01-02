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
const ANATOMY_DIR = path.join(STATIC_DIR, 'anatomy');

const Provenance = require(path.join(STATIC_DIR, 'anatomy_asset_provenance.js'));
const Transforms = require(path.join(STATIC_DIR, 'anatomy_coordinate_transforms.js'));
const HierarchyLOD = require(path.join(STATIC_DIR, 'anatomy_hierarchy_lod.js'));
const Bridge = require(path.join(STATIC_DIR, 'anatomy_registration_bridge.js'));

const manifestBytes = fs.readFileSync(path.join(ANATOMY_DIR, 'manifest.json'));
const manifestData = JSON.parse(manifestBytes.toString('utf8'));
const brainGlbBytes = fs.readFileSync(path.join(ANATOMY_DIR, 'brain.glb'));

function sha256Hex(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function makeSpec(frame, units = 'mm', orientation = 'RAS+', atlas = null) {
  return {
    coordinate_frame: frame,
    units,
    orientation,
    atlas_identity: atlas || {
      atlas_id: `${frame.toLowerCase()}-synthetic`,
      atlas_version: 'v1.0.0',
      sha256: null,
    },
  };
}

function makeAsset(overrides = {}) {
  return {
    asset_id: 'synthetic-ref-mni',
    anatomy_class: Provenance.ANATOMY_CLASSES.REFERENCE_TEMPLATE,
    atlas_identity: {
      atlas_id: 'mni152nlin2009casym-synthetic',
      atlas_version: '2009c',
      sha256: null,
    },
    coordinate_frame: 'MNI152NLin2009cAsym',
    units: 'mm',
    orientation: 'RAS+',
    license: 'CC-BY-4.0',
    attribution: 'Synthetic test fixture (not empirical data).',
    hcp_derived_count: 0,
    synthetic_fixture: true,
    governance: Provenance.getGovernanceEnvelope(),
    ...overrides,
  };
}

test('real anatomy/manifest.json and brain.glb hashes match committed provenance', () => {
  assert.equal(
    sha256Hex(manifestBytes),
    Provenance.COMMITTED_BRAIN_GLB_METADATA.manifest_sha256
  );
  assert.equal(
    sha256Hex(brainGlbBytes),
    Provenance.COMMITTED_BRAIN_GLB_METADATA.brain_glb_sha256
  );
  assert.equal(
    brainGlbBytes.length,
    Provenance.COMMITTED_BRAIN_GLB_METADATA.brain_glb_bytes
  );

  const built = Provenance.buildBrainGlbReferenceDescriptor(manifestData);
  assert.equal(built.ok, true);
  assert.equal(built.descriptor.anatomy_class, 'REFERENCE_TEMPLATE');
  assert.equal(built.descriptor.is_participant_scan, false);
  assert.equal(built.descriptor.coordinate_frame, 'GLB_SCENE_LOCAL');
  assert.equal(built.descriptor.units, 'm');
  assert.equal(built.descriptor.orientation, 'UNSPECIFIED');
  assert.equal(built.descriptor.license, 'CC-BY-SA-4.0');
  assert.equal(built.descriptor.mesh_count, 373);
  assert.equal(built.descriptor.category_count, 11);
  assert.equal(built.descriptor.hcp_derived_count, 42);
  assert.equal(built.source_provenance.non_hcp_count, 331);
  assert.equal(built.source_provenance.by_source['Z-Anatomy / BodyParts3D'], 331);
  assert.equal(built.asset_metrics.brain_glb_triangles, 1041413);
  assert.equal(built.asset_metrics.brain_glb_vertices, 677991);
});

test('governance invariants cannot be overridden to pass scientific or clinical claims', () => {
  const gov = Bridge.getGovernanceEnvelope();
  assert.equal(gov.governance_status, 'HOLD / CONDITIONAL');
  assert.equal(gov.scientific_pass, false);
  assert.equal(gov.asankhata_firewall_intact, true);
  assert.equal(gov.diagnostic_mode, 'DIAGNOSTIC_FLOAT_ONLY');
  assert.equal(gov.clinical_claim_allowed, false);

  const badSci = Provenance.validateAnatomyAssetDescriptor(
    makeAsset({ governance: { ...gov, scientific_pass: true } })
  );
  assert.equal(badSci.ok, false);
  assert.equal(badSci.abstention_code, 'INVALID_GOVERNANCE_OVERRIDE');

  const badFirewall = Provenance.validateAnatomyAssetDescriptor(
    makeAsset({ governance: { ...gov, asankhata_firewall_intact: false } })
  );
  assert.equal(badFirewall.ok, false);
  assert.equal(badFirewall.abstention_code, 'INVALID_GOVERNANCE_OVERRIDE');

  const badClinical = Provenance.validateAnatomyAssetDescriptor(
    makeAsset({ governance: { ...gov, clinical_claim_allowed: true } })
  );
  assert.equal(badClinical.ok, false);
  assert.equal(badClinical.abstention_code, 'INVALID_GOVERNANCE_OVERRIDE');
});

test('reference vs participant-specific classification and pairing fail closed', () => {
  const badClass = Provenance.classifyAnatomySource('GUESS_TEMPLATE');
  assert.equal(badClass.ok, false);
  assert.equal(badClass.abstention_code, 'INVALID_ANATOMY_CLASS');

  const refAsset = makeAsset();
  const missingSubjId = Provenance.validateAnatomyAssetDescriptor(
    makeAsset({
      asset_id: 'syn-subj-01',
      anatomy_class: 'PARTICIPANT_SPECIFIC',
      coordinate_frame: 'SUBJECT_NATIVE_T1W',
    })
  );
  assert.equal(missingSubjId.ok, false);
  assert.equal(missingSubjId.abstention_code, 'INVALID_DESCRIPTOR');

  const subjAsset = makeAsset({
    asset_id: 'syn-subj-01',
    anatomy_class: 'PARTICIPANT_SPECIFIC',
    subject_pseudonym_id: 'SYN-SUBJ-001',
    coordinate_frame: 'SUBJECT_NATIVE_T1W',
  });
  const subjAsset2 = makeAsset({
    asset_id: 'syn-subj-02',
    anatomy_class: 'PARTICIPANT_SPECIFIC',
    subject_pseudonym_id: 'SYN-SUBJ-002',
    coordinate_frame: 'SUBJECT_NATIVE_T1W',
  });

  // Missing registration between participant and reference must abstain
  const unreg = Provenance.validateParticipantVsReferencePairing(subjAsset, refAsset);
  assert.equal(unreg.ok, false);
  assert.equal(unreg.abstention_code, 'MISSING_SUBJECT_TEMPLATE_REGISTRATION');

  // Different participants must abstain
  const crossSubj = Provenance.validateParticipantVsReferencePairing(subjAsset, subjAsset2);
  assert.equal(crossSubj.ok, false);
  assert.equal(crossSubj.abstention_code, 'MISSING_SUBJECT_TEMPLATE_REGISTRATION');

  // Wrong direction kind must abstain
  const wrongKind = Provenance.validateParticipantVsReferencePairing(subjAsset, refAsset, {
    kind: 'template_to_subject_registration',
    transform_id: 'tx-subj-to-mni-001',
    method: 'synthetic-affine-stub',
    source_asset_id: subjAsset.asset_id,
    target_asset_id: refAsset.asset_id,
  });
  assert.equal(wrongKind.ok, false);
  assert.equal(wrongKind.abstention_code, 'INVALID_REGISTRATION_CONTRACT');

  // Explicit subject_to_template_registration succeeds
  const regOk = Provenance.validateParticipantVsReferencePairing(subjAsset, refAsset, {
    kind: 'subject_to_template_registration',
    transform_id: 'tx-subj-to-mni-001',
    method: 'synthetic-affine-stub',
    source_asset_id: subjAsset.asset_id,
    target_asset_id: refAsset.asset_id,
  });
  assert.equal(regOk.ok, true);
  assert.equal(regOk.pairing_mode, 'REGISTERED_SUBJECT_TEMPLATE');
  assert.equal(regOk.requires_subject_template_registration, true);
});

test('never silently overlays MNI, MNI6, fsaverage, fsaverage5, or GLB coordinates', () => {
  const mni = makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+');
  const mni6 = makeSpec('MNI152NLin6Asym', 'mm', 'RAS+');
  const fsavg = makeSpec('fsaverage', 'mm', 'RAS+');
  const fsavg5 = makeSpec('fsaverage5', 'mm', 'RAS+');
  const glb = makeSpec('GLB_SCENE_LOCAL', 'm', 'RAS+');

  for (const [src, dst] of [
    [mni, mni6],
    [mni6, mni],
    [mni6, glb],
    [mni, fsavg],
    [fsavg, mni],
    [mni, glb],
    [glb, mni],
    [fsavg, glb],
    [glb, fsavg],
    [fsavg, fsavg5],
  ]) {
    const res = Transforms.validateSpatialOverlay(src, dst);
    assert.equal(res.ok, false, `Expected ${src.coordinate_frame} -> ${dst.coordinate_frame} to abstain`);
    assert.equal(res.abstention_code, 'MISSING_TRANSFORM_CROSS_FRAME');
  }

  // brain.glb default UNSPECIFIED orientation fails closed against MNI
  const ctx = Bridge.createAtlasRegistrationContext({ manifestData });
  assert.equal(ctx.ok, true);
  const vsGlb = ctx.validateOverlay(mni);
  assert.equal(vsGlb.ok, false);
  assert.equal(vsGlb.abstention_code, 'UNSUPPORTED_ORIENTATION');
});

test('rejects unit, orientation, direction, singular, and atlas-identity mismatches', () => {
  // Unit mismatch same frame
  const unitMismatch = Transforms.validateSpatialOverlay(
    makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+'),
    makeSpec('MNI152NLin2009cAsym', 'm', 'RAS+')
  );
  assert.equal(unitMismatch.ok, false);
  assert.equal(unitMismatch.abstention_code, 'UNIT_MISMATCH');

  // Orientation mismatch same frame
  const orientMismatch = Transforms.validateSpatialOverlay(
    makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+'),
    makeSpec('MNI152NLin2009cAsym', 'mm', 'LPS+')
  );
  assert.equal(orientMismatch.ok, false);
  assert.equal(orientMismatch.abstention_code, 'ORIENTATION_MISMATCH');

  // Atlas identity mismatch same frame
  const atlasMismatch = Transforms.validateSpatialOverlay(
    makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+', {
      atlas_id: 'mni-a',
      atlas_version: 'v1',
    }),
    makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+', {
      atlas_id: 'mni-b',
      atlas_version: 'v1',
    })
  );
  assert.equal(atlasMismatch.ok, false);
  assert.equal(atlasMismatch.abstention_code, 'ATLAS_IDENTITY_MISMATCH');

  // Singular matrix rejected
  const mni = makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+');
  const fsavg = makeSpec('fsaverage', 'mm', 'RAS+');
  const singular = Transforms.validateSpatialOverlay(mni, fsavg, {
    transform_id: 'tx-singular',
    source_frame: 'MNI152NLin2009cAsym',
    target_frame: 'fsaverage',
    source_units: 'mm',
    target_units: 'mm',
    source_orientation: 'RAS+',
    target_orientation: 'RAS+',
    direction: 'forward',
    source_atlas_identity: mni.atlas_identity,
    target_atlas_identity: fsavg.atlas_identity,
    matrix: [
      1, 0, 0, 0,
      2, 0, 0, 0,
      0, 0, 1, 0,
      0, 0, 0, 1,
    ],
  });
  assert.equal(singular.ok, false);
  assert.equal(singular.abstention_code, 'SINGULAR_TRANSFORM');

  // Wrong direction (declared inverse but endpoints not reversed)
  const wrongDir = Transforms.validateSpatialOverlay(mni, fsavg, {
    transform_id: 'tx-wrong-dir',
    source_frame: 'MNI152NLin2009cAsym',
    target_frame: 'fsaverage',
    source_units: 'mm',
    target_units: 'mm',
    source_orientation: 'RAS+',
    target_orientation: 'RAS+',
    direction: 'inverse',
    source_atlas_identity: mni.atlas_identity,
    target_atlas_identity: fsavg.atlas_identity,
    matrix: [
      1, 0, 0, 5,
      0, 1, 0, -3,
      0, 0, 1, 2,
      0, 0, 0, 1,
    ],
  });
  assert.equal(wrongDir.ok, false);
  assert.equal(wrongDir.abstention_code, 'DIRECTION_MISMATCH');

  // Transform atlas digest mismatch
  const mniWithHash = makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+', {
    atlas_id: 'mni-hash',
    atlas_version: '2009c',
    sha256: 'a'.repeat(64),
  });
  const badHashTx = Transforms.validateSpatialOverlay(mniWithHash, fsavg, {
    transform_id: 'tx-bad-hash',
    source_frame: 'MNI152NLin2009cAsym',
    target_frame: 'fsaverage',
    source_units: 'mm',
    target_units: 'mm',
    source_orientation: 'RAS+',
    target_orientation: 'RAS+',
    direction: 'forward',
    source_atlas_identity: {
      atlas_id: 'mni-hash',
      atlas_version: '2009c',
      sha256: 'b'.repeat(64),
    },
    target_atlas_identity: fsavg.atlas_identity,
    matrix: [
      1, 0, 0, 0,
      0, 1, 0, 0,
      0, 0, 1, 0,
      0, 0, 0, 1,
    ],
  });
  assert.equal(badHashTx.ok, false);
  assert.equal(badHashTx.abstention_code, 'TRANSFORM_ATLAS_MISMATCH');

  // Invalid homogeneous bottom row
  const badBottom = Transforms.invertAffine4x4([
    1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0.5, 1,
  ]);
  assert.equal(badBottom.ok, false);
  assert.equal(badBottom.abstention_code, 'INVALID_AFFINE_MATRIX');
});

test('explicit 4x4 forward and inverse affine transforms round-trip below 1e-9', () => {
  const mni = makeSpec('MNI152NLin2009cAsym', 'mm', 'RAS+');
  const glb = makeSpec('GLB_SCENE_LOCAL', 'm', 'LPS+');
  // Rotation + scale (mm -> m with LPS flip) + translation (synthetic)
  const forwardMatrix = [
    [-0.001, 0.0002, 0, 0.015],
    [-0.0002, -0.001, 0, 1.55],
    [0, 0, 0.001, -0.02],
    [0, 0, 0, 1],
  ];
  const txForward = {
    transform_id: 'tx-syn-mni-to-glb',
    source_frame: 'MNI152NLin2009cAsym',
    target_frame: 'GLB_SCENE_LOCAL',
    source_units: 'mm',
    target_units: 'm',
    source_orientation: 'RAS+',
    target_orientation: 'LPS+',
    direction: 'forward',
    source_atlas_identity: mni.atlas_identity,
    target_atlas_identity: glb.atlas_identity,
    matrix: forwardMatrix,
  };

  const pts = [
    [0, 0, 0],
    [-42.5, 18.25, 31.75],
    [54.1, -60.3, 12.0],
  ];
  const fwdRes = Transforms.transformPointCloud(pts, mni, glb, txForward);
  assert.equal(fwdRes.ok, true);
  assert.equal(fwdRes.overlay_mode, 'EXPLICIT_AFFINE_TRANSFORM');
  assert.equal(fwdRes.applied_direction, 'forward');
  assert.equal(fwdRes.point_count, 3);
  assert.ok(fwdRes.roundtrip_max_error < 1e-9, `roundtrip error too high: ${fwdRes.roundtrip_max_error}`);

  // Apply the exact same matrix declared as direction: "inverse" in reverse (glb -> mni)
  const txInverse = { ...txForward, direction: 'inverse' };
  const revRes = Transforms.transformPointCloud(fwdRes.points, glb, mni, txInverse);
  assert.equal(revRes.ok, true);
  assert.equal(revRes.applied_direction, 'inverse');
  assert.ok(revRes.roundtrip_max_error < 1e-9);
  for (let i = 0; i < pts.length; i += 1) {
    for (let j = 0; j < 3; j += 1) {
      assert.ok(Math.abs(revRes.points[i][j] - pts[i][j]) < 1e-9);
    }
  }
});

test('hierarchy builder normalizes median->midline and selects structures deterministically', () => {
  const index = HierarchyLOD.buildHierarchyIndex(manifestData);
  assert.equal(index.ok, true);
  assert.equal(index.node_count, 373);
  assert.equal(index.core_count, 261);
  assert.equal(index.hcp_derived_count, 42);
  assert.equal(index.category_count, 11);
  assert.ok(index.hemisphere_counts.left > 0);
  assert.ok(index.hemisphere_counts.right > 0);
  assert.ok(index.hemisphere_counts.midline > 0);
  assert.equal(index.hemisphere_counts.median, undefined);
  assert.equal(
    index.hemisphere_counts.left +
      index.hemisphere_counts.right +
      index.hemisphere_counts.midline,
    373
  );

  // Check selection by normalized hemisphere ("midline" matches committed "median")
  const midline = HierarchyLOD.selectStructures(index, { hemisphere: 'midline' });
  const medianAlias = HierarchyLOD.selectStructures(index, { hemisphere: 'median' });
  assert.equal(midline.ok, true);
  assert.deepEqual(midline.ids, medianAlias.ids);
  assert.ok(midline.count > 0);
  assert.ok(midline.structures.every((s) => s.side === 'median' && s.hemisphere === 'midline'));

  // Left cortex core only
  const leftCortexCore = HierarchyLOD.selectStructures(index, {
    category: 'cortex',
    hemisphere: 'left',
    coreOnly: true,
  });
  assert.equal(leftCortexCore.ok, true);
  assert.ok(leftCortexCore.count > 0);
  assert.ok(
    leftCortexCore.structures.every(
      (s) => s.category === 'cortex' && s.hemisphere === 'left' && s.core === true
    )
  );
  // Strictly ascending IDs (deterministic)
  for (let i = 1; i < leftCortexCore.ids.length; i += 1) {
    assert.ok(leftCortexCore.ids[i] > leftCortexCore.ids[i - 1]);
  }

  // HCP-derived selection yields exact 42 meshes
  const hcp = HierarchyLOD.selectStructures(index, { hcpOnly: true });
  assert.equal(hcp.ok, true);
  assert.equal(hcp.count, 42);

  // TA2 term index works
  const thalamus = HierarchyLOD.selectStructures(index, { ta2Term: 'Cerebellum' });
  assert.equal(thalamus.ok, true);
  assert.ok(thalamus.count > 0);
});

test('LOD tier budgets, deterministic truncation, exact glTF override, and perf measurement', () => {
  const ctx = Bridge.createAtlasRegistrationContext({ manifestData });
  assert.equal(ctx.ok, true);

  const coarse = ctx.planLOD({ tier: 'coarse' });
  assert.equal(coarse.ok, true);
  assert.equal(coarse.loaded_mesh_count, 120);
  assert.equal(coarse.deferred_mesh_count, 253);
  assert.ok(coarse.estimated_triangles <= 60000);
  assert.equal(coarse.triangle_count_source, 'heuristic_estimate_no_gltf_parsed');
  assert.equal(coarse.truncated_by_budget, true);

  // Repeat call must be identical (deterministic)
  const coarse2 = ctx.planLOD({ tier: 'coarse' });
  assert.deepEqual(coarse.loaded_ids, coarse2.loaded_ids);

  const medium = ctx.planLOD({ tier: 'medium' });
  assert.equal(medium.ok, true);
  assert.equal(medium.loaded_mesh_count, 270);
  assert.equal(medium.deferred_mesh_count, 103);
  assert.ok(medium.estimated_triangles <= 160000);

  const fine = ctx.planLOD({ tier: 'fine' });
  assert.equal(fine.ok, true);
  assert.equal(fine.loaded_mesh_count, 373);
  assert.equal(fine.deferred_mesh_count, 0);
  assert.equal(fine.coverage_ratio, 1);

  // Explicit tight triangle budget forces truncation with caller-supplied glTF stats
  const meshStatsById = {};
  for (const s of ctx.hierarchy.structures) {
    meshStatsById[s.id] = { triangles: 3000, vertices: 1800 };
  }
  const tight = ctx.planLOD({
    tier: 'fine',
    maxTriangles: 15000,
    meshStatsById,
  });
  assert.equal(tight.ok, true);
  assert.equal(tight.loaded_mesh_count, 5);
  assert.equal(tight.estimated_triangles, 15000);
  assert.equal(tight.triangle_count_source, 'caller_supplied_gltf_stats');
  assert.equal(tight.truncated_by_budget, true);

  // Unsupported tier abstains cleanly
  const badTier = ctx.planLOD({ tier: 'ultra' });
  assert.equal(badTier.ok, false);
  assert.equal(badTier.abstention_code, 'UNSUPPORTED_LOD_TIER');

  // Performance measurement output contract
  const perf = ctx.measurePerformance({ iterations: 4 });
  assert.equal(perf.ok, true);
  assert.equal(perf.measurement_scope, 'cpu_selection_and_lod_planning_only_not_gpu_fps');
  assert.equal(perf.tiers.length, 3);
  for (const row of perf.tiers) {
    assert.equal(row.iterations, 4);
    assert.ok(typeof row.mean_elapsed_ms === 'number' && row.mean_elapsed_ms >= 0);
    assert.ok(row.coverage_ratio >= 0 && row.coverage_ratio <= 1);
  }
});

test('bridge validateAssetOverlay enforces both pairing and coordinate transforms together', () => {
  const refTarget = makeAsset({
    asset_id: 'target-mni',
    coordinate_frame: 'MNI152NLin2009cAsym',
    units: 'mm',
    orientation: 'RAS+',
  });
  const subjSource = makeAsset({
    asset_id: 'source-subj-01',
    anatomy_class: 'PARTICIPANT_SPECIFIC',
    subject_pseudonym_id: 'SYN-01',
    coordinate_frame: 'SUBJECT_NATIVE_T1W',
    units: 'mm',
    orientation: 'LPS+',
  });
  const ctx = Bridge.createAtlasRegistrationContext({ targetAsset: refTarget });
  assert.equal(ctx.ok, true);

  // Fails when registration contract missing
  const noReg = ctx.validateAssetOverlay(subjSource, null, null);
  assert.equal(noReg.ok, false);
  assert.equal(noReg.abstention_code, 'MISSING_SUBJECT_TEMPLATE_REGISTRATION');

  const regContract = {
    kind: 'subject_to_template_registration',
    transform_id: 'tx-syn-01-mni',
    method: 'synthetic-rigid-test',
    source_asset_id: subjSource.asset_id,
    target_asset_id: refTarget.asset_id,
  };
  // Fails when pairing is present but coordinate transform is missing
  const noTx = ctx.validateAssetOverlay(subjSource, null, regContract);
  assert.equal(noTx.ok, false);
  assert.equal(noTx.abstention_code, 'MISSING_TRANSFORM_CROSS_FRAME');

  // Succeeds when both pairing and valid 4x4 affine transform are supplied
  const txContract = {
    transform_id: 'tx-syn-01-mni',
    source_frame: 'SUBJECT_NATIVE_T1W',
    target_frame: 'MNI152NLin2009cAsym',
    source_units: 'mm',
    target_units: 'mm',
    source_orientation: 'LPS+',
    target_orientation: 'RAS+',
    direction: 'forward',
    source_atlas_identity: subjSource.atlas_identity,
    target_atlas_identity: refTarget.atlas_identity,
    matrix: [
      -1, 0, 0, 1,
      0, -1, 0, 2,
      0, 0, 1, 3,
      0, 0, 0, 1,
    ],
  };
  const bothOk = ctx.validateAssetOverlay(subjSource, txContract, regContract);
  assert.equal(bothOk.ok, true);
  assert.equal(bothOk.pairing.pairing_mode, 'REGISTERED_SUBJECT_TEMPLATE');
  assert.equal(bothOk.overlay.overlay_mode, 'EXPLICIT_AFFINE_TRANSFORM');

  // Without manifestData, selectStructures/planLOD abstain explicitly
  assert.equal(ctx.selectStructures({}).ok, false);
  assert.equal(ctx.selectStructures({}).abstention_code, 'MANIFEST_NOT_LOADED');
  assert.equal(ctx.planLOD({ tier: 'coarse' }).abstention_code, 'MANIFEST_NOT_LOADED');
});

test('fallback { structures } schema is accepted and invalid manifest abstains cleanly', () => {
  const synth = {
    categories: { cortex: { label: 'Cortex', count: 1 } },
    structures: [
      {
        id: 1,
        name: 'Precentral gyrus.l',
        label: 'Precentral gyrus',
        category: 'cortex',
        side: 'left',
        region: 'Frontal lobe',
        core: true,
        ta2: ['Frontal lobe'],
        source: 'synthetic-fixture',
      },
    ],
  };
  const idx = HierarchyLOD.buildHierarchyIndex(synth);
  assert.equal(idx.ok, true);
  assert.equal(idx.node_count, 1);
  assert.equal(idx.hcp_derived_count, 0);

  const bad = HierarchyLOD.buildHierarchyIndex({ categories: {} });
  assert.equal(bad.ok, false);
  assert.equal(bad.abstention_code, 'MANIFEST_SCHEMA_INVALID');
});
