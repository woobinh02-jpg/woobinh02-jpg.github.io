"""그 시점에 받은 자료만으로 만드는 시황 요약. 문장은 정해진 틀이고, 근거가 약하면 결론을 내지 않는다. 한 번 저장한 회차는 다시 쓰지 않는다"""
import datetime as D
sg = lambda x, u="%", d=2: ("+" if x > 0 else "−" if x < 0 else "") + f"{abs(x):.{d}f}{u}"
def josa(w, a, b): c = ord(w[-1]) if w else 0; return w + (a if 0xAC00 <= c <= 0xD7A3 and (c - 0xAC00) % 28 else b)
def chg(s, n=1):
    v = s["v"]; return None if len(v) <= n else (v[-1] - v[-1 - n]) * 100 if s["unit"] == "%" else (v[-1] / v[-1 - n] - 1) * 100
def cands(mk, z, V, F, S):
    """(눈에 띄는 정도 0~100, 문장, 근거, 반대 근거·불확실성, 질문, 판정 규칙, 링크)"""
    o = []; h = z["breadth"]; ids = ("^KS11", "^KQ11") if mk == "KR" else ("^GSPC", "^IXIC"); a, b = S.get(ids[0]), S.get(ids[1]); up = h["up"] / h["n"] * 100 if h["n"] else None; nm = "국내" if mk == "KR" else "S&P 500"
    if a and b and up is not None:
        x, y = chg(a), chg(b)
        if x * y < 0 and min(abs(x), abs(y)) >= .3: o.append((55 + min(40, abs(x - y) * 8), f"{josa(a['name'], '과', '와')} {b['name']}의 방향이 갈렸습니다.", [f"{a['name']} {sg(x)}, {b['name']} {sg(y)}", f"{nm} 종목 {h['n']:,}개 중 {up:.0f}%가 올랐습니다"], "하루의 차이일 수 있습니다. 5거래일 수익률도 갈렸는지 봐야 합니다.", f"다음 5거래일에도 {josa(b['name'], '이', '가')} {josa(a['name'], '을', '를')} 앞서는가?" if y > x else f"다음 5거래일에도 {josa(a['name'], '이', '가')} {josa(b['name'], '을', '를')} 앞서는가?", dict(t="rel", a=ids[1] if y > x else ids[0], b=ids[0] if y > x else ids[1], n=5), "#market"))
        if (x > .3 and up < 45) or (x < -.3 and up > 55): o.append((60 + min(35, abs(up - 50) * 1.5), f"{josa(a['name'], '은', '는')} {'올랐지만' if x > 0 else '내렸지만'} {'내린' if x > 0 else '오른'} 종목이 더 많았습니다.", [f"{a['name']} {sg(x)}, 오른 종목 {up:.0f}%", f"동일가중 평균 {sg(h['ew1'])}"], "지수 비중이 큰 몇 종목의 영향일 수 있습니다. 기여도 자료가 없어 원인은 정하지 않습니다.", f"다음 5거래일에도 상승 종목 비율이 {'50%를 밑도는가' if x > 0 else '50%를 넘는가'}?", dict(t="man"), "#market"))
        if x * y > 0 and abs(x) >= 1.5: o.append((45 + min(50, abs(x) * 9), f"{josa(a['name'], '과', '와')} {josa(b['name'], '이', '가')} 함께 크게 {'올랐습니다' if x > 0 else '내렸습니다'}.", [f"{a['name']} {sg(x)}, {b['name']} {sg(y)}", f"오른 종목 {up:.0f}%"], "앞선 며칠의 움직임을 되돌린 것인지 확인이 필요합니다.", f"5거래일 뒤 {josa(a['name'], '이', '가')} 오늘 종가보다 {'높은가' if x > 0 else '낮은가'}?", dict(t="dir", a=ids[0], n=5, sign=1 if x > 0 else -1), "#market"))
    v = V.get(mk) or {}
    for n, s, w in v.get("st", []):
        if n == "상승 참여" and s in ("확대", "축소"): o.append((62, f"{nm} 시장에서 상승에 참여하는 종목이 {'늘고' if s == '확대' else '줄고'} 있습니다.", [w, v["head"]], "이동평균선 비율은 급락 뒤 반등에서도 빠르게 올라갑니다.", "5거래일 뒤에도 20일선 위 종목 비율이 오늘보다 " + ("높은가?" if s == "확대" else "낮은가?"), dict(t="man"), "#market"))
        if n == "변동성" and s in ("평소보다 큼", "평소보다 작음"): o.append((50, f"{'한국' if mk == 'KR' else '미국'} 증시의 변동성이 {s.replace('큼', '큽니다').replace('작음', '작습니다')}.", [w], "변동성은 방향을 알려 주지 않습니다.", "20일 실현변동성이 다음 회차에 더 " + ("커졌는가?" if s == "평소보다 큼" else "작아졌는가?"), dict(t="man"), "#market"))
    if v.get("dpct") is not None and v["dpct"] >= 85: o.append((52, "지수보다 개별 종목이 크게 움직인 날입니다.", [f"종목 간 등락 차이 {v['dsp'][0]}%p, 최근 {v['dn']}거래일 가운데 {v['dpct']}% 위치"], "상·하한가 종목이 많으면 커집니다.", "크게 오른 종목이 특정 산업에 몰려 있는가?", dict(t="man"), "#market"))
    for g in F["items"]:
        r = g["rows"][0]; m = r["m"][1] if len(r["m"]) > 1 else None
        if r["per"] != "D" or not m or (m[3] or 0) < 85: continue
        o.append((m[3] - 25, f"{josa(r['name'], '이', '가')} 최근 {m[0]}거래일 동안 평소보다 크게 움직였습니다.", [f"{m[0]}거래일 {sg(m[1], m[2], 0 if m[2] == 'bp' else 1)}, 직전 {m[4]}일 가운데 {m[3]}% 위치", g["why"]], g["alt"], g["q"], dict(t="man"), "#macro"))
    return sorted(o, key=lambda x: -x[0])
def compose(ses, now, Z, V, F, S, issues, events, prev=None):
    """ses: pre(한국 장전) · live · close(한국 마감 뒤)"""
    mk = "US" if ses == "pre" else "KR"; z = Z.get(mk) or Z.get("KR") or Z.get("US"); C = cands(z["mk"], z, V, F, S); other = cands("KR" if mk == "US" else "US", Z["KR" if mk == "US" else "US"], V, F, S) if Z.get("KR" if mk == "US" else "US") else []; pick = next((c for c in C if c[0] >= 50), None) or next((c for c in other if c[0] >= 60), None); t = now.date()
    if pick: main = dict(t=pick[1], ev=pick[2][:2], anti=pick[3], q=pick[4], rule=pick[5], href=pick[6])
    else: a = S["^GSPC" if mk == "US" else "^KS11"]; main = dict(t="두드러진 변화가 없었습니다.", ev=[f"{a['name']} {sg(chg(a))}", f"오른 종목 {z['breadth']['up'] / z['breadth']['n'] * 100:.0f}%"], anti="평소 범위 안의 움직임이라 이유를 붙이지 않습니다.", q="다음 회차에도 조용한가?", rule=dict(t="man"), href="#market")
    nx = next((e for e in events if e["level"] >= 2 and e["d"] >= str(t)), None); main["when"] = "다음 회차" + (f", 가까운 주요 일정은 {nx['d'][5:].replace('-', '/')} {nx['title']}" if nx else "")
    line = lambda i: None if i not in S else dict(id=i, n=S[i]["name"], v=S[i]["v"][-1], c=round(chg(S[i]) or 0, 2), u="bp" if S[i]["unit"] == "%" else "%", d=S[i]["d"][-1], live=bool(S[i].get("live")))
    top = [dict(t=x["t"], id=x["id"], kind=x["kind"], src=len(x["src"]), off=x["off"]) for x in issues if x["age"] <= 24 and x["kind"] not in ("기타", "시황")][:5]; st1 = lambda k: [dict(id=r["id"], n=r["n"], rk=r["rk"]) for r in sorted((r for r in Z["KR"]["rows"] if r["ok"] and r["st"] == k), key=lambda r: r["rk"])[:8]] if Z.get("KR") else []
    fo = sorted((g for g in F["items"] if g["s"]["a"] is not None), key=lambda g: -g["s"]["a"])[:3]; secs = lambda q: [[s["name"], s["x"][k1]] for s in q] if q else []
    k1 = 1 if z["secs"] and 1 in z["secs"][0]["x"] else "1"; sx = sorted((s for s in z["secs"] if s["x"][k1] is not None), key=lambda s: -s["x"][k1])
    return dict(ses=ses, at=int(now.timestamp()), day=str(t), kr=Z["KR"]["d"] if Z.get("KR") else None, us=Z["US"]["d"] if Z.get("US") else None, prov={m: Z[m].get("prov") for m in Z}, main=main, more=[dict(t=c[1], ev=c[2][:1], href=c[6]) for c in (C + other) if not pick or c[1] != pick[1]][:4],
                num=[x for i in (("^GSPC", "^IXIC", "^SOX", "^VIX", "UST10Y", "KRW=X", "CL=F") if ses == "pre" else ("^KS11", "^KQ11", "KRW=X", "^N225", "UST10Y", "^VIX")) if (x := line(i))], state={m: V[m]["st"] for m in ("KR", "US") if m in V}, sec=[secs(sx[:3]), secs(sx[-3:])], rates=F["rates"], focus=[dict(k=g["k"], t=g["t"]) for g in fo], top=top, d1=st1(1), corr=st1(4), ev=[dict(d=e["d"], t=e["t"], title=e["title"]) for e in events if e["level"] >= 2 and e["d"] >= str(t)][:4], note=closed(t))
# ---- 휴장: 규칙으로 구한 예정일. 거래소가 따로 정하는 임시 휴장은 들어 있지 않다 ----
KRX = {"2026-12-31": "연말 휴장", "2027-01-01": "새해", "2027-02-08": "설 연휴", "2027-02-09": "설 대체공휴일", "2027-03-01": "삼일절", "2027-05-05": "어린이날", "2027-05-13": "부처님오신날", "2027-08-16": "광복절 대체공휴일", "2027-09-14": "추석 연휴", "2027-09-15": "추석", "2027-09-16": "추석 연휴", "2027-10-04": "개천절 대체공휴일", "2027-10-11": "한글날 대체공휴일", "2027-12-27": "성탄절 대체공휴일", "2027-12-31": "연말 휴장"}
def easter(y):
    a = y % 19; b, c = divmod(y, 100); d, e = divmod(b, 4); g = (b - (b + 8) // 25 + 1) // 3; h = (19 * a + b - d - g + 15) % 30; i, k = divmod(c, 4); l = (32 + 2 * e + 2 * i - h - k) % 7; m = (a + 11 * h + 22 * l) // 451; n = h + l - 7 * m + 114; return D.date(y, n // 31, n % 31 + 1)
def nyse(y):
    nth = lambda m, w, n: D.date(y, m, 1) + D.timedelta(days=(w - D.date(y, m, 1).weekday()) % 7 + 7 * (n - 1)); lm = D.date(y, 5, 31); lm -= D.timedelta(days=lm.weekday()); obs = lambda d: d - D.timedelta(days=1) if d.weekday() == 5 else d + D.timedelta(days=1) if d.weekday() == 6 else d; th = nth(11, 3, 4)
    h = {nth(1, 0, 3): "마틴 루서 킹 데이", nth(2, 0, 3): "대통령의 날", easter(y) - D.timedelta(days=2): "성금요일", lm: "메모리얼 데이", obs(D.date(y, 6, 19)): "준틴스", obs(D.date(y, 7, 4)): "독립기념일", nth(9, 0, 1): "노동절", th: "추수감사절", obs(D.date(y, 12, 25)): "성탄절"}; n = D.date(y, 1, 1)
    if n.weekday() != 5: h[obs(n)] = "새해"
    early = {th + D.timedelta(days=1): "추수감사절 다음 날"} | ({D.date(y, 12, 24): "성탄 전날"} if D.date(y, 12, 24).weekday() < 5 and D.date(y, 12, 24) not in h else {}) | ({D.date(y, 7, 3): "독립기념일 전날"} if D.date(y, 7, 3).weekday() < 5 and D.date(y, 7, 3) not in h else {}); return h, early
def closed(t):
    o = []
    for k in range(0, 6):
        d = t + D.timedelta(days=k); h, e = nyse(d.year); w = "오늘" if k == 0 else f"{d.month}/{d.day}"
        if str(d) in KRX and d.weekday() < 5: o.append(f"{w} 한국 증시 휴장({KRX[str(d)]})")
        if d in h: o.append(f"{w} 미국 증시 휴장({h[d]})")
        if d in e: o.append(f"{w} 미국 증시 조기 폐장({e[d]}, 현지 13시)")
    return o[:3]
def trading(t): return t.weekday() < 5 and str(t) not in KRX
