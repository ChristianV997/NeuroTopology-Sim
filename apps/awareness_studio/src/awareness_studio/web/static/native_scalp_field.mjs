import { projectedBandValues, validRendererExtras } from './unified_atlas_bridge.mjs';

// Schematic sensor-plane display, not cortical localization or registration.
const FRAME='sensor_2d_projection_of_standard_1020_montage';
export const MEASURED_SPATIAL_SOURCE='tools/stream_pitnn_cohort_ds005620.py --export-spatial';
export function declaredDataMode(artifact) {
  return artifact?.source===MEASURED_SPATIAL_SOURCE ? 'measured' : null;
}
const BANDS=['delta','theta','alpha','beta','gamma_low'];
const text=v=>typeof v==='string' && v.length>0 && v===v.trim();
const sha=v=>typeof v==='string' && /^[a-f0-9]{64}$/i.test(v);
const stop=reason=>({status:'ABSTAIN',reason,zones:[]});

export async function scalpArtifactDigest(json) {
  if (typeof json!=='string' || !globalThis.crypto?.subtle) return null;
  const hash=await globalThis.crypto.subtle.digest('SHA-256',new TextEncoder().encode(json));
  return Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('');
}

/** Prepare only the producer's zone means and centroids in the native 2D
 * sensor projection. No electrode values or 3D transforms are inferred.
 * requestId is an opaque caller generation, echoed for stale-result rejection.
 * provenance is caller-declared, not authenticated by this function.
 */
export async function prepareNativeScalpField(request={}) {
  try {
    const {artifactJson,provenance,subjectId,condition,band,requestId}=request;
    if (typeof artifactJson!=='string' || !provenance || !text(provenance.source_ref) ||
        !sha(provenance.artifact_sha256) || !['measured','synthetic','fixture'].includes(provenance.data_mode) ||
        provenance.coordinate_frame!==FRAME || provenance.units!=='relative_power' ||
        provenance.dataset!=='ds005620' || !text(subjectId) || !['awake','sedated'].includes(condition) ||
        !BANDS.includes(band) || !Number.isSafeInteger(requestId) || requestId<0) return stop('invalid_request_or_provenance');
    const meta={...provenance};
    if (meta.subject_id!==subjectId || meta.condition!==condition) return stop('selection_identity_conflict');
    const artifact=JSON.parse(artifactJson);
    if (artifact.status!=='available' || artifact.coordinate_frame!==FRAME || !text(artifact.source) ||
        (meta.data_mode==='measured' && artifact.source!==MEASURED_SPATIAL_SOURCE) ||
        !Array.isArray(artifact.subjects) || artifact.subject_count!==artifact.subjects.length) return stop('invalid_artifact');
    const ids=new Set();
    for (const subject of artifact.subjects) {
      if (!text(subject?.subject_id) || ids.has(subject.subject_id)) return stop('duplicate_or_invalid_subject');
      ids.add(subject.subject_id);
    }
    const snap=artifact.subjects.find(s=>s.subject_id===subjectId)?.conditions?.[condition];
    if (!snap || snap.subject_id!==subjectId || snap.condition!==condition || snap.coordinate_frame!==FRAME ||
        snap.quality_control?.all_finite!==true || !validRendererExtras(snap)) return stop('unbound_snapshot');
    const zones=snap.zone_band_power;
    if (!zones || typeof zones!=='object' || Array.isArray(zones) || !Object.keys(zones).length) return stop('no_zone_field');
    for (const z of Object.values(zones)) {
      if (!z || !z.bands_power_rel || Object.entries(z.bands_power_rel).some(([k,v])=>
        !BANDS.includes(k) || (v!==null && (!Number.isFinite(v) || v<0 || v>1)))) return stop('invalid_zone_value');
    }
    const values=projectedBandValues(zones,band);
    const result=values.map(v=>({...v,position:v.value===null?null:zones[v.zone].centroid_xy.slice()}));
    if (await scalpArtifactDigest(artifactJson)!==meta.artifact_sha256.toLowerCase()) return stop('artifact_digest_mismatch');
    if (!result.some(z=>z.value!==null)) return stop('no_positioned_band_values');
    return {status:'READY',requestId,zones:result,metadata:{dataset:meta.dataset,subject_id:subjectId,condition,band,
      identity_kind:'scalp_zone',electrode_values_available:false,
      coordinate_frame:FRAME,units:'relative_power',data_mode:meta.data_mode,source_ref:meta.source_ref,
      artifact_sha256:meta.artifact_sha256.toLowerCase(),display_mode:'scalp_zone_schematic',
      anatomical_registration_verified:false,provenance_authenticated:false},standing:'HOLD / CONDITIONAL',
      scientific_pass:false,asankhata_firewall_intact:true,numerical_mode:'DIAGNOSTIC_FLOAT_ONLY'};
  } catch (_) { return stop('invalid_scalp_contract'); }
}

// Async callers must compare the generation AND selection before displaying.
export function isCurrentScalpField(result,selection) {
  return result?.status==='READY' && Number.isSafeInteger(selection?.requestId) &&
    result.requestId===selection.requestId && result.metadata.subject_id===selection.subjectId &&
    result.metadata.condition===selection.condition && result.metadata.band===selection.band;
}
