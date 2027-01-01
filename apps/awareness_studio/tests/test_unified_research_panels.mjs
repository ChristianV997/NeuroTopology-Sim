import test from 'node:test';
import assert from 'node:assert/strict';
import {workflowMetadata, validOverview} from '../src/awareness_studio/web/static/unified_research_panels.mjs';

const inventory=()=>({schema_version:'nts-research-workflow-ui/v1',standing:'HOLD / CONDITIONAL',
  scientific_pass:false,asankhata_firewall_intact:true,numerical_mode:'DIAGNOSTIC_FLOAT_ONLY',
  lanes:[{id:'hcp',label:'HCP',stage:'prepare',status:'CODE_PRESENT',description:'Protocol'}]});
test('inventory maps declared lanes without inventing dependencies',()=>{
  const m=workflowMetadata(inventory());
  assert.equal(m.items[0].status,'CODE_PRESENT');
  assert.equal(m.items[0].depends_on,undefined);
  assert.equal(m.items[0].evidenceTier,undefined);
});
test('invalid governance, duplicates, missing and malformed lanes abstain',()=>{
  for(const edit of [p=>p.scientific_pass=true,p=>p.lanes.push({...p.lanes[0]}),
    p=>p.lanes=[],p=>p.lanes[0].stage='unknown',p=>p.lanes[0].status='VALIDATED',
    p=>p.lanes[0].id='__proto__',p=>p.lanes[0]=null]) {
    const p=inventory(); edit(p);
    assert.equal(workflowMetadata(p),null);
  }
  assert.equal(workflowMetadata(null),null);
});
test('overview is inventory context only and rejects governance drift',()=>{
  const p={schema_version:'command-center-overview/v2',scientific_pass:false,
    claim_scope:'research_operations_inventory_not_clinical_or_physical_proof',data_mode:'unavailable'};
  assert.equal(validOverview(p),true);
  assert.equal(validOverview({...p,scientific_pass:true}),false);
  assert.equal(validOverview({...p,schema_version:'other'}),false);
  assert.equal(validOverview({...p,claim_scope:'clinical'}),false);
  assert.equal(validOverview(null),false);
});
