/* 리서치 작업대 계산. 화면과 분리해 시험한다 */
const ok=v=>v!=null&&isFinite(v);
export const median=a=>{const x=a.filter(ok).sort((p,q)=>p-q),n=x.length;return n?(x[n>>1]+x[(n-1)>>1])/2:null};
/* 조화평균: 배수(P/E)는 이익수익률을 평균해 뒤집는 편이 큰 값 하나에 덜 끌려간다. 양수만 센다 */
export const harmonic=a=>{const x=a.filter(v=>ok(v)&&v>0);return x.length?x.length/x.reduce((s,v)=>s+1/v,0):null};
/* 하루 로그수익률을 시장·업종(시장 대비)·종목 고유(업종 대비)로 나눈다. 셋을 더하면 전체와 같다. 배열은 끝을 맞춘다 */
export function split(c,b,s){const n=Math.min(c.length,b.length,s.length),C=c.slice(-n),B=b.slice(-n),X=s.slice(-n),o=[];for(let i=0;i<n;i++){let j=i-1;if(i===0||![C[i],C[j],B[i],B[j],X[i],X[j]].every(v=>ok(v)&&v>0)){o.push(null);continue}const t=Math.log(C[i]/C[j]),m=Math.log(B[i]/B[j]),x=Math.log(X[i]/X[j]);o.push({t,m,x:x-m,o:t-x})}return o}
export const pc=l=>(Math.exp(l)-1)*100;
export const sum=(L,a,b)=>{const r={t:0,m:0,x:0,o:0};for(let i=a+1;i<=b;i++)if(L[i])for(const k in r)r[k]+=L[i][k];return r};
/* 변곡 후보: 고유 움직임이 직전 60일 표준편차의 3배를 넘고 4% 이상인 날. 이틀 안에 이어진 날은 큰 쪽 하나로 묶는다 */
export function shocks(L,n=8){const o=[];for(let i=30;i<L.length;i++){if(!L[i])continue;const w=L.slice(Math.max(0,i-60),i).filter(Boolean).map(x=>x.o);if(w.length<20)continue;const m=w.reduce((a,v)=>a+v,0)/w.length,sd=Math.sqrt(w.reduce((a,v)=>a+(v-m)**2,0)/(w.length-1)),z=(L[i].o-m)/sd;if(Math.abs(z)>=3&&Math.abs(pc(L[i].o))>=4)o.push({i,z})}
  o.sort((a,b)=>Math.abs(L[b.i].o)-Math.abs(L[a.i].o));const k=[];for(const x of o)if(k.every(y=>Math.abs(y.i-x.i)>2))k.push(x);return k.slice(0,n).sort((a,b)=>a.i-b.i)}
/* 큰 흐름: th(기본 20%) 이상 되돌린 고점·저점으로 구간을 나눈다. 마지막 구간은 아직 진행 중이다 */
export function swings(c,th=.2){const P=c.map((v,i)=>[i,v]).filter(x=>ok(x[1]));if(P.length<2)return [];const T=[P[0]];let hi=P[0],lo=P[0],dir=0;for(const p of P){if(p[1]>hi[1])hi=p;if(p[1]<lo[1])lo=p;if(dir>=0&&p[1]<=hi[1]*(1-th)){if(dir===0&&hi[0]<=lo[0]||dir>0){T.push(hi);dir=-1;lo=p;hi=p;continue}}if(dir<=0&&p[1]>=lo[1]*(1+th)){if(dir===0||dir<0){T.push(lo);dir=1;hi=p;lo=p}}}
  T.push(P.at(-1));const u=T.filter((x,i)=>!i||x[0]!==T[i-1][0]);return u.slice(1).map((x,i)=>({a:u[i][0],b:x[0]}))}
/* 분기 실적이 공시됐다고 볼 수 있는 가장 늦은 날(법정 기한). 그 전 날짜에는 그 실적을 쓰지 않는다 */
export const filed=q=>{const [y,k]=q.split('-');return {'1Q':`${y}-05-15`,'2Q':`${y}-08-14`,'3Q':`${y}-11-14`,'4Q':`${+y+1}-03-31`}[k]};
export function ttmAt(fin,d,k='op'){const x=fin.filter(f=>filed(f.q)<=d);const l=x.slice(-4);if(l.length<4||l.some(f=>!ok(f[k])))return null;const n=q=>+q.slice(0,4)*4+ +q[5];return n(l[3].q)-n(l[0].q)===3?{v:l.reduce((a,f)=>a+f[k],0),q:l[3].q}:null}
/* 주가 변화 = 이익 변화 × 배수 변화. 주식 수 변화는 따로 떼지 못해 배수 쪽에 섞인다 */
export function multi(fin,p0,d0,p1,d1,k='op'){const a=ttmAt(fin,d0,k),b=ttmAt(fin,d1,k);if(!a||!b||a.v<=0||b.v<=0||!(p0>0&&p1>0))return {why:!a||!b?'비교할 두 시점의 최근 4개 분기 실적이 모두 있어야 합니다':'적자가 끼어 있어 배수로 나눌 수 없습니다'};const t=Math.log(p1/p0),e=Math.log(b.v/a.v);return {t,e,m:t-e,a,b}}
export const facts=(fin,mc,eq)=>{if(Array.isArray(eq))eq=eq[1];const l=fin.slice(-4),y=fin.slice(-8,-4),s=(x,k)=>x.length===4&&x.every(f=>ok(f[k]))?x.reduce((a,f)=>a+f[k],0):null,rev=s(l,'rev'),op=s(l,'op'),net=s(l,'net'),r0=s(y,'rev'),o0=s(y,'op');return {q:l.at(-1)?.q??null,rev,op,net,eq:eq??null,mc:mc??null,per:net>0&&mc?mc/net:null,por:op>0&&mc?mc/op:null,pbr:eq>0&&mc?mc/eq:null,psr:rev>0&&mc?mc/rev:null,opm:rev>0&&op!=null?op/rev*100:null,g:r0>0&&rev!=null?(rev/r0-1)*100:null,og:o0>0&&op!=null?(op/o0-1)*100:null,roe:eq>0&&net!=null?net/eq*100:null}};
export const cagr=(a,b,n)=>a>0&&b>0?((b/a)**(1/n)-1)*100:null;
/* 앞으로 4개 분기: 매출 증가율·이익률·순이익 전환율·배수를 넣으면 매출·이익·가치가 나온다 */
export const project=(f,s)=>{if(!f.rev||![s.g,s.m,s.c,s.x].every(ok))return null;const rev=f.rev*(1+s.g/100),op=rev*s.m/100,net=op*s.c/100;return {rev,op,net,v:net>0?net*s.x:null,up:net>0&&f.mc?(net*s.x/f.mc-1)*100:null}};
/* 후보 거르기: 업종은 강한데 종목은 덜 올랐고, 싸고, 실적은 늘어난 곳 */
export function candidates(rows,secs,fin,o){const S=[...secs].filter(s=>s.x[o.per]!=null&&s.n>=5).sort((a,b)=>b.x[o.per]-a.x[o.per]),top=new Set(S.slice(0,o.top).map(s=>s.name)),pool=rows.filter(r=>top.has(r.s)&&r.mc>=o.lo&&r.mc<=o.hi&&fin[r.id]?.fin?.length>=8),F=new Map(pool.map(r=>[r.id,facts(fin[r.id].fin,r.mc,fin[r.id].eq)])),M={};for(const s of top){const x=rows.filter(r=>r.s===s&&fin[r.id]?.fin?.length>=4).map(r=>facts(fin[r.id].fin,r.mc,fin[r.id].eq));M[s]={per:median(x.map(f=>f.per)),pbr:median(x.map(f=>f.pbr)),n:x.length}}
  return pool.map(r=>{const f=F.get(r.id),m=M[r.s],b=S.find(s=>s.name===r.s)?.x[o.per],sx=r['mx'+o.per]!=null&&b!=null?r['mx'+o.per]-b:null,c={lag:sx!=null?sx<0:null,val:f.per!=null&&m.per?f.per<m.per:f.pbr!=null&&m.pbr?f.pbr<m.pbr:null,rev:f.g!=null?f.g>0:null,op:f.og!=null?f.og>0:f.op!=null?(f.op>0?null:false):null};return {...r,sx,f,m,c,hit:Object.values(c).filter(v=>v===true).length}}).filter(r=>r.hit>=o.min&&r.c.op!==false).sort((a,b)=>b.hit-a.hit||(a.f.per??1e9)/(a.m.per||1)-(b.f.per??1e9)/(b.m.per||1))}
/* 위험: 일 수익률 행렬에서 연 변동성·상관·합친 포트폴리오. R: {id:[수익률…]} 같은 날짜로 맞춘 값 */
export function risk(R,w){const I=Object.keys(R),n=Math.min(...I.map(i=>R[i].length)),X=I.map(i=>R[i].slice(-n)),mean=a=>a.reduce((s,v)=>s+v,0)/a.length,sd=a=>{const m=mean(a);return Math.sqrt(a.reduce((s,v)=>s+(v-m)**2,0)/(a.length-1))},cor=(a,b)=>{const p=mean(a),q=mean(b);return a.reduce((s,v,i)=>s+(v-p)*(b[i]-q),0)/(a.length-1)/sd(a)/sd(b)};if(n<30)return null;const W=I.map(i=>w[i]),P=X[0].map((_,t)=>W.reduce((s,q,i)=>s+q*X[i][t],0));let v=1,pk=1,dd=0;for(const r of P){v*=1+r;pk=Math.max(pk,v);dd=Math.min(dd,v/pk-1)}
  const pv=sd(P);return {n,vol:Object.fromEntries(I.map((i,k)=>[i,sd(X[k])*Math.sqrt(252)*100])),cor:I.map((a,i)=>I.map((b,j)=>i===j?1:cor(X[i],X[j]))),pv:pv*Math.sqrt(252)*100,dd:dd*100,worst:Math.min(...P)*100,con:Object.fromEntries(I.map((i,k)=>[i,pv?W[k]*cor(X[k],P)*sd(X[k])/pv*100:0])),ids:I}}
/* 손실 한도로 정하는 수량. 손절가까지 빠졌을 때 잃는 금액이 한도를 넘지 않게 한다 */
export const sizing=(acct,riskPct,entry,stop,cap=100)=>{if(!(acct>0&&riskPct>0&&entry>0&&stop>0&&stop<entry))return null;const lim=acct*riskPct/100,q=Math.floor(lim/(entry-stop)),m=Math.floor(acct*cap/100/entry),n=Math.max(0,Math.min(q,m));return {n,amt:n*entry,w:n*entry/acct*100,loss:n*(entry-stop),by:q<=m?'손실 한도':'최대 비중'}};
