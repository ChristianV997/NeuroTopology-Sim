import {
  nativeArtifactDigest,
  nativeGraphDigest,
  prepareNativeConnectome,
  resolveNativeProvenance,
} from '../native_connectome_layer.mjs';
import {
  validConnectomeEnvelope,
  validGraph,
  validSchaefer100Graph,
} from '../unified_atlas_bridge.mjs';
import {
  mountNativeVolume,
  sliceIndex,
  validateNativeVolume,
  voxelToWorld,
  worldToNearestVoxel,
  worldToVoxel,
} from '../native_volume/adapter.mjs';
import { prepareSceneLayer } from '../unified_scene_layers.mjs';
import { parseSyntheticNifti1Buffer } from './synthetic_nifti_fixture.mjs';

/**
 * Workstation Interoperability Bridge between PR #752 (`mountUnifiedConnectome`,
 * `prepareNativeConnectome`, `native_volume/adapter.mjs`, `unified_scene_layers.mjs`)
 * and PR #764 (`spatial_adapters/connectome_atlas_adapter.mjs`,
 * `spatial_adapters/volumetric_overlay_adapter.mjs`).
 *
 * Reuses existing validators without duplicating them, separates `verified`,
 * `declared`, `inferred`, and `unavailable` coordinate evidence, isolates
 * ds005917 KMeans from Schaefer/MNI, and wires AbortSignal + generation
 * stale-response protection.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */

export const GOVERNANCE_ENVELOPE = Object.freeze({
  standing: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  clinical_claim_allowed: false,
});

export const DEPENDENCY_SHAS = Object.freeze({
  unified_atlas_pr752_base: '7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5',
  spatial_adapters_pr764_head: 'c02739c86e3b07e301c4d4a903ff00fae6ccc141',
});

export const COORDINATE_EVIDENCE_LEVELS = Object.freeze({
  VERIFIED: 'verified',
  DECLARED: 'declared',
  INFERRED: 'inferred',
  UNAVAILABLE: 'unavailable',
});

export const NATIVE_MNI_FRAME = 'MNI152NLin6Asym_mm';
export const FRAME_SIDECAR_SCHEMA = 'nts.native-connectome-frame/v1';
export const PROVENANCE_ENVELOPE_SCHEMA = 'nts.native-connectome-provenance/v1';
export const EXPORT_PROVENANCE_SCHEMA = 'nts.spatial-export-provenance/v1';

const nonEmptyText = (v) => typeof v === 'string' && v.trim().length > 0 && v === v.trim();

export {
  voxelToWorld,
  worldToVoxel,
  worldToNearestVoxel,
  sliceIndex,
  validateNativeVolume,
  mountNativeVolume,
  nativeArtifactDigest,
  nativeGraphDigest,
  resolveNativeProvenance,
  prepareNativeConnectome,
  prepareSceneLayer,
};

/**
 * Unambiguously classify coordinate evidence into `verified`, `declared`,
 * `inferred`, or `unavailable` while keeping anatomical/fiducial accuracy
 * explicitly unverified (`anatomical_registration_verified: false`).
 */
export function classifyCoordinateEvidence({
  available = true,
  digestBound = false,
  frameSidecarBound = false,
  provenanceEnvelopeBound = false,
  affineContractValidated = false,
  niftiAffineVerified = false,
  declaredInArtifact = false,
  exportProvenanceDeclared = false,
  conventionInferred = false,
  nativeUnstandardized = false,
  summary = null,
} = {}) {
  if (!available || nativeUnstandardized) {
    return Object.freeze({
      level: COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      digestBound: false,
      frameSidecarBound: false,
      affineContractValidated: false,
      niftiAffineVerified: false,
      provenanceAuthenticated: false,
      anatomicalRegistrationVerified: false,
      summary:
        summary ||
        (nativeUnstandardized
          ? 'Unstandardized subject-native coordinate space with no anatomical template correspondence.'
          : 'Coordinate evidence is missing, invalid, cancelled, or stale.'),
    });
  }

  if (
    (digestBound && frameSidecarBound && provenanceEnvelopeBound) ||
    affineContractValidated ||
    niftiAffineVerified
  ) {
    return Object.freeze({
      level: COORDINATE_EVIDENCE_LEVELS.VERIFIED,
      digestBound: Boolean(digestBound),
      frameSidecarBound: Boolean(frameSidecarBound),
      affineContractValidated: Boolean(affineContractValidated),
      niftiAffineVerified: Boolean(niftiAffineVerified),
      provenanceAuthenticated: false,
      anatomicalRegistrationVerified: false,
      summary:
        summary ||
        'Cryptographic artifact/graph digests or mathematical affine + unit + orientation contracts verified; external fiducial anatomy remains unverified.',
    });
  }

  if (declaredInArtifact || exportProvenanceDeclared || frameSidecarBound) {
    return Object.freeze({
      level: COORDINATE_EVIDENCE_LEVELS.DECLARED,
      digestBound: Boolean(digestBound),
      frameSidecarBound: Boolean(frameSidecarBound),
      affineContractValidated: false,
      niftiAffineVerified: false,
      provenanceAuthenticated: false,
      anatomicalRegistrationVerified: false,
      summary:
        summary ||
        'Coordinate frame metadata was explicitly declared by exporter/header without complete sidecar digest or cross-frame contract verification.',
    });
  }

  if (conventionInferred) {
    return Object.freeze({
      level: COORDINATE_EVIDENCE_LEVELS.INFERRED,
      digestBound: false,
      frameSidecarBound: false,
      affineContractValidated: false,
      niftiAffineVerified: false,
      provenanceAuthenticated: false,
      anatomicalRegistrationVerified: false,
      summary:
        summary ||
        'Artifact omits coordinate metadata; MNI152NLin6Asym_mm is inferred solely from pipeline convention.',
    });
  }

  return Object.freeze({
    level: COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
    digestBound: false,
    frameSidecarBound: false,
    affineContractValidated: false,
    niftiAffineVerified: false,
    provenanceAuthenticated: false,
    anatomicalRegistrationVerified: false,
    summary: summary || 'No usable coordinate metadata found.',
  });
}

/**
 * Resolve PR #764 spatial adapter modules from caller injection or sibling
 * dynamic imports without duplicating `#764` validators.
 */
export async function resolveSpatialAdapters(injected = {}) {
  let connectomeAdapter = injected.connectomeAdapter || null;
  let volumetricAdapter = injected.volumetricAdapter || null;

  if (!connectomeAdapter) {
    try {
      connectomeAdapter = await import('./connectome_atlas_adapter.mjs');
    } catch (_) {
      connectomeAdapter = null;
    }
  }
  if (!volumetricAdapter) {
    try {
      volumetricAdapter = await import('./volumetric_overlay_adapter.mjs');
    } catch (_) {
      volumetricAdapter = null;
    }
  }

  return {
    connectomeAdapter,
    volumetricAdapter,
    hasPR764Adapters: Boolean(connectomeAdapter && volumetricAdapter),
  };
}

function buildAbstain(code, reason, evidenceTier, extras = {}) {
  return {
    status: 'ABSTAIN',
    code,
    reason,
    coordinateEvidence:
      extras.coordinateEvidence ||
      classifyCoordinateEvidence({
        available: evidenceTier !== COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
        conventionInferred: evidenceTier === COORDINATE_EVIDENCE_LEVELS.INFERRED,
        declaredInArtifact: evidenceTier === COORDINATE_EVIDENCE_LEVELS.DECLARED,
        summary: reason,
      }),
    evidence: null,
    nativeSpaceOption: extras.nativeSpaceOption || {
      available: false,
      reason: 'Separate native-space viewing unavailable.',
    },
    aborted: Boolean(extras.aborted),
    stale: Boolean(extras.stale),
    governance: GOVERNANCE_ENVELOPE,
  };
}

function parseJsonSafe(raw) {
  if (typeof raw !== 'string') return { ok: false, value: null };
  try {
    return { ok: true, value: JSON.parse(raw) };
  } catch (_) {
    return { ok: false, value: null };
  }
}

async function resolveInputValue(valueOrLoader, signal) {
  if (typeof valueOrLoader === 'function') {
    return await valueOrLoader(signal);
  }
  return valueOrLoader;
}

function checkActive(signal, generationFn, startGen) {
  if (signal?.aborted) {
    return { ok: false, type: 'ABORTED' };
  }
  if (generationFn && generationFn() !== startGen) {
    return { ok: false, type: 'STALE' };
  }
  return { ok: true };
}

/**
 * Evaluate and verify a connectome artifact + frame sidecar + per-subject
 * provenance envelope for `mountUnifiedConnectome`, reusing `#752`'s
 * `prepareNativeConnectome` and `#762` optional provenance fields.
 */
export async function evaluateConnectomeEvidence(request = {}, signal, generationState = null) {
  const startGen = generationState ? generationState.read() : 0;
  const genFn = generationState ? generationState.read : null;

  const guard = () => checkActive(signal, genFn, startGen);
  let state = guard();
  if (!state.ok) {
    return buildAbstain(
      state.type === 'ABORTED' ? 'ABORTED' : 'STALE_RESPONSE',
      state.type === 'ABORTED' ? 'Connectome evidence load aborted.' : 'Connectome evidence load superseded before start.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: state.type === 'ABORTED', stale: state.type === 'STALE' }
    );
  }

  const rawArtifact = await resolveInputValue(
    request.artifactJson !== undefined ? request.artifactJson : request.loadArtifact,
    signal
  );
  state = guard();
  if (!state.ok) {
    return buildAbstain(
      state.type === 'ABORTED' ? 'ABORTED' : 'STALE_RESPONSE',
      'Connectome artifact response discarded because request was cancelled or superseded.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: state.type === 'ABORTED', stale: state.type === 'STALE' }
    );
  }

  const artifactJson =
    typeof rawArtifact === 'string'
      ? rawArtifact
      : rawArtifact && typeof rawArtifact === 'object'
        ? JSON.stringify(rawArtifact)
        : null;
  if (!nonEmptyText(artifactJson)) {
    return buildAbstain(
      'CONNECTOME_ARTIFACT_UNAVAILABLE',
      'No connectome JSON artifact returned by configured source.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }

  const parsedArtifact = parseJsonSafe(artifactJson);
  if (!parsedArtifact.ok || !parsedArtifact.value || typeof parsedArtifact.value !== 'object') {
    return buildAbstain(
      'MALFORMED_CONNECTOME_ARTIFACT_JSON',
      'Connectome artifact is not valid JSON.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }
  const payload = parsedArtifact.value;

  if (payload.status === 'unavailable') {
    return buildAbstain(
      'CONNECTOME_BACKEND_UNAVAILABLE',
      payload.reason || 'Backend reported connectome dataset status=unavailable.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }

  // Strictly keep ds005917 subject-native KMeans separate from Schaefer/MNI.
  const isNativeKMeans =
    payload.dataset === 'ds005917' ||
    (Array.isArray(payload.subjects) &&
      payload.subjects.some((s) => s?.conditions && (s.conditions.drug || s.conditions.placebo)));
  if (isNativeKMeans) {
    const validFirstSubject = payload.subjects?.find((s) => {
      const d = s?.conditions?.drug?.graph;
      const p = s?.conditions?.placebo?.graph;
      return (d && validGraph(d)) || (p && validGraph(p));
    });
    return buildAbstain(
      'NATIVE_KMEANS_INCOMPATIBLE_WITH_SCHAEFER_MNI',
      'ds005917 uses unnormalized subject-native KMeans parcellations and must remain separate from Schaefer-100 / MNI152NLin6Asym connectome display.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      {
        coordinateEvidence: classifyCoordinateEvidence({
          available: true,
          nativeUnstandardized: true,
          summary: 'ds005917 KMeans centroids are unnormalized native-subject clusters with no anatomical atlas correspondence.',
        }),
        nativeSpaceOption: validFirstSubject
          ? {
              available: true,
              viewMode: 'NATIVE_KMEANS_SUBJECT_SPACE',
              viewerRoute: `/fmri-connectome?dataset=ds005917&subject=${encodeURIComponent(validFirstSubject.id)}`,
              subjectId: validFirstSubject.id,
              note: 'Use the separate ds005917 KMeans native viewer instead of Schaefer/MNI overlay.',
            }
          : { available: false, reason: 'No valid ds005917 KMeans graph found.' },
      }
    );
  }

  if (!validConnectomeEnvelope(payload) || !payload.subjects.every((s) => validSchaefer100Graph(s.graph))) {
    return buildAbstain(
      'INVALID_SCHAEFER_CONNECTOME_ENVELOPE',
      'Connectome payload does not match the ds006644 Schaefer-100 envelope contract.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }

  const targetSubjectId = nonEmptyText(request.subjectId) ? request.subjectId : payload.subjects[0].id;
  const targetRecord = payload.subjects.find((s) => s.id === targetSubjectId);
  if (!targetRecord) {
    return buildAbstain(
      'SUBJECT_NOT_FOUND',
      `Requested subject '${targetSubjectId}' was not found in connectome artifact.`,
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }

  const declaredInPayload =
    Boolean(payload.coordinate_frame) || Boolean(targetRecord.graph.coordinate_frame);
  const exportProvenance = await resolveInputValue(request.exportProvenance, signal);
  state = guard();
  if (!state.ok) {
    return buildAbstain(
      state.type === 'ABORTED' ? 'ABORTED' : 'STALE_RESPONSE',
      'Request cancelled or superseded while checking optional export provenance.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: state.type === 'ABORTED', stale: state.type === 'STALE' }
    );
  }

  if (exportProvenance && exportProvenance.schema_version === EXPORT_PROVENANCE_SCHEMA) {
    if (
      exportProvenance.dataset_id !== payload.dataset ||
      exportProvenance.subject_id !== targetRecord.id ||
      exportProvenance.session !== payload.session ||
      exportProvenance.group !== targetRecord.group
    ) {
      return buildAbstain(
        'EXPORT_PROVENANCE_IDENTITY_CONFLICT',
        `nts.spatial-export-provenance/v1 metadata does not match subject '${targetRecord.id}' (${payload.dataset}/${payload.session}).`,
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
      );
    }
  }

  const rawFrameEvidence = await resolveInputValue(
    request.frameEvidenceJson !== undefined ? request.frameEvidenceJson : request.loadFrameEvidence,
    signal
  );
  state = guard();
  if (!state.ok) {
    return buildAbstain(
      state.type === 'ABORTED' ? 'ABORTED' : 'STALE_RESPONSE',
      'Request cancelled or superseded while loading frame sidecar.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: state.type === 'ABORTED', stale: state.type === 'STALE' }
    );
  }

  const rawEnvelope = await resolveInputValue(
    request.provenanceEnvelope !== undefined ? request.provenanceEnvelope : request.loadProvenanceEnvelope,
    signal
  );
  state = guard();
  if (!state.ok) {
    return buildAbstain(
      state.type === 'ABORTED' ? 'ABORTED' : 'STALE_RESPONSE',
      'Request cancelled or superseded while loading provenance envelope.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: state.type === 'ABORTED', stale: state.type === 'STALE' }
    );
  }

  const legacyViewerOption = {
    available: true,
    viewMode: 'SEPARATE_LEGACY_CONNECTOME_PREVIEW',
    viewerRoute: '/static/unified_connectome.html',
    subjectId: targetRecord.id,
    requiresUnverifiedPreviewNotice: true,
    note: 'Legacy export lacks artifact-bound frame sidecar; inspect only in separate unverified preview.',
  };

  const frameEvidenceJson =
    typeof rawFrameEvidence === 'string'
      ? rawFrameEvidence
      : rawFrameEvidence && typeof rawFrameEvidence === 'object'
        ? JSON.stringify(rawFrameEvidence)
        : null;

  if (!nonEmptyText(frameEvidenceJson) || !rawEnvelope || typeof rawEnvelope !== 'object') {
    const hasDeclared = declaredInPayload || Boolean(exportProvenance?.coordinate_frame);
    const tier = hasDeclared
      ? COORDINATE_EVIDENCE_LEVELS.DECLARED
      : COORDINATE_EVIDENCE_LEVELS.INFERRED;
    const code = hasDeclared
      ? 'DECLARED_ONLY_FRAME_EVIDENCE_INSUFFICIENT'
      : 'LEGACY_FRAME_EVIDENCE_UNAVAILABLE';
    const reason = hasDeclared
      ? 'Artifact/export metadata declares a coordinate frame, but lacks digest-bound nts.native-connectome-frame/v1 + provenance envelope required by mountUnifiedConnectome.'
      : 'Legacy ds006644 export omits frame evidence and digest provenance (MNI152NLin6Asym_mm is only inferred by convention); refusing promotion into unified workstation.';
    return buildAbstain(code, reason, tier, {
      coordinateEvidence: classifyCoordinateEvidence({
        available: true,
        declaredInArtifact: declaredInPayload,
        exportProvenanceDeclared: Boolean(exportProvenance?.coordinate_frame),
        conventionInferred: !hasDeclared,
        summary: reason,
      }),
      nativeSpaceOption: legacyViewerOption,
    });
  }

  const selector = {
    dataset: payload.dataset,
    atlas: payload.atlas,
    session: payload.session,
    subject_id: targetRecord.id,
    group: targetRecord.group,
  };
  const threshold = request.threshold ?? 0.3;

  // Reuse #752's exact prepareNativeConnectome validator rather than duplicating digest checks.
  const prepared = await prepareNativeConnectome({
    artifactJson,
    frameEvidenceJson,
    provenanceEnvelope: rawEnvelope,
    selector,
    subjectId: targetRecord.id,
    threshold,
  });
  state = guard();
  if (!state.ok) {
    return buildAbstain(
      state.type === 'ABORTED' ? 'ABORTED' : 'STALE_RESPONSE',
      'Request cancelled or superseded during digest verification.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: state.type === 'ABORTED', stale: state.type === 'STALE' }
    );
  }

  if (prepared.status !== 'READY') {
    const parsedSidecar = parseJsonSafe(frameEvidenceJson);
    const partialDeclared = Boolean(parsedSidecar.value?.coordinate_frame || declaredInPayload);
    return buildAbstain(
      String(prepared.reason || 'NATIVE_CONNECTOME_VALIDATION_FAILED').toUpperCase(),
      `Connectome evidence failed prepareNativeConnectome validation: ${prepared.reason}.`,
      partialDeclared ? COORDINATE_EVIDENCE_LEVELS.DECLARED : COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { nativeSpaceOption: { available: false, reason: 'Digest or provenance mismatch invalidates native display.' } }
    );
  }

  // Cross-check optional #762 spatial-export-provenance artifact digest when provided.
  if (exportProvenance?.source_sha256) {
    if (exportProvenance.source_sha256.toLowerCase() !== prepared.metadata.source_sha256) {
      return buildAbstain(
        'EXPORT_PROVENANCE_DIGEST_MISMATCH',
        'nts.spatial-export-provenance/v1 source_sha256 does not match verified artifact digest.',
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
      );
    }
  }

  const boundRow = resolveNativeProvenance(rawEnvelope, selector);
  const unboundSubjectIds = payload.subjects
    .filter((s) => s.id !== targetRecord.id)
    .map((s) => s.id);

  const coordinateEvidence = classifyCoordinateEvidence({
    available: true,
    digestBound: true,
    frameSidecarBound: true,
    provenanceEnvelopeBound: Boolean(boundRow),
    declaredInArtifact: declaredInPayload,
    exportProvenanceDeclared: Boolean(exportProvenance?.coordinate_frame),
    summary:
      'Artifact JSON, nts.native-connectome-frame/v1 sidecar, graph_sha256, and nts.native-connectome-provenance/v1 selector passed prepareNativeConnectome verification; physical anatomical registration remains unverified.',
  });

  return {
    status: 'READY',
    coordinateEvidence,
    evidence: {
      artifactJson,
      frameEvidenceJson,
      provenanceEnvelope: JSON.parse(JSON.stringify(rawEnvelope)),
    },
    evidenceMetadata: {
      schemaVersion: FRAME_SIDECAR_SCHEMA,
      boundSubjectId: targetRecord.id,
      unboundSubjectIds,
      singleSubjectSidecarLimitation:
        unboundSubjectIds.length > 0
          ? 'nts.native-connectome-frame/v1 binds one subject graph per sidecar; switching mountUnifiedConnectome to another subject requires a subject-matching sidecar.'
          : null,
      selector,
      metadata: prepared.metadata,
      exportProvenanceChecked: Boolean(exportProvenance),
    },
    nativeSpaceOption: {
      available: true,
      viewMode: 'NATIVE_MNI152NLin6Asym_DIGEST_BOUND',
      viewerModule: 'unified_native_connectome_scene.mjs',
      subjectId: targetRecord.id,
      coordinateFrame: NATIVE_MNI_FRAME,
      note: 'Render via mountUnifiedConnectome in declared MNI152NLin6Asym_mm without anatomical overlay.',
    },
    governance: GOVERNANCE_ENVELOPE,
  };
}

/**
 * Create an explicit `loadEvidence(signal)` loader directly compatible with
 * `mountUnifiedConnectome(host, { onSelect, signal, loadEvidence })`, adding
 * cancellation and monotonic stale-response protection.
 */
export function createConnectomeEvidenceLoader(options = {}) {
  let generation = 0;
  let activeController = null;
  let lastOutcome = null;

  const cancel = (reason = 'ABORTED') => {
    generation += 1;
    if (activeController) {
      activeController.abort(reason);
      activeController = null;
    }
  };

  async function evaluate(callerSignal, perCallOverrides = {}) {
    cancel('SUPERSEDED');
    const myGen = generation;
    const controller = new AbortController();
    activeController = controller;

    let abortListener = null;
    if (callerSignal) {
      if (callerSignal.aborted) {
        controller.abort(callerSignal.reason || 'ABORTED');
      } else {
        abortListener = () => controller.abort(callerSignal.reason || 'ABORTED');
        callerSignal.addEventListener('abort', abortListener, { once: true });
      }
    }

    try {
      const outcome = await evaluateConnectomeEvidence(
        { ...options, ...perCallOverrides },
        controller.signal,
        { read: () => generation, expected: myGen }
      );
      if (myGen !== generation && outcome.status === 'READY') {
        lastOutcome = buildAbstain(
          'STALE_RESPONSE',
          'Superseded by newer connectome evidence load.',
          COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
          { stale: true }
        );
        return lastOutcome;
      }
      lastOutcome = outcome;
      return outcome;
    } finally {
      if (callerSignal && abortListener) {
        callerSignal.removeEventListener('abort', abortListener);
      }
      if (activeController === controller) {
        activeController = null;
      }
    }
  }

  /**
   * Direct `loadEvidence(signal)` entrypoint expected by `mountUnifiedConnectome`.
   * Throws structured Error on ABSTAIN so `mountUnifiedConnectome` transitions
   * cleanly to `{ status: 'ABSTAIN', reason }` instead of failing on JSON.parse.
   */
  async function loadEvidence(callerSignal) {
    const outcome = await evaluate(callerSignal);
    if (outcome.status !== 'READY' || !outcome.evidence) {
      const err = new Error(outcome.code || outcome.reason || 'NATIVE_FRAME_EVIDENCE_UNAVAILABLE');
      err.code = outcome.code;
      err.reason = outcome.reason;
      err.coordinateEvidence = outcome.coordinateEvidence;
      err.nativeSpaceOption = outcome.nativeSpaceOption;
      err.abstained = true;
      throw err;
    }
    return {
      ...outcome.evidence,
      evidenceMetadata: outcome.evidenceMetadata,
    };
  }

  loadEvidence.evaluate = evaluate;
  loadEvidence.cancel = cancel;
  loadEvidence.getLastOutcome = () => lastOutcome;
  return loadEvidence;
}

/**
 * Evaluate a NIfTI-1 binary buffer or volume descriptor across `#752`
 * (`native_volume/adapter.mjs`) and `#764` (`volumetric_overlay_adapter.mjs`)
 * with unified cancellation/stale-load tickets and 4-tier evidence classification.
 */
export async function evaluateVolumetricInterop(request = {}) {
  const {
    niftiBuffer,
    volumeInput,
    overlayBuffer,
    overlayInput,
    targetFrame,
    nativeVolumeView,
    signal,
    metadata = {},
    overlayMetadata = {},
    adapters = {},
  } = request;

  let ticket = null;
  if (nativeVolumeView && typeof nativeVolumeView.beginLoad === 'function') {
    ticket = nativeVolumeView.beginLoad();
    if (!ticket) {
      return buildAbstain(
        'NATIVE_VOLUME_VIEW_DESTROYED',
        'Cannot start volumetric load because native volume view has been destroyed.',
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
      );
    }
  }

  const effectiveSignal = ticket?.signal || signal;
  const abortedNow = () => Boolean(effectiveSignal?.aborted || signal?.aborted);

  if (abortedNow()) {
    ticket?.fail?.();
    return buildAbstain(
      'ABORTED',
      'Volumetric load aborted before parsing.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: true }
    );
  }

  let parsedBase = null;
  let baseDescriptor = volumeInput || null;
  let nativeVoxelCandidate = volumeInput?.kind === 'native-voxel-volume' ? volumeInput : null;

  if (niftiBuffer) {
    const rawBuf = typeof niftiBuffer === 'function' ? await niftiBuffer(effectiveSignal) : niftiBuffer;
    if (abortedNow()) {
      ticket?.fail?.();
      return buildAbstain(
        'ABORTED',
        'Volumetric load aborted during NIfTI buffer acquisition.',
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
        { aborted: true }
      );
    }
    parsedBase = parseSyntheticNifti1Buffer(rawBuf, metadata);
    if (!parsedBase.ok) {
      ticket?.fail?.();
      return buildAbstain(
        parsedBase.code,
        parsedBase.reason,
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
      );
    }
    baseDescriptor = parsedBase.volumeDescriptor;
    nativeVoxelCandidate = parsedBase.nativeVoxelVolume;
  }

  // Case 1: Single native scanner-anatomical slice display via #752's native_volume/adapter.mjs
  const isSingleNativeDisplay =
    !overlayBuffer && !overlayInput && (!targetFrame || targetFrame === 'SUBJECT_NATIVE_T1W');

  if (isSingleNativeDisplay && nativeVoxelCandidate && !request.requireOverlayValidator) {
    const nativeCheck = validateNativeVolume(nativeVoxelCandidate);
    if (nativeCheck.status !== 'AVAILABLE') {
      ticket?.fail?.();
      return buildAbstain(
        'NATIVE_VOLUME_VALIDATION_FAILED',
        nativeCheck.reason,
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
      );
    }

    if (ticket) {
      const completeRes = ticket.complete(nativeVoxelCandidate);
      if (completeRes.status !== 'AVAILABLE') {
        return buildAbstain(
          'STALE_VOLUME_LOAD',
          completeRes.reason || 'Native volume load ticket was superseded or cancelled.',
          COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
          { stale: true }
        );
      }
    }

    const originVoxel = [0, 0, 0];
    const cornerVoxel = nativeCheck.volume.shape.slice(0, 3).map((d) => Math.max(0, d - 1));
    const originWorld = voxelToWorld(nativeCheck.volume.affineMM, originVoxel);
    const cornerWorld = voxelToWorld(nativeCheck.volume.affineMM, cornerVoxel);
    const backOrigin = worldToNearestVoxel(
      nativeCheck.volume.affineMM,
      originWorld,
      nativeCheck.volume.shape
    );

    return {
      status: 'RENDERABLE',
      mode: 'NATIVE_SCANNER_VOLUME',
      nativeVolume: nativeCheck.volume,
      parsedNifti: parsedBase
        ? {
            sformCode: parsedBase.sformCode,
            qformCode: parsedBase.qformCode,
            spatialUnit: parsedBase.spatialUnit,
            temporalUnit: parsedBase.temporalUnit,
            qfac: parsedBase.qfac,
            handedness: parsedBase.handedness,
          }
        : null,
      roundtripSample: { originVoxel, originWorld, cornerWorld, backOrigin },
      coordinateEvidence: classifyCoordinateEvidence({
        available: true,
        niftiAffineVerified: true,
        declaredInArtifact: true,
        summary:
          'Scanner-anatomical NIfTI affine (code=1), spatial units, voxel buffer length, and inverse mapping verified via native_volume/adapter.mjs.',
      }),
      governance: GOVERNANCE_ENVELOPE,
    };
  }

  // Case 2: Cross-frame, sform/qform overlay, MNI template, mask, or GLB gating -> delegate to #764.
  const { volumetricAdapter } = await resolveSpatialAdapters(adapters);
  if (abortedNow()) {
    ticket?.fail?.();
    return buildAbstain(
      'ABORTED',
      'Volumetric evaluation aborted while resolving PR #764 volumetric adapter.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: true }
    );
  }
  if (!volumetricAdapter || typeof volumetricAdapter.prepareVolumetricOverlay !== 'function') {
    ticket?.fail?.();
    return buildAbstain(
      'DEPENDENCY_SPATIAL_ADAPTERS_UNAVAILABLE',
      `Volumetric overlay/cross-frame validation requires PR #764 volumetric_overlay_adapter.mjs (${DEPENDENCY_SHAS.spatial_adapters_pr764_head}).`,
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }

  let parsedOverlay = null;
  let overlayDescriptor = overlayInput || null;
  if (overlayBuffer) {
    const rawOverlayBuf = typeof overlayBuffer === 'function' ? await overlayBuffer(effectiveSignal) : overlayBuffer;
    if (abortedNow()) {
      ticket?.fail?.();
      return buildAbstain(
        'ABORTED',
        'Volumetric load aborted during overlay NIfTI buffer acquisition.',
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
        { aborted: true }
      );
    }
    parsedOverlay = parseSyntheticNifti1Buffer(rawOverlayBuf, overlayMetadata);
    if (!parsedOverlay.ok) {
      ticket?.fail?.();
      return buildAbstain(
        parsedOverlay.code,
        `Overlay NIfTI decode failed: ${parsedOverlay.reason}`,
        COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
      );
    }
    overlayDescriptor = parsedOverlay.volumeDescriptor;
  }

  const overlayRes = volumetricAdapter.prepareVolumetricOverlay({
    ...request,
    baseVolume: baseDescriptor,
    overlayVolume: overlayDescriptor,
  });

  if (overlayRes.status !== 'RENDERABLE') {
    ticket?.fail?.();
    return {
      ...overlayRes,
      coordinateEvidence: classifyCoordinateEvidence({
        available: Boolean(overlayRes.nativeSpaceOption?.available),
        declaredInArtifact: Boolean(baseDescriptor?.sformCode || baseDescriptor?.qformCode),
        summary: overlayRes.reason,
      }),
    };
  }

  return {
    ...overlayRes,
    parsedBaseNifti: parsedBase
      ? {
          sformCode: parsedBase.sformCode,
          qformCode: parsedBase.qformCode,
          qfac: parsedBase.qfac,
          handedness: parsedBase.handedness,
        }
      : null,
    parsedOverlayNifti: parsedOverlay
      ? {
          sformCode: parsedOverlay.sformCode,
          qformCode: parsedOverlay.qformCode,
          qfac: parsedOverlay.qfac,
          handedness: parsedOverlay.handedness,
        }
      : null,
    coordinateEvidence: classifyCoordinateEvidence({
      available: true,
      niftiAffineVerified: true,
      affineContractValidated: Boolean(overlayRes.registration),
      declaredInArtifact: true,
      summary:
        'Volumetric affine, xyzt_units, orientation evidence, mask, and overlay compatibility validated via PR #764 volumetric_overlay_adapter.',
    }),
  };
}

/**
 * Orchestrate PR #764 connectome interoperability alongside `#752` frame-evidence
 * checks without duplicating either PR's validators.
 */
export async function evaluateWorkstationConnectomeInterop(request = {}) {
  const { adapters = {}, signal } = request;
  if (signal?.aborted) {
    return buildAbstain(
      'ABORTED',
      'Connectome interoperability evaluation aborted.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: true }
    );
  }

  const { connectomeAdapter } = await resolveSpatialAdapters(adapters);
  if (!connectomeAdapter || typeof connectomeAdapter.evaluateConnectomeInteroperability !== 'function') {
    return buildAbstain(
      'DEPENDENCY_SPATIAL_ADAPTERS_UNAVAILABLE',
      `Connectome cross-frame/Schaefer interoperability requires PR #764 connectome_atlas_adapter.mjs (${DEPENDENCY_SHAS.spatial_adapters_pr764_head}).`,
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
    );
  }

  if (signal?.aborted) {
    return buildAbstain(
      'ABORTED',
      'Connectome interoperability evaluation aborted.',
      COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE,
      { aborted: true }
    );
  }

  const res = await connectomeAdapter.evaluateConnectomeInteroperability(request);
  const prov = res.provenance || {};
  const level =
    res.status === 'ABSTAIN' && res.code === 'UNDECLARED_COORDINATE_FRAME_CONVENTION_ONLY'
      ? COORDINATE_EVIDENCE_LEVELS.INFERRED
      : res.status === 'ABSTAIN' && prov.declaredFrame == null
        ? COORDINATE_EVIDENCE_LEVELS.UNAVAILABLE
        : classifyCoordinateEvidence({
            available: res.status === 'RENDERABLE' || Boolean(res.nativeSpaceOption?.available),
            digestBound: Boolean(prov.digestBound),
            frameSidecarBound: Boolean(prov.digestBound),
            provenanceEnvelopeBound: Boolean(prov.digestBound),
            affineContractValidated: Boolean(prov.registrationContractValidated),
            declaredInArtifact: Boolean(prov.declaredFrame),
            conventionInferred:
              prov.coordinateStatus === 'CONVENTION_INFERRED_UNDECLARED',
            nativeUnstandardized:
              prov.coordinateStatus === 'NATIVE_UNNORMALIZED_KMEANS',
            summary: prov.reason || res.reason,
          }).level;

  return {
    ...res,
    coordinateEvidence: {
      level,
      anatomicalRegistrationVerified: false,
      provenanceAuthenticated: false,
      summary: prov.reason || res.reason || 'Evaluated via PR #764 connectome_atlas_adapter.',
    },
  };
}
