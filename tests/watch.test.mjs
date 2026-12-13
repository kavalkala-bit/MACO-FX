import test from 'node:test';
import assert from 'node:assert/strict';
import {parseWatchCommand,observeWatch,formatWatchEvent} from '../worker/watch.mjs';
import geography from '../docs/geography.json' with {type:'json'};

test('watch add validates route and stores movement permissions as off',()=>{
 const parsed=parseWatchCommand('/watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash 0.004',geography);
 assert.equal(parsed.action,'add');assert.equal(parsed.observation.allow_border_crossing,false);assert.equal(parsed.observation.delivery,'inactive');assert.equal(parsed.observation.target_rate,0.004);
 assert.ok(parseWatchCommand('/watch add -1 RUB RSD RU:cash RS:cash',geography).error);
});

test('watch subscriptions support list and remove commands',()=>{
 assert.deepEqual(parseWatchCommand('/watch list',geography),{action:'list'});
 assert.deepEqual(parseWatchCommand('/watch remove 123',geography),{action:'remove',id:'123'});
 assert.deepEqual(parseWatchCommand('/watch pause 123',geography),{action:'pause',id:'123'});
 assert.deepEqual(parseWatchCommand('/watch resume 123',geography),{action:'resume',id:'123'});
 assert.deepEqual(parseWatchCommand('/watch target 123 off',geography),{action:'target',id:'123',target_rate:null});
 assert.deepEqual(parseWatchCommand('/watch target 123 1.25',geography),{action:'target',id:'123',target_rate:1.25});
});

test('new route and rate-improvement notices are deterministic and stateful',()=>{
 const w={id:'w1',from_amount:100,from_currency:'RUB',to_currency:'RSD',notification_state:{route_signature:null,best_rate:null,conditions_signature:null}};
 const rows=[{name:'Route A',z:150,path:[{description:'cash exchange'}]}];
 const first=observeWatch(w,rows,'');assert.equal(first.length,1);assert.equal(first[0].type,'route_available');
 assert.equal(observeWatch(w,rows,'').length,0);
 const improved=observeWatch(w,[{...rows[0],z:160}], '');assert.equal(improved[0].type,'rate_improved');
 assert.match(formatWatchEvent(w,improved[0]),/Улучшился курс/);
});

test('condition changes notify once; empty route does not create a route event',()=>{
 const w={id:'w2',from_amount:1,notification_state:{route_signature:'old',best_rate:2,conditions_signature:'v1'}};
 const a=observeWatch(w,[],'v2');assert.equal(a.length,1);assert.equal(a[0].type,'conditions_changed');
 assert.equal(observeWatch(w,[],'v2').length,0);
 assert.equal(observeWatch(w,[{name:'Route A',z:2,path:[]}],'v2')[0].type,'route_available');
});
