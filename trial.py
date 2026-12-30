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
from market import BJ, FX, UNIVERSE, snapshot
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


def cycle(folder, now, data, quotes, errors, *, quotes_only=False):
    path = folder/'account.json'
    checkpoint = json.loads(path.read_text())
    if checkpoint['version'] != 1:
        raise ValueError('Unknown checkpoint')
    if now >= checkpoint['start']+30*86400:
        return 'expired'
    b = checkpoint['book']
    if now<=b.get('updated',0):
        return 'duplicate'
    expected = set(UNIVERSE) | set(FX)
    missing = expected.difference(quotes) | expected.intersection(errors)
    # Treat any failed quote as unavailable, even if a caller supplied a value.
    quotes = {c:q for c,q in quotes.items() if c in expected and c not in missing}
    errors = {c:errors.get(c, 'missing quote') for c in missing}
    degraded = bool(missing)
    observe_only = quotes_only or degraded
    stamp = datetime.fromtimestamp(now,BJ)
    day = str(stamp.date())
    if observe_only:
        data = dict(ready=False, reports=[], assets={}, studies={})
        if checkpoint.get('review_day') == day:
            data['studies'] = {c:dict(result=dict(view=v)) for c,v in checkpoint.get('views',{}).items()}
    else:
        checkpoint['review_day'] = day
        checkpoint['review_time'] = now
        checkpoint['views'] = {c:card['result']['view'] for c,card in data['studies'].items() if 'result' in card}
    advance(b,quotes,errors,data,now,quotes_only=observe_only)
    if degraded:
        print('Incomplete market snapshot; evaluation paused: '+', '.join(sorted(missing)), file=sys.stderr)
        for row in b['rows']:
            if not row['quote']:
                row.update(action='行情不可用', reason='未取得通过校验的报价，本轮不评估')
            elif not quotes_only:
                row.update(action='暂停评估', reason='行情快照不完整，本轮不生成、撤销或确认计划')
    checkpoint['book'] = clean(b)
    checkpoint['history'][day] = dict(nav=b['nav'],cash=b['cash'],fills=len(b['fills']))
    mode = 'Dot 已同步' if data['ready'] else '仅观察 · 缺少 Notion 配置，暂停交易'
    if observe_only:
        last = checkpoint.get('review_time')
        mode = '仅刷新行情 · ' + (f"上次评估 {datetime.fromtimestamp(last,BJ):%m-%d %H:%M}" if last else '沿用上次判断')
    if degraded:
        mode += ' · 行情缺失：' + '、'.join(sorted(missing)) + ' · 本轮不评估交易'
    write_dashboard(folder,b,checkpoint['history'],stamp,mode)
    lines = ['![FianceGym 模拟账户净值](overview.svg)\n\n[下载交互看板（HTML）](https://github.com/LianKee/FianceGym/raw/refs/heads/paper-state/dashboard.html) · 下载后用浏览器打开，查看该次快照。',f'北京时间 {stamp:%Y-%m-%d %H:%M} · {mode}',
             f"现金 ¥{b['cash']:,.2f} · 总资产 {b['nav'] if b['nav'] else '估值暂停'} · 累计成交 {len(b['fills'])} 笔",
             '代码 | 最新价 | 持仓 | 当日研究 | 判断 | 原因','---|---|---|---|---|---']
    for r in b['rows']:
        c=r['code']
        view=r['study'].get('result',{}).get('view','待补充')
        price = f"{r['quote']['price']} {r['currency']}" if r['quote'] else '不可用'
        lines.append(f"{c} | {price} | {b['positions'].get(c,{}).get('qty',0)} | {view} | {r['action']} | {r['reason']}")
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
    return 'degraded' if degraded else 'saved'


def run(folder, *, quotes_only=False):
    checkpoint = json.loads((folder/'account.json').read_text())
    if time.time() >= checkpoint['start']+30*86400:
        return 'expired'
    root = os.getenv('NOTION_ROOT','').strip()
    if not quotes_only and root and os.getenv('NOTION_TOKEN'):
        data = load_reports(root)
    else:
        data = dict(ready=False,reports=[],assets={},studies={})
    quotes, errors = snapshot()
    return cycle(folder,int(time.time()),data,quotes,errors,quotes_only=quotes_only)


if __name__ == '__main__':
    try:
        if sys.argv[2:] not in ([], ['--quotes-only']):
            raise ValueError('Unknown mode')
        print(run(Path(sys.argv[1]),quotes_only=bool(sys.argv[2:])))
    except Exception as exc:
        # Public Actions logs must not leak private Notion payloads or credentials.
        reason = str(exc) if type(exc) is ValueError else ''
        if reason not in ('Unknown checkpoint', 'No accessible reports', 'Unknown mode'):
            reason = ''
        status = getattr(exc, 'code', None)
        safe = reason or (f'HTTP {status}' if type(status) is int else '')
        sys.exit('Trial paused, checkpoint retained: '+type(exc).__name__+' '+safe)
