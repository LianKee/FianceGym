import json
import unittest
from datetime import datetime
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
