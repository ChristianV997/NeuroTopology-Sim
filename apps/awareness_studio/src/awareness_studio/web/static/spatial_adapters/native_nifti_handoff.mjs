import {validateNativeVolume,VOLUME_LIMITS} from '../native_volume/adapter.mjs';
import {analyzeAffine4x4Mm,decodeNiftiXyztUnits,extractAffineFromNiftiHeader,validateVolumetricMask} from './volumetric_overlay_adapter.mjs';

const fail=reason=>({status:'ABSTAIN',reason,scientific_pass:false});
const id=v=>typeof v==='string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$/.test(v);
const sha=v=>typeof v==='string' && /^[a-f0-9]{64}$/i.test(v);
const unitMap={1:'meter',2:'mm',3:'micron'};

function quaternion(b,c,d,pix,offset) {
  let a2=1-b*b-c*c-d*d;
  if(a2<1e-7) {
    const n=Math.hypot(b,c,d);
    if(!Number.isFinite(n)||n===0) return null;
    b/=n;c/=n;d/=n;a2=0;
  }
  const a=Math.sqrt(a2), [x,y,z]=pix.slice(1,4), qfac=pix[0]<0?-1:1;
  return [
    [(a*a+b*b-c*c-d*d)*x,2*(b*c-a*d)*y,2*(b*d+a*c)*z*qfac,offset[0]],
    [2*(b*c+a*d)*x,(a*a+c*c-b*b-d*d)*y,2*(c*d-a*b)*z*qfac,offset[1]],
    [2*(b*d-a*c)*x,2*(c*d+a*b)*y,(a*a+d*d-c*c-b*b)*z*qfac,offset[2]],
    [0,0,0,1]
  ];
}

/** Bounded uncompressed single-file NIfTI-1 handoff. No fetching, registration,
 * inferred participant identity, or synthetic-parser fallback. The caller must
 * independently review the source declaration and expected digest. */
export async function prepareNativeNiftiHandoff({bytes,identity,sourceBinding,mask,preferredTransform=null}={}) {
 try {
  const fields=['dataset','subjectId','sessionId','sourceId','nativeSpaceId','valueUnit'];
  if (!(bytes instanceof ArrayBuffer) || bytes.byteLength<352 ||
      bytes.byteLength>VOLUME_LIMITS.decodedBytes+352 || !sha(sourceBinding?.sha256) ||
      !identity || !fields.every(k=>id(identity[k]) && sourceBinding?.identity?.[k]===identity[k]))
    return fail('MISSING_OR_UNBOUND_INPUT');
  if (preferredTransform!==null && !['sform','qform'].includes(preferredTransform)) return fail('INVALID_TRANSFORM_SELECTION');
  const expectedSha256=sourceBinding.sha256;
  const snapshot=bytes.slice(0), binding=Object.fromEntries(fields.map(k=>[k,identity[k]])),
    maskSnapshot=mask===undefined?undefined:structuredClone(mask);
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',snapshot)),
    b=>b.toString(16).padStart(2,'0')).join('');
  if(digest!==expectedSha256.toLowerCase()) return fail('SOURCE_DIGEST_MISMATCH');
  const v=new DataView(snapshot), little=v.getInt32(0,true)===348;
  if(!little && v.getInt32(0,false)!==348) return fail('UNSUPPORTED_HEADER');
  if([0x6e,0x2b,0x31,0].some((n,i)=>v.getUint8(344+i)!==n)) return fail('UNSUPPORTED_MAGIC');
  const i16=o=>v.getInt16(o,little), f32=o=>v.getFloat32(o,little);
  const dims=Array.from({length:8},(_,i)=>i16(40+2*i)), ndim=dims[0];
  if(![3,4].includes(ndim)) return fail('UNSUPPORTED_DIMENSIONS');
  const shape=dims.slice(1,ndim+1);
  if(shape.some(n=>n<=0||n>8192)) return fail('INVALID_DIMENSIONS');
  const count=shape.reduce((a,b)=>a*b,1), spatial=shape.slice(0,3);
  if(!Number.isSafeInteger(count)||count*4>VOLUME_LIMITS.decodedBytes ||
    Math.max(spatial[0]*spatial[1],spatial[0]*spatial[2],spatial[1]*spatial[2])>VOLUME_LIMITS.planePixels)
    return fail('VOLUME_LIMIT');
  if(i16(70)!==16 || i16(72)!==32) return fail('UNSUPPORTED_DATATYPE');
  const offset=f32(108);
  if(!Number.isSafeInteger(offset)||offset<352||offset+count*4>snapshot.byteLength) return fail('TRUNCATED_OR_INVALID_VOXELS');
  const packed=v.getUint8(123), units=decodeNiftiXyztUnits({xyztUnits:packed}), spatialUnit=unitMap[packed&7];
  if(!units.ok||!spatialUnit||(ndim===4&&!['s','ms','us'].includes(units.temporalUnit))) return fail('MISSING_OR_UNSUPPORTED_UNITS');
  const pix=Array.from({length:8},(_,i)=>f32(76+4*i));
  if(pix.slice(1,4).some(n=>!Number.isFinite(n)||n<=0) ||
      (ndim===4&&(!Number.isFinite(pix[4])||pix[4]<=0))) return fail('INVALID_PIXDIM');
  const qCode=i16(252), sCode=i16(254);
  // This view supports scanner-native coordinates only. Template codes do not
  // establish native identity or a registration to another scene.
  if((qCode!==0&&qCode!==1)||(sCode!==0&&sCode!==1)||(!qCode&&!sCode)) return fail('NOT_SCANNER_NATIVE');
  if(preferredTransform==='qform'&&!qCode || preferredTransform==='sform'&&!sCode) return fail('INACTIVE_TRANSFORM');
  const qform=qCode?quaternion(f32(256),f32(260),f32(264),pix,[f32(268),f32(272),f32(276)]):null;
  const sform=sCode?[...[0,1,2].map(r=>[0,1,2,3].map(c=>f32(280+16*r+4*c))),[0,0,0,1]]:null;
  if ((qCode && (!qform || !analyzeAffine4x4Mm(qform,units.spatialUnit).ok || !Number.isFinite(pix[0]))) ||
      (sCode && !analyzeAffine4x4Mm(sform,units.spatialUnit).ok)) return fail('INVALID_ACTIVE_AFFINE');
  const affine=extractAffineFromNiftiHeader({sform,qform,sformCode:sCode,qformCode:qCode},{preferredTransform,
    affineDisagreementTolerance:0.5/units.spatialScaleToMm});
  if(!affine.ok) return fail(affine.code);
  const analysis=analyzeAffine4x4Mm(affine.matrix,units.spatialUnit);
  if(!analysis.ok) return fail(analysis.code);
  if(analysis.voxelSizesMm.some((n,i)=>Math.abs(n-pix[i+1]*units.spatialScaleToMm)/(pix[i+1]*units.spatialScaleToMm)>0.05))
    return fail('PIXDIM_AFFINE_CONFLICT');
  let maskSummary=null;
  if(maskSnapshot!==undefined) {
    const m=validateVolumetricMask(maskSnapshot,spatial);
    if(!m.ok) return fail(m.code);
    maskSummary=m;
  }
  const slope=f32(112), intercept=f32(116);
  if(!Number.isFinite(slope)|| (slope!==0&&!Number.isFinite(intercept))) return fail('INVALID_SCALING');
  const values=new Float32Array(count); let lo=Infinity,hi=-Infinity;
  for(let i=0;i<count;i++) {
    const raw=f32(offset+4*i), n=slope===0?raw:raw*slope+intercept;
    values[i]=n;
    if(!Number.isFinite(values[i])) return fail('NONFINITE_VOXEL');
    lo=Math.min(lo,values[i]);hi=Math.max(hi,values[i]);
  }
  if(!(hi>lo)) return fail('NO_DISPLAY_RANGE');
  const checked=validateNativeVolume({kind:'native-voxel-volume',shape,values,affine:affine.matrix,
    transform:{kind:affine.selectedKind,code:affine.selectedCode},space:{kind:'native',id:binding.nativeSpaceId},
    spatialUnit,valueUnit:binding.valueUnit,sourceId:binding.sourceId,displayRange:[lo,hi]});
  if(checked.status!=='AVAILABLE') return fail(checked.reason);
  return {status:'AVAILABLE',volume:checked.volume,identity:binding,sourceSha256:digest,
    maskSummary,header:{shape,sformCode:sCode,qformCode:qCode,selectedTransform:affine.selectedKind,
      spatialUnit,temporalUnit:units.temporalUnit,TRSeconds:ndim===4?pix[4]*({s:1,ms:.001,us:.000001}[units.temporalUnit]):null},
    provenance:{sourceAuthenticated:false,anatomicalRegistrationVerified:false},scientific_pass:false};
 } catch (_) { return fail('INVALID_NIFTI_HANDOFF'); }
}
