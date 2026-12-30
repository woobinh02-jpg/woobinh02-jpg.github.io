"""자동 가설 실행: 수집이 끝난 뒤 돈다.  python -m thesis.run
순서: 자료 확인 → 만기 판정 → 재평가 → 새 신호 등록 → 화면 자료. 결과는 thesis/ 폴더에 쓴다. 개인용은 desk/thesis.py 가 SQLite 저장소로 같은 일을 한다."""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import paths
import datetime as D, json, re, time
import numpy as np
import brief as B, cases, picks as PK
from thesis import engine as E, links, rules, world
OUT = paths.OUT; KST = E.KST; DIR = OUT / "thesis"; KEEP = 45
def rd(f, d=None):
    try: return json.loads((OUT / f).read_text(encoding="utf-8"))
    except (OSError, ValueError): return d
def put(p, o): p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(p.name + ".tmp"); t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8"); paths.swap(t, p)
class JsonStore:
    """공개판 저장소: 진행 중과 최근 판정은 state.json, 오래된 판정은 요약 줄만 arch.json"""
    def load(s): z = rd("thesis/state.json", {}); s.arch = rd("thesis/arch.json", []); return {h["id"]: h for h in z.get("h", [])}, z.get("meta", {})
    def save(s, H, meta):
        old = str(D.datetime.now(KST).date() - D.timedelta(days=KEEP)); drop = [h for h in H.values() if h["st"] == "done" and h["out"]["day"] < old]
        if drop: s.arch += [row(h) for h in drop]; put(DIR / "arch.json", s.arch); [H.pop(h["id"]) for h in drop]
        n = dict(meta=meta, h=sorted(H.values(), key=lambda h: (h["t0"], h["id"]))); k = lambda z: json.dumps([[x for a, x in h.items() if a not in ("chk", "live")] for h in z.get("h", [])] + [{a: b for a, b in z.get("meta", {}).items() if a != "at"}], sort_keys=True)
        if k(json.loads(json.dumps(n))) != k(rd("thesis/state.json", {})): put(DIR / "state.json", n)      # 실제로 달라진 것이 없으면 저장본을 건드리지 않는다
    def past(s): return s.arch
def row(h):
    v0, v = h["vers"][0], h["vers"][-1]; o = h.get("out") or {}
    return {k: x for k, x in dict(id=h["id"], kind=h["kind"], rule=h["rule"], ver=h["ver"], rn=h["rn"], grp=h["grp"], mk=h["mk"], obj=h["obj"], name=h["name"], bench=h["bench"], h=h["h"], metric=h["metric"], op=h["op"], q=h["q"], t0=h["t0"], due=h["due"], made=h["made"], st=h["st"], res=h.get("res"), v0=v0["view"], v1=v["view"], val0=v0["val"], val1=v["val"], state=v["state"], asof=v["asof"], chg=v.get("chg"), n=len(h["vers"]),
        left=max(0, h["h"] - len(h["log"])) if h["h"] else None, y=o.get("y") if h["st"] == "done" else (h["log"][-1][1] if h["log"] else None), end=o.get("day"), hit0=o.get("hit0"), hit1=o.get("hit1"), mine=h.get("mine"), mhit=o.get("mine"), e0=o.get("e0"), b0=o.get("b0"), up=o.get("up"), second=o.get("second"), prem=h.get("prem") or None, live=h.get("live"), chk=h["chk"], obs=h.get("obs"), anti=h.get("anti") if h["st"] == "open" else None, see=h.get("see") if h["st"] == "open" else None, disc=h.get("disc"),
        why=v0["why"] if h["st"] == "open" else None, dead=h.get("dead"), rev=len(h.get("rev", [])) or None, base=(v0["base"] or {}).get("win"), win=v0["win"], cn=v0["n"], up1=[e["t"] for e in v["ev"] if e["s"] == 1] if h["st"] == "open" else None, dn1=[e["t"] for e in v["ev"] if e["s"] == -1] if h["st"] == "open" else None, miss=o.get("miss"), err=o.get("why"), src=h.get("src"), user=h.get("user")).items() if x is not None}
# ---------- 사건에서 나온 가설 ----------
def deals(en, H, day):
    """매출의 20% 이상, 100억 원 이상인 새 공급계약. 공시가 나온 날 종가부터 재므로 발표 전 움직임은 들어가지 않는다"""
    fil = rd("dart_all.json", {"fil": {}})["fil"]; K = rd("deals.json", {"k": {}})["k"]; z = en.W.m.get("KR"); new = []
    if not z or z["days"][-1] != day or en.now >= E.deadline("KR", day): return new
    for i, fs in fil.items():
        if i not in z["col"] or z["sec"][z["col"][i]] < 0: continue
        for f in fs:
            m = re.search(r"rcpNo=(\d+)", f["u"]); d = K.get(m[1]) if m else None
            if f["d"] != day or "공급계약" not in f["t"] or "정정" in f["t"] or "해지" in f["t"] or not d or not d.get("pct") or d["pct"] < 20 or (d.get("amt") or 0) < 1e10 or d.get("cond"): continue
            nm = str(z["names"][z["col"][i]]); sec = "sec:KR:" + z["secs"][z["sec"][z["col"][i]]]; ob = [["계약금액", "억 원", round(d["amt"] / 1e8)], ["최근 매출 대비", "%", d["pct"]]]; src = [[f["t"], f["u"], f["d"]]]; pre = E.r2((z["C"][-1, z["col"][i]] / z["C"][-21, z["col"][i]] - 1) * 100); k = E.hid("deal", i, m[1])
            if k not in H:
                H[k] = en.ask(k, "auto", "deal", "큰 공급계약 뒤의 주가", "사건", "KR", i, sec, 20, "rel", ">", f"{nm}의 대형 계약({d['pct']:.0f}%)이 앞으로 20거래일 동안 같은 섹터보다 나은 주가로 이어질까?", day, obs=ob + [["발표 전 20일 수익률", "%", pre]], src=src, trig="최근 매출의 20% 이상, 100억 원 이상인 신규 공급계약 공시(조건부·정정·해지 제외)", why="일감이 확정되면 이익 추정치가 올라갈 수 있습니다.", anti=(f"발표 전 20거래일에 이미 {pre:+.0f}% 올라 기대가 먼저 반영됐을 수 있습니다." if pre and pre > 15 else "마진이 낮거나 납기가 길면 이익에 미치는 영향은 작습니다."), see="다음 분기 매출과 영업이익률", inv="계약 해지·취소 공시가 나오면 무효", hold="같은 조건의 과거 공시를 아직 모으는 중이라 전망을 유보합니다. 주가 결과는 만기에 기록합니다."); new.append(k)
            y, q = int(day[:4]), (int(day[5:7]) - 1) // 3 + 1; fq = f"{y}-{q}Q"; q2 = E.hid("dealfin", i, m[1]); dl = {1: f"{y}-05-15", 2: f"{y}-08-14", 3: f"{y}-11-14", 4: f"{y + 1}-03-31"}[q]
            if q2 not in H: H[q2] = en.ask(q2, "auto", "dealfin", "계약의 실적 연결", "실적", "KR", i, None, 0, "fin", ">", f"{nm}의 {fq[:4]}년 {q}분기 매출이 1년 전보다 늘어날까?", day, due=dl, fq=fq, obs=ob, src=src, trig="큰 공급계약 공시에 붙는 장기 질문", crit=f"{fq[:4]}년 {q}분기 매출이 1년 전 같은 분기보다 크면 확인. 주가와는 따로 판정", why="계약이 실제 매출로 이어지는지는 주가가 아니라 실적으로만 확인할 수 있습니다.", anti="매출 인식이 여러 해에 나뉘면 가까운 분기에는 거의 드러나지 않습니다.", see=f"{dl}까지 나올 정기보고서", inv="계약 해지·취소 공시가 나오면 무효", hold="실적을 미리 맞힐 근거가 없어 전망을 유보합니다."); new.append(q2)
    return new
def news(en, H, meta, day):
    """소식은 늘었는데 상대강도는 떨어지는 섹터"""
    z = en.W.m.get("KR"); I = (rd("research.json") or {}).get("issues", []); new = []
    if not z: return new
    c = {}; t1 = en.now.timestamp()
    for x in I:
        if x.get("day") or not x.get("at") or t1 - x["at"] > 86400: continue
        for s in {z["secs"][z["sec"][z["col"][i]]] for i in x["ids"] if i in z["col"] and z["sec"][z["col"][i]] >= 0}: c[s] = c.get(s, 0) + 1
    nc = meta.setdefault("nc", {}); hist = [d for d in sorted(nc) if d < day][-20:]; nc[day] = c; [nc.pop(d) for d in sorted(nc)[:-40]]
    if len(hist) < 5 or z["days"][-1] != day or en.now >= E.deadline("KR", day): return new      # 견줄 날이 5일은 쌓여야 '늘었다'고 말할 수 있다
    for s, n in c.items():
        med = float(np.median([nc[d].get(s, 0) for d in hist])); o = f"sec:KR:{s}"
        if o not in rules.secs(en.W, "KR") or n < 3 or n < 2 * med: continue
        x5 = rules.ex(en.W, "KR", [o], 5)[:, 0]
        if not (x5[-1] < 0 and x5[-1] < x5[-6]) or any(h["rule"] == "newsfade" and h["obj"] == o and h["st"] == "open" for h in H.values()): continue
        k = E.hid("newsfade", s, day); H[k] = en.ask(k, "auto", "newsfade", "소식은 늘고 강도는 약해진 섹터", "뉴스", "KR", o, "^KS11", 5, "rel", "<", f"소식이 늘었는데도 약해진 {s} 섹터가 앞으로 5거래일 더 시장에 뒤처질까?", day, obs=[["최근 24시간 사건", "건", n], ["평소(중앙값)", "건", med], ["5일 시장 대비", "%p", E.r2(x5[-1])]], trig="24시간 동안의 사건 수가 평소의 2배 이상(3건 이상)인데 5일 시장 대비 수익률은 마이너스이고 더 나빠진 날", why="좋은 소식에도 오르지 못하면 기대가 이미 가격에 들어가 있었을 수 있습니다.", anti="소식이 악재였거나, 시장 전체 수급 때문에 잠시 눌린 것일 수 있습니다.", see="새 소식 없이도 상대강도가 돌아서는지", inv="5일 시장 대비가 플러스로 돌아서면 전제가 사라진 것으로 봄"); new.append(k)
    return new
def gurus(en, H, meta):
    """구루 기준을 새로 통과한 종목. 비교할 직전 기록이 있을 때만"""
    new = []
    for mk in en.W.m:
        L = rd(f"guru/log-{mk}.json", []); z = en.W.m[mk]
        if len(L) < 2 or L[-1]["d"] != z["days"][-1] or L[-1]["ver"] != L[-2]["ver"] or en.now >= E.deadline(mk, z["days"][-1]): continue
        nm = dict(oneil="오닐", green="그린블랫", buffett="버핏", lynch="린치", druck="드러켄밀러"); have = rd(f"fund-{mk}.json", {}).get("have", 0); was = meta.get("fund", {}).get(mk); meta.setdefault("fund", {})[mk] = have
        if was is None or abs(have - was) > 20: continue      # 재무 자료가 새로 들어와 통과한 것은 '신규 진입'이 아니다
        for g, ids in L[-1]["hit"].items():
            for i in set(ids) - set(L[-2]["hit"].get(g, [])):
                k = E.hid("guru", g, i, z["days"][-1])
                if i not in z["col"] or k in H or any(h["rule"] == "guru-" + g and h["obj"] == i and h["st"] == "open" for h in H.values()): continue
                n = str(z["names"][z["col"][i]]); H[k] = en.ask(k, "auto", "guru-" + g, f"{nm[g]}식 기준 새 통과", "구루", mk, i, E.BM[mk], 20, "rel", ">", f"{nm[g]}식 기준을 새로 통과한 {B.josa(n, '이', '가')} 앞으로 20거래일 시장을 앞설까?", z["days"][-1], ver=L[-1]["ver"], trig="직전 거래일에는 통과하지 못했고 오늘 처음 통과", why="재무와 가격 조건이 함께 갖춰진 첫날입니다.", anti="기준은 공개된 철학을 숫자로 옮긴 것이라, 실제 투자자의 판단과 다릅니다.", see="통과한 조건이 유지되는지", inv="기준에서 다시 탈락하면 전제가 사라진 것으로 봄"); new.append(k)
    return new
def legacy(en, H, meta):
    """예전 자동 가설 가운데 실전으로 진행 중이던 것만 이어서 판정한다. 성과 집계에는 넣지 않는다"""
    if meta.get("legacy"): return
    for x in (rd("hypotheses.json") or {}).get("trials", []):
        if x["status"] != "open" or x.get("replay") or x["target"] not in en.W.S: continue
        mk = "KR" if en.W.S[x["target"]]["region"] == "KR" else "US"; t0 = max((d for d in en.W.m[mk]["days"] if d <= x["start"]), default=None)
        if not t0: continue
        k = E.hid("old", x["tid"], x["start"]); H[k] = en.ask(k, "old", "old", "예전 방식의 가설", "예전 기록", mk, x["target"], x["bench"], x["h"], "rel" if x["bench"] else "dir", ">" if x["sign"] > 0 else "<", x["title"], t0, why=x.get("why", ""), anti=x.get("against") or "", crit=x["crit"], trig="개편 전에 등록한 가설을 옮겨 온 것", see="", inv="", hold="예전 기록에는 전망값이 없어 채우지 않았습니다. 결과만 이어서 확인합니다.", src=[[a, b, ""] for a, b in x.get("src") or []])
    meta["legacy"] = 1
def users(en, H, hy):
    """내가 저장한 질문. 내 문장과 예상은 그대로 두고 프로그램 의견과 결과를 따로 붙인다"""
    for u in hy or []:
        k = "u" + str(u["id"]); r = u.get("rule") or {}; ob = r.get("a") or u.get("obj"); mk = u.get("mk") or "KR"; t = {"rel": "rel", "dir": "dir", "line": "line"}.get(r.get("t"), "man")
        if k in H:
            if H[k].get("mine") != u.get("view") and H[k]["st"] == "open" and len(H[k]["log"]) == 0: H[k]["mine"] = u.get("view")
            continue
        if mk not in en.W.m: continue
        z = en.W.m[mk]; t0 = u.get("pxd") or u["d"]; t0 = max((d for d in z["days"] if d <= t0), default=None); at = u.get("at")
        if t != "man" and t0 and at and at >= E.deadline(mk, t0).timestamp():      # 장이 열린 뒤에 쓴 질문은 이미 본 움직임을 성과로 세지 않도록 그다음 종가부터 잰다
            t0 = next((d for d in z["days"] if d > t0 and at < E.deadline(mk, d).timestamp()), None)
            if not t0: continue
        if t != "man" and (not t0 or not ob or not np.isfinite(en.W.px(ob, mk)[z["ix"][t0]])): t = "man"
        if t == "line" and not r.get("line"): t = "man"
        n = 1 if t == "line" else int(r.get("n") or 0)
        if t == "man": n = 0
        H[k] = en.ask(k, "fork" if str(u.get("src") or "").startswith("th:") else "user", "mine", "내가 작성", "내 가설", mk, ob if t != "man" else (ob or ""), r.get("b") if t == "rel" else None, n, t, ">=" if t == "line" else "<" if t == "dir" and (r.get("sign") or 1) < 0 or r.get("op") == "<" else ">", u["q"], t0 or u["d"], line=r.get("line"), due=u.get("due") if t == "man" else None, made=u.get("at") or int(en.now.timestamp()), user=u["id"], src=u.get("src"), mine=u.get("view"), why=u.get("mine") or "", anti=u.get("anti") or "", trig=u.get("fact") or "", see="", inv="", **(dict(crit="숫자로 정한 기준이 없어 직접 판정. 판정하려면 대상, 비교 대상, 기간이 필요합니다") if t == "man" else {}))
def trade(en, H, meta):
    """월 수출 통계가 새로 나온 날: 숫자가 이미 주가에 들어가 있었는지 묻는다. 발표를 처음 받은 날의 종가부터 잰다"""
    X = {s["id"]: s for s in (rd("extra.json") or {}).get("series", [])}; z = en.W.m.get("KR"); new = []; seen = meta.setdefault("mon", {})
    if not z or en.now >= E.deadline("KR", z["days"][-1]): return new
    for i, sec, nm in (("exp:850423:US", "AI 전력설비", "미국향 대형 변압기"), ("exp:8542:ALL", "반도체", "반도체")):
        s = X.get(i); g = cases.yoy3(s); first = i not in seen
        if not s or g is None or seen.get(i) == s["d"][-1]: continue
        seen[i] = s["d"][-1]; o = f"sec:KR:{sec}"
        if first or sec not in z["sx"] or g < 20: continue           # 처음 연결한 날의 값은 이미 지난 발표라 신호로 쓰지 않는다
        pre = E.r2(rules.ex(en.W, "KR", [o], 20)[-1, 0]); k = E.hid("trade", i, s["d"][-1]); H[k] = en.ask(k, "auto", "trade", "수출 증가의 주가 반영", "산업 통계", "KR", o, "^KS11", 20, "rel", ">", f"{nm} 수출이 크게 늘어난 뒤 {sec} 섹터가 앞으로 20거래일 시장을 앞설까?", z["days"][-1], obs=[["최근 3개월 수출액, 전년 대비", "%", g], ["발표 전 20일 시장 대비", "%p", pre]], trig="월 수출 통계가 새로 나왔고 최근 3개월 합계가 1년 전보다 20% 이상 늘어난 때", why="수출이 매출로 이어지면 이익 추정치가 올라갈 수 있습니다.", anti=f"발표 전 20거래일에 이미 시장보다 {pre:+.1f}%p 움직여 기대가 먼저 반영됐을 수 있습니다.", see="다음 달 통계와 기업의 분기 수주잔고", inv="다음 달 통계에서 증가율이 절반 아래로 떨어지면 전제가 약해진 것으로 봄", hold="월 통계 뒤의 주가를 잰 과거 기록을 이제 모으기 시작해 전망을 유보합니다."); new.append(k)
    return new
# ---------- 공통 전제 ----------
SECP = {"반도체": "미국 반도체 투자", "정보기술": "미국 반도체 투자", "AI 전력설비": "구리", "전자부품": "미국 반도체 투자", "자동차": "원달러 환율", "조선": "원달러 환율", "은행": "미국 금리", "보험": "미국 금리", "바이오": "미국 금리", "부동산": "미국 금리", "금융": "미국 금리", "에너지화학": "유가", "에너지": "유가", "운송": "유가", "철강·금속": "구리", "소재": "구리", "화장품": "중국 소비", "엔터": "중국 소비"}
PIND = {"미국 금리": ("UST10Y", 1), "미국 반도체 투자": ("^SOX", 0), "원달러 환율": ("KRW=X", 0), "달러": ("DX-Y.NYB", 0), "유가": ("CL=F", 0), "구리": ("HG=F", 0), "위험 회피": ("^VIX", 0), "엔달러 환율": ("JPY=X", 0)}
def premises(W, H):
    g = {}
    for h in H.values():
        if h["st"] != "open" or h["kind"] == "old": continue
        s = h["obj"].split(":", 2)[2] if str(h["obj"]).startswith("sec:") else None
        if s is None and h["mk"] in W.m and h["obj"] in W.m[h["mk"]]["col"]: k = W.m[h["mk"]]["sec"][W.m[h["mk"]]["col"][h["obj"]]]; s = W.m[h["mk"]]["secs"][k] if k >= 0 else None
        for p in set(h.get("prem") or []) | ({SECP[s]} if s in SECP else set()): g.setdefault(p, []).append(h["id"])
    o = []
    for p, ids in g.items():
        if len(ids) < 2: continue
        i, d = PIND.get(p, (None, 0)); x = W.S.get(i); m = None
        if x and len(x["v"]) > 272:
            v = np.array(x["v"], float); f = lambda n: (v[n:] - v[:-n]) * 100 if d else (v[n:] / v[:-n] - 1) * 100; a, b = f(5), f(20); m = dict(id=i, n=x["name"], d=x["d"][-1], u="bp" if d else "%", c5=E.r2(a[-1]), c20=E.r2(b[-1]), turn=bool(a[-1] * b[-1] < 0 and abs(a[-1]) > np.median(np.abs(a[-252:]))))
        o.append(dict(k=p, ids=ids, ind=m, est="업종·규칙별로 미리 정한 연결이며, 기업별 매출 비중을 확인한 값은 아닙니다"))
    return sorted(o, key=lambda x: -len(x["ids"]))
def week(W, H, now):
    """최근 7일 정리"""
    a = str(now.date() - D.timedelta(days=7)); L = [h for h in H.values() if h["kind"] != "old"]; return dict(a=a, new=len([h for h in L if h["t0"] > a]), done=[h["id"] for h in L if h["st"] == "done" and h["out"]["day"] > a], flip=[h["id"] for h in L if any(v["state"] in ("down", "void") and v["asof"] > a for v in h["vers"][1:])])
EVT = [(r"고용|실업", ["미국 금리", "달러"], "강하면 금리 인하 기대가 줄어 금리에 민감한 가설이 약해지고", "약하면 경기 걱정과 인하 기대가 엇갈립니다"), (r"소비자물가|PCE|생산자물가|CPI", ["미국 금리", "달러"], "높으면 실질금리 상승 쪽 설명이 힘을 얻고", "낮으면 할인율 부담이 줄어드는 쪽입니다"), (r"FOMC|연준", ["미국 금리", "달러", "원달러 환율"], "긴축 쪽이면 금리·달러에 기댄 가설을 다시 봐야 하고", "완화 쪽이면 성장주 부담이 줄어듭니다"), (r"한국은행|금통위", ["원달러 환율"], "인상 쪽이면 원화가 강해질 수 있고", "인하 쪽이면 원화 약세 설명이 힘을 얻습니다"), (r"수출입|수출", ["미국 반도체 투자", "원달러 환율"], "반도체 수출이 늘면 실제 수요가 받쳐 준다는 뜻이고", "줄면 주가만 앞서간 것일 수 있습니다"), (r"ISM|제조업|산업생산", ["구리", "유가"], "강하면 산업금속 수요 설명이 힘을 얻고", "약하면 공급 차질로 오른 가격일 수 있습니다")]
def keys(H, P, now):
    """이번 주 발표 가운데 진행 중인 가설을 가장 많이 가르는 것 최대 3개. 시장 예상치는 무료 공식 출처가 없어 비워 둔다"""
    pm = {p["k"]: p["ids"] for p in P}; o = []; a, b = str(now.date()), str(now.date() + D.timedelta(days=9))
    for h in H.values():
        for p in h.get("prem") or []:
            if h["st"] == "open" and h["id"] not in pm.setdefault(p, []): pm[p].append(h["id"])
    for e in (rd("calendar.json") or {}).get("events", []):
        if not a <= e["d"] <= b or e.get("level", 0) < 2: continue
        for rx, ps, hi, lo in EVT:
            if re.search(rx, e["title"]): ids = list(dict.fromkeys(i for p in ps for i in pm.get(p, []))); o.append(dict(d=e["d"], t=e.get("t", ""), title=e["title"], ids=ids, prem=[p for p in ps if p in pm], hi=hi, lo=lo)); break
    return sorted(o, key=lambda x: (-len(x["ids"]), x["d"]))[:3]
# ---------- 관계 탐색과 오늘의 발견 ----------
def explore(W, meta, now):
    """일주일에 한 번 전체 조합을 탐색한다. 통과한 관계는 그날 이후의 신호부터 가설로 추적한다"""
    wk = "%d-%02d" % now.isocalendar()[:2]
    if meta.get("lweek") == wk and (DIR / "links.json").exists(): return
    try: r = links.run(W)
    except (ValueError, IndexError, ZeroDivisionError) as e: return print("관계 탐색을 건너뜁니다", type(e).__name__)
    old = rd("thesis/links.json") or {}; k = lambda z: {(m["mk"], x["x"], x["k"], x["y"], x["h"]): x for m in z.get("mk", []) for x in m["list"] if x["ok"]}; a, b = k(old), k(r)
    for q, x in b.items(): x["new"] = q not in a
    r |= dict(at=int(now.timestamp()), week=wk, gone=[f"{x['xn']} → {x['yn']} ({x['h']}거래일)" for q, x in a.items() if q not in b], hist=(old.get("hist") or [])[-25:] + [[wk, sum(m["tried"] for m in r["mk"]), len(b)]]); put(DIR / "links.json", r); meta["lweek"] = wk; meta["links"] = links.adopt(r, meta.get("links"), W, str(now.date()))
    print("관계 탐색", sum(m["tried"] for m in r["mk"]), "조합, 통과", len(b))
def find(en, H, meta, P):
    """오늘의 발견 후보. 유형마다 새로 생긴 것만 담고, 없으면 비워 둔다. 관심목록은 화면이 알고 있으므로 고르는 일은 화면이 한다"""
    W = en.W; last = {m: W.m[m]["days"][-1] for m in W.m}; o = []; nx = lambda h: h["due"]; sec = lambda i, mk: i.split(":", 2)[2] if i.startswith("sec:") else (W.m[mk]["secs"][W.m[mk]["sec"][W.m[mk]["col"][i]]] if i in W.m[mk]["col"] and W.m[mk]["sec"][W.m[mk]["col"][i]] >= 0 else None)
    for h in H.values():
        if h["st"] != "open" or h["kind"] in ("user", "fork", "old") or h["mk"] not in last or h["metric"] == "fin": continue
        v = h["vers"][-1]; f = h["vers"][0]; nums = [[a, x, u, h["t0"]] for a, u, x in h["obs"][:2]]; q = 3 if f["ind"] >= 20 and f["view"] else 2 if f["ind"] >= 8 else 1; b = dict(id=h["id"], q=h["q"], anti=h["anti"], next=[nx(h), h["see"] or "만기 판정"], sec=sec(h["obj"], h["mk"]), obj=h["obj"], mk=h["mk"], grade=q, day=h["t0"], rule=h["rule"], why=h["trig"])
        if h["t0"] == last[h["mk"]] and h["rule"] != "day2-KR" and h["rule"] != "day2-US": o.append(b | dict(k="market" if h.get("disc") == "market" or h["grp"] == "시장" else "link", nums=nums, w=q + (2 if h.get("disc") else 0) + (1 if h["grp"] in ("해외 전이", "매크로", "새 관계", "사건") else 0)))
        if len(h["vers"]) > 1 and v["asof"] == last[h["mk"]] and v["state"] in ("down", "void", "mixed"): o.append(b | dict(k="against", nums=[["신호일 이후", v.get("y"), "%" if h["metric"] == "dir" else "%p", v["asof"]]] + ([["전망", v["val"], "%p", v["asof"]]] if v["val"] is not None else []), chg=v["chg"], day=v["asof"], w={"void": 4, "down": 3, "mixed": 1}[v["state"]] + (1 if f["view"] else 0)))
    for p in P:
        if p["ind"] and p["ind"]["turn"]: i = p["ind"]; o.append(dict(k="against", id=None, prem=p["k"], q=f"여러 가설이 함께 기대는 '{p['k']}' 전제가 흔들리는가?", nums=[[f"{i['n']} 5일", i["c5"], i["u"], i["d"]], [f"{i['n']} 20일", i["c20"], i["u"], i["d"]]], anti="며칠 되돌림일 뿐 큰 방향은 그대로일 수 있습니다.", next=[None, f"{i['n']}의 20일 변화가 반대로 바뀌는지"], sec=None, grade=1, day=i["d"], w=2 + len(p["ids"]) / 5, why=f"관련 가설 {len(p['ids'])}개를 함께 다시 볼 이유가 됩니다."))
    s = (rd("thesis/links.json") or {}).get("shift") or {}
    for x in (s.get("list") or [])[:6]: o.append(dict(k="link", id=None, shift=1, q=f"{B.josa(x['xn'], '과', '와')} {x['yn']} 섹터의 관계가 왜 평소와 달라졌을까?", nums=[["최근 60일 상관", x["now"], "", (rd("thesis/links.json") or {})["day"]["KR"]], ["평소(중앙값)", x["med"], "", "지난 기간"]], anti="며칠의 큰 변동이 상관을 흔든 것일 수 있고, 상관은 원인을 말해 주지 않습니다.", next=[None, "다음 주 다시 계산할 때도 범위 밖인지"], sec=x["yn"], obj=x["y"], mk="KR", grade=1, day=(rd("thesis/links.json") or {})["day"]["KR"], w=1 + (1 if x["path"] else 0), path=x["path"], why=f"지난 기간의 95% 범위({x['lo']:+.2f}~{x['hi']:+.2f})를 벗어났습니다."))
    return sorted(o, key=lambda x: -x["w"])[:40]
# ---------- 오늘의 자료 ----------
def choose(en, H, meta, mine, fb):
    """장전·마감 회차마다 자료를 고른다. 같은 회차에는 처음 고른 것을 지키고 빈자리만 채운다. 고른 자료는 관련 가설의 근거로 이어 둔다"""
    R = rd("research.json"); now = en.now
    if not R: return
    k = f"{now.date()}-{'pre' if now.hour < 12 else 'close'}"; P = meta.setdefault("picks", {}); done = {i for q, L in P.items() if q != k for i in L}; W = en.W
    def info(i):
        for z in W.m.values():
            if i in z["col"] and z["sec"][z["col"][i]] >= 0: return z["secs"][z["sec"][z["col"][i]]]
    V = {r["id"]: r.get("v20") * (1400 if m == "US" else 1) for m in ("KR", "US") for f in ("latest", "rest") for r in (rd(f"scan/{f}-{m}.json") or {}).get("rows", []) if r.get("v20")}
    L = PK.pick(R["issues"], rd("topics.json"), H, now, info, lambda i: W.name(i), mine, fb, done, 8, V.get); old = P.get(k, []); L = ([x for x in L if x["id"] in old] + [x for x in L if x["id"] not in old])[:5]; P[k] = list(dict.fromkeys(old + [x["id"] for x in L]))[:8]; [P.pop(q) for q in sorted(P)[:-8]]
    for x in L:
        for h in x["hs"]:
            e = H[h].setdefault("doc", [])
            if all(y["id"] != x["id"] for y in e): e.append(dict(id=x["id"], t=x["t"], u=x["u"], s=x["s"], at=x["at"], anti=x["anti"])); del e[:-8]
    old = rd("picks.json") or {}; hist = [q for q in old.get("hist", []) if q["k"] != k][-19:] + ([dict(k=k, L=[dict(id=x["id"], t=x["t"], u=x["u"], obj=x["obj"], n=x["n"], kind=x["kind"]) for x in L])] if L else []); put(OUT / "picks.json", dict(at=int(now.timestamp()), k=k, w=PK.W, list=L, hist=hist)); print("오늘의 자료", len(L), [x["t"][:24] for x in L])
# ---------- 복사·발송용 브리핑 ----------
def say(H, F, K, now):
    """메신저 1분, 노션 3분 글. 내 질문·메모·매매 기록과 증권사에서 받은 수급에서 나온 가설은 넣지 않는다"""
    R = rd("research.json")
    if not R: return
    b = R["brief"]; ses = b.get("ses") if b.get("ses") in ("pre", "close") else "pre" if now.hour < 9 else "close"; nm = dict(pre="장전", close="마감")[ses]; sg = lambda x, u: ("+" if x > 0 else "−" if x < 0 else "") + (f"{abs(x):.0f}" if u == "bp" else f"{abs(x):.2f}") + u; md = lambda d: f"{int(d[5:7])}/{int(d[8:10])}"
    ok = [h for h in H.values() if h["kind"] == "auto" and h["grp"] != "수급"]; own = {h["id"] for h in H.values()} - {h["id"] for h in ok}; day = {m: max((h["t0"] for h in ok if h["mk"] == m), default="") for m in ("KR", "US")}; last = max((h["vers"][-1]["asof"] for h in ok), default=""); ch = [h for h in ok if h["st"] == "open" and len(h["vers"]) > 1 and h["vers"][-1]["asof"] == last and h["vers"][-1]["state"] in ("down", "void", "up")]; en = [h for h in ok if h["st"] == "done" and h["out"]["day"] == last]
    f = next((x for k in ("market", "against", "link") for x in F if x["k"] == k and x.get("id") not in own), None); num = ", ".join(f"{x['n']} {sg(x['c'], x['u'])}" for x in b["num"][:5]); st = dict(up="근거 강화", down="근거 약화", void="무효화 조건 충족"); rs = dict(yes="확인", no="불일치", na="자료 부족", void="전제 미충족"); nx = K[0] if K else None; pv = b.get("prov") or {}; base = ", ".join(f"{t} {md(b[k.lower()])} 종가" + (f"(장중 잠정 {md(str(pv[k])[:10])} 값이 섞임)" if isinstance(pv.get(k), str) and pv[k][:4].isdigit() else "(지금은 장중이라 바뀔 수 있음)" if pv.get(k) else "") for k, t in (("KR", "한국"), ("US", "미국"))) + " 기준"
    t = [f"[{nm} {now.month}/{now.day} {now:%H:%M}] {b['main']['t']}", num, "반대 근거: " + b["main"]["anti"]]
    if f: t.append("오늘의 발견: " + f["q"])
    t += [f"가설 {st[h['vers'][-1]['state']]}: {h['q']}" for h in ch[:2]] + [f"가설 결과 {rs[h['res']]}: {h['q']}" for h in en[:2]]; t.append("다음 확인: " + (f"{md(nx['d'])} {nx['t']} {nx['title']}" if nx else b["main"]["when"])); t.append(base + ". 규칙에 따른 관찰이며 투자 권유가 아닙니다.")
    n = [f"# {nm} 브리핑 {now:%Y-%m-%d %H:%M}", f"> {base}", "", f"## {b['main']['t']}", *[f"- {x}" for x in b["main"]["ev"]], f"- 반대 근거: {b['main']['anti']}", f"- 확인할 질문: {b['main']['q']}", "", "## 주요 지표", *[f"- {x['n']} {x['v']:,} ({sg(x['c'], x['u'])}, {md(x['d'])})" for x in b["num"]]]
    if F: n += ["", "## 오늘의 발견", *[f"- {x['q']}\n  - 반대 근거: {x['anti']}" for x in [y for y in F if y.get("id") not in own][:3]]]
    if ch or en: n += ["", "## 가설의 변화", *[f"- {st[h['vers'][-1]['state']]}: {h['q']} {h['vers'][-1].get('chg', '')}" for h in ch[:5]], *[f"- 결과 {rs[h['res']]}: {h['q']}" for h in en[:5]]]
    n += ["", "## 다음 확인", *([f"- {md(k['d'])} {k['t']} {k['title']}: {k['hi']}, {k['lo']}" for k in K] or [f"- {b['main']['when']}"]), "", "규칙에 따른 관찰 기록이며 투자 권유가 아닙니다."]
    put(DIR / "brief.json", dict(at=int(now.timestamp()), ses=ses, day=str(now.date()), kr=b["kr"], us=b["us"], tg="\n".join(t), nt="\n".join(n)))
# ---------- 실행 ----------
def go(store, now=None, hy=None, flow=None, W=None, live=None, marks=None, cfg=None, mine=((), ()), fb=None):
    for k, (a, b) in dict(min_ind=(5, 50), min_side=(.5, .9), cover=(.5, 1), drop=(3, 40)).items():      # 설정에서 바꾼 값은 앞으로 등록할 가설에만 적용된다
        v = (cfg or {}).get(k); rules.CFG[k] = v if isinstance(v, (int, float)) and a <= v <= b else rules.BASE[k]
    t = time.time(); now = now or D.datetime.now(KST)
    if W is None:
        try: W, live = world.load(paths.CACHE, OUT, dict(flow=flow, fin=rd("dart_fin.json", {})))
        except (OSError, KeyError, ValueError) as e: print("전체 종목 시세를 먼저 받아야 가설을 계산할 수 있습니다. 시세 작업이 끝나면 이어서 합니다"); return False
    if not W.m: print("전체 종목 시세를 먼저 받아야 가설을 계산할 수 있습니다. 시세 작업이 끝나면 이어서 합니다"); return False
    H, meta = store.load(); L = explore(W, meta, now); en = E.Engine(W, now, live, meta.get("links")); last = {m: W.m[m]["days"][-1] for m in W.m}; seen = meta.get("seen", {}); before = {k: h["st"] for k, h in H.items()}; vn = {k: len(h["vers"]) for k, h in H.items()}
    legacy(en, H, meta); users(en, H, hy)
    for h in H.values():
        h.pop("pause", None)
        if ((marks or {}).get(h["id"]) or {}).get("pause"): h["pause"] = True
        en.step(h)
    new, again, miss = en.scan(H, seen)
    if "KR" in last: new += deals(en, H, last["KR"]) + news(en, H, meta, last["KR"])
    new += gurus(en, H, meta) + trade(en, H, meta)
    done = [k for k, h in H.items() if h["st"] == "done" and before.get(k) == "open"]; chg = [k for k, h in H.items() if h["st"] == "open" and k in vn and len(h["vers"]) > vn[k]]
    log = meta.setdefault("runs", []); nm = {x[0] + x[1] + x[2] for r in log for x in r.get("miss", [])}; miss = [x for x in miss if x[0] + x[1] + x[2] not in nm]; meta["seen"] = last; meta["at"] = int(now.timestamp())
    if new or done or chg or miss or seen != last: log.append(dict(at=int(now.timestamp()), d=last, new=new, chg=chg, done=done, miss=miss)); del log[:-60]
    choose(en, H, meta, mine, fb); export(store, en, H, meta); store.save(H, meta); print("가설 새로", len(new), "바뀜", len(chg), "판정", len(done), "놓친 신호", len(miss), "| 진행", sum(h["st"] == "open" for h in H.values()), "전체", len(H), f"{time.time() - t:.0f}초"); return en
def export(store, en, H, meta):
    W = en.W; ver = [[r.id, r.ver] for r in en.rules]; key = "|".join(f"{m}{W.m[m]['days'][-1]}" for m in W.m) + json.dumps(ver); rp = rd("thesis/replay.json") or {}
    if rp.get("key") != key:
        R, full = en.replay(None); rp = dict(key=key, at=int(en.now.timestamp()), rules=R, list=[row(h) for h in full.values()]); put(DIR / "replay.json", rp)
        for f in DIR.glob("r-*.json"):
            try:
                if f.stem[2:] not in full: f.unlink()
            except OSError: pass                                  # 윈도우에서 화면이 읽는 중이면 다음에 지운다
        for h in full.values(): put(DIR / f"r-{h['id']}.json", en.detail(h))
    for h in H.values():
        f = DIR / f"t-{h['id']}.json"
        if h["st"] == "open" or not f.exists() or h["out"]["day"] >= str(en.now.date() - D.timedelta(days=100)): put(f, en.detail(h))
    rs = {r["id"]: r["stat"] for r in rp["rules"]}; C = lambda r: dict(id=r.id, ver=r.ver, name=r.name, grp=r.grp, mk=r.mk, h=r.h, trig=r.trig, inv=r.inv, note=r.note, op=r.op, stat=rs.get(r.id))
    old = [[x["start"], x.get("end"), x["title"], x["status"], x.get("now"), bool(x.get("replay")), bool(x["bench"])] for x in (rd("hypotheses.json") or {}).get("trials", []) if x["status"] != "open"]
    rows = [row(h) for h in H.values()] + store.past(); put(DIR / "index.json", dict(at=int(en.now.timestamp()), day={m: W.m[m]["days"][-1] for m in W.m}, cfg=rules.CFG, rules=[C(r) for r in en.rules], list=sorted(rows, key=lambda x: (x["t0"], x["made"]), reverse=True), runs=meta.get("runs", [])[-20:], old=old, prem=(P := premises(W, H)), week=week(W, H, en.now), find=(F := find(en, H, meta, P)), key=(K := keys(H, P, en.now)), cases=cases.build(rd("extra.json", {}), W.S, rd("scan/latest-KR.json")), links=meta.get("links", []), base=en.bases())); say(H, F, K, en.now)
if __name__ == "__main__": go(JsonStore())
