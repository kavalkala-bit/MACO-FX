import test from 'node:test';
import assert from 'node:assert/strict';
import {quoteEvidenceClass,quoteAgeHours,quoteDateLabel} from '../docs/commercial-quality.mjs';

test('A requires exact output, confirmed conditions, and a known expiry',()=>{
 const quote={evidence_kind:'exact_transaction_quote',confirmed_by:'cash desk',conditions_confirmed:true,input:25000,output:28700,expires_at:'2026-12-14T00:00:00Z'};
 assert.equal(quoteEvidenceClass(quote,{},Date.parse('2026-12-13T00:00:00Z')),'A');
 assert.notEqual(quoteEvidenceClass({...quote,expires_at:'2026-12-12T00:00:00Z'}, {},Date.parse('2026-12-13T00:00:00Z')),'A');
 for(const key of ['confirmed_by','conditions_confirmed','input','output','expires_at']){const incomplete={...quote};delete incomplete[key];assert.notEqual(quoteEvidenceClass(incomplete),'A')}
});
test('direct public price pairs are B while aggregated and incomplete data are C',()=>{
 assert.equal(quoteEvidenceClass({buy:117.2,sell:118.2},{source_kind:'direct_provider'}),'B');
 assert.equal(quoteEvidenceClass({buy:117.2,sell:118.2},{source_kind:'aggregator'}),'C');
 assert.equal(quoteEvidenceClass({buy:117.2},{source_kind:'direct_provider'}),'C');
});
test('quote age is derived from observed time, separately from quote date',()=>{
 assert.equal(quoteAgeHours('2026-12-13T00:00:00Z',Date.parse('2026-12-13T03:30:00Z')),3.5);
 assert.equal(quoteAgeHours(null),null);
 assert.equal(quoteDateLabel(null),'дата курса не подтверждена');
 assert.equal(quoteDateLabel('2026-12-12'),'2026-12-12');
});
