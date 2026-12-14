import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import bot from '../worker/index.mjs';

const env={WEBHOOK_SECRET:'test-secret',TELEGRAM_BOT_TOKEN:'test-token',FX_APP_URL:'https://kavalkala-bit.github.io/MACO-FX/',BOT_USERNAME:'maco_fx_bot',FX_ALLOWED_CHAT_IDS:'42,77'};
function update(chat,text='/start'){
 return new Request('https://worker.example/telegram',{method:'POST',headers:{'content-type':'application/json','X-Telegram-Bot-Api-Secret-Token':'test-secret'},body:JSON.stringify({update_id:1,message:{message_id:1,chat,text,entities:[{type:'bot_command',offset:0}]}})});
}
test('private /start returns a Telegram Mini App button',async()=>{
 const old=globalThis.fetch;let body;
 globalThis.fetch=async(url,options)=>{body=JSON.parse(options.body);return new Response('{}',{status:200})};
 try{const res=await bot.fetch(update({id:42,type:'private'}),env);assert.equal(res.status,200);assert.deepEqual(body.reply_markup.inline_keyboard[0][0].web_app,{url:env.FX_APP_URL})}finally{globalThis.fetch=old}
});
test('group /start returns only an HTTPS link button',async()=>{
 const old=globalThis.fetch;let body;
 globalThis.fetch=async(url,options)=>{body=JSON.parse(options.body);return new Response('{}',{status:200})};
 try{const res=await bot.fetch(update({id:77,type:'group'}),env);assert.equal(res.status,200);assert.equal(body.reply_markup.inline_keyboard[0][0].url,env.FX_APP_URL);assert.equal(body.reply_markup.inline_keyboard[0][0].web_app,undefined)}finally{globalThis.fetch=old}
});
test('wrong webhook secret is rejected before processing',async()=>{
 const old=globalThis.fetch;let called=false;globalThis.fetch=async()=>{called=true;return new Response('{}')};
 try{const req=update({id:42,type:'private'});const headers=new Headers(req.headers);headers.set('X-Telegram-Bot-Api-Secret-Token','wrong');const bad=new Request(req,{headers});assert.equal((await bot.fetch(bad,env)).status,403);assert.equal(called,false)}finally{globalThis.fetch=old}
});
test('unlisted chats are ignored',async()=>{
 const old=globalThis.fetch;let called=false;globalThis.fetch=async()=>{called=true;return new Response('{}')};
 try{assert.equal((await bot.fetch(update({id:999,type:'private'}),env)).status,200);assert.equal(called,false)}finally{globalThis.fetch=old}
});
test('read-only MACO API proxies only the published static snapshot',async()=>{
 const old=globalThis.fetch;let requested;
 globalThis.fetch=async(url)=>{requested=String(url);return new Response('{"schema":"maco-fx.snapshot.v1"}',{headers:{'content-type':'application/json'}})};
 try{const response=await bot.fetch(new Request('https://worker.example/api/v1/snapshot'),{FX_APP_URL:env.FX_APP_URL});assert.equal(response.status,200);assert.match(requested,/\/MACO-FX\/rates\.json$/);assert.equal(response.headers.get('Access-Control-Allow-Origin'),'*');assert.equal((await response.json()).schema,'maco-fx.snapshot.v1')}finally{globalThis.fetch=old}
});
test('every GET data endpoint resolves beneath the GitHub Pages project root',async()=>{
 const old=globalThis.fetch;const requested=[];
 globalThis.fetch=async(url)=>{requested.push(String(url));return new Response('{"schema":"maco-fx.test.v1"}',{headers:{'content-type':'application/json'}})};
 const routes=['openapi','agent-openapi','calculation/schema','snapshot','geography','commercial-quotes','commercial-log','discovery','observations/schema','catalog-proposals/schema'];
 try{
  for(const route of routes){const response=await bot.fetch(new Request('https://worker.example/api/v1/'+route),{FX_APP_URL:env.FX_APP_URL});assert.equal(response.status,200,route);assert.equal(response.headers.get('Content-Type'),'application/json; charset=utf-8')}
  assert.deepEqual(requested.map(x=>new URL(x).pathname),[
   '/MACO-FX/api/v1/openapi.json','/MACO-FX/api/v1/agent.openapi.json','/MACO-FX/api/v1/calculation.schema.json','/MACO-FX/rates.json','/MACO-FX/geography.json','/MACO-FX/commercial_quotes.json','/MACO-FX/commercial_update_log.json','/MACO-FX/discovery.json','/MACO-FX/api/v1/observations.schema.json','/MACO-FX/api/v1/catalog-proposal.schema.json'
  ]);
 }finally{globalThis.fetch=old}
});
test('observation submission stays inactive and is not accepted by the Worker',async()=>{
 const response=await bot.fetch(new Request('https://worker.example/api/v1/observations',{method:'POST'}),env);assert.equal(response.status,405)
});
test('private Telegram watch subscriptions can be added, listed and removed with KV',async()=>{
 const old=globalThis.fetch,store=new Map(),sent=[];const kv={async get(k){return store.get(k)||null},async put(k,v){store.set(k,v)},async list(){return{keys:[...store.keys()].filter(name=>name.startsWith('watches:')).map(name=>({name})),list_complete:true}}};
 globalThis.fetch=async(url,options)=>{if(String(url).includes('api.telegram.org')){sent.push(JSON.parse(options.body));return Response.json({ok:true})}if(String(url).endsWith('rates.json'))return Response.json({schema:'maco-fx.snapshot.v1',as_of:'2026-12-13',providers:[],market:{}});if(String(url).endsWith('geography.json'))return Response.json({schema:'maco-fx.geography.v1',countries:[{country_id:'RU'},{country_id:'RS'}],cities:[{city_id:'tver',country_id:'RU'},{city_id:'novi-sad',country_id:'RS'}],locations:[]});throw Error(String(url))};
 try{
  const e={...env,FX_KV:kv};
  assert.equal((await bot.fetch(update({id:42,type:'private'},'/watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash'),e)).status,200);
  let items=JSON.parse(store.get('watches:42'));assert.equal(items.length,1);const id=items[0].id;assert.equal(items[0].carry_cash,false);
  for(let i=0;i<4;i++)await bot.fetch(update({id:42,type:'private'},'/watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash'),e);
  items=JSON.parse(store.get('watches:42'));assert.equal(items.length,5);
  await bot.fetch(update({id:42,type:'private'},'/watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash'),e);assert.match(sent.at(-1).text,/не более 5 наблюдений/);
  await bot.fetch(update({id:42,type:'private'},'/watch list'),e);assert.match(sent.at(-1).text,new RegExp(id));
  await bot.fetch(update({id:42,type:'private'},`/watch remove ${id}`),e);assert.equal(JSON.parse(store.get('watches:42')).length,4);
  await bot.fetch(update({id:42,type:'group'},'/watch list'),e);assert.match(sent.at(-1).text,/только в личном чате/);
 }finally{globalThis.fetch=old}
});
test('scheduled notifications use KV event keys to suppress repeated delivery',async()=>{
 const original=globalThis.fetch,store=new Map(),sent=[],published=JSON.parse(fs.readFileSync(new URL('../docs/rates.json',import.meta.url),'utf8')),geography=JSON.parse(fs.readFileSync(new URL('../docs/geography.json',import.meta.url),'utf8'));
 const rates=structuredClone(published),observed=new Date().toISOString(),provider=rates.providers.find(p=>p.id==='tacka');provider.observed=observed;provider.status='reference';provider.quote_meta=Object.fromEntries(Object.entries(provider.q).map(([currency])=>[currency,{pair_id:`${currency}/RSD`,rate_date:observed.slice(0,10),observed,sourceDate:observed.slice(0,10),denomination:1,status:'reference'}]));rates.providers=[provider];rates.as_of=observed;
 const watch={id:'watch-id',schema:'maco-fx.observation.v1',from_amount:50,from_currency:'EUR',to_currency:'RSD',start:'RS:cash',end:'RS:cash',allow_local_movement:false,allow_intercity_travel:false,allow_border_crossing:false,carry_cash:false,local_cost:0,intercity_cost:0,border_cost:0,target_rate:null,delivery:'inactive',notification_state:{route_signature:null,best_rate:null,conditions_signature:null}};
 store.set('watches:42',JSON.stringify([watch]));const kv={async get(k){return store.get(k)||null},async put(k,v){store.set(k,v)},async list(){return{keys:[...store.keys()].filter(k=>k.startsWith('watches:')).map(name=>({name})),list_complete:true}}};
 globalThis.fetch=async(url,options)=>{const s=String(url);if(s.includes('api.telegram.org')){sent.push(JSON.parse(options.body));return Response.json({ok:true})}if(s.endsWith('rates.json'))return Response.json(rates);if(s.endsWith('geography.json'))return Response.json(geography);if(s.endsWith('commercial_quotes.json'))return Response.json({conditions_history:[]});throw Error(s)};
 const run=async()=>{const pending=[];await bot.scheduled({}, {...env,FX_KV:kv},{waitUntil:p=>pending.push(p)});await Promise.all(pending)};
 try{await run();const once=sent.length;assert.ok(once>0);assert.ok([...store.keys()].some(k=>k.startsWith('notification:')));await run();assert.equal(sent.length,once);
  const day=new Date().toISOString().slice(0,10);store.set(`notification-daily:42:${day}`,'5');store.set('watches:42',JSON.stringify([{...watch,id:'watch-new',notification_state:{route_signature:null,best_rate:null,conditions_signature:null}}]));await run();assert.equal(sent.length,once)
 }finally{globalThis.fetch=original}
});
test('schedule fails closed before KV reads or Telegram sends when chat cap is exceeded',async()=>{
 const original=globalThis.fetch;let reads=0,sends=0;const kv={async list(options){assert.equal(options.limit,21);return{keys:Array.from({length:21},(_,i)=>({name:`watches:${i}`}))}},async get(){reads++;return null},async put(){throw Error('unexpected KV write')}};
 globalThis.fetch=async(url)=>{if(String(url).includes('api.telegram.org'))sends++;return Response.json({schema:'maco-fx.snapshot.v1',as_of:'2026-12-13',providers:[],market:{}})};
 try{const pending=[];await bot.scheduled({}, {...env,FX_KV:kv},{waitUntil:p=>pending.push(p)});await Promise.all(pending);assert.equal(reads,0);assert.equal(sends,0)}finally{globalThis.fetch=original}
});
