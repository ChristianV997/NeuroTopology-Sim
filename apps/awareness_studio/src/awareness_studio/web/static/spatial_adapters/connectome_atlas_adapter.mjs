import '../anatomy_coordinate_transforms.js';
import {
  boundParcelSelection,
  consistentSchaefer100Graphs,
  parcelSelection,
  validConnectomeEnvelope,
  validGraph,
  validSchaefer100Graph,
} from '../unified_atlas_bridge.mjs';
import { prepareSceneLayer } from '../unified_scene_layers.mjs';
import { nativeGraphDigest } from '../native_connectome_layer.mjs';

/**
 * Functional Connectome Interoperability Adapter for NeuroTopology-Sim.
 *
 * Bridges ds006644 (Schaefer-100 declared MNI152NLin6Asym), ds005917 (native
 * unnormalized KMeans), and registered GLB_SCENE_LOCAL targets without false
 * spatial fusion or arbitrary rescaling across MNI, fsaverage, or GLB.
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

export const SCHAEFER100_EXPECTED_COUNT = 100;
export const SCHAEFER100_ATLAS_ID = 'Schaefer2018_100Parcels_7Networks';
export const MNI152NLIN6ASYM_FRAME = 'MNI152NLin6Asym';
export const MNI152NLIN6ASYM_MM_FRAME = 'MNI152NLin6Asym_mm';

export const CONNECTOME_COORDINATE_STATUSES = Object.freeze({
  NATIVE_UNNORMALIZED_KMEANS: 'NATIVE_UNNORMALIZED_KMEANS',
  CONVENTION_INFERRED_UNDECLARED: 'CONVENTION_INFERRED_UNDECLARED',
  DECLARED_MNI_UNVERIFIED_ANATOMY: 'DECLARED_MNI_UNVERIFIED_ANATOMY',
  AFFINE_CONTRACT_VERIFIED_NOT_ANATOMICALLY_CERTIFIED:
    'AFFINE_CONTRACT_VERIFIED_NOT_ANATOMICALLY_CERTIFIED',
});

const SCHAEFER_7N_RE = /^7Networks_(LH|RH)_([A-Za-z0-9]+)_([0-9]+)(?:_(.+))?$/;
const VARIANT_HEMI_RE = /^(LH|RH)_([A-Za-z0-9]+)_([0-9]+)(?:_(.+))?$/;

const nonEmptyText = (v) => typeof v === 'string' && v.trim().length > 0 && v === v.trim();
const isSha256 = (v) => typeof v === 'string' && /^[a-f0-9]{64}$/i.test(v);
const isFiniteNumber = (v) => typeof v === 'number' && Number.isFinite(v);
const hasOwnIndex = (arr, i) => Object.prototype.hasOwnProperty.call(arr, i);

function normalizeFrameName(frame) {
  if (!nonEmptyText(frame)) return null;
  if (frame === MNI152NLIN6ASYM_MM_FRAME) return MNI152NLIN6ASYM_FRAME;
  return frame;
}

function validateDenseBooleanMask(mask, expectedLength) {
  if (!Array.isArray(mask) || mask.length !== expectedLength || expectedLength <= 0) {
    return {
      ok: false,
      code: 'MISSING_OR_INVALID_MASK',
      reason: `Expected dense boolean parcel mask of length ${expectedLength}.`,
    };
  }
  const retainedIndices = [];
  const maskedOutIndices = [];
  for (let i = 0; i < mask.length; i += 1) {
    if (!hasOwnIndex(mask, i) || typeof mask[i] !== 'boolean') {
      return {
        ok: false,
        code: 'MISSING_OR_INVALID_MASK',
        reason: `Parcel mask contains sparse or non-boolean entry at index ${i}; missing parcels are never inferred as zero.`,
      };
    }
    if (mask[i]) retainedIndices.push(i);
    else maskedOutIndices.push(i);
  }
  if (retainedIndices.length === 0) {
    return {
      ok: false,
      code: 'NO_UNMASKED_PARCELS',
      reason: 'All parcels were excluded by the mask; refusing to render an empty connectome.',
    };
  }
  return { ok: true, retainedIndices, maskedOutIndices };
}

function defaultAbstain(code, reason, details = {}, nativeSpaceOption = null) {
  return {
    status: 'ABSTAIN',
    code,
    reason,
    details,
    nodes: [],
    edges: [],
    nativeSpaceOption:
      nativeSpaceOption || {
        available: false,
        reason: 'Separate native-space viewing unavailable because native connectome contract failed validation.',
      },
    governance: GOVERNANCE_ENVELOPE,
  };
}

/**
 * Parse Schaefer 100-parcel / Yeo 7-network label structure without claiming
 * physical voxel/surface registration.
 */
export function parseSchaefer100Metadata(labels, expectedAtlas = SCHAEFER100_ATLAS_ID) {
  if (!Array.isArray(labels) || labels.length === 0) {
    return {
      valid: false,
      code: 'MISSING_PARCEL_LABELS',
      parcelCount: 0,
      lhCount: 0,
      rhCount: 0,
      unknownCount: 0,
      networks: {},
      namingConvention: 'NONE',
      correspondenceType: 'NONE',
      verifiedAgainstNiftiMask: false,
      parcels: [],
    };
  }

  let lhCount = 0;
  let rhCount = 0;
  let unknownCount = 0;
  let strict7NCount = 0;
  let variantCount = 0;
  const networks = Object.create(null);
  const seenLabels = new Set();
  let hasDuplicates = false;
  const parcels = [];

  for (let i = 0; i < labels.length; i += 1) {
    if (!hasOwnIndex(labels, i) || !nonEmptyText(labels[i])) {
      return {
        valid: false,
        code: 'MALFORMED_PARCEL_LABEL',
        parcelCount: labels.length,
        lhCount,
        rhCount,
        unknownCount: labels.length - i,
        networks: {},
        namingConvention: 'INVALID',
        correspondenceType: 'NONE',
        verifiedAgainstNiftiMask: false,
        parcels: [],
      };
    }
    const raw = labels[i];
    if (seenLabels.has(raw)) hasDuplicates = true;
    seenLabels.add(raw);

    let match = SCHAEFER_7N_RE.exec(raw);
    let convention = 'YEO_7NETWORKS';
    if (match) {
      strict7NCount += 1;
    } else {
      match = VARIANT_HEMI_RE.exec(raw);
      if (match) {
        convention = 'VARIANT_HEMI_LABEL';
        variantCount += 1;
      } else {
        convention = 'NON_STANDARD_OR_SYNTHETIC_LABEL';
      }
    }

    const hemisphere = match ? match[1] : 'UNKNOWN';
    const network = match ? match[2] : 'UNKNOWN';
    const parcelOrderInNetwork = match ? Number(match[3]) : null;
    const sublabel = match && match[4] ? match[4] : null;

    if (hemisphere === 'LH') lhCount += 1;
    else if (hemisphere === 'RH') rhCount += 1;
    else unknownCount += 1;

    networks[network] = (networks[network] || 0) + 1;
    parcels.push({
      index: i,
      label: raw,
      hemisphere,
      network,
      parcelOrderInNetwork,
      sublabel,
      namingConvention: convention,
    });
  }

  let namingConvention = 'NON_STANDARD_OR_SYNTHETIC';
  if (strict7NCount === labels.length) namingConvention = 'YEO_7NETWORKS';
  else if (strict7NCount + variantCount === labels.length) namingConvention = 'MIXED_HEMI_LABELS';

  return {
    valid: !hasDuplicates && labels.length === SCHAEFER100_EXPECTED_COUNT,
    hasDuplicates,
    expectedAtlas,
    parcelCount: labels.length,
    lhCount,
    rhCount,
    unknownCount,
    networks: Object.freeze({ ...networks }),
    namingConvention,
    correspondenceType: 'LABEL_DECLARED_ONLY',
    verifiedAgainstNiftiMask: false,
    parcels,
  };
}

/**
 * Determine whether spatial metadata is only convention-implied by pipeline
 * defaults, explicitly declared in payload/provenance, or checked against a
 * cross-frame registration contract. Never certifies physical anatomy.
 */
export function classifyConnectomeCoordinates({
  dataset,
  payload,
  graph,
  provenance,
  registrationContract,
  crossFrameValidated = false,
} = {}) {
  const effectiveDataset = dataset || payload?.dataset || null;
  if (effectiveDataset === 'ds005917') {
    return {
      coordinateStatus: CONNECTOME_COORDINATE_STATUSES.NATIVE_UNNORMALIZED_KMEANS,
      declaredFrame: null,
      pipelineConventionFrame: 'SUBJECT_NATIVE_KMEANS',
      units: 'voxel_or_native_unstandardized',
      orientation: 'UNSPECIFIED',
      digestBound: false,
      registrationContractValidated: false,
      anatomicalRegistrationVerified: false,
      atlasCorrespondenceVerified: false,
      reason:
        'ds005917 uses subject-native KMeans parcellations without anatomical template normalization or shared parcel correspondence.',
    };
  }

  const envelopeFrame = payload?.coordinate_frame ?? null;
  const graphFrame = graph?.coordinate_frame ?? null;
  const provenanceFrame = provenance?.coordinate_frame ?? null;
  const declaredFrame = provenanceFrame || graphFrame || envelopeFrame || null;

  if (crossFrameValidated && registrationContract) {
    return {
      coordinateStatus: CONNECTOME_COORDINATE_STATUSES.AFFINE_CONTRACT_VERIFIED_NOT_ANATOMICALLY_CERTIFIED,
      declaredFrame: normalizeFrameName(declaredFrame) || MNI152NLIN6ASYM_FRAME,
      pipelineConventionFrame: MNI152NLIN6ASYM_FRAME,
      units: provenance?.units || 'mm',
      orientation: provenance?.orientation || 'RAS+',
      digestBound: isSha256(provenance?.graph_sha256),
      registrationContractValidated: true,
      anatomicalRegistrationVerified: false,
      atlasCorrespondenceVerified: false,
      reason:
        'Explicit 4x4 affine registration contract and SHA-256 bindings passed software checks; fiducial anatomical accuracy remains unverified.',
    };
  }

  if (declaredFrame) {
    return {
      coordinateStatus: CONNECTOME_COORDINATE_STATUSES.DECLARED_MNI_UNVERIFIED_ANATOMY,
      declaredFrame,
      pipelineConventionFrame: MNI152NLIN6ASYM_FRAME,
      units: provenance?.units || 'mm',
      orientation: provenance?.orientation || 'RAS+',
      digestBound: isSha256(provenance?.graph_sha256),
      registrationContractValidated: false,
      anatomicalRegistrationVerified: false,
      atlasCorrespondenceVerified: false,
      reason:
        'Coordinate frame is explicitly declared in JSON/provenance metadata, but no cross-frame affine or fiducial registration has been verified.',
    };
  }

  return {
    coordinateStatus: CONNECTOME_COORDINATE_STATUSES.CONVENTION_INFERRED_UNDECLARED,
    declaredFrame: null,
    pipelineConventionFrame: MNI152NLIN6ASYM_FRAME,
    units: 'mm (exporter convention only)',
    orientation: 'RAS+ (exporter convention only)',
    digestBound: false,
    registrationContractValidated: false,
    anatomicalRegistrationVerified: false,
    atlasCorrespondenceVerified: false,
    reason:
      'Legacy ds006644 export omits coordinate_frame, units, orientation, and atlas SHA-256; MNI152NLin6Asym_mm is inferred solely from stream_process_ds006644.py convention.',
  };
}

/**
 * Filter signed correlation edges by magnitude threshold and dense parcel mask,
 * reporting exact omitted counts without conflating functional correlations
 * with anatomical white-matter tracts.
 */
export function filterConnectomeEdges(edges, parcelCount, options = {}) {
  const { threshold = 0.3, exportFloor = null, mask = null, indexRemap = null } = options;
  if (!isFiniteNumber(threshold) || threshold < 0 || threshold > 1) {
    throw new RangeError('Connectome threshold must be finite and within [0, 1].');
  }
  const effectiveThreshold =
    isFiniteNumber(exportFloor) && threshold < exportFloor ? exportFloor : threshold;
  const thresholdClamped = isFiniteNumber(exportFloor) && threshold < exportFloor;

  const retained = [];
  let positiveCount = 0;
  let negativeCount = 0;
  let omittedByThreshold = 0;
  let omittedByMask = 0;
  let maxAbsWeight = 0;

  for (let i = 0; i < edges.length; i += 1) {
    const e = edges[i];
    if (
      !e ||
      !Number.isSafeInteger(e.source) ||
      !Number.isSafeInteger(e.target) ||
      e.source < 0 ||
      e.target < 0 ||
      e.source >= parcelCount ||
      e.target >= parcelCount ||
      e.source === e.target ||
      !isFiniteNumber(e.weight) ||
      Math.abs(e.weight) > 1
    ) {
      throw new RangeError(`Invalid edge at index ${i}.`);
    }

    if (mask && (!mask[e.source] || !mask[e.target])) {
      omittedByMask += 1;
      continue;
    }

    const absW = Math.abs(e.weight);
    if (e.weight === 0 || absW < effectiveThreshold) {
      omittedByThreshold += 1;
      continue;
    }

    const mappedSource = indexRemap ? indexRemap.get(e.source) : e.source;
    const mappedTarget = indexRemap ? indexRemap.get(e.target) : e.target;
    if (mappedSource === undefined || mappedTarget === undefined) {
      omittedByMask += 1;
      continue;
    }

    if (e.weight > 0) positiveCount += 1;
    else negativeCount += 1;
    if (absW > maxAbsWeight) maxAbsWeight = absW;

    retained.push({
      source: mappedSource,
      target: mappedTarget,
      sourceParcelIndex: e.source,
      targetParcelIndex: e.target,
      weight: e.weight,
      sign: e.weight > 0 ? 'positive' : 'negative',
      unit: 'pearson_r',
      interpretation: 'functional_correlation_not_structural_tract',
    });
  }

  return {
    edges: retained,
    effectiveThreshold,
    thresholdClamped,
    summary: {
      inputEdgeCount: edges.length,
      retainedEdgeCount: retained.length,
      positiveCount,
      negativeCount,
      omittedByThreshold,
      omittedByMask,
      maxAbsWeight,
      exportFloor: isFiniteNumber(exportFloor) ? exportFloor : null,
    },
  };
}

function buildDs005917Result(request) {
  const {
    payload,
    subjectId,
    condition = 'drug',
    targetFrame = 'SUBJECT_NATIVE_KMEANS',
    threshold = 0.3,
    mask,
    requireMask = false,
  } = request;

  if (!payload || typeof payload !== 'object') {
    return defaultAbstain('MISSING_PAYLOAD', 'Connectome payload object is required.');
  }
  if (payload.status === 'unavailable') {
    return defaultAbstain('PAYLOAD_UNAVAILABLE', payload.reason || 'ds005917 connectome export is unavailable.');
  }
  if (!Array.isArray(payload.subjects) || payload.subjects.length === 0) {
    return defaultAbstain('INVALID_CONNECTOME_ENVELOPE', 'ds005917 payload has no subject entries.');
  }
  if (!nonEmptyText(subjectId)) {
    return defaultAbstain('MISSING_SUBJECT_ID', 'A valid subjectId is required.');
  }
  if (!['drug', 'placebo'].includes(condition)) {
    return defaultAbstain('INVALID_CONDITION', `Unsupported ds005917 condition ${String(condition)}; expected drug or placebo.`);
  }

  const seenSubjects = new Set();
  for (const s of payload.subjects) {
    if (!s || !nonEmptyText(s.id) || seenSubjects.has(s.id)) {
      return defaultAbstain('DUPLICATE_OR_INVALID_SUBJECT_ID', 'Subject roster contains missing or duplicate IDs.');
    }
    seenSubjects.add(s.id);
  }

  const record = payload.subjects.find((s) => s.id === subjectId);
  if (!record) {
    return defaultAbstain('SUBJECT_NOT_FOUND', `Subject ${subjectId} is not present in ds005917 payload.`);
  }

  const condEntry = record.conditions?.[condition];
  const graph = condEntry?.graph;
  if (!graph || !validGraph(graph)) {
    return defaultAbstain('MISSING_OR_INVALID_GRAPH', `Subject ${subjectId} (${condition}) lacks a valid native KMeans graph.`);
  }

  const parcelCount = graph.centroids.length;
  let activeMask = null;
  if (mask !== undefined || requireMask) {
    const maskCheck = validateDenseBooleanMask(mask, parcelCount);
    if (!maskCheck.ok) {
      return defaultAbstain(maskCheck.code, maskCheck.reason, { subjectId, condition });
    }
    activeMask = mask;
  }

  const exportFloor = isFiniteNumber(graph.edge_threshold) ? graph.edge_threshold : 0.3;
  if (threshold < exportFloor && !request.clampThresholdToExportFloor) {
    return defaultAbstain(
      'THRESHOLD_BELOW_EXPORT_FLOOR',
      `Requested threshold ${threshold} is below ds005917 export floor ${exportFloor}; omitted weak edges cannot be reconstructed.`,
      { requestedThreshold: threshold, exportFloor }
    );
  }

  const nativeOption = {
    available: true,
    viewMode: 'NATIVE_KMEANS_SUBJECT_SPACE',
    coordinateFrame: 'SUBJECT_NATIVE_KMEANS',
    viewerRoute: `/fmri-connectome?dataset=ds005917&subject=${encodeURIComponent(subjectId)}&condition=${encodeURIComponent(condition)}`,
    subjectId,
    condition,
    parcelCount,
    effectiveThreshold: Math.max(threshold, exportFloor),
    note: 'Subject-native KMeans graph only. No anatomical atlas, MNI, fsaverage, or GLB correspondence exists.',
  };

  if (targetFrame !== 'SUBJECT_NATIVE_KMEANS') {
    return defaultAbstain(
      'UNNORMALIZED_NATIVE_PARCELS_NOT_ATLAS_COMPATIBLE',
      `Refusing to fuse ds005917 native KMeans connectome for ${subjectId} (${condition}) into ${targetFrame}; KMeans clusters lack standardized anatomical coordinates.`,
      { dataset: 'ds005917', subjectId, condition, targetFrame },
      nativeOption
    );
  }

  const indexRemap = activeMask ? new Map() : null;
  const nodes = [];
  for (let i = 0; i < parcelCount; i += 1) {
    if (activeMask && !activeMask[i]) continue;
    const renderIndex = nodes.length;
    if (indexRemap) indexRemap.set(i, renderIndex);
    nodes.push({
      index: renderIndex,
      sourceParcelIndex: i,
      label: graph.labels[i],
      nativeCentroid: graph.centroids[i].slice(),
      targetPoint: graph.centroids[i].slice(),
      hemisphere: 'UNKNOWN',
      network: 'KMEANS_NATIVE',
    });
  }

  const filtered = filterConnectomeEdges(graph.edges, parcelCount, {
    threshold,
    exportFloor,
    mask: activeMask,
    indexRemap,
  });

  const coordClass = classifyConnectomeCoordinates({ dataset: 'ds005917', payload, graph });
  return {
    status: 'RENDERABLE',
    mode: 'NATIVE_KMEANS_ONLY',
    dataset: 'ds005917',
    atlas: 'subject_native_kmeans',
    session: null,
    subjectId,
    condition,
    targetFrame: 'SUBJECT_NATIVE_KMEANS',
    units: 'native_kmeans_arbitrary',
    orientation: 'UNSPECIFIED',
    nodes,
    edges: filtered.edges,
    edgeSummary: filtered.summary,
    thresholdClamped: filtered.thresholdClamped,
    schaeferMetadata: null,
    provenance: {
      ...coordClass,
      exportThresholdFloor: exportFloor,
      effectiveThreshold: filtered.effectiveThreshold,
      maskApplied: Boolean(activeMask),
      retainedParcelCount: nodes.length,
    },
    nativeSpaceOption: nativeOption,
    governance: GOVERNANCE_ENVELOPE,
  };
}

/**
 * Evaluate interoperability for a functional connectome targeting either native
 * MNI152NLin6Asym display or registered GLB_SCENE_LOCAL overlay, returning
 * RENDERABLE geometry only when contracts hold and otherwise returning ABSTAIN
 * plus an explicit separate native-space fallback offer when warranted.
 */
export async function evaluateConnectomeInteroperability(request = {}) {
  try {
    if (!request || typeof request !== 'object') {
      return defaultAbstain('INVALID_REQUEST', 'Connectome interoperability request must be an object.');
    }

    const {
      dataset,
      payload,
      subjectId,
      expectedGroup,
      expectedSession,
      targetFrame = MNI152NLIN6ASYM_FRAME,
      threshold = 0.3,
      clampThresholdToExportFloor = false,
      mask,
      requireMask,
      requireCohortConsistency = true,
      requireCanonicalSchaeferLabels = false,
      acceptConventionDeclaredFrame = false,
      provenance,
      sourceAsset,
      targetAsset,
      geometryBinding,
      registrationContract,
      transformContract,
      evaluationTimeIso,
    } = request;

    if (!isFiniteNumber(threshold) || threshold < 0 || threshold > 1) {
      return defaultAbstain(
        'INVALID_THRESHOLD',
        'Correlation threshold must be a finite number in [0, 1].',
        { threshold }
      );
    }

    if (dataset && payload?.dataset && dataset !== payload.dataset) {
      return defaultAbstain(
        'DATASET_IDENTITY_MISMATCH',
        `Requested dataset '${dataset}' does not match payload dataset '${payload.dataset}'.`,
        { requestedDataset: dataset, payloadDataset: payload.dataset }
      );
    }

    const resolvedDataset = dataset || payload?.dataset;
    if (resolvedDataset === 'ds005917') {
      return buildDs005917Result(request);
    }

    if (!payload || typeof payload !== 'object') {
      return defaultAbstain('MISSING_PAYLOAD', 'Connectome payload object is required.');
    }
    if (payload.status === 'unavailable') {
      return defaultAbstain(
        'PAYLOAD_UNAVAILABLE',
        payload.reason || 'Functional connectome payload reported status=unavailable.'
      );
    }
    if (!validConnectomeEnvelope(payload)) {
      return defaultAbstain(
        'INVALID_CONNECTOME_ENVELOPE',
        'Payload failed ds006644 Schaefer-100 connectome envelope validation (dataset/atlas/session/subjects/centroids/edges).'
      );
    }
    if (!nonEmptyText(subjectId)) {
      return defaultAbstain('MISSING_SUBJECT_ID', 'A valid trimmed subjectId is required.');
    }

    if (expectedSession && payload.session !== expectedSession) {
      return defaultAbstain(
        'SESSION_MISMATCH',
        `Expected session '${expectedSession}', found '${payload.session}'.`,
        { expectedSession, payloadSession: payload.session }
      );
    }

    const record = payload.subjects.find((s) => s.id === subjectId);
    if (!record || !validSchaefer100Graph(record.graph)) {
      return defaultAbstain(
        'SUBJECT_NOT_FOUND',
        `Subject '${subjectId}' does not exist in payload or lacks a valid Schaefer-100 graph.`,
        { subjectId }
      );
    }

    if (expectedGroup && record.group !== expectedGroup) {
      return defaultAbstain(
        'SUBJECT_GROUP_CONFLICT',
        `Subject '${subjectId}' belongs to group '${record.group}', conflicting with requested group '${expectedGroup}'.`,
        { subjectId, expectedGroup, recordGroup: record.group }
      );
    }

    if (requireCohortConsistency && !consistentSchaefer100Graphs(payload.subjects)) {
      return defaultAbstain(
        'INCONSISTENT_COHORT_ATLAS_TOPOLOGY',
        'Subjects within ds006644 payload do not share identical Schaefer-100 parcel labels and centroids.'
      );
    }

    // Snapshot caller-mutable arrays before async digest checks.
    const graphSnapshot = {
      centroids: record.graph.centroids.map((p) => p.slice()),
      labels: record.graph.labels.slice(),
      edges: record.graph.edges.map((e) => ({ source: e.source, target: e.target, weight: e.weight })),
      coordinate_frame: record.graph.coordinate_frame,
      edge_threshold: record.graph.edge_threshold,
    };

    if (
      graphSnapshot.coordinate_frame != null &&
      graphSnapshot.coordinate_frame !== MNI152NLIN6ASYM_MM_FRAME &&
      graphSnapshot.coordinate_frame !== MNI152NLIN6ASYM_FRAME
    ) {
      return defaultAbstain(
        'CONFLICTING_GRAPH_COORDINATE_FRAME',
        `Subject graph declares '${graphSnapshot.coordinate_frame}', incompatible with Schaefer MNI152NLin6Asym.`,
        { graphCoordinateFrame: graphSnapshot.coordinate_frame }
      );
    }

    const schaeferMetadata = parseSchaefer100Metadata(graphSnapshot.labels, payload.atlas);
    if (!schaeferMetadata.valid) {
      return defaultAbstain('INVALID_SCHAEFER_LABELS', 'Graph labels do not form 100 unique parcel identifiers.');
    }
    if (requireCanonicalSchaeferLabels && schaeferMetadata.namingConvention !== 'YEO_7NETWORKS') {
      return defaultAbstain(
        'NON_CANONICAL_SCHAEFER_LABELS',
        `Parcel labels use naming convention '${schaeferMetadata.namingConvention}' rather than canonical 7Networks_LH/RH labels.`
      );
    }

    // Verify optional cryptographic provenance binding before offering any native fallback.
    if (provenance !== undefined) {
      if (
        !provenance ||
        !nonEmptyText(provenance.source_ref) ||
        !isSha256(provenance.source_sha256) ||
        !isSha256(provenance.graph_sha256) ||
        provenance.dataset !== payload.dataset ||
        provenance.atlas !== payload.atlas ||
        provenance.session !== payload.session ||
        provenance.subject_id !== record.id ||
        (provenance.group != null && provenance.group !== record.group) ||
        (provenance.coordinate_frame !== MNI152NLIN6ASYM_MM_FRAME &&
          provenance.coordinate_frame !== MNI152NLIN6ASYM_FRAME) ||
        provenance.units !== 'mm' ||
        provenance.orientation !== 'RAS+'
      ) {
        return defaultAbstain(
          'PROVENANCE_IDENTITY_CONFLICT',
          'Supplied connectome provenance declaration conflicts with payload subject/atlas/frame metadata.',
          { subjectId }
        );
      }

      const computedDigest = await nativeGraphDigest({
        centroids: graphSnapshot.centroids,
        labels: graphSnapshot.labels,
        edges: graphSnapshot.edges,
      });
      if (!computedDigest || computedDigest !== provenance.graph_sha256.toLowerCase()) {
        return defaultAbstain(
          'GRAPH_DIGEST_MISMATCH',
          'Exported Schaefer-100 graph bytes do not match declared graph_sha256; native fallback withheld to prevent corrupted display.',
          { subjectId }
        );
      }
    }

    const maskMandatory = requireMask ?? (targetFrame === 'GLB_SCENE_LOCAL' || mask !== undefined);
    let activeMask = null;
    if (maskMandatory || mask !== undefined) {
      const maskCheck = validateDenseBooleanMask(mask, graphSnapshot.centroids.length);
      if (!maskCheck.ok) {
        return defaultAbstain(maskCheck.code, maskCheck.reason, { subjectId });
      }
      activeMask = mask;
    }

    const exportFloor = isFiniteNumber(graphSnapshot.edge_threshold)
      ? graphSnapshot.edge_threshold
      : isFiniteNumber(payload.edge_threshold)
        ? payload.edge_threshold
        : null;
    if (isFiniteNumber(exportFloor) && threshold < exportFloor && !clampThresholdToExportFloor) {
      return defaultAbstain(
        'THRESHOLD_BELOW_EXPORT_FLOOR',
        `Requested threshold ${threshold} is below exported pruning floor ${exportFloor}; omitted edges cannot be recovered or treated as zero.`,
        { requestedThreshold: threshold, exportFloor }
      );
    }

    const coordClassification = classifyConnectomeCoordinates({
      dataset: payload.dataset,
      payload,
      graph: graphSnapshot,
      provenance,
    });

    const nativeSpaceOption = {
      available: true,
      viewMode: 'NATIVE_MNI152NLin6Asym',
      coordinateFrame: MNI152NLIN6ASYM_MM_FRAME,
      units: 'mm',
      orientation: 'RAS+',
      viewerModule: 'native_connectome_layer.mjs',
      viewerRoute: '/static/unified_connectome.html',
      subjectId: record.id,
      group: record.group,
      effectiveThreshold: isFiniteNumber(exportFloor) ? Math.max(threshold, exportFloor) : threshold,
      coordinateProvenance: coordClassification.coordinateStatus,
      requiresExplicitDeclaration:
        coordClassification.coordinateStatus === CONNECTOME_COORDINATE_STATUSES.CONVENTION_INFERRED_UNDECLARED,
      note: 'Display Schaefer-100 centroids in separate MNI152NLin6Asym space without warping or fusing to fsaverage or GLB anatomy.',
    };

    const normalizedTarget = normalizeFrameName(targetFrame);
    if (!normalizedTarget) {
      return defaultAbstain('INVALID_TARGET_FRAME', 'Target coordinate frame must be a non-empty string.', {}, nativeSpaceOption);
    }

    if (normalizedTarget === 'fsaverage' || normalizedTarget === 'fsaverage5') {
      return defaultAbstain(
        'CROSS_FRAME_RESCALING_FORBIDDEN',
        `Refusing to rescale or project MNI152NLin6Asym Schaefer-100 centroids onto ${targetFrame}; volumetric MNI centroids and cortical surface templates are distinct coordinate spaces.`,
        { sourceFrame: MNI152NLIN6ASYM_FRAME, targetFrame },
        nativeSpaceOption
      );
    }

    if (normalizedTarget === 'GLB_SCENE_LOCAL') {
      if (
        coordClassification.coordinateStatus === CONNECTOME_COORDINATE_STATUSES.CONVENTION_INFERRED_UNDECLARED &&
        !acceptConventionDeclaredFrame
      ) {
        return defaultAbstain(
          'UNDECLARED_SOURCE_COORDINATE_FRAME',
          'Legacy ds006644 export does not declare coordinate_frame, units, or orientation; refuse implicit promotion into GLB registration without explicit convention declaration.',
          { coordinateStatus: coordClassification.coordinateStatus },
          nativeSpaceOption
        );
      }

      if (!sourceAsset || sourceAsset.scope !== 'participant' || sourceAsset.subject_id !== record.id) {
        return defaultAbstain(
          'UNBOUND_PARTICIPANT_ASSET',
          `GLB overlay requires a participant-scoped sourceAsset matching subject '${record.id}'.`,
          { subjectId: record.id, sourceSubjectId: sourceAsset?.subject_id ?? null },
          nativeSpaceOption
        );
      }
      if (sourceAsset.dataset_id !== payload.dataset) {
        return defaultAbstain(
          'ASSET_DATASET_CONFLICT',
          `sourceAsset dataset '${sourceAsset.dataset_id}' conflicts with '${payload.dataset}'.`,
          {},
          nativeSpaceOption
        );
      }
      if (sourceAsset.session_id !== payload.session) {
        return defaultAbstain(
          'ASSET_SESSION_CONFLICT',
          `sourceAsset session '${sourceAsset.session_id}' conflicts with '${payload.session}'.`,
          {},
          nativeSpaceOption
        );
      }

      const sceneLayer = prepareSceneLayer({
        kind: 'schaefer100',
        graph: {
          ...graphSnapshot,
          coordinate_frame: MNI152NLIN6ASYM_MM_FRAME,
        },
        sourceAsset,
        targetAsset,
        geometryBinding,
        mask: activeMask,
        registrationContract,
        transformContract,
        evaluationTimeIso,
      });

      if (sceneLayer.status !== 'RENDERABLE') {
        return defaultAbstain(
          sceneLayer.reason?.toUpperCase?.() || 'SCENE_LAYER_REGISTRATION_ABSTAINED',
          `Cannot fuse Schaefer-100 connectome into GLB_SCENE_LOCAL: ${sceneLayer.reason}. Offer separate native MNI152NLin6Asym viewing instead.`,
          { upstreamReason: sceneLayer.reason, subjectId: record.id },
          nativeSpaceOption
        );
      }

      const indexRemap = new Map();
      const nodes = [];
      for (let i = 0; i < sceneLayer.sourceIndices.length; i += 1) {
        const srcIdx = sceneLayer.sourceIndices[i];
        indexRemap.set(srcIdx, i);
        const pMeta = schaeferMetadata.parcels[srcIdx];
        nodes.push({
          index: i,
          sourceParcelIndex: srcIdx,
          label: graphSnapshot.labels[srcIdx],
          nativeCentroid: graphSnapshot.centroids[srcIdx].slice(),
          targetPoint: sceneLayer.points[i].slice(),
          hemisphere: pMeta.hemisphere,
          network: pMeta.network,
          parcelOrderInNetwork: pMeta.parcelOrderInNetwork,
        });
      }

      const filtered = filterConnectomeEdges(graphSnapshot.edges, graphSnapshot.centroids.length, {
        threshold,
        exportFloor,
        mask: activeMask,
        indexRemap,
      });

      const registeredClass = classifyConnectomeCoordinates({
        dataset: payload.dataset,
        payload,
        graph: graphSnapshot,
        provenance,
        registrationContract,
        crossFrameValidated: true,
      });

      const { parcels: _omittedParcels, ...schaeferSummary } = schaeferMetadata;
      return {
        status: 'RENDERABLE',
        mode: 'REGISTERED_GLB_SCENE_OVERLAY',
        dataset: payload.dataset,
        atlas: payload.atlas,
        session: payload.session,
        subjectId: record.id,
        group: record.group,
        targetFrame: sceneLayer.target.coordinate_frame,
        units: sceneLayer.target.units,
        orientation: sceneLayer.target.orientation,
        overlayMode: sceneLayer.overlayMode,
        registration: sceneLayer.registration,
        nodes,
        edges: filtered.edges,
        edgeSummary: filtered.summary,
        thresholdClamped: filtered.thresholdClamped,
        schaeferMetadata: schaeferSummary,
        provenance: {
          ...registeredClass,
          sourceCoordinateFrame: MNI152NLIN6ASYM_FRAME,
          sourceUnits: sourceAsset.units,
          sourceOrientation: sourceAsset.orientation,
          targetAssetId: sceneLayer.target.asset_id,
          exportThresholdFloor: exportFloor,
          effectiveThreshold: filtered.effectiveThreshold,
          maskApplied: true,
          retainedParcelCount: nodes.length,
        },
        nativeSpaceOption,
        governance: GOVERNANCE_ENVELOPE,
      };
    }

    if (normalizedTarget !== MNI152NLIN6ASYM_FRAME) {
      return defaultAbstain(
        'COORDINATE_FRAME_MISMATCH',
        `Schaefer-100 centroids belong to ${MNI152NLIN6ASYM_FRAME} and cannot be placed in ${targetFrame} without an approved cross-frame contract.`,
        { sourceFrame: MNI152NLIN6ASYM_FRAME, targetFrame },
        nativeSpaceOption
      );
    }

    // Native MNI152NLin6Asym target display.
    if (
      coordClassification.coordinateStatus === CONNECTOME_COORDINATE_STATUSES.CONVENTION_INFERRED_UNDECLARED &&
      !acceptConventionDeclaredFrame
    ) {
      return defaultAbstain(
        'UNDECLARED_COORDINATE_FRAME_CONVENTION_ONLY',
        'Legacy ds006644 export omits coordinate_frame, units, and orientation. Supply explicit provenance or enable acceptConventionDeclaredFrame to view in separate MNI152NLin6Asym convention space.',
        { coordinateStatus: coordClassification.coordinateStatus },
        nativeSpaceOption
      );
    }

    const indexRemap = activeMask ? new Map() : null;
    const nodes = [];
    for (let i = 0; i < graphSnapshot.centroids.length; i += 1) {
      if (activeMask && !activeMask[i]) continue;
      const renderIdx = nodes.length;
      if (indexRemap) indexRemap.set(i, renderIdx);
      const pMeta = schaeferMetadata.parcels[i];
      nodes.push({
        index: renderIdx,
        sourceParcelIndex: i,
        label: graphSnapshot.labels[i],
        nativeCentroid: graphSnapshot.centroids[i].slice(),
        targetPoint: graphSnapshot.centroids[i].slice(),
        hemisphere: pMeta.hemisphere,
        network: pMeta.network,
        parcelOrderInNetwork: pMeta.parcelOrderInNetwork,
      });
    }

    const filtered = filterConnectomeEdges(graphSnapshot.edges, graphSnapshot.centroids.length, {
      threshold,
      exportFloor,
      mask: activeMask,
      indexRemap,
    });

    const { parcels: _omittedNativeParcels, ...schaeferSummary } = schaeferMetadata;
    return {
      status: 'RENDERABLE',
      mode: 'NATIVE_MNI_CONNECTOME',
      dataset: payload.dataset,
      atlas: payload.atlas,
      session: payload.session,
      subjectId: record.id,
      group: record.group,
      targetFrame: MNI152NLIN6ASYM_MM_FRAME,
      units: 'mm',
      orientation: 'RAS+',
      nodes,
      edges: filtered.edges,
      edgeSummary: filtered.summary,
      thresholdClamped: filtered.thresholdClamped,
      schaeferMetadata: schaeferSummary,
      provenance: {
        ...coordClassification,
        exportThresholdFloor: exportFloor,
        effectiveThreshold: filtered.effectiveThreshold,
        maskApplied: Boolean(activeMask),
        retainedParcelCount: nodes.length,
      },
      nativeSpaceOption,
      governance: GOVERNANCE_ENVELOPE,
    };
  } catch (_) {
    return defaultAbstain(
      'INVALID_CONNECTOME_INTEROP_CONTRACT',
      'Unexpected error evaluating functional connectome interoperability contract.'
    );
  }
}

/**
 * Select or clear a parcel in a rendered connectome output, returning verified
 * label/coordinate/provenance and incident signed edges.
 */
export function selectConnectomeParcel(rendered, selectionInput) {
  if (!rendered || rendered.status !== 'RENDERABLE' || !Array.isArray(rendered.nodes)) {
    return {
      status: 'ABSTAIN',
      reason: 'CONNECTOME_NOT_RENDERABLE',
      selected: null,
      incidentEdges: [],
    };
  }

  if (selectionInput === null || selectionInput === undefined || selectionInput === '') {
    return {
      status: 'CLEARED',
      selected: null,
      incidentEdges: [],
      governance: GOVERNANCE_ENVELOPE,
    };
  }

  let index = null;
  let label = '';
  if (Number.isSafeInteger(selectionInput)) {
    index = selectionInput;
    label = rendered.nodes[index]?.label ?? '';
  } else if (typeof selectionInput === 'string') {
    const idx = rendered.nodes.findIndex((n) => n.label === selectionInput);
    index = idx >= 0 ? idx : -1;
    label = selectionInput;
  } else if (typeof selectionInput === 'object') {
    index = selectionInput.index ?? null;
    label = typeof selectionInput.label === 'string' ? selectionInput.label : '';
    if (selectionInput.subjectId && selectionInput.subjectId !== rendered.subjectId) {
      return {
        status: 'ABSTAIN',
        reason: 'SELECTION_SUBJECT_CONFLICT',
        selected: null,
        incidentEdges: [],
      };
    }
  } else {
    return {
      status: 'ABSTAIN',
      reason: 'INVALID_SELECTION_INPUT',
      selected: null,
      incidentEdges: [],
    };
  }

  if (index === null) {
    return {
      status: 'CLEARED',
      selected: null,
      incidentEdges: [],
      governance: GOVERNANCE_ENVELOPE,
    };
  }

  const graphForBridge = {
    labels: rendered.nodes.map((n) => n.label),
    centroids: rendered.nodes.map((n) => n.targetPoint),
    edges: rendered.edges,
  };
  const validFullSchaefer =
    rendered.nodes.length === SCHAEFER100_EXPECTED_COUNT &&
    boundParcelSelection(index, label, graphForBridge);
  const validMaskedSubset =
    rendered.nodes.length > 0 &&
    rendered.nodes.length < SCHAEFER100_EXPECTED_COUNT &&
    parcelSelection(index, rendered.nodes.length) === index &&
    validGraph(graphForBridge) &&
    rendered.nodes[index].label === label;

  if (!validFullSchaefer && !validMaskedSubset && rendered.dataset !== 'ds005917') {
    return {
      status: 'ABSTAIN',
      reason: 'PARCEL_INDEX_LABEL_MISMATCH',
      selected: null,
      incidentEdges: [],
    };
  }
  if (
    rendered.dataset === 'ds005917' &&
    (parcelSelection(index, rendered.nodes.length) !== index ||
      !validGraph(graphForBridge) ||
      rendered.nodes[index].label !== label)
  ) {
    return {
      status: 'ABSTAIN',
      reason: 'PARCEL_INDEX_LABEL_MISMATCH',
      selected: null,
      incidentEdges: [],
    };
  }

  const node = rendered.nodes[index];
  const incidentEdges = [];
  let positiveDegree = 0;
  let negativeDegree = 0;
  let absWeightSum = 0;

  for (const edge of rendered.edges) {
    if (edge.source !== index && edge.target !== index) continue;
    const neighborIdx = edge.source === index ? edge.target : edge.source;
    const neighbor = rendered.nodes[neighborIdx];
    if (edge.weight > 0) positiveDegree += 1;
    else negativeDegree += 1;
    absWeightSum += Math.abs(edge.weight);
    incidentEdges.push({
      neighborIndex: neighborIdx,
      neighborSourceParcelIndex: neighbor.sourceParcelIndex,
      neighborLabel: neighbor.label,
      neighborNetwork: neighbor.network,
      weight: edge.weight,
      sign: edge.sign,
      unit: edge.unit,
    });
  }

  incidentEdges.sort((a, b) => Math.abs(b.weight) - Math.abs(a.weight));
  return {
    status: 'SELECTED',
    selected: {
      ...node,
      subjectId: rendered.subjectId,
      targetFrame: rendered.targetFrame,
      coordinateProvenance: rendered.provenance?.coordinateStatus ?? null,
      anatomicalRegistrationVerified: Boolean(rendered.provenance?.anatomicalRegistrationVerified),
      degree: incidentEdges.length,
      positiveDegree,
      negativeDegree,
      meanAbsIncidentWeight: incidentEdges.length ? absWeightSum / incidentEdges.length : null,
    },
    incidentEdges,
    governance: GOVERNANCE_ENVELOPE,
  };
}
