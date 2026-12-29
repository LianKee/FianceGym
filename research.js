const panel = document.querySelector('#research')
function element(parent, tag, text, css=''){
  const el = document.createElement(tag)
  el.textContent = text
  el.className = css
  parent.append(el)
  return el
}
function showResearch({reports, assets, state}){
  panel.hidden = false
  panel.replaceChildren()
  const header = element(panel,'div','','row top')
  element(header,'h1','Dot 投研库')
  element(header,'small','Notion 只读同步 · '+state)
  const box = element(panel,'article','')
  const filters = element(box,'nav','')
  const list = element(box,'section','')
  function card(item, caption, open){
    const details = element(list,'details','')
    details.open = open
    const heading = element(details,'summary','','row')
    element(heading,'span',caption,'chip')
    element(heading,'b',item.title)
    const body = element(details,'div','','body')
    if(item.topics) element(body,'small',item.topics.join('　/　'))
    element(body,'p',(item.code?'主要风险 · ':'')+item.summary)
    element(body,'b',item.code?'关键观察指标':'待验证信号','green')
    element(body,'p',item.signals || '暂无记录')
    for(const id of item.related || []){
      if(assets[id]) element(body,'p','关联研究 · '+assets[id].title)
    }
    if(/^https:\/\/(www\.|app\.)?notion\.(so|com)\//.test(item.url)){
      const a=element(body,'a','在 Notion 查看原文 ↗','green')
      a.href=item.url
      a.target='_blank'
      a.rel='noopener noreferrer'
    }
  }
  const topics = element(filters,'select','')
  topics.setAttribute('aria-label','研究主题')
  topics.add(new Option('全部主题',''))
  for(const title of new Set(reports.flatMap(r=>r.topics))) topics.add(new Option(title,title))
  let current
  for(const label of ['全部报告',...new Set(reports.map(r=>r.kind)),'投资标的']){
    const btn=element(filters,'button',label)
    btn.onclick=()=>{
      current?.classList.remove('active')
      current=btn
      btn.classList.add('active')
      list.replaceChildren()
      topics.hidden=label==='投资标的'
      if(topics.hidden) Object.values(assets).forEach((a,i)=>card(a,a.code,i===0))
      else reports.filter(r=>(label==='全部报告'||r.kind===label)&&(!topics.value||r.topics.includes(topics.value)))
        .forEach((r,i)=>card(r,r.kind,i===0))
      if(!list.childElementCount) element(list,'small','暂无匹配记录')
    }
    if(!current) btn.click()
  }
  topics.onchange=()=>current.click()
  element(box,'small','仅展示研究资料。关联标的可进入规则评估，报告不直接触发成交。')
}
async function loadResearch(){
  const res=await fetch('/research.json')
  if(!res.ok) return
  const result=await res.json()
  showResearch(result)
  if(result.state==='正在同步') setTimeout(loadResearch,4000)
}
loadResearch().catch(()=>{panel.hidden=false;panel.textContent='投研库暂时无法连接'})
