"""두 가지 사례의 자료를 공급망 단계 순서로 늘어놓는다 → thesis/index.json 의 cases. 없는 자료는 비워 두고 무엇이 필요한지 적는다"""
def yoy3(s):
    """최근 3개월 합계의 전년 같은 3개월 대비(%). 달이 빠져 있으면 계산하지 않는다"""
    if not s or len(s["v"]) < 15: return None
    m = lambda d: int(d[:4]) * 12 + int(d[5:7]); k = [m(d) for d in s["d"][-15:]]
    if k != list(range(k[0], k[0] + 15)): return None
    a, b = sum(s["v"][-3:]), sum(s["v"][-15:-12]); return None if b <= 0 else round((a / b - 1) * 100, 1)
def qoq4(s): return None if not s or len(s["v"]) < 5 or s["v"][-5] <= 0 else round((s["v"][-1] / s["v"][-5] - 1) * 100, 1)
def chg(s, n): v = s and s["v"]; return None if not v or len(v) <= n else round((v[-1] / v[-1 - n] - 1) * 100, 1)
def build(X, S, Z, fin=None):
    """X: extra 자료, S: 시세·지표, Z: 순위 자료"""
    x = {s["id"]: s for s in X.get("series", [])}; sec = lambda n: next((q for q in (Z or {}).get("secs", []) if q["name"] == n), None); st = {q["id"]: q for q in X.get("src", [])}; r = lambda n, stage, v, u, d, need=None, note="": dict(n=n, stage=stage, v=v, u=u, d=d, need=need if v is None else None, note=note); why = lambda i: (st.get(i) or {}).get("msg") or "자료 없음"
    cap = [x[k] for k in x if k.startswith("capex:")]; q = [c for c in (qoq4(s) for s in cap) if c is not None]; b = sec("반도체"); w = sec("AI 전력설비"); e = lambda i: x.get(i); inv = next((s for k, s in x.items() if k.startswith("kosis:") and "반도체" in s["name"] and "재고" in s["name"]), None); ts = next((s for s in X.get("series", []) if s["src"] == "tsmc"), None)
    A = dict(k="semi", t="미국 설비투자는 늘었는데 국내 반도체는 왜 따라오지 못했나", q="발주가 늦은 것인가, 주가가 이미 앞서 올랐던 것인가?", rows=[r("미국 빅테크 설비투자(분기, 전년 대비 중앙값)", "최종 수요", sorted(q)[len(q) // 2] if q else None, "%", max((s["d"][-1] for s in cap), default=None), f"SEC: {why('capex')}"), r("TSMC 월매출(최근 3개월, 전년 대비)", "위탁생산", yoy3(ts), "%", ts and ts["d"][-1], "월매출을 CSV로 넣어야 함"), r("한국 반도체 수출액(최근 3개월, 전년 대비)", "출하", yoy3(e("exp:8542:ALL")), "%", e("exp:8542:ALL") and e("exp:8542:ALL")["d"][-1], f"관세청: {why('customs')}"), r("반도체 재고지수(전년 대비)", "재고", chg(inv, 12), "%", inv and inv["d"][-1], f"KOSIS: {why('kosis')}"), r("필라델피아 반도체지수(60거래일)", "해외 주가", chg(S.get("^SOX"), 60), "%", S.get("^SOX") and S["^SOX"]["d"][-1]), r("한국 반도체 섹터 시장 대비(60거래일)", "국내 주가", b and b["x"].get("60"), "%p", Z and Z["d"])],
             alt=[["발주가 늦다", "장비 수주 공시가 늘기 시작하고 재고가 줄면 힘을 얻는다"], ["이미 앞서 올랐다", "신호 전 60~120거래일의 상대수익률이 높았다면 힘을 얻는다"], ["수혜가 국내로 오지 않는다", "수출액이 늘지 않으면 힘을 얻는다"]], next="다음 달 수출입 통계와 분기 실적의 수주잔고", stop="각 단계는 시차가 달라 같은 달의 값끼리 맞대면 안 됨. 국내 장비주만 따로 묶은 바스켓은 아직 없어 반도체 섹터로 대신 봄")
    v, g = e("exp:850423:US"), e("wgt:850423:US"); a, c = yoy3(v), yoy3(g); kg = None if a is None or c is None else round(((1 + a / 100) / (1 + c / 100) - 1) * 100, 1)
    P = dict(k="power", t="미국향 변압기 수출액은 늘었는데 중량은 왜 덜 늘었나", q="제품이 고급화된 것인가, 원재료 가격을 넘긴 것인가?", rows=[r("미국향 대형 변압기 수출액(최근 3개월, 전년 대비)", "금액", a, "%", v and v["d"][-1], f"관세청: {why('customs')}"), r("같은 품목 수출중량", "물량", c, "%", g and g["d"][-1], f"관세청: {why('customs')}"), r("달러/kg", "단가 참고치", kg, "%", v and v["d"][-1], "수출액과 중량이 있어야 계산", "제품 구성에 좌우되며 판매 대수나 판매가격이 아님"), r("구리 가격(60거래일)", "원재료", chg(S.get("HG=F"), 60), "%", S.get("HG=F") and S["HG=F"]["d"][-1]), r("원달러 환율(60거래일)", "환율", chg(S.get("KRW=X"), 60), "%", S.get("KRW=X") and S["KRW=X"]["d"][-1]), r("미국 본토 전력수요(전년 같은 때 대비)", "배경", None, "%", None, f"EIA: {why('eia')}", "날씨의 영향이 커서 배경으로만 봄"), r("AI 전력설비 섹터 시장 대비(60거래일)", "주가", w and w["x"].get("60"), "%p", Z and Z["d"])],
             alt=[["수요 증가", "금액과 중량이 함께 늘고 수주잔고가 늘면 힘을 얻는다"], ["제품 고급화", "구리 가격이 그대로인데 달러/kg과 영업이익률이 오르면 힘을 얻는다"], ["비용 전가", "구리와 달러/kg이 함께 오르는데 영업이익률은 그대로면 힘을 얻는다"]], next="전력기기 기업의 다음 분기 수주잔고와 영업이익률", stop="주가가 올랐다고 실적 가설을 확인 처리하지 않음")
    if a is not None and c is not None: P["read"] = "금액이 중량보다 빠르게 늘어 단가 참고치가 올랐습니다. " + ("구리도 함께 올라 비용 전가로도 설명됩니다." if (chg(S.get("HG=F"), 60) or 0) > 5 else "구리는 크게 오르지 않아 제품 구성 변화 쪽 설명이 조금 더 맞습니다.") if a > 0 and kg > 5 else "금액과 중량의 증가 속도가 비슷해 단가 변화로 설명할 근거가 약합니다."
    return [A, P]
