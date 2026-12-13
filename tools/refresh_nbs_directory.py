"""Refresh public NBS Novi Sad listings as deduplicated, unpriced candidates."""
import datetime as dt
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://webappcenter.nbs.rs/WebApp/CurrencyExchange/ExchangeOffice'
OUT = ROOT / 'docs/discovery.json'


class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inrow = self.incell = False
        self.cell, self.row, self.rows = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.inrow, self.row = True, []
        elif self.inrow and tag in ('td', 'th'):
            self.incell, self.cell = True, []

    def handle_data(self, data):
        if self.incell:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.incell:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.incell = False
        elif tag == 'tr' and self.inrow:
            if self.row:
                self.rows.append(self.row)
            self.inrow = False


def parse_rows(html):
    parser = Rows()
    parser.feed(html)
    candidates = []
    for row in parser.rows:
        joined = ' | '.join(row)
        if not any(x in joined.casefold() for x in ('novi sad', 'novi-sad', 'нови сад')):
            continue
        low = joined.casefold()
        if not any(x in low for x in ('aktivno', 'активно')) or any(x in low for x in ('neaktivno', 'неактивно')):
            continue
        if len(row) < 2:
            continue
        raw_id = re.sub(r'[^a-z0-9]+', '-', row[0].lower()).strip('-')[:60] or 'office'
        candidates.append({
            'id': f'nbs-{raw_id}', 'name': row[0][:160], 'city': 'novi-sad',
            'address': ' | '.join(row[1:4])[:300], 'status': 'registry_candidate',
            'rate_available': False, 'evidence_class': 'C', 'source': URL,
            'checked_at': None, 'origin': 'nbs_directory',
            'evidence': 'NBS public registry listing only; confirm the current branch and cash/currency service directly.'
        })
    return candidates


def merge(old, found, checked_at):
    """Deduplicate by stable candidate ID and preserve a bounded change log."""
    candidates = {item['id']: dict(item) for item in old.get('candidates', []) if item.get('id')}
    history = list(old.get('change_history', []))
    changed = []
    for item in found:
        candidate = dict(item, checked_at=checked_at)
        previous = candidates.get(candidate['id'])
        if previous is None:
            candidates[candidate['id']] = candidate
            changed.append({'at': checked_at, 'candidate_id': candidate['id'], 'change': 'discovered', 'address': candidate['address']})
        else:
            comparable = ('name', 'address', 'status', 'rate_available')
            diffs = {key: {'from': previous.get(key), 'to': candidate.get(key)} for key in comparable if previous.get(key) != candidate.get(key)}
            candidate['checked_at'] = checked_at
            candidates[candidate['id']] = {**previous, **candidate}
            if diffs:
                changed.append({'at': checked_at, 'candidate_id': candidate['id'], 'change': 'details_changed', 'fields': diffs})
    history.extend(changed)
    return {
        'schema': 'maco-fx.discovery.v1', 'updated_at': checked_at,
        'source': URL, 'status': 'ok',
        'candidates': sorted(candidates.values(), key=lambda x: x['id']),
        'change_history': history[-500:],
        'warning': 'Registry presence does not confirm currency availability or a current quote.'
    }


def refresh(old, fetcher=None, now=None):
    checked = now or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')
    fetcher = fetcher or _fetch
    try:
        html = fetcher(URL)
        found = parse_rows(html)
        if not found:
            raise ValueError('No active Novi Sad registry rows parsed; keeping last candidate snapshot')
        return merge(old, found, checked)
    except Exception as error:
        return {**old, 'last_attempt_at': checked, 'last_error': str(error)[:300],
                'status': 'stale_candidates' if old.get('candidates') else 'error'}


def _fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'MACO-FX-directory-monitor/1.0', 'Accept': 'text/html'})
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read().decode(response.headers.get_content_charset() or 'utf8', 'replace')


def main():
    old = json.loads(OUT.read_text(encoding='utf8')) if OUT.exists() else {'schema': 'maco-fx.discovery.v1', 'candidates': []}
    output = refresh(old)
    temp = OUT.with_suffix('.tmp')
    temp.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    json.loads(temp.read_text(encoding='utf8'))
    temp.replace(OUT)
    print(output['status'], len(output.get('candidates', [])))


if __name__ == '__main__':
    main()
