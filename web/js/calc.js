/* 공통 계산(브라우저·테스트 공용). 화면 어디서나 같은 산식을 쓴다. pipeline/scan/calc.py 와 같은 정의 */
export const ret=(end,start)=>(end/start-1)*100;
export const excess=(target,bench)=>target-bench;
export const rsIndex=(t1,b1,t0,b0)=>100*(t1/b1)/(t0/b0);
/* 여러 시계열을 공통 관측일로 맞춘다. 각 시계열 {d:[날짜],v:[값]}.
   한 시장이 쉬는 날은 버린다. shift=1 이면 미국 값을 한국 다음 거래일에 대응시켜(전날 종가) 미래 종가를 당겨 쓰지 않는다 */
export function align(list,from,to){
  const maps=list.map(s=>{const m=new Map();s.d.forEach((d,i)=>{if(s.v[i]!=null)m.set(d,s.v[i])});return m});
  let days=[...maps[0].keys()];
  const lagged=list.map((s,i)=>i>0&&!!s.lag);
  const get=(i,d)=>{if(!lagged[i])return maps[i].get(d);const a=list[i].d;let lo=0,hi=a.length-1,k=-1;while(lo<=hi){const m=(lo+hi)>>1;if(a[m]<d){k=m;lo=m+1}else hi=m-1}while(k>=0&&list[i].v[k]==null)k--;return k>=0&&(Date.parse(d)-Date.parse(a[k]))<=8*864e5?list[i].v[k]:undefined};
  days=days.filter(d=>(!from||d>=from)&&(!to||d<=to)&&list.every((_,i)=>get(i,d)!=null)).sort();
  return {days,vals:list.map((_,i)=>days.map(d=>get(i,d)))}
}
export const toIndex=v=>v.map(x=>100*x/v[0]);
export const toRet=v=>v.map(x=>ret(x,v[0]));
export const toExcess=(v,b)=>v.map((x,i)=>excess(ret(x,v[0]),ret(b[i],b[0])));
export const toRs=(v,b)=>v.map((x,i)=>rsIndex(x,b[i],v[0],b[0]));
/* n거래일 수익률: 마지막 값과 n개 앞 값 */
export const back=(v,n)=>v.length>n&&v.at(-1)!=null&&v.at(-1-n)!=null?ret(v.at(-1),v.at(-1-n)):null;
/* Leadership Score 다시 계산(사용자 가중치). det: {변수:[원자료,백분위]} */
export function rescore(det,model,w={}){
  let sum=0,full=0,cov=0;const comps=[];
  for(const m of model){const pts=+(w[m.key]??m.pts);let n=0,d=0,all=0;for(const v of m.vars){const ww=+(w[m.key+'.'+v.k]??v.w),p=det[v.k]?.[1];all+=ww;if(p!=null){n+=p*ww;d+=ww}}
    const c=d>0?n/d*pts/100:null;comps.push(c);if(c!=null){sum+=c;full+=pts}cov+=all?d/all*pts:0}
  const tot=model.reduce((a,m)=>a+ +(w[m.key]??m.pts),0);
  return {score:full?sum/full*100:null,comps,cover:tot?cov/tot*100:0}
}
export const gradeOf=(s,sp,vp)=>s==null?null:s>=90?(sp>=90&&vp>=90?'S':'A'):s>=80?'A':s>=70?'B':s>=60?'C':'D';
export function pctRank(a){const v=a.filter(x=>x!=null).sort((x,y)=>x-y),n=v.length;return a.map(x=>{if(x==null||n<2)return null;let l=0,h=0;for(const y of v){if(y<x)l++;if(y<=x)h++}return (l+h-1)/2/(n-1)*100})}
/* 순환 차트: X = 상대강도선 ÷ n일 평균 ×100, Y = X ÷ k일 전 X ×100. 100이 경계 */
export function rotation(v,b,n,k,step,points){
  const rs=v.map((x,i)=>x/b[i]),X=rs.map((x,i)=>{if(i<n-1)return null;let s=0;for(let j=i-n+1;j<=i;j++)s+=rs[j];return x/(s/n)*100}),Y=X.map((x,i)=>i>=k&&X[i-k]!=null&&x!=null?x/X[i-k]*100:null),o=[];
  for(let q=points-1;q>=0;q--){const i=v.length-1-q*step;if(i>=0&&X[i]!=null&&Y[i]!=null)o.push([X[i],Y[i],i])}return o}
export const quadrant=(x,y)=>x>=100?(y>=100?'Leading':'Weakening'):(y>=100?'Improving':'Lagging');
/* 바스켓: 동일가중(또는 지정 비중)으로 시작일에 사서 그대로 보유한 가치. rebalance=true 면 매일 비중을 다시 맞춘다 */
export function basket(vals,w,rebalance){const n=vals.length,s=w.reduce((a,b)=>a+b,0)||1,q=w.map(x=>x/s);
  if(!rebalance)return vals[0].map((_,i)=>100*vals.reduce((a,v,j)=>a+q[j]*v[i]/v[0],0));
  let x=100;return vals[0].map((_,i)=>i?x*=1+vals.reduce((a,v,j)=>a+q[j]*(v[i]/v[i-1]-1),0):x)}
/* 매매 통계. trades: 청산된 매매 {pnl(비용 뺀 손익), cost(매수금액), ret(%), days, tags} */
export function tradeStats(list){
  const n=list.length,win=list.filter(t=>t.pnl>0),los=list.filter(t=>t.pnl<0),sum=a=>a.reduce((x,t)=>x+t.pnl,0),avg=(a,f)=>a.length?a.reduce((x,t)=>x+f(t),0)/a.length:null;
  const gw=sum(win),gl=sum(los),aw=avg(win,t=>t.ret),al=avg(los,t=>t.ret);let eq=0,pk=0,dd=0;[...list].sort((a,b)=>a.end<b.end?-1:1).forEach(t=>{eq+=t.pnl;pk=Math.max(pk,eq);dd=Math.min(dd,eq-pk)});
  const rl=list.filter(t=>t.rule!=null);
  return {n,wins:win.length,losses:los.length,winRate:n?win.length/n*100:null,avgWin:aw,avgLoss:al,payoff:aw!=null&&al?aw/-al:null,profitFactor:gl?gw/-gl:null,expect:avg(list,t=>t.ret),pnl:gw+gl,gross:gw,loss:gl,mdd:dd,days:avg(list,t=>t.days),rule:rl.length?rl.filter(t=>t.rule).length/rl.length*100:null}}
/* 분할 매매 묶기: 체결 목록 → 한 번의 매매. 매수는 평균단가, 남은 수량이 0이 되면 매매 하나가 끝난다 */
export function closeTrade(t){
  const b=t.fills.filter(f=>f.side==='buy'),s=t.fills.filter(f=>f.side==='sell'),q=a=>a.reduce((x,f)=>x+ +f.qty,0),am=a=>a.reduce((x,f)=>x+f.qty*f.price,0),fee=t.fills.reduce((x,f)=>x+ +(f.fee||0),0),qb=q(b),qs=q(s);
  if(!qb)return {open:true,qty:0};const ab=am(b)/qb,done=Math.abs(qb-qs)<1e-9&&qs>0,d=t.fills.map(f=>f.d).sort();
  if(qs>qb+1e-9)return {error:'매도 수량이 매수 수량보다 많습니다'};
  const feeUse=done?fee:qb?fee*(qs/qb):0,pnl=am(s)-ab*qs-feeUse,cost=ab*qs;
  return {open:!done,qty:qb-qs,avgBuy:ab,avgSell:qs?am(s)/qs:null,cost,pnl,ret:cost?pnl/cost*100:null,start:d[0],end:done?s.map(f=>f.d).sort().at(-1):null,days:done?Math.round((Date.parse(d.at(-1))-Date.parse(d[0]))/864e5):null}}
export function groupStats(list,key){const m={};for(const t of list)for(const k of [].concat(t[key]??'미분류').filter(Boolean))(m[k]??=[]).push(t);const gw=list.filter(t=>t.pnl>0).reduce((a,t)=>a+t.pnl,0),gl=-list.filter(t=>t.pnl<0).reduce((a,t)=>a+t.pnl,0);
  return Object.entries(m).map(([k,x])=>{const s=tradeStats(x);return {k,...s,shareN:x.length/list.length*100,shareWin:gw?s.gross/gw*100:null,shareLoss:gl?-s.loss/gl*100:null}}).sort((a,b)=>b.n-a.n)}
/* CSV: 따옴표·줄바꿈 처리, 수식 실행 방지 */
export const csv=rows=>'\ufeff'+rows.map(r=>r.map(c=>{let s=String(c??'');if(/^[=+\-@\t]/.test(s)&&isNaN(+s))s="'"+s;return /[",\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s}).join(',')).join('\r\n');
export function parseCsv(t){t=t.replace(/^\ufeff/,'');const o=[];let r=[],c='',q=false;for(let i=0;i<t.length;i++){const x=t[i];if(q){if(x==='"'){if(t[i+1]==='"'){c+='"';i++}else q=false}else c+=x}else if(x==='"')q=true;else if(x===','){r.push(c);c=''}else if(x==='\n'||x==='\r'){if(x==='\r'&&t[i+1]==='\n')i++;r.push(c);if(r.some(Boolean))o.push(r);r=[];c=''}else c+=x}r.push(c);if(r.some(Boolean))o.push(r);return o.map(r=>r.map(c=>/^'[=+\-@\t]/.test(c)?c.slice(1):c))}
