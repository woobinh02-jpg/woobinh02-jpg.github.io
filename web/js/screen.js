/* 조건 검색 화면: 조건을 골라 걸고, 결과를 표로 본다. 공식 점수와 순위는 바꾸지 않는다 */
import {$,$$,esc,F} from './core.js';
import {scan,get,ensureFin,listing} from './data.js';
import {LOCAL} from './local.js';import {fk,flowTag,flowWarn,FL} from './flow.js';
import {store,save,newId,scope,idsOf,scopeName,addGroup,addTo} from './store.js';
import {infoOf} from './watch.js';import {toast,refresh} from './main.js';
import {p,money,price,stage,star,link,empty,segs,sel,vs,keep,grid,asof} from './ui.js';
import {ITEMS,BY,CATS,unit,scale,fresh,label,valueOf,search,clean,spread,finOf} from './cond.js';
export const topTabs=k=>`<div class="tabs" role="navigation" aria-label="탐색기 보기">${[['scan','주도주 순위'],['screen','조건 검색'],['guru','구루별 분석']].map(([h,t])=>`<a href="#${h}" ${h===k?'aria-current="page"':''}>${t}</a>`).join('')}</div>`;
const blankM=()=>({L:[],mode:'all',need:2,sid:''});
const state=()=>{const s=vs('scr',{mk:'KR',KR:blankM(),US:blankM(),cat:'시세',q:'',sec:'',exch:'',wide:0,bad:1,sort:'val',dir:-1});if(!s.ok){for(const m of ['KR','US'])s[m]={...blankM(),...s[m],L:clean(s[m]?.L)};Object.defineProperty(s,'ok',{value:1})}return s};
const cur=()=>{const s=state();return s[s.mk]};
/* 기술적 지표: 화면을 열 때 한 번 받는다. 순위 자료와 계산 시각이 다르면 쓰지 않는다 */
const TT={};async function tech(mk){const at=scan[mk]?.at;if(!at||TT[mk]?.at===at)return false;if(TT[mk]?.bad===at)return false;const d=await get(`scan/tech-${mk}.json`,true).catch(()=>null);if(!d||d.at!==at){TT[mk]={bad:at};return true}const C=d.cols;TT[mk]={at,k:new Map(Object.entries(d.k).map(([i,v])=>[i,Object.fromEntries(C.map((c,j)=>[c,v[j]]))]))};return true}
const useT=mk=>TT[mk]?.at===scan[mk]?.at?TT[mk].k:null;
let memo={};const fins=(z)=>{if(!F.finAll)return null;if(memo.at!==z.at||memo.F!==F){memo={at:z.at,F,m:new Map(z.rows.map(r=>[r.id,finOf(F.corps?.[r.id],r.mc,z.d)]))}}return memo.m};
/* 관리종목·정리매매·투자위험·투자경고·단기과열(개인용의 종목정보가 있을 때만) */
const warned=id=>{const k=listing?.k[id.slice(0,6)];return !!k&&(k[2].includes('관리종목')||[2,3,4,5].includes(+k[3]))};
function base(){const s=state(),z=scan[s.mk],T=useT(s.mk),Q=s.mk==='KR'?fins(z):null,S=new Map(z.secs.map(x=>[x.name,x])),ids=idsOf(scope());
  return z.rows.filter(r=>(r.ok||+s.wide)&&r.c!=null&&r.wy!=='halt'&&(!s.sec||r.s===s.sec)&&(!s.exch||r.x===s.exch)&&(!ids||ids.has(r.id)||ids.has('sec:'+s.mk+':'+r.s))&&!(+s.bad&&s.mk==='KR'&&listing&&warned(r.id))).map(r=>({r,id:r.id,t:T?.get(r.id)??null,f:Q?.get(r.id)??null,w:s.mk==='KR'&&fk(r.id)?.d===FL?.d?fk(r.id):null,z:S.get(r.s),day:z.d}))}
const avail=(i,mk)=>i.n==='fin'?mk==='KR':i.n==='flow'?mk==='KR'&&LOCAL&&!!FL:true;
/* 값 표시 */
const fmt=(c,v,mk)=>{const i=BY[c.k];if(v==null)return '<span class="mut" title="자료 없음">–</span>';if(i.O)return c.k==='st'?null:esc(i.O.find(o=>o[0]===String(v))?.[1]??'–');if(i.u==='W')return v<0?`<span class="dn">−${money(-v,mk)}</span>`:money(v,mk);if(i.u==='C')return price(v,mk);
  const day=/일|위|분기|개월/.test(i.u);if(/%/.test(i.u)&&!NEU.has(c.k))return p(v,i.u);return (day?Math.round(v).toLocaleString('ko-KR'):v.toFixed(c.k==='vr'||c.k==='v5'||c.k==='pbr'?2:1)).replace('-','−')+(i.u==='일 전'&&Math.round(v)===0?'':i.u)};
const NEU=new Set(['turn','pos','rt','clv','wick','day','rng','atr','bb','bw','opm']);
const nf=(v,u)=>v==null?'':(Math.abs(v)>=100||/일|위|분기/.test(u)?Math.round(v).toLocaleString('ko-KR'):v.toFixed(1)).replace('-','−');
const text=(c,mk)=>{const i=BY[c.k];if(i.O)return `${label(c)} ${c.s.map(v=>i.O.find(o=>o[0]===v)?.[1]).join('·')||'선택 없음'}`;const u=unit(i,mk),n=v=>v.toLocaleString('ko-KR').replace('-','−')+(u.length>2?' ':'')+u;return `${label(c)} ${c.a!=null&&c.b!=null?`${n(c.a)}~${n(c.b)}`:c.a!=null?n(c.a)+' 이상':c.b!=null?n(c.b)+' 이하':'값 있음'}`};
export const sentence=(L,mk)=>L.filter(c=>!c.off).map(c=>text(c,mk)+(c.not?' 제외':'')).join(', ');
/* 결과 표 */
const SKIP=new Set(['c','val','mc','st','rk']);
function table(res){const s=state(),mk=s.mk,seen=new Set(),L=cur().L.filter(c=>!c.off&&!SKIP.has(c.k)&&!(c.k==='ret'&&c.p==='1')&&!seen.has(c.k+c.p)&&seen.add(c.k+c.p)),X=new Map(res.out.map(x=>[x.id,x]));
  const cols=[{k:'n',t:'종목',l:1,fix:1,f:r=>`<span class="nmc">${star(r.id)}<span>${link(r.id,r.n)}<small>${esc(r.s)}</small></span></span>`,v:r=>r.n},{k:'c',t:'현재가',f:r=>price(r.c,mk)},{k:'r1',t:'1일',f:r=>p(r.r1)},
   ...L.map(c=>({k:'q_'+c.k+(c.p??''),t:label(c),d:BY[c.k].d,f:r=>fmt(c,valueOf(c,X.get(r.id)),mk),v:r=>valueOf(c,X.get(r.id))})),
   {k:'val',t:'거래대금',d:'종가×거래량 추정',f:r=>money(r.val,mk)},{k:'mc',t:'시가총액',f:r=>money(r.mc,mk)},{k:'st',t:'시세 단계',l:1,f:r=>stage(r)},{k:'rk',t:'주도주 순위',f:r=>r.rk?r.rk+'위':'<span class="mut">순위 밖</span>',v:r=>r.rk??null}];
  return grid('scr',cols,res.out.map(x=>x.r),s,{pick:1,label:'조건 검색 결과',none:'모든 조건을 만족하는 종목이 없습니다. 위에서 \'이 조건 없이\' 숫자가 큰 조건부터 범위를 넓혀 보세요.'})}
const cnt=(q,on,c,N)=>`<b>${q.n.toLocaleString('ko-KR')}</b>개 해당${on>1&&!c.off?`, 이 조건 없이 ${q.w.toLocaleString('ko-KR')}개`:''}${q.na?`, 자료 없음 ${q.na.toLocaleString('ko-KR')}`:''}`;
const hint=(c,X,mk)=>{const i=BY[c.k];if(i.O)return '';const d=spread(X,c,mk);return d?`오늘 하위 10% ${nf(d[0],i.u)} / 가운데 ${nf(d[1],i.u)} / 상위 10% ${nf(d[2],i.u)}`:''};
const head=(res,N)=>{const m=cur();return !m.L.length?'':`<p class="rs" aria-live="polite"><b class="kn">${res.out.length.toLocaleString('ko-KR')}</b>개 종목 <span class="mut">대상 ${N.toLocaleString('ko-KR')}개에서</span></p><p class="fine">${res.on?`${m.mode==='all'?'모두 만족':m.mode==='any'?'하나 이상 만족':`${res.need}개 이상 만족`}: ${esc(sentence(m.L,state().mk))}`:'켜진 조건이 없습니다.'}</p>`};
const results=(res,N)=>`${head(res,N)}${cur().L.length&&res.on?`${res.out.length?`<div class="ctl"><button class="btn" data-scr-group>결과를 관심 그룹으로 만들기</button></div>`:''}<div id="scgrid">${table(res)}</div>`:''}`;
function rowHtml(c,i,res,X,mk){const it=BY[c.k],u=unit(it,mk),d=(k,n)=>`data-scr="${i}.${k}" aria-label="${esc(label(c))} ${n}"`;
  return `<li class="qr ${c.off?'off':''}"><label class="qn"><input type="checkbox" ${d('on','사용')} ${c.off?'':'checked'}> <b>${esc(it.t)}</b></label><div class="qv">${it.P?`<select ${d('p','기간')}>${it.P.map(([v,t])=>`<option value="${v}" ${v===c.p?'selected':''}>${t}</option>`).join('')}</select>`:''}${it.O?`<span class="qo">${it.O.map(([v,t])=>`<button data-scr-o="${i}.${v}" aria-pressed="${c.s.includes(v)}">${t}</button>`).join('')}</span>`:`<input type="number" step="any" ${d('a','최소')} value="${c.a??''}" placeholder="제한 없음"><span>~</span><input type="number" step="any" ${d('b','최대')} value="${c.b??''}" placeholder="제한 없음"><span class="mut">${esc(u)}</span>`}<label class="ck"><input type="checkbox" ${d('not','제외')} ${c.not?'checked':''}> 해당하면 빼기</label></div><button class="ic" data-scr-del="${i}" aria-label="${esc(label(c))} 삭제">✕</button><p class="fine"><span data-cn="${i}">${cnt(res.S[i],res.on,c)}</span><span class="mut" data-hn="${i}">${hint(c,X,mk)}</span></p></li>`}
const screens=mk=>store().screens.filter(s=>(s.mk??'KR')===mk);
const same=(a,m)=>JSON.stringify([clean(a.L??a.cond),a.mode??'all',a.mode==='some'?a.need:0])===JSON.stringify([m.L,m.mode,m.mode==='some'?m.need:0]);
export const screenPage={title:'조건 검색',tab:'scan',
 html(){const s=state(),z=scan[s.mk],mk=s.mk,m=cur(),sg2=`<div class="ctl">${segs('scr.mk',mk,[['KR','한국'],['US','미국']])}</div>`;if(!z)return `<h1>조건 검색</h1>${topTabs('screen')}${sg2}${empty('탐색 자료를 불러오지 못했습니다. 30분 뒤 새로고침하세요.','fail')}`;
  const T=useT(mk),X=base(),res=search(X,m.L,{mode:m.mode,need:m.need,mk}),q=s.q.trim().toLowerCase(),L=ITEMS.filter(i=>q?(i.t+i.d+i.g).toLowerCase().includes(q):i.g===s.cat),sv=screens(mk),now=sv.find(x=>x.id===m.sid),use=k=>m.L.filter(c=>c.k===k).length;
  const why=s.cat==='실적·가치'&&mk==='US'?'미국 종목의 실적은 수집하지 않아 이 분류를 쓸 수 없습니다.':s.cat==='수급'&&mk==='US'?'투자자별 수급은 국내 종목만 있습니다.':s.cat==='수급'&&!LOCAL?'종목별 수급은 내 PC에서 쓰는 개인용에서만 걸 수 있습니다.':s.cat==='수급'&&!FL?'아직 받은 수급 자료가 없습니다.':'';
  return `<div class="pt"><h1>조건 검색</h1>${asof(mk)}</div>${topTabs('screen')}
  <div class="ctl">${segs('scr.mk',mk,[['KR','한국'],['US','미국']])}${mk==='KR'?sel('scr.exch',s.exch,[['','코스피·코스닥'],['KOSPI','코스피'],['KOSDAQ','코스닥']]):''}${sel('scr.sec',s.sec,[['','모든 섹터'],...z.secs.map(x=>[x.name,x.name])])}${mk==='KR'?`<label class="ck"><input type="checkbox" data-f="scr.wide" ${+s.wide?'checked':''}> 거래가 적은 종목도 포함(20일 평균 10억 원 미만)</label>`:''}${mk==='KR'&&listing?`<label class="ck"><input type="checkbox" data-f="scr.bad" ${+s.bad?'checked':''}> 관리종목·투자경고 등 빼기</label>`:''}</div>
  ${sv.length?`<div class="ctl"><span class="mut">저장한 검색</span>${sv.map(x=>`<span class="tagb ${x.id===m.sid?'on':''}"><button data-scr-load="${esc(x.id)}" aria-pressed="${x.id===m.sid}">${esc(x.name)}</button><button data-scr-rm="${esc(x.id)}" aria-label="${esc(x.name)} 삭제">✕</button></span>`).join('')}</div>`:''}
  <div class="qs"><section class="bx" aria-label="조건 고르기"><h2>조건 고르기</h2><input class="q" type="search" data-f="scr.q" value="${esc(s.q)}" placeholder="조건 찾기 (예: 신고가, PER)" aria-label="조건 찾기"><div class="pre" role="group" aria-label="조건 분류">${CATS.map(c=>`<button data-v="scr.cat=${c}" aria-pressed="${!q&&c===s.cat}">${c}</button>`).join('')}</div>${why&&!q?empty(why,'na'):''}<ul class="ql">${L.map(i=>`<li><button data-scr-add="${i.k}" ${avail(i,mk)?'':'disabled'}><span><b>${esc(i.t)}</b><small>${esc(i.d)}</small></span><span class="mut">${use(i.k)?`${use(i.k)}개 추가됨`:'추가'}</span></button></li>`).join('')||`<li>${empty('찾는 조건이 없습니다.')}</li>`}</ul></section>
  <section class="bx" aria-label="적용한 조건"><div class="hd"><h2>${now?`${esc(now.name)}${same(now,m)?'':' <small class="mut">바뀜</small>'}`:'적용한 조건'} <small class="mut">${m.L.length}개</small></h2>${m.L.length?`<div class="ctl qa">${now&&!same(now,m)?'<button class="btn" data-scr-save="1">바꾼 내용 저장</button>':''}<button class="btn" data-scr-save="0">${now?'다른 이름으로 저장':'이름 붙여 저장'}</button><button class="btn" data-scr-clear>모두 지우기</button></div>`:''}</div>
  ${m.L.length>1?`<div class="ctl">${segs('scr-mode',m.mode,[['all','모두 만족'],['some','일부만 만족'],['any','하나라도 만족']])}${m.mode==='some'?`<label class="ck"><input type="number" min="1" max="${m.L.length}" data-scr="m.need" value="${m.need}" aria-label="만족해야 하는 조건 수"> 개 이상</label>`:''}</div>`:''}
  ${T?'':empty(TT[mk]?.bad?'기술적 지표를 받지 못했습니다. 다음 갱신 뒤에 이동평균·보조지표 조건을 쓸 수 있습니다.':'지표를 불러오는 중입니다.',TT[mk]?.bad?'fail':'loading')}${m.L.some(c=>BY[c.k].n==='flow')?flowWarn()+(FL?`<p>${flowTag()}</p>`:''):''}
  ${m.L.length?`<ol class="qc">${m.L.map((c,i)=>rowHtml(c,i,res,X,mk)).join('')}</ol>`:empty('조건을 고르면 여기에 쌓이고, 아래에 맞는 종목이 바로 나옵니다.')}</section></div>
  <div id="scres">${results(res,X.length)}</div>
  <p class="fine">${scope()?`<b>${esc(scopeName(scope()))}</b> 안에서만 찾습니다. `:''}${z.d} ${z.prov==='live'?'장중 잠정값':'종가'} 기준이며 실시간이 아닙니다. 오늘 거래가 없는 종목은 뺍니다. 자료가 없는 종목은 그 조건을 만족하지 않은 것으로 봅니다. 찾은 종목은 조건에 맞는다는 뜻일 뿐 매수 신호가 아닙니다.</p>`},
 async after(){const s=state(),mk=s.mk,a=await tech(mk);let b=false;if(mk==='KR'&&!F.finAll&&(s.cat==='실적·가치'||cur().L.some(c=>BY[c.k].n==='fin'))){await ensureFin();b=!!F.finAll}const id=$('#panel').dataset.id;$$('#scgrid tr[data-pick]').forEach(e=>e.classList.toggle('on',e.dataset.pick===id&&!$('#panel').hidden));return a||b?'again':undefined}};
/* 숫자를 칠 때는 입력 칸을 다시 그리지 않고 개수와 결과만 바꾼다 */
function paint(){const s=state(),m=cur(),X=base(),res=search(X,m.L,{mode:m.mode,need:m.need,mk:s.mk});$('#scres').innerHTML=results(res,X.length);m.L.forEach((c,i)=>{const e=$(`[data-cn="${i}"]`);if(e)e.innerHTML=cnt(res.S[i],res.on,c)})}
let pt;export function screenInput(t){if(t.dataset.scr==null||t.type!=='number')return false;const [i,k]=t.dataset.scr.split('.'),m=cur(),v=t.value===''?null:+t.value;if(i==='m'){if(v>=1)m.need=Math.min(m.L.length,Math.round(v))}else if(m.L[i])m.L[i][k]=Number.isFinite(v)?v:null;clearTimeout(pt);pt=setTimeout(()=>{keep('scr');if($('#scres'))paint()},200);return true}
export function screenChange(t){if(t.dataset.scr==null)return false;if(t.type==='number')return true;const [i,k]=t.dataset.scr.split('.'),c=cur().L[i];if(!c)return true;if(k==='on'){t.checked?delete c.off:c.off=1}else if(k==='not'){t.checked?c.not=1:delete c.not}else c[k]=t.value;keep('scr');refresh();return true}
export function screenEvent(t,redraw){const c=s=>t.closest(s),s=state(),m=cur(),done=()=>{keep('scr');redraw();return true};let x;
  if(x=c('[data-v^="scr-mode="]')){m.mode=x.dataset.v.split('=')[1];return done()}
  if(x=c('[data-scr-add]')){m.L.push(fresh(x.dataset.scrAdd,s.mk));return done()}
  if(x=c('[data-scr-del]')){const i=+x.dataset.scrDel,[o]=m.L.splice(i,1);done();toast(`'${label(o)}' 조건을 뺐습니다`,'되돌리기',()=>{m.L.splice(i,0,o);keep('scr')});return true}
  if(x=c('[data-scr-o]')){const [i,v]=x.dataset.scrO.split('.'),o=m.L[i];o.s=o.s.includes(v)?o.s.filter(y=>y!==v):[...o.s,v];return done()}
  if(c('[data-scr-clear]')){const o=structuredClone(m);Object.assign(m,blankM());done();toast('조건을 모두 지웠습니다','되돌리기',()=>{Object.assign(m,o);keep('scr')});return true}
  if(x=c('[data-scr-save]')){const o={mk:s.mk,mode:m.mode,need:m.need,L:structuredClone(m.L)};if(x.dataset.scrSave==='1'){const a=store().screens.find(y=>y.id===m.sid);delete a.cond;Object.assign(a,o)}else{const n=prompt('검색 이름',sentence(m.L,s.mk).slice(0,30))?.trim();if(!n)return true;m.sid=newId();store().screens.push({id:m.sid,name:n.slice(0,30),...o})}save();done();toast('저장했습니다');return true}
  if(x=c('[data-scr-load]')){const a=store().screens.find(y=>y.id===x.dataset.scrLoad);if(a)Object.assign(m,{L:clean(a.L??a.cond),mode:['all','some','any'].includes(a.mode)?a.mode:'all',need:a.need>=1?+a.need:2,sid:a.id});return done()}
  if(x=c('[data-scr-rm]')){const L=store().screens,i=L.findIndex(y=>y.id===x.dataset.scrRm);if(i<0)return true;const [o]=L.splice(i,1);save();done();toast(`'${o.name}' 검색을 지웠습니다`,'되돌리기',()=>{store().screens.splice(i,0,o);save()});return true}
  if(c('[data-scr-group]')){const now=store().screens.find(y=>y.id===m.sid),ids=$('#scgrid')?search(base(),m.L,{mode:m.mode,need:m.need,mk:s.mk}).out.map(x=>x.r).sort((a,b)=>(b.val??0)-(a.val??0)):[],n=prompt(`${Math.min(100,ids.length)}개 종목을 담을 그룹 이름`,`${now?.name??'조건 검색'} ${scan[s.mk].d.slice(5)}`)?.trim();if(!n)return true;const g=addGroup(n);ids.slice(0,100).forEach(r=>addTo(g.id,r.id,infoOf(r.id)));redraw();toast(`'${g.name}' 그룹에 ${g.items.length}개를 담았습니다${ids.length>100?'(거래대금 상위 100개)':''}`);return true}
  return false}
