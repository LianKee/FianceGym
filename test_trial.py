import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from ledger import initial
from market import BJ, UNIVERSE
from dot import studies
from trial import cycle


class Trial(unittest.TestCase):
    def setUp(self):
        self.now=1800000000
        today=str(datetime.fromtimestamp(self.now,BJ).date())
        self.data=dict(ready=True,reports=[dict(id='x',date=today,related=['a'],summary='PRIVATE')],
                       assets={'a':dict(code='DRAM')})
        item=dict(schema='fg1',code='DRAM',date=today,view='支持',risk='PRIVATE',trigger='a',
                  fact='b',conclusion='c',links=['https://example.org/a','https://example.net/b'])
        self.pages={'x':dict(blocks=[['code',json.dumps(item),[]]])}

    def test_dot(self):
        cards=studies(self.pages,self.data,self.now)
        self.assertEqual(cards['DRAM']['result']['view'],'支持')
        self.assertNotIn('result',studies(self.pages,self.data,self.now+86400)['DRAM'])
        self.pages['x']['blocks']*=2
        self.assertNotIn('result',studies(self.pages,self.data,self.now)['DRAM'])

    def test_private_resume(self):
        self.data['studies']=studies(self.pages,self.data,self.now)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            path=folder/'account.json'
            path.write_text(json.dumps(dict(start=self.now,version=1,history={},book=initial())))
            q={code:dict(price=10,stamp=self.now,complete=False,splits=[]) for code in UNIVERSE}
            for c,v in [('USD',7),('HKD',7.8),('HKDCNY',.8974)]:
                q[c]=dict(stamp=self.now,price=v)
            self.assertEqual(cycle(folder,self.now,self.data,q,{}),'saved')
            saved=path.read_bytes()
            self.assertNotIn(b'PRIVATE',saved)
            for filename in ['overview.svg','dashboard.html','README.md']:
                self.assertNotIn('PRIVATE',(folder/filename).read_text())
            self.assertEqual(cycle(folder,self.now,self.data,q,{}),'duplicate')
            self.assertEqual(cycle(folder,self.now+30*86400,self.data,q,{}),'expired')
            self.assertEqual(saved,path.read_bytes())


    def quotes(self, now):
        day=str(datetime.fromtimestamp(now,BJ).date())
        q={code:dict(price=102,stamp=now-3600,complete=True,splits=[],day=day,
                     volume=20000,mean=100,previous=100) for code in UNIVERSE}
        for c,v in [('USD',7),('HKD',7.8),('HKDCNY',.8974)]:
            q[c]=dict(stamp=now,price=v)
        return q

    def test_partial_refresh_keeps_orders_and_marks_missing_held_quote(self):
        self.data['studies']=studies(self.pages,self.data,self.now)
        day=str(datetime.fromtimestamp(self.now,BJ).date())
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            book=initial()
            book['positions']['DRAM']=dict(qty=10,time=self.now-86400)
            book['pending']['MSFT']=dict(time=self.now-86400,day=day,side='买入',reason='check')
            book['log']=[dict(day=day,code='DRAM',action='持有',reason='previous')]
            checkpoint=dict(start=self.now-86400,version=1,history={},book=book,
                            review_day=day,review_time=self.now-3600,views={'DRAM':'存疑'})
            path=folder/'account.json'
            path.write_text(json.dumps(checkpoint))
            q=self.quotes(self.now)
            del q['DRAM']
            self.assertEqual(cycle(folder,self.now,self.data,q,{'DRAM':'inconsistent close'},
                                   quotes_only=True),'degraded')
            saved=json.loads(path.read_text())
            for k in ('cash','peak','positions','pending','fills','log'):
                self.assertEqual(saved['book'][k],book[k])
            for k in ('review_day','review_time','views'):
                self.assertEqual(saved[k],checkpoint[k])
            self.assertIsNone(saved['book']['nav'])
            for filename in ['README.md','dashboard.html']:
                report=(folder/filename).read_text()
                self.assertIn('行情不可用',report)
                self.assertIn('102',report)
                self.assertNotIn('PRIVATE',report)

    def test_full_evaluation_fails_closed_then_recovers(self):
        today=datetime.fromtimestamp(self.now,BJ).date()
        previous=str(today-timedelta(days=1))
        book=initial()
        book['pending']['DRAM']=dict(time=self.now-86400,day=previous,side='买入',reason='check')
        self.data['studies']=studies(self.pages,self.data,self.now)
        self.data['reports']=[
            dict(date=str(today),related=['a'],direction='正向',signals='a'),
            dict(date=previous,related=['a'],direction='正向',signals='b')]
        with TemporaryDirectory() as tmp:
            folder=Path(tmp); path=folder/'account.json'
            checkpoint=dict(start=self.now-86400,version=1,history={},book=book,
                            review_day=previous,review_time=self.now-86400,views={})
            path.write_text(json.dumps(checkpoint))
            q=self.quotes(self.now)
            # An unrelated FX failure must also prevent global order mutation.
            self.assertEqual(cycle(folder,self.now,self.data,q,{'HKDCNY':'HTTP 503'}),'degraded')
            saved=json.loads(path.read_text())
            self.assertEqual(saved['review_day'],previous)
            self.assertEqual(saved['review_time'],checkpoint['review_time'])
            self.assertEqual(saved['book']['pending'],book['pending'])
            self.assertFalse(saved['book']['fills'])
            self.assertIn('暂停评估',(folder/'README.md').read_text())
            self.assertEqual(cycle(folder,self.now+1,self.data,self.quotes(self.now+1),{}),'saved')
            recovered=json.loads(path.read_text())
            self.assertEqual(recovered['review_day'],str(today))
            self.assertEqual(recovered['review_time'],self.now+1)
            self.assertEqual(len(recovered['book']['fills']),1)

    def test_all_sources_missing_cash_only_account(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp); path=folder/'account.json'
            path.write_text(json.dumps(dict(start=self.now,version=1,history={},book=initial())))
            self.assertEqual(cycle(folder,self.now,self.data,{}, {},quotes_only=True),'degraded')
            saved=json.loads(path.read_text())
            self.assertEqual(saved['book']['nav'],500000)
            self.assertFalse(saved['book']['fills'] or saved['book']['pending'])
            self.assertNotIn('review_time',saved)
            self.assertEqual((folder/'dashboard.html').read_text().count('未取得有效报价'),5)
