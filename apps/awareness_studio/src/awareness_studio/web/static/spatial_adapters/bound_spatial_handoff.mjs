import {createConnectomeEvidenceLoader} from './connectome_evidence_loader.mjs';
import {prepareNativeNiftiHandoff} from './native_nifti_handoff.mjs';
import {prepareNativeConnectome} from '../native_connectome_layer.mjs';

const failure=reason=>({status:'ABSTAIN',reason,scientific_pass:false});
const fields=['dataset','atlas','session','subject_id','group'];
const text=v=>typeof v==='string' && v.length>0 && v===v.trim();

// Each request supersedes the previous one. No implicit fetch of volume bytes;
// the caller supplies an authorized byte provider and a reviewed binding.
export function createBoundSpatialHandoff({connectomeManifest,fetchImpl,baseUrl}={}) {
  const connectome=connectomeManifest
    ? createConnectomeEvidenceLoader({manifest:connectomeManifest,fetchImpl,baseUrl}) : null;
  let generation=0, active=null, disposed=false;
  function cancel() {
    generation++; active?.abort();active=null;connectome?.cancel();
  }
  async function run(signal,work) {
    if(disposed) return failure('DISPOSED');
    cancel();
    const ticket=generation, controller=new AbortController();
    active=controller;
    const forward=()=>controller.abort();
    signal?.addEventListener('abort',forward,{once:true});
    if(signal?.aborted) controller.abort();
    try {
      if(controller.signal.aborted) return failure('ABORTED');
      const result=await work(controller.signal);
      if(controller.signal.aborted || ticket!==generation) return failure('STALE_OR_ABORTED');
      return result;
    } catch (_) {
      return failure(controller.signal.aborted || ticket!==generation?'STALE_OR_ABORTED':'HANDOFF_REJECTED');
    } finally {
      signal?.removeEventListener('abort',forward);
      if(active===controller) active=null;
    }
  }
  function loadConnectome(selector,signal) {
    const selection=selector && Object.fromEntries(fields.map(k=>[k,selector[k]]));
    return run(signal,async s=>{
      if(!connectome || !selection || !fields.every(k=>text(selection[k]))) return failure('MISSING_CONNECTOME_BINDING');
      const evidence=await connectome(s,selection);
      const checked=await prepareNativeConnectome({...evidence,subjectId:selection.subject_id});
      if(checked.status!=='READY') return failure(checked.reason||'CONNECTOME_REJECTED');
      return {status:'AVAILABLE',kind:'connectome',evidence,metadata:checked.metadata,
        provenance_authenticated:false,anatomical_registration_verified:false,scientific_pass:false};
    });
  }
  function loadVolume(request,signal) {
    // Snapshot declarations before awaiting caller-owned I/O.
    let identity,sourceBinding,mask,preferredTransform,provideBytes;
    try {
      ({provideBytes,preferredTransform}=request??{});
      identity=structuredClone(request?.identity);
      sourceBinding=structuredClone(request?.sourceBinding);
      mask=request?.mask===undefined?undefined:structuredClone(request.mask);
    } catch (_) { return run(signal,async()=>failure('INVALID_VOLUME_BINDING')); }
    return run(signal,async s=>{
      if(typeof provideBytes!=='function' || !identity || !sourceBinding) return failure('MISSING_VOLUME_BINDING');
      // The existing native renderer does not consume a voxel mask. A mask
      // summary cannot enforce exclusion, so never return unmasked values for
      // a masked request.
      if(mask!==undefined) return failure('MASKED_RENDERING_UNSUPPORTED');
      const bytes=await provideBytes(s);
      if(s.aborted) return failure('STALE_OR_ABORTED');
      const result=await prepareNativeNiftiHandoff({bytes,identity,sourceBinding,mask,preferredTransform});
      if(result.status!=='AVAILABLE') return failure(result.reason||'VOLUME_REJECTED');
      return {...result,kind:'native_volume'};
    });
  }
  // Host #752 expects the evidence object or a rejected promise.
  function forConnectomeScene(selector) {
    const selection=selector && {...selector};
    return async signal=>{
      const r=await loadConnectome(selection,signal);
      if(r.status!=='AVAILABLE') throw new Error(r.reason);
      return r.evidence;
    };
  }
  return {loadConnectome,loadVolume,forConnectomeScene,cancel,
    dispose(){if(!disposed){disposed=true;cancel();}}};
}
