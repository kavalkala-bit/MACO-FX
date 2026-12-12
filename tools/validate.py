import json, math, re, sys, datetime as dt
from pathlib import Path
from urllib.parse import urlparse
C={'RUB','EUR','USD','RSD'}
CC=C|{'CHF','GBP','AUD','CAD','BAM','HUF','SEK','NOK','DKK'}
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
        if p in d['watch']:need(p['type'] in ('cash','bank','transfer','cash_in'),'watch type')
        if p['tier']=='A':need(bool(p.get('registry_id')) and link(p.get('registry_url','')) and date(p['registry_checked_at'])<=date(d['as_of']),'A requires registry evidence')
    for p in d['providers']:
        need(p['place'] in ('RU','RS') and p['type'] in ('cash','bank') and p['base'] in C,'location/type/base')
        need(date(p['observed'])<=date(d['as_of']) and p['status'] in ('reference','stale','unavailable'),'date/status')
        for c,v in p['q'].items():need(c in C and c!=p['base'] and len(v)==3 and all(num(i) for i in v) and v[2]<100 and (not v[1] or v[0]<=v[1]),'rate '+p['id'])
        for c,m in p.get('quote_meta',{}).items():
            need(c in p['q'] and m.get('status') in ('reference','stale','unavailable') and date(m['observed'])<=date(d['as_of']),'currency pair freshness '+p['id'])
    return True
def check_geography(g,d):
    def need(x,msg):
        if not x:raise ValueError(msg)
    def date(x):return dt.date.fromisoformat(x)
    def link(x):return urlparse(x).scheme=='https' and bool(urlparse(x).netloc)
    need(g.get('schema')=='maco-fx.geography.v1','geography schema')
    countries={x['country_id'] for x in g['countries']};cities={x['city_id']:x['country_id'] for x in g['cities']};ids=set();providers={p['id'] for p in d['providers']+d['watch']}
    need(countries=={'RU','RS'},'countries')
    need('tver' in cities and cities['tver']=='RU','Tver city')
    for loc in g['locations']:
        need(loc['location_id'] not in ids,'duplicate location');ids.add(loc['location_id'])
        need(loc['provider_id'] in providers,'unknown location provider')
        need(loc['country_id'] in countries and (loc['city_id']=='*' or cities.get(loc['city_id'])==loc['country_id']),'location country/city')
        need(bool(loc.get('address')) and bool(loc.get('source')) and link(loc['source']),'location address/source')
        need(date(loc['checked_at'])<=date(d['as_of']),'future location check')
        need(all(isinstance(loc.get(k),list) for k in ('funds_in','funds_out','currencies_in','currencies_out')),'location methods/currencies')
    return True
def check_commercial(q,log=None,discovery=None,rates=None):
    def need(x,msg):
        if not x:raise ValueError(msg)
    def link(x):return urlparse(x).scheme=='https' and bool(urlparse(x).netloc)
    need(q.get('schema')=='maco-fx.commercial-quotes.v1' and isinstance(q.get('sources'),dict) and isinstance(q.get('history'),list),'commercial schema')
    for sid,s in q['sources'].items():
        need(re.fullmatch('[a-z0-9_-]+',sid) and link(s.get('source_url','')),'commercial source URL/id')
        need(s.get('source_kind') in ('direct_provider','aggregator','research'),'commercial source kind')
        need(s.get('source_id')==sid and s.get('extraction_method') and s.get('status') in ('ok','research_only','parse_error','error','stale'),'commercial metadata')
        need(s.get('country_id') in ('RU','RS') and (s.get('city_id') is None or isinstance(s.get('city_id'),str)),'commercial location')
        for r in s.get('records',[]):
            need(r.get('evidence_class') in ('A','B','C'),'quote evidence class')
            quote_currency=r.get('quote_currency') or s.get('base_currency')
            need(r.get('currency') in CC and quote_currency in CC and type(r.get('denomination')) in (int,float) and r['denomination']>0,'commercial denomination/pair')
            need(r.get('operation_type') and r.get('direction') and type(r.get('eligible_for_engine')) is bool,'commercial record semantics')
            if r['evidence_class']=='A':
                need(r.get('evidence_kind')=='exact_transaction_quote' and r.get('confirmed_by') and r.get('conditions_confirmed') is True and r.get('input',0)>0 and r.get('output',0)>0 and r.get('expires_at'),'A requires exact confirmed quote and expiry')
            if r['evidence_class']=='B':
                need(s.get('source_kind')=='direct_provider' and type(r.get('buy')) in (int,float) and type(r.get('sell')) in (int,float),'B requires direct public buy/sell quote')
            need(link(r.get('source_url','')) and r.get('source_url')==s['source_url'] and bool(r.get('fetched_at')) and bool(r.get('extraction_method')),'quote lineage')
            if r['eligible_for_engine']:
                need(s['status']=='ok' and r.get('currency') in C and quote_currency in C and bool(r.get('rate_date')) and type(r.get('buy')) in (int,float) and type(r.get('sell')) in (int,float) and 0<r['buy']<=r['sell'],'eligible quote date/values')
                day=dt.date.fromisoformat(r['rate_date'][:10]);need(rates is None or day<=dt.date.fromisoformat(rates['as_of']),'future quote')
                bounds={'RUB':(.1,10),'EUR':(50,300),'USD':(50,300),'RSD':(.01,100)}[r['currency']];need(bounds[0]<=r['buy']/r['denomination']<=r['sell']/r['denomination']<=bounds[1],'quote anomaly')
    for event in q.get('history',[]):
        need(event.get('source_id') in q['sources'] and bool(event.get('fetched_at')) and event.get('status') in ('ok','research_only','error','parse_error','stale','dated','undated','older_data_preserved'),'pair history event')
        if event.get('pair_id'):
            need(event.get('currency') in CC and event.get('quote_currency') in CC,'pair history currencies')
    if log is not None:
        need(log.get('schema')=='maco-fx.commercial-log.v1' and isinstance(log.get('sources'),list),'commercial log schema')
        need(all(x.get('status') in ('ok','research_only','error','parse_error','stale') for x in log['sources']),'commercial log status')
    if discovery is not None:
        need(discovery.get('schema')=='maco-fx.discovery.v1' and isinstance(discovery.get('candidates'),list),'discovery schema')
        for item in discovery['candidates']:
            need(item.get('status') in ('registry_candidate','verified_service_quote_required') and item.get('rate_available') is False and link(item.get('source','')),'discovery cannot become a quote')
            if item.get('status')=='verified_service_quote_required':
                need(item.get('origin')=='official_manual_review' and bool(item.get('evidence')) and bool(item.get('funds_in')) and bool(item.get('funds_out')),'verified service candidate evidence')
    return True
if __name__=='__main__':
    snapshot=json.loads(Path(sys.argv[1] if len(sys.argv)>1 else 'docs/rates.json').read_text(encoding='utf8'));check(snapshot)
    geo_path=Path('docs/geography.json')
    if geo_path.exists():check_geography(json.loads(geo_path.read_text(encoding='utf8')),snapshot)
    commercial=Path('docs/commercial_quotes.json');log=Path('docs/commercial_update_log.json');discovery=Path('docs/discovery.json')
    if commercial.exists():check_commercial(json.loads(commercial.read_text(encoding='utf8')),json.loads(log.read_text(encoding='utf8')) if log.exists() else None,json.loads(discovery.read_text(encoding='utf8')) if discovery.exists() else None,snapshot)
    print('PASS: snapshot, geography, commercial feed and discovery validation')
