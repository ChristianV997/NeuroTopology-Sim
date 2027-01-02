/* FreeSurfer fsaverage5 & Public Anatomical Resource Fidelity Validator for the
 * NeuroTopology-Sim Unified 3D Atlas. Isolated module: zero external deps.
 *
 * Complements #706 (brain.glb / affine contracts) without modifying any shared
 * workspace_layout, unified_template_scene, unified_template_layers,
 * unified_scene_layers, or unified_spatial files.
 *
 * Empirically verified against committed repo asset:
 *   apps/awareness_studio/src/awareness_studio/web/static/data/fsaverage5_pial.json
 *     SHA-256: 2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b
 *     792,191 bytes | 20,484 vertices (10,242 LH + 10,242 RH) | 40,960 faces
 *     FreeSurfer Surface RAS mm: LH mean X = -29.551 mm, RH mean X = +30.024 mm
 *
 * Never infers participant anatomy from reference templates and never invents
 * GLB-to-MNI or GLB-to-fsaverage5 registration.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */
(function (root) {
  'use strict';

  const SCHEMA_VERSION = 'nts.anatomy.fsaverage5_fidelity.v1';
  const verifiedDescriptors = new WeakSet();

  const CANONICAL_FSAVERAGE5_METADATA = Object.freeze({
    asset_id: 'nts-ref-fsaverage5-pial',
    atlas_id: 'FreeSurfer-fsaverage5-pial',
    atlas_version: 'nilearn-bundled-v1',
    sha256: '2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b',
    bytes: 792191,
    n_vertices: 20484,
    n_faces: 40960,
    n_left: 10242,
    n_right: 10242,
    coordinate_frame: 'fsaverage5',
    units: 'mm',
    orientation: 'RAS+',
    anatomy_class: 'REFERENCE_TEMPLATE',
    is_participant_scan: false,
    observed_left_mean_x_mm: -29.551,
    observed_right_mean_x_mm: 30.024,
    observed_y_range_mm: Object.freeze([-104.69, 69.16]),
    observed_z_range_mm: Object.freeze([-48.39, 79.21]),
    source: 'nilearn-bundled fsaverage5 (FreeSurfer standard template): pial surface + curvature',
    packaging_license: 'Review upstream asset terms before redistribution; packaging terms do not establish asset rights',
  });

  // Right-handed display transform used by unified_template_layers.mjs:
  // FreeSurfer RAS+ (+X=R, +Y=A, +Z=S) -> Three.js Y-up display (+X=R, +Y=S, +Z=P).
  const CANONICAL_RAS_TO_THREE_YUP = Object.freeze([
    1, 0, 0, 0,
    0, 0, 1, 0,
    0, -1, 0, 0,
    0, 0, 0, 1,
  ]);

  const PUBLIC_ANATOMICAL_RESOURCES = Object.freeze({
    fsaverage5_pial: Object.freeze({
      id: 'fsaverage5_pial',
      bundled_in_repo: true,
      repo_path: 'apps/awareness_studio/src/awareness_studio/web/static/data/fsaverage5_pial.json',
      exporter_script: 'tools/export_fsaverage5_for_vortex_field.py',
      sha256: CANONICAL_FSAVERAGE5_METADATA.sha256,
      anatomy_class: 'REFERENCE_TEMPLATE',
      coordinate_frame: 'fsaverage5',
      units: 'mm',
      orientation: 'RAS+',
      license: 'Upstream FreeSurfer template terms require verification for intended use',
      commercial_restriction_note: 'Non-commercial research use; review FreeSurfer terms prior to redistribution.',
      compatible_with_overlay_without_transform: false,
      notes: 'Standard cortical pial group template (20,484 vertices). Used only for display; not participant anatomy or source localization.',
    }),
    brain_glb_z_anatomy: Object.freeze({
      id: 'brain_glb_z_anatomy',
      bundled_in_repo: true,
      repo_path: 'apps/awareness_studio/src/awareness_studio/web/static/anatomy/brain.glb',
      manifest_path: 'apps/awareness_studio/src/awareness_studio/web/static/anatomy/manifest.json',
      sha256: '4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec',
      manifest_sha256: 'a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0',
      anatomy_class: 'REFERENCE_TEMPLATE',
      coordinate_frame: 'GLB_SCENE_LOCAL',
      units: 'm',
      orientation: 'UNSPECIFIED',
      license: 'CC-BY-SA-4.0 + WU-Minn HCP Open Access Data Use Terms (42 HCP-derived meshes)',
      commercial_restriction_note: 'ShareAlike 4.0 + HCP acknowledgment required; 64 white-matter meshes stripped.',
      compatible_with_overlay_without_transform: false,
      notes: 'Standing-body glTF Y-up display asset (373 meshes). Unregistered to MNI or fsaverage5.',
    }),
    schaefer2018_100_7networks: Object.freeze({
      id: 'schaefer2018_100_7networks',
      bundled_in_repo: false,
      repo_path: 'validation/atlas_utils.py',
      sha256: null,
      anatomy_class: 'REFERENCE_TEMPLATE',
      coordinate_frame: 'MNI152NLin6Asym',
      units: 'mm',
      orientation: 'RAS+',
      license: 'MIT (Schaefer et al. 2018 / CBIG) via nilearn (BSD-3-Clause)',
      commercial_restriction_note: 'Permissive MIT/BSD-3; external NIfTI volume not bundled statically.',
      compatible_with_overlay_without_transform: false,
      notes: '100-parcel functional parcellation referenced by ds006644 exports. Requires explicit registration contract to align with GLB_SCENE_LOCAL.',
    }),
    mni152_nlin_2009c_asym: Object.freeze({
      id: 'mni152_nlin_2009c_asym',
      bundled_in_repo: false,
      repo_path: null,
      sha256: null,
      anatomy_class: 'REFERENCE_TEMPLATE',
      coordinate_frame: 'MNI152NLin2009cAsym',
      units: 'mm',
      orientation: 'RAS+',
      license: 'CC0-1.0 / TemplateFlow Open Reference Terms (ICBM 152)',
      commercial_restriction_note: 'Permissive CC0; candidate future canonical volumetric reference if authorized and pinned by digest.',
      compatible_with_overlay_without_transform: false,
      notes: 'Recommended public volumetric target if nonlinear/affine registration from MNI152NLin6Asym and fsaverage5 is later externally certified.',
    }),
  });

  const ABSTENTION_CODES = Object.freeze({
    INVALID_TEMPLATE_PAYLOAD: 'INVALID_TEMPLATE_PAYLOAD',
    INVALID_TEMPLATE_COUNTS: 'INVALID_TEMPLATE_COUNTS',
    INVALID_TEMPLATE_BUFFERS: 'INVALID_TEMPLATE_BUFFERS',
    STALE_ASSET_DIGEST: 'STALE_ASSET_DIGEST',
    HEMISPHERE_LABEL_MISMATCH: 'HEMISPHERE_LABEL_MISMATCH',
    HEMISPHERE_ORIENTATION_CONTRADICTION: 'HEMISPHERE_ORIENTATION_CONTRADICTION',
    CROSS_HEMISPHERE_FACE_BRIDGE: 'CROSS_HEMISPHERE_FACE_BRIDGE',
    DEGENERATE_FACE_INDEX: 'DEGENERATE_FACE_INDEX',
    INVALID_DISPLAY_MATRIX: 'INVALID_DISPLAY_MATRIX',
    IMPROPER_DISPLAY_REFLECTION: 'IMPROPER_DISPLAY_REFLECTION',
    NON_ORTHONORMAL_DISPLAY_ROTATION: 'NON_ORTHONORMAL_DISPLAY_ROTATION',
    UNREGISTERED_CROSS_TEMPLATE_OVERLAY: 'UNREGISTERED_CROSS_TEMPLATE_OVERLAY',
  });

  function loadSibling(globalName, relativePath) {
    if (typeof require === 'function') {
      try {
        return require(relativePath);
      } catch (_err) {
        // Fallback to browser global.
      }
    }
    if (root && root[globalName]) return root[globalName];
    return null;
  }

  function resolveSiblings(injected) {
    const provenance =
      (injected && injected.provenance) ||
      loadSibling('NTSAnatomyProvenance', './anatomy_asset_provenance.js');
    const transforms =
      (injected && injected.transforms) ||
      loadSibling('NTSAnatomyTransforms', './anatomy_coordinate_transforms.js');
    return { provenance, transforms };
  }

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

  function fail(code, reason, details) {
    return Object.freeze({
      ok: false,
      abstention_code: code,
      reason,
      details: details ? Object.freeze({ ...details }) : Object.freeze({}),
      anatomical_registration_verified: false,
      governance: getGovernanceEnvelope(),
    });
  }

  function decodeBase64Bytes(b64) {
    if (typeof b64 !== 'string' || b64.length === 0 || b64.length % 4 !== 0) {
      return null;
    }
    if (!/^[A-Za-z0-9+/]+={0,2}$/.test(b64)) {
      return null;
    }
    if (typeof Buffer !== 'undefined') {
      const buf = Buffer.from(b64, 'base64');
      // Copy into an independent zero-offset Uint8Array so .buffer is never a shared Buffer slab.
      return Uint8Array.from(buf);
    }
    if (typeof atob === 'function') {
      const bin = atob(b64);
      const out = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
      return out;
    }
    return null;
  }

  function decodeBase64TypedArray(b64, TypedArrayCtor) {
    const bytes = decodeBase64Bytes(b64);
    if (!bytes || bytes.byteLength === 0 || bytes.byteLength % TypedArrayCtor.BYTES_PER_ELEMENT !== 0) {
      return null;
    }
    return new TypedArrayCtor(bytes.buffer);
  }

  function verifyFsaverage5Payload(payload, options = {}) {
    if (!payload || typeof payload !== 'object') {
      return fail(ABSTENTION_CODES.INVALID_TEMPLATE_PAYLOAD, 'fsaverage5 payload must be a non-null object.');
    }

    const strictCanonicalCounts = options.strictCanonicalCounts !== false;
    if (options.sha256 !== undefined && options.sha256 !== null) {
      if (
        typeof options.sha256 !== 'string' ||
        options.sha256.trim().toLowerCase() !== CANONICAL_FSAVERAGE5_METADATA.sha256
      ) {
        return fail(
          ABSTENTION_CODES.STALE_ASSET_DIGEST,
          'fsaverage5_pial.json SHA-256 digest does not match committed reference asset.',
          {
            expected_sha256: CANONICAL_FSAVERAGE5_METADATA.sha256,
            actual_sha256: typeof options.sha256 === 'string' ? options.sha256.toLowerCase() : null,
          }
        );
      }
    }

    const nV = payload.n_vertices;
    const nF = payload.n_faces;
    const nL = payload.n_left;
    if (
      !Number.isInteger(nV) || nV < 3 || nV > 65536 ||
      !Number.isInteger(nF) || nF < 1 || nF > 200000 ||
      !Number.isInteger(nL) || nL < 1 || nL >= nV
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_TEMPLATE_COUNTS,
        'Invalid vertex, face, or hemisphere vertex counts in fsaverage5 payload.',
        { n_vertices: nV, n_faces: nF, n_left: nL }
      );
    }

    if (
      strictCanonicalCounts &&
      (nV !== CANONICAL_FSAVERAGE5_METADATA.n_vertices ||
        nF !== CANONICAL_FSAVERAGE5_METADATA.n_faces ||
        nL !== CANONICAL_FSAVERAGE5_METADATA.n_left)
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_TEMPLATE_COUNTS,
        `Canonical fsaverage5 requires 20,484 vertices (10,242 LH) and 40,960 faces; got ${nV} vertices (${nL} LH), ${nF} faces.`,
        { n_vertices: nV, n_faces: nF, n_left: nL }
      );
    }

    // Reject oversized or truncated encodings before allocating decoded buffers.
    const byteLengths = { vertices_b64: nV * 12, faces_b64: nF * 6,
      curv_b64: nV * 4, hemi_b64: nV };
    if (Object.entries(byteLengths).some(([key, size]) =>
      typeof payload[key] !== 'string' || payload[key].length !== 4 * Math.ceil(size / 3))) {
      return fail(ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS, 'Encoded buffer lengths do not match declared counts.');
    }

    const vertices = decodeBase64TypedArray(payload.vertices_b64, Float32Array);
    const faces = decodeBase64TypedArray(payload.faces_b64, Uint16Array);
    const curv = decodeBase64TypedArray(payload.curv_b64, Float32Array);
    const hemi = decodeBase64TypedArray(payload.hemi_b64, Int8Array);

    if (!vertices || !faces || !curv || !hemi) {
      return fail(
        ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS,
        'Missing or malformed base64 binary buffer (vertices_b64, faces_b64, curv_b64, or hemi_b64).'
      );
    }
    if (
      vertices.length !== nV * 3 ||
      faces.length !== nF * 3 ||
      curv.length !== nV ||
      hemi.length !== nV
    ) {
      return fail(
        ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS,
        'Decoded buffer lengths do not match declared n_vertices / n_faces counts.',
        {
          vertices_len: vertices.length,
          faces_len: faces.length,
          curv_len: curv.length,
          hemi_len: hemi.length,
        }
      );
    }

    // Check finite coordinates/curvature & empirical hemisphere X statistics.
    let lhSumX = 0;
    let rhSumX = 0;
    let lhCount = 0;
    let rhCount = 0;
    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    let hemiLabelMismatchCount = 0;

    for (let i = 0; i < nV; i += 1) {
      const x = vertices[3 * i];
      const y = vertices[3 * i + 1];
      const z = vertices[3 * i + 2];
      if (
        !Number.isFinite(x) ||
        !Number.isFinite(y) ||
        !Number.isFinite(z) ||
        !Number.isFinite(curv[i])
      ) {
        return fail(
          ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS,
          `Non-finite float detected at vertex index ${i}.`
        );
      }
      if (x < min[0]) min[0] = x;
      if (x > max[0]) max[0] = x;
      if (y < min[1]) min[1] = y;
      if (y > max[1]) max[1] = y;
      if (z < min[2]) min[2] = z;
      if (z > max[2]) max[2] = z;

      const expectedHemi = i < nL ? 0 : 1;
      if (hemi[i] !== expectedHemi) {
        hemiLabelMismatchCount += 1;
      }
      if (expectedHemi === 0) {
        lhSumX += x;
        lhCount += 1;
      } else {
        rhSumX += x;
        rhCount += 1;
      }
    }

    if (hemiLabelMismatchCount > 0) {
      return fail(
        ABSTENTION_CODES.HEMISPHERE_LABEL_MISMATCH,
        `hemi_b64 disagrees with n_left split at ${hemiLabelMismatchCount} vertex indices.`,
        { mismatch_count: hemiLabelMismatchCount, n_left: nL }
      );
    }

    const leftMeanX = lhSumX / lhCount;
    const rightMeanX = rhSumX / rhCount;
    if (!(leftMeanX < 0 && rightMeanX > 0)) {
      return fail(
        ABSTENTION_CODES.HEMISPHERE_ORIENTATION_CONTRADICTION,
        `FreeSurfer RAS+ requires left hemisphere mean X < 0 and right hemisphere mean X > 0 (observed LH=${leftMeanX.toFixed(3)}, RH=${rightMeanX.toFixed(3)}).`,
        { left_mean_x_mm: leftMeanX, right_mean_x_mm: rightMeanX }
      );
    }

    // Audit face indices: range, degeneracy, and strict zero cross-hemisphere triangles.
    let crossHemiFaces = 0;
    let degenerateFaces = 0;
    for (let f = 0; f < nF; f += 1) {
      const a = faces[3 * f];
      const b = faces[3 * f + 1];
      const c = faces[3 * f + 2];
      if (a >= nV || b >= nV || c >= nV) {
        return fail(
          ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS,
          `Face ${f} references out-of-range vertex index.`
        );
      }
      if (a === b || b === c || a === c) {
        degenerateFaces += 1;
      }
      const ha = hemi[a];
      const hb = hemi[b];
      const hc = hemi[c];
      if (ha !== hb || hb !== hc) {
        crossHemiFaces += 1;
      }
    }

    if (degenerateFaces > 0) {
      return fail(
        ABSTENTION_CODES.DEGENERATE_FACE_INDEX,
        `Mesh contains ${degenerateFaces} degenerate triangles with repeated vertex indices.`,
        { degenerate_faces: degenerateFaces }
      );
    }
    if (crossHemiFaces > 0) {
      return fail(
        ABSTENTION_CODES.CROSS_HEMISPHERE_FACE_BRIDGE,
        `Mesh contains ${crossHemiFaces} triangles spanning left and right hemispheres.`,
        { cross_hemisphere_faces: crossHemiFaces }
      );
    }

    const descriptor = Object.freeze({
      asset_id: CANONICAL_FSAVERAGE5_METADATA.asset_id,
      anatomy_class: 'REFERENCE_TEMPLATE',
      is_participant_scan: false,
      subject_pseudonym_id: null,
      atlas_identity: Object.freeze({
        atlas_id: CANONICAL_FSAVERAGE5_METADATA.atlas_id,
        atlas_version: CANONICAL_FSAVERAGE5_METADATA.atlas_version,
        // Structural checks and a caller-supplied digest do not authenticate bytes.
        sha256: null,
      }),
      coordinate_frame: 'fsaverage5',
      units: 'mm',
      orientation: 'RAS+',
      license: 'FreeSurfer-Template-Via-Nilearn-BSD-3',
      attribution: CANONICAL_FSAVERAGE5_METADATA.source,
      hcp_derived_count: 0,
      synthetic_fixture: !strictCanonicalCounts,
      byte_identity_verified: false,
      governance: getGovernanceEnvelope(),
    });

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      descriptor,
      mesh_audit: Object.freeze({
        n_vertices: nV,
        n_faces: nF,
        n_left: lhCount,
        n_right: rhCount,
        hemi_label_mismatch_count: 0,
        degenerate_faces: 0,
        cross_hemisphere_faces: 0,
        left_mean_x_mm: Number(leftMeanX.toFixed(3)),
        right_mean_x_mm: Number(rightMeanX.toFixed(3)),
        bbox_min_mm: Object.freeze(min),
        bbox_max_mm: Object.freeze(max),
      }),
      anatomical_registration_verified: false,
      governance: getGovernanceEnvelope(),
    });
  }

  // Verify a snapshot of the actual JSON bytes before assigning the pinned identity.
  // Web Crypto is required; a declared digest alone never verifies an asset.
  async function verifyFsaverage5Bytes(input) {
    const cryptoProvider = globalThis.crypto;
    if (!(input instanceof Uint8Array) || input.byteLength !== CANONICAL_FSAVERAGE5_METADATA.bytes) {
      return fail(ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS, 'Expected the exact pinned UTF-8 asset bytes.');
    }
    if (!cryptoProvider?.subtle?.digest || typeof TextDecoder !== 'function') {
      return fail(ABSTENTION_CODES.STALE_ASSET_DIGEST, 'SHA-256 byte verification is unavailable.');
    }
    try {
      const bytes = Uint8Array.from(input);
      const digest = new Uint8Array(await cryptoProvider.subtle.digest('SHA-256', bytes));
      const hex = Array.from(digest, b => b.toString(16).padStart(2, '0')).join('');
      if (hex !== CANONICAL_FSAVERAGE5_METADATA.sha256) {
        return fail(ABSTENTION_CODES.STALE_ASSET_DIGEST, 'Asset bytes do not match the pinned SHA-256.');
      }
      const payload = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
      const audit = verifyFsaverage5Payload(payload);
      if (!audit.ok) return audit;
      const descriptor = Object.freeze({ ...audit.descriptor, byte_identity_verified: true,
        atlas_identity: Object.freeze({ ...audit.descriptor.atlas_identity, sha256: hex }) });
      verifiedDescriptors.add(descriptor);
      // Render this parsed snapshot, not a separately fetched payload.
      return Object.freeze({ ...audit, descriptor, payload: Object.freeze(payload), byte_identity_verified: true });
    } catch {
      return fail(ABSTENTION_CODES.INVALID_TEMPLATE_BUFFERS, 'Asset byte verification or UTF-8 decoding failed.');
    }
  }

  function validateDisplayRotationMatrix(matrix) {
    if (
      !Array.isArray(matrix) ||
      matrix.length !== 16 ||
      !matrix.every((v) => typeof v === 'number' && Number.isFinite(v))
    ) {
      return fail(ABSTENTION_CODES.INVALID_DISPLAY_MATRIX, 'Display transform must be a finite 16-element matrix.');
    }
    const bottomOk =
      Math.abs(matrix[12]) <= 1e-9 &&
      Math.abs(matrix[13]) <= 1e-9 &&
      Math.abs(matrix[14]) <= 1e-9 &&
      Math.abs(matrix[15] - 1) <= 1e-9 &&
      [matrix[3], matrix[7], matrix[11]].every(v => Math.abs(v) <= 1e-9);
    if (!bottomOk) {
      return fail(ABSTENTION_CODES.INVALID_DISPLAY_MATRIX, 'Display rotation requires zero translation and bottom row [0, 0, 0, 1].');
    }
    const c0 = [matrix[0], matrix[4], matrix[8]];
    const c1 = [matrix[1], matrix[5], matrix[9]];
    const c2 = [matrix[2], matrix[6], matrix[10]];
    const det =
      c0[0] * (c1[1] * c2[2] - c1[2] * c2[1]) -
      c1[0] * (c0[1] * c2[2] - c0[2] * c2[1]) +
      c2[0] * (c0[1] * c1[2] - c0[2] * c1[1]);

    if (det < 0) {
      return fail(
        ABSTENTION_CODES.IMPROPER_DISPLAY_REFLECTION,
        `Display transform has negative determinant (${det}); improper reflection reverses left/right hemisphere handedness.`,
        { determinant: det, is_display_rotation_only: true }
      );
    }
    const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const maxOrthoErr = Math.max(
      Math.abs(dot(c0, c0) - 1),
      Math.abs(dot(c1, c1) - 1),
      Math.abs(dot(c2, c2) - 1),
      Math.abs(dot(c0, c1)),
      Math.abs(dot(c0, c2)),
      Math.abs(dot(c1, c2))
    );
    if (!Number.isFinite(det) || !Number.isFinite(maxOrthoErr) || maxOrthoErr > 1e-6 || Math.abs(det - 1) > 1e-6) {
      return fail(
        ABSTENTION_CODES.NON_ORTHONORMAL_DISPLAY_ROTATION,
        'Display rotation matrix must be proper orthonormal (R^T R = I, det = +1).',
        { determinant: det, max_orthonormality_error: maxOrthoErr }
      );
    }
    return Object.freeze({
      ok: true,
      determinant: det,
      max_orthonormality_error: maxOrthoErr,
      is_right_handed: true,
      is_display_rotation_only: true,
      anatomical_registration_verified: false,
      governance: getGovernanceEnvelope(),
    });
  }

  // A proper rotation can still swap anatomical axes. This checks the specific
  // display convention used by the shared scene, including its hemisphere axis.
  function validateRasToThreeYUp(matrix = CANONICAL_RAS_TO_THREE_YUP) {
    const rotation = validateDisplayRotationMatrix(matrix);
    if (!rotation.ok) return rotation;
    if (matrix.some((v, i) => Math.abs(v - CANONICAL_RAS_TO_THREE_YUP[i]) > 1e-9)) {
      return fail(ABSTENTION_CODES.INVALID_DISPLAY_MATRIX, 'Display matrix does not implement the declared RAS+ to Three Y-up convention.');
    }
    return rotation;
  }

  function checkAtlasOverlayCompatibility({ sourceAsset, targetAsset, transformContract, registrationContract, deps } = {}) {
    if ([sourceAsset, targetAsset].some(asset =>
      asset?.coordinate_frame === 'GLB_SCENE_LOCAL' ||
      asset?.asset_id === 'nts-ref-brain-glb-z-anatomy-modified' ||
      asset?.asset_id === 'brain_glb_z_anatomy' ||
      asset?.atlas_identity?.atlas_id === 'brain_glb_z_anatomy')) {
      return fail(ABSTENTION_CODES.UNREGISTERED_CROSS_TEMPLATE_OVERLAY,
        'The reference GLB has no independently verified anatomical registration.');
    }
    const { provenance, transforms } = resolveSiblings(deps);
    if (!provenance || !transforms) {
      return fail(
        ABSTENTION_CODES.INVALID_TEMPLATE_PAYLOAD,
        'Missing anatomy_asset_provenance.js or anatomy_coordinate_transforms.js sibling dependency.'
      );
    }
    const pairing = provenance.validateParticipantVsReferencePairing(
      sourceAsset,
      targetAsset,
      registrationContract
    );
    if (!pairing.ok) return pairing;

    const overlay = transforms.validateSpatialOverlay(
      {
        coordinate_frame: sourceAsset.coordinate_frame,
        units: sourceAsset.units,
        orientation: sourceAsset.orientation,
        atlas_identity: sourceAsset.atlas_identity,
      },
      {
        coordinate_frame: targetAsset.coordinate_frame,
        units: targetAsset.units,
        orientation: targetAsset.orientation,
        atlas_identity: targetAsset.atlas_identity,
      },
      transformContract
    );
    if (!overlay.ok) return overlay;

    // A copied or caller-declared descriptor is not proof of the pinned bytes.
    for (const asset of [sourceAsset, targetAsset]) {
      if (asset?.asset_id === CANONICAL_FSAVERAGE5_METADATA.asset_id && !verifiedDescriptors.has(asset)) {
        return fail(ABSTENTION_CODES.STALE_ASSET_DIGEST, 'Verify the actual fsaverage5 bytes before using its canonical identity.');
      }
    }

    return Object.freeze({
      ok: true,
      schema_version: SCHEMA_VERSION,
      pairing,
      overlay,
      anatomical_registration_verified: false,
      governance: getGovernanceEnvelope(),
    });
  }

  function buildIntegrationApi(injectedDeps) {
    return Object.freeze({
      schema_version: SCHEMA_VERSION,
      verifyFsaverage5: (payload, opts) => verifyFsaverage5Payload(payload, opts),
      verifyFsaverage5Bytes,
      verifyDisplayTransform: (matrix = CANONICAL_RAS_TO_THREE_YUP) =>
        validateRasToThreeYUp(matrix),
      getPublicResourceCatalog: () => PUBLIC_ANATOMICAL_RESOURCES,
      checkCompatibility: (args) =>
        checkAtlasOverlayCompatibility({ ...args, deps: injectedDeps }),
      getGovernanceEnvelope,
    });
  }

  const api = Object.freeze({
    SCHEMA_VERSION,
    CANONICAL_FSAVERAGE5_METADATA,
    CANONICAL_RAS_TO_THREE_YUP,
    PUBLIC_ANATOMICAL_RESOURCES,
    ABSTENTION_CODES,
    getGovernanceEnvelope,
    decodeBase64TypedArray,
    verifyFsaverage5Payload,
    verifyFsaverage5Bytes,
    validateDisplayRotationMatrix,
    validateRasToThreeYUp,
    checkAtlasOverlayCompatibility,
    buildIntegrationApi,
  });

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.NTSFsaverage5Fidelity = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
