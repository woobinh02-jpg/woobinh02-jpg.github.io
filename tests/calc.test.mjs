/* node --test   시험용 가상 값은 여기에서만 쓴다 */
import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';
import * as C from '../web/js/calc.js';
const near=(a,b,e=1e-6)=>assert.ok(Math.abs(a-b)<=e,`${a} ≠ ${b}`);
test('비교 산식: 100→110, 100→105',()=>{near(C.ret(110,100),10);near(C.excess(C.ret(110,100),C.ret(105,100)),5);near(C.rsIndex(110,105,100,100),104.7619,1e-4);
  near(C.toExcess([100,110],[100,105])[1],5);near(C.toRs([100,110],[100,105])[1],104.7619,1e-4);assert.equal(C.toRs([100,110],[100,105])[0],100)});
test('기준을 바꾸면 초과수익률도 바뀐다',()=>{near(C.toExcess([100,110],[100,120])[1],-10)});
test('공통 관측일: 한쪽만 쉰 날은 버린다',()=>{const a={d:['2026-01-02','2026-01-05','2026-01-06'],v:[1,2,3]},b={d:['2026-01-02','2026-01-06'],v:[10,30]};const r=C.align([a,b]);assert.deepEqual(r.days,['2026-01-02','2026-01-06']);assert.deepEqual(r.vals,[[1,3],[10,30]])});
test('한국 기준 비교에서 같은 날 미국 종가를 쓰지 않는다',()=>{const kr={d:['2026-01-05','2026-01-06','2026-01-07'],v:[1,2,3]},us={d:['2026-01-02','2026-01-05','2026-01-06','2026-01-07'],v:[10,20,30,40],lag:true};assert.deepEqual(C.align([kr,us]).vals[1],[10,20,30])});
test('결측은 0이 아니라 제외',()=>{const r=C.align([{d:['2026-01-05','2026-01-06'],v:[1,null]},{d:['2026-01-05','2026-01-06'],v:[5,6]}]);assert.deepEqual(r.days,['2026-01-05'])});
test('등급: S 필수 조건',()=>{assert.equal(C.gradeOf(91,95,95),'S');assert.equal(C.gradeOf(91,95,80),'A');assert.equal(C.gradeOf(91,null,95),'A');assert.equal(C.gradeOf(59.9,99,99),'D');assert.equal(C.gradeOf(null),null)});
test('백분위 동점',()=>assert.deepEqual(C.pctRank([1,2,2,3,null]),[0,50,50,100,null]));
test('순환 차트 사분면',()=>{assert.equal(C.quadrant(101,101),'Leading');assert.equal(C.quadrant(101,99),'Weakening');assert.equal(C.quadrant(99,99),'Lagging');assert.equal(C.quadrant(99,101),'Improving');const v=Array.from({length:80},(_,i)=>100*1.01**i),b=v.map(()=>100),r=C.rotation(v,b,20,5,1,3);assert.equal(r.length,3);assert.ok(r[2][0]>100)});
test('바스켓: 동일가중 보유와 매일 재조정',()=>{near(C.basket([[100,200],[100,100]],[1,1],false)[1],150);near(C.basket([[100,200,200],[100,100,200]],[1,1],true)[2],225)});
const f=(side,d,price,qty,fee=0)=>({side,d,price,qty,fee});
test('분할 매매 한 건으로 묶기와 비용',()=>{const t=C.closeTrade({fills:[f('buy','2026-01-02',100,10,5),f('buy','2026-01-05',120,10,5),f('sell','2026-01-07',130,5,5),f('sell','2026-01-09',140,15,5)]});assert.equal(t.open,false);near(t.avgBuy,110);near(t.pnl,130*5+140*15-2200-20);assert.equal(t.days,7);assert.equal(t.end,'2026-01-09')});
test('일부만 판 매매는 보유 중, 초과 매도는 오류',()=>{assert.equal(C.closeTrade({fills:[f('buy','2026-01-02',100,10),f('sell','2026-01-03',110,4)]}).open,true);assert.ok(C.closeTrade({fills:[f('buy','2026-01-02',100,1),f('sell','2026-01-03',110,4)]}).error)});
const T=(pnl,ret,buy,end='2026-01-01')=>({pnl,ret,buy,end,days:3,rule:pnl>0});
test('통계: 수익만 있거나 손실만 있거나 없을 때',()=>{const a=C.tradeStats([T(10,1),T(20,2)]);assert.equal(a.payoff,null);assert.equal(a.profitFactor,null);assert.equal(a.winRate,100);const b=C.tradeStats([T(-10,-1)]);assert.equal(b.payoff,null);assert.equal(b.winRate,0);const c=C.tradeStats([]);assert.equal(c.winRate,null);assert.equal(c.pnl,0)});
test('첫날 돌파와 추격매수: 건수와 금액 기여가 다르다',()=>{const g=C.groupStats([T(100,10,'첫날 돌파'),T(-10,-1,'추격매수'),T(-10,-1,'추격매수'),T(20,2,'추격매수')],'buy'),a=g.find(x=>x.k==='첫날 돌파'),b=g.find(x=>x.k==='추격매수');near(a.shareN,25);near(a.shareWin,100/120*100);near(b.shareN,75);near(b.shareLoss,100)});
test('실현손익 최대낙폭',()=>near(C.tradeStats([T(100,1,'a','2026-01-01'),T(-60,-1,'a','2026-01-02'),T(-20,-1,'a','2026-01-03'),T(50,1,'a','2026-01-04')]).mdd,-80));
test('CSV 왕복과 수식 차단',()=>{const r=[['a','쉼표, "따옴표"\n줄'],['=1+1','-5']],t=C.csv(r);assert.ok(t.includes("'=1+1"));assert.deepEqual(C.parseCsv(t),r)});
/* 화면 재계산이 수집기(파이썬) 점수와 같은가 */
for(const mk of ['KR','US'])test(`점수 재계산 = 수집기 점수 (${mk})`,{skip:!fs.existsSync(`web/data/scan/latest-${mk}.json`)},()=>{const j=p=>JSON.parse(fs.readFileSync('web/data/scan/'+p)),L=j(`latest-${mk}.json`),D=j(`detail-${mk}.json`).k,M=j('model.json').model;let n=0;for(const r of L.rows)if(r.ok){const x=C.rescore(D[r.id],M);near(x.score,r.sc,.11);x.comps.forEach((c,i)=>near(c,r.k[i],.06));near(x.cover,r.cv,.6);n++}assert.ok(n>200)});
