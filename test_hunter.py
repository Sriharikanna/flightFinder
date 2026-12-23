import unittest, tempfile, json
from pathlib import Path
from unittest.mock import patch
import hunter as h

class Tests(unittest.TestCase):
    def setUp(self):
        self.c=json.loads((h.ROOT/'trip.example.json').read_text())
        self.r=next(h.routes(self.c))
        self.o,self.long=h.demo(self.r,self.c)
    def test_matrix(self):
        self.assertEqual(len({h.link(r,self.c) for r in h.routes(self.c)}),28)
        self.assertIn('childrenv2=8',h.link(self.r,self.c))
    def test_good(self):
        self.assertEqual(h.evaluate(self.o,self.c,self.r)[0],h.Decimal(self.o['total_amount']))
    def test_long(self):
        self.assertEqual(h.evaluate(self.long,self.c,self.r),'layover')
    def test_child_bag(self):
        self.o['slices'][0]['segments'][1]['passengers'][1]['baggages']=[]
        self.assertIn('bag',h.evaluate(self.o,self.c,self.r))
    def test_currency(self):
        self.o['total_currency']='USD'
        self.assertEqual(h.evaluate(self.o,self.c,self.r),'non-CAD')
    def test_timezone(self):
        seg=dict(departing_at='2026-12-28T05:30:00',origin=dict(time_zone='Asia/Kolkata'))
        self.assertEqual(h.instant(seg,True).hour,0)
    def test_duration(self):
        self.c['max_trip_minutes']=1200
        self.assertEqual(h.evaluate(self.o,self.c,self.r),'duration')
    def test_change(self):
        self.o['slices'][0]['segments'][1]['origin']['iata_code']='ALT'
        self.assertEqual(h.evaluate(self.o,self.c,self.r),'airport change')
    def test_alerts(self):
        self.c.update(start='2090-01-01',end='2090-01-01',origins=['MAA'],destinations=['DTW'])
        good=h.demo(next(h.routes(self.c)),self.c)[0]
        good['total_amount']='1999'
        with tempfile.TemporaryDirectory() as tmp, patch.object(h,'ROOT',Path(tmp)), patch.dict(h.os.environ,DUFFEL_ACCESS_TOKEN='duffel_live_fake',TELEGRAM_BOT_TOKEN='fake',TELEGRAM_CHAT_ID='fake'),patch.object(h,'search',return_value=[good]),patch.object(h,'send') as send,patch.object(h.time,'sleep'):
            for amount in ['2050','1999','1999','1900']:
                good['total_amount']=amount
                h.scan(self.c,'live',True)
            self.assertEqual(send.call_count,2)
