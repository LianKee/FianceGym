let day=33,tab=0
const money=n=>'¥'+n.toLocaleString('zh-CN',{maximumFractionDigits:2,minimumFractionDigits:2})
const pct=n=>(100*n).toFixed(2)+'%'
const colors=['#098978','#5479c7','#e9ac54','#9475bb','#dce5ec']
function chart(h){
 const values=h.flatMap(p=>[p.balance,p.benchmark])
 const low=Math.min(...values)-500,high=Math.max(...values)+500
 const y=v=>207-180*(v-low)/(high-low)
 const path=k=>h.map((p,i)=>(i?'L':'M')+(65+605*i/(h.length-1||1))+','+y(p[k])).join(' ')
 return `<svg class="chart" viewBox="0 0 680 226"><defs><linearGradient id="fade" x2="0" y2="1"><stop stop-color="#0a987f" stop-opacity=".19"/><stop offset="1" stop-color="#0a987f" stop-opacity="0"/></linearGradient></defs>
 ${[0,.25,.5,.75,1].map(t=>`<path stroke="#e5ebef" d="M65 ${27+180*t}h605"/><text x="0" y="${32+180*t}" fill="#77869a" font-size="13">${pct((high-t*(high-low))/500000-1)}</text>`).join('')}
 <path fill="url(#fade)" d="${path('balance')} L670 207 H65 Z"/>
 <path fill="none" stroke="#94a4bc" stroke-width="2" stroke-dasharray="6 5" d="${path('benchmark')}"/>
 <path fill="none" stroke="#008473" stroke-width="3" d="${path('balance')}"/>
 <circle cx="${day?670:65}" cy="${y(h.at(-1).balance)}" r="5" fill="#008473"/></svg>`
}
function render(){
 const {history,orders,cash,units,dd}=replay(day)
 const {balance,benchmark,fills}=history.at(-1)
 const weights=units.map((n,i)=>n*quote(i,day).value/balance).concat(cash/balance)
 let pos=0
 const gradient=weights.map((w,i)=>colors[i]+' '+pos+'% '+(pos+=100*w)+'%').join(',')
 const delta=balance-500000
 const entries=tab===0?ideas.filter(x=>x[0]<=day).reverse():orders.map(o=>o.idea)
 const rows=entries.map((idea,j)=>{
  const [d,i,n,title,reason,stop]=idea
  const o=orders.find(x=>x.idea===idea)
  const label=!n?'观望':o?.blocked?'拦截':!o?'待成交':n>0?'买入':'卖出'
  return `<details ${j?'':'open'}><summary class="row"><small>D${tab?o.d:d}</small><span class="chip ${n>0?'':'gold'}">${label}</span><span>${assets[i][0]} · ${assets[i][1]}</span><b>${title}</b></summary><div class="body"><small>判断依据 · 情景假设</small><p>${reason}</p><small>重新评估条件</small><p>${stop}</p>${n?`计划 ${n>0?'买入':'卖出'} ${Math.abs(n)} 份 / 股　${o&&!o.blocked?`D${o.d} 成交价 ${o.price} ${['CNY','USD','HKD','USD'][i]} · 成本 ${money(o.fee)}`:label}`:'无订单'}</div></details>`
 }).join('')
 document.querySelector('main').innerHTML=`
 <div class="row top"><div><h1>投资组合</h1><small>稳健策略 01　/　模拟第 ${day} 日　/　初始资金 ¥500,000</small></div>
 <div class="row"><button onclick="day=0;render()">回到起点</button><button class="primary" onclick="day++;render()" ${day>=60?'disabled':''}>下一交易日　→</button></div></div>
 <div class="stats">${[['总资产',money(balance),'现金 '+money(cash)],['累计收益率',(delta>0?'+':'')+pct(delta/500000),money(delta)],['最大回撤',pct(dd),'回撤 6% 暂停买入'],['今日成交',fills+' / 5','跨市场合计 · 允许空仓']].map(([name,v,desc],i)=>`<article><small>${name}</small><div class="num ${i===1?delta>=0?'green':'red':''}">${v}</div><small>${desc}</small></article>`).join('')}</div>
 <div class="grid"><article><h2>累计收益走势</h2><div class="row"><span class="green">━ 组合　${pct(delta/500000)}</span><small>┄ 对照组合　${pct(benchmark/500000-1)}</small></div>${chart(history)}
 <input aria-label="回放至交易日" type="range" min="0" max="60" value="${day}" onchange="day=+this.value;render()"><div class="row"><small>D0</small><small>拖动回放 · D${day}</small><small>D60</small></div></article>
 <article><h2>资产分布</h2><div class="ring" style="background:conic-gradient(${gradient})"><div class="hole"><small>投资仓位</small><b class="num">${pct(1-cash/balance)}</b></div></div>
 ${weights.map((w,i)=>`<div class="row line"><span><i class="dot" style="background:${colors[i]}"></i>${assets[i]?.[0]||'人民币现金'}</span><b>${pct(w)}</b></div>`).join('')}</article></div>
 <article><nav>${['决策日志','交易记录','当前持仓','策略规则'].map((t,i)=>`<button class="${tab===i?'active':''}" onclick="tab=${i};render()">${t}</button>`).join('')}</nav>
 ${tab<2?rows||'本期暂无记录':tab===2?`<div style="overflow:auto"><table><tr><th>市场</th><th>标的</th><th>数量</th><th>折合市值</th></tr>${units.map((n,i)=>n?`<tr><td>${assets[i][2]}</td><td>${assets[i][0]}</td><td>${n}</td><td>${money(weights[i]*balance)}</td></tr>`:'').join('')}</table></div>`:
 `<p>仅限示例清单内的港美股及内地基金。只做多，买入时现金至少 30%，单只股票上限 8%，单只宽基上限 25%。市值变动可使仓位被动超限。</p>
 <p>预设判断在下一模拟日按当日虚构报价成交，单边成本 0.2%。固定汇率为每美元 7.2 元、每港元 0.92 元。未包含分红及实际交易日历。</p>
 <p>对照组合在 D0 配置两只宽基各 25%，现金 50%，持有不动，未计成本。仅用于演示对照方法。</p>`}</article>
 <div class="foot muted">所有事件、价格和判断均为教学示例。无实时数据，无真实委托。</div>`
}
render()
