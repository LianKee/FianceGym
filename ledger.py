"""Atomic, forward-only simulated execution. No brokerage access."""
import json
from datetime import datetime, timedelta
from market import BJ, UNIVERSE, rates, valid
from hkex_calendar import HK, session, is_completed_close


def initial():
    return dict(cash=500000, peak=500000, positions={}, pending={}, fills=[], log=[])


def evidence(code, feed, now):
    today = datetime.fromtimestamp(now,BJ).date()
    ids = {k for k,a in feed['assets'].items() if a['code'].upper().strip() == code}
    return [r for r in feed['reports'] if ids.intersection(r['related']) and
            str(today-timedelta(days=13)) <= r['date'] <= str(today)]


def decision(reports, quote, held):
    if not quote.get('mean') or not valid(quote.get('volume')):
        return '观望','缺少成交量或 20 日价格'
    ratio = quote['price']/quote['mean']
    if held:
        if ratio < .92:
            return '卖出','收盘低于前 20 日均价超过 8%，风险退出'
        return '持有','风险退出条件未触发，不重复加仓'
    if len({r['date'] for r in reports[:2]}) < 2:
        return '观望','近 14 天缺少两个不同日期的关联报告'
    if not all(r.get('direction') in ('正向','利好','积极','正面') and r['signals'] for r in reports[:2]):
        return '观望','最近两份报告方向未一致偏正或缺少验证信号'
    if not 1 <= ratio <= 1.05:
        return '观望','仅在前 20 日均价至其上方 5% 内试仓'
    return '买入','两期关联报告偏正，价格在试仓区间；跌破均价 8% 风险退出'


def execute(book, code, side, price, fx, nav, now):
    positions, fills = book['positions'], book['fills']
    if sum(f['time'] > now-86400 for f in fills) >= 5:
        return '24 小时已成交 5 笔'
    lot, cap = UNIVERSE[code][-2:]
    unit = price*fx
    if side == '买入':
        if code in positions or nav <= book['peak']*.94:
            return '重复持仓或回撤超限'
        if any(f['code']==code and now-f['time']<30*86400 for f in fills):
            return '30 天冷静期'
        qty = int(nav*cap*.99/(unit*lot))*lot
        if not qty or book['cash']-qty*unit*1.002 < nav*.30:
            return '不足一手或现金储备不足'
    else:
        qty = -positions[code]['qty']
    fee = round(abs(qty)*unit*.002,2)
    book['cash'] = round(book['cash']-qty*unit-fee,2)
    if qty>0:
        positions[code] = dict(qty=qty,time=now)
    else:
        del positions[code]
    fills.append(dict(time=now,code=code,price=price,qty=qty,fx=fx,fee=fee,order=book['pending'][code]))
    return '已模拟成交'


def advance(b, quotes, failures, feed, now, *, quotes_only=False):
    fx = rates(quotes,now)
    positions = b['positions']
    def available(code):
        q = quotes.get(code)
        return (q and 0 <= now-q['stamp'] < 86400 and UNIVERSE[code][1] in fx
                and not any(t >= positions.get(code,{}).get('time', now+1) for t in q['splits']))
    def equity():
        if not all(available(c) for c in positions):
            return None
        return round(b['cash']+sum(p['qty']*quotes[c]['price']*fx[UNIVERSE[c][1]]
                                    for c,p in positions.items()),2)
    nav = equity()
    if nav and not quotes_only:
        b['peak'] = max(nav,b['peak'])
    rows = []
    for code in sorted(UNIVERSE,key=lambda c:c not in positions):
        q = quotes.get(code,{})
        currency = UNIVERSE[code][1]
        reports = evidence(code,feed,now)[:2]
        row = dict(code=code,currency=currency,quote=q,action='观望',sources=reports)
        if q:
            row['phase'] = ('过期' if now-q['stamp'] >= 86400 else
                            '收盘已确认' if q['complete'] else '收盘未确认')
            if currency in fx:
                row['cny'] = q['price']*fx[currency]
            if q['complete'] and feed.get('ready'):
                row['assessment'] = decision(reports,q,code in positions)[1]
        study = feed.get('studies',{}).get(code,{})
        row['study'] = {k:v for k,v in study.items() if k!='news'}
        rows.append(row)
        if quotes_only:
            previous = next((r for r in b['log'] if r['code']==code), None)
            if previous:
                row.update(action=previous['action'], reason=previous['reason'])
            else:
                row.update(action='待评估', reason='本轮仅更新行情')
            continue
        pending = b['pending'].get(code)
        if pending and now-pending['time'] > 4*86400:
            del b['pending'][code]
            pending = None
        hk_session = session(datetime.fromtimestamp(now, HK).date()) if code == '00700' else None
        if hk_session == 'unknown':
            row['reason'] = '港股交易日历未覆盖，暂停评估'
        elif hk_session == 'closed':
            row['reason'] = '港股休市，等待下一交易日'
        elif not available(code) or not nav:
            row['reason'] = '报价或汇率缺失、过期，或持仓需核对拆股'
        elif now-q['stamp']>6*3600:
            row['reason'] = '已过收盘评估窗口，等待下一交易日'
        elif not q['complete'] or (hk_session and (
                datetime.fromtimestamp(q['stamp'], HK).date() != datetime.fromtimestamp(now, HK).date()
                or not is_completed_close(q['stamp'], now))):
            row['reason'] = '等待新收盘数据'
        elif not feed.get('ready'):
            row['reason'] = '等待投研库同步'
        elif not valid(q['previous']) or abs(q['price']/q['previous']-1)>.095:
            row['reason'] = '价格异常或接近涨跌停，暂停'
        else:
            side, reason = decision(reports,q,code in positions)
            if side == '买入' and study.get('result',{}).get('view') != '支持':
                side, reason = '观望','当日独立研究未支持买入，暂停试仓'
            row.update(action=side,reason=reason)
            if pending and pending['day'] != q['day'] and q['stamp']>pending['time']:
                if side==pending['side'] and valid(q['volume']):
                    row['reason'] = execute(b,code,side,q['price'],fx[currency],equity(),now)
                    row['action'] = side if row['reason']=='已模拟成交' else '拦截'
                else:
                    row.update(action='撤销',reason='新收盘数据未确认原条件')
                del b['pending'][code]
            elif side in ('买入','卖出'):
                b['pending'].setdefault(code,dict(time=now,day=q['day'],side=side,reason=reason,sources=reports,study=row["study"]))
                row['action'] = '等待下一收盘确认 · '+side
    day = str(datetime.fromtimestamp(now,BJ).date())
    if not quotes_only:
        for row in rows:
            entry = dict(day=day,**row)
            previous = next((r for r in b['log'] if r['code']==row['code']), None)
            if entry != previous:
                b['log'].insert(0,entry)
    b.update(news={k:c.get("news") for k,c in feed.get("studies",{}).items()},rows=rows,fx=fx,errors=failures,updated=now,nav=equity(),
             fxQuotes={k:quotes[k] for k in ('USD','HKD','HKDCNY') if k in quotes})


def update(db,quotes,failures,feed,now):
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS paper(id INTEGER PRIMARY KEY, body TEXT)')
        data = db.execute('SELECT body FROM paper WHERE id=1').fetchone()
        b = json.loads(data[0]) if data else initial()
        if b.get('updated',0)>=now:
            return b
        advance(b,quotes,failures,feed,now)
        db.execute('INSERT OR REPLACE INTO paper VALUES(1,?)',(json.dumps(b,ensure_ascii=False,allow_nan=False),))
        return b
