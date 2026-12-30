/* 데이터 불러오기. 첫 화면에 필요한 것만 먼저 받고 상세·과거 기록은 필요할 때 받는다 */
import {S,L,G,F,setData,code} from './core.js';
import {LOCAL} from './local.js';
/* 분기 실적은 용량이 커서 종목·섹터 상세를 열 때만 받는다 */
export async function ensureFin(){if(F.finAll)return;const d=await get('dart_fin.json').catch(()=>null);if(!d)return;for(const i in d){const c=F.corps[i]??={filings:[],insider:0,fin:[]};if(!c.fin.length)c.fin=d[i].q;c.eq=d[i].eq}F.finAll=true}
/* 상장 종목 구분(개인용, 키움 종목정보): 우선주·스팩·리츠·거래정지 */
export let listing=null;export const localName=id=>listing?.k[id.slice(0,6)]?.[4]??null;
export const scan={KR:null,US:null,model:null,err:{}};
export let status={at:0,failed:[],error:null};
const cache=new Map();
export const get=(p,fresh)=>{if(!fresh&&cache.has(p))return cache.get(p);const q=fetch('data/'+p,{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error(p+' '+r.status);return r.json()});cache.set(p,q);q.catch(()=>cache.delete(p));return q};
export async function loadBase(){
  const n=['series','config'],opt={hypotheses:{trials:[],board:[],since:'',replay_from:'',at:0},news:{at:0,items:[]},econ:{at:0,items:[],cot:[],flow:null,on:{},failed:[]},calendar:{events:[]},dart:{on:false,corps:{}}},[[a,c],[h,nw,e,k,f]]=await Promise.all([Promise.all(n.map(x=>get(x+'.json',true))),Promise.all(Object.keys(opt).map(x=>get(x+'.json',true).catch(()=>opt[x])))]);
  setData({S:Object.fromEntries(a.series.map(s=>[s.id,s])),L:a.series,H:h,N:nw,G:c,E:e,K:k,F:f,meta:a});status={...status,at:a.at,failed:a.failed,error:null};return a}
export async function loadScan(){const was=['KR','US'].map(m=>scan[m]?.at).join();
  scan.model=await get('scan/model.json',true).catch(()=>null);
  await Promise.all(['KR','US'].map(async m=>{try{const x=await get(`scan/latest-${m}.json`,true);x.by=new Map(x.rows.map(r=>[r.id,r]));x.rows.forEach(r=>{r.mk=m;r.x20=r.mx20});scan[m]=x;delete scan.err[m]}catch(e){scan.err[m]=String(e.message);console.warn('탐색기 자료 없음',m)}}));if(was!==['KR','US'].map(m=>scan[m]?.at).join())for(const k of [...cache.keys()])if(/^scan\/(px|detail|tech|days|after|dates|study|monthly)/.test(k))cache.delete(k)}
/* 첫 화면 뒤에 받는 것: 순위에 없는 종목, 전체 공시, 종목 구분 */
let lateAt='',lateJob=null;export function loadLate(){const k=['KR','US'].map(m=>scan[m]?.at).join()+status.at;if(lateJob&&lateAt===k)return lateJob;lateAt=k;return lateJob=(async()=>{const [a,b,d,l]=await Promise.all([...['KR','US'].map(m=>scan[m]?.more?get(`scan/rest-${m}.json`,true).catch(()=>null):null),get('dart_all.json',true).catch(()=>null),LOCAL?get('listing.json',true).catch(()=>null):null]);
  for(const [m,x] of [['KR',a],['US',b]]){const z=scan[m];if(x&&z&&x.at===z.at&&!z.full){for(const r of x.rows)if(!z.by.has(r.id)){r.mk=m;r.x20=r.mx20;z.rows.push(r);z.by.set(r.id,r)}z.full=true}}
  if(d&&F)for(const i in d.fil){const c=F.corps[i]??={filings:[],insider:0,fin:[]};if(!c.filings.length)c.filings=d.fil[i]}listing=l;return true})()}
export const row=id=>scan.KR?.by.get(id)??scan.US?.by.get(id)??null;
export const mkOf=id=>row(id)?.mk??S[id]?.region??(id.startsWith('sec:')?id.slice(4,6):'US');
export const nameOf=id=>S[id]?.name??row(id)?.n??(id.startsWith('sec:')?id.slice(7)+' 바스켓':id);
export const hrefOf=id=>{if(!id)return null;if(id.startsWith('sec:'))return secHref(id.slice(4,6),id.slice(7));if(G.sectors[id])return '#sector-'+G.sectors[id].slug;if(G.companies[id]||row(id))return '#stock-'+code(id);return null};
/* 바스켓 섹터 이름 ↔ 대표 ETF */
export const ETF_ALIAS={'철강·금속':'철강','AI 전력설비':'AI 전력설비'};
export const etfOf=(mk,name)=>Object.keys(G.sectors).find(i=>S[i]?.region===mk&&S[i].name===(ETF_ALIAS[name]??name));
export const secHref=(mk,name)=>{const e=etfOf(mk,name);return e?'#sector-'+G.sectors[e].slug:`#sector-${mk.toLowerCase()}-b-${encodeURIComponent(name)}`};
export const secOf=(mk,name)=>scan[mk]?.secs.find(z=>z.name===name);
export const basketOfEtf=id=>{const s=S[id];return s&&scan[s.region]?.secs.find(z=>z.name===s.name||ETF_ALIAS[z.name]===s.name)};
export const BENCH=[['^KS11','KOSPI'],['069500.KS','KOSPI200 (ETF)'],['^KQ11','KOSDAQ'],['229200.KS','KOSDAQ150 (ETF)'],['^GSPC','S&P 500'],['^IXIC','NASDAQ'],['^NDX','NASDAQ 100'],['^SOX','SOX'],['^RUT','러셀 2000'],['HG=F','구리']];
/* 어떤 대상이든 {id,name,d,v,mk,cur} 시계열로 */
const lagMk=id=>{const s=S[id];return /\.(KS|KQ)$/.test(id)||['^KS11','^KQ11'].includes(id)||id.startsWith('sec:KR')||(s&&s.region==='KR')?'KR':s&&s.region==='ASIA'?'KR':'US'};
export async function series(id){
  if(id.startsWith('sec:')){const mk=id.slice(4,6),z=secOf(mk,id.slice(7)),dy=await get(`scan/days-${mk}.json`);if(!z)throw Error('섹터 자료 없음');return {id,name:z.name+' 바스켓',d:dy.d.slice(-z.ix.length),v:z.ix,mk,cur:mk==='KR'?'원':'$',note:'동일가중'}}
  const s=S[id];if(s)return {id,name:s.name,d:s.d,v:s.v,mk:lagMk(id),cur:s.unit,live:s.live};
  const r=row(id);if(!r)throw Error('수집 대기 종목');const [p,dy]=await Promise.all([px(id),get(`scan/days-${r.mk}.json`)]);return {id,name:r.n,d:dy.d.slice(p.s,p.s+p.c.length),v:p.c,mk:r.mk,cur:r.mk==='KR'?'원':'$',px:p,prov:dy.prov}}
export const px=id=>get(`scan/px/${code(id)}.json`);
export const detail=mk=>get(`scan/detail-${mk}.json`);
/* 시장 상태 */
export function marketState(mk){const z=scan[mk],tz=mk==='KR'?'Asia/Seoul':'America/New_York',p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:tz,weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(new Date()).map(x=>[x.type,x.value])),m=+p.hour*60+ +p.minute,wk=!['Sat','Sun'].includes(p.weekday),[a,b]=mk==='KR'?[540,930]:[570,960];
  const local=wk&&m>=a&&m<b?'정규장 시간':wk&&m<a?'개장 전':'장 마감';const age=z?(Date.now()/1000-z.at)/3600:null;
  return {local,time:p.hour+':'+p.minute,open:local==='정규장 시간',label:!z?'미제공':z.prov==='live'?'장중 잠정':z.prov==='late'?'종가 확정, 거래량 추정':'종가 확정',late:age!=null&&age>(wk?14:76),age}}
export const uncollected=id=>!S[id]&&!row(id)&&!id.startsWith('sec:');
/* 통합 검색: 종목, 섹터 바스켓, 지수·지표 */
export function find(q,n=12){const k=q.trim().toLowerCase(),o=[],seen=new Set(),hit=(id,name,sub)=>{if(seen.has(id)||!(name+' '+id+' '+sub).toLowerCase().includes(k))return;seen.add(id);const a=name.toLowerCase(),c=id.toLowerCase();o.push({id,n:name,sub,w:(a===k||c.split('.')[0]===k?0:a.startsWith(k)||c.startsWith(k)?1:2)})};
  for(const mk of ['KR','US'])for(const r of scan[mk]?.rows??[])hit(r.id,r.n,r.id.replace(/\..+/,'')+', '+r.s);for(const mk of ['KR','US'])for(const z of scan[mk]?.secs??[])hit('sec:'+mk+':'+z.name,z.name+' 바스켓',(mk==='KR'?'한국':'미국')+' 섹터');for(const s of L)hit(s.id,s.name,{index:'지수',sector:'섹터 ETF',bench:'ETF',fx:'환율',commodity:'원자재',risk:'위험 지표',rate:'금리'}[s.grp]??'종목');
  return o.sort((a,b)=>a.w-b.w).slice(0,n)}
