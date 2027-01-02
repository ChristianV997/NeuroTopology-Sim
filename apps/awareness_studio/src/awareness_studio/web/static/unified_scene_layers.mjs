import './anatomy_coordinate_transforms.js';
import { validSchaefer100Graph } from './unified_atlas_bridge.mjs';

// Geometry eligibility only. Asset hashes and registration evidence are declarations
// supplied by the caller; this adapter does not authenticate their contents.
const text = v => typeof v === 'string' && v.trim().length > 0 && v === v.trim();
const digest = v => typeof v === 'string' && /^[a-f0-9]{64}$/i.test(v);
const own = (a, i) => Object.prototype.hasOwnProperty.call(a, i);
const stop = reason => ({ status: 'ABSTAIN', reason, points: [], sourceIndices: [] });
const scope = a => a && (a.scope === 'reference'
  ? text(a.reference_id) && a.dataset_id == null && a.subject_id == null && a.session_id == null && a.condition == null
  : a.scope === 'participant' && text(a.dataset_id) && text(a.subject_id) && text(a.session_id) &&
    text(a.condition) && a.reference_id == null);
const sameParticipant = (a, b) => a.scope === 'participant' && b.scope === 'participant' &&
  a.dataset_id === b.dataset_id && a.subject_id === b.subject_id && a.session_id === b.session_id && a.condition === b.condition;
const sameReference = (a, b) => a.scope === 'reference' && b.scope === 'reference' && a.reference_id === b.reference_id;
const sameAsset = (a, b) => a.asset_id === b.asset_id &&
  a.atlas_identity?.sha256?.toLowerCase() === b.atlas_identity?.sha256?.toLowerCase();
const boundGeometry = (g, a) => scope(g) && text(g.asset_id) && digest(g.sha256) &&
  g.asset_id === a.asset_id && g.sha256.toLowerCase() === a.atlas_identity.sha256.toLowerCase() &&
  g.coordinate_frame === a.coordinate_frame && g.units === a.units && g.orientation === a.orientation &&
  g.atlas_id === a.atlas_identity.atlas_id && g.atlas_version === a.atlas_identity.atlas_version &&
  (sameParticipant(g, a) || sameReference(g, a));

/**
 * Prepare explicit 3D points for a scene, never infer registration from a label.
 * sourceAsset/targetAsset follow anatomy_coordinate_transforms coordinate specs,
 * plus asset_id and scope (participant + dataset_id/subject_id/session_id/condition, or reference +
 * reference_id). mask is a dense boolean array. Graphs additionally require the
 * bridge's Schaefer-100 contract and an explicit MNI152NLin6Asym frame.
 * geometryBinding declares the geometry's source asset_id, sha256, coordinate
 * spec (including atlas_id/atlas_version) and scope;
 * targetAsset identifies the scene's explicitly defined GLB-local coordinates.
 */
export function prepareSceneLayer(request) {
  try {
    if (!request || typeof request !== 'object') return stop('invalid_request');
    const { kind, sourceAsset: src, targetAsset: dst, geometryBinding, mask, registrationContract,
      transformContract, evaluationTimeIso } = request;
    const tx = globalThis.NTSAnatomyTransforms;
    if (!tx) return stop('transform_validator_unavailable');
    if (!scope(src) || !scope(dst) || !text(src.asset_id) || !text(dst.asset_id) ||
        !digest(src.atlas_identity?.sha256) || !digest(dst.atlas_identity?.sha256)) return stop('unbound_asset_identity');
    if (!boundGeometry(geometryBinding, src)) return stop('geometry_identity_conflict');
    if (dst.coordinate_frame !== 'GLB_SCENE_LOCAL') return stop('target_not_scene_local');
    // Cross-participant/session overlays are never authorized by an affine alone.
    if (dst.scope === 'participant' && !sameParticipant(src, dst)) return stop('participant_session_conflict');
    if (!tx.validateCoordinateSpec(src).ok || !tx.validateCoordinateSpec(dst).ok) return stop('invalid_coordinate_spec');
    let points;
    if (kind === 'points') points = request.points;
    else if (kind === 'schaefer100') {
      const graph = request.graph;
      if (!validSchaefer100Graph(graph) || graph.coordinate_frame !== 'MNI152NLin6Asym_mm' ||
          src.coordinate_frame !== 'MNI152NLin6Asym' || src.units !== 'mm' || src.orientation !== 'RAS+') {
        return stop('unbound_graph_geometry');
      }
      points = graph.centroids;
    } else return stop('unsupported_layer_kind');
    if (!Array.isArray(points) || !Array.isArray(mask) || points.length === 0 || mask.length !== points.length) {
      return stop('invalid_mask_or_points');
    }
    const retained = [], sourceIndices = [];
    for (let i = 0; i < points.length; i++) {
      if (!own(points, i) || !own(mask, i) || typeof mask[i] !== 'boolean') return stop('invalid_mask_or_points');
      if (!mask[i]) continue;
      const p = points[i];
      if (!Array.isArray(p) || p.length !== 3 || ![0, 1, 2].every(j => own(p, j) && Number.isFinite(p[j]))) {
        return stop('invalid_retained_point');
      }
      retained.push(p.slice()); sourceIndices.push(i);
    }
    if (!retained.length) return stop('no_unmasked_points');
    const identity = sameAsset(src, dst) && (sameParticipant(src, dst) || sameReference(src, dst));
    let registration = null;
    if (!identity || registrationContract != null || transformContract != null) {
      // Require an explicit evaluation time to make expiry checks reproducible.
      if (!text(evaluationTimeIso) || !Number.isFinite(Date.parse(evaluationTimeIso))) return stop('missing_evaluation_time');
      const check = tx.validateRegistrationContract(registrationContract, { sourceAsset: src, targetAsset: dst,
        transformContract, evaluationTimeIso, expectedSourceSha256: src.atlas_identity.sha256,
        expectedTargetSha256: dst.atlas_identity.sha256 });
      if (!check.ok) return stop(check.code || 'invalid_registration');
      registration = { contractId: check.contract_id, transformId: check.transform_id,
        evaluatedAt: check.validity.evaluated_at, provenance: check.provenance };
    }
    const result = tx.transformPointCloud(retained, src, dst, registration ? transformContract : undefined);
    if (!result.ok || !result.points.every(p => p.every(Number.isFinite)) || !Number.isFinite(result.roundtrip_max_error)) {
      return stop('transform_failed');
    }
    return { status: 'RENDERABLE', points: result.points.map(p => [...p]), sourceIndices,
      target: { coordinate_frame: dst.coordinate_frame, units: dst.units, orientation: dst.orientation,
        asset_id: dst.asset_id, scope: dst.scope, dataset_id: dst.dataset_id ?? null, subject_id: dst.subject_id ?? null,
        session_id: dst.session_id ?? null, condition: dst.condition ?? null, reference_id: dst.reference_id ?? null },
      registration, anatomicalRegistrationVerified: false, overlayMode: result.overlay_mode,
      standing: 'HOLD / CONDITIONAL', scientific_pass: false, asankhata_firewall_intact: true,
      numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY' };
  } catch (_) {
    // Malformed caller input or validator errors must never yield a displayable layer.
    return stop('invalid_layer_contract');
  }
}
