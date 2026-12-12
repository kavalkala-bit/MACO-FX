// Shared deterministic calculator; never executes financial operations.
export const C=['RUB','RSD','EUR','USD'];
export const ST=['RU:cash','RU:bank','RU:card','RS:cash','RS:bank','RS:card'];
export const FILTERS=['any',...ST,'RU:any','RS:any','any:cash','any:bank','any:card'];
const endpointParts=value=>{const p=String(value||'any').split(':');if(p.length===2)return {country_id:p[0],form:p[1]};if(p.length===3)return {country_id:p[0],city_id:p[1],form:p[2]};if(p.length===4)return {country_id:p[0],city_id:p[1],location_id:p[2],form:p[3]};return {country_id:'any',form:'any'};};
export const validFilter=(value,geography=[])=>{if(value==='any'||FILTERS.includes(value))return true;const p=endpointParts(value),geo=Array.isArray(geography)?null:geography,cities=geo?.cities?.map(c=>c.city_id)||geography;const cityOk=!p.city_id||['*','any'].includes(p.city_id)||cities.includes(p.city_id);const loc=geo?.locations?.find(x=>x.location_id===p.location_id);const locationOk=!p.location_id||['*','any'].includes(p.location_id)||(/^[a-z0-9_-]+$/.test(p.location_id)&&(!geo||!!loc&&loc.country_id===p.country_id&&loc.city_id===p.city_id));return ['RU','RS'].includes(p.country_id)&&['cash','bank','card','mobile_balance','any'].includes(p.form)&&cityOk&&locationOk;};
export const matches=(filter,state)=>{const f=endpointParts(filter),s=endpointParts(state);return (f.country_id==='any'||f.country_id===s.country_id)&&(f.form==='any'||f.form===s.form)&&(!f.city_id||f.city_id==='any'||f.city_id===s.city_id||s.city_id==='*')&&(!f.location_id||f.location_id==='any'||f.location_id===s.location_id||s.location_id==='*');};
export const pos=x=>typeof x==='number'&&Number.isFinite(x)&&x>0;
export const nonneg=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0;
export const allowed=(p,level)=>p.tier==='A'||(p.tier==='B'&&level==='B');
export const stateNames={'RU:cash':'Россия, наличные (старая настройка: Москва)','RU:bank':'Россия, счет','RS:cash':'Сербия, наличные (старая настройка: Нови-Сад)','RS:bank':'Сербия, счет','RU:card':'Россия, карта','RS:card':'Сербия, карта'};
const providerCities=p=>p.city_id||({RU:'moscow',RS:'novi-sad'}[p.country_id||p.place]||'*');
const providerCountry=p=>p.country_id||p.place;
const providerLocations=p=>p.location_ids||[p.location_id||p.id];
const inCity=(p,city,location,allowTravel)=>{if(p.remote||providerCities(p)==='*')return true;if(!city||city==='any')return false;if(providerCities(p)!==city&&!allowTravel)return false;if(location&&location!=='any'&&!providerLocations(p).includes(location)&&!allowTravel)return false;return true;};
const inEndpoint=(p,filter,city,location,allowTravel)=>{const c=endpointParts(filter).country_id;if(c!=='any'&&c!==providerCountry(p))return true;return inCity(p,city,location,allowTravel);};
const stateFor=(p,form,location,geo)=>geo?`${providerCountry(p)}:${providerCities(p)}:${location}:${form}`:`${p.place}:${p.type}`;
const stateForm=s=>endpointParts(s).form;
const samePlace=(a,b)=>{const x=endpointParts(a),y=endpointParts(b);return x.country_id===y.country_id&&x.city_id===y.city_id&&x.location_id===y.location_id;};
const mayMove=(a,b,allowTravel,carryCash)=>{if(a===b)return true;const x=endpointParts(a),y=endpointParts(b);if(x.form!==y.form)return false;const crosses=x.country_id!==y.country_id;const cashPair=x.form==='cash'&&y.form==='cash';if(crosses)return cashPair&&allowTravel&&carryCash;const changesPlace=(x.city_id&&y.city_id&&x.city_id!==y.city_id&&x.city_id!=='*'&&y.city_id!=='*')||(x.location_id&&y.location_id&&x.location_id!==y.location_id&&x.location_id!=='*'&&y.location_id!=='*');if(changesPlace&&(!allowTravel||(cashPair&&!carryCash)))return false;return true;};
const locationLabel=(state,geo)=>{const p=endpointParts(state);const city=geo?.cities?.find(c=>c.city_id===p.city_id)?.name;const loc=geo?.locations?.find(l=>l.location_id===p.location_id)?.name;return [p.country_id,city,loc,p.form].filter(Boolean).join(' · ')||stateNames[state]||state;};
export function netAfterFees(amount,{fixed=0,percent=0,min=0,max=Infinity}={}){if(!pos(amount)||!nonneg(fixed)||!nonneg(percent)||percent>=100||amount<min||amount>max)return null;const net=amount-fixed-amount*percent/100;return pos(net)?net:null;}
export function calculate(d,o={}){
 const {f='RUB',t='RSD',amount=100000,start='any',end='any',trust='B',cash=true,bank=true,transfer=true,cross=true,travel=false,allowTravel=travel,carryCash=travel,travelCost=0,includeStale=false,offers=[],now=Date.now(),startCity,endCity,startLocation,endLocation,geography=null}=o;const geo=Object.hasOwn(o,'startCity')||Object.hasOwn(o,'endCity');
 const rows=[],edges=[]; const ref=amount*d.market[f]/d.market[t];
 if(!C.includes(f)||!C.includes(t)||!pos(amount)||!validFilter(start,geography||[])||!validFilter(end,geography||[])) return {rows,ref};
 for(const p of d.providers){if(!allowed(p,trust)||p.status==='unavailable'||!(p.type==='cash'?cash:p.type==='cash_in'?transfer:bank))continue;
 const age=(now-Date.parse(p.observed))/86400000; const stale=p.status==='stale'||!Number.isFinite(age)||age>2;
 if(stale&&!includeStale)continue;
 const state=p.place+':'+p.type;
 for(const [c,[buy,sell,fee]] of Object.entries(p.q)){
 if(!nonneg(fee)||fee>=100||(buy>sell&&sell>0))continue;
 for(const loc of providerLocations(p)){if(geo&&(!inEndpoint(p,start,startCity,startLocation,allowTravel)||!inEndpoint(p,end,endCity,endLocation,allowTravel)))continue;const astate=stateFor(p,p.funds_form?.[0]||p.type,loc,geo),b={p,start:astate,end:astate,type:p.type,stale,description:(p.sourceDate||p.observed||'дата неизвестна')+(stale?' · устарело':'')};
 if(pos(buy)&&c!==p.base)edges.push({...b,f:c,t:p.base,fn:x=>x*(1-fee/100)*buy});
 if(pos(sell)&&c!==p.base)edges.push({...b,f:p.base,t:c,fn:x=>x*(1-fee/100)/sell});}
 }}
 for(const offer of offers){const p=[...d.providers,...d.watch].find(p=>p.id===offer.id);const output=pos(offer.output)?offer.output:netAfterFees(offer.input,{fixed:offer.fixed_fee||0,percent:offer.fee_percent||0,min:offer.min_input||0,max:offer.max_input??Infinity});if(!p||!allowed(p,trust)||['blocked','unavailable','research'].includes(p.status)||!(p.type==='transfer'||p.type==='cash_in'?transfer:p.type==='cash'?cash:bank)||!pos(offer.input)||!pos(output)||!validFilter(offer.start,geography||[])||!validFilter(offer.end,geography||[])||!C.includes(offer.f)||!C.includes(offer.t)||!Number.isFinite(Date.parse(offer.expiry))||Date.parse(offer.expiry)<now)continue;
 if(offer.f===offer.t&&offer.start===offer.end)continue;
 if(p.type==='cash_in'&&(offer.f!==offer.t||stateForm(offer.start)!=='cash'||!['bank','card'].includes(stateForm(offer.end))))continue;
 if(p.type!=='transfer'&&p.type!=='cash_in'&&(offer.start!==p.place+':'+p.type||offer.end!==offer.start||offer.f===offer.t))continue;
 if(geo&&(!inEndpoint(p,start,startCity,startLocation,allowTravel)||!inEndpoint(p,end,endCity,endLocation,allowTravel)))continue;
 const stateWithLocation=(s,selectedCity)=>{const parts=s.split(':');if(!geo)return s;if(parts.length===3)return `${parts[0]}:${parts[1]}:*:${parts[2]}`;if(p.remote&&parts.length===2&&selectedCity&&geography?.cities?.some(c=>c.city_id===selectedCity&&c.country_id===parts[0]))return `${parts[0]}:${selectedCity}:*:${parts[1]}`;return s;};const startState=stateWithLocation(offer.start,startCity),endState=stateWithLocation(offer.end,endCity);
 edges.push({p,start:startState,end:endState,type:p.type,f:offer.f,t:offer.t,description:'Индивидуальная котировка · '+offer.expiry,fn:x=>Math.abs(x-offer.input)<.00001?output:null});}
 function accept(path,z,between=false){if(!pos(z))return;const a=path[0],b=path.at(-1);
 // Match flexible geography/method filters against actual endpoints; never assume account/card equivalence.
 const starts=matches(start,a.start)?[a.start]:[start],ends=matches(end,b.end)?[b.end]:[end];
 for(const s of starts)for(const e of ends){const before=s!==a.start,after=e!==b.end;if(before&&!mayMove(s,a.start,allowTravel,carryCash))continue;if(after&&!mayMove(b.end,e,allowTravel,carryCash))continue;let cost=0;if((before||after||between)&&pos(travelCost))cost=travelCost*d.market.RUB/d.market[t];const net=z-cost;if(!pos(net))continue;
 rows.push({path,z:net,travel:before||after||between,travelCost:cost,fromState:s,toState:e,stale:path.some(x=>x.stale),name:path.map(x=>x.p.name).filter((v,i,ar)=>!i||v!==ar[i-1]).join(' → ')});}
 }
 for(const a of edges.filter(x=>x.f===f)){const z=a.fn(amount);if(!pos(z))continue;if(a.t===t)accept([a],z);else if(cross&&f!==t)for(const b of edges.filter(x=>x.f===a.t&&x.t===t)){
 const diff=a.end!==b.start;if(diff&&!mayMove(a.end,b.start,allowTravel,carryCash))continue;
 // Distinct bank balances are not assumed to be interchangeable.
 if(a.type==='bank'&&b.type==='bank'&&a.p.id!==b.p.id)continue;
 // A payout to a generic bank account cannot be treated as funded at another bank.
 if((a.type==='transfer'&&b.type==='bank')||(a.type==='bank'&&b.type==='transfer'))continue;
 accept([a,b],b.fn(z),diff);
 }}
 rows.sort((a,b)=>Number(a.stale)-Number(b.stale)||b.z-a.z);return {rows,ref};
}
