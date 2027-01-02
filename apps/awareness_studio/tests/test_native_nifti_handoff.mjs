import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {prepareNativeNiftiHandoff} from '../src/awareness_studio/web/static/spatial_adapters/native_nifti_handoff.mjs';

const identity={dataset:'synthetic',subjectId:'sub-01',sessionId:'ses-01',sourceId:'fixture-01',
  nativeSpaceId:'fixture-native-01',valueUnit:'arbitrary_scaled'};
const digest=b=>createHash('sha256').update(new Uint8Array(b)).digest('hex');
const affine=[[2,0,0,10],[0,3,0,-20],[0,0,4,30],[0,0,0,1]];
// Small generated single-file NIfTI-1, not a participant recording.
function buildSyntheticNifti1Buffer({shape,affine:mat,sformCode,qformCode,spatialUnit='mm'}) {
  const count=shape.reduce((a,b)=>a*b,1), bytes=new ArrayBuffer(352+4*count), v=new DataView(bytes);
  v.setInt32(0,348,true);v.setInt16(40,shape.length,true);
  shape.forEach((x,i)=>v.setInt16(42+2*i,x,true));
  v.setInt16(70,16,true);v.setInt16(72,32,true);v.setFloat32(108,352,true);
  v.setUint8(123,({mm:2,m:1})[spatialUnit]|8);v.setFloat32(76,1,true);
  [0,1,2].forEach(i=>v.setFloat32(80+4*i,mat[i][i],true));v.setFloat32(92,2,true);
  v.setInt16(252,qformCode,true);v.setInt16(254,sformCode,true);
  [0,1,2].forEach(i=>{
    v.setFloat32(268+4*i,mat[i][3],true);
    [0,1,2,3].forEach(j=>v.setFloat32(280+16*i+4*j,mat[i][j],true));
  });
  [0x6e,0x2b,0x31,0].forEach((x,i)=>v.setUint8(344+i,x));
  for(let i=0;i<count;i++)v.setFloat32(352+4*i,i,true);
  return bytes;
}
const fixture=()=>buildSyntheticNifti1Buffer({shape:[4,5,6,2],affine,sformCode:1,qformCode:1});
const run=(bytes,options={})=>prepareNativeNiftiHandoff({bytes,identity,sourceBinding:{identity,sha256:digest(bytes)},...options});

test('native binary header, values and identity reach native volume without registration',async()=>{
  const bytes=fixture(), r=await run(bytes,{mask:Array(120).fill(true)});
  assert.equal(r.status,'AVAILABLE');assert.deepEqual(r.volume.affineMM,affine);
  assert.deepEqual(r.volume.shape,[4,5,6,2]);assert.equal(r.volume.values.length,240);
  assert.equal(r.maskSummary.validVoxelCount,120);assert.equal(r.header.TRSeconds,2);
  assert.equal(r.identity.subjectId,'sub-01');assert.equal(r.provenance.anatomicalRegistrationVerified,false);
});
test('rejects missing identity, changed bytes, bad units, mask and conflicting transforms',async()=>{
  const bytes=fixture();
  assert.equal((await run(bytes,{identity:{...identity,subjectId:''}})).status,'ABSTAIN');
  assert.equal((await run(bytes,{sourceBinding:{identity,sha256:'0'.repeat(64)}})).reason,'SOURCE_DIGEST_MISMATCH');
  assert.equal((await run(bytes,{identity:{...identity,subjectId:'sub-02'}})).status,'ABSTAIN');
  assert.equal((await run(bytes,{mask:[true]})).reason,'MASK_SHAPE_MISMATCH');
  assert.equal((await run(bytes,{mask:Array(120).fill(false)})).reason,'EMPTY_VOLUME_MASK');
  const noUnits=bytes.slice(0);new DataView(noUnits).setUint8(123,0);
  assert.equal((await run(noUnits)).reason,'MISSING_OR_UNSUPPORTED_UNITS');
  const conflict=bytes.slice(0);new DataView(conflict).setFloat32(292,100,true);
  assert.equal((await run(conflict)).reason,'SFORM_QFORM_CONFLICT');
  assert.equal((await run(conflict,{preferredTransform:'qform'})).status,'AVAILABLE');
});
test('rejects template codes, truncated data and unsupported types',async()=>{
  const template=fixture();new DataView(template).setInt16(254,4,true);
  assert.equal((await run(template)).reason,'NOT_SCANNER_NATIVE');
  const truncated=fixture().slice(0,360);
  assert.equal((await run(truncated)).reason,'TRUNCATED_OR_INVALID_VOXELS');
  const type=fixture();new DataView(type).setInt16(70,4,true);
  assert.equal((await run(type)).reason,'UNSUPPORTED_DATATYPE');
});
test('normalizes declared meter affine to millimetres',async()=>{
  const bytes=buildSyntheticNifti1Buffer({shape:[4,5,6],affine:
    affine.map((row,i)=>row.map(x=>i<3?x/1000:x)),spatialUnit:'m',sformCode:1,qformCode:0});
  const r=await run(bytes);
  assert.equal(r.status,'AVAILABLE');
  r.volume.affineMM.forEach((row,i)=>row.forEach((x,j)=>assert.ok(Math.abs(x-affine[i][j])<1e-4)));
});
