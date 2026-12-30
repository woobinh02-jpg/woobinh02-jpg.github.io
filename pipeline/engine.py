"""가설 엔진.  수립 → 과거 데이터 사전 검증 → 실전 검증(전진 추적) → 확인/불일치,  근거가 약하면 보류.
원칙: ① 판정 기준·기한은 시작할 때 고정하고 바꾸지 않는다 ② 신호는 그 시점에 이미 확정된 값만 쓴다 ③ 장중 값은 판정에 쓰지 않는다."""
import paths
import json, pathlib, bisect, time, datetime as D
W = paths.OUT
MIN_N, PASS_HIT, EDGE, FAIL_HIT = 8, 0.55, 0.05, 0.45      # 사전 검증 문턱: 표본 8회, 적중 55%, 평소보다 5%p 높을 것 / 45% 미만이면 기각
LOOK = 252                                                  # 재현 시작 전에 필요한 거래일
S = {}
def load():
    S.clear()
    for s in json.loads((W / "series.json").read_text(encoding="utf-8"))["series"]:
        d, v = s["d"], s["v"]
        if s.get("live") and d and d[-1] == s["live"]: d, v = d[:-1], v[:-1]
        S[s["id"]] = {**s, "d": d, "v": v}
def upto(i, day, strict=False):
    """day 까지 확정된 마지막 위치. strict: 하루 전까지(한국장 마감 시점에 미국 당일 값은 아직 없음)"""
    return (bisect.bisect_left if strict else bisect.bisect_right)(S[i]["d"], day) - 1
def chg(i, day, n, strict=False, diff=False):
    k = upto(i, day, strict)
    if k - n < 0: return None
    a, b = S[i]["v"][k - n], S[i]["v"][k]
    return b - a if diff else (b / a - 1) * 100
def late(target, sig): return S[target]["region"] == "KR" and S[sig]["region"] != "KR"
def rel(a, b, d0, d1):
    r = lambda i: S[i]["v"][upto(i, d1)] / S[i]["v"][upto(i, d0)] - 1
    return (r(a) - (r(b) if b else 0)) * 100
SEC = {r: lambda r=r: [i for i, s in S.items() if s["grp"] == "sector" and s["region"] == r] for r in ("KR", "US")}
BM = {"KR": "^KS11", "US": "SPY"}
def rank(region, day, n):
    x = [(chg(i, day, n), i) for i in SEC[region]()]
    return [i for v, i in sorted((z for z in x if z[0] is not None), reverse=True)]
def josa(w, a="이", b="가"): return w + (a if "가" <= w[-1] <= "힣" and (ord(w[-1]) - 0xAC00) % 28 else b)
def name(t, tgt): return t["title"].replace("{x}가", josa(S[tgt]["name"])).replace("{x}", S[tgt]["name"])
def movers(pool, day):
    """하루 동안 시장 대비 가장 크게 오른 대상"""
    x = [(chg(i, day, 1) - (chg("^KS11", day, 1) or 0), i) for i in pool() if S[i]["d"][upto(i, day)] == S["^KS11"]["d"][upto("^KS11", day)] and chg(i, day, 1) is not None]
    return max(x) if x else (-99, pool()[0])      # 그날 시세가 없으면 신호 없음
KRST = lambda: [i for i, s in S.items() if s["grp"] == "stock" and s["region"] == "KR"]
def jump(pool, thr):
    def f(day):
        v = movers(pool, day)[0]; return v >= thr, v
    f.txt = f"하루에 코스피보다 {thr}%p 이상 더 오른 대상이 나올 때"; f.unit = "%p"
    return f
def sig(i, target, n, cmp, thr, diff=False, unit="%"):
    """신호 조건: 지표 i 의 n거래일 변화가 thr 이상/이하"""
    def f(day):
        v = chg(i, day, n, late(target, i), diff)
        return None if v is None else ((v >= thr) if cmp == ">=" else (v <= thr), v * (100 if unit == "bp" else 1))
    f.txt = f"{S[i]['name']} {n}거래일 변화 {thr*(100 if unit=='bp' else 1):+g}{unit} {'이상' if cmp=='>=' else '이하'}"; f.unit = unit; f.sig = i
    return f
def templates():
    T = []
    def t(id, title, why, target, bench, h, sign, cond, tags, pool=None): T.append(dict(pool=pool, id=id, title=title, why=why, target=target, bench=bench, h=h, sign=sign, cond=cond, tags=tags))
    for r, nm in (("KR", "한국"), ("US", "미국")):
        t(f"mom-{r}", nm + " 1위 섹터 {x}의 강세가 이어진다", "최근 20거래일 가장 강했던 섹터에는 실적 상향과 추종 매수가 이어지는 경향이 있다는 모멘텀 가설입니다.", lambda d, r=r: rank(r, d, 20)[0], BM[r], 10, 1, None, [])
        t(f"rev-{r}", nm + " 꼴찌 섹터 {x}가 반등한다", "20거래일 동안 가장 크게 밀린 섹터는 과매도 이후 되돌림이 나온다는 평균회귀 가설입니다.", lambda d, r=r: rank(r, d, 20)[-1], BM[r], 10, 1, None, [])
    t("jump-sec", "급등한 {x} 섹터의 재료가 일주일 더 간다", "하루 급등은 새 재료가 나왔다는 신호이고, 재료가 다 반영되는 데 며칠이 걸린다는 가설입니다.", lambda d: movers(SEC["KR"], d)[1], "^KS11", 5, 1, jump(SEC["KR"], 3), [], SEC["KR"])
    t("jump-stk", "급등한 대표 종목 {x}가 일주일 더 강하다", "사업 설명을 정리한 대표 종목이 시장을 크게 앞지른 날의 재료가 이어지는지 확인합니다.", lambda d: movers(KRST, d)[1], "^KS11", 5, 1, jump(KRST, 7), [], KRST)
    c = sig
    t("rate-reit", "금리가 오르면 미국 부동산주가 시장보다 약하다", "장기금리 상승은 리츠의 조달비용과 할인율을 함께 높입니다.", "XLRE", "SPY", 10, -1, c("UST10Y", "XLRE", 20, ">=", .15, True, "bp"), ["금리·연준"])
    t("rate-tech", "실질금리가 오르면 미국 기술주가 시장보다 약하다", "먼 미래 이익의 비중이 큰 업종일수록 실질 할인율 상승에 민감합니다.", "XLK", "SPY", 10, -1, c("TIPS10Y", "XLK", 20, ">=", .10, True, "bp"), ["금리·연준"])
    t("rate-krbank", "미국 금리가 오르면 한국 은행주가 시장보다 강하다", "글로벌 금리 상승이 국내 시장금리로 옮겨 오면 은행의 순이자마진 기대가 올라갑니다.", "091170.KS", "^KS11", 10, 1, c("UST10Y", "091170.KS", 20, ">=", .15, True, "bp"), ["금리·연준", "금융"])
    t("rate-krbio", "미국 금리가 오르면 한국 바이오가 시장보다 약하다", "이익이 먼 미래에 있는 바이오는 할인율 상승에 취약합니다.", "244580.KS", "^KS11", 10, -1, c("UST10Y", "244580.KS", 20, ">=", .15, True, "bp"), ["금리·연준", "바이오"])
    t("sox-krsemi", "미국 반도체가 급등하면 한국 반도체가 뒤따른다", "필라델피아 반도체지수의 강세가 메모리·장비주로 확산된다는 가설입니다.", "091160.KS", "^KS11", 5, 1, c("^SOX", "091160.KS", 5, ">=", 4), ["반도체"])
    t("sox-krsemi-dn", "미국 반도체가 급락하면 한국 반도체도 시장보다 약하다", "같은 전방 수요를 공유하는 만큼 하락도 전이된다는 가설입니다.", "091160.KS", "^KS11", 5, -1, c("^SOX", "091160.KS", 5, "<=", -4), ["반도체"])
    t("krw-kospi", "원화가 강해지면 코스피가 오른다", "환차익 기대가 외국인 매수를 끌어들인다는 가설입니다.", "^KS11", None, 10, 1, c("KRW=X", "^KS11", 20, "<=", -1), ["환율", "증시"])
    t("krw-auto", "원화가 약해지면 한국 자동차가 시장보다 강하다", "수출 비중이 높아 원화 약세가 이익 추정치를 끌어올립니다.", "091180.KS", "^KS11", 10, 1, c("KRW=X", "091180.KS", 20, ">=", 1), ["환율", "자동차"])
    t("dxy-gold", "달러가 강해지면 금이 내린다", "달러로 표시되는 금은 달러 강세에서 가격 부담이 커집니다.", "GC=F", None, 10, -1, c("DX-Y.NYB", "GC=F", 20, ">=", 1), ["환율", "구리·금속"])
    t("oil-xle", "유가가 오르면 미국 에너지주가 시장보다 강하다", "유가 상승이 생산기업의 현금흐름으로 이어집니다.", "XLE", "SPY", 10, 1, c("CL=F", "XLE", 20, ">=", 5), ["지정학·유가"])
    t("oil-xle-dn", "유가가 내리면 미국 에너지주가 시장보다 약하다", "유가 하락은 이익 추정치 하향으로 이어집니다.", "XLE", "SPY", 10, -1, c("CL=F", "XLE", 20, "<=", -5), ["지정학·유가"])
    t("cu-fcx", "구리가 오르면 프리포트 맥모란이 시장보다 강하다", "구리 가격에 대한 이익 민감도가 커서 주가가 뒤늦게라도 따라간다는 가설입니다.", "FCX", "SPY", 10, 1, c("HG=F", "FCX", 20, ">=", 4), ["구리·금속"])
    t("cu-steel", "구리가 오르면 한국 철강이 시장보다 강하다", "구리는 경기 선행 지표여서 산업금속 전반의 수요 기대로 번집니다.", "117680.KS", "^KS11", 10, 1, c("HG=F", "117680.KS", 20, ">=", 4), ["구리·금속"])
    t("vix-spx", "공포가 급등하면 S&P 500이 반등한다", "변동성 급등은 단기 투매의 정점과 겹치는 일이 많습니다.", "^GSPC", None, 10, 1, c("^VIX", "^GSPC", 5, ">=", 25), ["증시"])
    t("ks-dip", "코스피가 급락하면 2주 안에 되돌린다", "단기 급락 뒤에는 반대매매와 투매가 정리되며 기술적 반등이 나온다는 가설입니다.", "^KS11", None, 10, 1, c("^KS11", "^KS11", 5, "<=", -4), ["증시"])
    t("jpy-nk", "엔화가 약해지면 닛케이가 오른다", "수출 대형주의 이익이 엔화 약세에서 늘어납니다.", "^N225", None, 10, 1, c("JPY=X", "^N225", 20, ">=", 1.5), ["환율"])
    t("nvda-hynix", "엔비디아가 강하면 SK하이닉스가 코스피보다 강하다", "HBM 수요 기대를 공유합니다.", "000660.KS", "^KS11", 5, 1, c("NVDA", "000660.KS", 5, ">=", 5), ["반도체"])
    return T
def outcome(t, tgt, d0, d1): return t["sign"] * rel(tgt, t["bench"], d0, d1)
def backtest(t, day):
    """day 이전에 결과까지 확정된 과거 사례만 사용. 겹치지 않게 h거래일씩 띄운다."""
    cal = S[t["target"] if isinstance(t["target"], str) else t["bench"]]["d"]; end = bisect.bisect_right(cal, day) - 1 - t["h"]
    out, base, nxt = [], [], 0
    for k in range(21, end + 1):
        d0, d1 = cal[k], cal[k + t["h"]]; tgt = t["target"] if isinstance(t["target"], str) else t["target"](d0)
        if (k - 21) % 3 == 0:
            pool = [tgt] if isinstance(t["target"], str) else (t["pool"] or SEC["KR" if t["bench"] == "^KS11" else "US"])()
            base += [outcome(t, p, d0, d1) > 0 for p in pool]
        if k < nxt: continue
        on = t["cond"](d0) if t["cond"] else (True, None)
        if on and on[0]: out.append((d0, outcome(t, tgt, d0, d1))); nxt = k + t["h"]
    n = len(out); hit = sum(v > 0 for _, v in out) / n if n else 0
    return {"n": n, "hit": round(hit, 3), "base": round(sum(base) / len(base), 3) if base else 0, "avg": round(sum(v for _, v in out) / n, 2) if n else 0, "ex": [[a, round(b, 1)] for a, b in out[-12:]]}
def gate(b):
    if b["n"] < MIN_N: return "hold", f"과거 사례가 {b['n']}회뿐이라 판단할 수 없습니다 (최소 {MIN_N}회)"
    if b["hit"] < FAIL_HIT: return "reject", f"과거 {b['n']}회 중 {b['hit']*100:.0f}%만 맞아 가설과 어긋납니다"
    if b["hit"] >= PASS_HIT and b["hit"] - b["base"] >= EDGE and b["avg"] > 0: return "pass", f"과거 {b['n']}회 중 {b['hit']*100:.0f}% 적중, 평소 확률 {b['base']*100:.0f}%보다 높습니다"
    if b["hit"] >= PASS_HIT and b["avg"] <= 0: return "hold", f"적중률은 {b['hit']*100:.0f}%지만 틀렸을 때 손실이 더 커서 평균 성과가 {b['avg']:+.2f}%p입니다"
    return "hold", f"적중률 {b['hit']*100:.0f}%가 평소 확률 {b['base']*100:.0f}%보다 충분히 높지 않습니다"
def crit(t, tgt): return f"{t['h']}거래일 뒤 {S[tgt]['name']}{'의 수익률이 ' + S[t['bench']]['name'] + '보다' if t['bench'] else ' 가격이 시작일보다'} {'높으면' if t['sign']>0 else '낮으면'} 확인"
def settle(x, day):
    """진행 중 가설의 현재 값과 판정"""
    cal = S[x["target"]]["d"]; a, b = bisect.bisect_left(cal, x["start"]), bisect.bisect_right(cal, day) - 1
    k = min(b - a, x["h"]); x["path"] = [round(x["sign"] * rel(x["target"], x["bench"], x["start"], cal[a + j]), 2) for j in range(k + 1)]
    x["done"] = k; x["now"] = x["path"][-1]
    if k >= x["h"]: x["end"] = cal[a + x["h"]]; x["status"] = "confirmed" if x["now"] > 0 else "failed"
def step(state, day, replay, T):
    for x in state["trials"]:
        if x["status"] == "open": settle(x, day)
    state["board"] = []
    for t in T:
        tgt = t["target"] if isinstance(t["target"], str) else t["target"](day)
        d = S[tgt]["d"][upto(tgt, day)]; b = backtest(t, day); g, msg = gate(b); on = t["cond"](day) if t["cond"] else (True, None)
        live = next((x for x in state["trials"] if x["tid"] == t["id"] and x["status"] == "open"), None)
        fired = bool(on and on[0])
        if g == "pass" and fired and not live and not any(x["tid"] == t["id"] and x["start"] == d for x in state["trials"]):
            live = dict(tid=t["id"], title=name(t, tgt), target=tgt, bench=t["bench"], h=t["h"], sign=t["sign"], start=d, crit=crit(t, tgt), bt={k: b[k] for k in ("n", "hit", "base", "avg")}, tags=t["tags"], status="open", replay=replay, by="rule")
            state["trials"].append(live); settle(live, day)
        st = "open" if live else "reject" if g == "reject" else "hold"
        why = msg if g != "pass" else "" if live else "사전 검증은 통과했지만 지금은 조건이 충족되지 않았습니다"
        state["board"].append(dict(id=t["id"], title=(live or {}).get("title") or name(t, tgt), why=t["why"], status=st, reason=why, gate=g, target=(live or {}).get("target", tgt), bench=t["bench"], h=t["h"], sign=t["sign"], crit=crit(t, (live or {}).get("target", tgt)), bt=b, tags=t["tags"],
            cond=getattr(t["cond"], "txt", "매 시점 적용"), cond_on=fired, cond_now=None if not on or on[1] is None else round(on[1], 2), cond_unit=getattr(t["cond"], "unit", "")))
    state["asof"] = day
def analyst(state, day):
    """뉴스로 세운 가설(pipeline/analyst.json). 과거 통계 대신 근거 기사를 붙이고, 판정은 같은 규칙으로 한다."""
    f = pathlib.Path(__file__).parent / "analyst.json"
    for a in json.loads(f.read_text(encoding="utf-8")) if f.exists() else []:
        if any(x["tid"] == a["id"] for x in state["trials"]): continue
        if a["target"] not in S or S[a["target"]]["d"][-1] < a["start"]: continue
        x = dict(tid=a["id"], title=a["title"], why=a["why"], target=a["target"], bench=a.get("bench"), h=a["h"], sign=a["sign"], start=a["start"], crit=crit(a, a["target"]), tags=a["tags"], src=a["src"], against=a.get("against"), status="open", replay=False, by="news")
        settle(x, day); state["trials"].append(x)
def main():
    load(); T = templates(); f = W / "hypotheses.json"; cal = S["^KS11"]["d"]
    state = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    if not state:                                            # 최초 1회: 최근 구간을 당시 데이터만으로 재현
        state = {"trials": [], "since": None}; days = cal[LOOK:]
        for d in days[:-1]: step(state, d, True, T)
        state["replay_from"] = days[0]; state["since"] = cal[-1]
    last = max(S["^KS11"]["d"][-1], S["^GSPC"]["d"][-1])
    step(state, last, False, T); analyst(state, last); state["at"] = int(time.time())
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    if {k: v for k, v in old.items() if k != "at"} == json.loads(json.dumps({k: v for k, v in state.items() if k != "at"})): return old    # 새로 확정된 값이 없으면 파일을 건드리지 않는다
    f.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return state
if __name__ == "__main__":
    s = main()
    for b in s["board"]: print(b["status"], b["gate"], b["title"], {k: b["bt"][k] for k in ("n", "hit", "base", "avg")}, b["cond_now"], b["reason"])
    d = [x for x in s["trials"] if x["status"] in ("confirmed", "failed")]
    print("재현 결과", len(d), sum(x["status"] == "confirmed" for x in d), "진행", sum(x["status"] == "open" for x in s["trials"]), s["replay_from"], s["asof"])
