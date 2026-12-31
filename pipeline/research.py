"""통합 시황 자료 → research.json, brief/<날짜>-<회차>.json. 새로 받는 자료는 없고, 이미 수집한 것만 읽어 계산한다."""
import paths
import datetime as D, json, os, re, time
import brief as B, focus as FO, issues as IS, topics as TP, vol as VO
OUT = paths.OUT; KST = D.timezone(D.timedelta(hours=9)); code = lambda i: i.replace(".KS", "").replace(".KQ", "").replace(".", "-").lower()
def load(f, d=None):
    try: return json.loads((OUT / f).read_text(encoding="utf-8"))
    except (OSError, ValueError): return d
def put(p, o): p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(p.name + ".tmp"); t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8"); paths.swap(t, p)
def times():
    """회차 기준 시각(한국시간). 개인용에서는 설정에서 바꿀 수 있다"""
    m = re.fullmatch(r"(\d\d):(\d\d),(\d\d):(\d\d)", os.getenv("TD_BRIEF") or "07:10,17:10"); a = [int(x) for x in m.groups()] if m else [7, 10, 17, 10]; return a[0] * 100 + a[1], a[2] * 100 + a[3]
def session(now, pre, close):
    h = now.hour * 100 + now.minute; return "close" if h >= close or not B.trading(now.date()) and h >= 900 else "pre" if pre <= h < 900 else "live" if 900 <= h < close else None
def seen(E, today):
    """월간·주간 지표의 최신 값을 처음 본 날. 새 발표인지 지난 발표인지 가르는 데 쓴다"""
    f = OUT / "brief/seen.json"; old = load("brief/seen.json", {}); first = not old; new = {e["id"]: old[e["id"]] if old.get(e["id"], [None])[0] == e["d"][-1] else [e["d"][-1], None if first else today] for e in E.get("items", []) if e.get("d")}
    if new != old: put(f, new)
    return {i: None if v[1] is None else (D.date.fromisoformat(today) - D.date.fromisoformat(v[1])).days for i, v in new.items()}
def pubs(X):
    """월간 지표가 실제로 발표된 날. ALFRED 첫 발표값에 붙은 날짜를 쓰고, 없으면 비워 둔다"""
    x = {s["id"]: s for s in (X or {}).get("series", [])}; return {k: p for k, i in (("cpi", "first:CPIAUCSL"), ("job", "first:PAYEMS")) if (p := (x.get(i) or {}).get("pub"))}
def prices(Z):
    days = {m: load(f"scan/days-{m}.json") for m in Z}; row = {r["id"]: (m, r) for m in Z for r in Z[m]["rows"]} | {r["id"]: ("KR", r) for r in (load("scan/rest-KR.json") or {}).get("rows", [])}
    def price(i):
        if i not in row: return None
        m, r = row[i]; p = load(f"scan/px/{code(i)}.json"); dy = days[m]
        if not p or not dy: return None
        d = dy["d"]; s = next((x["ix"] for x in Z[m]["secs"] if x["name"] == r["s"]), []); return {d[p["s"] + k]: c for k, c in enumerate(p["c"]) if c and p["s"] + k < len(d)}, dict(zip(d, dy["b"])), dict(zip(d[-len(s):], s)) if s else {}
    return row, price
def main(now=None):
    now = now or D.datetime.now(KST); today = str(now.date()); Z = {m: z for m in ("KR", "US") if (z := load(f"scan/latest-{m}.json"))}
    if not Z: return print("순위 자료가 없어 시황을 만들지 않았습니다")
    ser = load("series.json"); S = {s["id"]: s for s in ser["series"]}; E = load("econ.json", {}); ev = load("calendar.json", {"events": []})["events"]; news = load("news.json", {"items": []})["items"]; fil = load("dart_all.json", {"fil": {}})["fil"] or {i: c.get("filings", []) for i, c in (load("dart.json", {}).get("corps") or {}).items()}; deals = load("deals.json", {"k": {}})["k"]; row, price = prices(Z)
    prio = [r["id"] for m in Z for r in Z[m]["rows"] if r.get("rk") and r["rk"] <= 100]; I = IS.build(news, fil, deals, IS.Names([r for _, r in row.values()]), lambda i: row[i][1] if i in row else None, price, int(now.timestamp()), prio)
    V = VO.build(Z, S, E); F = FO.build(S, E, ev, I, today, seen(E, today), pubs(load("extra.json"))); pre, close = times(); ses = session(now, pre, close); arch = load("brief/index.json", []); prev = arch[-1] if arch else None
    # 마감 회차는 그날 한국 종가가 들어온 뒤에만, 장전 회차는 정해진 시각 뒤 첫 실행에서 한 번 저장한다
    ready = ses == "pre" and B.trading(now.date()) or ses == "close" and "KR" in Z and Z["KR"]["d"] == today and Z["KR"].get("prov") != "live" and now.hour * 100 + now.minute >= close; key = f"{today}-{ses}"; cur = B.compose(ses or "close", now, Z, V, F, S, I, ev)
    if ready and not any(a["k"] == key for a in arch): put(OUT / f"brief/{key}.json", cur | dict(kind="saved")); arch = [*arch, dict(k=key, at=cur["at"], ses=ses, day=today, t=cur["main"]["t"])]; put(OUT / "brief/index.json", arch); print("저장한 회차", key)
    TP.run(I, now, row)
    put(OUT / "research.json", dict(at=int(now.timestamp()), px=dict((m, Z[m]["at"]) for m in Z), brief=cur, last=arch[-6:], prev=prev, times=[pre, close], vol=V, focus=F, issues=I)); print("시황", cur["main"]["t"], "| 뉴스", len(news), "→ 사건", sum(x["id"][0] == "n" for x in I), "공시 사건", sum(x["id"][0] == "d" for x in I), "| 우선 지표", len(F["items"]), "반응도·변동성", {g["k"]: (g["s"]["m"], g["s"]["v"]) for g in F["items"]}, "자산", [(a["id"], a["pct"]) for a in F["av"]])
if __name__ == "__main__": main()
