"""Static public portfolio views. No browser credentials or third-party requests."""
from datetime import datetime
from html import escape
from market import BJ
import json
from analyst import NAMES
from tokenplan import render


def money(value):
    return '暂停估值' if value is None else f'¥{value:,.2f}'


def overview(book, history, stamp):
    nav = book['nav']
    gain = '—' if nav is None else f'{nav/500000-1:+.2%}'
    points = [(day,row['nav']) for day,row in history.items() if row['nav'] is not None]
    bottom = min([500000]+[n for _,n in points])
    top = max([500000]+[n for _,n in points])
    def y(n):
        return 221 if top==bottom else 266-92*(n-bottom)/(top-bottom)
    xy = [(32+696*i/max(1,len(points)-1),y(n)) for i,(_,n) in enumerate(points)]
    path = ' '.join(f'{x},{v}' for x,v in xy)
    chart = f'<polyline fill="none" stroke="#5ee5bb" stroke-width="3" points="{path}"/>' if xy else ''
    if xy:
        x,v=xy[-1]
        chart += f'<circle cx="{x}" cy="{v}" r="5" fill="#5ee5bb"/>'
    if len(xy)<2:
        chart += '<text x="380" y="206" text-anchor="middle">累积两日有效净值后显示走势</text>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 320" width="760" height="320" font-family="sans-serif" font-size="16" fill="#b4cad8">
<rect width="760" height="320" rx="18" fill="#10283e"/>
<text x="30" y="41" font-size="21" fill="#69e7c8" font-weight="bold">FianceGym　模拟账户</text>
<text x="730" y="41" text-anchor="end">北京时间 {stamp:%Y-%m-%d %H:%M}</text>
<text x="30" y="86">总资产 · CNY</text><text x="330" y="86">累计收益率</text><text x="525" y="86">可用现金</text>
<g fill="white" font-size="28" font-weight="bold"><text x="30" y="124">{money(nav)}</text>
<text x="330" y="124">{gain}</text><text x="525" y="124">{money(book['cash'])}</text></g>
<path d="M32 {y(500000)} H728" stroke="#60829c" stroke-dasharray="5 5"/>
{chart}
<text x="30" y="300">{points[0][0] if points else '—'}</text>
<text x="380" y="300" text-anchor="middle">虚线为初始资金 50 万元</text>
<text x="730" y="300" text-anchor="end">{points[-1][0] if len(points)>1 else ''}</text></svg>"""


def write_dashboard(folder,book,history,stamp,mode):
    extra = ''
    path = folder/'public-research.json'
    if path.is_file():
        try:
            extra = render(json.loads(path.read_text()))
        except (ValueError, TypeError, KeyError, OSError, OverflowError):
            extra = '<p>独立研究暂不可用</p>'
    svg=overview(book,history,stamp)
    (folder/'overview.svg').write_text(svg)
    cards=[]
    for row in book['rows']:
        code=row['code']
        q=row['quote']
        price=q.get('price')
        mean=q.get('mean')
        difference=f'{price/mean-1:+.2%}' if price is not None and mean else '—'
        prev=q.get('previous')
        change=f'{price/prev-1:+.2%}' if price is not None and prev else '—'
        qty=book['positions'].get(code,{}).get('qty',0)
        view=row['study'].get('result',{}).get('view','待补充')
        quote_text=f"{price} {row['currency']}　{change}" if price is not None else '行情不可用'
        quote_time=f"报价时间 {datetime.fromtimestamp(q['stamp'],BJ):%m-%d %H:%M} 北京时间" if 'stamp' in q else '未取得有效报价'
        cards.append(f"""<details><summary><strong>{code}　{escape(NAMES[code])}</strong>
<span>{quote_text}</span><b>{escape(row['action'])}</b></summary>
<p>{escape(row['reason'])}</p>
<p>当日研究 {escape(view)}　·　持仓 {qty}　·　偏离前 20 日均价 {difference}</p>
<small>{quote_time}</small></details>""")
    fills=''.join(f"<p>{datetime.fromtimestamp(f['time'],BJ):%m-%d %H:%M}　{f['code']}　{f['qty']} × {f['price']}　成本 {money(f['fee'])}</p>" for f in reversed(book['fills']))
    days=''.join(f"<p>{d}　总资产 {money(v['nav'])}　现金 {money(v['cash'])}</p>" for d,v in reversed(list(history.items())))
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>FianceGym · 投资模拟账户</title>
<style>
body{background:#f2f6f8;color:#183049;font:15px/1.7 system-ui,sans-serif;margin:24px auto;padding:0 14px;max-width:800px}
svg{width:100%;height:auto}summary{display:flex;align-items:center;gap:10px;flex-wrap:wrap;cursor:pointer}
strong{flex:1;min-width:190px}summary:after{content:'＋'}details[open] summary:after{content:'−'}
details{background:white;padding:16px;margin:9px 0;border-radius:12px}b,a{color:#006e62}small{color:#50677c}
section{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0}
section div{border:1px solid #dce5eb;border-radius:12px;background:white;color:#526675;padding:12px 15px;font-size:13px}
section strong{display:block;color:#10283e;min-width:0;font-size:22px}
summary b{font-size:13px;background:#e4f5f0;padding:2px 10px;border-radius:12px}
details[open]{box-shadow:inset 3px 0 #168773}details p{font-size:14px;overflow-wrap:anywhere}
h2{font-size:19px;margin:22px 0 8px}@media(max-width:520px){strong{min-width:100%}}
</style>"""
    today = sum(datetime.fromtimestamp(f['time'],BJ).date()==stamp.date() for f in book['fills'])
    allocation = f"{1-book['cash']/book['nav']:.1%}" if book['nav'] else '—'
    html+=svg+f"""<section>
<div>投资仓位<strong>{allocation}</strong></div><div>持仓标的<strong>{len(book['positions'])}</strong></div>
<div>今日成交<strong>{today} / 5</strong></div></section><p>{escape(mode)}　·　定时更新 · 延迟行情　<a href="https://github.com/LianKee/FianceGym/blob/paper-state/README.md">查看账本 ↗</a></p>
<h2>市场与决策</h2><small>涨跌幅相对前收盘价，点击标的查看报价时间和最近判断。仅供学习，所有交易均为模拟。</small>
{''.join(cards)}{extra}<h2>交易记录</h2>{fills or '暂无成交'}
<details><summary>每日净值</summary>{days}</details><small>北京时间每小时第 17 分钟刷新行情，工作日 09:52、21:52、22:52 加更。09:17、17:17、21:17 评估交易。行情与发布可能延迟。
<a href="https://github.com/LianKee/FianceGym/actions/workflows/trial.yml">运行状态 ↗</a></small></html>"""
    (folder/'dashboard.html').write_text(html)
