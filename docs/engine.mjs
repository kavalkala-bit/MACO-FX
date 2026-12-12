// Shared deterministic calculator; never executes financial operations.
export const C=['RUB','RSD','EUR','USD'];
export const ST=['RU:cash','RU:bank','RU:card','RS:cash','RS:bank','RS:card'];
export const FILTERS=['any',...ST,'RU:any','RS:any','any:cash','any:bank','any:card'];
export const matches=(filter,state)=>{const [c,m]=filter==='any'?['any','any']:filter.split(':');const [sc,sm]=state.split(':');return (c==='any'||c===sc)&&(m==='any'||m===sm);};
export const pos=x=>typeof x==='number'&&Number.isFinite(x)&&x>0;
export const nonneg=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0;
export const allowed=(p,level)=>p.tier==='A'||(p.tier==='B'&&level==='B');
export const stateNames={'RU:cash':'Москва, наличные','RU:bank':'Россия, счет','RS:cash':'Нови-Сад, наличные','RS:bank':'Сербия, счет','RU:card':'Россия, карта','RS:card':'Сербия, карта'};
export function calculate(d,o={}){
 const {f='RUB',t='RSD',amount=100000,start='any',end='any',trust='B',cash=true,bank=true,transfer=true,cross=true,travel=false,includeStale=false,offers=[],now=Date.now()}=o;
 const rows=[],edges=[]; const ref=amount*d.market[f]/d.market[t];
 if(!C.includes(f)||!C.includes(t)||!pos(amount)||!FILTERS.includes(start)||!FILTERS.includes(end)) return {rows,ref};
 for(const p of d.providers){if(!allowed(p,trust)||p.status==='unavailable'||!(p.type==='cash'?cash:bank))continue;
 const age=(now-Date.parse(p.observed))/86400000; const stale=p.status==='stale'||!Number.isFinite(age)||age>2;
 if(stale&&!includeStale)continue;
 const state=p.place+':'+p.type;
 for(const [c,[buy,sell,fee]] of Object.entries(p.q)){
 if(!nonneg(fee)||fee>=100||(buy>sell&&sell>0))continue;
 const b={p,start:state,end:state,type:p.type,stale,description:(p.sourceDate||p.observed||'дата неизвестна')+(stale?' · устарело':'')};
 if(pos(buy)&&c!==p.base)edges.push({...b,f:c,t:p.base,fn:x=>x*(1-fee/100)*buy});
 if(pos(sell)&&c!==p.base)edges.push({...b,f:p.base,t:c,fn:x=>x*(1-fee/100)/sell});
 }}
 for(const o of offers){const p=[...d.providers,...d.watch].find(p=>p.id===o.id);if(!p||!allowed(p,trust)||p.status==='blocked'||p.status==='unavailable'||!(p.type==='transfer'?transfer:p.type==='cash'?cash:bank)||!pos(o.input)||!pos(o.output)||!ST.includes(o.start)||!ST.includes(o.end)||!C.includes(o.f)||!C.includes(o.t)||!Number.isFinite(Date.parse(o.expiry))||Date.parse(o.expiry)<now)continue;
 if(o.f===o.t&&o.start===o.end)continue;
 if(p.type!=='transfer'&&(o.start!==p.place+':'+p.type||o.end!==o.start||o.f===o.t))continue;
 edges.push({p,start:o.start,end:o.end,type:p.type,f:o.f,t:o.t,description:'Индивидуальная котировка · '+o.expiry,fn:x=>Math.abs(x-o.input)<.00001?o.output:null});}
 // Travel is explicit; one cross-border cash carry per route at most.
 const canCarry=(a,b)=>travel&&a!==b&&a?.endsWith(':cash')&&b?.endsWith(':cash');
 function accept(path,z,between=0){if(!pos(z))return;const a=path[0],b=path.at(-1);
 // Match flexible geography/method filters against actual endpoints; never assume account/card equivalence.
 const starts=matches(start,a.start)?[a.start]:ST.filter(x=>matches(start,x)&&canCarry(x,a.start));
 const ends=matches(end,b.end)?[b.end]:ST.filter(x=>matches(end,x)&&canCarry(b.end,x));
 for(const s of starts)for(const e of ends){const before=s!==a.start,after=e!==b.end;
 const carries=+before+between+ +after;if(carries>1)continue;
 rows.push({path,z,travel:carries>0,fromState:s,toState:e,stale:path.some(x=>x.stale),name:path.map(x=>x.p.name).filter((v,i,ar)=>!i||v!==ar[i-1]).join(' → ')});}
 }
 for(const a of edges.filter(x=>x.f===f)){const z=a.fn(amount);if(!pos(z))continue;if(a.t===t)accept([a],z);else if(cross&&f!==t)for(const b of edges.filter(x=>x.f===a.t&&x.t===t)){
 const diff=a.end!==b.start;if(diff&&!canCarry(a.end,b.start))continue;
 // Distinct bank balances are not assumed to be interchangeable.
 if(a.type==='bank'&&b.type==='bank'&&a.p.id!==b.p.id)continue;
 // A payout to a generic bank account cannot be treated as funded at another bank.
 if((a.type==='transfer'&&b.type==='bank')||(a.type==='bank'&&b.type==='transfer'))continue;
 accept([a,b],b.fn(z),+diff);
 }}
 rows.sort((a,b)=>Number(a.stale)-Number(b.stale)||b.z-a.z);return {rows,ref};
}
