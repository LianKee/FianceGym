from unittest import TestCase
import json
from tokenplan import refresh, parse, render, payload, FIELDS
from market import UNIVERSE


class TokenPlanTest(TestCase):
    def setUp(self):
        self.now=1798542400
        self.book=dict(positions={'00700':{'qty':100}},pending={'VOO':{}},cash=123456)
        self.quotes={k:dict(price=99,stamp=self.now,complete=True,mean=102) for k in UNIVERSE}
        self.report=dict(view='存疑',refs=[1],**{k:'<script>test</script>' for k in FIELDS})

    def test_citation_and_text(self):
        def check():
            return parse(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(self.report)))]),1)
        self.assertEqual(check(),self.report)
        for refs in ([],[0],[2],[True]):
            self.report['refs']=refs
            with self.assertRaises(ValueError):
                check()
        self.report.update(refs=[1],risk='https://invalid.example')
        with self.assertRaises(ValueError):
            check()

    def test_limits_and_privacy(self):
        calls=[]
        def generate(data,model):
            calls.append(data['code'])
            self.assertNotIn('123456',json.dumps(payload(data,model)))
            self.assertNotIn('positions',data)
            if len(calls)==1:
                raise TimeoutError()
            return self.report
        state={}
        for model in ('','example','example'):
            refresh(state,self.book,self.quotes,self.now,model,lambda *_:[],generate)
        self.assertEqual(calls,['00700','VOO'])
        self.assertNotIn('<script>',render(state))
        self.assertIn('腾讯云 · 存疑',render(state))

    def test_stale_quotes(self):
        data=refresh({},self.book,self.quotes,self.now+86401,'example',lambda *_:[],lambda *_:self.fail())
        self.assertFalse(data['cards'])

    def test_default_model_requires_opt_in(self):
        from unittest.mock import patch
        from tokenplan import configured_model
        with patch.dict('os.environ',{'TOKENPLAN_API_KEY':'test','TOKENPLAN_MODEL':''},clear=True):
            self.assertEqual(configured_model(),'')
            with patch.dict('os.environ',{'TOKENPLAN_AUTOMATION':'allowed'}):
                self.assertEqual(configured_model(),'deepseek/deepseek-flash')
