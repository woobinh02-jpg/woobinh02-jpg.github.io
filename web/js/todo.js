/* 오늘 할 일: 내 기록과 오늘 자료를 견줘 지금 확인할 것만 모은다. 매수·매도를 권하지 않고, 해당하는 것이 없으면 비워 둔다 */
import {esc,F,sd,today} from './core.js';
import {row,nameOf} from './data.js';
import {store} from './store.js';
import {link,empty,p} from './ui.js';import {closeTrade} from './calc.js';import {all} from './thesis.js';import {dueNotes} from './notes.js';import {progress} from './work.js';
const RISK=/유상증자|전환사채|신주인수권|교환사채|감자|횡령|배임|소송|불성실|거래정지|상장폐지|관리종목|최대주주변경|영업정지|회생/;
export function todos(now=today()){const s=store(),o=[],D=new Date(now+'T00:00:00Z'),ago=(d,n)=>d&&(D-new Date(d+'T00:00:00Z'))/864e5<=n&&d<=now,H=s.trades.filter(t=>t.fills?.length).map(t=>({t,c:closeTrade(t)})).filter(x=>x.c.open&&!x.c.error),hid=new Set(H.map(x=>x.t.target).filter(Boolean)),wid=new Set(s.groups.flatMap(g=>g.items.map(i=>i.id)));const fil=id=>(F.corps?.[id]?.filings??[]).filter(f=>ago(f.d,3));
  for(const {t} of H){const r=t.target&&row(t.target);if(!r)continue;const f=fil(t.target),bad=f.find(x=>RISK.test(x.t));if(bad)o.push([1,'보유',`${link(r.id)} 공시 확인: <a href="${esc(bad.u)}" target="_blank" rel="noopener">${esc(bad.t.slice(0,50))}</a>`]);if(r.ma?.[0]===false)o.push([2,'보유',`${link(r.id)} 20일선 아래(20일 ${p(r.r20)}). ${t.why?`살 때 적은 기준: “${esc(t.why.slice(0,60))}”`:'살 때 파는 기준을 적지 않았습니다. <a href="#trades">기준 적기</a>'}`]);if(!bad&&f[0])o.push([3,'보유',`${link(r.id)} 새 공시: <a href="${esc(f[0].u)}" target="_blank" rel="noopener">${esc(f[0].t.slice(0,50))}</a>`])}
  for(const id of wid)if(!hid.has(id)){const f=fil(id),b=f.find(x=>RISK.test(x.t));if(b)o.push([3,'관심',`${link(id)} 공시 확인: <a href="${esc(b.u)}" target="_blank" rel="noopener">${esc(b.t.slice(0,50))}</a>`])}
  const mine=h=>['user','fork'].includes(h.kind)||hid.has(h.obj)||wid.has(h.obj);for(const h of all().filter(h=>h.st==='open'&&mine(h)&&(h.state==='void'||h.due<=now)).slice(0,4))o.push([h.state==='void'?1:2,'가설',`<a href="#thesis" data-th="${esc(h.id)}|1">${esc(h.q.slice(0,60))}</a> ${h.state==='void'?'무효화 조건에 닿았습니다':'오늘까지입니다'}`]);
  for(const n of dueNotes().slice(0,3))o.push([2,'메모',`<a href="#thesis">${esc(n.title)}</a> 검토일이 됐습니다`]);
  const nr=s.trades.filter(t=>t.fills?.length&&!closeTrade(t).open&&!t.post?.trim()).length;if(nr)o.push([4,'복기',`판 뒤 사후 평가를 적지 않은 매매 ${nr}건. <a href="#trades">복기하기</a>`]);
  const pm=new Date(D);pm.setUTCDate(0);const m=pm.toISOString().slice(0,7);if((s.acct??[]).length&&+now.slice(8)<=10&&!s.acct.some(a=>a.m===m))o.push([4,'계좌',`${+m.slice(5)}월 말 자산을 적으면 코스피와 비교합니다. <a href="#book">적기</a>`]);
  for(const [id,w] of Object.entries(s.rw??{}))if(row(id)&&progress(id)<10&&progress(id)>0&&!ago(w.ed,6))o.push([5,'조사',`${link(id)} 조사가 ${progress(id)}/10에서 멈춰 있습니다(${sd(w.ed)})`]);
  return o.sort((a,b)=>a[0]-b[0]).slice(0,10)}
export const todoBox=()=>{const L=todos();return L.length?`<ul class="tdl2">${L.map(([k,t,h])=>`<li><span class="chip ${k===1?'bad':k===2?'pv':''}">${t}</span><span>${h}</span></li>`).join('')}</ul>`:empty('보유·관심 종목과 가설에서 오늘 바로 확인할 것이 없습니다.')+'<p class="fine">보유 매매, 관심 종목, 직접 남긴 가설이 있으면 위험 공시와 기한, 20일선 이탈, 빠진 복기를 여기에 모읍니다.</p>'};
