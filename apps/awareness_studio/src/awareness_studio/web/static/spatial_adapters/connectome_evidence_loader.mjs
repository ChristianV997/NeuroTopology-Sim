import { resolveNativeProvenance, nativeArtifactDigest, prepareNativeConnectome } from '../native_connectome_layer.mjs';
import { validateVolumeDescriptor } from './volumetric_overlay_adapter.mjs';
import { evaluateConnectomeInteroperability } from './connectome_atlas_adapter.mjs';

const hash = v => typeof v === 'string' && /^[a-f0-9]{64}$/i.test(v);
const id = v => typeof v === 'string' && v.length > 0 && v === v.trim();
const abortError = () => new DOMException('Evidence request aborted or superseded', 'AbortError');

/** Create a per-selection loader. The manifest and selector are caller supplied
 * declarations, not authenticated evidence. URLs must be same-origin relative
 * paths. No frame is inferred from the dataset or atlas name.
 *
 * manifest = {artifact:{url,sha256}, provenanceEnvelope, frameUrls:{[frame_evidence_ref]:url}}
 * loadEvidence(signal, selector) -> {artifactJson, frameEvidenceJson,
 * provenanceEnvelope, selector}. A fixed selector can be passed to the factory
 * for the mountUnifiedConnectome(host,{loadEvidence}) initial call. Selection
 * changes require a fresh call with the new selector and corresponding sidecar.
 */
export function createConnectomeEvidenceLoader({manifest, selector:initialSelector, fetchImpl=globalThis.fetch,
  baseUrl=globalThis.location?.href}={}) {
  // Snapshot declarations so mutation cannot change the evidence after selection.
  let config;
  try { config=JSON.parse(JSON.stringify(manifest)); } catch (_) { throw new Error('INVALID_EVIDENCE_MANIFEST'); }
  const initial=initialSelector && {...initialSelector};
  let generation=0, active=null;
  function checkedUrl(path) {
    if (!id(path) || !path.startsWith('/') || path.startsWith('//') || path.includes('\\')) throw new Error('INVALID_EVIDENCE_URL');
    const base=new URL(baseUrl), url=new URL(path,base);
    if (!['http:','https:'].includes(base.protocol) || url.origin!==base.origin || url.username || url.password || url.hash) throw new Error('INVALID_EVIDENCE_URL');
    return url.href;
  }
  async function read(path, expected, signal, maxBytes) {
    if (!hash(expected)) throw new Error('MISSING_RESOURCE_DIGEST');
    const response=await fetchImpl(checkedUrl(path),{signal,credentials:'same-origin',redirect:'error',cache:'no-store'});
    if (signal.aborted) throw abortError();
    if (!response.ok) throw new Error('EVIDENCE_FETCH_FAILED');
    const declared=response.headers?.get('content-length');
    if (declared!=null && (!/^\d+$/.test(declared) || Number(declared)>maxBytes)) throw new Error('EVIDENCE_TOO_LARGE');
    if (!response.body?.getReader) throw new Error('EVIDENCE_STREAM_UNAVAILABLE');
    const reader=response.body.getReader(), chunks=[]; let size=0;
    try {
      while (true) {
        const {done,value}=await reader.read();
        if (signal.aborted) throw abortError();
        if (done) break;
        size+=value.byteLength;
        if (size>maxBytes) throw new Error('EVIDENCE_TOO_LARGE');
        chunks.push(value);
      }
    } finally { try { await reader.cancel(); } catch (_) {} }
    const bytes=new Uint8Array(size); let offset=0;
    for (const chunk of chunks) { bytes.set(chunk,offset); offset+=chunk.byteLength; }
    if (signal.aborted) throw abortError();
    // Reject invalid UTF-8 and BOM rather than silently hashing different bytes.
    const value=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
    if (await nativeArtifactDigest(value)!==expected.toLowerCase()) throw new Error('RESOURCE_DIGEST_MISMATCH');
    if (signal.aborted) throw abortError();
    return value;
  }
  async function loadEvidence(signal, selector=initial) {
    const seq=++generation;
    active?.abort();
    const controller=new AbortController(); active=controller;
    const forward=()=>controller.abort();
    signal?.addEventListener('abort',forward,{once:true});
    if (signal?.aborted) controller.abort();
    try {
      selector=selector && {...selector};
      if (controller.signal.aborted) throw abortError();
      if (typeof fetchImpl!=='function' || !config?.artifact || !hash(config.artifact.sha256)) throw new Error('INVALID_EVIDENCE_MANIFEST');
      const row=resolveNativeProvenance(config.provenanceEnvelope,selector);
      if (!row || row.source_sha256?.toLowerCase()!==config.artifact.sha256.toLowerCase() ||
          !hash(row.frame_evidence_sha256) || !id(row.frame_evidence_ref) ||
          !Object.hasOwn(config.frameUrls??{},row.frame_evidence_ref)) throw new Error('UNBOUND_SUBJECT_EVIDENCE');
      const [artifactJson,frameEvidenceJson]=await Promise.all([
        read(config.artifact.url,config.artifact.sha256,controller.signal,8*1024*1024),
        read(config.frameUrls[row.frame_evidence_ref],row.frame_evidence_sha256,controller.signal,64*1024)
      ]);
      const checked=await prepareNativeConnectome({artifactJson,frameEvidenceJson,
        provenanceEnvelope:config.provenanceEnvelope,selector,subjectId:selector.subject_id});
      if (checked.status!=='READY') throw new Error(checked.reason||'EVIDENCE_REJECTED');
      const interop=await evaluateConnectomeInteroperability({dataset:selector.dataset,
        payload:JSON.parse(artifactJson),subjectId:selector.subject_id,expectedGroup:selector.group,
        expectedSession:selector.session,provenance:row,targetFrame:'MNI152NLin6Asym',threshold:0.3});
      if (controller.signal.aborted || seq!==generation) throw abortError();
      if (interop.status!=='RENDERABLE') throw new Error(interop.code||'INTEROP_REJECTED');
      return {artifactJson,frameEvidenceJson,provenanceEnvelope:structuredClone(config.provenanceEnvelope),selector:{...selector}};
    } finally {
      controller.abort(); // Stop the sibling fetch if either resource failed.
      signal?.removeEventListener('abort',forward);
      if (active===controller) active=null;
    }
  }
  loadEvidence.cancel=()=>{generation++;active?.abort();active=null;};
  return loadEvidence;
}

// Header-only validation delegates to #764. This does not load voxel data or
// authorize an overlay. Frame and orientation evidence remain caller declared.
export function validateNativeVolumeEvidence(descriptor, options={}) {
  return validateVolumeDescriptor(descriptor,options);
}
