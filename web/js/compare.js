/* 비교 차트: 대상 여러 개, 기준 벤치마크, 기간, 다섯 가지 보기 */
import {$,esc,S,L} from './core.js';
import {scan,series,row,nameOf,BENCH,hrefOf,mkOf} from './data.js';
import {store,save,newId,actual} from './store.js';
import {p,empty,segs,sel,vs,keep,link} from './ui.js';
import {align,toIndex,toRet,toExcess,toRs,ret,rsIndex,basket} from './calc.js';
import {lineChart} from './chart.js';
import {pick} from './main.js';
const DEF={ids:[],b:'^KS11',n:'60',mode:'ex',a:'',z:'',krw:0};const state=()=>vs('cmp',DEF);
export const PER=[['1','1일'],['5','5일'],['20','20일'],['60','60일'],['120','120일'],['252','252일'],['ytd','YTD'],['c','직접 지정']];
export function defaultSet(id){const r=row(id),mk=mkOf(id)==='KR'?'KR':'US',b=store().benchFor[id]??store().bench[mk];return {ids:[id,...(r?['sec:'+r.mk+':'+r.s]:[])],b}}
export function openCompare(id){Object.assign(state(),DEF,defaultSet(id));keep('cmp');location.hash='#compare'}
export async function resolve(id){if(id.startsWith('grp:')){const g=store().groups.find(g=>g.id===id.slice(4)),s=(await Promise.all(g.items.filter(i=>!i.id.startsWith('sec:')).map(i=>series(i.id).then(x=>({...x,w:i.w})).catch(()=>null)))).filter(Boolean);if(!s.length)throw Error('그룹에 시세가 있는 종목이 없습니다');const mk=s[0].mk,al=align(s.map((x,i)=>({...x,lag:i&&mk==='KR'&&x.mk!=='KR'})));return {id,name:g.name+' (현재 구성)',d:al.days,v:basket(al.vals,s.map(x=>x.w),true),mk,cur:'현지'}}return series(id)}
/* 여러 대상을 첫 대상의 거래일에 맞춘다. 한국 기준일 때 미국·환율·원자재는 전날 값만 쓴다 */
export async function matrix(ids,o={}){
  const raw=await Promise.allSettled(ids.map(resolve)),ok=[],bad=[];raw.forEach((r,i)=>r.status==='fulfilled'?ok.push(r.value):bad.push([ids[i],r.reason.message]));if(!ok.length)return {bad,days:[],vals:[],ok};
  const base=ok[0].mk;let ls=ok.map((s,i)=>({...s,lag:i>0&&base==='KR'&&s.mk!=='KR'}));
  if(o.krw&&S['KRW=X']){const fx=S['KRW=X'];ls=ls.map(s=>{if(s.cur!=='$')return s;const a=align([{d:s.d,v:s.v},{d:fx.d,v:fx.v}]);return {...s,d:a.days,v:a.vals[0].map((x,i)=>x*a.vals[1][i])}})}
  const al=align(ls),N=al.days.length;let i0;
  if(o.n==='ytd'){const y=al.days.at(-1)?.slice(0,4);i0=al.days.findIndex(d=>d.slice(0,4)===y)-1;if(i0<0)i0=0}
  else if(o.n==='c'){const f=al.days.findIndex(d=>d>=o.a);i0=f<0?0:f;let e=N;if(o.z)for(e=N;e>0&&al.days[e-1]>o.z;e--);return {bad,ok,all:al,days:al.days.slice(i0,e),vals:al.vals.map(v=>v.slice(i0,e)),short:o.a&&al.days[0]>o.a}}
  else i0=Math.max(0,N-1-(+o.n));
  return {bad,ok,all:al,days:al.days.slice(i0),vals:al.vals.map(v=>v.slice(i0)),short:+o.n>N-1}}
export const comparePage={title:'비교 차트',tab:'watch',
 html(){const st=state();if(!st.ids.length){const t=scan.KR?.rows[0]?.id;if(t)Object.assign(st,defaultSet(t))}
  return `<div class="pt"><h1>비교 차트</h1></div>
  <div class="ctl chips">${st.ids.map(i=>`<span class="tagb">${link(i,i.startsWith('grp:')?store().groups.find(g=>g.id===i.slice(4))?.name:undefined)}<button data-cdel="${esc(i)}" aria-label="빼기">✕</button></span>`).join('')}<button class="btn" data-cadd>대상 추가</button>${sel('cmp.b',st.b,[...BENCH.filter(b=>S[b[0]]),...(BENCH.some(b=>b[0]===st.b)?[]:[[st.b,nameOf(st.b)]])],'벤치마크')}<button class="btn" data-cbench>다른 벤치마크</button></div>
  <div class="ctl">${segs('cmp.n',st.n,PER)}${st.n==='c'?`<label class="fs"><span>시작</span><input type="date" data-f="cmp.a" value="${esc(st.a)}"></label><label class="fs"><span>끝</span><input type="date" data-f="cmp.z" value="${esc(st.z)}"></label>`:''}</div>
  <div class="ctl">${segs('cmp.mode',st.mode,[['ix','시작 100'],['re','누적수익률'],['ex','초과수익률'],['rs','상대강도 지수'],['px','종가']])}<label class="ck"><input type="checkbox" data-f="cmp.krw" ${st.krw?'checked':''}> 달러 자산을 원화로 환산</label></div>
  <section class="bx"><div id="cmpc">${empty('불러오는 중입니다.','loading')}</div><p class="fine" id="cmpn"></p></section>
  <section class="bx"><div class="hd"><h2>기간별 비교</h2></div><div id="cmpt"></div></section>
  <div class="ctl"><button class="btn pr" data-csave>이 비교 저장</button>${store().compares.map(c=>`<span class="tagb"><button data-cload="${c.id}">${esc(c.name)}</button><button data-crm="${c.id}" aria-label="${esc(c.name)} 삭제">✕</button></span>`).join('')}</div>`},
 async after(){const st=state(),ids=[...new Set([...st.ids,st.b])],el=$('#cmpc');if(!el||!st.ids.length)return;const m=await matrix(ids,st);if(!$('#cmpc')||$('#cmpc')!==el)return;
  if(m.days.length<2){el.innerHTML=empty(m.bad.length?`비교할 값이 없습니다. ${esc(m.bad.map(b=>nameOf(b[0])+': '+b[1]).join(', '))}`:'공통 거래일이 부족합니다.','na');$('#cmpt').innerHTML='';return}
  const bi=m.ok.findIndex(s=>s.id===st.b),B=m.vals[bi],ls=m.ok.map((s,i)=>({name:s.name,v:m.vals[i],isB:i===bi})),f={ix:toIndex,re:toRet,ex:v=>toExcess(v,B),rs:v=>toRs(v,B),px:v=>v}[st.mode],show=(['ex','rs'].includes(st.mode)?ls.filter(l=>!l.isB):ls);
  if(bi<0&&['ex','rs'].includes(st.mode)){el.innerHTML=empty('벤치마크 자료를 불러오지 못했습니다.','fail');return}
  lineChart(el,m.days,show.map(l=>({name:l.name,v:f(l.v),...(l.isB?{c:'var(--mut)',dash:'5 4'}:{})})),{h:360,legend:1,zero:st.mode==='re'||st.mode==='ex'?0:st.mode==='px'?null:100,fmt:st.mode==='re'?x=>x.toFixed(1)+'%':st.mode==='ex'?x=>x.toFixed(1)+'%p':x=>x.toLocaleString('ko-KR',{maximumFractionDigits:st.mode==='px'?2:1,minimumFractionDigits:st.mode==='px'?0:1})});
  const mixed=new Set(m.ok.map(s=>s.mk)).size>1;$('#cmpn').innerHTML=`실제 비교 기간 ${m.days[0]} ~ ${m.days.at(-1)}, 공통 관측일 ${m.days.length}일.${m.short?' 자료가 짧아 요청한 기간보다 줄었습니다.':''}${mixed&&m.ok[0].mk==='KR'?' 한국 거래일에 맞추고, 미국·환율·원자재는 그날 한국 장이 끝나기 전에 알 수 있던 전날 값을 썼습니다.':''} 배당은 넣지 않았고 액면분할은 반영했습니다. ${st.krw?'달러 자산은 그날 원/달러로 환산했습니다.':'현지 통화 기준입니다.'}${m.bad.length?` <b>제외:</b> ${esc(m.bad.map(b=>nameOf(b[0])+' ('+b[1]+')').join(', '))}`:''}`;
  /* 표: 기간마다 같은 공통 관측일로 계산 → 차트와 숫자가 일치 */
  const A=m.all,N=A.days.length,ps=[1,5,20,60,120,252].filter(n=>n<N),y0=Math.max(0,A.days.findIndex(d=>d.slice(0,4)===A.days.at(-1).slice(0,4))-1),win=[...ps.map(n=>[n+'일',N-1-n,N-1]),['YTD',y0,N-1],...(st.n==='c'?[['지정 기간',A.days.indexOf(m.days[0]),A.days.indexOf(m.days.at(-1))]]:[])],bA=A.vals[bi];
  $('#cmpt').innerHTML=`<div class="scroll"><table class="grid"><thead><tr><th class="l fx">대상</th>${win.map(w=>`<th>${w[0]}</th>`).join('')}</tr></thead><tbody>${m.ok.map((s,i)=>`<tr><td class="l fx">${esc(s.name)}${i===bi?' <small class="mut">벤치마크</small>':''}</td>${win.map(w=>`<td>${p(ret(A.vals[i][w[2]],A.vals[i][w[1]]))}</td>`).join('')}</tr>${i===bi||!bA?'':`<tr class="sub"><td class="l fx">초과수익률</td>${win.map(w=>`<td>${p(ret(A.vals[i][w[2]],A.vals[i][w[1]])-ret(bA[w[2]],bA[w[1]]),'%p')}</td>`).join('')}</tr><tr class="sub"><td class="l fx">상대강도 지수</td>${win.map(w=>`<td>${rsIndex(A.vals[i][w[2]],bA[w[2]],A.vals[i][w[1]],bA[w[1]]).toFixed(2)}</td>`).join('')}</tr>`}`).join('')}</tbody></table></div>`}};
/* 종목·섹터·시장 네 가지 차이를 나란히 */
export async function fourWay(id,bench){const r=row(id);if(!r)return empty('탐색 종목군에 없는 종목은 섹터 바스켓과 비교할 수 없습니다.','na');const b=bench||store().benchFor[id]||store().bench[r.mk],m=await matrix([id,'sec:'+r.mk+':'+r.s,b],{n:'252'});if(m.ok.length<3)return empty('비교 자료가 부족합니다.','na');const [s,c,x]=m.all.vals,N=s.length,q=[1,5,20,60,120,252].filter(n=>n<N),g=(v,n)=>ret(v[N-1],v[N-1-n]);
  return `<div class="scroll"><table class="grid"><thead><tr><th class="l">기간</th><th>종목</th><th>종목 − ${esc(r.s)}</th><th>종목 − ${esc(nameOf(b))}</th><th>${esc(r.s)} − ${esc(nameOf(b))}</th></tr></thead><tbody>${q.map(n=>{const a=g(s,n),k=g(c,n),y=g(x,n);return `<tr><td class="l">${n}일</td><td>${p(a)}</td><td>${p(a-k,'%p')}</td><td>${p(a-y,'%p')}</td><td>${p(k-y,'%p')}</td></tr>`}).join('')}</tbody></table></div><p class="fine">${m.all.days.at(-1)} 기준. 섹터는 자체 바스켓(동일가중, 종목 자신도 포함)입니다.</p>`}
export function cmpEvent(t,redraw){const st=state(),k=(a)=>t.closest(`[data-${a}]`)?.dataset[a];let v;
  if(v=k('cdel')){st.ids=st.ids.filter(i=>i!==v)}else if(t.closest('[data-cadd]')){pick('비교할 대상',id=>{if(!st.ids.includes(id)&&st.ids.length<8)st.ids.push(id);keep('cmp');redraw()},true);return true}
  else if(t.closest('[data-cbench]')){pick('벤치마크',id=>{st.b=id;keep('cmp');redraw()});return true}
  else if(t.closest('[data-csave]')){const n=prompt('저장할 이름',st.ids.map(nameOf).slice(0,2).join(' · '));if(!n)return true;store().compares.push({id:newId(),name:n.slice(0,40),st:structuredClone(st)});if(st.ids[0]&&!st.ids[0].startsWith('grp:'))store().benchFor[st.ids[0]]=st.b;save()}
  else if(v=k('cload'))Object.assign(st,DEF,structuredClone(store().compares.find(c=>c.id===v).st));else if(v=k('crm')){store().compares=store().compares.filter(c=>c.id!==v);save()}else return false;keep('cmp');redraw();return true}
