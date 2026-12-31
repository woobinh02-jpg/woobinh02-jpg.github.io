"""주도주 탐색 데이터 생성.  실행: cd pipeline && python -m scan.run [KR|US]
공개 결과는 web/data/scan/ 에 쓴다. hist/ 의 당일 저장본만 저장소에 커밋하고, 나머지는 매번 다시 만든다."""
import json, shutil, sys, time, warnings, datetime as D
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from . import sector as SC, source as S, stage as ST, shares as SH, tech as TC
from .build import Market, load, HZ, TOP, f1
from .score import MODEL, CORE, MIN_VAL, MIN_COVER, VERSION
warnings.filterwarnings("ignore"); OUT = S.OUT / "scan"; KEEP = S.CACHE / "out"; RECON = 120; PAUSE = 30
def put(p, o): p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(p.name + ".tmp"); t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8"); S.paths.swap(t, p)
code = lambda i: i.replace(".KS", "").replace(".KQ", "").replace(".", "-").lower()
COLS = ["id", "rk", "sc", "g", "k", "cv", "c", "r1", "r5", "r20", "val", "vr", "vk", "mx20", "sx20", "st", "sn", "bo", "fresh", "role"]
def collect(mk, rows):
    ids = [r["id"] for r in rows] + [S.BENCH[mk]]; last, live, at = S.market_clock(mk); px = {i: S.read(i) for i in ids}; has = lambda d: sum(bool(p) and d in p["b"] for p in px.values()) / max(1, sum(map(bool, px.values())))
    bad = []; days = sorted({d for p in px.values() if p for d in p["b"]})
    lack = [i for i in ids if not px[i] and not S.missing(i)]; old = lambda i: time.time() - px[i]["at"]
    if lack and len(lack) < len(ids): bad = S.update(lack); px |= {i: S.read(i) for i in lack}
    if not days or (live and (D.date.fromisoformat(last) - D.date.fromisoformat(days[-1])).days > 0 and time.time() - max(p["at"] for p in px.values() if p) > 6 * 3600):
        bad += S.update(ids); px = {i: S.read(i) for i in ids}
    if not live:                                             # 마지막 거래일이 빠진 종목만 다시 받는다(2시간 반에 한 번)
        late = [i for i in ids if px[i] and last not in px[i]["b"] and old(i) > 9000]
        if late: bad += S.update(late); px |= {i: S.read(i) for i in late}
    left = [i for i in ids if not px[i] and not S.missing(i)]
    if left:                                                 # 한꺼번에 받다가 막힌 종목은 잠시 쉬고 천천히 다시 받는다
        time.sleep(PAUSE); again = S.update(left, workers=2); bad = [x for x in bad if x[0] not in left] + again; px |= {i: S.read(i) for i in left}
    if not px[S.BENCH[mk]]: raise RuntimeError(f"기준 지수 {S.BENCH[mk]} 시세를 받지 못했습니다")
    prov = None
    if has(last) < .5:                                       # 확정 일봉이 아직 없으면 잠정 봉을 덧붙인다(저장소에는 넣지 않음)
        m = json.loads(S.http(f"https://query1.finance.yahoo.com/v8/finance/chart/{S.P.quote(S.BENCH[mk])}?range=1d&interval=1d"))["chart"]["result"][0]["meta"]; b = px[S.BENCH[mk]]["b"]; p = m["regularMarketPrice"]; keep = S.CACHE / f"prov-{mk}.json"; old = json.loads(keep.read_text(encoding="utf-8")) if keep.exists() else {}; new = old["b"] if not live and old.get("d") == last and not old["live"] else {}
        def one(i):
            pg.add()
            for k in range(2):
                try: x = S.provisional(i, last, live); break
                except Exception: x = None; time.sleep(1 + k)
            if x: new[i] = x
        if not new:                                          # 마감 뒤에는 값이 바뀌지 않으므로 한 번만 받는다
            pg = S.progress.Progress(f"{mk} 당일 시세", sum(bool(px[i]) for i in ids[:-1]))
            with ThreadPoolExecutor(8) as ex: list(ex.map(one, [i for i in ids[:-1] if px[i]]))
            keep.write_text(json.dumps(dict(d=last, live=live, b=new)), encoding="utf-8")
        if len(new) >= .7 * sum(bool(px[r["id"]]) for r in rows):
            for i, x in new.items():
                if px.get(i): px[i]["b"][last] = x
            b[last] = [p, p, p, p, 1]; prov = "live" if live else "late"
        else: print(mk, "잠정 봉이 부족해 직전 확정일로 계산", len(new))
    return px, prov, at, bad
def base(M, mk, days, B, prov, at):
    """가설 엔진용 배열(작업 폴더에만 둔다). 모두 그날까지의 값으로만 계산한 것이다"""
    T, N = M.C.shape; new = np.zeros((T, N), bool); line = np.full((T, N), np.nan, "f4"); corr = np.zeros((T, N), "i1")
    for j in range(N):
        for t, z in enumerate(M.st[j]):
            new[t, j] = bool(z["new"]); cy = z["cy"]
            if cy and cy.get("days") is not None: line[t, j] = cy["line"]; corr[t, j] = min(9, cy["n_corr"])
    S.CACHE.mkdir(exist_ok=True, parents=True); f = S.CACHE / f"base-{mk}.tmp.npz"; np.savez_compressed(f, days=np.array(days), B=B, C=M.C.astype("f4"), val=np.nan_to_num(M.f["val"]).astype("f4"), sidx=M.sidx, share=M.share, sn=M.sn, srk=M.srk, sec=M.sec, secs=np.array(M.secs), ids=np.array([r["id"] for r in M.rows]), names=np.array([r["name"] for r in M.rows]), rank=M.rank.astype("f4"), stage=M.stage.astype("i1"), new=new, line=line, corr=corr, ma20=np.array([np.mean(c[np.isfinite(m)] > m[np.isfinite(m)]) * 100 if np.isfinite(m).sum() > 20 else np.nan for c, m in zip(M.C, M.f["ma20"])]), prov=np.array([prov or ""]), at=np.array([at])); S.paths.swap(f, S.CACHE / f"base-{mk}.npz")
def slim(r): return r if r["ok"] else {k: v for k, v in r.items() if v is not None and v != [] and not (k == "k")}
FULL = 200
def snapshot(M, t, rows, meta, kind, **kw):
    R = [M.row(t, j) for j in range(len(rows))]; R.sort(key=lambda r: (r["rk"] is None, r["rk"] or 0, -(r["sc"] or 0)))
    return dict(mk=M.mk, d=M.days[t], kind=kind, ver=VERSION, sver=SC.VERSION, at=int(time.time()), top=TOP, uni=meta["uni"], n=len(rows), ok=int(M.ok[t].sum()), bench=dict(id=S.BENCH[M.mk], c=f1(M.B[t]), **{f"r{n}": f1((M.B[t] / M.B[t - n] - 1) * 100) for n in (1, 5, 20, 60)}), breadth=M.breadth(t), turn=M.turnover(t), secs=[{k: v for k, v in z.items() if k not in ("log",)} for z in M.sectors(t)], cols=COLS, rows=[[r[c] for c in COLS] for r in R if r["sc"] is not None and (len(rows) < 1000 or (r["rk"] or 9999) <= FULL or r["st"] in (1, 2) and r["rk"])], rest=[[r["id"], r["rk"], r["sc"], r["st"]] for r in R if len(rows) >= 1000 and r["rk"] and r["rk"] > FULL and r["st"] not in (1, 2)], **kw)
def build(mk):
    t0 = time.time(); print('@P ' + json.dumps(dict(stage=f'{mk} 시세 확인', total=0, done=0))); rows, uni = S.universe(mk); px, prov, at, bad = collect(mk, rows); sh = SH.load(); nodata = [r["id"] for r in rows if not px[r["id"]]]; rows = [r for r in rows if px[r["id"]]]
    for r in rows: r["first"] = (px[r["id"]] or {}).get("meta", {}).get("first")
    days, A, B, N = load(rows, 0, {k: v["b"] for k, v in px.items() if v}, px[S.BENCH[mk]]["b"], {k: v["n"] for k, v in sh.items() if v.get("n")}); print('@P ' + json.dumps(dict(stage=f'{mk} 점수 계산', total=0, done=0))); M = Market(mk, rows, days, A, B, N); T = len(days) - 1; fin = T - (1 if prov else 0)
    n_ok = int((~np.isnan(M.C[T])).sum())
    if n_ok < .7 * len(rows): raise RuntimeError(f"{mk} 유효 종목 {n_ok}/{len(rows)}")
    meta = dict(uni=uni); R = [M.row(T, j) for j in range(len(rows))]; R.sort(key=lambda r: (r["rk"] is None, r["rk"] or 0, -(r["sc"] or 0))); names = {r["id"]: r["name"] for r in rows}
    hb = [M.breadth(t) | dict(d=days[t]) for t in range(max(1, T - 119), T + 1)]
    latest = dict(mk=mk, ver=VERSION, sver=SC.VERSION, at=int(time.time()), px_at=at, d=days[T], prev=days[T - 1], prov=prov, fin=days[fin], uni=uni, n=len(rows), valid=n_ok, ok=int(M.ok[T].sum()), mcap=int(np.isfinite(M.f["mcap"][T]).sum()), failed=[x[0] for x in bad][:50], nodata=len(nodata), minval=MIN_VAL[mk], top=TOP, bench=dict(id=S.BENCH[mk], c=f1(B[T]), **{f"r{n}": f1((B[T] / B[T - n] - 1) * 100) for n in (1, 5, 20, 60, 120)}),
                  breadth=M.breadth(T), turn=M.turnover(T), secs=[dict(z, dsp=M.sec_spread(T, z['ix']), ix=[f1(x) for x in M.sidx[max(0, T - 259):T + 1, k]]) for z in M.sectors(T) for k in [z["ix"]]], hb=hb, rows=[slim(r) for r in R if r["ok"]], more=sum(not r["ok"] for r in R), out={k: sum(r.get("wy") == k for r in R) for k in ("halt", "low", "short", "cover")})
    put(OUT / f"rest-{mk}.json", dict(at=latest["at"], d=days[T], rows=[slim(r) for r in R if not r["ok"]]))      # 순위에 없는 종목은 첫 화면 뒤에 받는다
    put(OUT / f"latest-{mk}.json", latest)
    put(OUT / f"detail-{mk}.json", dict(d=days[T], ver=VERSION, k={r["id"]: M.detail(T, j) for j, r in enumerate(rows) if np.isfinite(M.total[T, j])}))
    base(M, mk, days, B, prov, latest["at"])
    put(OUT / f"tech-{mk}.json", dict(at=latest["at"], d=days[T], cols=TC.COLS, k=TC.table(days, A, [r["id"] for r in rows], ST.PARAM[mk]["jump"])))      # 조건 검색 화면을 열 때만 받는다
    d0 = max(0, T - 483); put(OUT / f"days-{mk}.json", dict(d=days[d0:], b=[f1(x) for x in B[d0:]], prov=bool(prov)))
    for j, r in enumerate(rows):
        i = np.where(~np.isnan(M.C[d0:, j]))[0]
        if not len(i): continue
        a = d0 + i[0]; t1 = max(a, T - 129); bo = [days[t] for t in range(a, T + 1) if M.st[j][t]["new"]]
        put(OUT / "px" / f"{code(r['id'])}.json", dict(id=r["id"], n=r["name"], s=int(i[0]), c=[f1(x, 2 if x >= 1 else 4) for x in M.C[a:, j]], v=[f1(x, 0) for x in M.f["val"][a:, j]], rk=[f1(x, 0) for x in M.rank[t1:, j]], st=[int(x) for x in M.stage[t1:, j]], bo=bo))
    # 날짜별 기록: 저장본은 한 번만 만들고 덮어쓰지 않는다
    f = OUT / "hist" / mk / f"{days[fin]}.json"
    if not f.exists():
        nw = []
        try: nw = [dict(t=x["t"], u=x["u"], s=x["s"], at=x["at"]) for x in json.loads((S.OUT / "news.json").read_text(encoding="utf-8"))["items"] if str(D.datetime.fromtimestamp(x["at"], D.timezone(D.timedelta(hours=9))).date()) == days[fin]][:20]
        except Exception as e: print("뉴스 없음", type(e).__name__)
        ser = {s["id"]: s for s in json.loads((S.OUT / "series.json").read_text(encoding="utf-8"))["series"]}; mac = {}
        for i in ("^KS11", "^KQ11", "^GSPC", "^IXIC", "^VIX", "KRW=X", "DX-Y.NYB", "UST10Y", "UST2Y", "KR3Y", "CL=F", "HG=F", "GC=F"):
            if i in ser:
                k = [n for n, d in enumerate(ser[i]["d"]) if d <= days[fin]]
                if k: mac[i] = [ser[i]["d"][k[-1]], ser[i]["v"][k[-1]]]
        put(f, snapshot(M, fin, rows, meta, "saved", news=nw, macro=mac)); print("저장본", f.name)
    saved = {p.stem for p in (OUT / "hist" / mk).glob("*.json")}; idx = []; shutil.rmtree(OUT / "recon" / mk, ignore_errors=True)
    for t in range(max(M.t0 + 21, fin - RECON), fin + 1):
        if days[t] not in saved: put(OUT / "recon" / mk / f"{days[t]}.json", snapshot(M, t, rows, meta, "recon"))
        o = np.where(M.rank[t] <= TOP)[0]; put(OUT / "after" / mk / f"{days[t]}.json", dict(d=days[t], hz=HZ, asof=days[fin], k={rows[j]["id"]: M.after(t, j) for j in o}, b={h: f1((B[t + h] / B[t] - 1) * 100) if t + h <= T else None for h in HZ}))
        idx.append([days[t], "saved" if days[t] in saved else "recon"])
    put(OUT / f"dates-{mk}.json", sorted(idx + [[d, "saved"] for d in saved if d < idx[0][0]])); put(OUT / f"study-{mk}.json", M.study()); put(OUT / f"monthly-{mk}.json", M.monthly())
    KEEP.mkdir(parents=True, exist_ok=True); shutil.copytree(OUT, KEEP, dirs_exist_ok=True, ignore=shutil.ignore_patterns("hist"))
    print(mk, days[T], prov or "확정", f"유효 {n_ok}/{len(rows)}, 자료 없음 {len(nodata)} {nodata[:5]}, 정식 {latest['ok']}, 시총 {latest['mcap']}, 실패 {len(bad)}, {time.time() - t0:.0f}초")
def main():
    if KEEP.exists(): shutil.copytree(KEEP, OUT, dirs_exist_ok=True)      # 이번에 실패하면 직전 정상 결과가 그대로 나간다
    put(OUT / "model.json", dict(ver=VERSION, top=TOP, core=CORE, min_cover=MIN_COVER, model=[dict(key=a, name=b, pts=c, vars=[dict(k=k, w=w, name=n, unit=u) for k, w, n, u in v]) for a, b, c, v in MODEL], stage=ST.PARAM, names=ST.NAMES, sver=SC.VERSION, sector=[dict(key=a, name=b, pts=c, vars=[dict(k=k, w=w, name=n, unit=u) for k, w, n, u in v]) for a, b, c, v in SC.MODEL])); err = 0
    for mk in ([a for a in sys.argv[1:] if a in ("KR", "US")] or ["KR", "US"]):
        try: build(mk)
        except Exception as e:
            err += 1; print(mk, "실패, 직전 결과 유지:", type(e).__name__, e)
            if "-v" in sys.argv: raise
    if err and S.paths.LOCAL: raise SystemExit(3)             # 개인용 화면에 '이어 받을 것 있음'으로 보이게 한다
    if err == 2 and not KEEP.exists(): raise SystemExit("두 시장 모두 실패")
if __name__ == "__main__": main()
