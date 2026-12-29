"""Extract dated financial figures from filings and fund disclosures."""
from http.client import HTTPException
from datetime import date, datetime
import json
import re
import subprocess
from urllib.request import Request, urlopen
from pathlib import Path

MS = 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000789019.json'
HK = 'https://www.tencent.com/en-us/investors/results/'
DRAM = 'https://www.roundhillinvestments.com/assets/pdfs/DRAM_Factsheet.pdf'
VOO = 'https://fund-docs.vanguard.com/F0968.pdf'
CN = 'https://fund.eastmoney.com/510300.html'


def fetch(url):
    req = Request(url, headers={'User-Agent':'FianceGym research https://github.com/LianKee/FianceGym'})
    with urlopen(req, timeout=12) as r:
        body = r.read(12_000_001)
        if len(body)>12_000_000:
            raise ValueError('oversized document')
    if not url.lower().endswith('.pdf'):
        return body.decode()
    if not body.startswith(b'%PDF'):
        raise ValueError('unexpected response')
    text = subprocess.run(['pdftotext','-layout','-','-'], input=body, capture_output=True,
                          timeout=12, check=True).stdout.decode()
    return re.sub('[ \t]+',' ',text)


def match(pattern, text):
    m = re.search(pattern,text,re.I)
    if not m:
        raise ValueError('unrecognized layout')
    return m.group(1)


def source(url, publisher, period, facts):
    return dict(url=url,publisher=publisher,period=period.isoformat(),facts=facts)


def microsoft(raw, today):
    obj=json.loads(raw)
    if obj['cik']!=789019:
        raise ValueError('issuer mismatch')
    fields=['RevenueFromContractWithCustomerExcludingAssessedTax','NetIncomeLoss',
            'NetCashProvidedByUsedInOperatingActivities','PaymentsToAcquirePropertyPlantAndEquipment',
            'EarningsPerShareDiluted']
    periods={}
    for field in fields:
        units='USD/shares' if field==fields[-1] else 'USD'
        for r in obj['facts']['us-gaap'][field]['units'][units]:
            if r['form'] not in ('10-K','10-Q') or r['filed']>str(today) or 'start' not in r:
                continue
            start,end=date.fromisoformat(r['start']),date.fromisoformat(r['end'])
            if start.month!=7 or start.day!=1 or end.month not in (3,6,9,12):
                continue
            item=periods.setdefault((start,end),{})
            if field not in item or r['filed']>=item[field]['filed']:
                item[field]=r
    complete=[p for p,v in periods.items() if len(v)==len(fields)]
    start,end=max(complete,key=lambda p:p[1])
    def values(a,b):
        return [periods[a,b][k]['val'] for k in fields]
    prior=start.replace(year=start.year-1)
    cur=values(start,end)
    prev=values(prior,end.replace(year=end.year-1))
    if end.month==6:
        trailing=cur
    else:
        annual=values(prior,date(start.year,6,30))
        trailing=[a+c-p for a,c,p in zip(annual,cur,prev)]
    rev,net,cash,capex,eps=trailing
    facts=[f'{start} 至 {end} 营收 {cur[0]/1e8:.1f} 亿美元，同比 {cur[0]/prev[0]-1:+.1%}，净利润同比 {cur[1]/prev[1]-1:+.1%}',
           f'同期经营现金流 {cur[2]/1e8:.1f} 亿美元，购建固定资产支出 {cur[3]/1e8:.1f} 亿美元，同比 {cur[3]/prev[3]-1:+.1%}',
           f'同期自由现金流（经营现金流减购建支出）{(cur[2]-cur[3])/1e8:.1f} 亿美元，上年同期 {(prev[2]-prev[3])/1e8:.1f} 亿美元',
           f'近 12 月净利率 {net/rev:.1%}，自由现金流率 {(cash-capex)/rev:.1%}，估算稀释 EPS {eps:.2f} 美元']
    # Compare the next fiscal YTD report with the same span a year earlier.
    next_base={9:(prior,date(prior.year,12,31)),12:(prior,date(start.year,3,31)),
               3:(prior,date(start.year,6,30)),6:(start,date(start.year,9,30))}[end.month]
    if next_base in complete:
        _,_,base_cash,base_capex,_=values(*next_base)
        facts.append(f'下一期财年累计同比基准 {next_base[0]} 至 {next_base[1]}：自由现金流 {(base_cash-base_capex)/1e8:.2f} 亿美元，购建支出 {base_capex/1e8:.2f} 亿美元')
    item=source(MS,'SEC · 微软 10-Q / 10-K',end,facts)
    item.update(eps=round(eps,3),filed=periods[start,end][fields[0]]['filed'])
    return item


def tencent(url,text):
    if '700 (HKD counter)' not in text:
        raise ValueError('issuer mismatch')
    period=datetime.strptime(match(r'THREE AND [A-Z ]*MONTHS ENDED (\d+ [A-Z]+ \d{4})',text),'%d %B %Y').date()
    first=text.split('\f')[0]
    if 'Three months ended' not in first or 'RMB in millions' not in first:
        raise ValueError('quarter not identified')
    def pair(label):
        m=re.search(r'(?m)^ *'+label+r' ([\d,]+) ([\d,]+) ',first)
        if not m:
            raise ValueError('quarter figures absent')
        return [int(x.replace(',','')) for x in m.groups()]
    rev,base=pair('Revenues')
    op,prior=pair('Operating profit')
    facts=[f'单季营收 {rev/100:.2f} 亿元人民币，同比 {rev/base-1:+.1%}',
           f'经营利润 {op/100:.2f} 亿元人民币，同比 {op/prior-1:+.1%}，经营利润率 {op/rev:.1%}，上年同期 {prior/base:.1%}']
    prose=' '.join(text.split())
    m=re.search(r'We recorded (negative |positive )?free cash flow of RMB([\d.]+) billion for the (?:first|second|third|fourth) quarter of (\d{4})',prose)
    if m and int(m[3])==period.year:
        fcf=float(m[2])*(-10 if m[1]=='negative ' else 10)
        facts.append(f'公司披露单季自由现金流 {fcf:.1f} 亿元人民币')
        adj=re.search(r'Excluding the prepayments for compute procurement, our free cash flow would have been positive RMB([\d.]+) billion',prose)
        if adj:
            facts.append(f'管理层测算若排除算力采购预付款则为正 {float(adj[1])*10:.1f} 亿元，非实际现金流')
    return source(url,'腾讯控股 · 季度业绩公告',period,facts)


def concentration(pairs):
    if len(pairs)<3 or len({name for name,_ in pairs})!=len(pairs):
        raise ValueError('incomplete holdings')
    weights=[float(w) for _,w in pairs]
    if min(weights)<=0 or sum(weights)>101 or weights!=sorted(weights,reverse=True):
        raise ValueError('invalid weights')
    total=sum(weights[:3])
    return ['前三持仓 '+'、'.join(f'{name} {weight}%' for name,weight in pairs[:3]),
            f'前三合计 {total:.2f}%，若三者同时下跌 10% 且其他不变，按披露权重估算净值下降 {total/10:.2f}%']


def dram(text):
    if 'Roundhill Memory ETF' not in text:
        raise ValueError('issuer mismatch')
    period=datetime.strptime(match(r'As Of ([\d /]+)',text).replace(' ',''),'%m/%d/%Y').date()
    table=text.split('Top Holdings Sector Breakdown')[1].split('Weight calculation')[0]
    pairs=re.findall(r'(?m)^([A-Za-z][A-Za-z .&-]+?) (\d+\.\d+)%',table)[:3]
    fee=match(r'Expense Ratio ([\d.]+%)',text)
    count=match(r'# Holdings (\d+)',text)
    return source(DRAM,'Roundhill · 基金资料',period,concentration(pairs)+[
        f'{count} 项持仓，年费率 {fee}。持仓权重包含总回报互换敞口'])


def vanguard(text):
    if 'S&P 500 ETF | VOO' not in text:
        raise ValueError('issuer mismatch')
    period=datetime.strptime(match(r'As of (\w+ \d+, \d{4})',text),'%B %d, %Y').date()
    table=text.split('Ten largest holdings')[1]
    pairs=re.findall(r'(?m)^ *(?:[.\d]+% )?([A-Za-z][A-Za-z .&-]+?) (\d+\.\d+)%',table)[:3]
    pe=match(r'Price/earnings ratio ([\d.]+)x',text)
    pb=match(r'Price/book ratio ([\d.]+)x',text)
    top=match(r'Top ten as % of total net assets ([\d.]+%)',text)
    fee=match(r'Expense ratio\d* ([\d.]+%)',text)
    return source(VOO,'Vanguard · 基金资料',period,concentration(pairs)+[
        f'前十合计 {top}，年费率 {fee}',f'披露期组合市盈率 {pe} 倍、市净率 {pb} 倍，非当前估值'])


def mainland(text):
    if '510300' not in text or '沪深300' not in text:
        raise ValueError('fund mismatch')
    period=date.fromisoformat(match(r'持仓截止日期: *(\d{4}-\d\d-\d\d)',text))
    pairs=re.findall(r'title="([^"<>]{1,25})">[^<]+</a>\s*</td>\s*<td class="alignRight bold">([.0-9]+)%',text.split('持仓截止日期')[0])[:10]
    if len(pairs)!=10:
        raise ValueError('expected ten holdings')
    return source(CN,'天天基金 · 第三方持仓数据',period,concentration(pairs)+[
        f'前十合计 {sum(float(w) for _,w in pairs):.2f}%，需对照基金公告核验'])


def load(code,today):
    if code=='MSFT':
        return microsoft(fetch(MS),today)
    if code=='00700':
        link=match(r'href="(https://www.tencent.com/wp-content/uploads/\d{4}/\d{2}/E700_[A-Za-z0-9_-]+\.pdf)"',fetch(HK))
        return tencent(link,fetch(link))
    url,parser={'VOO':(VOO,vanguard),'DRAM':(DRAM,dram),'510300':(CN,mainland)}[code]
    return parser(fetch(url))


def disclosure(code,today,price,loader=load):
    """Use a dated snapshot if the source is unavailable. Reject future or old periods."""
    baseline=json.loads(Path(__file__).with_name('disclosures.json').read_text())[code]
    try:
        item=loader(code,today)
        if item['period']<baseline['period']:
            raise ValueError('regression')
        status='在线提取'
    except (HTTPException, ValueError, KeyError, TypeError, OSError, IndexError, subprocess.SubprocessError, ArithmeticError):
        item=baseline
        status='存档数据，未确认最新披露'
    period=date.fromisoformat(item['period'])
    age=(today-period).days
    if not 0<=age<=150 or item.get('filed','')>str(today):
        return None
    facts=list(item['facts'])
    if code=='MSFT' and item['eps']>0:
        facts.append(f"按取样价与上述 EPS 估算滚动市盈率 {price/item['eps']:.1f} 倍")
    return dict(item,title='财务与持仓数据',facts=facts,status=status)
