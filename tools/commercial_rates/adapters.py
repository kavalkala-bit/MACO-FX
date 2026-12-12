"""Public HTML adapters. No JavaScript challenges, login, or CAPTCHA handling."""
from __future__ import annotations
import datetime as dt, json, re, sys, urllib.request
from html.parser import HTMLParser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCES={
 'tacka':('https://www.menjacnicatacka.co.rs/','RS','novi-sad','RSD','tacka'),
 'europlus':('https://menjacnicanovisad.rs/','RS','novi-sad','RSD','europlus'),
 'isidora':('https://menjacniceisidora.rs/','RS','novi-sad','isidora'),
 'markovic':('https://menjacnicamarkovic.rs/sr/kursna-lista/','RS','novi-sad','RSD','markovic'),
 'kursdanas':('https://kursdanas.rs/menjacnice/novi-sad','RS','novi-sad','RSD','kursdanas'),
 'avangard':('https://www.avangard.ru/rus/private/currency/','RU',None,'RUB','avangard'),
}
class Tables(HTMLParser):
 def __init__(self):super().__init__();self.rows=[];self.row=None;self.cell=None;self.cells=[]
 def handle_starttag(self,t,a):
  if t=='tr':self.row=True;self.cells=[]
  elif self.row and t in ('td','th'):self.cell=True;self.buf=[]
 def handle_data(self,x):
  if self.cell:self.buf.append(x)
 def handle_endtag(self,t):
  if t in ('td','th') and self.cell:self.cells.append(' '.join(''.join(self.buf).split()));self.cell=False
  elif t=='tr' and self.row:
   if self.cells:self.rows.append(self.cells)
   self.row=False

def parse(html,source_id,fetched_at):
 p=Tables();p.feed(html);text=' '.join(' '.join(r) for r in p.rows);records=[]
 date_patterns=[r'(\d{2})\.(\d{2})\.(\d{4})(?:\s+(\d{2}):(\d{2}))?',r'(\d{4})-(\d{2})-(\d{2})']
 rate_date=None
 for pat in date_patterns:
  m=re.search(pat,html)
  if m:
   try:
    if pat.startswith('(\\d{2})'):rate_date=f'{m[3]}-{m[2]}-{m[1]}'+(f'T{m[4]}:{m[5]}:00' if m[4] else '')
    else:rate_date=m[0]
   except (ValueError,IndexError):pass
   if rate_date:break
 currencies={'EUR':'EUR','ЕВРО':'EUR','€':'EUR','USD':'USD','ДОЛАР':'USD','$':'USD','RUB':'RUB','РУБ':'RUB','RSD':'RSD'}
 for row in p.rows:
  joined=' '.join(row).upper()
  if source_id=='kursdanas':
   m=re.search(r'(\d[\d.]*)\s*(EUR|USD|RUB)\s+(\d[\d.]*)\s*RSD',joined)
   if m:
    amount=float(m[1].replace('.',''));value=float(m[3].replace('.',''))/amount
    if 0<value<1000:records.append({'currency':m[2],'quote_currency':'RSD','value':value,'denomination':1,'operation_type':'aggregated_reference','direction':'RSD per unit of source currency','rate_date':rate_date,'eligible_for_engine':False,'warning':'Third-party one-sided aggregator reference; not a direct exchange quote'})
   continue
  cur=next((v for k,v in currencies.items() if k in joined),None)
  nums=[]
  for cell in row:
   s=cell.replace(' ','').replace(',','.'); nums.extend(float(x) for x in re.findall(r'(?<![\w/])\d+(?:\.\d+)?',s) if float(x)>0)
  if cur and len(nums)>=2 and nums[0]<=nums[1] and nums[1]<1e6:
   records.append({'currency':cur,'buy':nums[0],'sell':nums[1],'denomination':1,'operation_type':'cash_exchange','direction':'provider_buys/provider_sells','rate_date':rate_date,'eligible_for_engine':bool(rate_date and source_id in ('tacka','markovic')),'warning':None if rate_date else 'Source rate date is not explicit; retained for research only'})
 if source_id=='kursdanas':
  for match in re.finditer(r'(?:lista\s+od|poslednja\s+izmena|последња\s+измена)[^0-9]{0,20}(\d{2})\.(\d{2})\.(\d{4})',html,re.I):
   rate_date=f'{match[3]}-{match[2]}-{match[1]}';break
   
  if not rate_date:
   for r in records:r['eligible_for_engine']=False;r['warning']='No exact per-row date extracted'
 # Every quote carries lineage independent of its enclosing source object.
 for rec in records:rec.update(source_url=SOURCES[source_id][0],fetched_at=fetched_at,city_id=SOURCES[source_id][2],extraction_method='python.html.parser.table-v1')
 # Marković and other tables must retain only currencies actually represented.
 return {'source_id':source_id,'source_url':SOURCES[source_id][0],'fetched_at':fetched_at,'rate_date':rate_date,'country_id':SOURCES[source_id][1],'city_id':SOURCES[source_id][2],'base_currency':SOURCES[source_id][3],'extraction_method':'python.html.parser.table-v1','records':records,'status':'ok' if records else 'parse_error','warning':None if records else 'No supported rate rows parsed'}

def fetch(url):
 req=urllib.request.Request(url,headers={'User-Agent':'MACO-FX-rate-monitor/1.0 (public page; low-frequency; no challenge bypass)','Accept':'text/html'})
 with urllib.request.urlopen(req,timeout=15) as r:
  if 'text/html' not in r.headers.get('Content-Type',''):raise ValueError('not public HTML')
  return r.read().decode(r.headers.get_content_charset() or 'utf-8','replace')
def atomic(path,data):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8');json.loads(tmp.read_text(encoding='utf8'));tmp.replace(path)
def refresh(today=None,fetcher=fetch,root=ROOT):
 now=(today or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0).isoformat().replace('+00:00','Z');dbp=root/'docs/commercial_quotes.json';logp=root/'docs/commercial_update_log.json'
 try: db=json.loads(dbp.read_text(encoding='utf8'))
 except (OSError,ValueError):db={'schema':'maco-fx.commercial-quotes.v1','sources':{},'history':[]}
 log={'schema':'maco-fx.commercial-log.v1','updated_at':now,'sources':[]};history=list(db.get('history',[]))[-250:]
 for sid,(url,country,city,base,*_) in SOURCES.items():
  prev=db.get('sources',{}).get(sid,{})
  try:
   parsed=parse(fetcher(url),sid,now)
   if parsed['status']!='ok':raise ValueError(parsed['warning'])
   # Do not let undated, stale, malformed, or city-ambiguous data replace a snapshot.
   recency=parsed['rate_date'] and (now[:10]-parsed['rate_date'][:10]) if False else None
   parsed['previous_valid_fetched_at']=prev.get('fetched_at') if not any(r['eligible_for_engine'] for r in parsed['records']) else None
   if not any(r['eligible_for_engine'] for r in parsed['records']):
    parsed['status']='research_only'
    if prev.get('records'):
     # Preserve the last usable snapshot verbatim; the undated observation remains in history.
     db.setdefault('sources',{})[sid]=prev
    else:db.setdefault('sources',{})[sid]=parsed
   else:
    date=dt.date.fromisoformat(parsed['rate_date'][:10]);today=dt.date.fromisoformat(now[:10])
    if date>today:raise ValueError('source quote date is in the future')
    for rec in parsed['records']:
     limits={'EUR':(50,300),'USD':(50,300),'RUB':(.1,10),'RSD':(.01,100)}[rec['currency']]
     if not limits[0]<=rec['buy']<=rec['sell']<=limits[1]:raise ValueError('anomalous rate magnitude/spread')
    old_date=prev.get('rate_date')
    if old_date and old_date[:10]>date.isoformat():
     parsed['status']='stale';parsed['warning']='Older source date than retained snapshot; previous rates preserved'
     db.setdefault('sources',{})[sid]=prev
    elif (today-date).days>3:
     parsed['status']='stale';parsed['warning']='Source rate is older than 3 days; retained for history, not eligible for ranking'
     for rec in parsed['records']:rec['eligible_for_engine']=False;rec['warning']=parsed['warning']
     if not prev.get('records'):db.setdefault('sources',{})[sid]=parsed
     else:db.setdefault('sources',{})[sid]=prev
    else:db.setdefault('sources',{})[sid]=parsed
   history.append({'source_id':sid,'fetched_at':now,'rate_date':parsed['rate_date'],'status':parsed['status'],'record_count':len(parsed['records']),'records':parsed['records'],'warning':parsed['warning']})
   log['sources'].append({'source_id':sid,'status':parsed['status'],'fetched_at':now,'rate_date':parsed['rate_date'],'warning':parsed['warning']})
  except Exception as e:
   # Keep previous valid payload verbatim; append an error event only.
   log['sources'].append({'source_id':sid,'status':'error','fetched_at':now,'last_valid_fetched_at':prev.get('fetched_at'),'rate_date':prev.get('rate_date'),'error':str(e)[:300]})
   history.append({'source_id':sid,'fetched_at':now,'rate_date':prev.get('rate_date'),'status':'error','warning':str(e)[:300]})
 db['history']=history[-250:];db['updated_at']=now
 atomic(dbp,db);atomic(logp,log)
 return db,log
if __name__=='__main__':
 _,log=refresh();print(json.dumps(log,ensure_ascii=False,indent=2))
