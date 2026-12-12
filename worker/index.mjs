import {calculate,C,validFilter} from '../docs/engine.mjs';
const PUBLIC_DATA={
 '/api/v1/openapi':'api/v1/openapi.json',
 '/api/v1/snapshot':'rates.json',
 '/api/v1/geography':'geography.json',
 '/api/v1/commercial-quotes':'commercial_quotes.json',
 '/api/v1/commercial-log':'commercial_update_log.json',
 '/api/v1/discovery':'discovery.json',
 '/api/v1/observations/schema':'api/v1/observations.schema.json',
 '/api/v1/catalog-proposals/schema':'api/v1/catalog-proposal.schema.json',
};
const n=x=>new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(x);
export function answer(command,d,url,now=Date.now()){
 const [cmd,...a]=command.trim().split(/\s+/);const c=cmd.split('@')[0].toLowerCase();
 if(c==='/fx'||c==='/start')return 'MACO FX — калькулятор, без денежных операций.\n'+url;
 if(c==='/help')return '/fx — открыть калькулятор\n/status — дата базы\n/rate 250000 RUB RSD RU:tver:cash RS:novi-sad:cash — город и форма средств\n/rate 250000 RUB RSD RU:cash RS:cash intercity border carry — разрешения указываются отдельно\nСумма в группе видна другим участникам.';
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
 if(!['/fx','/start','/help','/status','/rate'].includes(cmd.split('@')[0].toLowerCase()))return new Response('OK');
 try{const url=new URL(env.FX_APP_URL);if(url.protocol!=='https:'||url.username||url.password)throw Error('HTTPS required');let d={};if(['/rate','/status'].includes(cmd.split('@')[0].toLowerCase())){const r=await fetch(new URL('./rates.json',url),{cache:'no-store'});if(!r.ok)throw Error('rates unavailable');d=await r.json();if(d.schema!=='maco-fx.snapshot.v1')throw Error('schema');if(cmd.toLowerCase().startsWith('/rate')){const g=await fetch(new URL('./geography.json',url),{cache:'no-store'});if(g.ok)d.geography=await g.json()}}const text=answer(m.text,d,url.href);if(text){const payload={chat_id:m.chat.id,text,link_preview_options:{is_disabled:true}};if(['/fx','/start'].includes(cmd.split('@')[0].toLowerCase()))payload.reply_markup={inline_keyboard:[[{text:'Открыть MACO FX',...(m.chat.type==='private'?{web_app:{url:url.href}}:{url:url.href})}]]};const sent=await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!sent.ok)throw Error('send failed');}return new Response('OK')}catch{return new Response('Temporary error',{status:503})}
}};
