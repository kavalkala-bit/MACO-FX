"""Refresh NBS public exchange-office directory as candidates, never as rates."""
import datetime as dt,json,re,urllib.request
from html.parser import HTMLParser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];URL='https://webappcenter.nbs.rs/WebApp/CurrencyExchange/ExchangeOffice';OUT=ROOT/'docs/discovery.json'
class Rows(HTMLParser):
 def __init__(self):super().__init__();self.inrow=False;self.incell=False;self.cell=[];self.row=[];self.rows=[]
 def handle_starttag(self,t,a):
  if t=='tr':self.inrow=True;self.row=[]
  elif self.inrow and t in ('td','th'):self.incell=True;self.cell=[]
 def handle_data(self,x):
  if self.incell:self.cell.append(x)
 def handle_endtag(self,t):
  if t in ('td','th') and self.incell:self.row.append(' '.join(''.join(self.cell).split()));self.incell=False
  elif t=='tr' and self.inrow:
   if self.row:self.rows.append(self.row)
   self.inrow=False
def main():
 old=json.loads(OUT.read_text(encoding='utf8')) if OUT.exists() else {'schema':'maco-fx.discovery.v1','candidates':[]};now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')
 req=urllib.request.Request(URL,headers={'User-Agent':'MACO-FX-directory-monitor/1.0','Accept':'text/html'})
 try:
  with urllib.request.urlopen(req,timeout=20) as r:html=r.read().decode(r.headers.get_content_charset() or 'utf8','replace')
  p=Rows();p.feed(html);c=[x for x in old.get('candidates',[]) if x.get('origin')=='official_manual_review']
  for row in p.rows:
   text=' | '.join(row)
   if 'Novi Sad' not in text and 'Нови Сад' not in text:continue
   if 'aktivno' not in text.lower() and 'активно' not in text.lower():continue
   if 'neaktivno' in text.lower() or 'неактивно' in text.lower():continue
   if len(row)<2:continue
   c.append({'id':'nbs-'+re.sub(r'[^a-z0-9]+','-',row[0].lower()).strip('-')[:60],'name':row[0][:160],'city':'novi-sad','address':' | '.join(row[1:4])[:300],'status':'registry_candidate','rate_available':False,'source':URL,'checked_at':now,'origin':'nbs_directory','evidence':'NBS public registry listing only; verify current active status and cash/currency service directly.'})
  if not c:raise ValueError('No Novi Sad table rows parsed; preserving last candidate snapshot')
  out={'schema':'maco-fx.discovery.v1','updated_at':now,'source':URL,'status':'ok','candidates':c,'warning':'Registry presence does not confirm currency availability or a current quote.'}
 except Exception as e:
  out={**old,'last_attempt_at':now,'last_error':str(e)[:300],'status':'stale_candidates' if old.get('candidates') else 'error'}
 tmp=OUT.with_suffix('.tmp');tmp.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8');json.loads(tmp.read_text(encoding='utf8'));tmp.replace(OUT);print(out['status'],len(out.get('candidates',[])))
if __name__=='__main__':main()
