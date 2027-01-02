"""시세(Yahoo Finance)와 미국 금리(미 재무부, 한국은행)를 받아 web/data/series.json 에 저장.
일부 수집이 실패하면 직전 값을 유지하고 stale 로 표시한다."""
import paths
import json, csv, io, os, time, datetime as D, urllib.request as U, urllib.parse as P, pathlib
from universe import YAHOO, TREASURY
OUT = paths.OUT / "series.json"
def get(u):
    for i in range(3):
        try: return U.urlopen(U.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read().decode()
        except Exception as e: err = e; time.sleep(3 * (i + 1))
    raise err
def bars(ts, cl, off):
    """일봉의 날짜. off 는 '지금' 시차라 서머타임 때의 자정 봉이 전날 23시로 밀린다. 2시간을 더해 제 날짜로 돌린다"""
    return {str(paths.utc(a + off + 7200).date()): c for a, c in zip(ts, cl) if c}
def yahoo(t, rng="2y"):
    r = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{P.quote(t)}?range={rng}&interval=1d"))["chart"]["result"][0]
    m, off = r["meta"], r["meta"]["gmtoffset"]
    day = lambda x: str(paths.utc(x + off).date())
    d = bars(r["timestamp"], r["indicators"]["quote"][0]["close"], off)
    last = day(m["regularMarketTime"])
    if m.get("instrumentType") != "CRYPTOCURRENCY" and D.date.fromisoformat(last).weekday() == 6: last = str(D.date.fromisoformat(last) + D.timedelta(days=1))      # 일요일 밤에 열린 선물·환율은 월요일 거래분
    d[last] = m["regularMarketPrice"]
    p = m["currentTradingPeriod"]["regular"]; now = time.time()
    return d, last if p["start"] <= now < p["end"] else None, m["regularMarketTime"], m.get("longName") or m.get("shortName") or t
def main():
    old = {s["id"]: s for s in json.loads(OUT.read_text(encoding="utf-8"))["series"]} if OUT.exists() else {}
    res, bad = [], []
    def add(i, fn, base):
        try: res.append({"id": i, **base, **fn()})
        except Exception as e:
            bad.append(i); print("실패", i, e)
            if i in old: res.append({**old[i], "stale": True})
    for t, n, g, r, u in YAHOO:
        def f():
            d, live, at, full = yahoo(t); k = sorted(d)
            return {"full": full, "at": at, "live": live, "d": k, "v": [round(d[x], 4) for x in k]}   # live: 장중(미확정) 날짜
        add(t, f, dict(name=n, grp=g, region=r, unit=u, src="Yahoo Finance")); time.sleep(.2)
    have = {l[0] for l in YAHOO}                     # 섹터 대표 종목(1년치). 관심종목과 겹치면 건너뛴다
    for sid, c in json.loads((OUT.parent / "config.json").read_text(encoding="utf-8"))["sectors"].items():
        for t, n in c["members"]:
            if t in have: continue
            have.add(t); kr = t.endswith((".KS", ".KQ"))
            def f():
                d, live, at, full = yahoo(t, "1y"); k = sorted(d)
                return {"full": full, "at": at, "live": live, "d": k, "v": [round(d[x], 4) for x in k]}
            add(t, f, dict(name=n, grp="member", region="KR" if kr else "US", unit="원" if kr else "$", src="Yahoo Finance")); time.sleep(.2)
    tab = {}
    def load(kind):
        code = "daily_treasury_yield_curve" if kind == "nominal" else "daily_treasury_real_yield_curve"; y = D.date.today().year; x = []
        for yy in (y - 1, y):
            try: txt = get(f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yy}/all?type={code}&field_tdr_date_value={yy}&page&_format=csv")
            except U.HTTPError as e:
                if yy == y and x and e.code == 404: break      # 새해 첫 고시 전에는 올해 파일이 없다. 작년 자료만 쓴다
                raise
            for r in csv.DictReader(io.StringIO(txt)):
                x.append((str(D.datetime.strptime(r["Date"], "%m/%d/%Y").date()), r))
        return sorted(x, key=lambda z: z[0])
    base = dict(grp="rate", region="US", unit="%", src="미 재무부")
    for i, kind, col, n in TREASURY:
        def f():
            if kind not in tab: tab[kind] = load(kind)
            x = [(d, float(r[col])) for d, r in tab[kind] if r.get(col)]
            return {"full": "Daily Treasury Par Yield Curve" + (" (Real)" if kind == "real" else ""), "live": None, "d": [a for a, _ in x], "v": [b for _, b in x]}
        add(i, f, dict(name=n, **base))
    def diff(a, b):   # 두 금리의 차이 (같은 날짜만)
        m = {s["id"]: dict(zip(s["d"], s["v"])) for s in res if s["id"] in (a, b)}; k = sorted(m[a].keys() & m[b].keys())
        return {"full": f"{a} - {b}", "live": None, "d": k, "v": [round(m[a][x] - m[b][x], 3) for x in k]}
    add("BEI10Y", lambda: diff("UST10Y", "TIPS10Y"), dict(name="미 기대인플레이션 10년", **base))
    add("CURVE", lambda: diff("UST10Y", "UST2Y"), dict(name="미 장단기 금리차 10년−2년", **base))
    if os.getenv("ECOS_API_KEY"):
        import ecos
        for i, (stat, cyc, item, n) in ecos.DAILY.items():
            def f():
                x = ecos.fetch(stat, cyc, item, 730); return {"full": f"ECOS {stat} {item}", "live": None, "d": [a for a, _ in x], "v": [b for _, b in x]}
            add(i, f, dict(name=n, grp="rate", region="KR", unit="%", src="한국은행 ECOS"))
    if len(bad) > len(YAHOO) // 2: raise SystemExit("절반 이상 수집 실패 — 기존 데이터를 유지합니다")
    OUT.write_text(json.dumps({"at": int(time.time()), "failed": bad, "series": res}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return res
if __name__ == "__main__":
    for s in main(): print(s["id"], s["name"], "|", s["full"], s["d"][0], len(s["d"]), list(zip(s["d"], s["v"]))[-2:], s["live"] or "")
