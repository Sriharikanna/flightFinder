"""Skyscanner via SerpApi, restricted to verified free-plan quota."""
import json
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError


class StopScan(Exception):
    """A safe-to-display error. Never include a request URL or API response."""


def get(path, **args):
    try:
        with urlopen('https://serpapi.com/' + path + '?' + urlencode(args), timeout=65) as r:
            data = json.load(r)
    except HTTPError as e:
        raise StopScan(f'SerpApi HTTP {e.code}. Check your free plan, key and quota.') from None
    except Exception:
        raise StopScan('Could not read SerpApi response. Check your connection.') from None
    if not isinstance(data, dict) or data.get('error'):
        raise StopScan('API returned an error. Check your SerpApi dashboard.') 
    return data


def allowance(account):
    name = str(account.get('plan_name','')).lower().split()
    free = 'free' in name or str(account.get('plan_id','')).lower() == 'free'
    if not free or account.get('plan_monthly_price') != 0 or account.get('extra_credits') != 0:
        raise StopScan('Only a verified Free plan with zero extra credits is supported.')
    left = account.get('plan_searches_left')
    used = account.get('this_hour_searches')
    limit = account.get('account_rate_limit_per_hour',50)
    if not all(type(x) is int and x>=0 for x in (left,used,limit)):
        raise StopScan('Free allowance could not be verified.')
    return min(left, max(0, min(50,limit)-used))


class FreeSearch:
    def __init__(self, key, db, trips):
        if not key.strip():
            raise StopScan('A free SerpApi key is required for automatic scans.')
        self.key = key.strip()
        self.db = db
        db.execute('CREATE TABLE IF NOT EXISTS airports(code TEXT PRIMARY KEY, place TEXT)')
        self.places = dict(db.execute('SELECT code,place FROM airports'))
        codes = {code for a,b,_ in trips for code in (a,b)}
        needed = len(trips) + len(codes - self.places.keys())
        self.remaining = self.check()
        if needed > self.remaining:
            raise StopScan(f'Pass needs up to {needed} searches; only {self.remaining} available now. Reduce dates or wait for reset.')
        print(f'Free quota available now: {self.remaining}. Pass uses at most {needed}.')
        for code in sorted(codes - self.places.keys()):
            result = self.query('skyscanner_autocomplete', q=code, type='flights')
            match = next((str(x['id']) for x in result.get('suggestions',[])
                          if x.get('type')=='airport' and x.get('code')==code
                          and str(x.get('id','')).isdigit()), None)
            if not match:
                raise StopScan('Could not resolve airport '+code)
            self.places[code] = match
            db.execute('INSERT OR REPLACE INTO airports VALUES(?,?)',(code,match))
            db.commit()

    def check(self):
        return allowance(get('account.json', api_key=self.key))

    def query(self, engine, **kw):
        if self.remaining <= 0 or self.check() <= 0:
            raise StopScan('Free quota exhausted. No paid fallback.')
        self.remaining -= 1
        return get('search.json', api_key=self.key, engine=engine, gl='ca', hl='en-CA', **kw)

    def search(self, route, config):
        a,b,d = route
        params = dict(departure_id=self.places[a], arrival_id=self.places[b],
                      outbound_date=d.isoformat(), adults=config['adults'],
                      currency='CAD', travel_class=1, sort_by='cheapest')
        if config['child_ages']:
            params['children_ages'] = ','.join(map(str,config['child_ages']))
        data = self.query('skyscanner_flights', **params)
        if data.get('search_parameters',{}).get('currency') != 'CAD':
            raise StopScan('CAD could not be verified.')
        if not isinstance(data.get('itineraries'),list):
            raise StopScan('No itinerary list returned. Check the search in the dashboard.')
        return data['itineraries']


def evaluate(o,c,r):
    if o.get('self_transfer') or o.get('protected_self_transfer'):
        return 'self transfer'
    if len(o['legs']) != 1:
        return 'wrong journey'
    leg = o['legs'][0]
    flights = leg['flights']
    if (leg['departure_airport']['id'], leg['arrival_airport']['id'],
        datetime.fromisoformat(leg['departure_airport']['time']).date()) != r:
        return 'wrong route'
    total = leg['duration']
    if not 0 < total <= c['max_trip_minutes']:
        return 'duration'
    stops = leg.get('layovers') or []
    if not flights or len(stops)!=len(flights)-1 or leg['stops']!=len(stops):
        return 'incomplete connections'
    waits = []
    for x,y,w in zip(flights,flights[1:],stops):
        if w.get('airport_change') or x['arrival_airport']['id']!=y['departure_airport']['id']:
            return 'airport change'
        if not 0 < w['duration'] <= c['max_layover_minutes']:
            return 'layover'
        waits.append(w['duration'])
    eligible = []
    for opt in o.get('booking_options') or []:
        if opt.get('tickets') or not opt.get('price'):
            continue
        p = Decimal(str(opt['price']))
        if p.is_finite() and p>0:
            eligible.append((p, str(opt.get('agent','Unknown seller'))))
    if not eligible:
        return 'no priced single seller'
    price, seller = min(eligible)
    path = ' - '.join([r[0]]+[f['arrival_airport']['id'] for f in flights])
    ids = ' / '.join(f.get('flight_number') or f['airline'] for f in flights)
    desc = (f"{path} | {leg['departure_airport']['time']} | {ids} | {total//60}h {total%60}m"
            f" | waits (min): {waits} | {seller} | bags unverified")
    return price,desc
