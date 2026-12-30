"""오늘의 자료 고르기: 이미 모은 공시·뉴스·통계에서 새롭고, 크고, 시장이 반응한 것을 하루 3~5건 고른다.
점수의 모든 항목을 함께 남긴다. 골랐다는 것은 '먼저 확인할 만하다'는 뜻이며 오를 종목이라는 뜻이 아니다."""
import datetime as D, math, re
KST = D.timezone(D.timedelta(hours=9)); W = dict(new=20, size=20, react=15, liq=20, rep=10, src=5, mine=15)
BASE = {"공급계약": 70, "실적": 75, "가이던스": 70, "설비투자": 65, "인수·투자": 60, "임상·허가": 65, "자사주": 45, "증자·사채": 60, "규제·정책": 55, "소송·사고": 45, "대량보유": 40, "거시·금리": 45}
ANTI = {"공급계약": "마진이 낮거나 여러 해에 나눠 매출로 잡히면 이익에는 작게 나타납니다.", "실적": "일회성 손익이나 환율 효과를 빼면 다를 수 있습니다.", "증자·사채": "자금이 쓰일 곳에 따라 부담이 아니라 성장 투자일 수 있습니다.", "자사주": "소각이 아니라 단순 취득이면 주식 수는 줄지 않습니다.", "임상·허가": "다음 단계의 성공이나 매출 규모를 보장하지 않습니다.", "인수·투자": "인수 대금과 조달 방법에 따라 주주 부담이 커질 수 있습니다."}
NEXT = {"공급계약": "다음 분기 매출과 영업이익률", "실적": "확정 공시의 일회성 항목과 다음 분기 전망", "증자·사채": "발행가와 전환 조건, 자금 사용 목적", "자사주": "소각 여부와 기간", "임상·허가": "다음 단계 일정과 허가 당국 발표", "인수·투자": "인수 자금 조달 공시"}
def pct(x): m = re.search(r"([\d.,]+)\s*%", x); return float(m[1].replace(",", "")) if m else None
def score(x, now, info, topic, mine, fb, liq=lambda i: None):
    """(점수, 항목별 점수, 이유 목록, 반대 근거)"""
    s, why = {}, []; i = x["ids"][0] if x["ids"] else None; sec = info(i) if i else None; age = max(0., (now - (x.get("at1") or x["at"])) / 3600)
    s["new"] = 100 * math.exp(-age / 18); big = next((pct(d) for d in x.get("deal") or [] if "매출" in d and pct(d)), None); s["size"] = min(100, BASE.get(x["kind"], 30) * (.5 + min(1.5, big / 20) if big else .8)); big and why.append(f"최근 매출의 {big:.0f}% 규모")
    r = next((z for j, z in x.get("re") or [] if j == i), None); d = None
    if r and r.get("on") is not None: d = r["on"] - (r.get("onb") or 0); s["react"] = min(100, abs(d) * 9); abs(d) >= 3 and why.append(f"당일 시장보다 {d:+.1f}%p")
    t = topic.get(sec)
    if t and t.get("x"): s["rep"] = min(100, t["x"] * 25); t["x"] >= 1.8 and why.append(f"{sec} 관련 사건이 평소의 {t['x']}배")
    s["src"] = min(100, 35 * len(x["src"])) if not x.get("day") else 80; len(x["src"]) >= 3 and why.append(f"매체 {len(x['src'])}곳이 따로 보도")
    q = i and liq(i)
    if q: s["liq"] = max(0, min(100, (math.log10(q) - 9) * 40)); q >= 1e11 and why.append("거래가 많은 종목(20일 평균 " + (f"{q / 1e12:,.1f}조 원)" if q >= 1e12 else f"{q / 1e8:,.0f}억 원)"))
    m = i in mine[1] or sec in mine[0]; s["mine"] = 100 if m else 0; m and why.append("관심목록에 있는 " + ("종목" if i in mine[1] else "업종"))
    v = sum(s.get(k, 0) * w for k, w in W.items() if k in s) / sum(w for k, w in W.items() if k in s); f = 1 - .12 * min(4, fb.get("k:" + x["kind"], 0)) - .12 * min(4, fb.get("s:" + str(sec), 0)); v *= max(.4, f)
    a = ANTI.get(x["kind"], "제목만으로는 사실과 전망이 섞여 있을 수 있어 원문 확인이 필요합니다."); p = r and r.get("pre")
    if p is not None and p >= 10: a = f"알려지기 전 5거래일에 이미 {p:+.0f}% 올라 기대가 먼저 반영됐을 수 있습니다."
    elif d is not None and d <= -3: a = "좋은 소식처럼 보여도 주가는 시장보다 약했습니다. 시장이 이미 알고 있었거나 다르게 해석했을 수 있습니다."
    return v, {k: round(z) for k, z in s.items()}, why, a, sec, d
def pick(I, T, H, now, info, name, mine=((), ()), fb=None, seen=(), n=5, liq=lambda i: None):
    """I: 사건, T: 주제 집계, H: 가설, seen: 이미 보낸 사건. 업종마다 두 건, 종류마다 두 건까지만"""
    tp = {e["k"]: e for e in (T or {}).get("list", []) if e["t"] == "s"}; ts = int(now.timestamp()); C = []
    for x in I:
        if x["id"] in seen or x.get("cancel") and not x["ids"] or x["kind"] in ("기타", "시황") and len(x["src"]) < (2 if x["ids"] else 3): continue
        if ts - (x.get("at1") or x["at"]) > 40 * 3600: continue
        v, s, why, a, sec, d = score(x, ts, info, tp, mine, fb or {}, liq)
        if v < 38 or not why and v < 50: continue
        C.append((v, x, s, why or ["새로 나온 " + x["kind"]], a, sec, d))
    C.sort(key=lambda c: -c[0]); o, by, bk, one = [], {}, {}, set()
    for v, x, s, why, a, sec, d in C:
        z = x["ids"][0] if x["ids"] else x["id"]
        if z in one: continue
        if sec and by.get(sec, 0) >= 2 or bk.get(x["kind"], 0) >= 2: continue
        one.add(z); by[sec] = by.get(sec, 0) + 1; bk[x["kind"]] = bk.get(x["kind"], 0) + 1; i = x["ids"][0] if x["ids"] else None; it = x["items"][0]
        hs = [h["id"] for h in H.values() if h["st"] == "open" and h["kind"] != "old" and (i and h["obj"] == i or sec and str(h["obj"]).endswith(":" + sec))][:4]
        o.append(dict(id=x["id"], t=x["t"], kind=x["kind"], u=it["u"], s=it["s"], at=x.get("at1") or x["at"], day=x.get("day"), obj=i, n=name(i) if i else None, sec=sec, v=round(v), sc=s, why=why, anti=a, next=NEXT.get(x["kind"], "원문과 다음 거래일의 거래대금"), hs=hs, d=None if d is None else round(d, 1), deal=(x.get("deal") or [])[:3]))
        if len(o) >= n: break
    return o
