import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from tools.commercial_rates.adapters import parse, refresh
from tools.commercial_rates.publish_quotes import apply


class CommercialAdapterTests(unittest.TestCase):
    def fixture(self, name):
        return Path('tests/fixtures/commercial/' + name + '.html').read_text(encoding='utf8')

    def test_tacka_real_card_markup_uses_its_own_update_date(self):
        result = parse(self.fixture('tacka'), 'tacka', '2026-12-12T10:00:00Z')
        rub = next(x for x in result['records'] if x['currency'] == 'RUB')
        self.assertEqual(rub['rate_date'], '2026-12-12')
        self.assertEqual((rub['buy'], rub['sell'], rub['denomination']), (1.12, 1.47, 1))
        self.assertTrue(rub['eligible_for_engine'])

    def test_tacka_rate_panel_is_parsed_when_page_has_unrelated_html_tables(self):
        html = '<table><tr><td>Navigation</td></tr></table>' + self.fixture('tacka')
        result = parse(html, 'tacka', '2026-12-12T10:00:00Z')
        rub = next(x for x in result['records'] if x['currency']=='RUB')
        self.assertEqual(rub['rate_date'], '2026-12-12')
        self.assertEqual((rub['buy'],rub['sell']),(1.12,1.47))
        self.assertTrue(rub['eligible_for_engine'])

    def test_tacka_captured_public_html_parses_entity_encoded_date_and_rates(self):
        html = Path('tests/fixtures/commercial/tacka-live.html').read_text(encoding='utf8')
        result = parse(html, 'tacka', '2026-12-12T20:37:00Z')
        rub = next(x for x in result['records'] if x['currency']=='RUB')
        self.assertEqual(rub['rate_date'], '2026-12-12')
        self.assertEqual((rub['buy'],rub['sell']),(1.12,1.47))
        self.assertTrue(rub['eligible_for_engine'])

    def test_isidora_headers_nominal_and_adjacent_date_are_mapped_correctly(self):
        result = parse(self.fixture('isidora'), 'isidora', '2026-12-12T10:00:00Z')
        rub = next(x for x in result['records'] if x['currency'] == 'RUB')
        huf = next(x for x in result['records'] if x['currency'] == 'HUF')
        self.assertEqual((rub['buy'], rub['sell'], rub['denomination']), (1.11, 1.4, 1))
        self.assertEqual(rub['rate_date'], '2026-12-12')
        self.assertTrue(rub['eligible_for_engine'])
        self.assertEqual((huf['buy'], huf['sell'], huf['denomination']), (30.95, 34.14, 100))
        self.assertFalse(huf['eligible_for_engine'])

    def test_dates_are_scoped_per_table_and_unrelated_dates_do_not_leak(self):
        html = '''<p>Updated 01.01.2000 unrelated archive</p>''' + ('<div>noise</div>' * 100) + '''
        <p>Ažurirano: 11.12.2026</p><table><tr><th>Oznaka</th><th>Apoen</th><th>Kupovni</th><th>Prodajni</th></tr><tr><td>EUR</td><td>1</td><td>117</td><td>118</td></tr></table>
        <p>Ažurirano: 12.12.2026</p><table><tr><th>Oznaka</th><th>Apoen</th><th>Kupovni</th><th>Prodajni</th></tr><tr><td>RUB</td><td>1</td><td>1.12</td><td>1.47</td></tr></table>'''
        result = parse(html, 'isidora', '2026-12-12T10:00:00Z')
        pairs = {x['currency']: x['rate_date'] for x in result['records']}
        self.assertEqual(pairs, {'EUR': '2026-12-11', 'RUB': '2026-12-12'})

    def test_missing_and_relative_dates_remain_unverified(self):
        for label in ('', '<p>Ažurirano: yesterday</p>', '<p>Ažurirano: danas</p>'):
            html = label + '<table><tr><th>Oznaka</th><th>Apoen</th><th>Kupovni</th><th>Prodajni</th></tr><tr><td>RUB</td><td>1</td><td>1.10</td><td>1.40</td></tr></table>'
            result = parse(html, 'isidora', '2026-12-12T10:00:00Z')
            rub = next(x for x in result['records'] if x['currency'] == 'RUB')
            self.assertIsNone(rub['rate_date'])
            self.assertFalse(rub['eligible_for_engine'])

    def test_date_only_block_is_bound_but_news_prose_date_is_not(self):
        table = '<table><tr><th>Oznaka</th><th>Kupovni</th><th>Prodajni</th></tr><tr><td>EUR</td><td>117</td><td>118</td></tr></table>'
        html = '<p>Vesti: objavljeno 10.12.2026. saopštenje</p>' + table + '<p>11.09.2026. 13:38</p>' + table
        result = parse(html, 'markovic', '2026-12-12T10:00:00Z')
        self.assertEqual([x['rate_date'] for x in result['records']], [None, '2026-09-11T13:38:00'])

    def test_old_absolute_date_is_stale_and_not_promoted(self):
        html = '<p>Ažurirano: 01.12.2026</p><table><tr><th>Oznaka</th><th>Apoen</th><th>Kupovni</th><th>Prodajni</th></tr><tr><td>RUB</td><td>1</td><td>1.10</td><td>1.40</td></tr></table>'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            db, log = refresh(dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc), lambda _: html, root)
            quote = next(x for x in db['sources']['isidora']['records'] if x['currency'] == 'RUB')
            self.assertEqual(quote['status'], 'stale')
            self.assertFalse(quote['eligible_for_engine'])
            self.assertEqual(log['sources'][2]['pairs'][0]['status'], 'stale')

    def test_undated_and_aggregated_sources_never_become_engine_quotes(self):
        for name in ('europlus', 'kursdanas', 'avangard'):
            result = parse(self.fixture(name), name, '2026-12-12T10:00:00Z')
            self.assertTrue(all(not x['eligible_for_engine'] for x in result['records']), name)
        aggregator = parse(self.fixture('kursdanas'), 'kursdanas', '2026-12-12T10:00:00Z')
        self.assertAlmostEqual(aggregator['records'][0]['value'], 117.2)

    def test_markovic_table_date_is_bound_to_table_not_page_global(self):
        result = parse(self.fixture('markovic'), 'markovic', '2026-12-12T10:00:00Z')
        eur = next(x for x in result['records'] if x['currency'] == 'EUR')
        self.assertEqual(eur['rate_date'], '2026-09-11T13:38:00')
        self.assertEqual((eur['buy'], eur['sell']), (117, 117.8))

    def test_refresh_keeps_last_valid_snapshot_on_fetch_error(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            fixture = self.fixture('tacka')
            first, _ = refresh(dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc), lambda _: fixture, root)
            saved = first['sources']['tacka']
            later, log = refresh(dt.datetime(2026, 12, 13, tzinfo=dt.timezone.utc), lambda _: (_ for _ in ()).throw(RuntimeError('offline')), root)
            self.assertEqual(later['sources']['tacka'], saved)
            self.assertEqual(log['sources'][0]['status'], 'error')

    def test_successful_fetch_with_unknown_layout_preserves_snapshot_as_research_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            first, _ = refresh(dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc), lambda _: self.fixture('tacka'), root)
            saved = first['sources']['europlus']
            later, log = refresh(dt.datetime(2026, 12, 13, tzinfo=dt.timezone.utc), lambda _: '<html><body>new layout</body></html>', root)
            self.assertEqual(later['sources']['europlus']['records'], saved['records'])
            self.assertEqual(later['sources']['europlus']['status'], 'research_only')
            self.assertIn('No supported quote parsed', log['sources'][1]['warning'])

    def test_one_source_failure_does_not_stop_other_adapters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            def fetcher(url):
                if 'isidora' in url:
                    raise OSError('temporarily unavailable')
                return self.fixture('tacka') if 'tacka' in url else ''
            db, log = refresh(dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc), fetcher, root)
            self.assertEqual(log['sources'][0]['status'], 'ok')
            self.assertEqual(log['sources'][2]['status'], 'error')
            self.assertEqual(log['sources'][0]['pairs'][0]['rate_date'], '2026-12-12')

    def test_refresh_migrates_legacy_pair_records_without_pair_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'docs').mkdir()
            first, _ = refresh(dt.datetime(2026, 12, 12, tzinfo=dt.timezone.utc), lambda _: self.fixture('tacka'), root)
            for rec in first['sources']['tacka']['records']:
                rec.pop('pair_id', None)
                rec.pop('quote_currency', None)
            (root / 'docs/commercial_quotes.json').write_text(json.dumps(first), encoding='utf8')
            migrated, log = refresh(dt.datetime(2026, 12, 13, tzinfo=dt.timezone.utc), lambda _: self.fixture('tacka'), root)
            self.assertEqual(log['sources'][0]['status'], 'ok')
            self.assertTrue(all(x.get('pair_id') for x in migrated['sources']['tacka']['records']))

    def test_quotes_keep_pair_dates_and_apply_nominal_per_pair(self):
        rates = json.loads(Path('docs/rates.json').read_text(encoding='utf8'))
        source = parse(self.fixture('isidora'), 'isidora', '2026-12-12T10:00:00Z')
        commercial = {'sources': {'isidora': source}}
        self.assertTrue(apply(rates, commercial, dt.date(2026, 12, 12)))
        provider = next(x for x in rates['providers'] if x['id'] == 'isidora')
        self.assertEqual(provider['q']['RUB'][:2], [1.11, 1.4])
        self.assertEqual(provider['quote_meta']['RUB']['rate_date'], '2026-12-12')
        self.assertEqual(provider['quote_meta']['RUB']['denomination'], 1)
        self.assertNotIn('HUF', provider['q'])
        self.assertFalse(apply(rates, commercial, dt.date(2026, 12, 12)))

    def test_transfer_candidates_are_evidenced_but_never_priced_or_ranked(self):
        discovery = json.loads(Path('docs/discovery.json').read_text(encoding='utf8'))
        candidates = {x['id']: x for x in discovery['candidates']}
        for key in ('mts-russia-serbia-cash', 'kwikpay-russia-serbia-cash', 'unistream-russia-serbia', 'tbank-card-serbia', 'sber-card-serbia'):
            self.assertEqual(candidates[key]['status'], 'verified_service_quote_required')
            self.assertFalse(candidates[key]['rate_available'])
            self.assertTrue(candidates[key]['source'].startswith('https://'))
            self.assertIn('RUB', candidates[key]['currencies_in'])
            self.assertIn('EUR', candidates[key]['currencies_out'])

    def test_new_novi_sad_cash_candidates_are_unpriced_research_only(self):
        discovery = json.loads(Path('docs/discovery.json').read_text(encoding='utf8'))
        candidates = {x['id']: x for x in discovery['candidates']}
        for key in ('talir-novi-sad-cash-exchange', 'eldorado-novi-sad-cash-exchange'):
            candidate = candidates[key]
            self.assertFalse(candidate['rate_available'])
            self.assertEqual(candidate['evidence_class'], 'C')
            self.assertEqual(candidate['city'], 'novi-sad')
            self.assertTrue(candidate['source'].startswith('https://'))
            self.assertTrue(candidate['evidence'])
        self.assertIn('15/05/2026', candidates['talir-novi-sad-cash-exchange']['evidence'])


if __name__ == '__main__':
    unittest.main()
