import {createBoundSpatialHandoff} from './bound_spatial_handoff.mjs';

const fields=['dataset','atlas','session','subject_id','group'];
const id=v=>typeof v==='string' && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(v);
const same=(a,b,keys)=>a && b && keys.every(k=>a[k]===b[k]);
const fail=reason=>({status:'ABSTAIN',reason,scientific_pass:false});

// Only the opt-in evidence route is used. Legacy viewer routes do not bind
// source identity, digests or frame sidecars.
export function createSpatialEvidenceTransport({baseUrl=globalThis.location?.href,fetchImpl=globalThis.fetch}={}) {
  let active=null, generation=0, disposed=false;
  const cancel=()=>{generation++;active?.abort();active=null;};
  async function guardedFetch(url,options={}) {
    const base=new URL(baseUrl), target=new URL(url,base);
    if(!['http:','https:'].includes(base.protocol) || target.origin!==base.origin ||
      !target.pathname.startsWith('/spatial-evidence/v1/') || target.username || target.password ||
      target.hash || target.search) throw Error('INVALID_EVIDENCE_URL');
    const response=await fetchImpl(target.href,{...options,credentials:'same-origin',redirect:'error',cache:'no-store'});
    if(response.redirected || response.type==='opaqueredirect') throw Error('REDIRECT_REJECTED');
    const expected=target.pathname.endsWith('/bytes')?'application/octet-stream':'application/json';
    if(response.ok && response.headers?.get('content-type')?.split(';')[0]!==expected)
      throw Error('CONTENT_TYPE_MISMATCH');
    const limit=target.pathname.endsWith('/bytes')?256*1024*1024+352:
      target.pathname.endsWith('/artifact')?8*1024*1024:65536;
    const size=response.headers?.get('content-length');
    if(size!=null && (!/^\d+$/.test(size)||Number(size)>limit)) throw Error('BYTE_LIMIT');
    return response;
  }
  async function read(path,signal,limit,json=false) {
    const base=new URL(baseUrl), url=new URL(path,base);
    if(!['http:','https:'].includes(base.protocol) || url.origin!==base.origin ||
      !url.pathname.startsWith('/spatial-evidence/v1/') || url.username || url.password || url.hash)
      throw Error('INVALID_EVIDENCE_URL');
    const r=await guardedFetch(url.href,{signal});
    if(!r.ok) throw Error(r.status===404?'EVIDENCE_UNAVAILABLE':'EVIDENCE_FETCH_FAILED');
    const type=r.headers?.get('content-type')?.split(';')[0];
    if(type!==(json?'application/json':'application/octet-stream')) throw Error('CONTENT_TYPE_MISMATCH');
    const size=r.headers?.get('content-length');
    if(size!==null && size!==undefined && (!/^\d+$/.test(size)||Number(size)>limit)) throw Error('BYTE_LIMIT');
    if(!r.body?.getReader) throw Error('STREAM_UNAVAILABLE');
    const reader=r.body.getReader(), chunks=[];let length=0;
    try {
      while(true){const {done,value}=await reader.read();if(signal.aborted)throw Error('ABORTED');
        if(done)break;length+=value.byteLength;if(length>limit)throw Error('BYTE_LIMIT');chunks.push(value);}
    } finally {try{await reader.cancel();}catch(_){}}
    const bytes=new Uint8Array(length);let offset=0;
    for(const c of chunks){bytes.set(c,offset);offset+=c.byteLength;}
    return json?JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)):bytes.buffer;
  }
  async function run(signal,work) {
    if(disposed)return fail('DISPOSED');
    cancel();const ticket=generation, controller=new AbortController();active=controller;
    const forward=()=>controller.abort();signal?.addEventListener('abort',forward,{once:true});
    if(signal?.aborted)controller.abort();
    try {
      if(controller.signal.aborted)return fail('ABORTED');
      const result=await work(controller.signal);
      return controller.signal.aborted||ticket!==generation?fail('STALE_OR_ABORTED'):result;
    } catch(e) {return fail(controller.signal.aborted||ticket!==generation?'STALE_OR_ABORTED':e.message||'TRANSPORT_REJECTED');}
    finally {controller.abort();signal?.removeEventListener('abort',forward);if(active===controller)active=null;}
  }
  function loadConnectome(selector,signal) {
    const s=selector && Object.fromEntries(fields.map(k=>[k,selector[k]]));
    return run(signal,async sig=>{
      if(!s || !fields.every(k=>id(s[k])))return fail('INVALID_IDENTITY');
      const prefix='/spatial-evidence/v1/connectome/'+fields.map(k=>s[k]).join('/');
      const m=await read(prefix+'/manifest',sig,65536,true);
      const rows=m.provenanceEnvelope?.records;
      if(!Array.isArray(rows)||rows.length!==1||!same(rows[0],s,fields) ||
        m.artifact?.url!==prefix+'/artifact' || m.frameUrls?.[rows[0].frame_evidence_ref]!==prefix+'/frame')
        return fail('MANIFEST_IDENTITY_MISMATCH');
      const h=createBoundSpatialHandoff({connectomeManifest:m,fetchImpl:guardedFetch,baseUrl});
      try{return await h.loadConnectome(s,sig);}finally{h.dispose();}
    });
  }
  function loadVolume(selector,signal) {
    const keys=['dataset','subjectId','sessionId'], s=selector && Object.fromEntries(keys.map(k=>[k,selector[k]]));
    return run(signal,async sig=>{
      if(!s||!keys.every(k=>id(s[k])))return fail('INVALID_IDENTITY');
      const prefix='/spatial-evidence/v1/volume/'+keys.map(k=>s[k]).join('/');
      const m=await read(prefix+'/manifest',sig,65536,true);
      if(!same(m.identity,s,keys)||!same(m.sourceBinding?.identity,m.identity,keys)||
        m.bytesUrl!==prefix+'/bytes')return fail('MANIFEST_IDENTITY_MISMATCH');
      const h=createBoundSpatialHandoff();
      try{return await h.loadVolume({identity:m.identity,sourceBinding:m.sourceBinding,
        provideBytes:sig2=>read(m.bytesUrl,sig2,256*1024*1024+352)},sig);}
      finally{h.dispose();}
    });
  }
  return {loadConnectome,loadVolume,cancel,dispose(){disposed=true;cancel();}};
}
