import datetime as dt, json, tempfile, unittest
from pathlib import Path
from tools.commercial_rates.adapters import parse, SOURCES, refresh
from tools.commercial_rates.publish_quotes import apply
class Tests(unittest.TestCase):
 def fixture(self,name): return Path('tests/fixtures/commercial/'+name+'.html').read_text(encoding='utf8')
 def test_direct_and_undated_adapters_preserve_date_and_semantics(self):
  t=parse(self.fixture('tacka'),'tacka','2026-12-12T10:00:00Z');self.assertEqual(t['rate_date'],'2026-12-11');self.assertTrue(next(x for x in t['records'] if x['currency']=='RUB')['eligible_for_engine']);self.assertEqual(t['records'][0]['denomination'],1);self.assertEqual(t['records'][0]['operation_type'],'cash_exchange')
  for name in ('europlus','isidora'): self.assertFalse(parse(self.fixture(name),name,'2026-12-12T10:00:00Z')['records'][0]['eligible_for_engine'])
 def test_aggregator_and_ambiguous_avangard_never_become_engine_quotes(self):
  for name in ('kursdanas','avangard'):
   s=parse(self.fixture(name),name,'2026-12-12T10:00:00Z');self.assertTrue(s['records']);self.assertTrue(all(not x['eligible_for_engine'] for x in s['records']))
 def test_refresh_keeps_last_valid_snapshot_on_fetch_error(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'docs').mkdir();good=self.fixture('tacka')
   db,log=refresh(dt.datetime(2026,12,12,tzinfo=dt.timezone.utc),lambda url:good,root);saved=db['sources']['tacka'];db2,log2=refresh(dt.datetime(2026,12,13,tzinfo=dt.timezone.utc),lambda url:(_ for _ in ()).throw(RuntimeError('fixture offline')),root)
   self.assertEqual(db2['sources']['tacka'],saved);self.assertEqual(db2['sources']['tacka']['rate_date'],'2026-12-11');self.assertEqual(log2['sources'][0]['status'],'error')
 def test_publish_only_fresh_city_matched_source_quote(self):
  rates=json.loads(Path('docs/rates.json').read_text(encoding='utf8'));before=next(p for p in rates['providers'] if p['id']=='tacka')['q']['RUB'][:];commercial={'sources':{'tacka':parse(self.fixture('tacka'),'tacka','2026-12-12T10:00:00Z')}}
  self.assertFalse(apply(rates,commercial,dt.date(2026,12,12)));self.assertEqual(next(p for p in rates['providers'] if p['id']=='tacka')['q']['RUB'],before);self.assertEqual(next(p for p in rates['providers'] if p['id']=='tacka')['observed'],'2026-12-12')
  commercial['sources']['tacka']=dict(commercial['sources']['tacka']);commercial['sources']['tacka']['records']=[dict(x,rate_date='2026-12-12') for x in commercial['sources']['tacka']['records']]
  self.assertFalse(apply(rates,commercial,dt.date(2026,12,12)));self.assertEqual(next(p for p in rates['providers'] if p['id']=='tacka')['observed'],'2026-12-12')
