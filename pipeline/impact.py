"""지표가 주식·채권·부동산 가격에 어떻게 받아들여지는가. 함께 움직인 정도이지 원인이나 전망이 아니다.
시장 반응도: 지표가 크게 움직인 날(최근 250일 가운데 상위 20%) 또는 발표일에 자산이 움직인 폭 ÷ 나머지 날의 폭.
자산 변동성: 그 자산들의 최근 20거래일 변동성이 직전 1년 가운데 어디쯤인가. 미국 지표에 대한 한국 자산의 반응은 다음 거래일로 잰다"""
import math
from bisect import bisect_right
from datetime import date
from vol import closes, pct_of
# 분류, 자산, 지역. 부동산은 매일 값이 나오는 상장 리츠이며 집값이 아니다
ASSETS = [("주식", "^GSPC", "US"), ("주식", "^KS11", "KR"), ("채권", "UST10Y", "US"), ("채권", "KR10Y", "KR"), ("부동산", "XLRE", "US"), ("부동산", "329200.KS", "KR")]
NAME = {"^GSPC": "S&P 500", "^KS11": "코스피", "UST10Y": "미국채 10년 금리", "KR10Y": "국고채 10년 금리", "XLRE": "미국 리츠(XLRE)", "329200.KS": "한국 리츠(TIGER 리츠부동산인프라)"}
SELF = {"us10": {"UST10Y"}, "us2": {"UST10Y"}, "vix": {"^GSPC"}}      # 지표가 그 자산 자체이거나 그 자산으로 계산되면 빼야 한다
SAME = {"KRW=X"}                                                       # 한국 장중에 거래돼 한국 자산과 같은 날로 맞추는 지표
def steps(c, rate):
    """[(날짜, 하루 변화)]. 금리는 bp, 나머지는 로그수익률 %"""
    return [(b[0], (b[1] - a[1]) * 100 if rate else math.log(b[1] / a[1]) * 100) for a, b in zip(c, c[1:])]
def sd(x): m = sum(x) / len(x); return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))
def asset(s):
    x = steps(closes(s), s["unit"] == "%"); r = [v for _, v in x]
    if len(r) < 81: return None
    now = sd(r[-20:]); past = [sd(r[i - 20:i]) for i in range(max(20, len(r) - 252), len(r))]
    return dict(x=x, sd=now, pct=pct_of(now, past), med=sorted(past)[len(past) // 2], u="bp" if s["unit"] == "%" else "%")
def land(days, hot, nxt):
    """지표 날짜를 자산의 거래일로 옮긴다. nxt 면 그 뒤 첫 거래일, 아니면 같은 날. 닷새 넘게 벌어지면 버린다"""
    o = set(); have = set(days)
    for d in hot:
        if not nxt: o |= {d} & have; continue
        k = bisect_right(days, d)
        if k < len(days) and (date.fromisoformat(days[k]) - date.fromisoformat(d)).days <= 5: o.add(days[k])
    return o
def react(x, hot, lo, hi, nxt, least):
    """(배율, 그날 평균 폭, 나머지 날 평균 폭, 그날 수, 점수). 우연으로 볼 만한 차이(t < 2)는 0점, 2배면 100점"""
    days = [d for d, _ in x]; h = land(days, hot, nxt); w = [(d, abs(v)) for d, v in x if lo <= d <= hi]; a = [v for d, v in w if d in h]; b = [v for d, v in w if d not in h]
    if len(a) < least or len(b) < 60: return None
    ma, mb = sum(a) / len(a), sum(b) / len(b); se = math.sqrt(sd(a) ** 2 / len(a) + sd(b) ** 2 / len(b))
    if not mb or not se: return None
    r = ma / mb; return r, ma, mb, len(a), round(min(100, (r - 1) * 100)) if r > 1 and (ma - mb) / se >= 2 else 0
def assets(S): return {i: q for _, i, _ in ASSETS if i in S and (q := asset(S[i]))}
def table(A): return [dict(c=c, id=i, name=NAME[i], mk=mk, sd=round(A[i]["sd"], 2), med=round(A[i]["med"], 2), pct=A[i]["pct"], u=A[i]["u"], d=A[i]["x"][-1][0]) for c, i, mk in ASSETS if i in A]
def measure(k, lead, x, pub, A):
    """x 는 focus.kind 의 결과. 매일 나오는 지표는 크게 움직인 날, 월간 지표는 실제 발표일(pub)로 잰다. 잴 수 없으면 None"""
    if x["per"] == "D":
        st = steps(list(zip(x["d"], x["v"])), x["unit"] == "%")[-250:]
        if len(st) < 120: return None
        cut = sorted(abs(v) for _, v in st)[int(len(st) * .8)]; hot = [d for d, v in st if abs(v) >= cut and v]; lo, hi, least, how = st[0][0], None, 20, "big"
    elif pub: hot = sorted(set(pub)); lo, hi, least, how = hot[0], None, 10, "pub"
    else: return None
    rows = []
    for c, i, mk in ASSETS:
        if i not in A or i in SELF.get(k, ()): continue
        q = react(A[i]["x"], hot, lo, hi or "9999", mk == "KR" and lead not in SAME, least)
        if q: rows.append(dict(c=c, id=i, name=NAME[i], x=round(q[0], 2), on=round(q[1], 2), off=round(q[2], 2), n=q[3], s=q[4], pct=A[i]["pct"], u=A[i]["u"]))
    if not rows: return None
    by = {}; [by.setdefault(r["c"], []).append(r["s"]) for r in rows]; m = round(sum(sum(v) / len(v) for v in by.values()) / len(by))
    w = [(r["s"], r["pct"]) for r in rows if r["s"] and r["pct"] is not None]; v = round(sum(a * b for a, b in w) / sum(a for a, _ in w)) if w else 0
    return dict(how=how, rows=rows, m=m, v=v)
