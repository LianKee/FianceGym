// Fictional sessions. Each proposal can only fill in the following session.
const assets = [
 ['沪深300 ETF','510300','内地基金',4,1,100,0.25],
 ['标普500 ETF','VOO','美股',500,7.2,1,0.25],
 ['腾讯控股','00700','港股',400,.92,100,0.08],
 ['微软','MSFT','美股',420,7.2,1,0.08]
]
const ideas = [
 [0,0,20000,'用宽基分散单一行业风险','假设制造业新订单连续两期回升，盈利修复有望扩散。先配置约 16%，保留加仓空间。','新订单连续两期跌回收缩区间'],
 [2,1,20,'分散区域风险','假设美国企业盈利上修的行业增多。选宽基降低单一科技股对组合的影响，仍需承担美元汇率风险。','盈利上修覆盖面连续两期收窄'],
 [5,2,100,'广告业务改善，试建一手','假设广告收入和经营现金流同步改善。回购有助于每股收益，但一手已接近仓位上限。','现金流转弱且资本开支继续上升'],
 [9,3,0,'云服务增长，暂不追价','假设云收入增速提高，但算力投入消耗新增现金流。等待现金回报改善。','自由现金流连续两季改善后重评'],
 [13,3,6,'小仓位验证云业务回报','假设新财报显示两季现金流改善，云业务利润率企稳。考虑宽基已有重叠敞口，仅配置约 4%。','云业务利润率连续两季下降'],
 [23,2,-100,'现金流走弱，退出试验仓','假设新披露的经营现金流下降且资本开支增长。原先的买入条件失效，不以股价反弹为继续持有的依据。','现金流与广告增长重新同步后再评估'],
 [32,0,0,'订单数据分化，维持仓位','假设新订单单月跌入收缩区间。尚未达到连续两期的退出条件，暂停加仓。','下期仍收缩则重新估算风险'],
 [40,0,-10000,'下调国内权益敞口','假设订单连续两期收缩，盈利修复逻辑减弱。先减半，保留分散配置。','盈利预期继续下修则复查剩余仓位']
]
function quote(i,d){
 const [, , ,base,fx]=assets[i]
 const price=+(base*(1+d*[.001,.002,-.0005,.0015][i]+.026*Math.sin(d*.41+i)+.012*Math.sin(d*1.89+i)-.046*Math.exp(-((d-17)**2)/6))).toFixed(i?2:3)
 return {price,value:price*fx}
}
function replay(end,plan=ideas){
 let cash=500000, units=assets.map(()=>0),peak=cash,dd=0
 const history=[],orders=[]
 const nav=d=>units.reduce((sum,n,i)=>sum+n*quote(i,d).value,cash)
 for(let d=0;d<=end;d++){
  let fills=0
  for(const idea of plan.filter(x=>x[0]===d-1 && x[2])){
   const [,i,n]=idea
   const {price,value}=quote(i,d)
   const fee=Math.abs(n*value)*.002
   const after=cash-n*value-fee
   const total=nav(d)-fee
   if(fills>=5 || !Number.isInteger(n/assets[i][5]) || units[i]+n<0 ||
      (n>0 && (after<total*.3 || (units[i]+n)*value>total*assets[i][6] || nav(d)<=peak*.94))){
     orders.unshift({idea,d,blocked:true})
     continue
   }
   units[i]+=n
   cash=after
   fills++
   orders.unshift({idea,d,price,fee})
  }
  const balance=nav(d)
  peak=Math.max(peak,balance)
  dd=Math.min(dd,balance/peak-1)
  history.push({balance,benchmark:500000*(.5+.25*quote(0,d).value/quote(0,0).value+.25*quote(1,d).value/quote(1,0).value),fills})
 }
 return {history,orders,cash,units,dd}
}
if(typeof module!=='undefined') module.exports={replay,ideas}
