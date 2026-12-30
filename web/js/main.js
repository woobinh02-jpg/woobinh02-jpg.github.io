/* 시작점: 화면 틀, 주소 처리, 이벤트, 갱신 */
import {$,$$,esc,mem,ui,S,G,last,num,chg,unit,dg,sg,cls,code,openS,opt,drawNews,draw,dlg,spark} from './core.js';
import {ensureFin,scan,status,loadBase,loadScan,loadLate,row,hrefOf,find,secOf,ETF_ALIAS,nameOf} from './data.js';
import {LOCAL,connect,onSync,api} from './local.js';import {loadFlow,setFstate,FL} from './flow.js';import {adminEvent,adminChange,firstRun,poll} from './admin.js';
import {store,save,toggleStar,setWeight,onSave,reload,KEY,tabs,scope,setScope,scopeName,notePrefs,groupsOf} from './store.js';
import {vs,keep,p,STN,kst,star,empty} from './ui.js';
import {redraw as redrawCharts} from './chart.js';
import {homePage,marketPage,macroPage,flowPage,feedPage,homeEvent,homeChange} from './home.js';
import {scanPage,openPanel,closePanel,condEvent,scanKey} from './scan.js';
import {screenPage,screenEvent,screenInput,screenChange} from './screen.js';
import {comparePage,openCompare,cmpEvent} from './compare.js';
import {watchPage,watchEvent,groupDialog,infoOf,cur,addBar,undoToast,setGroupBench} from './watch.js';
import {sectorsPage,sectorDetail} from './sector.js';
import {stocksPage,stockDetail} from './stock.js';
import {replayPage,monthlyPage,tradesPage,notesEvent,notePerf} from './notes.js';import {thesisPage,loadThesis,thesisEvent,thesisChange,thesisTab,related} from './thesis.js';
import {loadResearch,researchEvent,researchChange} from './research.js';import {guruPage,guruEvent,guruChange} from './guru.js';import {loadExtra,libEvent,libChange,tgPoll} from './lib.js';import {askDialog} from './hyp.js';
import {settingsPage,settingsEvent,settingsChange,signals} from './settings.js';
const PAGES={today:homePage,market:marketPage,macro:macroPage,sectors:sectorsPage,flow:flowPage,scan:scanPage,screen:screenPage,guru:guruPage,stock:stocksPage,watch:watchPage,compare:comparePage,notes:thesisPage,thesis:thesisPage,replay:replayPage,monthly:monthlyPage,trades:tradesPage,feed:feedPage,settings:settingsPage};
const ALIAS={sector:'sectors',news:'feed',home:'today','':'today'};
let page=null,ready=false,seq=0;
/* 주소 → 화면. 예전 주소(#today, #stock-005930, #sector-kr-semi 등)를 그대로 받는다 */
function resolve(h){h=ALIAS[h]??h;if(PAGES[h])return PAGES[h];
  if(h.startsWith('stock-')){const c=h.slice(6),id=Object.keys(G.companies).find(i=>S[i]&&code(i)===c)??scan.KR?.rows.find(r=>code(r.id)===c)?.id??scan.US?.rows.find(r=>code(r.id)===c)?.id;if(!id&&scan.KR&&!lateDone)return {title:'종목',tab:'stock',html:()=>empty('종목을 찾는 중입니다.','loading')};if(id)return stockDetail(id);return {title:'종목 없음',tab:'stock',html:()=>`<h1>${esc(c.toUpperCase())}</h1><p class="empty" data-state="na"><b>수집 대기</b> 아직 수집하지 않는 종목입니다. 수집 대상에 넣는 방법은 <a href="#settings">설정</a>에 있습니다.</p>`}}
  if(h.startsWith('sector-')){const e=Object.keys(G.sectors).find(i=>S[i]&&G.sectors[i].slug===h.slice(7));if(e){const s=S[e],n=scan[s.region]?.secs.find(z=>z.name===s.name||ETF_ALIAS[z.name]===s.name)?.name??s.name;return sectorDetail(s.region,n,e)}const m=h.match(/^sector-(kr|us)-b-(.+)$/);if(m)return sectorDetail(m[1].toUpperCase(),decodeURIComponent(m[2]),null)}
  return homePage}
/* 순위에 있는 종목이면 나머지 종목 자료를 기다리지 않는다 */
const resolvable=()=>{const c=location.hash.slice(7);return ['KR','US'].some(m=>scan[m]?.rows.some(r=>code(r.id)===c))};
export async function refresh(){if(!ready)return;const n=++seq,main=$('#main'),f=document.activeElement,fk=f&&main.contains(f)?(f.dataset.f?`[data-f="${f.dataset.f}"]`:f.dataset.v?`[data-v="${CSS.escape(f.dataset.v)}"]`:f.dataset.sort?`[data-sort="${CSS.escape(f.dataset.sort)}"]`:['scr','scrO','scrAdd'].map(k=>f.dataset[k]!=null&&`[data-${k==='scr'?'scr':k==='scrO'?'scr-o':'scr-add'}="${CSS.escape(f.dataset[k])}"]`).find(Boolean)??null):null,pos=f?.selectionStart,open=$$('details[open][data-note]',main).map(d=>d.dataset.note),wx=$$('.gridw',main).map(g=>g.scrollLeft);
  try{main.innerHTML=page.html()}catch(e){console.error(e);main.innerHTML='<p class="empty" data-state="fail">화면을 그리지 못했습니다. 새로고침하세요.</p>'}
  document.title=(page.title==='홈'?'':page.title+' | ')+'Market Screener';$$('[data-tab]').forEach(a=>a.dataset.tab===page.tab?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
  open.forEach(i=>{const d=$(`[data-note="${i}"]`,main);if(d)d.open=true});$$('.gridw',main).forEach((g,i)=>g.scrollLeft=wx[i]||0);if(fk){const e=$(fk,main);if(e){e.focus({preventScroll:true});if(pos!=null&&e.type==='search')e.setSelectionRange(pos,pos)}}
  tape();scopeBox();drawNews();draw();try{const r=await page.after?.();if(r==='again'&&n===seq)return refresh()}catch(e){console.error(e)}}
/* 앞뒤로 갈 때 스크롤 위치 되돌리기 */
history.scrollRestoration='manual';const pos=(()=>{try{return JSON.parse(sessionStorage.getItem('pos')||'{}')}catch{return {}}})();let key=history.state?.k,busy=false;const setKey=()=>{key='k'+Date.now().toString(36)+Math.random().toString(36).slice(2,5);history.replaceState({k:key},'')};if(!key)setKey();
addEventListener('scroll',()=>{if(!busy){pos[key]=scrollY}},{passive:true});addEventListener('pagehide',()=>{try{sessionStorage.setItem('pos',JSON.stringify(Object.fromEntries(Object.entries(pos).slice(-60))))}catch{}});
async function route(first){if(location.hash==='#main'||!ready)return;closePanel();document.body.classList.remove('mn');if(dlg.open)dlg.close();const back=history.state?.k;if(back)key=back;else setKey();if(/^#(stock|sector)-/.test(location.hash))await ensureFin();if(/^#stock-/.test(location.hash)&&!lateDone&&!resolvable()){later();await late}page=resolve(location.hash.slice(1));busy=true;const y=back?pos[key]??0:0,n=seq+1,go=()=>scrollTo(0,y);const job=refresh();go();await job;if(seq===n||y)go();requestAnimationFrame(()=>{go();busy=false});if(!first&&!back)$('#main').focus({preventScroll:true})}
addEventListener('hashchange',()=>route());
/* 보기 범위: 전체 시장, 관심목록 전체, 그룹 하나 */
let lateDone=false,late=null;
function scopeBox(){const e=$('#scope'),v=scope();if(document.activeElement===e)return;e.innerHTML=[['','전체 시장 보기'],['*','관심목록만 보기'],...tabs().map(g=>[g.id,'그룹: '+g.name])].map(([k,t])=>`<option value="${esc(k)}" ${k===v?'selected':''}>${esc(t)}</option>`).join('');e.classList.toggle('on',v!=='')}
function changeScope(v){setScope(v);if(v&&v!=='*'){const g=store().groups.find(g=>g.id===v);if(g?.items.length){Object.assign(vs('cmp',{}),{ids:['grp:'+v]});keep('cmp')}Object.assign(vs('watch',{}),{g:v});keep('watch')}else{const c=vs('cmp',{});if(c.ids?.[0]?.startsWith('grp:')&&c.ids.length===1){c.ids=[];keep('cmp')}}const s=vs('scan',{});if(s.grp){s.grp='';keep('scan')}refresh();toast(v?`${scopeName(v)}만 보입니다. 순위와 수집 대상은 그대로입니다`:'전체 시장을 보입니다')}
/* 상단 지표 */
function tape(){const t=store().tape.filter(i=>S[i]);$('#tape').innerHTML=t.map(k=>{const s=S[k],v=chg(s,1);return `<button data-id="${esc(k)}"><b>${esc(s.name)}</b><span>${num(s)}</span><span class="${cls(v)}">${sg(v,unit(s),dg(s))}</span>${spark(s,30)}</button>`}).join('');const n=signals().length;$$('[data-badge]').forEach(b=>{b.textContent=n||'';b.hidden=!n})}
/* 검색 창과 고르기 창 */
export function pick(title,cb,multi,raw,bar){dlg.innerHTML=`<button class="ic x" data-close aria-label="닫기">✕</button><h2>${esc(title)}</h2>${bar?`<div class="ctl addb">${addBar()}</div>`:''}<input class="q" id="sq" type="search" placeholder="이름, 코드, 티커" aria-label="검색어" autocomplete="off"><div class="res"></div>`;if(!dlg.open)dlg.showModal();const q=$('#sq'),f=()=>{const x=find(q.value,14);$('.res',dlg).innerHTML=x.map(r=>`<div class="rr"><button data-pk="${esc(r.id)}"><span>${esc(r.n)} <small class="mut">${esc(r.sub)}</small></span><span>${row(r.id)?.rk?row(r.id).rk+'위':''}</span></button>${star(r.id)}</div>`).join('')||(raw&&/^[\w.^=-]{1,15}$/.test(q.value.trim())?`<button data-raw><span>${esc(q.value.trim().toUpperCase())}을(를) 수집 대기로 담기</span></button>`:'<p class="empty">찾는 항목이 없습니다. 아직 수집하지 않는 종목일 수 있습니다.</p>')};q.oninput=f;q.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('.res [data-pk],.res [data-raw]',dlg)?.click()}};$('.res',dlg).onclick=e=>{const b=e.target.closest('[data-pk]'),w=e.target.closest('[data-raw]');if(b)cb(b.dataset.pk);else if(w)raw(q.value.trim());else return;if(!multi||w)dlg.close();else toast('추가했습니다')};f();q.focus()}
const search=()=>pick('통합 검색',id=>{const h=hrefOf(id);if(h){dlg.close();location.hash=h}else openS(id)},false,null,true);
let tt;export function toast(t,label,act){const e=$('#toast');e.textContent=t;if(act){const b=document.createElement('button');b.textContent=label;b.onclick=()=>{act();e.hidden=true;refresh()};e.append(' ',b)}if(dlg.open)dlg.append(e);else document.body.append(e);e.hidden=false;clearTimeout(tt);tt=setTimeout(()=>e.hidden=true,act?9000:2600)}
dlg.addEventListener('close',()=>document.body.append($('#toast')));
export function download(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:type+';charset=utf-8'}));a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),4000)}
/* 이벤트: 한곳에서 받아 화면별 처리기로 넘긴다 */
const root=document.documentElement,theme=()=>{root.dataset.theme=root.dataset.theme==='light'?'dark':'light';mem.set('theme',root.dataset.theme);if(LOCAL)notePrefs()},hue=()=>{if(root.dataset.hue){delete root.dataset.hue;mem.set('hue','')}else{root.dataset.hue='global';mem.set('hue','1')}if(LOCAL)notePrefs()};
const setV=(k,v)=>{const [a,b]=k.split('.');vs(a,{})[b]=v;if(a!=='scan'||b!=='more')delete vs(a,{}).more;keep(a)};
document.addEventListener('click',e=>{const t=e.target,c=s=>t.closest(s);let x;if(!ready&&!c('#theme,#hue,#side'))return;
  if(c('[data-close]')||t===dlg)return dlg.close();if(c('#theme,[data-theme-t]'))return theme();if(c('#hue,[data-hue-t]'))return hue();if(c('#find'))return search();
  if(c('#side')){if(innerWidth<900)document.body.classList.toggle('mn');else{root.dataset.side=root.dataset.side==='min'?'':'min';mem.set('side',root.dataset.side);if(LOCAL)notePrefs()}return}if(c('#moreb')){document.body.classList.toggle('mn');return}if(t.id==='shade'){document.body.classList.remove('mn');return}
  if(x=c('[data-star]')){e.preventDefault();const i=x.dataset.star,on=toggleStar(i,infoOf(i));$$(`[data-star="${CSS.escape(i)}"]`).forEach(b=>{b.textContent=on?'★':'☆';b.setAttribute('aria-pressed',on)});on?toast(`'${groupsOf(i)[0].name}' 그룹에 담았습니다`):undoToast(store().trash[0].id);if($('main .wl')||scope()||page===stocksPage&&['mine','not'].includes(vs('stocks',{}).f))refresh();return}
  if(x=c('[data-ask]'))return askDialog(JSON.parse(x.dataset.ask),()=>{refresh();toast('질문을 저장했습니다. 투자노트의 가설 검증에서 볼 수 있습니다')});
  if(thesisEvent(t)||libEvent(t))return;if(x=c('[data-gscope]'))return changeScope(x.dataset.gscope);
  if(c('[data-panelclose]'))return closePanel();if(x=c('[data-panel]')){e.preventDefault();return void openPanel(x.dataset.panel)}
  if(x=c('[data-cmp]'))return openCompare(x.dataset.cmp);if(x=c('[data-cmpset]')){openCompare(x.dataset.cmpset);return}if(x=c('[data-gadd]'))return groupDialog(x.dataset.gadd,()=>{refresh();toast('저장했습니다')});
  if(x=c('[data-sort]')){const [k,f]=x.dataset.sort.split(':'),s=vs(k,{});s.dir=s.sort===f?-(s.dir??-1):f==='rk'||f==='n'?1:-1;s.sort=f;keep(k);return refresh()}if(x=c('[data-more]')){const s=vs(x.dataset.more,{});s.more=(s.more||60)+120;keep(x.dataset.more);return refresh()}
  for(const h of [homeEvent,condEvent,screenEvent,researchEvent,guruEvent,cmpEvent,watchEvent,notesEvent,adminEvent,settingsEvent])if(h(t,refresh))return;
  if(x=c('[data-v]:not([data-set])')){const i=x.dataset.v.indexOf('=');if(x.dataset.v.startsWith('th.sec=')&&thesisTab(x.dataset.v.slice(7)))return;setV(x.dataset.v.slice(0,i),x.dataset.v.slice(i+1)==='0'?0:x.dataset.v.slice(i+1));return refresh()}
  /* 기존 화면의 조작 */
  if(x=c('[data-set]')){ui[x.dataset.set]=x.dataset.v;ui.news=40;return refresh()}if(t.id==='more'){ui.news+=40;return drawNews()}if(x=c('.cr button')){$$('button',x.parentNode).forEach(z=>z.setAttribute('aria-pressed',z===x));return draw()}
  if(x=c('[data-jump]'))return document.getElementById(x.dataset.jump)?.scrollIntoView();if(x=c('[data-go]')){const g=x.dataset.go;return g.startsWith('id:')?openS(g.slice(3)):void(location.hash=g)}
  if(x=c('[data-id]')){const h=hrefOf(x.dataset.id);if(h){if(dlg.open)dlg.close();location.hash=h;return}return openS(x.dataset.id)}
  if((x=c('[data-pick]'))&&!c('a,button,input'))return void openPanel(x.dataset.pick)});
let it;document.addEventListener('input',e=>{const t=e.target;if(screenInput(t))return;if(t.id==='nq'){ui.q=t.value;return drawNews()}if(t.dataset.f&&t.type==='search'){setV(t.dataset.f,t.value);clearTimeout(it);it=setTimeout(refresh,160)}else if(t.closest?.('[data-admin]'))return;if(t.dataset.mon){const [m,k]=t.dataset.mon.split('|');(store().months[m]??={})[k]=t.value;save()}if(t.dataset.memo){const i=cur().items.find(i=>i.id===t.dataset.memo);if(i){i.memo=t.value;save()}}});
document.addEventListener('change',e=>{const t=e.target;if(!ready)return;if(thesisChange(t)||libChange(t)||screenChange(t)||researchChange(t,refresh)||guruChange(t,refresh))return;if(t.dataset.wt)return setWeight(cur().id,t.dataset.wt,+t.value),refresh();if(t.id==='scope'){t.blur();return changeScope(t.value)}if(t.dataset.f==='watch.b'){setGroupBench(t.value);return refresh()}if(homeChange(t,refresh)||adminChange(t,refresh)||settingsChange(t,refresh))return;if(t.dataset.f&&t.type!=='search'){setV(t.dataset.f,t.type==='checkbox'?(t.checked?1:0):t.value);refresh()}});
document.addEventListener('toggle',e=>{if(e.target.dataset?.note&&e.target.open)$$('[data-nperf]',e.target).forEach(notePerf)},true);
let dragId=null;document.addEventListener('dragstart',e=>{dragId=e.target.closest?.('[data-drag]')?.dataset.drag??null});document.addEventListener('dragover',e=>{if(dragId&&e.target.closest('[data-drag]'))e.preventDefault()});document.addEventListener('drop',e=>{const r=e.target.closest?.('[data-drag]');if(!dragId||!r)return;e.preventDefault();const g=cur(),to=g.items.findIndex(i=>i.id===r.dataset.drag);import('./store.js').then(m=>{m.move(g.id,dragId,to);dragId=null;refresh()})});
document.addEventListener('keydown',e=>{if(ready&&(page===scanPage||page===screenPage||page===guruPage)&&!dlg.open&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)&&scanKey(e))return;if(e.key==='/'&&!/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)&&!dlg.open&&ready){e.preventDefault();search()}if(e.key==='Escape'&&!dlg.open)closePanel()});
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(redrawCharts,150)});addEventListener('storage',e=>{if(e.key===KEY){reload();if(!dlg.open)refresh()}});
/* 시작과 5분마다 확인 */
function fresh(){const o=['KR','US'].map(m=>scan[m]?`${m==='KR'?'한국':'미국'} 순위 ${kst(scan[m].at)}`:`${m==='KR'?'한국':'미국'} 순위 실패`).join(', ');$('#fresh').textContent=`시세 ${kst(status.at)}, ${o} 갱신(한국시간)`+(status.failed.length?`, ${status.failed.length}개 지표는 직전 정상값`:'')+(status.error?', 지금 새 자료를 받지 못해 화면의 값은 이전 것입니다':'')}
const later=()=>{const n=loadLate();if(n===late)return;lateDone=false;late=n;n.then(()=>{lateDone=true;if(page&&!dlg.open&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName)&&page!==settingsPage){if(location.hash.startsWith('#stock-'))page=resolve(location.hash.slice(1));refresh()}})};
async function boot(){if(LOCAL){document.body.classList.add('pc');try{await connect();onSync(t=>{if(t)toast(t);if(!dlg.open)refresh()});setFstate((await api('state')).flow)}catch(e){console.warn(e.message)}}
  try{await loadBase()}catch(e){if(LOCAL)return firstRun($('#main'),()=>location.reload());console.error(e);$('#main').innerHTML='<p class="empty" data-state="fail">데이터를 불러오지 못했습니다. 인터넷 연결을 확인하고 새로고침하세요.</p>';return}
  await loadScan();if(LOCAL)await loadFlow(true);await loadResearch();await loadThesis();await loadExtra();opt.rel=id=>'<h3 style="margin-top:18px">관련 가설</h3>'+related(id);ready=true;fresh();await route(true);setTimeout(later,600);if(LOCAL){poll(()=>ready&&page===settingsPage);setInterval(()=>!document.hidden&&page===settingsPage&&tgPoll(),4000)}}
async function check(){if(!ready||document.hidden)return;const a=status.at,b=scan.KR?.at,c=scan.US?.at,d=FL?.at;try{await loadBase();await loadScan();await loadResearch();await loadThesis();await loadExtra();if(LOCAL){await loadFlow(true);setFstate((await api('state')).flow)}later();fresh();if((a!==status.at||b!==scan.KR?.at||c!==scan.US?.at||d!==FL?.at)&&page!==settingsPage&&!dlg.open&&$('#panel').hidden&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName))refresh()}catch{status.error=1;fresh()}}
setInterval(check,LOCAL?60000:300000);export {check};
boot();
