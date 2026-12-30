"""물가·고용·수출(FRED, ECOS), 투자자 수급(ECOS), 투기적 포지션(CFTC) → web/data/econ.json. 키가 없는 자료는 건너뛴다."""
import paths
import json, os, time, pathlib, datetime as D, urllib.request as U, urllib.parse as P
OUT = paths.OUT / "econ.json"
# 이름, 계산(yoy 전년비 %, mom 전월차, lvl 수준), 단위, 뜻
US = {"CPIAUCSL": ("소비자물가", "yoy", "%", "연준 목표와 비교하는 대표 물가"), "CPILFESL": ("근원 소비자물가", "yoy", "%", "식품·에너지를 뺀 물가 추세"), "PCEPILFE": ("근원 PCE 물가", "yoy", "%", "연준이 가장 중시하는 물가"),
      "PAYEMS": ("비농업 고용 증가", "mom", "천 명", "한 달 동안 늘어난 일자리"), "UNRATE": ("실업률", "lvl", "%", "오르면 경기 둔화 신호"), "ICSA": ("신규 실업수당 청구", "lvl", "건", "가장 빠른 주간 고용 지표"),
      "RSAFS": ("소매판매", "yoy", "%", "소비 경기"), "INDPRO": ("산업생산", "yoy", "%", "제조업 경기"),
      "M2SL": ("M2 통화량", "yoy", "%", "시중에 풀린 돈의 증가 속도"), "WALCL": ("연준 총자산", "bn", "십억 달러", "줄면 양적 긴축, 늘면 유동성 공급"), "WTREGEN": ("재무부 일반계정(TGA)", "bn", "십억 달러", "늘면 시중 유동성을 흡수하고 줄면 공급"),
      "RRPONTSYD": ("역레포 잔액", "lvl", "십억 달러", "단기자금시장에 남은 여유 자금"), "NFCI": ("금융여건지수(시카고 연은)", "lvl", "", "0보다 크면 평균보다 긴축적인 금융여건")}
WEEKLY = {"ICSA", "WALCL", "WTREGEN", "RRPONTSYD", "NFCI"}
KR = {"901Y009/0": ("소비자물가", "yoy", "%", "한은 물가목표 2%와 비교"), "901Y010/QB": ("근원물가(농산물·석유류 제외)", "yoy", "%", "기조적인 물가 흐름"), "901Y118/T002": ("수출", "yoy", "%", "한국 기업 이익의 선행 지표"), "403Y001/3091AA": ("반도체 수출금액지수", "yoy", "%", "메모리 가격과 물량이 함께 반영되는 지표"), "901Y118/T004": ("수입", "yoy", "%", "내수와 원자재 가격의 영향을 받음"), "901Y027/I61BC/I28B": ("실업률", "lvl", "%", "계절조정 전 수치")}
COT = {"13874A": "S&P 500 선물", "209742": "나스닥 100 선물", "043602": "미국채 10년 선물", "098662": "달러인덱스", "099741": "유로", "097741": "엔화", "067651": "WTI 유가", "023651": "천연가스", "085692": "구리", "088691": "금", "084691": "은"}
def calc(x, how):
    if how == "lvl": return x
    if how == "bn": return [(d, round(v / 1000, 1)) for d, v in x]        # 백만 달러 → 십억 달러
    if how == "mom": return [(b[0], round(b[1] - a[1], 2)) for a, b in zip(x, x[1:])]
    m = dict(x); return [(d, round((v / m[p] - 1) * 100, 2)) for d, v in x if (p := f"{int(d[:4])-1}{d[4:]}") in m]
def row(i, region, src, spec, x):
    n, how, u, why = spec; y = calc(x, how)
    if len(y) < 2: raise RuntimeError("자료 부족")
    y = y[-104:] if i in WEEKLY else y[-36:]
    return dict(id=i, region=region, name=n, unit=u, how=how, why=why, src=src, d=[a for a, _ in y], v=[b for _, b in y])
def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}; prev = {x["id"]: x for x in old.get("items", [])}; items, bad = [], []
    def add(i, fn):
        try: items.append(fn())
        except Exception as e:
            bad.append(i); print("실패", i, type(e).__name__)          # 오류 내용에 키가 섞일 수 있어 종류만 남긴다
            if i in prev: items.append(prev[i])
    if k := os.getenv("FRED_API_KEY"):
        beg = str(D.date.today() - D.timedelta(days=5 * 365))
        for i, spec in US.items():
            def f():
                j = json.loads(U.urlopen("https://api.stlouisfed.org/fred/series/observations?" + P.urlencode(dict(series_id=i, api_key=k, file_type="json", observation_start=beg)), timeout=40).read())
                x = [(o["date"] if i in WEEKLY else o["date"][:7], float(o["value"])) for o in j["observations"] if o["value"] != "."]
                return row(i, "US", "FRED", spec, x)
            add(i, f)
    if os.getenv("ECOS_API_KEY"):
        import ecos
        for c, spec in KR.items():
            if not spec: continue
            stat, item = c.split("/", 1); add(c, lambda: row(c, "KR", "한국은행 ECOS", spec, ecos.fetch(stat, "M", item, 5 * 365 if os.environ["ECOS_API_KEY"] != "sample" else 270)))
    flow = old.get("flow", {})
    if os.getenv("ECOS_API_KEY"):
        try:
            sm = os.environ["ECOS_API_KEY"] == "sample"; new = {}
            for k, item in (("kospi", "0030000"), ("kosdaq", "0113000")):          # 외국인 순매수, 억원
                x = ecos.fetch("802Y001", "D", item, 200); new[k] = dict(d=[a for a, _ in x], v=[round(b) for _, b in x])
            for k, item in (("ind", "S22CB"), ("org", "S22CA"), ("frg", "S22CC")):   # 월별 순매수, 백만원 → 억원
                x = ecos.fetch("901Y055", "M", item + "/VA", 120 if sm else 400); new[k] = dict(d=[a for a, _ in x], v=[round(b / 100) for _, b in x])
            flow = new
        except Exception as e: bad.append("수급"); print("실패 수급", type(e).__name__)
    try:
        q = P.urlencode({"$select": "cftc_contract_market_code as c,report_date_as_yyyy_mm_dd as d,noncomm_positions_long_all as l,noncomm_positions_short_all as s,open_interest_all as o",
            "$where": "cftc_contract_market_code in(%s) and report_date_as_yyyy_mm_dd>'%s'" % (",".join(f"'{c}'" for c in COT), D.date.today() - D.timedelta(days=3 * 365)), "$order": "report_date_as_yyyy_mm_dd", "$limit": "5000"})
        raw = json.loads(U.urlopen("https://publicreporting.cftc.gov/resource/6dca-aqww.json?" + q, timeout=60).read()); cot = []
        for c, n in COT.items():
            x = [(r["d"][:10], int(r["l"]) - int(r["s"]), int(r["o"])) for r in raw if r["c"] == c]
            if len(x) < 60: continue
            sh = [a / o * 100 for _, a, o in x]                    # 미결제약정 대비 순포지션 비중
            cot.append(dict(id=c, name=n, date=x[-1][0], net=x[-1][1], chg=x[-1][1] - x[-2][1], share=round(sh[-1], 1), pct=round(sum(z <= sh[-1] for z in sh) / len(sh) * 100), n=len(x), v=[round(z, 1) for z in sh[-60:]]))
    except Exception as e: bad.append("CFTC"); print("실패 CFTC", e); cot = old.get("cot", [])
    OUT.write_text(json.dumps(dict(at=int(time.time()), failed=bad, on=dict(us=bool(os.getenv("FRED_API_KEY")), kr=bool(os.getenv("ECOS_API_KEY"))), items=items, cot=cot, flow=flow), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("수급", {k: (v["d"][-1], v["v"][-3:]) for k, v in flow.items()}, len(items), [(x["name"], x["d"][-1], x["v"][-1]) for x in items], [(x["name"], x["net"], x["share"], x["pct"], x["n"]) for x in cot], bad)
if __name__ == "__main__": main()
