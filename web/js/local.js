/* 개인용 연결: 이 화면이 내 PC 의 로컬 서버에서 열렸을 때만 켜진다. 공개 사이트에서는 LOCAL 이 false 라 아래 기능이 나오지 않는다 */
import {setBackend,setFailed,adopt,store,merge,blank,applyPrefs} from './store.js';
const m=document.querySelector('meta[name="td-local"]'),tok=m?.content;m?.remove();
export const LOCAL=!!tok,REMOTE=!!m?.hasAttribute('data-remote');
export async function api(p,body,method){let r;try{r=await fetch('/api/'+p,{method:method??(body?'POST':'GET'),headers:{'X-Desk':tok,...(body?{'Content-Type':'application/json'}:{})},body:body&&JSON.stringify(body)})}catch{throw Error('내 PC의 프로그램에 연결되지 않습니다. 바탕화면 아이콘으로 다시 여세요.')}const j=await r.json().catch(()=>({}));if(!r.ok){const e=Error(j.err||'오류 '+r.status);e.status=r.status;e.j=j;throw e}return j}
const PEN='td.pending',ls={get:()=>{try{return JSON.parse(localStorage.getItem(PEN)||'null')}catch{return null}},set:v=>{try{v?localStorage.setItem(PEN,JSON.stringify(v)):localStorage.removeItem(PEN)}catch{}}};
let rev=0,dirty=false,busy=false,why='',told=()=>{};
export const onSync=f=>told=f;
/* 바꾸는 즉시 PC 로 보낸다. 보내는 동안의 변경은 묶어서 이어 보내고, 실패하면 브라우저에 임시로 두었다가 다시 보낸다 */
async function push(){if(busy)return;busy=true;try{while(dirty){dirty=false;const d=store();ls.set({rev,data:d});try{rev=(await api('personal',{rev,data:d,why},'PUT')).rev;setFailed(false);if(!dirty)ls.set(null)}catch(e){if(e.status===409){const s=await api('personal');rev=s.rev;adopt(merge(s.data??blank(),store()).data);dirty=true;told('다른 창에서 바꾼 내용과 합쳤습니다')}else{dirty=true;setFailed(true);if(e.status===403&&!sessionStorage.getItem('td.re')){sessionStorage.setItem('td.re','1');location.reload()}else{told(e.message);setTimeout(push,5000)}return}}}}finally{busy=false}}
export async function connect(){const s=await api('personal'),p=ls.get();rev=s.rev;sessionStorage.removeItem('td.re');setBackend((d,w)=>{dirty=true;why=w||'';push()},s.data);if(s.data?.ui)applyPrefs(s.data.ui);if(p){adopt(p.rev===s.rev?p.data:merge(s.data??blank(),p.data).data);dirty=true;push()}
  addEventListener('focus',async()=>{if(busy||dirty)return;try{const s=await api('personal');if(s.rev!==rev&&!busy&&!dirty){rev=s.rev;adopt(s.data??blank());told('')}}catch{}});return s.rev}
export const settled=async()=>{while(busy||dirty)await new Promise(r=>setTimeout(r,60))};
