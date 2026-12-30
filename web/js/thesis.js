/* 홈의 '오늘의 가설': 내가 저장한 검증 질문 */
import {esc} from './core.js';import {store} from './store.js';import {empty} from './ui.js';import {ruleText} from './hyp.js';
export const hypBox=()=>{const L=store().hy??[];return L.length?`<ul class="plain">${L.slice(0,6).map(h=>`<li><b>${esc(h.q)}</b><small class="mut">${h.d} 저장, ${esc(ruleText(h.rule))}${h.due?`, 다시 볼 날 ${h.due}`:''}</small></li>`).join('')}</ul>`:empty('저장한 검증 질문이 없습니다. 브리핑이나 이슈에서 \'다음 회차에 확인\'을 누르면 여기에 쌓입니다.')};
