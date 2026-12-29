"""Validate independent Dot research appended as JSON code blocks to daily reports."""
import json
from datetime import datetime
from analyst import NAMES, domain
from market import BJ, UNIVERSE


def studies(pages, feed, now):
    day = str(datetime.fromtimestamp(now, BJ).date())
    cards = {c: dict(name=NAMES[c], status='等待当日 Dot 研究',news=[]) for c in UNIVERSE}
    seen = set()
    for report in feed['reports']:
        if report['date'] != day:
            continue
        linked = {feed['assets'][i]['code'].strip().upper() for i in report['related'] if i in feed['assets']}
        for kind, text, _ in pages[report['id']]['blocks']:
            if kind != 'code':
                continue
            try:
                item = json.loads(text)
                if not isinstance(item,dict) or item.get('schema')!='fg1':
                    continue
                code = item['code']
                if code not in linked or code not in cards:
                    continue
                if code in seen:
                    cards[code] = dict(name=NAMES[code], status='当日判断重复，暂停',news=[])
                    continue
                seen.add(code)
                links = item['links']
                fields = ('fact','risk','trigger','conclusion')
                if (item['date'] != day or item['view'] not in ('支持','反对','存疑')
                        or not all(isinstance(item[k],str) and 0<len(item[k].strip())<=500 for k in fields)
                        or not isinstance(links,list) or not 2<=len(links)<=6
                        or not all(isinstance(u,str) and u.startswith('https://') and domain(u) for u in links)
                        or len({domain(u) for u in links})<2):
                    continue
                result = {k:item[k] for k in (*fields,'links','view')}
                cards[code].update(day=day,status='Dot · 格式已检查，来源待复核',result=result)
            except (ValueError,KeyError,TypeError):
                continue
    return cards
