import {calculate,C,validFilter} from '../docs/engine.mjs';
import {parseWatchCommand,evaluateWatch,formatWatchEvent} from './watch.mjs';
const PUBLIC_DATA={
 '/api/v1/openapi':'api/v1/openapi.json',
 '/api/v1/agent-openapi':'api/v1/agent.openapi.json',
 '/api/v1/calculation/schema':'api/v1/calculation.schema.json',
 '/api/v1/snapshot':'rates.json',
 '/api/v1/geography':'geography.json',
 '/api/v1/commercial-quotes':'commercial_quotes.json',
 '/api/v1/commercial-log':'commercial_update_log.json',
 '/api/v1/discovery':'discovery.json',
 '/api/v1/observations/schema':'api/v1/observations.schema.json',
 '/api/v1/catalog-proposals/schema':'api/v1/catalog-proposal.schema.json',
};
const MAX_WATCH_CHATS=20,MAX_WATCHES_PER_CHAT=5,MAX_NOTICES_PER_CHAT_PER_DAY=5;
const n=x=>new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(x);
export function calculateApi(input,snapshot,geography,now=Date.now()){
 const allowed=new Set(['amount','from_currency','to_currency','start','end','allow_local_movement','allow_intercity_travel','allow_border_crossing','carry_cash','local_cost','intercity_cost','border_cost','include_stale']);
 if(!input||typeof input!=='object'||Array.isArray(input)||Object.keys(input).some(k=>!allowed.has(k)))throw Error('invalid fields');
 const amount=Number(input.amount),f=input.from_currency,t=input.to_currency;
 if(!Number.isFinite(amount)||amount<=0||amount>1e9||!C.includes(f)||!C.includes(t)||f===t||!validFilter(input.start,geography)||!validFilter(input.end,geography))throw Error('invalid route');
 for(const key of ['allow_local_movement','allow_intercity_travel','allow_border_crossing','carry_cash','include_stale'])if(input[key]!=null&&typeof input[key]!=='boolean')throw Error('invalid option');
 const cost={localCost:Number(input.local_cost||0),intercityCost:Number(input.intercity_cost||0),borderCost:Number(input.border_cost||0)};
 if(Object.values(cost).some(v=>!Number.isFinite(v)||v<0||v>1e9))throw Error('invalid cost');
 const result=calculate(snapshot,{f,t,amount,start:input.start,end:input.end,now,geography,
  allowLocalMovement:input.allow_local_movement===true,allowIntercityTravel:input.allow_intercity_travel===true,
  allowBorderCrossing:input.allow_border_crossing===true,carryCash:input.carry_cash===true,
  includeStale:input.include_stale===true,...cost});
 return {schema:'maco-fx.calculation.v1',as_of:snapshot.as_of,market_date:snapshot.market_date||null,reference:result.ref,results:result.rows.slice(0,10).map(r=>({name:r.name,output:r.z,effective_rate:r.z/amount,travel:r.travel,path:r.path.map(e=>({description:e.description,source_id:e.source_id||e.id||null}))}))};
}
async function runNotifications(env){
 if(!env.FX_KV||!env.TELEGRAM_BOT_TOKEN||!env.FX_APP_URL||!env.FX_ALLOWED_CHAT_IDS)return;
 const root=new URL(env.FX_APP_URL);if(root.protocol!=='https:')return;
 const read=async name=>{const r=await fetch(new URL(name,root),{cache:'no-store'});if(!r.ok)throw Error(`data ${name}`);return r.json()};
 const [snapshot,geography,commercial]=await Promise.all([read('rates.json'),read('geography.json'),read('commercial_quotes.json')]);
 if(snapshot.schema!=='maco-fx.snapshot.v1'||geography.schema!=='maco-fx.geography.v1')return;
 const allowed=new Set(env.FX_ALLOWED_CHAT_IDS.split(',').map(x=>x.trim()));
 const page=await env.FX_KV.list({prefix:'watches:',limit:MAX_WATCH_CHATS+1}),entries=page.keys;
 if(entries.length>MAX_WATCH_CHATS){console.warn('Watch schedule paused: Free-tier chat cap exceeded');return}
 for(const entry of entries){
  const chatId=entry.name.slice('watches:'.length);if(!allowed.has(chatId))continue;
  let watches;try{watches=JSON.parse(await env.FX_KV.get(entry.name)||'[]')}catch{continue}
  if(!Array.isArray(watches)||watches.length>MAX_WATCHES_PER_CHAT)continue;
  const day=new Date().toISOString().slice(0,10),dailyKey=`notification-daily:${chatId}:${day}`;
  let sentToday=Number(await env.FX_KV.get(dailyKey)||0),sentThisRun=0;
  if(sentToday>=MAX_NOTICES_PER_CHAT_PER_DAY)continue;
  let changed=false;
  for(const watch of watches){
   try{
    if(watch.active===false)continue;
    const priorState=structuredClone(watch.notification_state||{});
    const events=evaluateWatch(watch,snapshot,geography,commercial);
    let deliveryOk=true;
    for(const event of events){
     if(sentToday+sentThisRun>=MAX_NOTICES_PER_CHAT_PER_DAY||sentThisRun>=1){deliveryOk=false;break}
     const key=`notification:${event.event_key}`;if(await env.FX_KV.get(key))continue;
     const sent=await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({chat_id:chatId,text:formatWatchEvent(watch,event),link_preview_options:{is_disabled:true}})});
     if(sent.ok){await env.FX_KV.put(key,'sent',{expirationTtl:31536000});sentThisRun++}else deliveryOk=false;
    }
    if(deliveryOk||events.length===0)changed=true;else watch.notification_state=priorState;
   }catch{}
  }
  if(changed)await env.FX_KV.put(entry.name,JSON.stringify(watches));
  if(sentThisRun)await env.FX_KV.put(dailyKey,String(sentToday+sentThisRun),{expirationTtl:172800});
 }
}
export function answer(command,d,url,now=Date.now()){
 const [cmd,...a]=command.trim().split(/\s+/);const c=cmd.split('@')[0].toLowerCase();
 if(c==='/fx'||c==='/start')return 'MACO FX — калькулятор, без денежных операций.\n'+url;
 if(c==='/help')return '/fx — открыть калькулятор\n/status — дата базы\n/rate 250000 RUB RSD RU:tver:cash RS:novi-sad:cash — расчет маршрута\n/watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash [целевой_курс] — создать\n/watch list | /watch remove ID | /watch pause ID | /watch resume ID\n/watch target ID RATE|off — изменить порог\n/rate 250000 RUB RSD RU:cash RS:cash intercity border carry — разрешения задаются отдельно.';
 if(c==='/status')return `Снимок: ${d.as_of} (${d.snapshot_id})\nОриентир ЦБ: ${d.market_date||'не указана дата'}\nКоммерческие курсы имеют отдельные даты; проверяйте наличие и комиссии.`;
 if(c!=='/rate')return null;
 const [raw,from,to,start,end,...flags]=a,amount=Number(raw),f=from?.toUpperCase(),t=to?.toUpperCase();const legacy=flags.length===1&&flags[0]==='carry';const allowedFlags=new Set(['local','intercity','border','carry']);
 const cityIds=d.geography?.cities?.map(x=>x.city_id)||[];
 if(!Number.isFinite(amount)||amount<=0||amount>1e9||!C.includes(f)||!C.includes(t)||!validFilter(start,d.geography||cityIds)||!validFilter(end,d.geography||cityIds)||flags.some(x=>!allowedFlags.has(x))||a.length>9)return 'Формат: /rate 250000 RUB RSD RU:tver:cash RS:novi-sad:cash [local] [intercity] [border] [carry]\nКаждый вид перемещения и личный провоз наличных разрешайте отдельно. Старый суффикс carry сохранен для совместимости.';
 const sp=String(start).split(':'),ep=String(end).split(':'),opts={f,t,amount,start,end,travel:legacy||flags.includes('intercity'),allowLocalMovement:flags.includes('local'),allowIntercityTravel:legacy||flags.includes('intercity'),allowBorderCrossing:legacy||flags.includes('border'),carryCash:legacy||flags.includes('carry'),now,geography:d.geography};if(sp.length>=3)opts.startCity=sp[1];if(ep.length>=3)opts.endCity=ep[1];const {rows,ref}=calculate(d,opts);
 const link=new URL(url);link.search=new URLSearchParams({a:amount,f,t,start,end,travel:opts.allowIntercityTravel||opts.allowBorderCrossing?'1':'0',carry:opts.carryCash?'1':'0'});
 return `${n(amount)} ${f} → ${t}\nОриентир ЦБ: ${n(ref)} ${t} (${d.market_date||'дата неизвестна'})\n`+(rows.length?rows.slice(0,3).map((r,i)=>`${i+1}. ${r.name}: ${n(r.z)} ${t}${r.travel?' (поездка/перемещение явно разрешены)':''}\n   ${r.path.map(e=>e.description).join(' / ')}`).join('\n'):'Нет подходящих актуальных справочных маршрутов.')+'\nКурс и наличие уточнить. Неизвестные комиссии не учтены.\n'+link.href;
}
export default {async fetch(req,env){
 const pathname=new URL(req.url).pathname;
 if(req.method==='POST'&&pathname==='/api/v1/calculate'){
  if(!env.FX_APP_URL)return Response.json({error:'not_configured'},{status:503});
  let input;try{const raw=await req.text();if(raw.length>8192)return Response.json({error:'request_too_large'},{status:413});input=JSON.parse(raw)}catch{return Response.json({error:'invalid_json'},{status:400})}
  try{const root=new URL(env.FX_APP_URL);if(root.protocol!=='https:')return Response.json({error:'https_required'},{status:503});const [sr,gr]=await Promise.all([fetch(new URL('rates.json',root)),fetch(new URL('geography.json',root))]);if(!sr.ok||!gr.ok)throw Error('snapshot unavailable');const [snapshot,geography]=await Promise.all([sr.json(),gr.json()]);if(snapshot.schema!=='maco-fx.snapshot.v1'||geography.schema!=='maco-fx.geography.v1')throw Error('invalid snapshot');return Response.json(calculateApi(input,snapshot,geography),{headers:{'Cache-Control':'no-store','Access-Control-Allow-Origin':'*'}})}catch(e){return Response.json({error:e.message==='invalid route'||e.message==='invalid fields'||e.message==='invalid option'||e.message==='invalid cost'?'invalid_request':'calculation_unavailable'},{status:e.message==='invalid route'||e.message==='invalid fields'||e.message==='invalid option'||e.message==='invalid cost'?400:502})}
 }
 if(req.method==='GET'&&PUBLIC_DATA[pathname]){
  if(!env.FX_APP_URL)return new Response('Not configured',{status:503});
  let base;try{base=new URL(env.FX_APP_URL)}catch{return new Response('Invalid application URL',{status:503})}
  if(base.protocol!=='https:')return new Response('HTTPS required',{status:503});
  try{const target=new URL(PUBLIC_DATA[pathname],base),response=await fetch(target,{headers:{Accept:'application/json'}});return new Response(response.body,{status:response.status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'public, max-age=60','Access-Control-Allow-Origin':'*'}})}catch{return new Response('Published data unavailable',{status:502})}
 }
 if(req.method!=='POST'||pathname!=='/telegram')return new Response('MACO FX bot',{status:req.method==='GET'?200:405});
 if(!env.WEBHOOK_SECRET||req.headers.get('X-Telegram-Bot-Api-Secret-Token')!==env.WEBHOOK_SECRET)return new Response('Forbidden',{status:403});
 if(!env.TELEGRAM_BOT_TOKEN||!env.FX_APP_URL||!env.FX_ALLOWED_CHAT_IDS)return new Response('Not configured',{status:503});
 let u;try{u=await req.json()}catch{return new Response('Bad request',{status:400})}
 const m=u.message;if(!m?.text||!m.chat||!env.FX_ALLOWED_CHAT_IDS.split(',').map(x=>x.trim()).includes(String(m.chat.id)))return new Response('OK');
 const entity=m.entities?.find(e=>e.type==='bot_command'&&e.offset===0);if(!entity)return new Response('OK');
 const cmd=m.text.split(/\s+/)[0];if(cmd.includes('@')&&cmd.split('@')[1].toLowerCase()!==(env.BOT_USERNAME||'').toLowerCase())return new Response('OK');
 if(!['/fx','/start','/help','/status','/rate','/watch'].includes(cmd.split('@')[0].toLowerCase()))return new Response('OK');
 try{
  const url=new URL(env.FX_APP_URL);if(url.protocol!=='https:'||url.username||url.password)throw Error('HTTPS required');
  const command=cmd.split('@')[0].toLowerCase();let d={};
  if(['/rate','/status','/watch'].includes(command)){
   const r=await fetch(new URL('./rates.json',url),{cache:'no-store'});if(!r.ok)throw Error('rates unavailable');d=await r.json();if(d.schema!=='maco-fx.snapshot.v1')throw Error('schema');
   if(command==='/rate'||command==='/watch'){const g=await fetch(new URL('./geography.json',url),{cache:'no-store'});if(!g.ok)throw Error('geography unavailable');d.geography=await g.json()}
  }
  let text=answer(m.text,d,url.href);
  if(command==='/watch'){
   if(m.chat.type!=='private')text='Управление наблюдениями доступно только в личном чате с ботом.';
   else if(!env.FX_KV)text='Наблюдения Telegram не настроены владельцем. Browser-local наблюдения доступны в приложении.';
   else {
    const parsed=parseWatchCommand(m.text,d.geography);if(parsed.error)text=parsed.error;
    else {const key=`watches:${m.chat.id}`,items=JSON.parse(await env.FX_KV.get(key)||'[]');
     if(parsed.action==='list')text=items.length?items.map(x=>`${x.id} · ${x.from_amount} ${x.from_currency} → ${x.to_currency} · ${x.start} → ${x.end}`).join('\n'):'Активных наблюдений нет.';
     if(parsed.action==='add'){if(env.FX_ALLOWED_CHAT_IDS.split(',').filter(Boolean).length>MAX_WATCH_CHATS)text='Достигнут безопасный лимит бесплатной конфигурации: не более 20 разрешённых чатов.';else if(items.length>=MAX_WATCHES_PER_CHAT)text=`Достигнут лимит: не более ${MAX_WATCHES_PER_CHAT} наблюдений на чат.`;else{items.push(parsed.observation);await env.FX_KV.put(key,JSON.stringify(items));text=`Наблюдение создано: ${parsed.observation.id}. Уведомления работают после включения расписания владельцем.`}}
     if(parsed.action==='remove'){const filtered=items.filter(x=>x.id!==parsed.id);if(filtered.length===items.length)text='Наблюдение с таким ID не найдено.';else{await env.FX_KV.put(key,JSON.stringify(filtered));text='Наблюдение удалено.'}}
     if(['pause','resume','target'].includes(parsed.action)){const watch=items.find(x=>x.id===parsed.id);if(!watch)text='Наблюдение с таким ID не найдено.';else{if(parsed.action==='pause')watch.active=false;if(parsed.action==='resume')watch.active=true;if(parsed.action==='target')watch.target_rate=parsed.target_rate;await env.FX_KV.put(key,JSON.stringify(items));text=parsed.action==='target'?'Целевой курс обновлен.':parsed.action==='pause'?'Наблюдение приостановлено.':'Наблюдение возобновлено.'}}
    }
   }
  }
  if(text){const payload={chat_id:m.chat.id,text,link_preview_options:{is_disabled:true}};if(['/fx','/start'].includes(command))payload.reply_markup={inline_keyboard:[[{text:'Открыть MACO FX',...(m.chat.type==='private'?{web_app:{url:url.href}}:{url:url.href})}]]};const sent=await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!sent.ok)throw Error('send failed');}
  return new Response('OK')
 }catch{return new Response('Temporary error',{status:503})}
},async scheduled(_controller,env,ctx){ctx.waitUntil(runNotifications(env))}};
