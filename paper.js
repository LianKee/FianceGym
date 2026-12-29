function sourceLink(body,label,url){
  if(!/^https:\/\//i.test(url)) return
  const a=element(element(body,'p',''),'a',label,'green')
  a.href=url
  a.rel='noopener noreferrer'
  a.target='_blank'
  a.style.overflowWrap='anywhere'
}
const paper = document.querySelector('#paper')
const stamp=t=>t?new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'}):'—'
function showBook(b){
  paper.replaceChildren()
  const top=element(paper,'div','','row top')
  element(top,'h1','模拟账户')
  element(top,'span',b.status||('更新于 '+stamp(b.updated)+' 北京时间'),'chip')
  if(!b.rows) return
  const h=b.health||{}
  element(paper,'p','联网研究 · '+(h.studies?('Dot 研究 '+h.studies+' 份'):'暂无当日结构化研究，暂停新增买入')+
    '　新闻线索 '+(h.news||0)+' 条　下次同步 '+stamp(h.next)+(h.state==='degraded'?' · 部分数据异常':''),
    h.studies?'muted':'chip gold')
  const stats=element(paper,'div','','stats')
  for(const [title,value] of [['总资产',b.nav?money(b.nav):'估值暂停'],['现金',money(b.cash)],
    ['持仓标的',Object.keys(b.positions).length],['近 24 小时成交',b.fills.filter(f=>f.time>Date.now()/1000-86400).length+' / 5']]){
    const box=element(stats,'article','')
    element(box,'small',title)
    element(box,'div',value,'num')
  }
  const box=element(paper,'article','')
  element(box,'h2','市场与决策 · Yahoo Finance 延迟报价')
  if(Object.keys(b.errors).length || !b.fx.HKD || !b.fx.USD)
    element(box,'p','部分行情或汇率不可用，相关交易暂停。','chip gold')
  element(box,'p',['USD','HKD'].map(c=>c+'/CNY  '+(b.fx[c]?.toFixed(5)||'—')).join('　'))
  element(box,'small','美元兑人民币 '+stamp(b.fxQuotes.USD?.stamp)+'　美元兑港元 '+stamp(b.fxQuotes.HKD?.stamp)+' · 港元兑人民币按交叉汇率折算')
  if(b.fxQuotes.HKDCNY){
    element(box,'p','港元直接报价 '+b.fxQuotes.HKDCNY.price.toFixed(5)+' · '+stamp(b.fxQuotes.HKDCNY.stamp)+(b.fx.HKD?' · 交叉核对通过':' · 核对未通过，暂停港股'),'muted')
  }
  for(const r of b.rows){
    const item=element(box,'details','')
    const head=element(item,'summary','','row')
    element(head,'b',r.code+'　'+(r.quote.price?.toFixed(3)||'—')+' '+r.currency)
    element(head,'small',(r.phase||'无报价')+' · '+stamp(r.quote.stamp))
    element(head,'span',r.action,'chip')
    const body=element(item,'div','','body')
    element(body,'p',r.reason)
    if(r.cny) element(body,'p','折合人民币 '+r.cny.toFixed(3)+' 元 / 股或份')
    if(r.assessment && r.assessment!==r.reason) element(body,'p','规则检查 · '+r.assessment)
    if(r.quote.mean) element(body,'p','前 20 日均价 '+r.quote.mean.toFixed(3))
    if(b.positions[r.code]) element(body,'p','持有 '+b.positions[r.code].qty+' 股 / 份')
    for(const s of r.sources) element(body,'p',s.title+' · '+s.direction+' · 待验证 '+s.signals)
    const card=r.study||{}
    element(body,'h3','独立研究 · '+(card.status||'暂无结果'))
    if(card.result){
      const result=card.result
      element(body,'b',result.view+' · '+result.conclusion)
      for(const [title,key] of [['事实','fact'],['反证','risk'],['失效条件','trigger']])
        element(body,'p',title+' · '+result[key])
      result.links.forEach((url,i)=>sourceLink(body,(i+1)+' · '+new URL(url).hostname,url))
    }
    element(body,'h3','新闻线索 · 仅标题')
    const headlines=b.news?.[r.code]
    if(!headlines?.length) element(body,'p',headlines?'近七天未匹配':'新闻暂不可用')
    for(const n of headlines||[]) sourceLink(body,stamp(n.time)+' · '+n.publisher+' · '+n.title,n.url)
    if(!r.sources.length) element(body,'small','暂无近期关联报告')
  }
  const history=element(box,'details','')
  element(history,'summary','模拟成交记录 · '+b.fills.length)
  for(const f of [...b.fills].reverse()){
    element(history,'p',stamp(f.time)+' '+f.code+' '+f.qty+' × '+f.price+' · 汇率 '+f.fx.toFixed(5)+' · 成本 '+money(f.fee)+' · '+f.order.reason)
  }
  const log=element(box,'details','')
  element(log,'summary','近期判断记录')
  for(const r of b.log) element(log,'p',r.day+' '+r.code+' · '+r.action+' · '+r.reason)
  element(box,'small','关联报告方向与均价规则 · 下一有效收盘确认 · 单边成本 0.2% · 无券商连接')
}
async function refreshBook(){
  try{
    const res=await fetch('/paper.json')
    if(!res.ok) throw Error()
    const book=await res.json()
    showBook(book)
    if(!book.rows) setTimeout(refreshBook,5000)
  } catch{paper.textContent='模拟账户服务不可用。请使用 research.py 启动。'}
}
refreshBook()
setInterval(refreshBook,300000)
