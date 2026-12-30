/* 조건 검색의 항목 목록과 계산. 화면·저장소와 떨어진 순수 함수라 node 로 시험한다.
   x = {r:순위 자료의 행, t:기술적 지표, f:실적, w:수급, z:소속 섹터}. 값이 없으면 null 이고, 어떤 조건도 만족한 것으로 치지 않는다 */
const D=(l,u='일')=>l.map(n=>[String(n),n+u]);
/* 감자·분할이 의심되는 날보다 앞 시세를 쓰는 값은 버린다 */
const cut=(x,n,v)=>x.t?.brk!=null&&x.t.brk<n?null:v??null;
const FW=[['0','당일'],['1','5일'],['2','20일'],['3','60일']],eok=v=>v==null?null:v*1e6;
export const CATS=['시세','거래대금','이동평균','고점·저점','캔들·변동폭','보조지표','상대강도','주도주 판정','실적·가치','수급','기본'];
/* k 키, g 분류, t 이름, u 단위('W' 는 금액: 한국 억 원, 미국 백만 달러), P 고를 수 있는 기간, d 설명, a·b 처음 넣는 값, O 고르기 항목 */
export const ITEMS=[
 {k:'ret',g:'시세',t:'수익률',u:'%',P:[...D([1,3,5,10,20,60,120,252]),['ytd','올해']],p:'20',a:10,d:'고른 기간 동안 종가가 오르내린 비율',v:(x,p)=>p==='3'||p==='10'||p==='ytd'?x.t?.[p==='ytd'?'ytd':'r'+p]:cut(x,+p,x.r['r'+p])},
 {k:'us',g:'시세',t:'연속 상승',u:'일',a:3,d:'전일보다 높게 마감한 날이 이어진 일수',v:x=>x.t?.us},
 {k:'ds',g:'시세',t:'연속 하락',u:'일',a:3,d:'전일보다 낮게 마감한 날이 이어진 일수',v:x=>x.t?.ds},
 {k:'val',g:'거래대금',t:'당일 거래대금',u:'W',a:500,d:'종가×거래량으로 추정',v:x=>x.r.val},
 {k:'v20',g:'거래대금',t:'20일 평균 거래대금',u:'W',a:100,d:'평소에 얼마나 거래되는 종목인지',v:x=>x.r.v20},
 {k:'vr',g:'거래대금',t:'거래대금 배수',u:'배',a:2,d:'당일 거래대금 ÷ 직전 20일 평균',v:x=>x.r.vr},
 {k:'v5',g:'거래대금',t:'5일 ÷ 20일 평균',u:'배',a:1.5,d:'1보다 크면 최근 거래가 늘고, 작으면 줄어드는 중',v:x=>x.t?.v5},
 {k:'vup',g:'거래대금',t:'거래대금 연속 증가',u:'일',a:2,d:'전일보다 거래대금이 늘어난 날이 이어진 일수',v:x=>x.t?.vup},
 {k:'vk',g:'거래대금',t:'거래대금 순위',u:'위',b:100,d:'같은 시장 안의 당일 순위',v:x=>x.r.vk},
 {k:'turn',g:'거래대금',t:'거래대금 ÷ 시가총액',u:'%',a:3,d:'하루에 시가총액의 몇 %가 거래됐는지',v:x=>x.r.mc?x.r.val/x.r.mc*100:null},
 {k:'gap',g:'이동평균',t:'이동평균선과의 거리',u:'%',P:D([5,10,20,60,120,200],'일선'),p:'20',a:0,d:'0 이상이면 이동평균선 위. 이격도에서 100을 뺀 값',v:(x,p)=>x.t?.['g'+p]},
 {k:'arr',g:'이동평균',t:'이동평균선 배열',O:[['1','정배열'],['0','섞임'],['-1','역배열']],s:['1'],d:'5·20·60·120일선이 위에서부터 차례로 놓이면 정배열',v:x=>x.t?.arr},
 {k:'slope',g:'이동평균',t:'이동평균선 기울기',u:'%',P:D([20,60],'일선'),p:'20',a:0,d:'이동평균선이 5거래일 동안 오르내린 비율',v:(x,p)=>x.t?.['s'+p]},
 {k:'up',g:'이동평균',t:'이동평균선 상향 돌파',u:'일 전',P:D([20,60],'일선'),p:'20',b:3,d:'종가가 마지막으로 위로 넘어선 날. 0은 오늘, 60일 안에 없으면 제외',v:(x,p)=>x.t?.['up'+p]},
 {k:'dnx',g:'이동평균',t:'20일선 하향 이탈',u:'일 전',b:3,d:'종가가 마지막으로 20일선 아래로 내려간 날',v:x=>x.t?.dn20},
 {k:'gc',g:'이동평균',t:'골든크로스',u:'일 전',P:[['5','5·20일선'],['20','20·60일선'],['60','60·120일선']],p:'5',b:5,d:'짧은 이동평균선이 긴 선을 위로 넘은 날',v:(x,p)=>x.t?.['gc'+p]},
 {k:'dc',g:'이동평균',t:'데드크로스',u:'일 전',P:[['5','5·20일선'],['20','20·60일선'],['60','60·120일선']],p:'5',b:5,d:'짧은 이동평균선이 긴 선을 아래로 넘은 날',v:(x,p)=>x.t?.['dc'+p]},
 {k:'brk',g:'고점·저점',t:'직전 고점 돌파',u:'%',P:D([20,60]),p:'20',a:0,d:'종가를 오늘을 뺀 직전 최고가와 비교. 0 이상이면 돌파',v:(x,p)=>x.t?.['h'+p]},
 {k:'hi',g:'고점·저점',t:'52주 최고가 대비',u:'%',a:-10,d:'0에 가까울수록 신고가 근처',v:x=>cut(x,252,x.r.hi)},
 {k:'hd',g:'고점·저점',t:'52주 최고가를 찍은 날',u:'일 전',b:5,d:'0이면 오늘이 52주 신고가',v:x=>x.t?.hd},
 {k:'lo',g:'고점·저점',t:'52주 최저가 대비',u:'%',b:20,d:'바닥에서 얼마나 올랐는지',v:x=>cut(x,252,x.r.lo)},
 {k:'pos',g:'고점·저점',t:'52주 가격 위치',u:'%',a:70,d:'52주 최저가를 0, 최고가를 100으로 본 위치',v:x=>x.t?.pos},
 {k:'dd',g:'고점·저점',t:'60일 고점 뒤 낙폭',u:'%',b:-20,d:'최근 60일 종가 고점에서 그 뒤 가장 낮은 종가까지의 하락률',v:x=>x.t?.dd},
 {k:'rt',g:'고점·저점',t:'낙폭 되돌림',u:'%',a:0,b:50,d:'위 낙폭 가운데 되찾은 비율. 50이면 절반',v:x=>x.t?.rt},
 {k:'gapo',g:'캔들·변동폭',t:'시가 갭',u:'%',a:2,d:'시가가 전일 종가보다 얼마나 떨어져 시작했는지',v:x=>x.t?.gap},
 {k:'body',g:'캔들·변동폭',t:'몸통 크기',u:'%',a:5,d:'시가에서 종가까지. 양수면 양봉, 음수면 음봉',v:x=>x.t?.body},
 {k:'clv',g:'캔들·변동폭',t:'마감 위치',u:'%',a:70,d:'당일 최저가 0, 최고가 100. 높을수록 고가 근처 마감',v:x=>x.t?.clv},
 {k:'wick',g:'캔들·변동폭',t:'윗꼬리 비율',u:'%',b:30,d:'당일 변동폭에서 윗꼬리가 차지하는 비율',v:x=>x.t?.wick},
 {k:'day',g:'캔들·변동폭',t:'당일 변동폭',u:'%',a:5,d:'(최고가 − 최저가) ÷ 전일 종가',v:x=>x.t?.day},
 {k:'rng',g:'캔들·변동폭',t:'기간 변동폭',u:'%',P:D([10,20]),p:'20',b:15,d:'기간 최고가와 최저가의 차이. 작으면 좁게 횡보',v:(x,p)=>x.t?.['rng'+p]},
 {k:'atr',g:'캔들·변동폭',t:'하루 평균 변동폭(ATR)',u:'%',b:6,d:'최근 20일 평균 변동폭 ÷ 종가',v:x=>x.t?.atr},
 {k:'rsi',g:'보조지표',t:'RSI(14)',u:'',a:50,b:70,d:'0~100. 흔히 70 이상을 과매수, 30 이하를 과매도로 봄',v:x=>x.t?.rsi},
 {k:'stk',g:'보조지표',t:'스토캐스틱 %K(14·3)',u:'',b:20,d:'14일 가격 범위 안의 위치를 3일 평균한 값',v:x=>x.t?.stk},
 {k:'macd',g:'보조지표',t:'MACD 위치',O:[['1','신호선 위'],['0','신호선 아래']],s:['1'],d:'12·26·9 기준',v:x=>x.t?.macd},
 {k:'mg',g:'보조지표',t:'MACD 상향 교차',u:'일 전',b:3,d:'MACD가 신호선을 위로 넘은 날',v:x=>x.t?.mg},
 {k:'bb',g:'보조지표',t:'볼린저밴드 위치',u:'%',a:80,d:'20일·2배 기준. 하단 0, 상단 100. 100을 넘으면 상단 돌파',v:x=>x.t?.bb},
 {k:'bw',g:'보조지표',t:'볼린저밴드 폭',u:'%',b:10,d:'작을수록 변동이 줄어든 상태',v:x=>x.t?.bw},
 {k:'mx',g:'상대강도',t:'시장 대비 수익률',u:'%p',P:D([1,5,20,60]),p:'20',a:10,d:'코스피(미국은 S&P 500)를 뺀 수익률',v:(x,p)=>cut(x,+p,x.r['mx'+p])},
 {k:'bx',g:'상대강도',t:'섹터 대비 수익률',u:'%p',P:D([5,20,60]),p:'20',a:0,d:'소속 섹터 바스켓을 뺀 수익률',v:(x,p)=>cut(x,+p,x.r['bx'+p])},
 {k:'rsp',g:'상대강도',t:'상대강도 백분위',u:'점',a:80,d:'시장 안 0~100. 80이면 상위 20%',v:x=>x.r.rsp},
 {k:'rsh',g:'상대강도',t:'상대강도선 고점 대비',u:'%',a:-3,d:'시장 대비 상대강도선의 120일 고점과 비교. 0이면 신고가',v:x=>cut(x,120,x.r.rsh)},
 {k:'dn',g:'상대강도',t:'하락일 초과수익률',u:'%p',a:0,d:'최근 20일 중 시장이 내린 날의 평균 초과수익률',v:x=>x.r.dn},
 {k:'secr',g:'상대강도',t:'소속 섹터 순위',u:'위',b:10,d:'섹터의 20일 시장 대비 성과 순위',v:x=>x.z?.rk},
 {k:'rk',g:'주도주 판정',t:'주도주 순위',u:'위',b:100,d:'이 사이트의 점수 순위. 순위 밖 종목은 제외',v:x=>x.r.rk},
 {k:'sc',g:'주도주 판정',t:'주도주 점수',u:'점',a:70,d:'이 사이트의 100점 만점 점수',v:x=>x.r.sc},
 {k:'st',g:'주도주 판정',t:'시세 단계',O:[['0','상승 준비'],['1','첫 발산'],['2','이튿날 검증'],['3','상승 지속'],['4','조정'],['5','재발산'],['6','과열'],['7','주도권 약화'],['-1','관찰']],s:['1'],d:'돌파와 조정을 규칙으로 나눈 단계',v:x=>x.r.st},
 {k:'bon',g:'주도주 판정',t:'첫 돌파 뒤 지난 날',u:'일',b:10,d:'진행 중인 추세의 첫 발산일부터 센 거래일',v:x=>x.r.bo?.n},
 {k:'bor',g:'주도주 판정',t:'첫 돌파 뒤 수익률',u:'%',a:0,d:'첫 발산일 종가와 비교',v:x=>x.r.bo?.r},
 {k:'t20',g:'주도주 판정',t:'최근 20일 중 TOP 30',u:'일',a:5,d:'TOP 30에 든 날 수',v:x=>x.r.t20},
 {k:'rev',g:'실적·가치',t:'매출 증가율',u:'%',a:10,n:'fin',d:'최근 분기, 전년 같은 분기 대비',v:x=>x.f?.rev},
 {k:'op',g:'실적·가치',t:'영업이익 증가율',u:'%',a:20,n:'fin',d:'최근 분기, 전년 같은 분기 대비. 전년이 적자면 제외',v:x=>x.f?.op},
 {k:'opt',g:'실적·가치',t:'영업이익 상태',O:[['tp','흑자전환'],['pp','흑자 유지'],['tn','적자전환'],['nn','적자 유지']],s:['tp','pp'],n:'fin',d:'전년 같은 분기와 비교',v:x=>x.f?.opt},
 {k:'opm',g:'실적·가치',t:'영업이익률',u:'%',a:10,n:'fin',d:'최근 분기 영업이익 ÷ 매출',v:x=>x.f?.opm},
 {k:'ops',g:'실적·가치',t:'영업이익 연속 증가',u:'분기',a:2,n:'fin',d:'전년 같은 분기보다 늘어난 분기가 이어진 횟수(최대 5)',v:x=>x.f?.ops},
 {k:'per',g:'실적·가치',t:'PER',u:'배',a:0,b:15,n:'fin',d:'시가총액 ÷ 최근 4개 분기 순이익. 순손실이면 제외',v:x=>x.f?.per},
 {k:'pbr',g:'실적·가치',t:'PBR',u:'배',b:1,n:'fin',d:'시가총액 ÷ 자본총계',v:x=>x.f?.pbr},
 {k:'psr',g:'실적·가치',t:'PSR',u:'배',b:1,n:'fin',d:'시가총액 ÷ 최근 4개 분기 매출',v:x=>x.f?.psr},
 {k:'roe',g:'실적·가치',t:'ROE',u:'%',a:10,n:'fin',d:'최근 4개 분기 순이익 ÷ 자본총계',v:x=>x.f?.roe},
 ...[['frg','외국인'],['org','기관'],['pen','연기금'],['ind','개인']].map(([k,t])=>({k:'a_'+k,g:'수급',t:t+' 순매수',u:'W',P:FW,p:'1',a:10,n:'flow',d:'키움 자료의 기간 합계. 순매도는 음수',v:(x,p)=>eok(x.w?.a[k]?.[+p])})),
 ...[['frg','외국인',1],['org','기관',2],['pen','연기금',3]].map(([k,t,i])=>({k:'s_'+k,g:'수급',t:t+' 연속 순매수',u:'일',a:3,n:'flow',d:'순매도가 이어지면 음수',v:x=>x.w?.s?.[i]})),
 {k:'both',g:'수급',t:'외국인·기관 동반',u:'일',a:2,n:'flow',d:'둘이 함께 순매수한 연속 일수. 함께 순매도면 음수, 방향이 다르면 0',v:x=>x.w?.b},
 {k:'fomc',g:'수급',t:'외국인+기관 ÷ 시가총액',u:'%',P:FW,p:'2',a:.5,n:'flow',d:'순매수 합이 시가총액에서 차지하는 비율',v:(x,p)=>{const a=x.w?.a.frg?.[+p],b=x.w?.a.org?.[+p];return a==null||b==null||!x.r.mc?null:(a+b)*1e6/x.r.mc*100}},
 {k:'mc',g:'기본',t:'시가총액',u:'W',a:1000,d:'주식 수×종가 추정',v:x=>x.r.mc},
 {k:'c',g:'기본',t:'현재가',u:'C',a:1000,d:'1주 가격',v:x=>x.r.c},
 {k:'age',g:'기본',t:'상장 뒤 지난 달',u:'개월',b:12,d:'시세가 시작된 날부터',v:x=>x.r.first&&x.day?(Date.parse(x.day)-Date.parse(x.r.first))/2629800000:null}];
export const BY=Object.fromEntries(ITEMS.map(i=>[i.k,i]));
export const unit=(i,mk)=>i.u==='W'?(mk==='KR'?'억 원':'백만 달러'):i.u==='C'?(mk==='KR'?'원':'달러'):i.u;
export const scale=(i,mk)=>i.u==='W'?(mk==='KR'?1e8:1e6):1;
export const fresh=(k,mk)=>{const i=BY[k];return i.O?{k,s:[...i.s]}:{k,...(i.P?{p:i.p}:{}),a:i.a??null,b:i.b??null}};
export const label=c=>{const i=BY[c.k];return i.P?`${i.t} ${i.P.find(p=>p[0]===c.p)[1]}`:i.t};
export const valueOf=(c,x)=>{const v=BY[c.k].v(x,c.p);return v==null||v!==v?null:v};
/* true 충족, false 미충족, null 자료 없음. 양쪽 값을 다 비우면 '자료가 있는 종목'이 된다. 화면의 반올림과 어긋나지 않게 아주 작은 오차는 봐준다 */
export function hit(c,x,mk){const i=BY[c.k],v=valueOf(c,x);if(v==null)return null;let ok;if(i.O)ok=c.s.includes(String(v));else{const m=scale(i,mk),e=1e-9*Math.max(1,Math.abs(v));ok=(c.a==null||v>=c.a*m-e)&&(c.b==null||v<=c.b*m+e)}return c.not?!ok:ok}
/* 결과와 조건별 숫자: n 이 조건만 걸었을 때, w 이 조건만 뺐을 때, na 자료 없음 */
export function search(X,L,o){const on=L.map((c,i)=>[c,i]).filter(([c])=>!c.off),need=o.mode==='any'?1:o.mode==='some'?Math.min(on.length,Math.max(1,o.need||1)):on.length,S=L.map(()=>({n:0,w:0,na:0})),out=[];
  for(const x of X){let k=0;const h=L.map((c,i)=>{const r=hit(c,x,o.mk);if(r===null)S[i].na++;else if(r){S[i].n++;if(!c.off)k++}return r});if(on.length&&k>=need)out.push(x);for(const [,i] of on){const rest=on.length-1,q=o.mode==='all'||!o.mode?rest:Math.min(rest,need);if(rest&&k-(h[i]?1:0)>=q)S[i].w++}}
  return {out,S,on:on.length,need}}
/* 저장본·가져온 파일을 믿지 않고 아는 모양만 남긴다. 예전 '내 조건'({k,op,x})도 옮긴다 */
const OLD={r1:['ret','1'],r5:['ret','5'],r20:['ret','20'],r60:['ret','60'],mx5:['mx','5'],mx20:['mx','20'],bx20:['bx','20'],sx20:['bx','20'],vr:['vr'],vk:['vk'],rk:['rk'],sc:['sc'],rsp:['rsp'],hi:['hi'],dn:['dn'],t20:['t20']};
const nn=v=>v===null||v===''||v===undefined||!Number.isFinite(+v)?null:+v;
export function clean(L){return (Array.isArray(L)?L:[]).slice(0,40).map(c=>{if(!c||typeof c!=='object')return null;
  if(c.op){if(c.k==='st'){const s=BY.st.O.map(o=>o[0]).filter(v=>c.op==='>='?+v>=+c.x:+v<=+c.x);return s.length?{k:'st',s}:null}const o=OLD[c.k];return o&&Object.hasOwn(OLD,c.k)?{k:o[0],...(o[1]?{p:o[1]}:{}),a:c.op==='>='?nn(c.x):null,b:c.op==='<='?nn(c.x):null}:null}
  if(!Object.hasOwn(BY,c.k))return null;const i=BY[c.k],z={k:c.k,...(c.off?{off:1}:{}),...(c.not?{not:1}:{})};if(i.O)z.s=(Array.isArray(c.s)?c.s:[]).map(String).filter(v=>i.O.some(o=>o[0]===v));else{if(i.P)z.p=i.P.some(p=>p[0]===String(c.p))?String(c.p):i.p;z.a=nn(c.a);z.b=nn(c.b)}return z}).filter(Boolean)}
/* 오늘 값의 분포: 숫자를 정할 때 참고 */
export function spread(X,c,mk){const v=X.map(x=>valueOf(c,x)).filter(v=>v!=null).sort((a,b)=>a-b),m=scale(BY[c.k],mk);return v.length<20?null:[.1,.5,.9].map(q=>v[Math.round((v.length-1)*q)]/m)}
/* 분기 실적 → 비교 값. 연속한 분기가 맞는지 확인하고, 낡은 실적(기준일에서 9개월 넘게 지난 분기)은 쓰지 않는다 */
const qn=q=>+q.slice(0,4)*4+ +q[5];
export function finOf(e,mc,day){const q=e?.q??e?.fin;if(!q?.length)return null;const f=q.at(-1),at=new Map(q.map(z=>[qn(z.q),z])),N=qn(f.q),now=+day.slice(0,4)*4+Math.ceil(+day.slice(5,7)/3);if(now-N>3)return null;
  const y=at.get(N-4),L=[0,1,2,3].map(i=>at.get(N-i)),sum=k=>L.every(z=>z?.[k]!=null)?L.reduce((a,z)=>a+z[k],0):null,g=(a,b)=>a!=null&&b>0?(a/b-1)*100:null,net=sum('net'),rev=sum('rev'),eq=e.eq?.[1]>0?e.eq[1]:null;
  let ops=0,seen=false;for(let i=0;i<5;i++){const a=at.get(N-i)?.op,b=at.get(N-i-4)?.op;if(a==null||b==null)break;seen=true;if(a<=b)break;ops++}
  return {rev:g(f.rev,y?.rev),op:g(f.op,y?.op),opt:f.op==null||y?.op==null?null:(y.op>0?(f.op>0?'pp':'tn'):(f.op>0?'tp':'nn')),opm:f.op!=null&&f.rev>0?f.op/f.rev*100:null,ops:seen?ops:null,per:mc&&net>0?mc/net:null,psr:mc&&rev>0?mc/rev:null,pbr:mc&&eq?mc/eq:null,roe:eq&&net!=null?net/eq*100:null}}
