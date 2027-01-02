import {nativeArtifactDigest, nativeGraphDigest, prepareNativeConnectome} from '../native_connectome_layer.mjs';

// Assemble declarations only from an existing artifact and independently
// supplied frame evidence. This cannot establish registration or authenticate
// either source. No network or file writes are performed.
export async function assembleConnectomeEvidence({artifactJson, declarations}={}) {
  const abstain=reason=>({status:'ABSTAIN',reason});
  if (typeof artifactJson!=='string' || !Array.isArray(declarations) || !declarations.length)
    return abstain('missing_evidence');
  try {
    const supplied=JSON.parse(JSON.stringify(declarations));
    const artifact=JSON.parse(artifactJson), artifactHash=await nativeArtifactDigest(artifactJson);
    if (!artifactHash || !Array.isArray(artifact.subjects) || artifact.status!=='available')
      return abstain('invalid_artifact_envelope');
    const records=[], sidecars=Object.create(null), seen=new Set();
    for (const item of supplied) {
      if (!item || typeof item.frameEvidenceJson!=='string' ||
          typeof item.source_ref!=='string' || !item.source_ref.trim() ||
          typeof item.frame_evidence_ref!=='string' || !item.frame_evidence_ref.trim())
        return abstain('missing_evidence');
      const frame=JSON.parse(item.frameEvidenceJson);
      const selector=Object.fromEntries(['dataset','atlas','session','subject_id','group'].map(k=>[k,frame[k]]));
      const key=JSON.stringify([selector.dataset,selector.atlas,selector.session,selector.subject_id]);
      if (seen.has(key) || Object.hasOwn(sidecars,item.frame_evidence_ref)) return abstain('duplicate_evidence');
      seen.add(key);
      const row={...selector,source_ref:item.source_ref,source_sha256:artifactHash,
        graph_sha256:frame.graph_sha256,coordinate_frame:frame.coordinate_frame,
        units:frame.units,orientation:frame.orientation,frame_evidence_ref:item.frame_evidence_ref,
        frame_evidence_sha256:await nativeArtifactDigest(item.frameEvidenceJson)};
      const checked=await prepareNativeConnectome({artifactJson,frameEvidenceJson:item.frameEvidenceJson,
        subjectId:selector.subject_id,provenance:row,threshold:artifact.edge_threshold});
      if (checked.status!=='READY') return abstain(checked.reason);
      const subject=artifact.subjects.find(s=>s.id===selector.subject_id);
      if (!subject || await nativeGraphDigest(subject.graph)!==row.graph_sha256)
        return abstain('graph_digest_mismatch');
      records.push(row); sidecars[item.frame_evidence_ref]=item.frameEvidenceJson;
    }
    return {status:'BOUND_DECLARATIONS',artifactSha256:artifactHash,
      provenanceEnvelope:{schema_version:'nts.native-connectome-provenance/v1',records},
      frameEvidenceByRef:sidecars,provenance_authenticated:false,
      anatomical_registration_verified:false,scientific_pass:false};
  } catch (_) { return abstain('invalid_evidence'); }
}
