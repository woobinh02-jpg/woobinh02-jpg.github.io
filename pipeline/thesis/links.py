"""사람이 정하지 않은 관계 탐색. 지표·산업의 변화가 다른 산업의 '이후' 상대수익률과 이어지는지 모든 조합을 같은 방법으로 시험한다.
앞 60% 기간에서 찾고, 조건을 고정한 뒤 겹치는 구간을 비우고 뒤 40% 기간에서 다시 시험한다. 시험한 조합 수와 떨어진 이유를 남긴다."""
import math
import numpy as np
import brief as B
from .world import BM, lag, ret
from . import rules
from .rules import Rule, col, ex, once, secs, part, macro_ev, rv, ev
K, H = (1, 5, 20), (1, 5, 10); SPLIT, FDR, SHIFT = .6, .10, 300
DRV = [("KRW=X", "원달러 환율", 0), ("UST10Y", "미국 10년 금리", 1), ("TIPS10Y", "미국 10년 실질금리", 1), ("DX-Y.NYB", "달러인덱스", 0), ("CL=F", "WTI 유가", 0), ("GC=F", "금", 0), ("HG=F", "구리", 0), ("^SOX", "필라델피아 반도체", 0), ("^VIX", "VIX", 0), ("HY", "미국 하이일드 스프레드", 1), ("NVDA", "엔비디아", 0), ("BTC-USD", "비트코인", 0), ("JPY=X", "엔달러 환율", 0)]
# 경제적으로 설명할 수 있는 연결(미리 적어 둔 것). 확인된 납품 관계나 매출 비중이 아니라 일반적인 경로다
PATH = {("KRW=X", "자동차"): "수출 대금을 원화로 바꾼 이익", ("KRW=X", "조선"): "달러로 받는 선가", ("KRW=X", "운송"): "달러로 내는 유류비와 정비비", ("UST10Y", "은행"): "시장금리와 순이자마진", ("UST10Y", "보험"): "운용 수익률과 부채 평가", ("UST10Y", "바이오"): "먼 이익에 붙는 할인율", ("TIPS10Y", "인터넷·게임"): "성장주 할인율", ("CL=F", "에너지화학"): "제품 가격과 원료비", ("CL=F", "운송"): "연료비", ("HG=F", "AI 전력설비"): "전선·변압기 원재료이자 수요 지표", ("HG=F", "철강·금속"): "산업금속 수요", ("^SOX", "반도체"): "같은 전방 수요", ("^SOX", "전자부품"): "기판·부품 수요", ("NVDA", "반도체"): "HBM 수요 기대", ("NVDA", "AI 전력설비"): "데이터센터 전력 투자 기대", ("^VIX", "증권"): "위험 회피와 거래대금", ("HY", "건설"): "자금 조달 여건", ("GC=F", "철강·금속"): "귀금속 제련"}
def z(x): x = x - np.nanmean(x, 0); s = np.nanstd(x, 0); return np.nan_to_num(np.where(s > 0, x / np.where(s > 0, s, 1), 0))
def rk(x): return z(np.argsort(np.argsort(np.where(np.isfinite(x), x, np.nanmedian(x, 0)), 0), 0).astype(float))
pn = lambda t: math.erfc(abs(t) / 2 ** .5)
def nodes(W, mk):
    """원인 후보: 거시·해외 지표와 상대 시장의 섹터, 같은 시장의 섹터. (키, 이름, n일 변화 함수)"""
    o = [(i, nm, (lambda n, a=W.align(i, mk), d=d: (a - lag(a, n)) * (100 if d else 1) if d else ret(a, n)), "bp" if d else "%") for i, nm, d in DRV if i in W.S and len(W.S[i]["d"]) > 300]
    for m in W.m:
        for s in secs(W, m):
            if m == mk: f = lambda n, s=s: ex(W, mk, [s], n)[:, 0]
            else:                                                # 상대 시장 날짜를 이쪽 날짜에 맞춘다. 한국에서는 전날 미국 종가까지만 안다
                d = W.m[m]["days"]; ix = np.searchsorted(d, W.m[mk]["days"], "left" if mk == "KR" else "right") - 1; f = lambda n, s=s, m=m, ix=ix: np.where(ix >= 0, ex(W, m, [s], n)[np.maximum(ix, 0), 0], np.nan)
            o.append((s, ("미국 " if m == "US" else "한국 ") + s.split(":", 2)[2] + " 섹터(시장 대비)", f, "%p"))
    return o
def explore(W, mk, seed=7):
    N = nodes(W, mk); Y = secs(W, mk); T = W.m[mk]["T"]; tried = 0; P = []; thin = 0; cutd = 25 + int((T - 25) * SPLIT); mkt = W.px(BM[mk], mk); fx = W.align("KRW=X", mk) if "KRW=X" in W.S else mkt
    XK = {k: np.column_stack([f(k) for *_, f, _ in N]) for k in K}; rng = np.random.default_rng(seed)
    for h in H:
        y0 = np.full((T, len(Y)), np.nan); p = W.panel(Y, mk); y0[:T - h] = ((p[h:] / p[:-h] - 1) - (mkt[h:] / mkt[:-h] - 1)[:, None]) * 100; g = np.arange(25, T - h, h); a = g[g + h <= cutd]; b = g[g >= cutd + h]
        if len(a) < 25 or len(b) < 15: thin += len(K) * len(N) * len(Y); continue
        A = rk(y0[a]); B = rk(y0[b])
        for k in K:
            xa, xb = XK[k][a], XK[k][b]; za, zb = rk(xa), rk(xb); r = za.T @ A / len(a); sh = np.array([np.roll(za, s, 0).T @ A / len(a) for s in rng.integers(5, len(a) - 5, SHIFT)]); sd = sh.std(0); t = r / np.where(sd > 0, sd, 1); r2 = zb.T @ B / len(b); s2 = np.array([np.roll(zb, s, 0).T @ B / len(b) for s in rng.integers(3, len(b) - 3, SHIFT)]).std(0)
            for i in range(len(N)):
                for j in range(len(Y)):
                    if N[i][0] == Y[j]: continue                 # 자기 자신
                    tried += 1; P.append((pn(t[i, j]), h, k, i, j, r[i, j], t[i, j], r2[i, j], r2[i, j] / (s2[i, j] or 1), len(a), len(b)))
    P.sort(key=lambda x: x[0]); m = len(P); cut = 0
    for q, x in enumerate(P, 1):
        if x[0] <= FDR * q / m: cut = q
    o = []; bad = dict(train=m - cut, hold=0, sign=0)
    for q, x in enumerate(P[:max(cut, 12)]):
        p, h, k, i, j, r, t, rr, tt, na, nb = x; same = r * rr > 0; good = q < cut and same and abs(tt) >= 1.645
        if q < cut and not good: bad["sign" if not same else "hold"] += 1
        o.append(dict(mk=mk, x=N[i][0], xn=N[i][1], u=N[i][3], y=Y[j], yn=Y[j].split(":", 2)[2], k=k, h=h, r=round(float(r), 2), t=round(float(t), 2), p=float(f"{p:.2g}"), r2=round(float(rr), 2), t2=round(float(tt), 2), na=na, nb=nb, fdr=q < cut, ok=bool(good), path=PATH.get((N[i][0], Y[j].split(":", 2)[2]) if mk == "KR" else None)) | check(W, mk, XK[k][:, i], Y[j], h, 25 + int((T - 25) * SPLIT), mkt, fx))
    return dict(mk=mk, tried=tried, thin=thin, fdr=cut, passed=sum(x["ok"] for x in o), bad=bad, split=[W.m[mk]["days"][25], W.m[mk]["days"][cutd - 1], W.m[mk]["days"][min(T - 1, cutd + max(H))], W.m[mk]["days"][-1]], list=sorted(o, key=lambda x: (not x["ok"], not x["fdr"], x["p"]))[:15])
def check(W, mk, x, yid, h, c, mkt, fx):
    """공통 요인(시장·환율)을 뺀 뒤에도 남는지, 뒤 기간의 예측 오차가 실제로 줄었는지"""
    T = len(x); p = W.px(yid, mk); y = np.full(T, np.nan); y[:T - h] = ((p[h:] / p[:-h]) - (mkt[h:] / mkt[:-h])) * 100; g = np.arange(25, T - h, h); ok = np.isfinite(x[g]) & np.isfinite(y[g]); g = g[ok]; a, b = g[g + h <= c], g[g >= c + h]; F = np.column_stack([np.ones(T), np.nan_to_num(ret(mkt, 5)), np.nan_to_num(ret(fx, 5))])
    res = lambda v: v[a] - F[a] @ np.linalg.lstsq(F[a], v[a], rcond=None)[0]; e = np.corrcoef(res(np.nan_to_num(x)), res(np.nan_to_num(y)))[0, 1]; r0 = np.corrcoef(x[a], y[a])[0, 1]; s = np.linalg.lstsq(np.column_stack([np.ones(len(a)), x[a]]), y[a], rcond=None)[0]; m0 = np.mean(np.abs(y[b] - np.median(y[a]))); m1 = np.mean(np.abs(y[b] - s[0] - s[1] * x[b])); f = lambda v: None if not np.isfinite(v) else round(float(v), 2)
    return dict(raw=f(r0), adj=f(e), e0=f(m0), e1=f(m1), gain=f((1 - m1 / m0) * 100))
def shifts(W, mk="KR"):
    """평소와 달라진 관계: 하루 변화의 최근 60거래일 상관이 지난 기간의 범위를 벗어난 곳"""
    N = [n for n in nodes(W, mk) if not n[0].startswith("sec:")]; Y = secs(W, mk); y = ex(W, mk, Y, 1); T = len(y); o = []; n = 0
    if T < 320: return dict(n=0, list=[])
    for i, nm, f, u in N:
        x = f(1)
        if mk == "KR" and i not in ("KRW=X",): pass
        C = np.array([[np.corrcoef(np.nan_to_num(x[t - 59:t + 1]), np.nan_to_num(y[t - 59:t + 1, j]))[0, 1] for j in range(len(Y))] for t in range(80, T, 5)] + [[np.corrcoef(np.nan_to_num(x[-60:]), np.nan_to_num(y[-60:, j]))[0, 1] for j in range(len(Y))]])
        for j in range(len(Y)):
            n += 1; past = C[:-13, j]; a, b, m = np.percentile(past, [2.5, 97.5, 50]); v = C[-1, j]
            if (v < a or v > b) and abs(v - m) >= .25: o.append(dict(x=i, xn=nm, y=Y[j], yn=Y[j].split(":", 2)[2], now=round(float(v), 2), med=round(float(m), 2), lo=round(float(a), 2), hi=round(float(b), 2), path=PATH.get((i, Y[j].split(":", 2)[2]))))
    return dict(n=n, list=sorted(o, key=lambda x: -abs(x["now"] - x["med"]))[:12])
def run(W): return dict(day={m: W.m[m]["days"][-1] for m in W.m}, K=K, H=H, mk=[explore(W, m) for m in W.m], shift=shifts(W) if "KR" in W.m else None,
    how="스피어만 순위상관. 시계열이 이어지는 성질을 고려해 원인 후보를 시간 방향으로 돌려 섞은 300번의 분포로 유의성을 재고, 전체 조합에 벤저민-호크버그 보정(10%)을 적용. 수익률 구간은 겹치지 않게 띄움",
    limit="지금 상장된 종목과 지금의 섹터 분류로 계산했으므로 상장폐지 종목이 빠져 있고, 약 2년 자료라 한 가지 시장 국면에 치우쳤을 수 있음", need=["월간 수출입·재고 통계는 약 24개월뿐이라 1~3개월 시차 시험에 필요한 표본이 부족", "기업별 원재료 비중 자료가 없어 원가 부담이 큰 기업과 작은 기업의 대조 비교는 못 함"])
def made(W, L):
    """탐색에서 뽑힌 관계를 가설 규칙으로. 찾은 날 이후의 신호만 등록되고, 조건은 찾을 때의 것으로 고정한다"""
    o = []
    for x in L or []:
        mk = x["mk"]
        if mk not in W.m or x["y"] not in secs(W, mk): continue
        n = next((n for n in nodes(W, mk) if n[0] == x["x"]), None)
        if not n: continue
        v = n[2](x["k"]); f = once(v * x["d"] >= x["th"]); up = x["d"] * x["r"] > 0; y = x["yn"]; w = "오른" if x["d"] > 0 else "내린"
        o.append(Rule(id=f"link-{mk}-{x['x']}-{x['k']}-{y}-{x['h']}", ver="k" + x["at"], name="탐색에서 찾은 관계", grp="새 관계", mk=mk, h=x["h"], bench=BM[mk], op=">" if up else "<", objs=[x["y"]], fire=col(f, 1), disc="link", link=1, prem=(), q=lambda _, x=x, w=w, up=up, y=y: f"{B.josa(x['xn'], '이', '가')} {x['k']}거래일 동안 크게 {w} 뒤 {y} 섹터가 {x['h']}거래일 동안 시장을 {'앞설까' if up else '밑돌까'}?",
            trig=f"{x['xn']}의 {x['k']}거래일 변화가 {x['d'] * x['th']:+.1f}{x['u']}를 넘은 첫날(찾은 날까지의 상위 20%)", obs=[(f"{x['xn']} {x['k']}일 변화", x["u"], col(v, 1)), (f"{y} 5일 시장 대비", "%p", ex(W, mk, [x["y"]], 5))], feat=[("지표 변화", col(v, 1)), ("20일 시장 대비", ex(W, mk, [x["y"]], 20))], evid=[ev("x", f"{x['xn']} 변화가 유지되는지", x["u"], x["d"], col(v, 1), x["th"] * .5), ev("part", "시장을 이긴 구성 종목 비율(5일)", "%", 1 if up else -1, part(W, mk, [x["y"]]) - 50, 0, "part")],
            why=(f"설명할 수 있는 경로: {x['path']}." if x.get("path") else "통계적으로 함께 움직임 · 경로 미확인. 왜 이어지는지는 확인하지 못했습니다."), anti=f"시험한 {x['tried']:,}개 조합 가운데 우연히 남은 관계일 수 있습니다.", see=f"{x['xn']}의 다음 변화와 {y} 구성 종목의 참여", inv="지표 변화가 반대 부호로 바뀌면 전제가 사라진 것으로 봄", bad=lambda t0, t, j, r, v=v, d=x["d"]: v[t] * d < 0,
            note=f"{x['at']}에 자동으로 찾은 관계입니다. 앞 기간 상관 {x['r']:+.2f}, 따로 떼어 둔 뒤 기간 {x['r2']:+.2f}."))
    return o
def adopt(res, old, W, day):
    """두 기간을 모두 통과한 관계만 추적 목록에 올린다. 이미 있는 것은 조건을 바꾸지 않는다"""
    L = list(old or []); have = {(x["mk"], x["x"], x["k"], x["y"], x["h"], x["d"]) for x in L}
    for m in res["mk"]:
        for x in m["list"]:
            if not x["ok"]: continue
            n = next(n for n in nodes(W, x["mk"]) if n[0] == x["x"]); v = n[2](x["k"]); th = float(np.nanpercentile(np.abs(v), 80))
            for d in (1, -1):
                if (x["mk"], x["x"], x["k"], x["y"], x["h"], d) not in have: L.append({k: x[k] for k in ("mk", "x", "xn", "u", "y", "yn", "k", "h", "r", "r2", "path")} | dict(d=d, th=round(th, 2), at=day, tried=m["tried"]))
    return L[-40:]
