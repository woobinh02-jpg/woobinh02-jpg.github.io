/* 개인 기록. 이 브라우저의 localStorage 에만 저장하고 어디로도 보내지 않는다 */
export const KEY='td.v1',PREV='td.prev';
export const blank=()=>({v:1,groups:[{id:'g1',name:'관심',items:[],log:[]}],bench:{KR:'^KS11',US:'^GSPC'},benchFor:{},tape:['^KS11','^KQ11','^GSPC','^IXIC','^SOX','^VIX','KRW=X','UST10Y','CL=F'],widgets:null,weights:{},cut:{},topN:30,screens:[],compares:[],alerts:[],seen:{},notes:[],months:{},mats:{},trades:[],cols:null,side:'open'});
let db=null;const subs=[];const uid=()=>Math.random().toString(36).slice(2,9)+Date.now().toString(36).slice(-3);
export const newId=uid;
const ls={get:k=>{try{return globalThis.localStorage?.getItem(k)??null}catch{return null}},set:(k,v)=>{try{globalThis.localStorage.setItem(k,v);return true}catch{return false}}};
export let saveFailed=false;
export function store(){if(!db){try{const x=JSON.parse(ls.get(KEY)||'null');db=x?{...blank(),...x}:blank()}catch{db=blank()}}return db}
export function save(){saveFailed=!ls.set(KEY,JSON.stringify(store()));subs.forEach(f=>f());return !saveFailed}
export const onSave=f=>subs.push(f);
export const reload=()=>{db=null;return store()};
/* ---- 관심 ---- */
export const starred=id=>store().groups.some(g=>g.items.some(i=>i.id===id));
export const groupsOf=id=>store().groups.filter(g=>g.items.some(i=>i.id===id));
export function addTo(gid,id,info={}){const g=store().groups.find(g=>g.id===gid);if(!g||g.items.some(i=>i.id===id))return false;const it={id,d:info.d??new Date().toISOString().slice(0,10),px:info.px??null,bpx:info.bpx??null,name:info.name??id,memo:'',w:1};g.items.push(it);g.log.push({d:it.d,act:'add',id,w:1});save();return true}
export function removeFrom(gid,id,d=new Date().toISOString().slice(0,10)){const g=store().groups.find(g=>g.id===gid);if(!g)return;g.items=g.items.filter(i=>i.id!==id);g.log.push({d,act:'del',id});save()}
export function toggleStar(id,info){const g=groupsOf(id);if(g.length){g.forEach(x=>removeFrom(x.id,id));return false}addTo(store().groups[0].id,id,info);return true}
export function addGroup(name){name=String(name).trim().slice(0,40);if(!name)return null;const g={id:uid(),name,items:[],log:[]};store().groups.push(g);save();return g}
export function move(gid,id,to){const g=store().groups.find(g=>g.id===gid),a=g.items.findIndex(i=>i.id===id);if(a<0)return;const [x]=g.items.splice(a,1);g.items.splice(Math.max(0,Math.min(to,g.items.length)),0,x);save()}
export function setWeight(gid,id,w,d=new Date().toISOString().slice(0,10)){const g=store().groups.find(g=>g.id===gid),i=g.items.find(i=>i.id===id);if(i&&w>=0){i.w=w;g.log.push({d,act:'w',id,w});save()}}
/* 실제 그룹 성과: 편입 다음 거래일부터 제외일까지, 그날 들어 있던 종목을 비중대로 매일 다시 맞춘 수익률. ser: {id:{d,v}} */
export function actual(log,ser){
  const days=[...new Set(Object.values(ser).flatMap(s=>s.d))].sort(),first=log.map(l=>l.d).sort()[0];if(!first)return {d:[],v:[]};const L=[...log].map((l,i)=>({...l,i})).sort((a,b)=>a.d<b.d?-1:a.d>b.d?1:a.i-b.i),at=Object.fromEntries(Object.entries(ser).map(([k,s])=>[k,new Map(s.d.map((d,i)=>[d,s.v[i]]))]));
  let k=0,val=100;const w={},prev={},D=[],V=[];
  for(const d of days){const use=d>=first;let r=0,q=0;for(const id in w){const p=at[id]?.get(d),b=prev[id];if(p!=null&&b!=null){r+=w[id]*(p/b-1);q+=w[id]}}
    if(use){if(q>0)val*=1+r/q;D.push(d);V.push(val)}
    for(const id in at){const p=at[id].get(d);if(p!=null)prev[id]=p}
    while(k<L.length&&L[k].d<=d){const l=L[k++];if(l.act==='del')delete w[l.id];else w[l.id]=l.w??1}}
  return {d:D,v:V}}
/* ---- 백업 ---- */
/* 'thesis-desk'와 td.* 는 예전 이름이지만 기존 기록·백업이 계속 열리도록 바꾸지 않는다 */
export const dump=()=>JSON.stringify({app:'thesis-desk',v:1,at:new Date().toISOString(),data:store()},null,1);
const isDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&!isNaN(Date.parse(d));
const SAFE=/^[A-Za-z0-9.^=\-:가-힣·& ]{1,60}$/;
export function validate(text){
  const err=[];let j;try{j=JSON.parse(text)}catch{return {err:['JSON 형식이 아닙니다']}}
  if(j?.app!=='thesis-desk'||j.v!==1||typeof j.data!=='object'||!j.data)return {err:['Market Screener 백업 파일이 아닙니다']};
  const b=blank(),d=j.data,o={...b};for(const k in b)if(k in d&&(b[k]===null||Array.isArray(b[k])===Array.isArray(d[k])))o[k]=d[k];
  o.groups=(Array.isArray(o.groups)?o.groups:[]).filter(g=>g&&typeof g.name==='string'&&Array.isArray(g.items)).map(g=>{const seen=new Set(),items=g.items.filter(i=>{const ok=i&&typeof i.id==='string'&&SAFE.test(i.id)&&!seen.has(i.id);if(!ok)err.push(`그룹 '${g.name}'에서 잘못되거나 중복된 항목 1건 제외`);else seen.add(i.id);return ok}).map(i=>({id:i.id,name:String(i.name??i.id).slice(0,60),memo:String(i.memo??''),d:isDate(i.d)?i.d:null,px:isFinite(i.px)?i.px:null,bpx:isFinite(i.bpx)?i.bpx:null,w:i.w>=0?+i.w:1}));return {id:String(g.id||uid()),name:g.name.slice(0,40),items,log:(Array.isArray(g.log)?g.log:[]).filter(l=>l&&isDate(l.d)&&typeof l.id==='string')}});
  if(!o.groups.length)o.groups=b.groups;
  o.trades=(o.trades||[]).filter(t=>{const ok=t&&Array.isArray(t.fills)&&t.fills.every(f=>isDate(f.d)&&f.qty>0&&f.price>0&&['buy','sell'].includes(f.side));if(!ok)err.push('형식이 맞지 않는 매매 1건 제외');return ok});
  o.notes=(o.notes||[]).filter(n=>{const ok=n&&typeof n.title==='string'&&isDate(n.d);if(!ok)err.push('형식이 맞지 않는 가설 1건 제외');return ok});
  return {data:o,err,at:j.at}}
/* 합치기: 지금 기록을 우선하고, 없는 것만 더한다. 충돌은 목록으로 돌려준다 */
export function merge(cur,inc){const o=structuredClone(cur),conflicts=[];
  for(const g of inc.groups){const h=o.groups.find(x=>x.id===g.id||x.name===g.name);if(!h){o.groups.push(g);continue}for(const i of g.items){const e=h.items.find(x=>x.id===i.id);if(!e){h.items.push(i);h.log.push(...g.log.filter(l=>l.id===i.id))}else if(e.memo!==i.memo||e.px!==i.px)conflicts.push(`${g.name}: ${i.name}`)}}
  for(const k of ['notes','trades','alerts','screens','compares'])for(const x of inc[k]||[]){const e=(o[k]??=[]).find(y=>y.id===x.id);if(!e)o[k].push(x);else if(JSON.stringify(e)!==JSON.stringify(x))conflicts.push(`${{notes:'가설',trades:'매매',alerts:'알림',screens:'조건',compares:'비교 설정'}[k]}: ${x.title??x.name??x.id}`)}
  for(const k of ['months','mats'])for(const m in inc[k]||{})if(!(m in o[k]))o[k][m]=inc[k][m];else if(JSON.stringify(o[k][m])!==JSON.stringify(inc[k][m]))conflicts.push('메모: '+m);
  return {data:o,conflicts}}
export function restore(data){ls.set(PREV,JSON.stringify(store()));db=data;return save()}
export function undo(){const p=ls.get(PREV);if(!p)return false;const cur=JSON.stringify(store());db=JSON.parse(p);ls.set(PREV,cur);return save()}
export const hasPrev=()=>!!ls.get(PREV);
