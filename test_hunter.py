import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import free
import hunter as h

ACCOUNT = dict(plan_name='Free Plan',plan_monthly_price=0,extra_credits=0,
               plan_searches_left=250,this_hour_searches=0,account_rate_limit_per_hour=50)

class Tests(unittest.TestCase):
    def setUp(self):
        self.c=json.loads((h.ROOT/'trip.example.json').read_text())
        self.r=next(h.routes(self.c))
        self.o,self.long=h.demo(self.r,self.c)
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)

    def test_matrix(self):
        self.assertEqual(len({h.link(r,self.c) for r in h.routes(self.c)}),28)
        self.assertIn('childrenv2=8',h.link(self.r,self.c))

    def test_total_not_multiplied(self):
        self.o['booking_options'][0]['price']=1234.50
        self.assertEqual(free.evaluate(self.o,self.c,self.r)[0],1234.50)

    def test_long(self):
        self.assertEqual(free.evaluate(self.long,self.c,self.r),'layover')

    def test_duration(self):
        self.c['max_trip_minutes']=1200
        self.assertEqual(free.evaluate(self.o,self.c,self.r),'duration')

    def test_airport(self):
        self.o['legs'][0]['flights'][1]['departure_airport']['id']='ALT'
        self.assertEqual(free.evaluate(self.o,self.c,self.r),'airport change')

    def test_split(self):
        self.o['booking_options'][0]['tickets']=[{},{}]
        self.assertIsInstance(free.evaluate(self.o,self.c,self.r),str)

    def test_self(self):
        for flag in ['self_transfer','protected_self_transfer']:
            self.assertEqual(free.evaluate({flag:True},self.c,self.r),'self transfer')

    def test_missing_or_paid(self):
        for info in [{},dict(ACCOUNT,plan_monthly_price=25),dict(ACCOUNT,extra_credits=1),
                     dict(ACCOUNT,plan_name='Starter')]:
            with self.assertRaises(free.StopScan):
                free.allowance(info)

    def test_limit(self):
        self.assertEqual(free.allowance(dict(ACCOUNT,this_hour_searches=48)),2)

    def test_insufficient(self):
        with patch('free.get',return_value=dict(ACCOUNT,plan_searches_left=31)) as get:
            with self.assertRaises(free.StopScan):
                free.FreeSearch('fake',self.db,list(h.routes(self.c)))
            self.assertEqual(get.call_count,1)

    def test_cache_and_parameters(self):
        calls=[]
        def fake(path,**q):
            if path=='account.json':return ACCOUNT
            calls.append(q)
            if q['engine']=='skyscanner_autocomplete':
                return {'suggestions':[dict(id='123',type='airport',code=q['q'])]}
            return dict(search_parameters=q,itineraries=[self.o])
        with patch('free.get',side_effect=fake):
            for n in range(2):
                client=free.FreeSearch('fake',self.db,list(h.routes(self.c)))
                client.search(self.r,self.c)
            self.assertEqual(len(calls),6)
            self.assertEqual(calls[-1]['children_ages'],'8')
            self.assertEqual(calls[-1]['currency'],'CAD')
            self.assertNotIn('return_date',calls[-1])

    def test_alerts_and_bag_gate(self):
        self.c.update(start='2090-01-01',end='2090-01-01',origins=['BOS'],destinations=['LAX'])
        with tempfile.TemporaryDirectory() as tmp, patch.object(h,'ROOT',Path(tmp)), patch.dict(h.os.environ,TELEGRAM_BOT_TOKEN='fake',TELEGRAM_CHAT_ID='fake'),patch.object(free,'FreeSearch') as client,patch.object(h,'send') as send,patch.object(h.time,'sleep'),patch('builtins.print'):
            client.return_value.search.return_value=[self.o]
            for bags,amount in [(True,1800),(False,2100),(False,1900),(False,1900),(False,1850)]:
                self.c['require_checked_bag_each']=bags
                self.o['booking_options'][0]['price']=amount
                self.assertEqual(h.scan(self.c,'live',True),0)
            self.assertEqual(send.call_count,2)
