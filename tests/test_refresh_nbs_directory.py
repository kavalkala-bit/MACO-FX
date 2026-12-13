import unittest

from tools.refresh_nbs_directory import URL, merge, parse_rows, refresh


class NbsDirectoryTests(unittest.TestCase):
    def test_parse_marks_registry_rows_as_unpriced_research(self):
        html = '<table><tr><td>Menjačnica A</td><td>Novi Sad, Ulica 1</td><td>Aktivno</td></tr></table>'
        found = parse_rows(html)
        self.assertEqual(len(found), 1)
        self.assertFalse(found[0]['rate_available'])
        self.assertEqual(found[0]['evidence_class'], 'C')

    def test_repeat_refresh_deduplicates_and_keeps_history(self):
        html = '<table><tr><td>Menjačnica A</td><td>Novi Sad, Ulica 1</td><td>Aktivno</td></tr></table>'
        old = {'schema': 'maco-fx.discovery.v1', 'candidates': [], 'change_history': []}
        first = merge(old, parse_rows(html), '2026-12-13T10:00:00Z')
        second = merge(first, parse_rows(html), '2026-12-14T10:00:00Z')
        self.assertEqual(len(second['candidates']), 1)
        self.assertEqual(len(second['change_history']), 1)
        self.assertEqual(second['candidates'][0]['checked_at'], '2026-12-14T10:00:00Z')

    def test_changed_address_is_recorded_not_duplicated(self):
        old = {'candidates': parse_rows('<tr><td>Menjačnica A</td><td>Novi Sad, Ulica 1</td><td>Aktivno</td></tr>'), 'change_history': []}
        changed = parse_rows('<tr><td>Menjačnica A</td><td>Novi Sad, Ulica 2</td><td>Aktivno</td></tr>')
        out = merge(old, changed, '2026-12-14T10:00:00Z')
        self.assertEqual(len(out['candidates']), 1)
        self.assertIn('Ulica 2', out['candidates'][0]['address'])
        self.assertEqual(out['change_history'][-1]['change'], 'details_changed')

    def test_failed_fetch_preserves_last_snapshot(self):
        old = {'schema': 'maco-fx.discovery.v1', 'candidates': [{'id': 'kept'}]}
        out = refresh(old, lambda _: (_ for _ in ()).throw(OSError('offline')), '2026-12-14T10:00:00Z')
        self.assertEqual(out['candidates'], old['candidates'])
        self.assertEqual(out['status'], 'stale_candidates')
        self.assertEqual(URL, 'https://webappcenter.nbs.rs/WebApp/CurrencyExchange/ExchangeOffice')


if __name__ == '__main__':
    unittest.main()
