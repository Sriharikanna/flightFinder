import free
import re
"""One-way family fare watcher. No purchases or passenger identities."""
import argparse, json, os, sqlite3, time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

from collections import Counter

ROOT = Path(__file__).resolve().parent
UTC = timezone.utc

def routes(c):
    for field in ('origins','destinations'):
        codes=c[field]
        if not 1<=len(codes)<=6 or any(not re.fullmatch('[A-Z]{3}',x) for x in codes):
            raise ValueError('Use 1 to 6 three-letter airport codes')
    ages=c['child_ages']
    if any(type(x)!=int or not 0<=x<=17 for x in ages) or c['adults']+len(ages)>8 or sum(x<2 for x in ages)>c['adults']:
        raise ValueError('Invalid passenger mix')
    day, end = map(date.fromisoformat, [c['start'], c['end']])
    if not 0 <= (end-day).days <= 60 or c['adults'] < 1:
        raise ValueError('Use a 1–61 day window and at least one adult')
    while day <= end:
        for a in c['origins']:
            for b in c['destinations']:
                if a!=b: yield a,b,day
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

def demo(r,c):
    a,b,d=r
    def offer(wait,price):
        def airport(code):
            return {'id':code,'time':str(d)+' 07:00'}
        leg=dict(departure_airport=airport(a),arrival_airport=airport(b),duration=1200+wait,
                 stops=1,layovers=[dict(duration=wait,id='HUB')],flights=[
                     dict(departure_airport=airport(a),arrival_airport=airport('HUB'),flight_number='XX1'),
                     dict(departure_airport=airport('HUB'),arrival_airport=airport(b),flight_number='XX2')])
        return dict(legs=[leg],booking_options=[dict(price=price,agent='Example')])
    return [offer(120,1800+sum(map(ord,a+b))%200+d.day),offer(480,999)]

def send(msg):
    answer=request_json('https://api.telegram.org/bot'+os.environ['TELEGRAM_BOT_TOKEN']+'/sendMessage',
         dict(chat_id=os.environ['TELEGRAM_CHAT_ID'],text=msg),{})
    if not answer['ok']: raise RuntimeError('Alert failed')

def scan(c,mode,notify=False):
    if mode not in ('links','demo','live'):
        raise ValueError('Invalid mode')
    if notify and (mode!='live' or not all(os.getenv(x) for x in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID'))):
        raise SystemExit('Alerts require live mode and both Telegram settings.')
    db=sqlite3.connect(ROOT/(mode+'.sqlite'))
    db.execute('CREATE TABLE IF NOT EXISTS history(at TEXT,route TEXT,price INTEGER,description TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS sent(route TEXT PRIMARY KEY,price INTEGER)')
    rows=[]; reasons=Counter(); failures=0
    now=datetime.now(UTC).isoformat()
    trips=list(routes(c))
    local_today=date.today()
    if mode=='live':
        trips=[r for r in trips if r[2]>=local_today]
        if not trips: raise free.StopScan('No upcoming departures.')
        client=free.FreeSearch(os.getenv('SERPAPI_KEY',''),db,trips)
    for r in trips:
        key=str(r[2])+' '+r[0]+'-'+r[1]
        valid=[]; status='No qualifying offer'
        if mode=='links':status='Open manual search'
        else:
            try:
                offers=demo(r,c) if mode=='demo' else client.search(r,c)
                for o in offers:
                    try: result=free.evaluate(o,c,r)
                    except (KeyError,ValueError,TypeError,IndexError,ArithmeticError,AttributeError):
                        reasons['incomplete offer']+=1
                        continue
                    if isinstance(result,str):reasons[result]+=1
                    else:valid.append(result)
            except free.StopScan as err:
                print('Scan stopped:',err)
                rows.append((Decimal('Infinity'),key,'Scan stopped. Remaining routes not checked.',link(r,c)))
                failures+=1
                break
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
            if notify and not c.get('require_checked_bag_each',True) and price<=Decimal(str(c['target_total_cad'])):
                alert_key=json.dumps([key,c['adults'],c['child_ages']])
                prev=db.execute('SELECT price FROM sent WHERE route=?',(alert_key,)).fetchone()
                if not prev or cents<prev[0]:
                    try:send('Skyscanner via SerpApi, family estimate: '+status+'\nCompare on Skyscanner: '+link(r,c))
                    except Exception:
                        failures+=1
                        print('Notification failed; check Telegram settings.')
                    else:
                        db.execute('INSERT OR REPLACE INTO sent VALUES(?,?)',(alert_key,cents))
                        db.commit()
        rows.append((price if price else Decimal('Infinity'),key,status,link(r,c)))
    db.close()
    label={'demo':'DEMO • invented prices',
           'links':'Manual searches • no quotes','live':'Skyscanner via SerpApi • family totals in CAD'}[mode]
    if c.get('require_checked_bag_each', True) and mode=='live':
        label+=' • Review only: bag requirement prevents alerts'
    page=f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
    <title>Flight Hunter</title><style>body{{font:16px system-ui;margin:5% auto;max-width:1050px;padding:12px;color:#17334a}}
    td,th{{padding:12px;text-align:left;border-bottom:1px solid #ccd;}}a{{color:#006b63}}table{{width:100%}}</style>
    <h1>Flight Hunter</h1><h2>{label}</h2><p>{now} · {len(rows)} searches · {failures} errors</p>
    <p>Lowest candidate per route and date. Baggage unverified. Skyscanner links start separate searches. Verify baggage, transfers and current prices before booking.</p>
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
    p.add_argument('mode',choices=['links','demo','live',],nargs='?',default='links')
    p.add_argument('--notify',action='store_true')
    args=p.parse_args()
    if not (ROOT/'trip.json').exists() and args.mode in ('live',):
        raise SystemExit('Save a trip.json in this directory first.')
    try: raise SystemExit(int(bool(scan(json.loads((ROOT/('trip.json' if (ROOT/'trip.json').exists() else 'trip.example.json')).read_text()),args.mode,args.notify))))

    except free.StopScan as err: raise SystemExit(str(err))
