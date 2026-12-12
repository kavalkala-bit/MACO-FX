import unittest, datetime as dt, json, copy
from pathlib import Path
from tools.refresh_cbr import parse,update
from tools.refresh_catalog import update as refresh_catalog
from tools.validate import check, check_geography
XML=b'<ValCurs Date="12.12.2026"><Valute><CharCode>RSD</CharCode><Nominal>100</Nominal><Value>75,8130</Value></Valute><Valute><CharCode>EUR</CharCode><Nominal>1</Nominal><Value>89,8726</Value></Valute><Valute><CharCode>USD</CharCode><Nominal>1</Nominal><Value>82,7937</Value></Valute></ValCurs>'
class Tests(unittest.TestCase):
 def test_nominal(self):
  day,m=parse(XML);self.assertAlmostEqual(m['RUB'],100/75.813);self.assertAlmostEqual(m['EUR'],89.8726*100/75.813)
 def test_no_provider_retimestamp(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));p=copy.deepcopy(d['providers']);d['market_date']='2026-12-11';update(d,XML,dt.date(2026,12,12));self.assertEqual(p,d['providers']);check(d)
 def test_missing(self):
  with self.assertRaises(ValueError):parse(b'<ValCurs Date="12.12.2026"/>')
 def test_future(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));
  with self.assertRaises(ValueError):update(d,XML,dt.date(2026,12,11))
 def test_private_offer_block(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));d['offers']=[{'private':'quote'}]
  with self.assertRaises(ValueError):check(d)
 def test_geography_requires_independent_tver_and_known_provider_locations(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));g=json.loads(Path('docs/geography.json').read_text(encoding='utf-8'));self.assertEqual(next(c for c in g['cities'] if c['city_id']=='tver')['country_id'],'RU');self.assertTrue(check_geography(g,d));bad=copy.deepcopy(g);bad['locations'][0]['provider_id']='unknown';
  with self.assertRaises(ValueError):check_geography(bad,d)
 def test_geography_rejects_country_city_mismatch(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));g=json.loads(Path('docs/geography.json').read_text(encoding='utf-8'));bad=copy.deepcopy(g);bad['locations'][0]['country_id']='RU'
  with self.assertRaises(ValueError):check_geography(bad,d)
 def test_catalog_marks_old_rates_without_rewriting_dates(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));p=d['providers'][0];observed=p['observed'];d['as_of']='2026-12-12'
  self.assertTrue(refresh_catalog(d,dt.date(2026,12,15)));self.assertEqual(p['status'],'stale');self.assertEqual(p['observed'],observed);self.assertEqual(d['as_of'],'2026-12-15')
 def test_catalog_refresh_is_idempotent_and_never_unstales(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));p=d['providers'][0];p['status']='stale';d['as_of']='2026-12-12'
  self.assertFalse(refresh_catalog(d,dt.date(2026,12,12)));self.assertEqual(p['status'],'stale')
 def test_catalog_refuses_backwards_date(self):
  d=json.loads(Path('docs/rates.json').read_text(encoding='utf-8'));d['as_of']='2026-12-12'
  with self.assertRaises(ValueError):refresh_catalog(d,dt.date(2026,12,11))
