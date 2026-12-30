/* 개인 기록. 공개 사이트에서는 이 브라우저의 localStorage 에만, 개인용에서는 내 PC 의 SQLite 에 저장한다(local.js 가 연결). 밖으로 보내지 않는다 */
export const KEY='td.v1',PREV='td.prev';
export const blank=()=>({v:1,groups:[{id:'g1',name:'관심',items:[],log:[]}],bench:{KR:'^KS11',US:'^GSPC'},benchFor:{},tape:['^KS11','^KQ11','^GSPC','^IXIC','^SOX','^VIX','KRW=X','UST10Y','CL=F'],widgets:null,weights:{},cut:{},topN:30,pk:[],rw:{},acct:[],leads:[],motto:null,size:null,screens:[],compares:[],alerts:[],seen:{},notes:[],months:{},mats:{},trades:[],hy:[],hyst:{},lib:[],chans:[],fh:{},hycfg:{},iss:null,fw:null,guru:null,wses:null,cols:null,side:'open',wcols:null,view:{},trash:[],ui:{}});
let db=null;const subs=[];const uid=()=>Math.random().toString(36).slice(2,9)+Date.now().toString(36).slice(-3);
export const newId=uid;
const ls={get:k=>{try{return globalThis.localStorage?.getItem(k)??null}catch{return null}},set:(k,v)=>{try{globalThis.localStorage.setItem(k,v);return true}catch{return false}}};
export let saveFailed=false;
let back=null;export const setBackend=(b,data)=>{back=b;db=full(data)};const full=d=>{const x={...blank(),...d};if(!x.groups?.length)x.groups=blank().groups;return x};export const setFailed=v=>saveFailed=v;export const adopt=data=>{db=full(data)};
export function store(){if(!db){try{const x=JSON.parse(ls.get(KEY)||'null');db=x?{...blank(),...x}:blank()}catch{db=blank()}}return db}
export function save(why){if(back)back(store(),why);else saveFailed=!ls.set(KEY,JSON.stringify(store()));subs.forEach(f=>f());return !saveFailed}
export const onSave=f=>subs.push(f);
export const reload=()=>{if(!back)db=null;return store()};
/* ---- 관심 ---- */
export const starred=id=>store().groups.some(g=>g.items.some(i=>i.id===id));
export const groupsOf=id=>store().groups.filter(g=>g.items.some(i=>i.id===id));
export function addTo(gid,id,info={}){const g=store().groups.find(g=>g.id===gid);if(!g||g.items.some(i=>i.id===id))return false;const it={id,rk0:info.rk??null,g0:info.g??null,d:info.d??new Date().toISOString().slice(0,10),px:info.px??null,bpx:info.bpx??null,name:info.name??id,memo:'',w:1};g.items.push(it);g.log.push({d:it.d,act:'add',id,w:1});save();return true}
export function removeFrom(gid,id,d=new Date().toISOString().slice(0,10)){const g=store().groups.find(g=>g.id===gid);if(!g)return;g.items=g.items.filter(i=>i.id!==id);g.log.push({d,act:'del',id});save()}
export function toggleStar(id,info){if(groupsOf(id).length){dropAll([id]);return false}addTo(tabs()[0].id,id,info);return true}
/* 고정한 그룹이 앞, 나머지는 정한 순서 */
export const tabs=()=>{const g=store().groups;return [...g.filter(x=>x.pin),...g.filter(x=>!x.pin)]};
/* 빼거나 지운 것은 최근 20번까지 보관해 되돌린다. keep: [{gid,g(그룹째 지웠을 때),at(자리),it:[[자리,항목]]}] */
function bin(t,keep){const s=store();s.trash=[{id:uid(),t,at:Date.now(),keep},...(s.trash||[])].slice(0,20);return s.trash[0].id}
export function dropFrom(gid,ids){const g=store().groups.find(g=>g.id===gid);if(!g)return null;const it=g.items.map((i,k)=>[k,i]).filter(([,i])=>ids.includes(i.id));if(!it.length)return null;const d=new Date().toISOString().slice(0,10),k=bin(`'${g.name}'에서 ${it.length}개 뺌`,[{gid,name:g.name,it}]);g.items=g.items.filter(i=>!ids.includes(i.id));it.forEach(([,i])=>g.log.push({d,act:'del',id:i.id,x:k}));save();return k}
export function dropAll(ids){const keep=[],d=new Date().toISOString().slice(0,10);for(const g of store().groups){const it=g.items.map((i,k)=>[k,i]).filter(([,i])=>ids.includes(i.id));if(it.length)keep.push({gid:g.id,name:g.name,it})}if(!keep.length)return null;const k=bin(`관심목록 전체에서 ${new Set(keep.flatMap(x=>x.it.map(i=>i[1].id))).size}개 삭제`,keep);for(const x of keep){const g=store().groups.find(g=>g.id===x.gid);g.items=g.items.filter(i=>!ids.includes(i.id));x.it.forEach(([,i])=>g.log.push({d,act:'del',id:i.id,x:k}))}save();return k}
export function dropGroup(gid){const s=store(),at=s.groups.findIndex(g=>g.id===gid);if(at<0||s.groups.length<2)return null;const g=s.groups[at],k=bin(`'${g.name}' 그룹 삭제(${g.items.length}개)`,[{gid,name:g.name,at,g}]);s.groups.splice(at,1);save();return k}
export function putBack(k){const s=store(),t=(s.trash||[]).find(x=>x.id===k);if(!t)return false;for(const x of t.keep){if(x.g){if(!s.groups.some(g=>g.id===x.gid))s.groups.splice(Math.min(x.at,s.groups.length),0,x.g);continue}let g=s.groups.find(g=>g.id===x.gid);if(!g){g={id:x.gid,name:x.name,items:[],log:[]};s.groups.push(g)}for(const [i,it] of x.it)if(!g.items.some(y=>y.id===it.id))g.items.splice(Math.min(i,g.items.length),0,it);g.log=g.log.filter(l=>l.x!==t.id)}s.trash=s.trash.filter(x=>x!==t);save();return true}
export function moveGroup(gid,to){const g=store().groups,a=g.findIndex(x=>x.id===gid);if(a<0)return;const [x]=g.splice(a,1);g.splice(Math.max(0,Math.min(to,g.length)),0,x);save()}
/* 보기 범위: '' 전체 시장, '*' 관심목록 전체, 그룹 id. 공식 순위와 수집 대상은 바꾸지 않고 보이는 것만 거른다 */
export const scope=()=>{const v=store().view?.scope??'';return v===''||v==='*'||store().groups.some(g=>g.id===v)?v:''};
export const setScope=v=>{(store().view??={}).scope=v;save()};
export const idsOf=v=>v===''?null:new Set((v==='*'?store().groups:store().groups.filter(g=>g.id===v)).flatMap(g=>g.items.map(i=>i.id)));
export const scopeName=v=>v===''?'전체 시장':v==='*'?'관심목록 전체':store().groups.find(g=>g.id===v)?.name??'';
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
export const dump=()=>JSON.stringify({app:'thesis-desk',v:1,at:new Date().toISOString(),data:{...store(),ui:prefs()}},null,1);
const prefs=()=>({theme:ls.get('theme')??'',hue:ls.get('hue')??'',side:ls.get('side')??''});
export const applyPrefs=u=>{for(const k of ['theme','hue','side'])if(typeof u?.[k]==='string'&&/^\w{0,8}$/.test(u[k]))ls.set(k,u[k])};
export const notePrefs=()=>{store().ui=prefs();save()};
const isDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&!isNaN(Date.parse(d));
const SAFE=/^[A-Za-z0-9.^=\-:가-힣·& ]{1,60}$/;
export function validate(text){
  const err=[];let j;try{j=JSON.parse(text)}catch{return {err:['JSON 형식이 아닙니다']}}
  if(j?.app!=='thesis-desk'||j.v!==1||typeof j.data!=='object'||!j.data)return {err:['Market Screener 백업 파일이 아닙니다']};
  const b=blank(),d=j.data,o={...b};for(const k in b)if(k in d&&(b[k]===null||d[k]!=null&&typeof b[k]===typeof d[k]&&Array.isArray(b[k])===Array.isArray(d[k])))o[k]=d[k];o.trash=[];
  o.groups=(Array.isArray(o.groups)?o.groups:[]).filter(g=>g&&typeof g.name==='string'&&Array.isArray(g.items)).map(g=>{const seen=new Set(),items=g.items.filter(i=>{const ok=i&&typeof i.id==='string'&&SAFE.test(i.id)&&!seen.has(i.id);if(!ok)err.push(`그룹 '${g.name}'에서 잘못되거나 중복된 항목 1건 제외`);else seen.add(i.id);return ok}).map(i=>({id:i.id,name:String(i.name??i.id).slice(0,60),memo:String(i.memo??''),d:isDate(i.d)?i.d:null,px:isFinite(i.px)?i.px:null,bpx:isFinite(i.bpx)?i.bpx:null,w:i.w>=0?+i.w:1,rk0:isFinite(i.rk0)?i.rk0:null,g0:/^[SABCD]$/.test(i.g0)?i.g0:null}));return {id:String(g.id||uid()),name:g.name.slice(0,40),...(g.pin?{pin:1}:{}),...(g.memo?{memo:String(g.memo).slice(0,2000)}:{}),...(g.b?{b:String(g.b)}:{}),items,log:(Array.isArray(g.log)?g.log:[]).filter(l=>l&&isDate(l.d)&&typeof l.id==='string')}});
  if(!o.groups.length)o.groups=b.groups;
  o.trades=(o.trades||[]).filter(t=>{const ok=t&&Array.isArray(t.fills)&&t.fills.every(f=>isDate(f.d)&&f.qty>0&&f.price>0&&['buy','sell'].includes(f.side));if(!ok)err.push('형식이 맞지 않는 매매 1건 제외');return ok});
  o.notes=(o.notes||[]).filter(n=>{const ok=n&&typeof n.title==='string'&&isDate(n.d);if(!ok)err.push('형식이 맞지 않는 가설 1건 제외');return ok});
  return {data:o,err,at:j.at}}
/* 합치기: 지금 기록을 우선하고, 없는 것만 더한다. 충돌은 목록으로 돌려준다 */
export function merge(cur,inc){const o=structuredClone(cur),conflicts=[];
  for(const g of inc.groups){const h=o.groups.find(x=>x.id===g.id||x.name===g.name);if(!h){o.groups.push(g);continue}for(const i of g.items){const e=h.items.find(x=>x.id===i.id);if(!e){h.items.push(i);h.log.push(...g.log.filter(l=>l.id===i.id))}else if(e.memo!==i.memo||e.px!==i.px)conflicts.push(`${g.name}: ${i.name}`)}}
  for(const k of ['notes','trades','alerts','screens','compares','hy','lib','chans','pk','leads'])for(const x of inc[k]||[]){const e=(o[k]??=[]).find(y=>y.id===x.id);if(!e)o[k].push(x);else if(JSON.stringify(e)!==JSON.stringify(x))conflicts.push(`${{notes:'가설',trades:'매매',alerts:'알림',screens:'조건',compares:'비교 설정',hy:'검증 질문'}[k]}: ${x.title??x.name??x.id}`)}
  for(const k of ['months','mats','rw'])for(const m in inc[k]||{})if(!(m in o[k]))o[k][m]=inc[k][m];else if(JSON.stringify(o[k][m])!==JSON.stringify(inc[k][m]))conflicts.push('메모: '+m);
  return {data:o,conflicts}}
/* 항목별 개수: 가져오기 전후 대조에 쓴다 */
export const tally=d=>({'관심그룹':d.groups.length,'관심항목':d.groups.reduce((a,g)=>a+g.items.length,0),'메모(그룹·종목)':d.groups.reduce((a,g)=>a+(g.memo?1:0)+g.items.filter(i=>i.memo).length,0),'가설':d.notes.length,'검증 질문':(d.hy??[]).length,'자료함':(d.lib??[]).length,'매매 기록':d.trades.length,'체결':d.trades.reduce((a,t)=>a+t.fills.length,0),'월별 메모':Object.keys(d.months||{}).length,'재료':Object.values(d.mats||{}).reduce((a,v)=>a+(v.length||0),0),'알림 조건':d.alerts.length,'저장한 조건':d.screens.length,'비교 설정':d.compares.length,'상단 지표':d.tape.length,'내 산식 변경':Object.keys(d.weights||{}).length});
let prev=null;export function restore(data){const o=JSON.stringify(store());if(back)prev=o;else ls.set(PREV,o);db=data;applyPrefs(data.ui);return save('가져오기')}
export function undo(){if(back){if(!prev)return false;const c=JSON.stringify(store());db=JSON.parse(prev);prev=c;return save('되돌리기')}const p=ls.get(PREV);if(!p)return false;const cur=JSON.stringify(store());db=JSON.parse(p);ls.set(PREV,cur);return save()}
export const hasPrev=()=>back?!!prev:!!ls.get(PREV);
