"""실현변동성과 상승 참여 폭. 확정 종가만 쓰고, 값이 비면 채우지 않는다. 하락 확률이나 매매 신호가 아니다"""
import math
def closes(s):
    """장중 잠정값은 뺀다"""
    d, v = s["d"], s["v"]; n = len(d) - (1 if s.get("live") else 0); return [(a, b) for a, b in zip(d[:n], v[:n]) if b is not None and b > 0]
def realized(c, n):
    """최근 n거래일 일별 로그수익률의 표본표준편차(n−1로 나눔) × √252 × 100. 유효 종가 n+1개가 필요하다"""
    if len(c) < n + 1: return None
    w = c[-n - 1:]; r = [math.log(b / a) for a, b in zip(w, w[1:])]; m = sum(r) / n; return math.sqrt(sum((x - m) ** 2 for x in r) / (n - 1)) * math.sqrt(252) * 100
def pct_of(x, prior):
    """직전 값들 가운데 x 이하인 비율(%)"""
    p = [v for v in prior if v is not None]; return None if x is None or len(p) < 60 else round(sum(v <= x for v in p) / len(p) * 100)
def one(s):
    k = closes(s); c = [v for _, v in k]
    if len(c) < 61: return None
    rv = {n: realized(c, n) for n in (5, 20, 60)}; hist = [realized(c[:i], 20) for i in range(max(21, len(c) - 252), len(c))]; hi = max(c[-252:]); ma = {n: sum(c[-n:]) / n if len(c) >= n else None for n in (20, 60, 200)}; r = lambda x: None if x is None else round(x, 2)
    return dict(id=s["id"], name=s["name"], d=k[-1][0], rv={n: r(v) for n, v in rv.items()}, pct=pct_of(rv[20], hist), pn=len([x for x in hist if x is not None]), gap=r(rv[5] - rv[60]) if rv[60] is not None else None, dd=r((c[-1] / hi - 1) * 100), r={n: r((c[-1] / c[-1 - n] - 1) * 100) if len(c) > n else None for n in (1, 5, 20, 60)},
                ma={n: None if v is None else c[-1] > v for n, v in ma.items()}, hist=dict(d=[a for a, _ in k][-120:], v=[r(realized(c[:i], 20)) for i in range(len(c) - min(120, len(c)) + 1, len(c) + 1)]))
def state(mk, z, V, S, E):
    """추세·참여·변동성·자금 여건을 따로 말한다. 각 항목은 [이름, 상태, 근거]"""
    v = V.get("^KS11" if mk == "KR" else "^GSPC"); hb = z["hb"]; h = hb[-1]; o = []; sg = lambda x, u="%": ("+" if x > 0 else "−" if x < 0 else "") + f"{abs(x):.1f}{u}"
    if not v: return o, ""
    up = [n for n in (20, 60, 200) if v["ma"][n]]; r20 = v["r"][20]; tr = "상승" if v["ma"][20] and v["ma"][60] else "하락" if not v["ma"][20] and not v["ma"][60] else "방향 엇갈림"; o.append(["추세", tr, f"{v['name']} 20일 {sg(r20)}, 이동평균선 위: {', '.join(f'{n}일선' for n in up) or '없음'}"])
    sh = lambda x: x["ma20"][0] / x["ma20"][1] * 100 if x["ma20"][1] else None; a, b = sh(h), sh(hb[-6]) if len(hb) > 5 else None; br = "자료 부족" if a is None or b is None else "확대" if a - b >= 5 else "축소" if a - b <= -5 else "비슷"
    o.append(["상승 참여", br, f"20일선 위 종목 {a:.0f}%, 5거래일 전 {b:.0f}%. 오늘 오른 종목 {h['up'] / h['n'] * 100:.0f}%" if b is not None and a is not None else "기록이 짧습니다"])
    p = v["pct"]; o.append(["변동성", "자료 부족" if p is None else "평소보다 큼" if p >= 80 else "평소보다 작음" if p <= 20 else "평소 범위", f"20일 실현변동성 {v['rv'][20]:.1f}%, 직전 {v['pn']}거래일 가운데 {p}% 위치. 5일은 {v['rv'][5]:.1f}%" if p is not None else "비교할 기록이 60일보다 짧습니다"])
    def ch(i, n=20):
        s = S.get(i)
        if not s: return None
        c = closes(s); return None if len(c) <= n else (c[-1][1] - c[-1 - n][1]) * 100 if s["unit"] == "%" else (c[-1][1] / c[-1 - n][1] - 1) * 100
    if mk == "KR":
        fx = ch("KRW=X"); f = ((E.get("flow") or {}).get("kospi") or {}).get("v") or []; f20 = sum(f[-20:]) if len(f) >= 20 else None; bad = (fx is not None and fx > 1) + (f20 is not None and f20 < 0); good = (fx is not None and fx < -1) + (f20 is not None and f20 > 0)
        o.append(["자금 여건", "자료 부족" if fx is None and f20 is None else "부담" if bad > good else "우호" if good > bad else "엇갈림", ", ".join(x for x in (f"원/달러 20일 {sg(fx)}" if fx is not None else "", f"코스피 외국인 20일 {'순매수' if f20 > 0 else '순매도'} {abs(f20) / 1e4:.1f}조 원" if f20 is not None else "") if x)])
    else:
        t, x = ch("TIPS10Y"), ch("DX-Y.NYB"); bad = (t is not None and t >= 10) + (x is not None and x > 1); good = (t is not None and t <= -10) + (x is not None and x < -1); o.append(["자금 여건", "자료 부족" if t is None and x is None else "부담" if bad > good else "우호" if good > bad else "엇갈림", ", ".join(y for y in (f"10년 실질금리 20일 {sg(t, 'bp')}" if t is not None else "", f"달러인덱스 20일 {sg(x)}" if x is not None else "") if y)])
    idx = "지수 상승" if (v["r"][5] or 0) > .5 else "지수 하락" if (v["r"][5] or 0) < -.5 else "지수 보합"; return o, f"{idx} / 상승 참여 {br}" if br != "자료 부족" else idx
def build(z, S, E):
    V = {i: x for i in ("^KS11", "^KQ11", "^GSPC", "^IXIC", "^SOX") if i in S and (x := one(S[i]))}; o = dict(idx=V)
    vx = S.get("^VIX"); c = closes(vx) if vx else []
    if len(c) > 60: x = c[-1][1]; o["vix"] = dict(v=x, d=c[-1][0], pct=pct_of(x, [b for _, b in c[-253:-1]]), live=vx["v"][-1] if vx.get("live") else None)
    for mk in ("KR", "US"):
        if z.get(mk):
            a, t = state(mk, z[mk], V, S, E); hb = z[mk]["hb"]; dsp = [(h.get("dsp") or [None])[0] for h in hb]; o[mk] = dict(st=a, head=t, d=z[mk]["d"], dsp=hb[-1].get("dsp"), dpct=pct_of(dsp[-1], dsp[:-1]), dn=len([x for x in dsp[:-1] if x is not None]), dcap=hb[-1].get("dcap"), rcap=hb[-1].get("rcap"), dhist=[[h["d"] for h in hb], dsp])
    return o
