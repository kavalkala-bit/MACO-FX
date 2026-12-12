"""Update official reference rates only. No commercial quotes are re-dated."""
import datetime as dt, json, sys, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]; DB=ROOT/'docs/rates.json'
URL='https://www.cbr.ru/scripts/XML_daily.asp'
def parse(raw):
    if len(raw)>1_000_000: raise ValueError('Oversize XML')
    root=ET.fromstring(raw)
    day=dt.datetime.strptime(root.attrib['Date'],'%d.%m.%Y').date()
    rub={'RUB':Decimal(1)}
    for v in root.findall('Valute'):
        code=v.findtext('CharCode')
        if code in {'RSD','EUR','USD'}:
            rub[code]=Decimal(v.findtext('Value').replace(',','.'))/Decimal(v.findtext('Nominal'))
    if set(rub)!={'RUB','EUR','USD','RSD'} or any(not x.is_finite() or x<=0 for x in rub.values()):raise ValueError('Incomplete/invalid CBR rates')
    market={k:float(x/rub['RSD']) for k,x in rub.items()}
    if not (0.05<market['RUB']<20 and 40<market['EUR']<500 and 40<market['USD']<500):raise ValueError('Unexpected magnitudes')
    return day,market

def update(data,raw,today):
    day,market=parse(raw)
    if day>today or (today-day).days>7:raise ValueError('CBR date outside permitted window')
    if data.get('market_date','')>day.isoformat():raise ValueError('Refusing older reference')
    if data.get('market_date')==day.isoformat() and all(abs(data['market'][k]-v)<1e-10 for k,v in market.items()):return False
    if any(abs(market[k]/data['market'][k]-1)>0.20 for k in market):raise ValueError('Large change: manual review required')
    data.update(market=market,market_date=day.isoformat(),market_url=URL,market_note='Официальный кросс-курс ЦБ РФ, не котировка сделки.',as_of=today.isoformat(),snapshot_id=f'fx-{today.isoformat()}-cbr-{day.isoformat()}-{dt.datetime.now(dt.timezone.utc):%H%M%S}')
    return True

def main():
    today=dt.datetime.now(ZoneInfo('Europe/Belgrade')).date()
    url=URL+'?date_req='+today.strftime('%d/%m/%Y')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'MACO-FX/0.3 reference reader'}),timeout=25) as r:raw=r.read(1_000_001)
    data=json.loads(DB.read_text(encoding='utf8'))
    if update(data,raw,today):
        tmp=DB.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8');tmp.replace(DB)
    print('Reference:',data['market_date'],'Commercial rates unchanged.')
if __name__=='__main__':main()
