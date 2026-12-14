import os,re,json,time,datetime, pathlib, requests
from playwright.sync_api import sync_playwright
from urllib.parse import urlencode
P=pathlib.Path('state.json'); S=json.loads(P.read_text()) if P.exists() else {'products':{},'offset':0,'config':{'budget':350,'btu':12000,'discount':15},'paused':False}
TOKEN=os.environ['TELEGRAM_TOKEN']; CHAT=str(os.environ['TELEGRAM_CHAT_ID']); BASE='https://api.telegram.org/bot'+TOKEN+'/'
def api(method,**kw):
 r=requests.post(BASE+method,json=kw,timeout=30); r.raise_for_status(); return r.json()['result']
def send(msg,url=None,photo=None):
 k={'chat_id':CHAT};
 if url:k['reply_markup']={'inline_keyboard':[[{'text':'Apri su Amazon','url':url}]]}
 if photo:
  try:return api('sendPhoto',**k,photo=photo,caption=msg[:1024])
  except requests.RequestException:pass
 return api('sendMessage',**k,text=msg[:4096])
def save(): P.write_text(json.dumps(S,ensure_ascii=False,indent=2))
def commands():
 for u in api('getUpdates',offset=S['offset'],timeout=0):
  S['offset']=u['update_id']+1;m=u.get('message',{});
  if str(m.get('chat',{}).get('id'))!=CHAT:continue
  parts=m.get('text','').split();
  if not parts:continue
  cmd=parts[0].split('@')[0]; keys={'/budget':'budget','/btu':'btu','/sconto':'discount'}
  if cmd in keys:
   try:
    n=int(parts[1]); assert n>0 and (cmd!='/sconto' or n<=100); S['config'][keys[cmd]]=n;send('Filtro aggiornato: '+str(S['config']))
   except (ValueError,IndexError,AssertionError):send('Uso: '+cmd+' numero positivo')
  elif cmd in ('/pausa','/riprendi'): S['paused']=cmd=='/pausa';send('Pausa' if S['paused'] else 'Monitoraggio attivo')
  elif cmd=='/offerte':
   rows=sorted(S['products'].items(),key=lambda x:x[1]['history'][-1][1]); send('\n\n'.join(f"{v['title']} — {v['history'][-1][1]:.2f} €\nhttps://www.amazon.it/dp/{a}" for a,v in rows[:8]) or 'Nessun dato ancora')
  else:send('/budget 350 | /btu 12000 | /sconto 15 | /offerte | /pausa | /riprendi\nI comandi vengono elaborati al prossimo controllo.')
 save()
def price(t):
 m=re.search(r'\d[\d.]*,\d{2}',t);return float(m.group().replace('.','').replace(',','.')) if m else None
def energy(t):
 out={}
 for label,terms in [('Raffreddamento','raffreddamento|cooling'),('Riscaldamento','riscaldamento|heating')]:
  m=re.search(r'(?:classe energetica|energy class|efficienza energetica)\s*(?:in|di|per)?\s*(?:'+terms+r')\s*[:=–-]?\s*(A\+{0,3}|[B-G])\b(?!\+)',t,re.I)
  out[label]=m.group(1).upper() if m else 'Non disponibile'
 for label in ('SEER','SCOP'):
  m=re.search(r'\b'+label+r'\s*[:=]?\s*(\d+(?:[.,]\d+)?)',t,re.I);out[label]=m.group(1) if m else 'Non disponibile'
 return out
def scan():
 c=S['config']; now=datetime.datetime.now(datetime.timezone.utc).isoformat(); candidates=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True); page=browser.new_page(locale='it-IT');
  def visit(url):
   r=page.goto(url,wait_until='domcontentloaded',timeout=45000); page.wait_for_timeout(1500)
   if not r or r.status>=400 or page.locator('input#captchacharacters').count() or 'robot check' in page.title().lower():raise RuntimeError('Accesso non disponibile o CAPTCHA: scansione interrotta')
  visit('https://www.amazon.it/s?'+urlencode({'k':f"condizionatore monosplit {c['btu']} BTU inverter pompa di calore"}))
  for item in page.locator('[data-component-type="s-search-result"][data-asin]').all():
   a=item.get_attribute('data-asin'); h=item.locator('h2'); q=item.locator('.a-price:not(.a-text-price) .a-offscreen').first
   if not a or not h.count() or not q.count():continue
   title=h.first.inner_text(); val=price(q.text_content() or '')
   if val is None or val>c['budget'] or not re.search(r'(?<!\d)'+str(c['btu'])+r'(?!\d)',title.replace('.','')) or re.search(r'portatile|telecomando|ricambio|staffa|solo unità|dual split|trial split',title,re.I):continue
   old=item.locator('.a-text-price .a-offscreen').first; ref=price(old.text_content() or '') if old.count() else None
   im=item.locator('img.s-image').first; photo=im.get_attribute('src') if im.count() else None
   candidates.append((a,title,val,ref,photo))
  for a,title,val,ref,photo in candidates[:20]:
   v=S['products'].setdefault(a,{'title':title,'history':[]}); hist=v['history']; cutoff=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=30)).isoformat(); hist[:]=[x for x in hist if x[0]>=cutoff]; previous=max([x[1] for x in hist],default=0); baseline=max(previous,ref or 0); discount=100*(1-val/baseline) if baseline>val else 0; hist.append([now,val]); v['title']=title
   if discount<c['discount'] or v.get('notified')==val:continue
   url='https://www.amazon.it/dp/'+a; visit(url); t=page.locator('body').inner_text(); e=energy(t)
   msg=f"🔥 {title}\nPrezzo: {val:.2f} € (-{discount:.0f}%)\nRiferimento: {baseline:.2f} € ({'prezzo barrato Amazon' if ref and ref>=previous else 'massimo osservato'})\n"+'\n'.join(k+': '+x for k,x in e.items())+f"\nMinimo osservato: {min(x[1] for x in hist):.2f} €\nVerifica prezzo e spedizione sul sito."
   send(msg,url,photo);v['notified']=val;save();time.sleep(3)
  browser.close()
if __name__=='__main__':
 try:
  commands()
  if not S['paused']:scan()
 finally:save()
