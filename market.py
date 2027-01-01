"""Delayed market snapshots. Only reviewed symbols may enter the paper ledger."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlencode
import math
import json
import sys
from hkex_calendar import is_completed_close

BJ = timezone(timedelta(hours=8))
# ticker, currency, price timezone, close hour, lot, maximum initial allocation
UNIVERSE = {
    'DRAM': ('DRAM','USD','America/New_York',16,1,.04),
    'MSFT': ('MSFT','USD','America/New_York',16,1,.06),
    'VOO': ('VOO','USD','America/New_York',16,1,.15),
    '00700': ('0700.HK','HKD','Asia/Hong_Kong',16,100,.08),
    '510300': ('510300.SS','CNY','Asia/Shanghai',15,100,.15),
}
FX = {'USD': ('CNY=X','CNY'), 'HKD': ('HKD=X','HKD'), 'HKDCNY': ('HKDCNY=X','CNY')}
HOSTS = ['query1.finance.yahoo.com','query2.finance.yahoo.com']


def valid(x):
    return type(x) in (float,int) and math.isfinite(x) and x > 0


def parse(data, symbol, currency, now):
    chart = data['chart']['result'][0]
    meta = chart['meta']
    if meta['symbol'] != symbol or meta['currency'] != currency:
        raise ValueError('symbol or currency mismatch')
    stamp, price = meta['regularMarketTime'], meta['regularMarketPrice']
    if not valid(price) or not valid(stamp) or stamp > now:
        raise ValueError('bad tick')
    result = dict(price=price, stamp=stamp, currency=currency, symbol=symbol)
    if symbol.endswith('=X'):
        return result
    _, _, tz, hour, *_ = next(a for a in UNIVERSE.values() if a[0]==symbol)
    local = datetime.fromtimestamp(stamp,ZoneInfo(tz))
    close = local.replace(hour=hour,minute=0,second=0,microsecond=0)
    # Only assess completed sessions, allowing a reporting lag.
    complete = (is_completed_close(stamp, now) if tz == 'Asia/Hong_Kong' else
                abs(stamp-close.timestamp()) <= 15*60 and now >= close.timestamp()+1800)
    q = chart['indicators']['quote'][0]
    last_day = datetime.fromtimestamp(chart['timestamp'][-1], ZoneInfo(tz)).date()
    if complete and (last_day != local.date() or not valid(q['close'][-1])
                     or not math.isclose(q['close'][-1], price, rel_tol=.001)):
        raise ValueError('inconsistent close')
    history = [p for t,p in zip(chart['timestamp'],q['close'])
               if valid(p) and datetime.fromtimestamp(t,ZoneInfo(tz)).date()<local.date()]
    result.update(complete=complete, day=str(local.date()), volume=q['volume'][-1],
                  mean=sum(history[-20:])/20 if len(history)>=20 else None,
                  previous=history[-1] if history else None,
                  splits=[e['date'] for e in chart.get('events',{}).get('splits',{}).values()])
    return result


def _market_error(exc):
    # Never print raw response bodies, URL parameters, or unexpected exception text.
    reason = str(exc) if type(exc) is ValueError else ''
    if reason in ('symbol or currency mismatch', 'bad tick', 'inconsistent close'):
        return reason
    status = getattr(exc, 'code', None)
    return f'HTTP {status}' if type(status) is int else type(exc).__name__


def snapshot():
    quotes, failures = {}, {}
    for key,(symbol,ccy,*_) in {**UNIVERSE,**FX}.items():
        attempts = [(host, '3mo') for host in HOSTS]
        for host, duration in attempts:
            url = 'https://'+host+'/v8/finance/chart/'+symbol+'?'+urlencode(
                dict(interval='1d',range=duration,events='splits,div'))
            try:
                with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=8) as res:
                    quotes[key] = parse(json.load(res),symbol,ccy,datetime.now(timezone.utc).timestamp())
                break
            except Exception as exc:
                error = _market_error(exc)
                print(f'Market {key} {host} {duration}: {error}', file=sys.stderr)
                # Yahoo can temporarily return a null daily close while the
                # metadata price is present. Retry a different chart range
                # once, but demand the same independent daily-close check.
                if error == 'inconsistent close' and len(attempts) == len(HOSTS):
                    attempts.append((HOSTS[0], '6mo'))
        if key not in quotes:
            failures[key] = error
    return quotes, failures


def rates(q, now):
    result = {'CNY':1}
    usd, hkd = q.get('USD'), q.get('HKD')
    if usd and 0 <= now-usd['stamp'] < 6*3600 and 4 < usd['price'] < 10:
        result['USD'] = usd['price']
        if (hkd and 0 <= now-hkd['stamp'] < 6*3600 and
            abs(usd['stamp']-hkd['stamp'])<3600 and 7 < hkd['price'] < 9):
            cross = usd['price']/hkd['price']
            direct = q.get('HKDCNY')
            if (direct and 0 <= now-direct['stamp'] < 6*3600
                    and abs(direct['stamp']-usd['stamp']) < 3600
                    and abs(direct['price']/cross-1) <= .005):
                result['HKD'] = cross
    return result
