"""One-way family fare watcher. No purchases or passenger identities."""
import argparse, json, os, sqlite3, time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from collections import Counter

ROOT = Path(__file__).resolve().parent
UTC = timezone.utc

def routes(c):
    day, end = map(date.fromisoformat, [c['start'], c['end']])
    if not 0 <= (end-day).days <= 60 or c['adults'] < 1:
        raise ValueError('Use a 1–61 day window and at least one adult')
    while day <= end:
        for a in c['origins']:
            for b in c['destinations']:
                yield a,b,day
        day += timedelta(days=1)

def link(r,c):
    a,b,d = r
    q = urlencode(dict(adultsv2=c['adults'], childrenv2=','.join(map(str,c['child_ages'])),
                       currency='CAD', cabinclass='economy', rtn=0))
    return f'https://www.skyscanner.ca/transport/flights/{a.lower()}/{b.lower()}/{d:%y%m%d}/?{q}'

def request_json(url,body,headers):
    req = Request(url, data=json.dumps(body).encode(),
                  headers={'Content-Type':'application/json', **headers})
    with urlopen(req, timeout=50) as response:
        return json.load(response)

def search(r,c,token):
    a,b,d = r
    body = dict(slices=[dict(origin=a,destination=b,departure_date=d.isoformat())],
                passengers=[{'type':'adult'} for _ in range(c['adults'])]+
                           [{'age':n} for n in c['child_ages']],cabin_class='economy')
    return request_json('https://api.duffel.com/air/offer_requests?return_offers=true',
        {'data':body},{'Authorization':'Bearer '+token,'Duffel-Version':'v2',
                       'Accept':'application/json'})['data']['offers']

def instant(seg,dep):
    dt=datetime.fromisoformat(seg['departing_at' if dep else 'arriving_at'])
    if dt.tzinfo is None:
        dt=dt.replace(tzinfo=ZoneInfo(seg['origin' if dep else 'destination']['time_zone']))
    return dt.astimezone(UTC)

def evaluate(o,c,r):
    if o['total_currency']!='CAD': return 'non-CAD'
    if datetime.fromisoformat(o['expires_at'].replace('Z','+00:00'))<=datetime.now(UTC):
        return 'expired'
    if len(o['slices'])!=1: return 'multiple slices'
    legs=o['slices'][0]['segments']
    if (legs[0]['origin']['iata_code'],legs[-1]['destination']['iata_code'],
        date.fromisoformat(legs[0]['departing_at'][:10]))!=r: return 'wrong route'
    count=c['adults']+len(c['child_ages'])
    pax={p['id'] for p in o['passengers']}
    if len(pax)!=count: return 'passenger mismatch'
    mins=(instant(legs[-1],False)-instant(legs[0],True)).total_seconds()/60
    if not 0<mins<=c['max_trip_minutes']: return 'duration'
    waits=[]
    for x,y in zip(legs,legs[1:]):
        if x['destination']['iata_code']!=y['origin']['iata_code']:return 'airport change'
        wait=(instant(y,True)-instant(x,False)).total_seconds()/60
        if not 0<wait<=c['max_layover_minutes']:return 'layover'
        waits.append(int(wait))
    for seg in legs:
        if seg.get('stops'):return 'technical stop needs review'
        bags={p['passenger_id'] for p in seg.get('passengers',[]) if any(
            bag['type']=='checked' and bag['quantity']>=1 for bag in p.get('baggages',[]))}
        if c['require_checked_bag_each'] and not pax<=bags:return 'checked bag missing or unknown'
    price=Decimal(o['total_amount'])
    if not price.is_finite() or price<=0:return 'invalid price'
    path=' - '.join([r[0]]+[s['destination']['iata_code'] for s in legs])
    flights=' / '.join(s['marketing_carrier']['iata_code']+s['marketing_carrier_flight_number'] for s in legs)
    return price,f"{r[2]} {path} | {flights} | {int(mins)//60}h {int(mins)%60}m | waits (min): {waits}"

def demo(r,c):
    a,b,d=r
    people=[{'id':str(i)} for i in range(c['adults']+len(c['child_ages']))]
    def segment(x,y,h,k):
        def stamp(hour):return (datetime.combine(d,datetime.min.time(),UTC)+timedelta(hours=hour)).isoformat()
        return dict(origin={'iata_code':x},destination={'iata_code':y},departing_at=stamp(h),
            arriving_at=stamp(k),marketing_carrier={'iata_code':'XX'},marketing_carrier_flight_number=str(h),
            passengers=[dict(passenger_id=p['id'],baggages=[dict(type='checked',quantity=1)]) for p in people])
    def offer(wait,price):
        return dict(total_currency='CAD',total_amount=str(price),passengers=people,
            expires_at='2099-01-01T00:00:00Z',slices=[dict(segments=[
            segment(a,'HUB',1,7),segment('HUB',b,7+wait,22+wait)])])
    return [offer(2,1800+sum(map(ord,a+b))%200+d.day),offer(8,999)]

def send(msg):
    answer=request_json('https://api.telegram.org/bot'+os.environ['TELEGRAM_BOT_TOKEN']+'/sendMessage',
         dict(chat_id=os.environ['TELEGRAM_CHAT_ID'],text=msg),{})
    if not answer['ok']: raise RuntimeError('Alert failed')

def scan(c,mode,notify=False):
    token=os.getenv('DUFFEL_ACCESS_TOKEN','')
    if mode in ('test','live') and not token.startswith('duffel_'+mode+'_'):
        raise SystemExit('Set DUFFEL_ACCESS_TOKEN to a matching '+mode+' token locally.')
    if notify and (mode!='live' or not all(os.getenv(x) for x in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID'))):
        raise SystemExit('Alerts require live mode and both Telegram settings.')
    db=sqlite3.connect(ROOT/(mode+'.sqlite'))
    db.execute('CREATE TABLE IF NOT EXISTS history(at TEXT,route TEXT,price INTEGER,description TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS sent(route TEXT PRIMARY KEY,price INTEGER)')
    rows=[]; reasons=Counter(); failures=0
    now=datetime.now(UTC).isoformat()
    for r in routes(c):
        key=str(r[2])+' '+r[0]+'-'+r[1]
        valid=[]; status='No qualifying offer'
        if mode=='links':status='Open manual search'
        elif mode!='demo' and r[2]<datetime.now(UTC).date()-timedelta(days=1):
            status='Past departure'
        else:
            try:
                offers=demo(r,c) if mode=='demo' else search(r,c,token)
                for o in offers:
                    try: result=evaluate(o,c,r)
                    except (KeyError,ValueError,TypeError,IndexError,ArithmeticError):
                        reasons['incomplete offer']+=1
                        continue
                    if isinstance(result,str):reasons[result]+=1
                    else:valid.append(result)
            except Exception as err:
                failures+=1
                status='Search failed: '+type(err).__name__+' '+str(getattr(err,'code',''))
                print(key,status)
                if getattr(err,'code',None) in (401,403,429):raise SystemExit('Stopped on authentication or quota error.')
            if mode!='demo':time.sleep(1)
        price=None
        if valid:
            price,description=min(valid)
            cents=int(price*100)
            status=f'CAD {price:.2f} | '+description
            db.execute('INSERT INTO history VALUES(?,?,?,?)',(now,key,cents,description))
            db.commit()
            if notify and price<=Decimal(str(c['target_total_cad'])):
                prev=db.execute('SELECT price FROM sent WHERE route=?',(key,)).fetchone()
                if not prev or cents<prev[0]:
                    try:send('Duffel family quote: '+status+'\nCompare on Skyscanner: '+link(r,c))
                    except Exception:
                        failures+=1
                        print('Notification failed; check Telegram settings.')
                    else:
                        db.execute('INSERT OR REPLACE INTO sent VALUES(?,?)',(key,cents))
                        db.commit()
        rows.append((price if price else Decimal('Infinity'),key,status,link(r,c)))
    db.close()
    label={'demo':'DEMO • invented prices','test':'TEST • simulated inventory',
           'links':'Manual searches • no quotes','live':'Duffel • family totals in CAD'}[mode]
    page=f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
    <title>Flight Hunter</title><style>body{{font:16px system-ui;margin:5% auto;max-width:1050px;padding:12px;color:#17334a}}
    td,th{{padding:12px;text-align:left;border-bottom:1px solid #ccd;}}a{{color:#006b63}}table{{width:100%}}</style>
    <h1>Flight Hunter</h1><h2>{label}</h2><p>{now} · {len(rows)} searches · {failures} errors</p>
    <p>Best eligible result per route and day. Skyscanner links start separate searches. Verify baggage, transfers and current prices before booking.</p>
    <table><tr><th>Departure</th><th>Result</th><th>Compare</th></tr>"""
    for _,key,status,url in sorted(rows):
        page+=f'<tr><td>{escape(key)}</td><td>{escape(status)}</td><td><a href="{escape(url)}">Skyscanner</a></td></tr>'
    out=ROOT/(mode+'.html')
    out.write_text(page+'</table><p>Excluded offers: '+escape(str(dict(reasons)))+'</p>',encoding='utf8')
    print(label, out, len(rows),'rows;',failures,'errors')
    for _,key,status,url in sorted(rows)[:3]:print(key,status)
    return failures

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['links','demo','test','live'],nargs='?',default='links')
    p.add_argument('--notify',action='store_true')
    args=p.parse_args()
    if not (ROOT/'trip.json').exists() and args.mode in ('test','live'):
        raise SystemExit('Save a trip.json in this directory first.')
    raise SystemExit(int(bool(scan(json.loads((ROOT/('trip.json' if (ROOT/'trip.json').exists() else 'trip.example.json')).read_text()),args.mode,args.notify))))
