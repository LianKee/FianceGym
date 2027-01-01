import unittest
from datetime import date, datetime, timedelta

from hkex_calendar import HK, session
from ledger import advance, initial
from market import parse


def ts(day, clock):
    return datetime.fromisoformat(f'{day}T{clock}').replace(tzinfo=HK).timestamp()


def fixture(day, clock, *, close=350.6, last_day=None, price=350.6):
    stamp = ts(day, clock)
    start = ts(day, '09:30:00')
    history = [start - n*86400 for n in range(20, 0, -1)]
    history.append(ts(last_day or day, '09:30:00'))
    chart = dict(meta=dict(symbol='0700.HK', currency='HKD',
                           regularMarketPrice=price, regularMarketTime=stamp),
                 timestamp=history,
                 indicators=dict(quote=[dict(close=[340.0]*20+[close],volume=[20000]*21)]))
    return dict(chart=dict(result=[chart]))


def quote(day, clock='12:08:00', now='17:17:00', **kwargs):
    return parse(fixture(day, clock, **kwargs),'0700.HK','HKD',ts(day, now))


class HKEXCalendarTest(unittest.TestCase):
    def test_annual_circulars(self):
        for day in ('2026-02-16','2026-12-24','2026-12-31',
                    '2027-02-05','2027-12-24','2027-12-31'):
            with self.subTest(day=day):
                self.assertEqual(session(date.fromisoformat(day)), 'half')
                self.assertTrue(quote(day)['complete'])
        for day in ('2026-12-25','2027-01-01','2027-02-08','2027-02-09',
                    '2027-03-26','2027-03-29','2027-12-27','2027-01-02'):
            with self.subTest(day=day):
                self.assertEqual(session(date.fromisoformat(day)), 'closed')
                self.assertFalse(quote(day, '16:08:00')['complete'])
        self.assertEqual(session(date(2028,1,4)), 'unknown')
        self.assertFalse(quote('2028-01-04','16:08:00')['complete'])

    def test_regular_session_and_auction_lag(self):
        day = '2027-01-04'
        self.assertEqual(session(date.fromisoformat(day)), 'full')
        self.assertTrue(quote(day, '16:08:00', '16:40:00')['complete'])
        self.assertTrue(quote(day, '16:10:00')['complete'])
        for clock in ('12:08:00','15:55:00','16:00:00','16:07:59','16:15:01'):
            self.assertFalse(quote(day, clock)['complete'])
        self.assertFalse(quote(day, '16:08:00', '16:39:59')['complete'])

    def test_half_day_requires_auction_and_lag(self):
        day = '2026-12-31'
        self.assertTrue(quote(day, '12:08:00', '12:40:00')['complete'])
        for clock in ('11:59:00','12:00:00','12:07:59','12:15:01','16:08:00'):
            self.assertFalse(quote(day,clock)['complete'])
        self.assertFalse(quote(day, '12:10:00','12:39:59')['complete'])

    def test_half_day_cross_validation_still_required(self):
        for kwargs in (dict(close=None),dict(close=349),dict(last_day='2026-12-30')):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError,'inconsistent close'):
                quote('2026-12-31',**kwargs)

    def run_ledger(self, day, q, *, now='17:17:00', book=None, view='支持', ready=True):
        stamp = ts(day, now)
        if book is None:
            book = initial()
        reports = [dict(date=str(date.fromisoformat(day)-timedelta(days=d)),
                        related=['asset'],direction='正向',signals='confirmed') for d in (0,1)]
        feed = dict(ready=ready, assets={'asset':dict(code='00700')},
                    reports=reports, studies={'00700':dict(result=dict(view=view))})
        quotes = {'00700':q, 'USD':dict(price=7,stamp=stamp),
                  'HKD':dict(price=7.8,stamp=stamp),'HKDCNY':dict(price=.8974,stamp=stamp)}
        advance(book,quotes,{},feed,stamp)
        return book, next(r for r in book['rows'] if r['code']=='00700')

    def test_17_17_half_day_can_be_evaluated_but_research_gate_is_kept(self):
        day='2026-12-31'
        book,row=self.run_ledger(day,quote(day),view='存疑')
        self.assertFalse(book['pending'] or book['fills'])
        self.assertIn('当日独立研究未支持',row['reason'])
        book,row=self.run_ledger(day,quote(day))
        self.assertIn('等待下一收盘确认',row['action'])
        self.assertEqual(book['pending']['00700']['day'],day)
        self.assertFalse(book['fills'])

    def test_late_half_day_never_backfills(self):
        day='2026-12-31'
        book,row=self.run_ledger(day,quote(day),now='18:09:00')
        self.assertIn('已过收盘评估窗口',row['reason'])
        self.assertFalse(book['pending'] or book['fills'])

    def test_closed_or_unknown_session_cannot_generate_or_confirm_order(self):
        for day, reason in [('2027-01-01','港股休市'),('2027-01-02','港股休市'),
                            ('2028-01-04','交易日历未覆盖')]:
            with self.subTest(day=day):
                b=initial()
                previous=str(date.fromisoformat(day)-timedelta(days=1))
                b['pending']['00700']=dict(day=previous,time=ts(previous,'17:17:00'),
                                             side='买入',reason='test')
                pending=b['pending'].copy()
                q=quote(day,'16:08:00')
                q['complete']=True  # even a malformed input cannot bypass ledger calendar check
                b,row=self.run_ledger(day,q,book=b)
                self.assertIn(reason,row['reason'])
                self.assertEqual(b['pending'],pending)
                self.assertFalse(b['fills'])

    def test_fresh_false_halfday_and_prior_session_are_not_new_close(self):
        day='2027-02-05'
        for q in (quote(day,'12:00:00'),quote('2027-02-04','16:08:00')):
            q['complete']=True
            b,row=self.run_ledger(day,q)
            self.assertFalse(b['pending'] or b['fills'])
            self.assertNotIn('等待下一收盘确认',row['action'])


if __name__ == '__main__':
    unittest.main()
