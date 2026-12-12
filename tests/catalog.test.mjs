import test from 'node:test';import assert from 'node:assert/strict';import {catalogEntry,mergeCatalog} from '../docs/catalog.mjs';
const src={name:'Example',type:'transfer',url:'https://example.org',evidence:'Verify',direction:'RU to RS',methods:'card to bank',tier:'A'};
test('new catalog channel always stays candidate',()=>{let x=catalogEntry(src);assert.equal(x.tier,'C');assert.equal(x.status,'research');assert.match(x.id,/^candidate-/);assert.equal(x.methods,src.methods)});
test('supplement must refer to existing source',()=>{assert.throws(()=>catalogEntry({...src,target:'missing'},['atb']));assert.equal(catalogEntry({...src,target:'atb'},['atb']).target,'atb')});
test('reject unsafe URL and missing evidence',()=>{for(let url of ['javascript:alert(1)','http://example.org','https://user:pass@example.org'])assert.throws(()=>catalogEntry({...src,url}));assert.throws(()=>catalogEntry({...src,evidence:''}))});
test('edits replace same ID without dropping other entries',()=>{let a=catalogEntry(src),b=catalogEntry(src);let edited=catalogEntry({...a,name:'Updated'});assert.deepEqual(mergeCatalog([a,b],edited),[b,edited])});
