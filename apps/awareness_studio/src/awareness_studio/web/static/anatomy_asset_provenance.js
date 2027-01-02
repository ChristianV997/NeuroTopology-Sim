/* Reference vs participant-specific anatomy asset provenance & governance
 * validation for the Unified 3D Atlas. Isolated module: zero external deps.
 *
 * Grounded in the committed reference asset metadata under
 * apps/awareness_studio/src/awareness_studio/web/static/anatomy/
 *   - brain.glb      SHA-256: 4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec
 *   - manifest.json  SHA-256: a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0
 *   - Licence: CC BY-SA 4.0 (plus WU-Minn HCP Open Access Data Use Terms for 42 HCP-derived meshes)
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.asset_provenance.v2';

  const ANATOMY_CLASSES = Object.freeze({
    REFERENCE_TEMPLATE: 'REFERENCE_TEMPLATE',
    PARTICIPANT_SPECIFIC: 'PARTICIPANT_SPECIFIC',
  });

  const ANATOMY_CLASS_VALUES = Object.freeze([
    ANATOMY_CLASSES.REFERENCE_TEMPLATE,
    ANATOMY_CLASSES.PARTICIPANT_SPECIFIC,
  ]);

  const ALLOWED_UNITS = Object.freeze(['mm', 'm', 'scene_unit', 'unspecified']);
  const ALLOWED_ORIENTATIONS = Object.freeze(['RAS+', 'LPS+', 'UNSPECIFIED']);

  const HCP_DERIVED_SOURCES = Object.freeze([
    'CIT168 (Pauli 2018)',
    'CIT168 amygdala (Tyszka 2016)',
    'Najdenovska 2018',
    'Neudorfer 2020',
  ]);

  const HCP_ACKNOWLEDGMENT_TEXT =
    'Data were provided [in part] by the Human Connectome Project, WU-Minn Consortium (Principal Investigators: David Van Essen and Kamil Ugurbil; 1U54MH091657) funded by the 16 NIH Institutes and Centers that support the NIH Blueprint for Neuroscience Research; and by the McDonnell Center for Systems Neuroscience at Washington University.';

  const REQUIRED_EXTERNAL_REGISTRATION_EVIDENCE = Object.freeze([
    'certified_anatomical_orientation_spec (explicit RAS+/LPS+ convention verified against source mesh geometry)',
    'externally_computed_registration_transform (landmark/surface/volume transform from GLB_SCENE_LOCAL to target template space, e.g. MNI152NLin6Asym or MNI152NLin2009cAsym)',
    'quantitative_registration_validation_report (landmark TRE / Dice / surface-distance residuals with uncertainty bounds)',
    'digest_pinned_registration_contract (contract binding exact source and target SHA-256 digests, transform_id, direction, units, orientation, and validity window)',
    'independent_fiducial_or_multirater_verification (external anatomical reviewer sign-off separate from mesh exporter)',
  ]);

  const COMMITTED_BRAIN_GLB_METADATA = Object.freeze({
    asset_id: 'nts-ref-brain-glb-z-anatomy-modified',
    source_repo: 'itayinbarr/brainproject',
    source_commit: '2929e94f521a8ddceab26bc100a98dc06b0da060',
    atlas_id: 'z-anatomy-bodyparts3d-modified',
    atlas_version: '373-mesh-no-wm-tracts-2026-12-30',
    brain_glb_sha256:
      '4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec',
    brain_glb_bytes: 3593216,
    brain_glb_vertices: 677991,
    brain_glb_triangles: 1041413,
    brain_glb_bbox_min_m: Object.freeze([-0.07624156773090363, 1.1049188375473022, -0.11238078027963638]),
    brain_glb_bbox_max_m: Object.freeze([0.07624156773090363, 1.7018672227859497, 0.08802337199449539]),
    observed_scene_axes: 'GLTF_Y_UP_LSA_SCENE_LOCAL',
    observed_left_mean_x_m: 0.02247,
    observed_right_mean_x_m: -0.02232,
    observed_median_mean_x_m: 0.00004,
    observed_frontal_mean_z_m: 0.03165,
    observed_occipital_mean_z_m: -0.07568,
    observed_frontal_mean_y_m: 1.64657,
    observed_brainstem_mean_y_m: 1.59395,
    observed_cerebellum_mean_y_m: 1.58714,
    registration_inferred: false,
    manifest_sha256:
      'a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0',
    expected_mesh_count: 373,
    expected_removed_meshes: 64,
    expected_category_count: 11,
    expected_hcp_derived_count: 42,
    license: 'CC-BY-SA-4.0',
    additional_terms: 'WU-Minn HCP Open Access Data Use Terms (for 42 HCP-derived meshes)',
    coordinate_frame: 'GLB_SCENE_LOCAL',
    units: 'm',
    units_basis: 'gltf_scene_meters_unverified_registration',
    orientation: 'UNSPECIFIED',
    gltf_up_axis: 'Y_UP_RIGHT_HANDED',
    registration_status: 'UNREGISTERED_DISPLAY_ASSET',
    attribution:
      'Modified from itayinbarr/brainproject (Z-Anatomy / BodyParts3D, CC BY-SA 4.0) with 42 HCP-derived subcortical/thalamic/hypothalamic meshes (CIT168 Pauli 2018, CIT168 amygdala Tyszka 2016, Najdenovska 2018, Neudorfer 2020) under HCP Open Access Data Use Terms; 64 white-matter meshes removed.',
  });

  const ABSTENTION_CODES = Object.freeze({
    INVALID_DESCRIPTOR: 'INVALID_DESCRIPTOR',
    INVALID_ANATOMY_CLASS: 'INVALID_ANATOMY_CLASS',
    INVALID_ATLAS_IDENTITY: 'INVALID_ATLAS_IDENTITY',
    INVALID_GOVERNANCE_OVERRIDE: 'INVALID_GOVERNANCE_OVERRIDE',
    MISSING_ATTRIBUTION: 'MISSING_ATTRIBUTION',
    MISSING_LICENSE: 'MISSING_LICENSE',
    MISSING_SUBJECT_TEMPLATE_REGISTRATION: 'MISSING_SUBJECT_TEMPLATE_REGISTRATION',
    INVALID_REGISTRATION_CONTRACT: 'INVALID_REGISTRATION_CONTRACT',
    MANIFEST_SCHEMA_INVALID: 'MANIFEST_SCHEMA_INVALID',
    STALE_ASSET_DIGEST: 'STALE_ASSET_DIGEST',
    DUPLICATE_STRUCTURE_ID: 'DUPLICATE_STRUCTURE_ID',
    EXPIRED_REGISTRATION_CONTRACT: 'EXPIRED_REGISTRATION_CONTRACT',
    INVALID_REGISTRATION_STATUS: 'INVALID_REGISTRATION_STATUS',
    MISSING_REGISTRATION_PROVENANCE: 'MISSING_REGISTRATION_PROVENANCE',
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

  function isNonEmptyString(v) {
    return typeof v === 'string' && v.trim().length > 0;
  }

  function isSha256Hex(v) {
    return typeof v === 'string' && /^[a-f0-9]{64}$/i.test(v.trim());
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

  function verifyAssetDigest(actualSha256, expectedSha256, assetLabel = 'asset') {
    if (!isSha256Hex(actualSha256) || !isSha256Hex(expectedSha256)) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        `${assetLabel} digest verification failed: both actual and expected SHA-256 digests must be 64-character hex strings.`,
        {
          asset_label: assetLabel,
          actual_sha256: typeof actualSha256 === 'string' ? actualSha256 : null,
          expected_sha256: typeof expectedSha256 === 'string' ? expectedSha256 : null,
        }
      );
    }
    const normActual = actualSha256.trim().toLowerCase();
    const normExpected = expectedSha256.trim().toLowerCase();
    if (normActual !== normExpected) {
      return fail(
        ABSTENTION_CODES.STALE_ASSET_DIGEST,
        `${assetLabel} SHA-256 digest mismatch (stale or modified asset).`,
        {
          asset_label: assetLabel,
          actual_sha256: normActual,
          expected_sha256: normExpected,
        }
      );
    }
    return Object.freeze({
      ok: true,
      asset_label: assetLabel,
      sha256: normActual,
      governance: getGovernanceEnvelope(),
    });
  }

  function classifyAnatomySource(value) {
    if (value === ANATOMY_CLASSES.REFERENCE_TEMPLATE) {
      return Object.freeze({
        ok: true,
        anatomy_class: ANATOMY_CLASSES.REFERENCE_TEMPLATE,
        is_participant_scan: false,
      });
    }
    if (value === ANATOMY_CLASSES.PARTICIPANT_SPECIFIC) {
      return Object.freeze({
        ok: true,
        anatomy_class: ANATOMY_CLASSES.PARTICIPANT_SPECIFIC,
        is_participant_scan: true,
      });
    }
    return fail(
      ABSTENTION_CODES.INVALID_ANATOMY_CLASS,
      `anatomy_class "${String(value)}" must be "REFERENCE_TEMPLATE" or "PARTICIPANT_SPECIFIC".`,
      { allowed_classes: ANATOMY_CLASS_VALUES.slice() }
    );
  }

  function validateAtlasIdentity(identity) {
    if (!identity || typeof identity !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        'atlas_identity must be a non-null object.'
      );
    }
    if (!isNonEmptyString(identity.atlas_id) || !isNonEmptyString(identity.atlas_version)) {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        'atlas_identity requires non-empty atlas_id and atlas_version.'
      );
    }
    if (
      identity.sha256 !== undefined &&
      identity.sha256 !== null &&
      !isSha256Hex(identity.sha256)
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_ATLAS_IDENTITY,
        'atlas_identity.sha256 must be a 64-char hex SHA-256 string when provided.'
      );
    }
    return Object.freeze({
      ok: true,
      atlas_identity: Object.freeze({
        atlas_id: identity.atlas_id.trim(),
        atlas_version: identity.atlas_version.trim(),
        sha256: identity.sha256 ? identity.sha256.trim().toLowerCase() : null,
      }),
    });
  }

  function validateGovernanceFields(gov) {
    if (!gov || typeof gov !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_GOVERNANCE_OVERRIDE,
        'governance object is required on anatomy asset descriptors.'
      );
    }
    if (gov.scientific_pass !== false) {
      return fail(
        ABSTENTION_CODES.INVALID_GOVERNANCE_OVERRIDE,
        'scientific_pass must remain false under HOLD / CONDITIONAL governance.'
      );
    }
    if (gov.asankhata_firewall_intact !== true) {
      return fail(
        ABSTENTION_CODES.INVALID_GOVERNANCE_OVERRIDE,
        'asankhata_firewall_intact must remain true.'
      );
    }
    if (gov.clinical_claim_allowed !== false) {
      return fail(
        ABSTENTION_CODES.INVALID_GOVERNANCE_OVERRIDE,
        'clinical_claim_allowed must remain false.'
      );
    }
    return Object.freeze({ ok: true });
  }

  function validateAnatomyAssetDescriptor(desc) {
    if (!desc || typeof desc !== 'object') {
      return fail(
        ABSTENTION_CODES.INVALID_DESCRIPTOR,
        'Anatomy asset descriptor must be a non-null object.'
      );
    }
    if (!isNonEmptyString(desc.asset_id)) {
      return fail(ABSTENTION_CODES.INVALID_DESCRIPTOR, 'asset_id must be a non-empty string.');
    }
    const cls = classifyAnatomySource(desc.anatomy_class);
    if (!cls.ok) return cls;

    const atlas = validateAtlasIdentity(desc.atlas_identity);
    if (!atlas.ok) return atlas;

    if (!isNonEmptyString(desc.coordinate_frame)) {
      return fail(
        ABSTENTION_CODES.INVALID_DESCRIPTOR,
        'coordinate_frame must be a non-empty string.'
      );
    }
    if (!ALLOWED_UNITS.includes(desc.units)) {
      return fail(
        ABSTENTION_CODES.INVALID_DESCRIPTOR,
        `units "${String(desc.units)}" is not recognized.`,
        { allowed_units: ALLOWED_UNITS.slice() }
      );
    }
    if (!ALLOWED_ORIENTATIONS.includes(desc.orientation)) {
      return fail(
        ABSTENTION_CODES.INVALID_DESCRIPTOR,
        `orientation "${String(desc.orientation)}" is not recognized.`,
        { allowed_orientations: ALLOWED_ORIENTATIONS.slice() }
      );
    }
    if (!isNonEmptyString(desc.license)) {
      return fail(ABSTENTION_CODES.MISSING_LICENSE, 'license must be a non-empty string.');
    }
    if (!isNonEmptyString(desc.attribution)) {
      return fail(
        ABSTENTION_CODES.MISSING_ATTRIBUTION,
        'attribution must be a non-empty string.'
      );
    }
    if (
      typeof desc.hcp_derived_count !== 'number' ||
      !Number.isInteger(desc.hcp_derived_count) ||
      desc.hcp_derived_count < 0
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_DESCRIPTOR,
        'hcp_derived_count must be a non-negative integer.'
      );
    }
    if (
      desc.anatomy_class === ANATOMY_CLASSES.PARTICIPANT_SPECIFIC &&
      !isNonEmptyString(desc.subject_pseudonym_id)
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_DESCRIPTOR,
        'PARTICIPANT_SPECIFIC asset requires a non-empty subject_pseudonym_id (no raw PII).'
      );
    }
    const govRes = validateGovernanceFields(desc.governance);
    if (!govRes.ok) return govRes;

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      descriptor: Object.freeze({
        asset_id: desc.asset_id.trim(),
        anatomy_class: cls.anatomy_class,
        is_participant_scan: cls.is_participant_scan,
        subject_pseudonym_id:
          cls.is_participant_scan ? desc.subject_pseudonym_id.trim() : null,
        atlas_identity: atlas.atlas_identity,
        coordinate_frame: desc.coordinate_frame.trim(),
        units: desc.units,
        orientation: desc.orientation,
        license: desc.license.trim(),
        additional_terms: isNonEmptyString(desc.additional_terms)
          ? desc.additional_terms.trim()
          : null,
        attribution: desc.attribution.trim(),
        hcp_derived_count: desc.hcp_derived_count,
        manifest_sha256: isNonEmptyString(desc.manifest_sha256)
          ? desc.manifest_sha256.toLowerCase()
          : null,
        mesh_count:
          Number.isInteger(desc.mesh_count) && desc.mesh_count >= 0 ? desc.mesh_count : null,
        category_count:
          Number.isInteger(desc.category_count) && desc.category_count >= 0
            ? desc.category_count
            : null,
        synthetic_fixture: Boolean(desc.synthetic_fixture),
        governance: getGovernanceEnvelope(),
      }),
      governance: getGovernanceEnvelope(),
    });
  }

  function validateParticipantVsReferencePairing(sourceAsset, targetAsset, registrationContract) {
    const srcRes = validateAnatomyAssetDescriptor(sourceAsset);
    if (!srcRes.ok) return srcRes;
    const dstRes = validateAnatomyAssetDescriptor(targetAsset);
    if (!dstRes.ok) return dstRes;

    const src = srcRes.descriptor;
    const dst = dstRes.descriptor;

    if (src.anatomy_class === dst.anatomy_class) {
      if (
        src.anatomy_class === ANATOMY_CLASSES.PARTICIPANT_SPECIFIC &&
        src.subject_pseudonym_id !== dst.subject_pseudonym_id
      ) {
        return fail(
          ABSTENTION_CODES.MISSING_SUBJECT_TEMPLATE_REGISTRATION,
          'Refusing to overlay two different PARTICIPANT_SPECIFIC subjects without an explicit cross-subject registration contract.',
          {
            source_subject: src.subject_pseudonym_id,
            target_subject: dst.subject_pseudonym_id,
          }
        );
      }
      return Object.freeze({
        ok: true,
        pairing_mode:
          src.anatomy_class === ANATOMY_CLASSES.REFERENCE_TEMPLATE
            ? 'REFERENCE_TO_REFERENCE'
            : 'SAME_PARTICIPANT',
        requires_subject_template_registration: false,
        governance: getGovernanceEnvelope(),
      });
    }

    if (!registrationContract || typeof registrationContract !== 'object') {
      return fail(
        ABSTENTION_CODES.MISSING_SUBJECT_TEMPLATE_REGISTRATION,
        `Refusing to pair ${src.anatomy_class} ("${src.asset_id}") with ${dst.anatomy_class} ("${dst.asset_id}") without an explicit subject_to_template_registration contract.`,
        {
          source_class: src.anatomy_class,
          target_class: dst.anatomy_class,
        }
      );
    }

    const allowedKinds = [
      'subject_to_template_registration',
      'template_to_subject_registration',
    ];
    if (!allowedKinds.includes(registrationContract.kind)) {
      return fail(
        ABSTENTION_CODES.INVALID_REGISTRATION_CONTRACT,
        `registrationContract.kind "${String(registrationContract.kind)}" must be one of ${allowedKinds.join(', ')}.`
      );
    }
    const expectedKind =
      src.anatomy_class === ANATOMY_CLASSES.PARTICIPANT_SPECIFIC
        ? 'subject_to_template_registration'
        : 'template_to_subject_registration';
    if (registrationContract.kind !== expectedKind) {
      return fail(
        ABSTENTION_CODES.INVALID_REGISTRATION_CONTRACT,
        `registrationContract.kind "${registrationContract.kind}" does not match direction ${src.anatomy_class} -> ${dst.anatomy_class} (expected "${expectedKind}").`
      );
    }
    if (
      !isNonEmptyString(registrationContract.transform_id) ||
      !isNonEmptyString(registrationContract.method) ||
      registrationContract.source_asset_id !== src.asset_id ||
      registrationContract.target_asset_id !== dst.asset_id
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_REGISTRATION_CONTRACT,
        'registrationContract requires transform_id, method, and matching source_asset_id/target_asset_id.'
      );
    }

    return Object.freeze({
      ok: true,
      pairing_mode: 'REGISTERED_SUBJECT_TEMPLATE',
      registration_kind: registrationContract.kind,
      transform_id: registrationContract.transform_id.trim(),
      registration_method: registrationContract.method.trim(),
      requires_subject_template_registration: true,
      governance: getGovernanceEnvelope(),
    });
  }

  function extractManifestNodes(manifestData) {
    if (!manifestData || typeof manifestData !== 'object') return null;
    if (Array.isArray(manifestData.nodes)) return manifestData.nodes;
    if (Array.isArray(manifestData.structures)) return manifestData.structures;
    return null;
  }

  function detectDuplicateNodeIds(manifestData) {
    const nodes = extractManifestNodes(manifestData);
    if (!nodes) {
      return fail(
        ABSTENTION_CODES.MANIFEST_SCHEMA_INVALID,
        'Manifest must be an object with a "nodes" (or fallback "structures") array.'
      );
    }
    const seen = new Set();
    const duplicates = [];
    const seenDupes = new Set();
    for (let i = 0; i < nodes.length; i += 1) {
      const node = nodes[i];
      if (!node || !Number.isInteger(node.id)) continue;
      if (seen.has(node.id)) {
        if (!seenDupes.has(node.id)) {
          seenDupes.add(node.id);
          duplicates.push(node.id);
        }
      } else {
        seen.add(node.id);
      }
    }
    duplicates.sort((a, b) => a - b);
    return Object.freeze({
      ok: duplicates.length === 0,
      duplicate_ids: Object.freeze(duplicates),
      unique_id_count: seen.size,
      total_entries: nodes.length,
    });
  }

  function getStructureLicenseAttribution(node) {
    const src = node && isNonEmptyString(node.source) ? node.source.trim() : 'UNSPECIFIED';
    const isHcpDerived = HCP_DERIVED_SOURCES.includes(src);
    return Object.freeze({
      id: node && Number.isInteger(node.id) ? node.id : null,
      label:
        node && isNonEmptyString(node.label)
          ? node.label.trim()
          : node && isNonEmptyString(node.name)
            ? node.name.trim()
            : 'Unnamed structure',
      source: src,
      license: COMMITTED_BRAIN_GLB_METADATA.license,
      is_hcp_derived: isHcpDerived,
      hcp_acknowledgment_required: isHcpDerived,
      additional_terms: isHcpDerived
        ? 'WU-Minn HCP Open Access Data Use Terms'
        : null,
      acknowledgment_text: isHcpDerived
        ? HCP_ACKNOWLEDGMENT_TEXT
        : 'Credit Z-Anatomy contributors and BodyParts3D (DBCLS) under CC BY-SA 4.0.',
      is_reference_anatomy_only: true,
      is_individual_anatomy: false,
      clinical_evidence: false,
    });
  }

  function countSourceProvenance(manifestData, options = {}) {
    const nodes = extractManifestNodes(manifestData);
    if (!nodes) {
      return fail(
        ABSTENTION_CODES.MANIFEST_SCHEMA_INVALID,
        'Manifest must be an object with a "nodes" (or fallback "structures") array.'
      );
    }
    const allowDuplicates = Boolean(options.allowDuplicates);
    const dupCheck = detectDuplicateNodeIds(manifestData);
    if (!allowDuplicates && !dupCheck.ok) {
      return fail(
        ABSTENTION_CODES.DUPLICATE_STRUCTURE_ID,
        `Manifest contains duplicate structure IDs: ${dupCheck.duplicate_ids.join(', ')}.`,
        { duplicate_ids: dupCheck.duplicate_ids.slice() }
      );
    }
    const bySource = {};
    let hcpDerivedCount = 0;
    let nonHcpCount = 0;
    for (let i = 0; i < nodes.length; i += 1) {
      const node = nodes[i];
      const src = node && isNonEmptyString(node.source) ? node.source.trim() : 'UNSPECIFIED';
      bySource[src] = (bySource[src] || 0) + 1;
      if (HCP_DERIVED_SOURCES.includes(src)) {
        hcpDerivedCount += 1;
      } else {
        nonHcpCount += 1;
      }
    }
    const categoryCount =
      manifestData.categories && typeof manifestData.categories === 'object'
        ? Object.keys(manifestData.categories).length
        : 0;
    return Object.freeze({
      ok: true,
      total_meshes: nodes.length,
      hcp_derived_count: hcpDerivedCount,
      non_hcp_count: nonHcpCount,
      category_count: categoryCount,
      duplicate_ids: dupCheck.duplicate_ids,
      by_source: Object.freeze({ ...bySource }),
    });
  }

  function buildBrainGlbReferenceDescriptor(manifestData, options = {}) {
    if (options.manifestSha256 !== undefined && options.manifestSha256 !== null) {
      const mCheck = verifyAssetDigest(
        options.manifestSha256,
        COMMITTED_BRAIN_GLB_METADATA.manifest_sha256,
        'manifest.json'
      );
      if (!mCheck.ok) return mCheck;
    }
    if (options.glbSha256 !== undefined && options.glbSha256 !== null) {
      const gCheck = verifyAssetDigest(
        options.glbSha256,
        COMMITTED_BRAIN_GLB_METADATA.brain_glb_sha256,
        'brain.glb'
      );
      if (!gCheck.ok) return gCheck;
    }

    let meshCount = COMMITTED_BRAIN_GLB_METADATA.expected_mesh_count;
    let categoryCount = COMMITTED_BRAIN_GLB_METADATA.expected_category_count;
    let hcpDerivedCount = COMMITTED_BRAIN_GLB_METADATA.expected_hcp_derived_count;
    let provenanceSummary = null;

    if (manifestData !== undefined && manifestData !== null) {
      const counts = countSourceProvenance(manifestData);
      if (!counts.ok) return counts;
      meshCount = counts.total_meshes;
      categoryCount = counts.category_count;
      hcpDerivedCount = counts.hcp_derived_count;
      provenanceSummary = counts;
    }

    const descriptor = {
      asset_id: isNonEmptyString(options.asset_id)
        ? options.asset_id.trim()
        : COMMITTED_BRAIN_GLB_METADATA.asset_id,
      anatomy_class: ANATOMY_CLASSES.REFERENCE_TEMPLATE,
      atlas_identity: {
        atlas_id: COMMITTED_BRAIN_GLB_METADATA.atlas_id,
        atlas_version: COMMITTED_BRAIN_GLB_METADATA.atlas_version,
        sha256: COMMITTED_BRAIN_GLB_METADATA.brain_glb_sha256,
      },
      coordinate_frame: COMMITTED_BRAIN_GLB_METADATA.coordinate_frame,
      units: COMMITTED_BRAIN_GLB_METADATA.units,
      orientation: COMMITTED_BRAIN_GLB_METADATA.orientation,
      license: COMMITTED_BRAIN_GLB_METADATA.license,
      additional_terms: COMMITTED_BRAIN_GLB_METADATA.additional_terms,
      attribution: COMMITTED_BRAIN_GLB_METADATA.attribution,
      hcp_derived_count: hcpDerivedCount,
      manifest_sha256: COMMITTED_BRAIN_GLB_METADATA.manifest_sha256,
      mesh_count: meshCount,
      category_count: categoryCount,
      synthetic_fixture: Boolean(options.synthetic_fixture),
      governance: getGovernanceEnvelope(),
    };

    const validated = validateAnatomyAssetDescriptor(descriptor);
    if (!validated.ok) return validated;

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      descriptor: validated.descriptor,
      source_provenance: provenanceSummary,
      asset_metrics: Object.freeze({
        brain_glb_bytes: COMMITTED_BRAIN_GLB_METADATA.brain_glb_bytes,
        brain_glb_vertices: COMMITTED_BRAIN_GLB_METADATA.brain_glb_vertices,
        brain_glb_triangles: COMMITTED_BRAIN_GLB_METADATA.brain_glb_triangles,
        bbox_min_m: COMMITTED_BRAIN_GLB_METADATA.brain_glb_bbox_min_m,
        bbox_max_m: COMMITTED_BRAIN_GLB_METADATA.brain_glb_bbox_max_m,
        observed_scene_axes: COMMITTED_BRAIN_GLB_METADATA.observed_scene_axes,
        observed_left_mean_x_m: COMMITTED_BRAIN_GLB_METADATA.observed_left_mean_x_m,
        observed_right_mean_x_m: COMMITTED_BRAIN_GLB_METADATA.observed_right_mean_x_m,
        observed_median_mean_x_m: COMMITTED_BRAIN_GLB_METADATA.observed_median_mean_x_m,
        observed_frontal_mean_z_m: COMMITTED_BRAIN_GLB_METADATA.observed_frontal_mean_z_m,
        observed_occipital_mean_z_m: COMMITTED_BRAIN_GLB_METADATA.observed_occipital_mean_z_m,
        observed_frontal_mean_y_m: COMMITTED_BRAIN_GLB_METADATA.observed_frontal_mean_y_m,
        observed_brainstem_mean_y_m: COMMITTED_BRAIN_GLB_METADATA.observed_brainstem_mean_y_m,
        observed_cerebellum_mean_y_m: COMMITTED_BRAIN_GLB_METADATA.observed_cerebellum_mean_y_m,
        registration_inferred: COMMITTED_BRAIN_GLB_METADATA.registration_inferred,
        units_basis: COMMITTED_BRAIN_GLB_METADATA.units_basis,
        gltf_up_axis: COMMITTED_BRAIN_GLB_METADATA.gltf_up_axis,
        registration_status: COMMITTED_BRAIN_GLB_METADATA.registration_status,
        removed_white_matter_meshes: COMMITTED_BRAIN_GLB_METADATA.expected_removed_meshes,
      }),
      governance: getGovernanceEnvelope(),
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    ANATOMY_CLASSES,
    ANATOMY_CLASS_VALUES,
    HCP_DERIVED_SOURCES,
    HCP_ACKNOWLEDGMENT_TEXT,
    REQUIRED_EXTERNAL_REGISTRATION_EVIDENCE,
    COMMITTED_BRAIN_GLB_METADATA,
    ABSTENTION_CODES,
    getGovernanceEnvelope,
    verifyAssetDigest,
    classifyAnatomySource,
    validateAtlasIdentity,
    validateAnatomyAssetDescriptor,
    validateParticipantVsReferencePairing,
    extractManifestNodes,
    detectDuplicateNodeIds,
    getStructureLicenseAttribution,
    countSourceProvenance,
    buildBrainGlbReferenceDescriptor,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSAnatomyProvenance = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
