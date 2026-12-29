import os
import json
import sqlite3
import unittest
from unittest.mock import patch

from analyst import parse_response, research


class AnalystTest(unittest.TestCase):
    def test_sources(self):
        links=['https://example.org/report','https://example.net/fund']
        answer=dict(links=links,view='存疑',fact='1',risk='2',trigger='3',conclusion='4')
        parts=[dict(type='web_search_call', status='completed',
                    action=dict(sources=[dict(url=url) for url in links])),
               dict(type='message',content=[dict(type='output_text',text=json.dumps(answer))])]
        response=dict(output=parts,status='completed')
        self.assertEqual(parse_response(response),answer)
        parts[0]['action']['sources'].pop()
        with self.assertRaises(ValueError):
            parse_response(response)

    @patch.dict(os.environ,OPENAI_API_KEY='test-only')
    def test_failed_calls_still_count(self):
        calls=[]
        def ask(code,day):
            calls.append(code)
            raise TimeoutError()
        db=sqlite3.connect(':memory:')
        feed=dict(reports=[dict(related=['asset'])],assets={'asset':dict(code='00700')})
        for now in [1700000000,1700000001]:
            research(db,feed,now,search=lambda *_:[],ask=ask)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0],'00700')
        research(db,feed,now+86400,search=lambda *_:[],ask=ask)
        self.assertEqual(len(calls),4)
