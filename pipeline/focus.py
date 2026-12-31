"""먼저 볼 매크로 지표. 점수는 확인할 순서이지 수익률 전망이 아니다. 항목 점수는 0~100 이고, 화면이 사용자 가중치로 다시 더한다.
a 변화의 이례성, m 시장 반응도, v 자산 가격 변동성(impact.py), u 발표 임박도, c 연관 자산의 동반 변화, i 새 정보. 관심 산업과의 관련성은 개인 기록이 필요해 화면에서만 계산한다"""
import re
import impact
from vol import closes
WEIGHT = dict(m=25, v=20, a=20, u=15, r=10, c=5, i=5)
# k 묶음, fam 같은 계열은 하나만 추천, ids [주 지표, 함께 보이는 지표…], sec 관련 산업, tag 뉴스 분류, ev 일정 제목, co 연관 자산과 흔한 방향, why·alt 해석과 반대 시나리오, next 다음에 볼 것
G = [
 dict(k="us10", fam="금리", t="미국 10년 금리의 구성", ids=["UST10Y", "TIPS10Y", "BEI10Y"], sec=["인터넷·게임", "바이오", "은행", "보험", "정보기술", "금융", "부동산"], tag=["금리·연준"], ev="FOMC|소비자물가|고용", co=["DX-Y.NYB", "GC=F", "^NDX"], why="실질금리가 오르면 먼 미래의 이익을 보고 사는 성장주의 할인율 부담이 커집니다.", alt="성장 기대 때문에 오른 금리라면 주식이 함께 오를 수 있습니다.", see="실질금리와 기대인플레이션 가운데 어느 쪽이 움직였는지", q="관찰 기간을 바꿔도 같은 설명이 성립하는가?"),
 dict(k="us2", fam="금리", t="미국 2년 금리와 장단기 금리차", ids=["UST2Y", "CURVE"], sec=["은행", "금융", "증권"], tag=["금리·연준"], ev="FOMC|고용|소비자물가", co=["DX-Y.NYB", "KRW=X"], why="2년 금리는 앞으로 1~2년의 기준금리 기대를 가장 빨리 반영합니다.", alt="국채 발행이나 연말 수급으로 잠시 움직였을 수 있습니다.", see="고용과 물가 발표 앞뒤의 변화", q="다음 고용·물가 발표 뒤에도 방향이 이어지는가?"),
 dict(k="krw", fam="환율", t="원/달러 환율", ids=["KRW=X", "DX-Y.NYB"], sec=["자동차", "조선", "반도체", "운송"], tag=["환율"], ev="FOMC|한국은행", co=["DX-Y.NYB", "^KS11", "CNY=X"], why="수출 기업의 원화 이익에는 도움이 되지만 외국인 수급에는 부담일 때가 많습니다.", alt="달러가 전 세계에서 강한 것인지, 원화만 약한 것인지에 따라 의미가 다릅니다.", see="달러인덱스가 함께 움직였는지", q="달러인덱스와 방향이 같은가, 원화만 움직였는가?"),
 dict(k="dxy", fam="환율", t="달러인덱스", ids=["DX-Y.NYB", "EURUSD=X", "JPY=X"], sec=["에너지화학", "철강·금속", "소재"], tag=["환율"], ev="FOMC", co=["EURUSD=X", "GC=F", "HG=F"], why="달러가 강하면 달러로 값을 매기는 원자재와 신흥국 자산에 부담입니다.", alt="유로나 엔의 개별 사정으로 움직였을 수 있습니다.", see="미국 실질금리와 유로·엔", q="실질금리 변화로 설명되는가?"),
 dict(k="oil", fam="에너지", t="국제 유가", ids=["CL=F", "BZ=F"], sec=["에너지화학", "운송", "에너지", "유틸리티·환경"], tag=["지정학·유가"], ev="소비자물가", co=["BZ=F", "BEI10Y", "NG=F"], why="정유에는 재고 이익, 항공·화학에는 원가 부담입니다. 기대인플레이션에도 영향을 줍니다.", alt="공급 차질로 오른 것이면 경기에는 오히려 부담입니다.", see="구리도 같은 방향인지, 산유국 공급 소식이 있는지", q="수요 때문인가, 공급 때문인가? 구리와 방향이 같은가?"),
 dict(k="cu", fam="금속", t="구리", ids=["HG=F", "SI=F"], sec=["철강·금속", "AI 전력설비", "전기장비", "소재"], tag=["구리·금속", "전력·원자력"], ev="", co=["CL=F", "CNY=X", "SI=F"], why="전력망·건설·제조업 수요를 함께 비추는 가격입니다.", alt="광산 사고나 관세 때문에 오르면 수요가 좋아졌다는 뜻이 아닙니다.", see="달러, 중국 지표, 전력기기 수주 공시", q="전력기기 수주 공시와 상승 종목 수도 함께 늘었는가?"),
 dict(k="gold", fam="금속", t="금", ids=["GC=F"], sec=["철강·금속"], tag=["구리·금속"], ev="FOMC", co=["TIPS10Y", "DX-Y.NYB", "^VIX"], why="실질금리가 내리거나 불안이 커질 때 오르는 일이 많습니다.", alt="중앙은행 매입처럼 금리와 무관한 수요도 큽니다.", see="실질금리와 달러", q="실질금리가 올랐는데도 금이 올랐는가?"),
 dict(k="vix", fam="위험", t="VIX(앞으로 약 30일의 예상 변동성)", ids=["^VIX"], sec=["증권", "금융"], tag=["증시"], ev="FOMC|고용|소비자물가", co=["^GSPC", "^NDX", "KRW=X"], why="S&P 500 옵션 가격에 담긴 예상 변동성입니다. 방향을 알려 주지는 않습니다.", alt="이미 지난 실현변동성과는 기간이 다릅니다.", see="S&P 500의 20일 실현변동성", q="실현변동성도 따라 커지는가?"),
 dict(k="sox", fam="반도체", t="필라델피아 반도체의 나스닥 100 대비 강도", ids=["^SOX/^NDX", "^SOX"], sec=["반도체", "전자부품", "정보기술"], tag=["반도체"], ev="", co=["^KS11", "091160.KS", "TIPS10Y"], why="AI 설비투자 기대가 반도체로 모이는지 보여 줍니다.", alt="소수 대형주가 지수를 끌었을 수 있습니다.", see="국내 반도체 바스켓과 반도체 수출", q="실질금리가 오르는 동안에도 반도체가 나스닥 100을 앞서는가?"),
 dict(k="exp", fam="한국 실물", t="한국 반도체 수출", ids=["403Y001/3091AA", "901Y118/T002"], sec=["반도체", "전자부품"], tag=["반도체"], ev="", co=["^SOX", "091160.KS", "KRW=X"], why="메모리 가격과 물량이 함께 반영되는 월간 지표입니다.", alt="작년 같은 달이 낮았다면 기저효과로 증가율이 커집니다.", see="증가율이 아니라 금액 수준과 전월 대비 변화", q="다음 달에도 증가율이 유지되는가, 기저효과인가?"),
 dict(k="cpi", fam="미국 물가", t="미국 물가", ids=["CPILFESL", "CPIAUCSL", "PCEPILFE"], sec=["은행", "유통·소비", "필수소비재", "경기소비재"], tag=["물가·경기", "금리·연준"], ev="소비자물가|생산자물가", co=["BEI10Y", "UST2Y", "CL=F"], why="기준금리 기대를 바꾸는 가장 큰 발표입니다.", alt="에너지나 주거비 한 항목이 끌었을 수 있습니다.", see="근원물가와 기대인플레이션", q="발표 앞뒤로 2년 금리가 어느 쪽으로 움직였는가?"),
 dict(k="job", fam="미국 고용", t="미국 고용", ids=["PAYEMS", "UNRATE", "ICSA"], sec=["유통·소비", "경기소비재", "금융"], tag=["물가·경기"], ev="고용보고서|구인", co=["UST2Y", "^GSPC", "DX-Y.NYB"], why="경기와 기준금리 기대를 함께 움직입니다.", alt="파업·날씨·과거치 수정으로 한 달 값이 튈 수 있습니다.", see="실업률과 주간 실업수당 청구", q="발표 앞뒤의 2년 금리 변화는 어느 쪽인가?"),
 dict(k="liq", fam="유동성", t="미국 달러 유동성", ids=["WTREGEN", "WALCL", "RRPONTSYD", "NFCI"], sec=["증권", "바이오", "인터넷·게임"], tag=["금리·연준"], ev="FOMC", co=["^NDX", "BTC-USD", "DX-Y.NYB"], why="재무부 계정(TGA)이 늘면 시중 자금이 흡수되고, 줄면 풀립니다.", alt="세금 납부나 분기 말처럼 계절적인 움직임일 수 있습니다.", see="연준 총자산과 금융여건지수", q="다음 주에도 같은 방향인가, 월말 효과였는가?"),
 dict(k="kcpi", fam="한국 물가", t="한국 물가와 기준금리", ids=["901Y010/QB", "901Y009/0", "KR3Y"], sec=["은행", "건설", "유통·소비"], tag=["금리·연준", "물가·경기"], ev="한국은행", co=["KR3Y", "KRW=X"], why="한국은행의 물가목표 2%와 비교합니다.", alt="환율과 유가가 뒤늦게 반영된 것일 수 있습니다.", see="원/달러와 국고채 3년", q="다음 금통위에서 물가 전망이 바뀌는가?")]
def kind(i, S, E):
    if "/" in i and i not in E and i.split("/")[0] in S:
        a, b = i.split("/"); x, y = dict(closes(S[a])), dict(closes(S[b])); return dict(d=sorted(d for d in x if d in y), name="SOX ÷ 나스닥 100", unit="", per="D") | dict(v=[x[d] / y[d] for d in sorted(d for d in x if d in y)])
    if i in S: c = closes(S[i]); return dict(d=[a for a, _ in c], v=[b for _, b in c], name=S[i]["name"], unit=S[i]["unit"], per="D")
    if i in E: e = E[i]; return dict(d=e["d"], v=e["v"], name=("한국 " if e["region"] == "KR" else "미국 ") + e["name"], unit=e["unit"], per="D" if i == "RRPONTSYD" else "W" if len(e["d"][0]) > 7 else "M")
def moves(x):
    """[기간, 변화, 단위, 백분위, 표본]. 금리는 bp, 증가율·실업률은 %p, 가격은 %, 고용은 인원. 발표가 없던 날을 0으로 쌓지 않는다"""
    v = x["v"]; rate = x["per"] == "D" and x["unit"] == "%"; diff = x["unit"] in ("%", "천 명", "건", "십억 달러") or x["per"] != "D"; u = "bp" if rate else "%p" if x["unit"] == "%" else x["unit"] if diff else "%"; f = lambda a, b: (b - a) * (100 if rate else 1) if diff else (b / a - 1) * 100; out = []
    for n, w in ((1, 252), (5, 252), (20, 252), (60, 252)) if x["per"] == "D" else ((1, 104), (4, 104)) if x["per"] == "W" else ((1, 60), (3, 60)):
        if len(v) <= n: continue
        if x["per"] == "M":                                      # 월이 비어 있으면(발표 누락) 정확히 n달 전 값이 있을 때만 비교한다
            mi = lambda d: int(d[:4]) * 12 + int(d[5:7]); at = {mi(d): b for d, b in zip(x["d"], v)}; ks = [k for k in sorted(at) if k - n in at]
            if not ks or ks[-1] != mi(x["d"][-1]): continue
            ch = [f(at[k - n], at[k]) for k in ks]
        else: ch = [f(v[i - n], v[i]) for i in range(n, len(v))]
        past = [abs(c) for c in ch[-w - 1:-1]]; out.append([n, round(ch[-1], 3), u, round(sum(p <= abs(ch[-1]) for p in past) / len(past) * 100) if len(past) >= 20 else None, len(past)])
    return out
def rates(S):
    """10년 금리 = 실질금리 + 기대인플레이션 지표. 기간마다 어느 쪽이 컸는지 말하되, 3bp 안쪽 차이는 비슷하다고 본다"""
    x = [dict(closes(S[i])) if i in S else {} for i in ("UST10Y", "TIPS10Y", "BEI10Y")]; d = sorted(set(x[0]) & set(x[1]) & set(x[2])); o = []
    for n in (5, 20, 60):
        if len(d) > n: a, b = d[-1 - n], d[-1]; o.append([n] + [round((z[b] - z[a]) * 100) for z in x])
    def say(n, t, r, b):
        g = abs(abs(r) - abs(b)); w = f"{n}거래일은 {t:+d}bp".replace("-", "−")
        if abs(t) <= 2 and max(abs(r), abs(b)) <= 3: return w + "로 거의 움직이지 않았습니다"
        if r * b < 0: return w + f"이고 실질금리({r:+d}bp)와 기대인플레이션 지표({b:+d}bp)가 반대로 움직였습니다".replace("-", "−")
        return w + (f"이고 두 요인의 차이가 {g}bp로 비슷합니다" if g < 3 else f"이고 {'실질금리' if abs(r) > abs(b) else '기대인플레이션 지표'} 쪽 변화가 더 컸습니다")
    t = ". ".join(say(*z) for z in o[:2]); dom = [None if abs(abs(r) - abs(b)) < 3 else "r" if abs(r) > abs(b) else "b" for _, _, r, b in o[:2]]
    return dict(d=d[-1] if d else None, rows=o, text=(t + "." if t else "") + (" 기간에 따라 큰 쪽이 달라 한 가지 이유로 설명하기 어렵습니다." if len(dom) == 2 and None not in dom and dom[0] != dom[1] else ""))
def build(S, E, events, issues, today, seen=None, pubs=None):
    import datetime as D
    E = {e["id"]: e for e in E.get("items", [])}; out = []; A = impact.assets(S); t0 = D.date.fromisoformat(today); near = lambda n: 100 if n <= 1 else 85 if n <= 2 else 65 if n <= 4 else 40 if n <= 7 else 20 if n <= 14 else 0; ab = {}
    def an(i):
        if i not in ab: x = kind(i, S, E); ab[i] = (x, moves(x)) if x and len(x["v"]) > 6 else (None, [])
        return ab[i]
    def score(m): p = [z[3] for z in (m[1:3] if len(m) > 2 else m[:1]) if z[3] is not None]; return round(sum(p) / len(p)) if p else None
    for g in G:
        rows = []
        for i in g["ids"]:
            x, m = an(i)
            if x: rows.append(dict(id=i, name=x["name"], v=round(x["v"][-1], 4), unit=x["unit"], per=x["per"], d=x["d"][-1], prev=round(x["v"][-2], 4), m=m, s=[round(z, 4) for z in x["v"][-60:]], age=(seen or {}).get(i) if x["per"] != "D" else None))
        if not rows or rows[0]["id"] != g["ids"][0]: continue      # 핵심 자료가 없으면 순위에서 뺀다
        a = max((s for r in rows if (s := score(r["m"])) is not None), default=None) if rows[0]["per"] != "D" else score(rows[0]["m"])
        if a is None: continue
        ev = [e for e in events if g["ev"] and re.search(g["ev"], e["title"]) and ("한국은행" in g["ev"] or "한국은행" not in e["title"]) and 0 <= (D.date.fromisoformat(e["d"]) - t0).days]; nx = ev[0] if ev else None; co = []
        for i in g["co"]:
            x, m = an(i)
            if x and len(m) > 1 and score(m) is not None: co.append([i, x["name"], m[1][1], m[1][2], score(m)])
        inf = [x for x in issues if set(x.get("g", [])) & set(g["tag"]) and x["age"] <= 24]; ns = len({s for x in inf for s in x["src"]}) + sum(x.get("off", 0) for x in inf)
        im = impact.measure(g["k"], g["ids"][0], ab[g["ids"][0]][0], (pubs or {}).get(g["k"]), A)
        s = dict(a=a, m=im and im["m"], v=im and im["v"], u=near((D.date.fromisoformat(nx["d"]) - t0).days) if nx else None, c=round(sum(z[4] for z in co) / len(co)) if co else None, i=min(100, ns * 15))
        out.append({k: g[k] for k in ("k", "fam", "t", "sec", "why", "alt", "see", "q")} | dict(rows=rows, im=im and dict(how=im["how"], rows=im["rows"]), co=co, next=nx and dict(d=nx["d"], t=nx["t"], title=nx["title"], src=nx["src"]), s=s, n=len(inf), iss=[x["id"] for x in inf[:3]]))
    up = [e for e in events if e["level"] >= 2 and 0 <= (D.date.fromisoformat(e["d"]) - t0).days <= 14][:6]
    mid = {k: sorted(z)[len(z) // 2] if (z := [g["s"][k] for g in out if g["s"][k] is not None]) else None for k in ("m", "v")}      # 발표일 기록이 없어 재지 못한 지표는 잰 지표들의 가운데 값으로 본다. 빼면 오히려 순위가 올라간다
    return dict(w=WEIGHT, items=out, mid=mid, av=impact.table(A), up=[e | dict(k=next((g["k"] for g in G if g["ev"] and re.search(g["ev"], e["title"])), None)) for e in up], rates=rates(S))
