const test = require('node:test');
const assert = require('node:assert/strict');
const tx = require('../src/awareness_studio/web/static/anatomy_coordinate_transforms.js');
const id={atlas_id:'synthetic',atlas_version:'v1'};
function matrix(a,b,c) {return [...a,0,...b,0,...c,0,0,0,0,1];}
function validate(m, source='mm',target='mm') {
  return tx.validateTransformContract({transform_id:'synthetic',source_frame:'fsaverage5',
    target_frame:'fsaverage5',source_units:source,target_units:target,source_orientation:'RAS+',
    target_orientation:'RAS+',direction:'forward',source_atlas_identity:id,target_atlas_identity:id,matrix:m});
}
test('equal column norms do not conceal strong shear',()=>{
  const k=(1-.99**2)**(-1/6);
  const result=validate(matrix([k,.99*k,0],[0,Math.sqrt(1-.99**2)*k,0],[0,0,k]));
  assert.equal(result.ok,false);
  assert.equal(result.abstention_code,'ANISOTROPIC_SCALE_DISTORTION');
  assert.ok(result.details.singular_value_ratio>14);
});
test('proper rotations and unit conversion retain condition one',()=>{
  for(const factor of [1,.001,1000]) {
    const r=validate(matrix([0,-factor,0],[factor,0,0],[0,0,factor]),
      factor===1000?'m':'mm',factor===.001?'m':'mm');
    assert.equal(r.ok,true); assert.ok(Math.abs(r.anisotropy_ratio-1)<1e-12);
    assert.equal(r.anatomical_registration_verified,false);
  }
});
test('anisotropic scaling and reflections remain rejected',()=>{
  assert.equal(validate(matrix([10,0,0],[0,.1,0],[0,0,1])).abstention_code,'ANISOTROPIC_SCALE_DISTORTION');
  assert.equal(validate(matrix([-1,0,0],[0,1,0],[0,0,1])).abstention_code,'IMPROPER_REFLECTION_CHIRALITY_FLIP');
});

test('sparse matrices and points cannot pass affine validation',()=>{
  const identity=matrix([1,0,0],[0,1,0],[0,0,1]);
  const sparse=[...identity]; delete sparse[3];
  assert.equal(validate(sparse).ok,false);
  const rows=Array.from({length:4},(_,i)=>identity.slice(i*4,i*4+4)); delete rows[1];
  assert.equal(validate(rows).ok,false);
  assert.throws(()=>tx.applyAffinePoint(identity,[0,,0]),TypeError);
  assert.equal(tx.transformPointCloud([Array(3)],{},{},{}).ok,false);
});
