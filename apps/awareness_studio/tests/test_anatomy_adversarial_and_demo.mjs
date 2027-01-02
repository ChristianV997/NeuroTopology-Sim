import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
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
const Demo = require(path.join(STATIC_DIR, 'anatomy_workstation_demo.js'));

const manifestData = JSON.parse(fs.readFileSync(path.join(ANATOMY_DIR, 'manifest.json'), 'utf8'));
const brainGlbBuffer = fs.readFileSync(path.join(ANATOMY_DIR, 'brain.glb'));

const SHA_A = 'a'.repeat(64);
const SHA_B = 'b'.repeat(64);
const SHA_STALE = 'f'.repeat(64);

function makeBoundAsset(overrides = {}) {
  return {
    asset_id: 'syn-mni6-src',
    anatomy_class: Provenance.ANATOMY_CLASSES.REFERENCE_TEMPLATE,
    atlas_identity: {
      atlas_id: 'Schaefer2018_100Parcels_7Networks',
      atlas_version: 'ds006644-ses-02',
      sha256: SHA_A,
    },
    coordinate_frame: 'MNI152NLin6Asym',
    units: 'mm',
    orientation: 'RAS+',
    license: 'CC-BY-4.0',
    attribution: 'Synthetic test fixture.',
    hcp_derived_count: 0,
    synthetic_fixture: true,
    governance: Provenance.getGovernanceEnvelope(),
    ...overrides,
  };
}

function makeTransform(src, dst, overrides = {}) {
  return {
    transform_id: 'tx-syn-bound-001',
    transform_model: 'affine_4x4',
    source_frame: src.coordinate_frame,
    target_frame: dst.coordinate_frame,
    source_units: src.units,
    target_units: dst.units,
    source_orientation: src.orientation,
    target_orientation: dst.orientation,
    direction: 'forward',
    source_atlas_identity: src.atlas_identity,
    target_atlas_identity: dst.atlas_identity,
    matrix: [
      -0.001, 0, 0, 0.01,
      0, -0.001, 0, 1.55,
      0, 0, 0.001, -0.02,
      0, 0, 0, 1,
    ],
    ...overrides,
  };
}

function makeRegistrationContract(src, dst, tx, overrides = {}) {
  return {
    contract_id: 'reg-contract-001',
    source_asset_id: src.asset_id,
    target_asset_id: dst.asset_id,
    source_asset_sha256: src.atlas_identity.sha256,
    target_asset_sha256: dst.atlas_identity.sha256,
    transform_id: tx.transform_id,
    transform_model: 'affine_4x4',
    provenance: {
      method: 'synthetic-affine-test',
      software: 'nts-unit-test',
      created_at: '2026-12-31T00:00:00Z',
      verified_by: 'offline-test-harness',
    },
    validity: {
      status: 'VALID',
      expires_at: '2028-01-01T00:00:00Z',
    },
    ...overrides,
  };
}

test('real brain.glb binary parsing and coordinate-semantics audit match empirical axes', () => {
  const audit = HierarchyLOD.auditGlbAndManifestSemantics(brainGlbBuffer, manifestData);
  assert.equal(audit.ok, true);
  assert.equal(audit.alignment_ok, true);
  assert.equal(audit.manifest_count, 373);
  assert.equal(audit.glb_node_count, 373);
  assert.equal(audit.glb_mesh_count, 373);
  assert.equal(audit.nodes_with_transform, 0);
  assert.equal(audit.nodes_with_children, 0);
  assert.equal(audit.nodes_without_bx_id, 0);
  assert.equal(audit.non_indexed_primitives, 0);
  assert.deepEqual(audit.duplicate_manifest_ids, []);
  assert.deepEqual(audit.duplicate_glb_ids, []);
  assert.deepEqual(audit.missing_in_glb, []);
  assert.deepEqual(audit.unmatched_in_manifest, []);
  assert.equal(audit.total_triangles, 1041413);
  assert.equal(audit.total_vertices, 677991);
  assert.equal(audit.min_triangles, 58);
  assert.equal(audit.max_triangles, 56192);
  assert.equal(audit.inferred_scene_axes, 'GLTF_Y_UP_LSA_SCENE_LOCAL');
  assert.equal(audit.registration_inferred, false);
  assert.ok(audit.axis_means.left_mean_x_m > 0);
  assert.ok(audit.axis_means.right_mean_x_m < 0);
  assert.ok(audit.axis_means.frontal_mean_z_m > audit.axis_means.occipital_mean_z_m);
  assert.ok(audit.axis_means.frontal_mean_y_m > audit.axis_means.brainstem_mean_y_m);

  const catSum = Object.values(audit.category_triangles).reduce((a, b) => a + b, 0);
  assert.equal(catSum, 1041413);
  assert.equal(audit.category_triangles.cortex, 113066);
  assert.equal(audit.category_triangles.cerebellum, 150509);
  assert.equal(audit.category_triangles.cranial_nerves, 259736);
  assert.equal(audit.category_triangles.arteries, 259582);

  // Corrupted GLB header rejected
  const badMagic = Buffer.from('NOPE' + '0'.repeat(32));
  const badHeader = HierarchyLOD.parseGlbMeshStats(badMagic);
  assert.equal(badHeader.ok, false);
  assert.equal(badHeader.abstention_code, 'INVALID_GLB_HEADER');
});

test('never infers registration from matching labels or units across distinct frames', () => {
  const sameAtlasLabel = {
    atlas_id: 'shared-label-only',
    atlas_version: 'v1',
    sha256: null,
  };
  const mni6 = {
    coordinate_frame: 'MNI152NLin6Asym',
    units: 'mm',
    orientation: 'RAS+',
    atlas_identity: sameAtlasLabel,
  };
  const mni2009 = {
    coordinate_frame: 'MNI152NLin2009cAsym',
    units: 'mm',
    orientation: 'RAS+',
    atlas_identity: sameAtlasLabel,
  };
  const res = Transforms.validateSpatialOverlay(mni6, mni2009);
  assert.equal(res.ok, false);
  assert.equal(res.abstention_code, 'MISSING_TRANSFORM_CROSS_FRAME');
  assert.match(res.reason, /matching labels or units do not imply registration/i);
});

test('adversarial transform failures: wrong direction, unit/orientation mismatch, singular, NaN/Inf, bottom row', () => {
  const src = makeBoundAsset();
  const dst = makeBoundAsset({
    asset_id: 'syn-glb-dst',
    atlas_identity: { atlas_id: 'syn-glb', atlas_version: 'v1', sha256: SHA_B },
    coordinate_frame: 'GLB_SCENE_LOCAL',
    units: 'm',
    orientation: 'LPS+',
  });

  // Wrong direction
  const wrongDir = Transforms.validateSpatialOverlay(
    src,
    dst,
    makeTransform(src, dst, { direction: 'inverse' })
  );
  assert.equal(wrongDir.ok, false);
  assert.equal(wrongDir.abstention_code, 'DIRECTION_MISMATCH');

  // Unit mismatch inside transform contract (internally consistent mm -> mm matrix, mismatched vs target m)
  const unitBad = Transforms.validateSpatialOverlay(
    src,
    dst,
    makeTransform(src, dst, {
      target_units: 'mm',
      matrix: [
        -1, 0, 0, 0.01,
        0, -1, 0, 1.55,
        0, 0, 1, -0.02,
        0, 0, 0, 1,
      ],
    })
  );
  assert.equal(unitBad.ok, false);
  assert.equal(unitBad.abstention_code, 'TRANSFORM_UNIT_MISMATCH');

  // Orientation mismatch inside transform contract (internally consistent RAS+ -> RAS+ matrix, mismatched vs target LPS+)
  const orientBad = Transforms.validateSpatialOverlay(
    src,
    dst,
    makeTransform(src, dst, {
      target_orientation: 'RAS+',
      matrix: [
        0.001, 0, 0, 0.01,
        0, 0.001, 0, 1.55,
        0, 0, 0.001, -0.02,
        0, 0, 0, 1,
      ],
    })
  );
  assert.equal(orientBad.ok, false);
  assert.equal(orientBad.abstention_code, 'TRANSFORM_ORIENTATION_MISMATCH');

  // Near-singular matrix (det <= 1e-12)
  const nearSingular = Transforms.invertAffine4x4([
    1e-5, 0, 0, 0,
    0, 1e-5, 0, 0,
    0, 0, 1e-5, 0,
    0, 0, 0, 1,
  ]);
  assert.equal(nearSingular.ok, false);
  assert.equal(nearSingular.abstention_code, 'SINGULAR_TRANSFORM');

  // NaN / Infinity rejected
  const nanMat = Transforms.invertAffine4x4([
    NaN, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1,
  ]);
  assert.equal(nanMat.ok, false);
  assert.equal(nanMat.abstention_code, 'INVALID_AFFINE_MATRIX');

  const infMat = Transforms.invertAffine4x4([
    1, 0, 0, Infinity,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1,
  ]);
  assert.equal(infMat.ok, false);
  assert.equal(infMat.abstention_code, 'INVALID_AFFINE_MATRIX');

  // Non-affine bottom row rejected
  const projective = Transforms.invertAffine4x4([
    1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0.1, 0, 0, 1,
  ]);
  assert.equal(projective.ok, false);
  assert.equal(projective.abstention_code, 'INVALID_AFFINE_MATRIX');
});

test('adversarial nonlinear warp rejection', () => {
  const src = makeBoundAsset();
  const dst = makeBoundAsset({
    asset_id: 'syn-glb-dst',
    atlas_identity: { atlas_id: 'syn-glb', atlas_version: 'v1', sha256: SHA_B },
    coordinate_frame: 'GLB_SCENE_LOCAL',
    units: 'm',
    orientation: 'LPS+',
  });

  for (const patch of [
    { transform_model: 'syn' },
    { transform_model: 'bspline' },
    { warp_type: 'displacement_field' },
    { warp_type: 'spherical_surface' },
    { is_nonlinear: true },
    { nonlinear_field: { uri: 'warp.nii.gz' } },
  ]) {
    const tx = makeTransform(src, dst, patch);
    const res = Transforms.validateTransformContract(tx);
    assert.equal(res.ok, false, `Expected nonlinear patch ${JSON.stringify(patch)} to fail`);
    assert.equal(res.abstention_code, 'UNSUPPORTED_NONLINEAR_WARP');
  }
});

test('registration contract binding rejects stale digest, expired, revoked, missing provenance, and accepts valid binding', () => {
  const src = makeBoundAsset();
  const dst = makeBoundAsset({
    asset_id: 'syn-glb-dst',
    atlas_identity: { atlas_id: 'syn-glb', atlas_version: 'v1', sha256: SHA_B },
    coordinate_frame: 'GLB_SCENE_LOCAL',
    units: 'm',
    orientation: 'LPS+',
  });
  const tx = makeTransform(src, dst);
  const validReg = makeRegistrationContract(src, dst, tx);

  // Stale source digest in provenance helper
  const staleCheck = Provenance.verifyAssetDigest(SHA_STALE, SHA_A, 'brain.glb');
  assert.equal(staleCheck.ok, false);
  assert.equal(staleCheck.abstention_code, 'STALE_ASSET_DIGEST');

  // Stale source digest in contract
  const staleSrc = Transforms.validateRegistrationContract(
    makeRegistrationContract(src, dst, tx, { source_asset_sha256: SHA_STALE }),
    { sourceAsset: src, targetAsset: dst, transformContract: tx, evaluationTimeIso: '2027-01-01T00:00:00Z' }
  );
  assert.equal(staleSrc.ok, false);
  assert.equal(staleSrc.abstention_code, 'STALE_ASSET_DIGEST');

  // Stale target digest against caller expectation
  const staleTarget = Transforms.validateRegistrationContract(validReg, {
    sourceAsset: src,
    targetAsset: dst,
    transformContract: tx,
    evaluationTimeIso: '2027-01-01T00:00:00Z',
    expectedTargetSha256: SHA_STALE,
  });
  assert.equal(staleTarget.ok, false);
  assert.equal(staleTarget.abstention_code, 'STALE_ASSET_DIGEST');

  // Expired contract
  const expired = Transforms.validateRegistrationContract(
    makeRegistrationContract(src, dst, tx, {
      validity: { status: 'VALID', expires_at: '2026-06-01T00:00:00Z' },
    }),
    { sourceAsset: src, targetAsset: dst, transformContract: tx, evaluationTimeIso: '2027-01-01T00:00:00Z' }
  );
  assert.equal(expired.ok, false);
  assert.equal(expired.abstention_code, 'EXPIRED_REGISTRATION_CONTRACT');

  // Revoked / unverified status
  const revoked = Transforms.validateRegistrationContract(
    makeRegistrationContract(src, dst, tx, {
      validity: { status: 'REVOKED', expires_at: '2028-01-01T00:00:00Z' },
    }),
    { sourceAsset: src, targetAsset: dst, transformContract: tx, evaluationTimeIso: '2027-01-01T00:00:00Z' }
  );
  assert.equal(revoked.ok, false);
  assert.equal(revoked.abstention_code, 'INVALID_REGISTRATION_STATUS');

  // Missing provenance
  const noProv = Transforms.validateRegistrationContract(
    makeRegistrationContract(src, dst, tx, {
      provenance: { method: 'affine', software: '', created_at: '2026-12-31T00:00:00Z', verified_by: 'qa' },
    }),
    { sourceAsset: src, targetAsset: dst, transformContract: tx, evaluationTimeIso: '2027-01-01T00:00:00Z' }
  );
  assert.equal(noProv.ok, false);
  assert.equal(noProv.abstention_code, 'MISSING_REGISTRATION_PROVENANCE');

  // Valid full binding via bridge
  const ctx = Bridge.createAtlasRegistrationContext({ targetAsset: dst });
  assert.equal(ctx.ok, true);
  const okBinding = ctx.validateRegistrationBinding({
    sourceAsset: src,
    registrationContract: validReg,
    transformContract: tx,
    evaluationTimeIso: '2027-01-01T00:00:00Z',
    expectedSourceSha256: SHA_A,
    expectedTargetSha256: SHA_B,
  });
  assert.equal(okBinding.ok, true);
  assert.equal(okBinding.binding.transform_model, 'affine_4x4');
  assert.equal(okBinding.banner.allow_overlay, true);
  assert.equal(okBinding.banner.namespace, 'nts-atlas');
});

test('duplicate structure IDs fail closed in manifest provenance, hierarchy index, and GLB parser', () => {
  const dupManifest = {
    categories: { cortex: { label: 'Cortex', count: 2 } },
    nodes: [
      { id: 7, name: 'Gyrus A.l', label: 'Gyrus A', category: 'cortex', side: 'left', region: 'Frontal lobe', core: true, ta2: [], source: 'Z-Anatomy / BodyParts3D' },
      { id: 7, name: 'Gyrus B.r', label: 'Gyrus B', category: 'cortex', side: 'right', region: 'Frontal lobe', core: true, ta2: [], source: 'Z-Anatomy / BodyParts3D' },
    ],
  };

  const dupProv = Provenance.countSourceProvenance(dupManifest);
  assert.equal(dupProv.ok, false);
  assert.equal(dupProv.abstention_code, 'DUPLICATE_STRUCTURE_ID');
  assert.deepEqual(dupProv.details.duplicate_ids, [7]);

  const dupHier = HierarchyLOD.buildHierarchyIndex(dupManifest);
  assert.equal(dupHier.ok, false);
  assert.equal(dupHier.abstention_code, 'DUPLICATE_STRUCTURE_ID');

  const dupGlbJson = {
    nodes: [
      { name: 'NodeA', mesh: 0, extras: { bx_id: 42 } },
      { name: 'NodeB', mesh: 0, extras: { bx_id: 42 } },
    ],
    meshes: [{ primitives: [] }],
    accessors: [],
  };
  const dupGlb = HierarchyLOD.parseGlbMeshStats(dupGlbJson);
  assert.equal(dupGlb.ok, false);
  assert.equal(dupGlb.abstention_code, 'DUPLICATE_GLB_NODE_ID');
  assert.deepEqual(dupGlb.details.duplicate_ids, [42]);
});

test('LOD budget exhaustion and real-GLB triangle stats prevent overruns and label CPU scope honestly', () => {
  const ctx = Bridge.createAtlasRegistrationContext({
    manifestData,
    glbBuffer: brainGlbBuffer,
  });
  assert.equal(ctx.ok, true);

  // Zero budgets
  const zeroMeshes = ctx.planLOD({ tier: 'coarse', maxMeshes: 0 });
  assert.equal(zeroMeshes.ok, true);
  assert.equal(zeroMeshes.loaded_mesh_count, 0);
  assert.equal(zeroMeshes.budget_exhausted, true);
  assert.equal(zeroMeshes.exhaustion_reason, 'zero_budget');

  const zeroTris = ctx.planLOD({ tier: 'fine', maxTriangles: 0 });
  assert.equal(zeroTris.ok, true);
  assert.equal(zeroTris.loaded_mesh_count, 0);
  assert.equal(zeroTris.budget_exhausted, true);
  assert.equal(zeroTris.exhaustion_reason, 'zero_budget');

  // Tight cap below largest mesh (56,192 tris) never exceeds budget
  const tightReal = ctx.planLOD({ tier: 'fine', maxTriangles: 50000 });
  assert.equal(tightReal.ok, true);
  assert.equal(tightReal.triangle_count_source, 'parsed_glb_mesh_stats');
  assert.equal(tightReal.is_heuristic_budget, false);
  assert.equal(tightReal.budget_exhausted, true);
  assert.ok(tightReal.estimated_triangles <= 50000);
  assert.ok(tightReal.skipped_oversized_ids.length > 0);
  assert.ok(['triangle_budget', 'mesh_and_triangle_budget'].includes(tightReal.exhaustion_reason));

  // Heuristic fallback when GLB not provided explicitly labels is_heuristic_budget=true
  const noGlbCtx = Bridge.createAtlasRegistrationContext({ manifestData });
  const heuristicPlan = noGlbCtx.planLOD({ tier: 'coarse' });
  assert.equal(heuristicPlan.is_heuristic_budget, true);
  assert.equal(heuristicPlan.triangle_count_source, 'heuristic_estimate_no_gltf_parsed');

  // CPU-only timing never claims GPU FPS
  const perf = ctx.measurePerformance({ iterations: 2 });
  assert.equal(perf.ok, true);
  assert.equal(perf.gpu_fps_measured, false);
  for (const row of perf.tiers) {
    assert.equal(row.gpu_fps_measured, false);
    assert.equal(row.triangle_count_source, 'parsed_glb_mesh_stats');
    assert.equal(row.is_heuristic_budget, false);
  }
});

test('structure inspection highlights bilateral partner, related structures, and HCP vs Z-Anatomy licensing', () => {
  const ctx = Bridge.createAtlasRegistrationContext({
    manifestData,
    glbBuffer: brainGlbBuffer,
  });
  assert.equal(ctx.ok, true);

  const leftCortex = ctx.selectStructures({ category: 'cortex', hemisphere: 'left', coreOnly: true });
  assert.ok(leftCortex.count > 0);
  const sampleZ = ctx.inspectStructure(leftCortex.ids[0]);
  assert.equal(sampleZ.ok, true);
  assert.equal(sampleZ.provenance_license.is_hcp_derived, false);
  assert.equal(sampleZ.provenance_license.license, 'CC-BY-SA-4.0');
  assert.equal(sampleZ.provenance_license.is_reference_anatomy_only, true);
  assert.equal(sampleZ.provenance_license.is_individual_anatomy, false);
  assert.ok(sampleZ.glb_stats && sampleZ.glb_stats.triangles > 0);
  assert.ok(sampleZ.related.same_region_count > 0);
  // Generic root terms must be filtered out
  assert.ok(!sampleZ.related.shared_ta2_terms.includes('Scene Collection'));
  assert.ok(!sampleZ.related.shared_ta2_terms.includes('Bonus collection'));

  const hcp = ctx.selectStructures({ hcpOnly: true });
  assert.equal(hcp.count, 42);
  const sampleHcp = ctx.inspectStructure(hcp.ids[0]);
  assert.equal(sampleHcp.ok, true);
  assert.equal(sampleHcp.provenance_license.is_hcp_derived, true);
  assert.equal(sampleHcp.provenance_license.hcp_acknowledgment_required, true);
  assert.match(sampleHcp.provenance_license.additional_terms, /HCP/i);

  const missing = ctx.inspectStructure(999999);
  assert.equal(missing.ok, false);
  assert.equal(missing.abstention_code, 'STRUCTURE_NOT_FOUND');
});

test('standalone workstation demo runs both programmatically and via CLI with visible abstentions', () => {
  const report = Demo.runWorkstationDemo({
    manifestData,
    glbBuffer: brainGlbBuffer,
  });
  assert.equal(report.ok, true);
  assert.equal(report.atlas_namespace, 'nts-atlas');
  assert.equal(report.audit_summary.alignment_ok, true);
  assert.equal(report.audit_summary.total_triangles, 1041413);
  assert.equal(report.audit_summary.registration_inferred, false);
  assert.equal(report.selections.hcp_derived_count, 42);
  assert.equal(report.lod_plan.is_heuristic_budget, false);
  assert.equal(report.lod_plan.triangle_count_source, 'parsed_glb_mesh_stats');
  assert.equal(report.performance.gpu_fps_measured, false);
  assert.equal(report.overlay_abstentions.length, 4);
  for (const item of report.overlay_abstentions) {
    assert.equal(item.banner.status, 'ABSTAINED');
    assert.equal(item.banner.allow_overlay, false);
    assert.equal(item.banner.namespace, 'nts-atlas');
  }
  assert.equal(report.governance.scientific_pass, false);
  assert.equal(report.governance.asankhata_firewall_intact, true);

  // Execute CLI entrypoint
  const demoPath = path.join(STATIC_DIR, 'anatomy_workstation_demo.js');
  const stdout = execFileSync(process.execPath, [demoPath], { encoding: 'utf8' });
  const parsed = JSON.parse(stdout);
  assert.equal(parsed.ok, true);
  assert.equal(parsed.audit.total_triangles, 1041413);
  assert.equal(parsed.gpu_fps_measured, false);
  assert.equal(parsed.overlay_abstentions.length, 4);
  assert.ok(parsed.overlay_abstentions.every((a) => a.allow_overlay === false));
});

test('distinguishes affine checks from anatomical validity: reflections, rotations and unit scale', () => {
  const srcRas = makeBoundAsset({
    asset_id: 'syn-src-ras',
    coordinate_frame: 'MNI152NLin6Asym',
    units: 'mm',
    orientation: 'RAS+',
  });
  const dstRas = makeBoundAsset({
    asset_id: 'syn-dst-ras',
    atlas_identity: { atlas_id: 'syn-dst', atlas_version: 'v1', sha256: SHA_B },
    coordinate_frame: 'MNI152NLin2009cAsym',
    units: 'mm',
    orientation: 'RAS+',
  });
  const dstGlbLps = makeBoundAsset({
    asset_id: 'syn-dst-glb-lps',
    atlas_identity: { atlas_id: 'syn-glb', atlas_version: 'v1', sha256: SHA_B },
    coordinate_frame: 'GLB_SCENE_LOCAL',
    units: 'm',
    orientation: 'LPS+',
  });

  // 1. Improper reflection (det = -1): mathematically invertible, anatomically invalid L/R flip.
  const reflectionMatrix = [
    -1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1,
  ];
  assert.equal(Transforms.invertAffine4x4(reflectionMatrix).ok, true);
  const reflectionRes = Transforms.validateTransformContract(
    makeTransform(srcRas, dstRas, { matrix: reflectionMatrix })
  );
  assert.equal(reflectionRes.ok, false);
  assert.equal(reflectionRes.abstention_code, 'IMPROPER_REFLECTION_CHIRALITY_FLIP');
  assert.equal(reflectionRes.details.is_mathematically_invertible, true);
  assert.equal(reflectionRes.details.is_chirality_preserving, false);
  assert.equal(reflectionRes.details.anatomical_registration_verified, false);

  // 2. A proper 90-degree rotation is not an anatomical registration certificate.
  const swapMatrix = [
    0, 1, 0, 0,
    -1, 0, 0, 0,
    0, 0, 1, 0,
    0, 0, 0, 1,
  ];
  assert.equal(Transforms.invertAffine4x4(swapMatrix).ok, true);
  const swapRes = Transforms.validateTransformContract(
    makeTransform(srcRas, dstRas, { matrix: swapMatrix })
  );
  assert.equal(swapRes.ok, true);
  assert.equal(swapRes.anatomical_registration_verified, false);
  const inverseRotation = [0,-1,0,0, 1,0,0,0, 0,0,1,0, 0,0,0,1];
  const inverseRes = Transforms.validateTransformContract(makeTransform(srcRas, dstRas, { matrix: inverseRotation }));
  assert.equal(inverseRes.ok, true);
  assert.equal(inverseRes.anatomical_registration_verified, false);
  const halfTurn = Transforms.validateTransformContract(makeTransform(srcRas, dstRas, {
    matrix: [-1,0,0,0, 0,-1,0,0, 0,0,1,0, 0,0,0,1],
  }));
  assert.equal(halfTurn.ok, true);
  assert.equal(halfTurn.anatomical_registration_verified, false);

  // 3. A matrix alone cannot certify the declared orientation or registration.
  const unflippedLps = Transforms.validateTransformContract(
    makeTransform(srcRas, dstGlbLps, {
      matrix: [
        0.001, 0, 0, 0.01,
        0, 0.001, 0, 1.55,
        0, 0, 0.001, -0.02,
        0, 0, 0, 1,
      ],
    })
  );
  assert.equal(unflippedLps.ok, true);
  assert.equal(unflippedLps.anatomical_registration_verified, false);

  // 4. Plausible-looking 1000x mm -> m scale bug (identity magnitude for mm -> m).
  const badScaleRes = Transforms.validateTransformContract(
    makeTransform(srcRas, dstGlbLps, {
      matrix: [
        -1, 0, 0, 0.01,
        0, -1, 0, 1.55,
        0, 0, 1, -0.02,
        0, 0, 0, 1,
      ],
    })
  );
  assert.equal(badScaleRes.ok, false);
  assert.equal(badScaleRes.abstention_code, 'PLAUSIBLE_SCALE_UNIT_MISMATCH');

  // 5. Valid affine still explicitly reports anatomical_registration_verified = false.
  const validRes = Transforms.validateTransformContract(makeTransform(srcRas, dstGlbLps));
  assert.equal(validRes.ok, true);
  assert.equal(validRes.is_mathematically_invertible, true);
  assert.equal(validRes.is_chirality_preserving, true);
  assert.equal(validRes.anatomical_registration_verified, false);
});

test('rejects stale manifest/GLB digests, audits oversized real GLB partition, and reports missing external evidence', () => {
  const staleManifest = Provenance.buildBrainGlbReferenceDescriptor(manifestData, {
    manifestSha256: SHA_STALE,
  });
  assert.equal(staleManifest.ok, false);
  assert.equal(staleManifest.abstention_code, 'STALE_ASSET_DIGEST');

  const staleGlb = Bridge.createAtlasRegistrationContext({
    manifestData,
    glbSha256: SHA_STALE,
  });
  assert.equal(staleGlb.ok, false);
  assert.equal(staleGlb.abstention_code, 'STALE_ASSET_DIGEST');

  const validCtx = Bridge.createAtlasRegistrationContext({
    manifestData,
    glbBuffer: brainGlbBuffer,
    manifestSha256: Provenance.COMMITTED_BRAIN_GLB_METADATA.manifest_sha256,
    glbSha256: Provenance.COMMITTED_BRAIN_GLB_METADATA.brain_glb_sha256,
  });
  assert.equal(validCtx.ok, true);

  // Exact partition check and oversized 56,192-tri mesh exclusion under 40,000-tri cap
  const capped = validCtx.planLOD({ tier: 'fine', maxTriangles: 40000 });
  assert.equal(capped.ok, true);
  assert.ok(capped.estimated_triangles <= 40000);
  const loadedSet = new Set(capped.loaded_ids);
  const deferredSet = new Set(capped.deferred_ids);
  assert.equal(loadedSet.size + deferredSet.size, 373);
  for (const id of loadedSet) assert.equal(deferredSet.has(id), false);
  const maxMesh = validCtx.glb_mesh_stats.stats.reduce((a, b) => (b.triangles > a.triangles ? b : a));
  assert.equal(maxMesh.triangles, 56192);
  assert.equal(loadedSet.has(maxMesh.id), false);
  assert.equal(capped.skipped_oversized_ids.includes(maxMesh.id), true);

  // Missing external registration evidence contract
  const readiness = validCtx.assessOverlayReadiness();
  assert.equal(readiness.ok, true);
  assert.equal(readiness.can_support_scientific_overlays, false);
  assert.equal(readiness.anatomical_registration_verified, false);
  assert.equal(readiness.registration_status, 'UNREGISTERED_DISPLAY_ASSET');
  assert.equal(readiness.missing_evidence.length, 5);
});
