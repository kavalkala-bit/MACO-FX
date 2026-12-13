"""Merge only fresh, explicit, location-matched pair quotes into calculator data."""
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP = {'tacka': 'tacka', 'isidora': 'isidora', 'markovic': 'markovic'}
LIMITS = {'EUR': (50, 300), 'USD': (50, 300), 'RUB': (.1, 10)}


def apply(rates, commercial, today):
    changed = False
    for source_id, provider_id in MAP.items():
        source = commercial.get('sources', {}).get(source_id)
        if not source or source.get('city_id') != 'novi-sad' or source.get('base_currency') != 'RSD':
            continue
        provider = next((p for p in rates['providers'] if p.get('id') == provider_id and p.get('country_id', p.get('place')) == 'RS' and p.get('city_id') == 'novi-sad'), None)
        if not provider:
            continue
        provider.setdefault('quote_meta', {})
        for quote in source.get('records', []):
            currency = quote.get('currency')
            if (not quote.get('eligible_for_engine') or quote.get('quote_currency') != 'RSD'
                    or quote.get('operation_type') != 'cash_exchange' or currency not in LIMITS
                    or quote.get('denomination', 0) <= 0):
                continue
            day = dt.date.fromisoformat(quote['rate_date'][:10])
            if day > today or (today - day).days > 2:
                continue
            buy, sell = quote['buy'] / quote['denomination'], quote['sell'] / quote['denomination']
            low, high = LIMITS[currency]
            if not low <= buy <= sell <= high:
                continue
            old_meta = provider['quote_meta'].get(currency, {})
            old_date = old_meta.get('rate_date')
            if old_date and day < dt.date.fromisoformat(old_date[:10]):
                continue
            value = [buy, sell, 0]
            if (provider.get('q', {}).get(currency) == value and old_date == day.isoformat()
                    and old_meta.get('status') == 'reference' and provider.get('status') == 'reference'):
                continue
            provider.setdefault('q', {})[currency] = value
            provider['quote_meta'][currency] = {
                'pair_id': quote['pair_id'], 'rate_date': day.isoformat(), 'observed': day.isoformat(),
                'sourceDate': day.isoformat(), 'fetched_at': quote['fetched_at'],
                'denomination': quote['denomination'], 'status': 'reference',
            }
            dates = [x.get('observed') for x in provider['quote_meta'].values() if x.get('observed')]
            if dates:
                provider['observed'] = max(dates)
            provider['sourceDate'] = 'Курсы по валютам — см. даты пар'
            provider['status'] = 'reference'
            provider['evidence'] = f"Официальная таблица; отдельные даты и номиналы сохранены для каждой пары. Последняя проверка {quote['fetched_at']}. Условия конкретной точки подтвердить перед обменом."
            changed = True
    if changed:
        rates['as_of'] = max(rates['as_of'], today.isoformat())
        rates['snapshot_id'] = f"fx-{rates['as_of']}-commercial"
    return changed


def main():
    rates_path = ROOT / 'docs/rates.json'
    commercial = json.loads((ROOT / 'docs/commercial_quotes.json').read_text(encoding='utf-8'))
    rates = json.loads(rates_path.read_text(encoding='utf-8'))
    if apply(rates, commercial, dt.date.today()):
        tmp = rates_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(rates, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        json.loads(tmp.read_text(encoding='utf-8'))
        tmp.replace(rates_path)
        print('Applied validated current currency-pair quotes')
    else:
        print('No eligible newer direct pair quote; rates unchanged')


if __name__ == '__main__':
    main()
