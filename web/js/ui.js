/* 화면 조각: 표, 단계 표시, 등급, 별표, 상태 문구 */
import {esc,sg,cls,sd,S} from './core.js';
import {scan,row,nameOf,hrefOf,mkOf,marketState} from './data.js';
import {store,save,starred} from './store.js';
export const STN={'-2':'판정 불가','-1':'관찰',0:'상승 준비',1:'첫 발산',2:'이튿날 검증',3:'상승 지속',4:'첫 조정',5:'재발산',6:'과열',7:'주도권 약화'};
export const p=(v,u='%',d=1)=>{if(v!=null)v+=Math.sign(v)*1e-9;return `<span class="${cls(v==null?0:Math.abs(v)<.5*10**-d?0:v)}">${sg(v,u,d)}</span>`};
export const money=(v,mk)=>v==null?'–':mk==='KR'?(Math.abs(v)>=1e12?(v/1e12).toFixed(Math.abs(v)>=1e13?0:1)+'조':Math.round(v/1e8).toLocaleString('ko-KR')+'억'):(Math.abs(v)>=1e12?'$'+(v/1e12).toFixed(2)+'T':Math.abs(v)>=1e9?'$'+(v/1e9).toFixed(1)+'B':'$'+Math.round(v/1e6)+'M');
export const price=(v,mk)=>v==null?'–':mk==='KR'?Math.round(v).toLocaleString('ko-KR')+'원':'$'+v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
export const stage=(r,full)=>{const c=r.st===2&&r.bo?({pass:' 통과',fail:' 실패',wait:' 대기'}[r.bo.ck]??''):r.st===4&&r.bo?.corr>1?'':'',n=(r.st===4&&r.bo?.corr>1?'재조정':STN[r.st])+c;return `<span class="sg s${r.st}" title="${esc(r.sn)}">${r.st>=0?`<i>${Array.from({length:8},(_,k)=>`<u class="${k===r.st?'on':k<r.st?'pa':''}"></u>`).join('')}</i>`:''}${esc(n)}</span>${full?`<small class="mut">${esc(r.sn)}</small>`:''}`};
export const grade=r=>r.g?`<b class="gr g${r.g}" ${r.gw?`title="${esc(r.gw)}"`:''}>${r.g}${r.gw?'<sup>*</sup>':''}</b>`:'<span class="mut">참고</span>';
export const star=id=>`<button class="star" data-star="${esc(id)}" aria-pressed="${starred(id)}" aria-label="${esc(nameOf(id))} 관심 등록">${starred(id)?'★':'☆'}</button>`;
export const moveBy=(a,b)=>a==null||b==null?'<span class="mut">–</span>':a===b?'<span class="mut">=</span>':b>a?`<span class="up">▲${b-a}</span>`:`<span class="dn">▼${a-b}</span>`;
export const link=(id,t)=>{const h=hrefOf(id);return h?`<a class="nmk" href="${h}">${esc(t??nameOf(id))}</a>`:`<span>${esc(t??nameOf(id))}</span>`};
export const box=(t,body,o={})=>`<section class="bx ${o.c||''}" ${o.id?`id="${o.id}"`:''}><div class="hd"><h2>${t}</h2>${o.r??''}</div>${body}</section>`;
export const empty=(t,k='none')=>`<p class="empty" data-state="${k}">${t}</p>`;
export const NA=(what,why)=>`<p class="empty" data-state="na"><b>데이터 미제공</b> ${what}. ${why}</p>`;
export const segs=(k,v,o)=>`<div class="seg" role="group">${o.map(([x,t])=>`<button data-v="${esc(k)}=${esc(x)}" aria-pressed="${String(x)===String(v)}">${esc(t)}</button>`).join('')}</div>`;
export const sel=(k,v,o,l)=>`<label class="fs">${l?`<span>${l}</span>`:''}<select data-f="${esc(k)}">${o.map(([x,t])=>`<option value="${esc(x)}" ${String(x)===String(v)?'selected':''}>${esc(t)}</option>`).join('')}</select></label>`;
/* 화면별 상태(필터·정렬). 새로고침과 뒤로가기 뒤에도 유지 */
/* 관심목록·탐색기는 마지막 그룹·정렬·필터를 기록에 남겨 프로그램을 껐다 켜도 유지한다 */
const HOLD={watch:['g','perf','sort','dir','f'],scan:['mk','sort','dir'],scr:['mk','KR','US','wide','bad','sort','dir']};const VS={};export function vs(k,def){if(!VS[k]){let x={};try{x=JSON.parse(sessionStorage.getItem('vs.'+k)||'{}')}catch{}VS[k]={...def,...(HOLD[k]?structuredClone(store().view?.[k]??{}):{}),...x}}else for(const a in def)if(VS[k][a]===undefined)VS[k][a]=structuredClone(def[a]);return VS[k]}
export const keep=k=>{try{sessionStorage.setItem('vs.'+k,JSON.stringify(VS[k]))}catch{}if(HOLD[k]&&VS[k]){const x=Object.fromEntries(HOLD[k].filter(a=>VS[k][a]!==undefined).map(a=>[a,structuredClone(VS[k][a])])),v=store().view??={};if(JSON.stringify(v[k])!==JSON.stringify(x)){v[k]=x;save()}}};
/* 정렬 표. cols: {k,t,f(row),v(row),l(왼쪽 정렬),h(모바일에서 숨김)} */
export function grid(key,cols,rows,st,o={}){
  const c=cols.find(c=>c.k===st.sort)??cols[0],d=st.dir??-1,val=c.v??(r=>r[c.k]),x=[...rows].sort((a,b)=>{const p=val(a),q=val(b);if(p==null||p!==p)return q==null||q!==q?0:1;if(q==null||q!==q)return -1;return (p<q?-1:p>q?1:0)*d}),n=st.more||o.n||60;
  if(!x.length)return empty(o.none||'조건에 맞는 종목이 없습니다.');
  return `<div class="scroll gridw" tabindex="0" role="region" aria-label="${esc(o.label||'표')}"><table class="grid"><thead><tr>${cols.map(c=>`<th class="${c.l?'l':''} ${c.h?'mh':''} ${c.fix?'fx':''}" aria-sort="${c.k===st.sort?(d<0?'descending':'ascending'):'none'}">${c.nos?esc(c.t):`<button data-sort="${key}:${c.k}" title="${esc(c.d||c.t)}">${esc(c.t)}${c.k===st.sort?(d<0?' ↓':' ↑'):''}</button>`}</th>`).join('')}</tr></thead><tbody>${x.slice(0,n).map(r=>`<tr ${o.pick?`data-pick="${esc(r.id)}"`:''}>${cols.map(c=>`<td class="${c.l?'l':''} ${c.h?'mh':''} ${c.fix?'fx':''}">${c.f(r)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>${x.length>n?`<button class="btn" data-more="${key}">${x.length-n}개 더 보기</button>`:''}`}
export const asof=mk=>{const z=scan[mk],s=marketState(mk);if(!z)return `<span class="chip bad">${mk==='KR'?'한국':'미국'} 탐색 자료를 불러오지 못했습니다</span>`;return `<span class="asof"><b>${mk==='KR'?'한국':'미국'}</b> ${z.d} <span class="chip ${z.prov?'pv':''}">${s.label}</span>${s.late?`<span class="chip bad">${Math.round(s.age)}시간 전 자료</span>`:''}</span>`};
export const kst=t=>new Date(t*1e3).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
export const uniLine=mk=>{const z=scan[mk];return z?`<p class="fine">${esc(z.uni)}. 대상 ${z.n}개, 유효 ${z.valid}개(${(z.valid/z.n*100).toFixed(1)}%), 순위 대상 ${z.ok}개${z.minval?'(20일 평균 거래대금 10억 원 이상)':''}, 시가총액 확보 ${z.mcap}개. 거래대금은 종가×거래량 추정${z.prov?', 오늘 거래량은 30분봉으로 추정한 잠정치':''}. 가격은 액면분할을 반영하고 배당은 넣지 않은 현지 통화 기준입니다. ${kst(z.at)} 계산, 산식 ${z.ver}.</p>`:''};
export const TH={score:'점수 80점 이상',rank:'순위'};
