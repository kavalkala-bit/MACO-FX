import unittest, datetime as dt, json, copy
from pathlib import Path
from tools.refresh_cbr import parse,update
from tools.validate import check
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
