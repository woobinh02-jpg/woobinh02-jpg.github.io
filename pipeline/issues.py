"""뉴스와 공시를 사건으로 묶는다. 제목에 적힌 것만 사실로 다루고, 이유는 단정하지 않는다.
묶는 기준: 48시간 안에 나왔고 (제목이 거의 같거나 / 같은 회사이면서 핵심 숫자가 같거나 / 같은 회사·같은 사건 종류이면서 제목이 비슷할 때). 계약금액이 서로 다르면 묶지 않는다."""
import datetime as D, hashlib, re
KST = D.timezone(D.timedelta(hours=9))
KIND = [("공급계약", r"공급계약|수주|납품 계약|유지보수 .*계약"), ("실적", r"실적|영업이익|잠정|어닝|흑자|적자"), ("증자·사채", r"유상증자|전환사채|신주인수권|교환사채|무상증자"), ("인수·투자", r"인수|합병|분할|지분|출자|타법인|시설투자|취득"), ("주주환원", r"자사주|자기주식|배당|소각"), ("임상·허가", r"임상|품목허가|FDA|신약"), ("규제·정책", r"규제|관세|제재|공정위|정책|법안|지원"), ("소송·사고", r"소송|횡령|배임|사고|화재|해킹|거래정지|불성실"), ("거시·금리", r"FOMC|기준금리|국고채|국채|물가|CPI|고용|환율|연준|금통위"), ("시황", r"코스피|코스닥|증시|마감|시황|지수")]
MAJOR = re.compile(r"공급계약|유상증자결정|전환사채권발행|신주인수권부사채|시설투자|타법인주식|합병|분할결정|영업\(잠정\)실적|매출액또는손익구조|주식소각|자기주식취득결정|자기주식처분결정|투자판단관련|영업정지|횡령|소송등의|최대주주변경(?!을수반)|품목허가|임상")
CLAIM = re.compile(r"[\"“”']|전망|관측|가능성|검토|추진|예상|설$|우려|기대|주의보|\?")
def words(t): return re.sub(r"\[[^\]]*\]|\([^)]{1,8}\)$|…|·", " ", t)
def grams(t): s = re.sub(r"[^0-9A-Za-z가-힣]", "", words(t)); return {s[i:i + 2] for i in range(len(s) - 1)}
def sim(a, b): return len(a & b) / len(a | b) if a and b else 0
def nums(t):
    """핵심 숫자: 금액은 억 단위로, 비율은 그대로. '1조821억'과 '1조 821억원'은 같은 값이다"""
    o = set(); t = t.replace(",", "")
    for a, b in re.findall(r"(\d+(?:\.\d+)?)\s*조(?:\s*(\d+(?:\.\d+)?)\s*억)?", t): o.add(("억", round(float(a) * 10000 + float(b or 0))))
    for a in re.findall(r"(?<![조\d.])\s(\d+(?:\.\d+)?)\s*억", re.sub(r"\d+(?:\.\d+)?\s*조\s*\d*(?:\.\d+)?\s*억?", " ", " " + t)): o.add(("억", round(float(a))))
    for a in re.findall(r"(\d+(?:\.\d+)?)\s*%", t): o.add(("%", float(a)))
    return o
def near(a, b): return any(x == y or x[0] == y[0] == "억" and min(x[1], y[1]) >= 1000 and abs(x[1] - y[1]) / max(x[1], y[1]) <= .1 for x in a for y in b)
EN = [("규제·정책", r"tariff|duties|export control|Section (232|301)|entity list|onshoring|guidance|proposes|finalizes"), ("임상·허가", r"FDA (approv|grants|authoriz)")]
def kind(t): return next((k for k, p in EN if re.search(p, t, re.I)), None) or next((k for k, p in KIND if re.search(p, t)), "기타")
def url(u): return re.sub(r"[?&](utm_\w+|ref|sid|from)=[^&]*", "", u).rstrip("?&/")
class Names:
    """회사 이름 찾기. 흔한 낱말과 겹치는 이름은 앞뒤가 끊겨 있을 때만 인정하고, 두 글자 이름은 쓰지 않는다"""
    COMMON = {"대상", "미래", "신성", "보해", "한창", "동방", "남성", "세계", "한국", "서울", "우리", "하나", "진로", "국보", "대한", "조선", "레이", "모델", "네오", "크라운", "제일", "오늘", "대원", "유니온", "비상", "인포", "글로벌", "이노", "파라다이스", "태양", "전방", "신세계", "디자인", "마이크로", "코스맥", "평화", "에너지", "바이오"}
    def __init__(s, rows): s.n = sorted(((re.sub(r"\s", "", r["n"]), r["id"]) for r in rows if len(r["n"]) >= 3 and r["n"] not in s.COMMON), key=lambda x: -len(x[0])); s.short = {}; [s.short.setdefault(a[:2], []).append((a, i)) for a, i in s.n]
    def find(s, t, extra=()):
        o = list(extra); used = []
        for i in range(len(t) - 2):
            for a, c in s.short.get(t[i:i + 2], []):
                if t.startswith(a, i) and not any(x <= i < y for x, y in used):
                    b, e = t[i - 1:i] if i else "", t[i + len(a):i + len(a) + 1]
                    if re.match(r"[가-힣A-Za-z]", b) or re.match(r"[A-Za-z]", e) and re.match(r"[A-Za-z]", a[-1]): continue
                    if e and re.match(r"[가-힣]", e) and not re.match(r"(이|가|은|는|을|를|의|에|와|과|도|서|측|발)", e): continue
                    used.append((i, i + len(a)))
                    if c not in o: o.append(c)
                    break
        return o
def cluster(items, names):
    C = []
    for n in sorted(items, key=lambda n: n["at"]):
        t = n["t"]; x = dict(n=n, g=grams(t), v=nums(t), k=kind(t), c=set(names.find(t, n.get("k", [])))); best = None
        for c in reversed(C):
            if n["at"] - c["at1"] > 48 * 3600: continue
            for y in c["i"]:
                s = sim(x["g"], y["g"]); same = bool(x["c"] & y["c"]); av, bv = {q for q in x["v"] if q[0] == "억"}, {q for q in y["v"] if q[0] == "억"}
                if x["k"] == y["k"] == "공급계약" and av and bv and not near(av, bv): continue
                if s >= .5 or same and near(av, bv) and s >= .12 or same and x["k"] == y["k"] and x["k"] not in ("기타", "시황") and s >= .28 or not x["c"] and not y["c"] and x["k"] == y["k"] and near(x["v"], y["v"]) and s >= .25:
                    if best is None or s > best[0]: best = (s, c)
        if best: best[1]["i"].append(x); best[1]["at1"] = n["at"]
        else: C.append(dict(i=[x], at1=n["at"]))
    return C
def base(t): return re.sub(r"\[[^\]]*\]|\s", "", t)
def reaction(px, bpx, sec, day, late, unknown):
    """px·bpx·sec: {날짜: 종가}. 장 마감 뒤에 나온 소식은 다음 거래일부터 본다. 시각을 모르면 그날과 다음 날을 나란히 두고 이유를 정하지 않는다"""
    d = sorted(set(px) & set(bpx)); i = next((k for k, x in enumerate(d) if x >= day), None)
    if i is None: return dict(st="wait")
    on = d[i] == day; s0 = i + 1 if on and late else i; r = lambda a, b, P: None if a < 0 or b >= len(d) or P.get(d[a]) is None or P.get(d[b]) is None else round((P[d[b]] / P[d[a]] - 1) * 100, 2)
    o = dict(st="ok" if s0 < len(d) else "wait", day=d[i] if on else None, on=r(i - 1, i, px) if on else None, onb=r(i - 1, i, bpx) if on else None, ons=r(i - 1, i, sec) if on else None, pre=r(i - 6, i - 1, px), preb=r(i - 6, i - 1, bpx), first=d[s0] if s0 < len(d) else None, unknown=unknown, late=late, after={})
    for h in (1, 5, 20): a, b, c = r(s0 - 1, s0 - 1 + h, px), r(s0 - 1, s0 - 1 + h, bpx), r(s0 - 1, s0 - 1 + h, sec); o["after"][h] = None if a is None else [a, round(a - b, 2) if b is not None else None, round(a - c, 2) if c is not None else None]
    return o
def close_of(cid): return 15 * 60 + 30 if cid.endswith((".KS", ".KQ")) else None
def when(at, cid):
    """발표 시각을 그 시장의 날짜와 '장 마감 뒤인가'로 바꾼다"""
    if close_of(cid) is None:
        from zoneinfo import ZoneInfo
        t = D.datetime.fromtimestamp(at, ZoneInfo("America/New_York")); return str(t.date()), t.hour * 60 + t.minute >= 960
    t = D.datetime.fromtimestamp(at, KST); return str(t.date()), t.hour * 60 + t.minute >= 930
def deal_line(x):
    w = lambda v: f"{v / 1e12:.2f}조 원" if v >= 1e12 else f"{v / 1e8:,.0f}억 원"; o = []
    if not x.get("amt"): o.append("원문에 계약금액이 적혀 있지 않습니다" + (f"(공시유보, 기한 {x['hold']})" if x.get("hold") else "(경영상 비밀로 공시를 미뤘을 수 있음)"))
    if x.get("amt"): o.append(f"계약금액 {w(x['amt'])}" + ("(조건부 포함)" if x.get("cond") else ""))
    if x.get("pct") is not None: o.append(f"최근 연매출의 {x['pct']:g}%")
    if x.get("s") and x.get("e"):
        y = (D.date.fromisoformat(x["e"]) - D.date.fromisoformat(x["s"])).days / 365.25; o.append(f"기간 {x['s']}~{x['e']}" + (f"(약 {y:.1f}년). 총액을 한 해 매출로 보면 안 됩니다" if y > 1.05 else ""))
    if x.get("cp"): o.append(f"상대방 {x['cp']}")
    return o
def build(news, fil, deals, names, info, price, now, prio=()):
    """info(id) → 행, price(id) → (종목, 시장, 섹터 종가 dict)"""
    out = []; cut = now - 7 * 86400; memo = {}
    def P(i):
        if i not in memo: memo[i] = price(i)
        return memo[i]
    def react(cid, day, late, unknown): p = P(cid); return None if not p else reaction(*p, day, late, unknown)
    for c in cluster([n for n in news if n["at"] >= cut], names):
        I = c["i"]; f = I[0]; ids = [i for i in dict.fromkeys(k for x in I for k in sorted(x["c"])) if info(i)][:4]; kd = next((x["k"] for x in I if x["k"] != "기타"), "기타"); uniq = []
        for x in I:
            if not any(sim(x["g"], y["g"]) >= .75 for y in uniq): uniq.append(x)
        new = [x for x in I[1:] if x["v"] - set().union(*(y["v"] for y in I[:I.index(x)]))]; cl = [x for x in I if CLAIM.search(x["n"]["t"])]; src = sorted({x["n"]["s"] for x in I} | {d[0] for x in I for d in x["n"].get("x", [])}); offi = sum(x["n"]["s"] == "미 연준" for x in I); lead = next((x for x in I if not CLAIM.search(x["n"]["t"])), f)
        r = []
        for i in ids[:2]:
            day, late = when(f["n"]["at"], i); z = react(i, day, late, False)
            if z: r.append([i, z])
        out.append(dict(id="n" + hashlib.md5(url(f["n"]["u"]).encode()).hexdigest()[:10], kind=kd, t=lead["n"]["t"], at=f["n"]["at"], at1=c["at1"], g=sorted({g for x in I for g in x["n"]["g"]}), ids=ids, src=src, orig=len(uniq), off=offi, claim=[I.index(x) for x in cl], fresh=[I.index(x) for x in new], items=[dict(t=x["n"]["t"], u=x["n"]["u"], s=x["n"]["s"], at=x["n"]["at"], f=x["n"].get("f"), x=x["n"].get("x", [])) for x in I], re=r, age=round((now - c["at1"]) / 3600)))
    B = {}
    for i, L in fil.items():
        for f in L:
            if MAJOR.search(f["t"]) and info(i): B.setdefault((i, base(f["t"])), []).append(f)
    lim = str((D.datetime.fromtimestamp(now, KST) - D.timedelta(days=6)).date())
    for (i, b), L in B.items():
        L = sorted(L, key=lambda f: f["u"]); used = []
        for f in L:                                           # 정정 공시는 계약명이 같은 원공시에 붙이고, 알 수 없으면 같은 종류가 하나뿐일 때만 붙인다
            no = f["u"].split("=")[-1]; dl = deals.get(no) or {}; fix = f["t"].startswith("[")
            tgt = next((c for c in used if fix and dl.get("name") and c["nm"] == dl["name"]), None) or (used[0] if fix and len(used) == 1 and not (dl.get("name") and used[0]["nm"]) else None)
            if tgt: tgt["L"].append((f, dl))
            else: used.append(dict(nm=dl.get("name"), L=[(f, dl)]))
        for c in used:
            f, dl = c["L"][-1]; f0 = c["L"][0][0]
            if f["d"] < lim: continue
            z = react(i, f0["d"], False, True); q = info(i); cancel = bool(re.search("해지|철회|취소", f["t"])); src_missing = f0["t"].startswith("[")
            out.append(dict(id="d" + f0["u"].split("=")[-1], kind=kind(b), t=f"{q['n']}: {b}", at=int(D.datetime.fromisoformat(f0["d"] + "T00:00:00+09:00").timestamp()), at1=int(D.datetime.fromisoformat(f["d"] + "T00:00:00+09:00").timestamp()), day=f0["d"], g=[], ids=[i], src=["DART"], orig=1, off=1, claim=[], fresh=[], items=[dict(t=x["t"], u=x["u"], s=x["by"], d=x["d"]) for x, _ in c["L"]], fix=sum(x["t"].startswith("[") for x, _ in c["L"]), src_missing=src_missing, cancel=cancel, deal=deal_line(dl) if dl else [], nodoc="공급계약" in b and not dl, w=dl.get("pct"), re=[[i, z]] if z else [], age=max(0, round((now - D.datetime.fromisoformat(f["d"] + "T18:00:00+09:00").timestamp()) / 3600))))
    pr = set(prio); key = lambda x: (x["age"] <= 30, any(i in pr for i in x["ids"]), x["kind"] not in ("시황", "기타"), min(60, x.get("w") or 0) + 6 * x["orig"] + 5 * x["off"], x["at1"])
    N = sorted((x for x in out if x["id"][0] == "n"), key=key, reverse=True)[:160]; F = sorted((x for x in out if x["id"][0] == "d"), key=key, reverse=True)[:220]
    for x in N:                                               # 같은 회사의 공시가 이틀 안에 있으면 연결만 해 둔다(합치지는 않음)
        rel = [y["id"] for y in F if set(y["ids"]) & set(x["ids"]) and abs(y["at"] - x["at"]) < 2.5 * 86400 and y["kind"] == x["kind"]]
        if rel: x["rel"] = rel[:3]
    return N + F
