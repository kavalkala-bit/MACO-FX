"""Merge only explicit, current, direct-source quotes; leave rates untouched otherwise."""
import datetime as dt,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MAP={'tacka':'tacka','markovic':'markovic'}
def apply(rates,commercial,today):
 changed=False
 for sid,pid in MAP.items():
  src=commercial.get('sources',{}).get(sid)
  if not src or src.get('status')!='ok' or src.get('city_id')!='novi-sad' or src.get('base_currency')!='RSD':continue
  p=next((x for x in rates['providers'] if x['id']==pid and x.get('country_id',x.get('place'))=='RS' and x.get('city_id')=='novi-sad'),None)
  if not p:continue
  for q in src.get('records',[]):
   if not q.get('eligible_for_engine') or q.get('denomination')!=1 or q.get('operation_type')!='cash_exchange' or q['currency'] not in ('RUB','EUR','USD'):continue
   day=dt.date.fromisoformat(q['rate_date'][:10])
   if day>today or (today-day).days>2:continue
   old=p.get('observed')
   if old and day<dt.date.fromisoformat(old):continue
   expected={'EUR':(50,300),'USD':(50,300),'RUB':(.1,10)}[q['currency']]
   if not expected[0]<=q['buy']<=q['sell']<=expected[1]:continue
   value=[q['buy'],q['sell'],0]
   if p.get('q',{}).get(q['currency'])!=value or p.get('observed')!=day.isoformat() or p.get('sourceDate')!=day.isoformat():
    p.setdefault('q',{})[q['currency']]=value;p['observed']=day.isoformat();p['sourceDate']=day.isoformat();p['status']='reference';p['evidence']=f"Официальная таблица, дата курса {day.isoformat()}; автоматический разбор HTML ({q.get('extraction_method','table')}). Доступность номинала и комиссии подтвердить перед обменом.";changed=True
 if changed:
  rates['as_of']=max(rates['as_of'],today.isoformat());rates['snapshot_id']=f"fx-{rates['as_of']}-commercial"
 return changed
def main():
 ratesp=ROOT/'docs/rates.json';commercial=json.loads((ROOT/'docs/commercial_quotes.json').read_text(encoding='utf8'));rates=json.loads(ratesp.read_text(encoding='utf8'))
 if apply(rates,commercial,dt.date.today()):
  tmp=ratesp.with_suffix('.tmp');tmp.write_text(json.dumps(rates,ensure_ascii=False,indent=2)+'\n',encoding='utf8');json.loads(tmp.read_text(encoding='utf8'));tmp.replace(ratesp);print('Applied validated commercial quote snapshot')
 else:print('No eligible newer direct quote; rates unchanged')
if __name__=='__main__':main()
