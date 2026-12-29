"""One private simulation cycle. No model calls and no remote writes."""
import json
import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from dashboard import write_dashboard
from dot import studies
from ledger import advance
from market import BJ, snapshot
from notion_sync import archive, collect
from research import feed


def load_reports(root):
    pages = collect(root)
    with sqlite3.connect(':memory:') as db:
        archive(db,pages)
        db.execute('CREATE TABLE active(page TEXT PRIMARY KEY)')
        db.executemany('INSERT INTO active VALUES(?)',[(key,) for key in pages])
        data = feed(db)
    if not data['reports']:
        raise ValueError('No accessible reports')
    data.update(ready=True, studies=studies(pages,data,int(time.time())))
    return data


def clean(b):
    # Use an allowlist. No Notion text, URLs, identifiers, or model prose in Git.
    ledger = {k:b[k] for k in ('cash','peak','positions','updated','nav','fx')}
    def order(o):
        return {k:o[k] for k in ('time','day','side','reason')}
    ledger['pending'] = {c:order(o) for c,o in b['pending'].items()}
    ledger['fills'] = [dict({k:f[k] for k in ('time','code','price','qty','fx','fee')},
                            order=order(f['order'])) for f in b['fills']]
    ledger['log'] = [{k:r[k] for k in ('day','code','action','reason')} for r in b['log'][:500]]
    return ledger


def cycle(folder, now, data, quotes, errors):
    path = folder/'account.json'
    checkpoint = json.loads(path.read_text())
    if checkpoint['version'] != 1:
        raise ValueError('Unknown checkpoint')
    if now >= checkpoint['start']+30*86400:
        return 'expired'
    b = checkpoint['book']
    if now<=b.get('updated',0):
        return 'duplicate'
    if errors or not all(c in quotes for c in ('DRAM','MSFT','VOO','00700','510300','USD','HKD','HKDCNY')):
        raise ValueError('Incomplete market snapshot')
    advance(b,quotes,errors,data,now)
    checkpoint['book'] = clean(b)
    stamp = datetime.fromtimestamp(now,BJ)
    day = str(stamp.date())
    checkpoint['history'][day] = dict(nav=b['nav'],cash=b['cash'],fills=len(b['fills']))
    mode = 'Dot 已同步' if data['ready'] else '仅观察 · 缺少 Notion 配置，暂停交易'
    write_dashboard(folder,b,checkpoint['history'],stamp,mode)
    lines = ['![FianceGym 模拟账户净值](overview.svg)\n\n[下载交互看板（HTML）](https://github.com/LianKee/FianceGym/raw/refs/heads/paper-state/dashboard.html) · 下载后用浏览器打开，查看该次快照。',f'北京时间 {stamp:%Y-%m-%d %H:%M} · {mode}',
             f"现金 ¥{b['cash']:,.2f} · 总资产 {b['nav'] if b['nav'] else '估值暂停'} · 累计成交 {len(b['fills'])} 笔",
             '代码 | 最新价 | 持仓 | 当日研究 | 判断 | 原因','---|---|---|---|---|---']
    for r in b['rows']:
        c=r['code']
        view=r['study'].get('result',{}).get('view','待补充')
        lines.append(f"{c} | {r['quote']['price']} {r['currency']} | {b['positions'].get(c,{}).get('qty',0)} | {view} | {r['action']} | {r['reason']}")
    lines.extend(['','## 最近成交',''])
    for f in reversed(b['fills'][-10:]):
        lines.append(f"- {datetime.fromtimestamp(f['time'],BJ):%m-%d %H:%M} {f['code']} {f['qty']} × {f['price']}，成本 ¥{f['fee']}")
    if not b['fills']:
        lines.append('暂无成交')
    lines.extend(['','## 每日账户快照','','日期 | 总资产（元） | 现金（元）','---|---|---'])
    for date,entry in reversed(list(checkpoint['history'].items())):
        lines.append(f"{date} | {entry['nav'] or '估值暂停'} | {entry['cash']}")
    (folder/'README.md').write_text('\n\n'.join(lines[:3])+'\n\n'+'\n'.join(lines[3:])+'\n')
    tmp = folder/'account.tmp'
    tmp.write_text(json.dumps(checkpoint,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(path)
    return 'saved'


def run(folder):
    checkpoint = json.loads((folder/'account.json').read_text())
    if time.time() >= checkpoint['start']+30*86400:
        return 'expired'
    root = os.getenv('NOTION_ROOT','').strip()
    if root and os.getenv('NOTION_TOKEN'):
        data = load_reports(root)
    else:
        data = dict(ready=False,reports=[],assets={},studies={})
    quotes, errors = snapshot()
    return cycle(folder,int(time.time()),data,quotes,errors)


if __name__ == '__main__':
    try:
        print(run(Path(sys.argv[1])))
    except Exception as exc:
        sys.exit('Trial paused, checkpoint retained: '+type(exc).__name__+' '+str(getattr(exc,'code','')))
