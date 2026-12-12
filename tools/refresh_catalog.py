"""Mark dated commercial quotes stale without changing their observation dates."""
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'docs/rates.json'

def update(data, today, max_age_days=2):
    if today < dt.date.fromisoformat(data['as_of']):
        raise ValueError('Refusing to move snapshot date backwards')
    changed = False
    for provider in data['providers']:
        quote_meta = provider.get('quote_meta')
        if quote_meta:
            fresh = 0
            for meta in quote_meta.values():
                observed = dt.date.fromisoformat(meta.get('observed', provider['observed']))
                stale = (today - observed).days > max_age_days
                status = 'stale' if stale else 'reference'
                if meta.get('status') != status:
                    meta['status'] = status
                    changed = True
                fresh += not stale
            provider['status'] = 'reference' if fresh else 'stale'
        elif provider['status'] == 'reference':
            observed = dt.date.fromisoformat(provider['observed'])
            if (today - observed).days > max_age_days:
                provider['status'] = 'stale'
                changed = True
    if changed:
        data['as_of'] = today.isoformat()
        data['snapshot_id'] = f"fx-{today.isoformat()}-catalog-stale"
    return changed

def main():
    today = dt.date.today()
    data = json.loads(DB.read_text(encoding='utf-8'))
    if update(data, today):
        temp = DB.with_suffix('.tmp')
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temp.replace(DB)
    print('Catalog freshness checked; observed dates and commercial values unchanged.')

if __name__ == '__main__':
    main()
