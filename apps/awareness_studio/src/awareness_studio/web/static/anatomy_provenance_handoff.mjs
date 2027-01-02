// Byte-bound handoff for the committed reference asset. The host supplies the
// existing anatomy validators; no transform is inferred or installed here.
const failure=reason=>({status:'UNAVAILABLE',reason,allowOverlay:false});
const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
const bytes=x=>x instanceof ArrayBuffer?new Uint8Array(x):
  ArrayBuffer.isView(x)?new Uint8Array(x.buffer,x.byteOffset,x.byteLength):null;
// Declared in the pinned anatomy/ATTRIBUTION.md. The aggregate model license
// does not replace the source atlas terms or the HCP acknowledgment.
const sourceTerms=Object.freeze({
  'Z-Anatomy / BodyParts3D':{license:'CC-BY-SA-4.0',credit:'Z-Anatomy contributors; BodyParts3D (DBCLS)',hcp:false},
  'CIT168 (Pauli 2018)':{license:'CC-BY-4.0',credit:'Pauli, Nili & Tyszka 2018',hcp:true},
  'CIT168 amygdala (Tyszka 2016)':{license:'CC-BY-SA-4.0',credit:'Tyszka & Pauli 2016',hcp:true},
  'Najdenovska 2018':{license:'CC-BY-SA-4.0',credit:'Najdenovska et al. 2018',hcp:true},
  'Neudorfer 2020':{license:'CC-BY-4.0',credit:'Neudorfer et al. 2020',hcp:true}
});

export async function buildReferenceAnatomyHandoff({glbBytes,manifestBytes,provenance,hierarchy,subtle=globalThis.crypto?.subtle}={}) {
  const pinned=provenance?.COMMITTED_BRAIN_GLB_METADATA;
  if(!pinned || typeof provenance.buildBrainGlbReferenceDescriptor!=='function' ||
    typeof hierarchy?.auditGlbAndManifestSemantics!=='function' || !subtle?.digest)
    return failure('Existing validators and SHA-256 capability required.');
  const g=bytes(glbBytes),m=bytes(manifestBytes);
  if(!g || !m || g.byteLength!==pinned.brain_glb_bytes || !m.byteLength || m.byteLength>2097152)
    return failure('Missing or unexpected committed asset bytes.');
  // Snapshot before asynchronous hashing to bind the exact bytes parsed below.
  const glb=g.slice(),manifest=m.slice();
  try {
    const [gh,mh]=await Promise.all([glb,manifest].map(b=>subtle.digest('SHA-256',b)));
    const glbSha256=hex(gh),manifestSha256=hex(mh);
    if(glbSha256!==pinned.brain_glb_sha256 || manifestSha256!==pinned.manifest_sha256)
      return failure('Committed reference asset digest mismatch.');
    const data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(manifest));
    const descriptor=provenance.buildBrainGlbReferenceDescriptor(data,{glbSha256,manifestSha256});
    const audit=hierarchy.auditGlbAndManifestSemantics(glb.buffer,data);
    if(!descriptor.ok || !audit.ok || !audit.alignment_ok ||
      audit.glb_mesh_count!==pinned.expected_mesh_count ||
      descriptor.descriptor.mesh_count!==pinned.expected_mesh_count)
      return failure('Reference descriptor or mesh alignment failed.');
    const sourceCounts=descriptor.source_provenance.by_source;
    if(Object.keys(sourceCounts).some(s=>!Object.hasOwn(sourceTerms,s)))
      return failure('Unknown source attribution.');
    const attribution=Object.entries(sourceCounts).map(([source,count])=>({
      source,count,...sourceTerms[source],
      additionalTerms:sourceTerms[source].hcp?pinned.additional_terms:null,
      acknowledgment:sourceTerms[source].hcp?provenance.HCP_ACKNOWLEDGMENT_TEXT:null
    }));
    return {
      status:'REFERENCE_ONLY',schemaVersion:'nts.reference-anatomy-handoff/v1',
      assetId:descriptor.descriptor.asset_id,glbSha256,manifestSha256,
      meshCount:audit.glb_mesh_count,sourceCounts,attribution,
      license:pinned.license,additionalTerms:pinned.additional_terms,
      attributionPath:'anatomy/ATTRIBUTION.md',
      frame:{id:pinned.coordinate_frame,unit:pinned.units,orientation:pinned.orientation,
        basis:pinned.units_basis},
      registrationStatus:pinned.registration_status,allowOverlay:false,
      readiness:{anatomicalRegistrationVerified:false,
        missingEvidence:[...provenance.REQUIRED_EXTERNAL_REGISTRATION_EVIDENCE]},
      governance:{...provenance.getGovernanceEnvelope()}
    };
  } catch {return failure('Reference verification failed.');}
}
