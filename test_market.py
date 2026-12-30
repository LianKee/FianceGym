import io
import json
import sqlite3
import unittest
from datetime import datetime
from contextlib import redirect_stderr
from unittest.mock import patch
from ledger import initial, execute, update
from market import parse, rates, snapshot, UNIVERSE

DAY = 86400
T = int(datetime.fromisoformat('2026-12-28T21:00:00+00:00').timestamp())


def sample(stamp=T,price=102):
    chart = dict(meta=dict(symbol='DRAM',currency='USD',regularMarketPrice=price,regularMarketTime=stamp),
                 timestamp=[stamp-i*DAY for i in range(20,-1,-1)],
                 indicators=dict(quote=[dict(close=[100]*20+[price],volume=[20000]*21)]))
    return parse(dict(chart=dict(result=[chart])),'DRAM','USD',stamp+3600)


class MarketTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.feed = dict(ready=True,studies={"DRAM":{"result":{"view":"支持"}}}, assets={'x':dict(code='DRAM')},
            reports=[dict(date='2026-12-'+day,related=['x'],direction='正向',signals='订单')
                     for day in ['28','27']])

    def cycle(self,t,price=102,age=0):
        quotes = dict(DRAM=sample(t,price),USD=dict(stamp=t-age,price=7.1))
        return update(self.db,quotes,{},self.feed,t+3600)

    def test_next_session_and_exit(self):
        self.assertIn('DRAM',self.cycle(T)['pending'])
        self.assertFalse(self.cycle(T)['fills'])
        b = self.cycle(T+DAY)
        self.assertEqual(len(b['fills']),1)
        self.assertLess(b['nav'],500000)
        self.assertLess(b['positions']['DRAM']['qty']*102*7.1,20000)
        self.assertEqual(self.cycle(T+2*DAY,91)['pending']['DRAM']['side'],'卖出')
        b = self.cycle(T+3*DAY,91)
        self.assertFalse(b['positions'])
        self.assertLess(b['cash'],500000)

    def test_cancel(self):
        self.cycle(T)
        self.feed['reports'][0]['direction']='双向'
        b=self.cycle(T+DAY)
        self.assertFalse(b['fills'] or b['pending'])

    def test_stale_and_cross(self):
        self.assertFalse(self.cycle(T,age=DAY)['pending'])
        fx=rates(dict(USD=dict(stamp=T,price=7),HKD=dict(stamp=T,price=7.8),HKDCNY=dict(stamp=T,price=.8974)),T)
        self.assertAlmostEqual(fx['HKD'],7/7.8)
        self.assertFalse(sample(T-3600)['complete'])

    def test_limit(self):
        b=initial()
        b['fills']=[dict(time=T-i) for i in range(5)]
        self.assertIn('5 笔',execute(b,'MSFT','买入',400,7,500000,T))

    def test_hkd_needs_consistent_direct_rate(self):
        q = dict(USD=dict(stamp=T,price=7),HKD=dict(stamp=T,price=7.8))
        self.assertNotIn('HKD',rates(q,T))
        for stamp, price in [(T, .87),(T-3700,.8974)]:
            q['HKDCNY'] = dict(stamp=stamp,price=price)
            self.assertNotIn('HKD',rates(q,T))

    def test_no_retroactive_trade(self):
        quotes = dict(DRAM=sample(),USD=dict(stamp=T+7*3600,price=7.1))
        b = update(self.db,quotes,{},self.feed,T+7*3600)
        row = next(r for r in b['rows'] if r['code']=='DRAM')
        self.assertIn('已过',row['reason'])
        self.assertAlmostEqual(row['cny'],102*7.1)
        self.assertFalse(b['pending'] or b['fills'])

    def test_ai_cannot_override_or_force_entry(self):
        self.feed['studies']={}
        self.assertFalse(self.cycle(T)['pending'])
        self.feed['studies']={'DRAM':dict(result=dict(view='反对'))}
        self.assertFalse(self.cycle(T+DAY)['pending'])
        self.feed['studies']['DRAM']['result']['view']='支持'
        self.feed['reports'][0]['direction']='双向'
        self.assertFalse(self.cycle(T+2*DAY)['pending'])

    def test_hourly_refresh_preserves_orders_and_fills(self):
        import copy
        from ledger import advance
        b = self.cycle(T)
        self.assertIn('DRAM', b['pending'])
        original = copy.deepcopy(b)
        t = T + DAY
        quotes = dict(DRAM=sample(t,103),USD=dict(stamp=t,price=7.2))
        advance(b,quotes,{},self.feed,t+3600,quotes_only=True)
        for k in ('peak','cash','pending','positions','log','fills'):
            self.assertEqual(b[k],original[k])
        self.assertEqual(b['fx']['USD'],7.2)
        self.assertEqual(b['rows'][0]['quote']['price'],103)



class MarketSnapshotTest(unittest.TestCase):
    def response(self, close):
        chart = dict(meta=dict(symbol='DRAM',currency='USD',regularMarketPrice=102,
                               regularMarketTime=T),
                     timestamp=[T-i*DAY for i in range(20,-1,-1)],
                     indicators=dict(quote=[dict(close=[100]*20+[close],volume=[20000]*21)]))
        return io.BytesIO(json.dumps(dict(chart=dict(result=[chart]))).encode())

    def run_snapshot(self, recovered):
        calls = []
        def fetch(req, timeout):
            calls.append(req.full_url)
            return self.response(102 if recovered and 'range=6mo' in req.full_url else None)
        with patch('market.UNIVERSE', {'DRAM':UNIVERSE['DRAM']}), patch('market.FX', {}), \
             patch('market.urlopen', side_effect=fetch), redirect_stderr(io.StringIO()) as log:
            quotes, errors = snapshot()
        self.assertEqual(len(calls),3)
        self.assertIn('query2.finance.yahoo.com',calls[1])
        self.assertIn('range=6mo',calls[2])
        self.assertIn('DRAM',log.getvalue())
        self.assertIn('inconsistent close',log.getvalue())
        return quotes,errors

    def test_retry_valid_daily_close(self):
        quotes,errors=self.run_snapshot(True)
        self.assertEqual(errors,{})
        self.assertTrue(quotes['DRAM']['complete'])
        self.assertEqual(quotes['DRAM']['price'],102)

    def test_repeated_null_close_stays_unavailable(self):
        quotes,errors=self.run_snapshot(False)
        self.assertEqual(quotes,{})
        self.assertEqual(errors,{'DRAM':'inconsistent close'})

    def test_disagreeing_non_null_close_rejected(self):
        with self.assertRaisesRegex(ValueError,'inconsistent close'):
            parse(json.load(self.response(99)),'DRAM','USD',T+3600)
