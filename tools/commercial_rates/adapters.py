"""Read public rate tables conservatively; no login, CAPTCHA, or challenge bypass."""
from __future__ import annotations

import datetime as dt
import html as html_lib
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    'tacka': ('https://www.menjacnicatacka.co.rs/', 'RS', 'novi-sad', 'RSD'),
    'europlus': ('https://menjacnicanovisad.rs/', 'RS', 'novi-sad', 'RSD'),
    'isidora': ('https://menjacniceisidora.rs/', 'RS', 'novi-sad', 'RSD'),
    'markovic': ('https://menjacnicamarkovic.rs/sr/kursna-lista/', 'RS', 'novi-sad', 'RSD'),
    'kursdanas': ('https://kursdanas.rs/menjacnice/novi-sad', 'RS', 'novi-sad', 'RSD'),
    'avangard': ('https://www.avangard.ru/rus/private/currency/', 'RU', None, 'RUB'),
}
SOURCE_RULES = {
    # Isidora's live rate sheet exposes the unit (Apoen) and Serbian buy/sell
    # headers; the adjacent Ažurirano label belongs only to this table.
    'isidora': {'required_headers': ('oznaka', 'apoen', 'kupovni', 'prodajni'), 'date_context_chars': 180},
    'markovic': {'required_headers': ('oznaka', 'kupovni', 'prodajni'), 'date_context_chars': 180},
}
SOURCE_KINDS = {sid: ('aggregator' if sid == 'kursdanas' else 'direct_provider') for sid in SOURCES}
CURRENCY = {
    'EUR': 'EUR', 'ЕВРО': 'EUR', 'USD': 'USD', 'RUB': 'RUB', 'RSD': 'RSD',
    'CHF': 'CHF', 'GBP': 'GBP', 'AUD': 'AUD', 'CAD': 'CAD', 'BAM': 'BAM',
    'HUF': 'HUF', 'SEK': 'SEK', 'NOK': 'NOK', 'DKK': 'DKK',
}
DATE_RE = re.compile(r'(?<!\d)(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{4})\.?(?:\s+(\d{1,2}):(\d{2}))?|(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)')


class RateTables(HTMLParser):
    """Keep table boundaries, headers, captions and date attributes together."""
    def __init__(self, source=''):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.line_offsets = [0]
        self.line_offsets.extend(m.end() for m in re.finditer('\n', source))
        self.tables = []
        self.table = None
        self.row = None
        self.cell = None
        self.caption = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'table' and self.table is None:
            line, col = self.getpos()
            self.table = {'attrs': attrs, 'rows': [], 'caption': [], 'context': [], 'start': self.line_offsets[line - 1] + col}
        elif self.table is not None and tag == 'tr':
            self.row = []
        elif self.table is not None and self.row is not None and tag in ('th', 'td'):
            self.cell = {'tag': tag, 'attrs': attrs, 'text': []}
        elif self.table is not None and tag == 'caption':
            self.caption = True

    def handle_data(self, data):
        if self.cell is not None:
            self.cell['text'].append(data)
        elif self.table is not None and self.caption:
            self.table['caption'].append(data)
        elif self.table is not None:
            self.table['context'].append(data)

    def handle_endtag(self, tag):
        if self.table is None:
            return
        if tag in ('th', 'td') and self.cell is not None:
            self.cell['text'] = ' '.join(' '.join(self.cell['text']).split())
            self.row.append(self.cell)
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            if self.row:
                self.table['rows'].append(self.row)
            self.row = None
        elif tag == 'caption':
            self.caption = False
        elif tag == 'table':
            line, col = self.getpos()
            self.table['end'] = self.line_offsets[line - 1] + col + len('</table>')
            self.tables.append(self.table)
            self.table = None
            self.row = self.cell = None


def number(raw):
    s = re.sub(r'[^\d,.-]', '', str(raw)).strip()
    if not s or not re.search(r'\d', s):
        return None
    if ',' in s and '.' in s:
        decimal = ',' if s.rfind(',') > s.rfind('.') else '.'
        grouping = '.' if decimal == ',' else ','
        s = s.replace(grouping, '').replace(decimal, '.')
    elif ',' in s:
        s = s.replace('.', '').replace(',', '.')
    elif '.' in s and len(s.split('.')[-1]) == 3 and len(s.split('.')[0]) <= 2:
        s = s.replace('.', '')
    try:
        value = float(s)
        return value if value > 0 else None
    except ValueError:
        return None


def date_in(scope):
    """Extract only a date physically attached to this table/caption/context."""
    for match in DATE_RE.finditer(scope):
        try:
            if match[6]:
                day = dt.date(int(match[6]), int(match[7]), int(match[8]))
                stamp = day.isoformat()
            else:
                day = dt.date(int(match[3]), int(match[2]), int(match[1]))
                stamp = day.isoformat()
                if match[4]:
                    hour, minute = int(match[4]), int(match[5])
                    if hour > 23 or minute > 59:
                        continue
                    stamp += f'T{hour:02d}:{minute:02d}:00'
            return stamp
        except ValueError:
            continue
    return None


def dated_table_context(text):
    """Accept absolute dates in explicitly labelled table context only."""
    if not re.search(r'(?i)update|azur|ažur|kurs|rate\s*date', text):
        return None
    return date_in(text)


def cell_currency(text):
    upper = text.strip().upper()
    for key, code in CURRENCY.items():
        if re.fullmatch(rf'[^A-ZА-ЯЁ]*{re.escape(key)}[^A-ZА-ЯЁ]*', upper):
            return code
    return None


def header_indices(table, source_id):
    for row in table['rows'][:5]:
        labels = [c['text'].casefold() for c in row]
        required = SOURCE_RULES.get(source_id, {}).get('required_headers', ())
        if required and not all(any(x in label for label in labels) for x in required):
            continue
        buy = next((i for i, x in enumerate(labels) if re.search(r'куп|otkup|kupovn|buy|purchase|otkup', x)), None)
        sell = next((i for i, x in enumerate(labels) if re.search(r'прод|prodajn|sell|selling', x)), None)
        currency = next((i for i, x in enumerate(labels) if re.search(r'oznaka|šifra|sifra|valut|currency|code', x)), None)
        denom = next((i for i, x in enumerate(labels) if re.search(r'apoen|nominal|unit|колич|номинал', x)), None)
        if buy is not None and sell is not None:
            return currency, denom, buy, sell
    return None


def table_records(table, source_id, fetched_at):
    attrs = table['attrs']
    date_scope = ' '.join([
        str(attrs.get(k, '')) for k in ('data-date', 'data-updated', 'aria-label', 'title')
    ] + table['caption'] + [c['text'] for row in table['rows'] for c in row])
    rate_date = dated_table_context(date_scope)
    if not rate_date:
        nearby = ' '.join(table.get('nearby_context', '').split())
        rate_date = dated_table_context(nearby)
        if not rate_date and len(nearby) <= 32 and DATE_RE.fullmatch(nearby):
            rate_date = date_in(nearby)
    indices = header_indices(table, source_id)
    records = []
    if not indices:
        return records
    currency_i, denom_i, buy_i, sell_i = indices
    for row in table['rows']:
        codes = [(i, cell_currency(c['text'])) for i, c in enumerate(row)]
        codes = [(i, code) for i, code in codes if code]
        if not codes:
            continue
        if currency_i is not None and currency_i < len(row):
            currency = cell_currency(row[currency_i]['text'])
        else:
            currency = codes[0][1]
        if not currency or max(buy_i, sell_i) >= len(row):
            continue
        buy, sell = number(row[buy_i]['text']), number(row[sell_i]['text'])
        denom = number(row[denom_i]['text']) if denom_i is not None and denom_i < len(row) else 1
        if not buy or not sell or not denom or buy > sell:
            continue
        unit = re.sub(r'[^A-ZА-ЯЁ]', '', row[buy_i]['text'].upper())
        sell_unit = re.sub(r'[^A-ZА-ЯЁ]', '', row[sell_i]['text'].upper())
        if unit and sell_unit and unit != sell_unit:
            continue
        records.append({
            'pair_id': f'{currency}/{SOURCES[source_id][3]}', 'currency': currency,
            'quote_currency': SOURCES[source_id][3], 'buy': buy, 'sell': sell,
            'denomination': denom, 'operation_type': 'cash_exchange',
            'direction': 'provider_buys/provider_sells', 'rate_date': rate_date,
            'fetched_at': fetched_at, 'source_url': SOURCES[source_id][0],
            'city_id': SOURCES[source_id][2], 'extraction_method': 'html-table-header-map.v2',
            'status': 'dated' if rate_date else 'undated',
            'eligible_for_engine': bool(rate_date and source_id in ('tacka', 'isidora', 'markovic') and currency in ('RUB', 'EUR', 'USD') and SOURCES[source_id][3] in ('RUB', 'RSD', 'EUR', 'USD')),
            'warning': None if rate_date and currency in ('RUB', 'EUR', 'USD') else ('Currency is outside the calculator currency set' if rate_date else 'No date attached to this rate table; observation is research only'),
            'evidence_class': 'B',
        })
    return records


def parse(html, source_id, fetched_at):
    parser = RateTables(html)
    parser.feed(html)
    records = []
    previous_end = 0
    for table in parser.tables:
        # Permit an immediately adjacent update heading tied to this table only.
        start = table.get('start', 0)
        width = SOURCE_RULES.get(source_id, {}).get('date_context_chars', 180)
        # Bind an immediately preceding labelled date to this table, but never
        # cross another table or an intervening block (news/footer content).
        prefix = html[previous_end:start]
        blocks = list(re.finditer(r'(?is)<(p|div|h[1-6]|time|span|header|section)\b[^>]*>(.*?)</\1\s*>', prefix))
        adjacent = ''
        for block in reversed(blocks):
            gap = prefix[block.end():]
            plain_gap = re.sub(r'<[^>]+>', '', gap)
            if len(plain_gap.strip()) > 12 or re.search(r'(?is)<(p|div|h[1-6]|time|header|section)\b', gap):
                break
            candidate = re.sub(r'<[^>]+>', ' ', block.group(2))
            if dated_table_context(candidate):
                adjacent = candidate
            else:
                # Some rate pages place only a timestamp immediately above the
                # table. Accept a date-only block; never accept a prose/news block.
                compact = ' '.join(candidate.split())
                if len(compact) <= 32 and DATE_RE.fullmatch(compact):
                    adjacent = compact
            break
        table['nearby_context'] = adjacent or html[max(previous_end, start - width):start]
        records.extend(table_records(table, source_id, fetched_at))
        previous_end = table.get('end', start)
    # Some public sites publish rate cards instead of HTML <table> elements. Tačka
    # keeps date and currency cards in one bounded rate panel; never scan the whole page.
    if source_id == 'tacka' and not any(r.get('currency') and r.get('buy') and r.get('sell') for r in records):
        rate_html = html_lib.unescape(html)
        panel = re.search(r'Kurs\s*ažuriran(.*?)(?:Kursevi\s+su\s+informativnog|$)', rate_html, re.I | re.S)
        if panel:
            text = html_lib.unescape(re.sub(r'<[^>]+>', ' ', panel.group(0)))
            stamp = date_in(text)
            for m in re.finditer(r'\b(EUR|USD|RUB|CHF|GBP|AUD|CAD|BAM|HUF)\b.{0,160}?kupovni\s+kurs\s*([\d., ]+).{0,120}?prodajni\s+kurs\s*([\d., ]+)', text, re.I | re.S):
                buy, sell = number(m[2]), number(m[3])
                if buy and sell and buy <= sell:
                    cur = m[1].upper()
                    eligible = bool(stamp and cur in ('RUB', 'EUR', 'USD'))
                    records.append({'pair_id': f'{cur}/RSD', 'currency': cur, 'quote_currency': 'RSD', 'buy': buy, 'sell': sell, 'denomination': 1, 'operation_type': 'cash_exchange', 'direction': 'provider_buys/provider_sells', 'rate_date': stamp, 'fetched_at': fetched_at, 'source_url': SOURCES[source_id][0], 'city_id': 'novi-sad', 'extraction_method': 'dated-rate-panel.v2', 'status': 'dated' if stamp else 'undated', 'eligible_for_engine': eligible, 'evidence_class': 'B', 'warning': None if eligible else ('Currency is outside the calculator currency set' if stamp else 'No date attached to the rate panel')})
    if source_id == 'kursdanas':
        flat = ' '.join(c['text'] for t in parser.tables for row in t['rows'] for c in row)
        for m in re.finditer(r'(?:(\d{1,3}(?:[.,]\d{3})*|\d+)\s*)?\b(EUR|USD|RUB)\b\s+(\d+[.,]\d+)\s*RSD', flat, re.I):
            amount = number(m[1]) if m[1] else 1
            gross = number(m[3])
            value = gross / amount if gross and amount else None
            if value:
                records.append({'pair_id': f'{m[2].upper()}/RSD', 'currency': m[2].upper(), 'quote_currency': 'RSD', 'value': value, 'denomination': 1, 'operation_type': 'aggregated_reference', 'direction': 'RSD per unit', 'rate_date': None, 'fetched_at': fetched_at, 'source_url': SOURCES[source_id][0], 'city_id': 'novi-sad', 'extraction_method': 'aggregator-row.v2', 'status': 'research_only', 'evidence_class': 'C', 'eligible_for_engine': False, 'warning': 'One-sided third-party aggregator; not a direct executable quote'})
    dated = [r['rate_date'] for r in records if r.get('rate_date')]
    pairs = {}
    for rec in records:
        pairs[rec['pair_id']] = {'rate_date': rec.get('rate_date'), 'fetched_at': fetched_at, 'status': rec['status'], 'eligible_for_engine': rec['eligible_for_engine'], 'denomination': rec['denomination']}
    source_date = max(dated) if dated else None
    return {
        'source_id': source_id, 'source_url': SOURCES[source_id][0], 'source_kind': SOURCE_KINDS[source_id], 'fetched_at': fetched_at,
        'rate_date': source_date, 'country_id': SOURCES[source_id][1], 'city_id': SOURCES[source_id][2],
        'base_currency': SOURCES[source_id][3], 'extraction_method': 'html-table-header-map.v2',
        'records': records, 'pairs': pairs,
        'status': 'ok' if records and any(r['eligible_for_engine'] for r in records) else ('research_only' if records else 'parse_error'),
        'warning': None if records and any(r['eligible_for_engine'] for r in records) else 'No dated, supported direct quote found',
    }


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'MACO-FX-rate-monitor/1.1 (public HTML only)', 'Accept': 'text/html'})
    with urllib.request.urlopen(req, timeout=20) as response:
        content_type = response.headers.get('Content-Type', '').lower()
        if 'text/html' not in content_type:
            raise ValueError(f'Unexpected content type: {content_type[:100]}')
        return response.read().decode(response.headers.get_content_charset() or 'utf-8', 'replace')


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    json.loads(temp.read_text(encoding='utf-8'))
    temp.replace(path)


def refresh(today=None, fetcher=fetch, root=ROOT):
    now = (today or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0).isoformat().replace('+00:00', 'Z')
    db_path, log_path = root / 'docs/commercial_quotes.json', root / 'docs/commercial_update_log.json'
    try:
        db = json.loads(db_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        db = {'schema': 'maco-fx.commercial-quotes.v1', 'sources': {}, 'history': []}
    db.setdefault('sources', {})
    history = list(db.get('history', []))[-500:]
    try:
        reference_data = json.loads((root / 'docs/rates.json').read_text(encoding='utf-8'))
        official = reference_data.get('market', {})
    except (OSError, ValueError):
        official = {}
    log = {'schema': 'maco-fx.commercial-log.v1', 'updated_at': now, 'sources': []}
    today_date = dt.date.fromisoformat(now[:10])
    for sid, (url, country, city, base) in SOURCES.items():
        previous = db['sources'].get(sid, {})
        try:
            parsed = parse(fetcher(url), sid, now)
            parse_limited = parsed['status'] == 'parse_error'
            active = []
            # Existing FX-09 snapshots predate explicit pair_id. Derive that key
            # from their saved currency/base fields so a refresh can migrate them
            # without dropping a last-good pair.
            previous_records = []
            for old_record in previous.get('records', []):
                if not old_record.get('currency'):
                    continue
                normalized = dict(old_record)
                normalized.setdefault('quote_currency', base)
                normalized.setdefault('pair_id', f"{normalized['currency']}/{normalized['quote_currency']}")
                previous_records.append(normalized)
            prev_by_pair = {r['pair_id']: r for r in previous_records}
            pair_events = []
            for record in parsed['records']:
                rec = dict(record)
                rec['official_reference'] = official.get(rec.get('currency'))
                day_text = rec.get('rate_date')
                pair_state = rec['status']
                if rec['eligible_for_engine']:
                    day = dt.date.fromisoformat(day_text[:10])
                    if day > today_date:
                        raise ValueError(f"{rec['pair_id']}: source date is in the future")
                    limits = {'EUR': (50, 300), 'USD': (50, 300), 'RUB': (.1, 10), 'CHF': (50, 300), 'GBP': (50, 400), 'AUD': (20, 150), 'CAD': (20, 150), 'BAM': (10, 100), 'HUF': (.01, 2), 'SEK': (1, 20), 'NOK': (1, 20), 'DKK': (5, 30)}
                    if rec['currency'] not in limits or not limits[rec['currency']][0] <= rec['buy'] <= rec['sell'] <= limits[rec['currency']][1]:
                        raise ValueError(f"{rec['pair_id']}: anomalous value/spread")
                    if (today_date - day).days > 3:
                        rec['eligible_for_engine'] = False
                        rec['status'] = pair_state = 'stale'
                        rec['warning'] = 'Rate table date older than 3 days'
                    old = prev_by_pair.get(rec['pair_id'])
                    if old and old.get('rate_date') and day_text < old['rate_date']:
                        active.append(old)
                        pair_state = 'older_data_preserved'
                        rec['eligible_for_engine'] = False
                        rec['warning'] = 'Older quote date; last valid pair snapshot retained'
                    elif rec['eligible_for_engine']:
                        active.append(rec)
                    elif old and old.get('eligible_for_engine'):
                        active.append(old)
                    else:
                        # Retain the observed stale pair and its actual source date.
                        active.append(rec)
                else:
                    old = prev_by_pair.get(rec['pair_id'])
                    if old:
                        active.append(old)
                    else:
                        active.append(rec)
                pair_events.append({'source_id': sid, 'pair_id': rec['pair_id'], 'currency': rec['currency'], 'quote_currency': rec.get('quote_currency'), 'rate_date': rec.get('rate_date'), 'fetched_at': now, 'status': pair_state, 'denomination': rec['denomination'], 'buy': rec.get('buy'), 'sell': rec.get('sell'), 'official_reference': rec.get('official_reference'), 'warning': rec.get('warning')})
            if parse_limited:
                # The request succeeded, but the page no longer matches a known
                # quote layout. Preserve the last snapshot and report research
                # only; a parser mismatch is not a transport failure or quote.
                parsed['status'] = 'research_only'
                parsed['warning'] = f"No supported quote parsed; previous valid pairs retained. {parsed.get('warning') or ''}".strip()
            if previous.get('records'):
                new_pairs = {r.get('pair_id') for r in parsed['records']}
                # A temporary parser omission must not erase an older currency pair.
                active.extend(r for r in previous_records if r['pair_id'] not in new_pairs)
            parsed['records'] = active
            parsed['pairs'] = {r['pair_id']: {'rate_date': r.get('rate_date'), 'fetched_at': r.get('fetched_at', now), 'status': r.get('status', 'research_only'), 'eligible_for_engine': r.get('eligible_for_engine', False), 'denomination': r.get('denomination')} for r in active}
            parsed['status'] = 'research_only' if parse_limited else ('ok' if any(r.get('eligible_for_engine') for r in active) else 'research_only')
            if parsed['status'] != 'ok' and not parse_limited:
                parsed['warning'] = 'No dated, current pair is eligible for ranking; prior valid pairs retained where available'
            db['sources'][sid] = parsed
            history.extend(pair_events)
            log['sources'].append({'source_id': sid, 'status': parsed['status'], 'fetched_at': now, 'pairs': pair_events, 'warning': parsed.get('warning')})
        except Exception as error:
            # Preserve the complete last valid source object; record this attempt separately.
            history.append({'source_id': sid, 'fetched_at': now, 'rate_date': previous.get('rate_date'), 'status': 'error', 'warning': str(error)[:300]})
            log['sources'].append({'source_id': sid, 'status': 'error', 'fetched_at': now, 'last_valid_fetched_at': previous.get('fetched_at'), 'pairs': [], 'error': str(error)[:300]})
    db['history'] = history[-500:]
    db['updated_at'] = now
    atomic(db_path, db)
    atomic(log_path, log)
    return db, log


if __name__ == '__main__':
    _, result = refresh()
    print(json.dumps(result, ensure_ascii=False, indent=2))
