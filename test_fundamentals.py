import json
import unittest
from datetime import date
import fundamentals as f


class Fundamentals(unittest.TestCase):
    def test_concentration(self):
        rows=[('a',30),('b',20),('c',5),('d',3)]
        self.assertIn('5.50%',f.concentration(rows)[1])
        for bad in (rows[:2],rows[::-1],rows+rows):
            with self.assertRaises(ValueError):
                f.concentration(bad)

    def test_archive(self):
        def offline(*args):
            raise OSError()
        self.assertIsNone(f.disclosure('MSFT',date(2026,10,1),400,offline))
        self.assertIsNone(f.disclosure('VOO',date(2027,5,1),400,offline))
        item=f.disclosure('MSFT',date(2026,12,1),383,offline)
        self.assertIn('存档',item['status'])
        self.assertIn('20.0 倍',item['facts'][-1])
        self.assertIn("315.45 亿美元",item["facts"][-2])

    def test_tencent(self):
        text="""700 (HKD counter) THREE AND NINE MONTHS ENDED 30 SEPTEMBER 2026
Three months ended RMB in millions
Revenues 2,000 1,000 400
Operating profit 500 300 200
We recorded negative free cash flow of RMB1.2 billion for the third quarter of 2026"""
        result=f.tencent('url',text)
        self.assertIn('25.0%',result['facts'][1])
        self.assertIn('-12.0',result['facts'][2])
        with self.assertRaises(ValueError):
            f.tencent('url',text[3:])

    def test_trailing(self):
        fields=['RevenueFromContractWithCustomerExcludingAssessedTax','NetIncomeLoss',
                'NetCashProvidedByUsedInOperatingActivities','PaymentsToAcquirePropertyPlantAndEquipment',
                'EarningsPerShareDiluted']
        facts={}
        for i,field in enumerate(fields):
            rows=[]
            for year,end,values in [(2025,'2025-09-30',[10,3,4,2,1]),
                                    (2025,'2026-06-30',[40,12,16,8,4]),
                                    (2026,'2026-09-30',[20,6,8,6,2])]:
                rows.append(dict(start=str(year)+'-07-01',end=end,form='10-K' if end.endswith('06-30') else '10-Q',
                                 filed=end,val=values[i]))
            facts[field]={'units':{'USD/shares' if i==4 else 'USD':rows}}
        raw=json.dumps({'cik':789019,'facts':{'us-gaap':facts}})
        item=f.microsoft(raw,date(2026,12,1))
        self.assertEqual(item['eps'],5)
        self.assertIn('自由现金流率 16.0%',item['facts'][-1])
