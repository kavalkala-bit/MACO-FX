import test from 'node:test';
import assert from 'node:assert/strict';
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
 const routes=['openapi','snapshot','geography','commercial-quotes','commercial-log','discovery','observations/schema','catalog-proposals/schema'];
 try{
  for(const route of routes){const response=await bot.fetch(new Request('https://worker.example/api/v1/'+route),{FX_APP_URL:env.FX_APP_URL});assert.equal(response.status,200,route);assert.equal(response.headers.get('Content-Type'),'application/json; charset=utf-8')}
  assert.deepEqual(requested.map(x=>new URL(x).pathname),[
   '/MACO-FX/api/v1/openapi.json','/MACO-FX/rates.json','/MACO-FX/geography.json','/MACO-FX/commercial_quotes.json','/MACO-FX/commercial_update_log.json','/MACO-FX/discovery.json','/MACO-FX/api/v1/observations.schema.json','/MACO-FX/api/v1/catalog-proposal.schema.json'
  ]);
 }finally{globalThis.fetch=old}
});
test('observation submission stays inactive and is not accepted by the Worker',async()=>{
 const response=await bot.fetch(new Request('https://worker.example/api/v1/observations',{method:'POST'}),env);assert.equal(response.status,405)
});
