import json, math, re, sys, datetime as dt
from pathlib import Path
from urllib.parse import urlparse
C={'RUB','EUR','USD','RSD'}
def check(d):
    def need(x,msg):
        if not x:raise ValueError(msg)
    def date(x):return dt.date.fromisoformat(x)
    def num(x):return type(x) in (int,float) and math.isfinite(x) and x>=0
    def link(x):return urlparse(x).scheme=='https' and bool(urlparse(x).netloc)
    need(d['schema']=='maco-fx.snapshot.v1','schema');need(bool(d['snapshot_id']),'id');need(date(d['as_of'])<=dt.date.today(),'future snapshot')
    need(date(d['market_date'])<=date(d['as_of']),'market date');need(link(d['market_url']),'market source')
    need(set(d['market'])==C and all(num(v) and v>0 for v in d['market'].values()) and d['market']['RSD']==1,'market')
    need(not d.get('offers'),'Private offers must not be published')
    ids=set()
    for p in d['providers']+d['watch']:
        need(p['id'] not in ids and re.fullmatch('[a-z0-9_-]+',p['id']),'id collision/invalid id');ids.add(p['id'])
        need(p['tier'] in 'ABCD' and len(p['tier'])==1,'tier');need(bool(p['evidence']) and bool(p['name']),'evidence/name')
        need(not p.get('url') or link(p['url']),'source URL')
        if p['tier']=='A':need(bool(p.get('registry_id')) and link(p.get('registry_url','')) and date(p['registry_checked_at'])<=date(d['as_of']),'A requires registry evidence')
    for p in d['providers']:
        need(p['place'] in ('RU','RS') and p['type'] in ('cash','bank') and p['base'] in C,'location/type/base')
        need(date(p['observed'])<=date(d['as_of']) and p['status'] in ('reference','stale','unavailable'),'date/status')
        for c,v in p['q'].items():need(c in C and c!=p['base'] and len(v)==3 and all(num(i) for i in v) and v[2]<100 and (not v[1] or v[0]<=v[1]),'rate '+p['id'])
    return True
if __name__=='__main__':
    check(json.loads(Path(sys.argv[1] if len(sys.argv)>1 else 'docs/rates.json').read_text(encoding='utf8')));print('PASS: snapshot validation')
