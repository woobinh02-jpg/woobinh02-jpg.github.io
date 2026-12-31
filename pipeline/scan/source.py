"""종목군과 일별 시세 저장소.  .cache/px/<티커>.json 에 모아 두고 최근 구간만 덧붙인다(저장소에는 올리지 않는다)."""
import csv, io, json, pathlib, re, time, datetime as D, urllib.error, urllib.request as U, urllib.parse as P
from concurrent.futures import ThreadPoolExecutor
from . import ksic
import paths, progress
ROOT, OUT, CACHE, STATE = paths.ROOT, paths.OUT, paths.CACHE, paths.STATE; PX = CACHE / "px"
SECTOR_US = {"Information Technology": "정보기술", "Communication Services": "커뮤니케이션", "Consumer Discretionary": "경기소비재", "Consumer Staples": "필수소비재", "Financials": "금융", "Industrials": "산업재",
             "Health Care": "헬스케어", "Energy": "에너지", "Materials": "소재", "Utilities": "유틸리티", "Real Estate": "부동산"}
BENCH = {"KR": "^KS11", "US": "^GSPC"}
def http(u, ua="Mozilla/5.0", t=40):
    if ".sec.gov/" in u and "@" not in ua: raise urllib.error.HTTPError(u, 403, "연락용 이메일 없음", None, None)      # SEC 는 연락처 없는 자동 접속을 받지 않는다. 묻지도 않는다
    return U.urlopen(U.Request(u, headers={"User-Agent": ua}), timeout=t).read()
def universe(mk):
    """[{id, name, sector, exch}] 와 종목군 설명"""
    if mk == "KR":
        out = []
        for line in (ROOT / "pipeline/scan/universe_kr.txt").read_text(encoding="utf-8").splitlines():
            m = re.match(r"\[(.+?)\] (.+)", line)
            if m: out += [dict(id=x.split(" ", 1)[0], name=x.split(" ", 1)[1], sector=m[1], exch="KOSPI" if x.split(" ", 1)[0].endswith("KS") else "KOSDAQ") for x in m[2].split(", ")]
        f = STATE / "listed.json"; have = {r["id"][:6] for r in out}
        if f.exists():                                         # 나머지 상장사 전부. 섹터는 DART 업종코드로 나눈다
            for c, v in json.loads(f.read_text(encoding="utf-8")).items():
                if v["m"] in "YK" and c not in have: out.append(dict(id=c + (".KS" if v["m"] == "Y" else ".KQ"), name=v["n"], sector=ksic.sector(v["i"], v["n"]), exch="KOSPI" if v["m"] == "Y" else "KOSDAQ"))
        return out, "국내 상장사 전체(DART 기준, 코스피·코스닥 보통주)"
    f = CACHE / "sp500.csv"
    try:
        t = http("https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv").decode(); assert t.count("\n") > 400; f.parent.mkdir(exist_ok=True); f.write_text(t, encoding="utf-8")
    except Exception as e: print("S&P 500 목록은 저장본 사용", type(e).__name__); t = f.read_text(encoding="utf-8")
    ko = {m[0]: m[1] for c in json.loads((ROOT / "web/data/config.json").read_text(encoding="utf-8"))["sectors"].values() for m in c["members"]}
    return [dict(id=r["Symbol"].replace(".", "-"), name=ko.get(r["Symbol"].replace(".", "-"), r["Security"]), sector=SECTOR_US[r["GICS Sector"]], exch=r["Exchange"], cik=int(r["CIK"])) for r in csv.DictReader(io.StringIO(t))], "S&P 500 현재 편입 종목"
def bars(t, rng):
    r = json.loads(http(f"https://query1.finance.yahoo.com/v8/finance/chart/{P.quote(t)}?range={rng}&interval=1d"))["chart"]["result"][0]
    m, q = r["meta"], r["indicators"]["quote"][0]; off = m["gmtoffset"]; day = lambda x: str(paths.utc(x + off).date()); p = m["currentTradingPeriod"]["regular"]
    live = day(m["regularMarketTime"]) if p["start"] <= time.time() < p["end"] + 1200 else None        # 장중이거나 마감 20분 안이면 확정치로 보지 않는다
    out = {}
    for i, ts in enumerate(r["timestamp"]):
        d = day(ts); o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
        if d == live or not all((o, h, l, c)) or v is None: continue
        if v == 0 and d == day(m["regularMarketTime"]): continue                                       # 당일 거래량이 아직 안 들어온 상태
        out[d] = [round(x, 4) for x in (o, h, l, c)] + [int(v)]
    return out, dict(name=m.get("longName") or m.get("shortName"), first=day(m["firstTradeDate"]) if m.get("firstTradeDate") else None, type=m.get("instrumentType"))
def missing(t):
    f = PX / (re.sub(r"[^A-Za-z0-9.-]", "_", t) + ".miss"); return f.exists() and time.time() - f.stat().st_mtime < 5 * 86400
def update(ids, full="2y", workers=8):
    """증분 갱신. 겹치는 구간의 종가가 달라졌으면(액면분할 등) 전체를 다시 받는다."""
    PX.mkdir(parents=True, exist_ok=True); bad = []; go = [i for i in ids if not missing(i)]; pg = progress.Progress("시세", len(ids)); pg.add("skip", len(ids) - len(go))
    def one(t):
        f = PX / (re.sub(r"[^A-Za-z0-9.-]", "_", t) + ".json"); old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        for k in range(3):
            try:
                if old:
                    new, meta = bars(t, "1mo"); same = [d for d in new if d in old["b"]]
                    if same and all(abs(new[d][3] / old["b"][d][3] - 1) < .003 for d in same): b = {**old["b"], **new}
                    else: b, meta = bars(t, full)
                else: b, meta = bars(t, full)
                keep = sorted(b)[-520:]; f.write_text(json.dumps(dict(t=t, meta=meta, at=int(time.time()), b={d: b[d] for d in keep}), separators=(",", ":")), encoding="utf-8"); pg.add(); return
            except urllib.error.HTTPError as e:
                err = e
                if e.code == 404: f.with_suffix("").with_name(f.name[:-5] + ".miss").touch(); break      # 출처에 없는 종목. 5일 뒤 다시 확인
                time.sleep(4 * (k + 1))
            except Exception as e: err = e; time.sleep(2 * (k + 1))
        bad.append((t, str(err)[:80])); pg.add("fail")
    with ThreadPoolExecutor(workers) as ex: list(ex.map(one, go))
    return bad
def read(t):
    f = PX / (re.sub(r"[^A-Za-z0-9.-]", "_", t) + ".json"); return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def provisional(t, day, live):
    """일봉이 아직 없는 날(장중, 또는 마감 직후)의 잠정 봉. 30분봉으로 만들고, 거래량은 직전 거래일들의 '같은 시각까지 비중'으로 하루치를 추정한다."""
    r = json.loads(http(f"https://query1.finance.yahoo.com/v8/finance/chart/{P.quote(t)}?range=5d&interval=30m"))["chart"]["result"][0]
    m, q, off = r["meta"], r["indicators"]["quote"][0], r["meta"]["gmtoffset"]; by = {}
    for i, ts in enumerate(r.get("timestamp") or []):
        z = paths.utc(ts + off)
        if q["close"][i]: by.setdefault(str(z.date()), []).append((z.strftime("%H:%M"), q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i] or 0))
    if day not in by: return None
    x = by[day]; cut = x[-1][0]; old = read(t)["b"]; vol = sum(b[5] for b in x); k = []
    for d, bs in by.items():
        part = sum(b[5] for b in bs if b[0] <= cut) if live else sum(b[5] for b in bs)
        if d != day and d in old and part > 0 and old[d][4] > 0: k.append(old[d][4] / part)
    if not k or not vol: return None
    return [round(v, 4) for v in (x[0][1], max(b[2] for b in x), min(b[3] for b in x), m["regularMarketPrice"])] + [int(vol * sum(k) / len(k))]


def market_clock(mk):
    """벤치마크 기준 (마지막 거래일, 장중 여부, 시세 시각)"""
    m = json.loads(http(f"https://query1.finance.yahoo.com/v8/finance/chart/{P.quote(BENCH[mk])}?range=1d&interval=1d"))["chart"]["result"][0]["meta"]
    p = m["currentTradingPeriod"]["regular"]
    return str(paths.utc(m["regularMarketTime"] + m["gmtoffset"]).date()), p["start"] <= time.time() < p["end"] + 1200, m["regularMarketTime"]
