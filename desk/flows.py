"""키움 수급: 수집 → SQLite → 화면용 요약.  python -m desk.flows [all|watch|test|summary]
수급은 주도주 점수에 넣지 않는 보조지표다. 결측은 0으로 채우지 않고, 기관합계와 하위 기관을 더하지 않는다."""
import datetime as D, json, os, re, sys, time
from . import db, kiwoom as K, place, vault
sys.path.insert(0, str(place.APP / "pipeline"))
KST = K.KST; WIN = (1, 5, 20, 60); CLOSE, FINAL = 1700, 1830       # 17:00 전 당일 값은 장중 잠정, 18:30 이후에 다시 받은 값부터 '재확인'
COL = [f"{z}_{k}" for k in db.INV for z in "aq"]; NAME = dict(ind="개인", frg="외국인", org="기관합계", fin="금융투자", ins="보험", trust="투신", etcf="기타금융", bank="은행", pen="연기금 등", pef="사모펀드", natn="국가", corp="기타법인", natfor="내외국인")
def now(): return D.datetime.now(KST) if not os.getenv("THESIS_NOW") else D.datetime.fromisoformat(os.environ["THESIS_NOW"]).replace(tzinfo=KST)
def hm(t): return t.hour * 100 + t.minute
def ymd(t): return t.strftime("%Y%m%d")
def note(st, msg, **k): old = db.meta("fstate") or {}; db.meta("fstate", old | dict(st=st, msg=msg, at=int(time.time())) | k)
def is_final(dt, t): return dt < ymd(t) or hm(t) >= FINAL
def save(c, code, rows, t, src):
    keep = [(d, o) for d, o in rows.items() if d < ymd(t) or hm(t) >= 900]
    c.executemany(f"insert into flow(code,dt,close,vol,{','.join(COL)},src,at,fin) values({','.join('?' * (7 + len(COL)))}) on conflict(code,dt) do update set close=coalesce(excluded.close,close),vol=coalesce(excluded.vol,vol),{','.join(f'{x}=coalesce(excluded.{x},{x})' for x in COL)},src=excluded.src,at=excluded.at,fin=max(fin,excluded.fin)",
                  [(code, d, o.get("close"), o.get("vol"), *[o.get(x) for x in COL], src, int(time.time()), int(is_final(d, t))) for d, o in keep])
def latest():
    f = place.OUT / "scan/latest-KR.json"
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
def rest():
    try: return json.loads((place.OUT / "scan/rest-KR.json").read_text(encoding="utf-8"))["rows"]
    except (OSError, ValueError, KeyError): return []
def order():
    """관심종목 → TOP 30 → 나머지 순위 → 그 밖의 상장 종목"""
    g = (db.personal()["data"] or {}).get("groups") or []; w = [i["id"] for x in g for i in x.get("items", [])]; z = latest().get("rows") or []; rk = [r["id"] for r in sorted(z, key=lambda r: r.get("rk") or 9e9)]
    with db.use() as c: more = [r[0] for r in c.execute("select code from stock where gone is null")]
    pick = lambda x: list(dict.fromkeys(i[:6] for i in x if re.fullmatch(r"\d[0-9A-Z]{5}(\.K[SQ])?", i))); first = pick([i for i in w if i.endswith((".KS", ".KQ"))] + rk[:30]); return first, [i for i in pick(rk + [r["id"] for r in rest()] + more) if i not in set(first)]
def kind(code, name, up=""):
    if "스팩" in name or re.search(r"기업인수목적", name): return "스팩"
    if "리츠" in name or "부동산투자회사" in name or "리츠" in up: return "리츠"
    return "우선주" if code[-1] != "0" else "보통주"
def listing(api, t):
    """상장 종목 정보. 하루 한 번. 사라진 종목은 지우지 않고 날짜를 남긴다"""
    today = ymd(t); rows = api.stocks()
    if len(rows) < 1500: raise K.Stop(f"상장 종목이 {len(rows)}개만 와서 이번 목록은 쓰지 않았습니다.")
    with db.use() as c:
        new = not c.execute("select count(*) from stock").fetchone()[0]
        for r in rows: c.execute("insert into stock values(?,?,?,?,?,?,?,?,?,?,null) on conflict(code) do update set name=excluded.name,mk=excluded.mk,kind=excluded.kind,state=excluded.state,warn=excluded.warn,reg=excluded.reg,shares=excluded.shares,seen=excluded.seen,gone=null", (r["code"], r["name"], r["mk"], kind(r["code"], r["name"], r["up"]), r["state"], r["warn"], r["reg"], r["shares"], today, None if new else today))
        c.execute("update stock set gone=? where seen<? and gone is null", (today, today))
    db.meta("listed_at", today)
    if (db.meta("idx_at") or "") < ymd(t - D.timedelta(days=7)):
        try:
            m = api.members()
            with db.use() as c:
                for k, v in m.items():
                    if len(v) >= 100: c.execute("delete from idx where ix=?", (k,)); c.executemany("insert into idx values(?,?,?)", [(k, x, int(time.time())) for x in v])
            db.meta("idx_at", today); print("지수 구성", {k: len(v) for k, v in m.items()})
        except K.Stop as e: print("지수 구성은 다음에 다시 받습니다:", e)
def write_listing():
    with db.use() as c: s = [dict(r) for r in c.execute("select * from stock")]; ix = {}; [ix.setdefault(r[0], []).append(r[1]) for r in c.execute("select ix,code from idx")]
    if not s: return
    live = [r for r in s if not r["gone"]]; halt = lambda r: "거래정지" in (r["state"] or "") or "매매거래정지" in (r["state"] or ""); cnt = {}
    for r in live: cnt[r["kind"]] = cnt.get(r["kind"], 0) + 1
    t = int(ymd(now() - D.timedelta(days=30))); place.write(place.OUT / "listing.json", json.dumps(dict(at=db.meta("listed_at"), n=len(live), kinds=cnt, halted=sum(map(halt, live)), new=[[r["code"], r["name"], r["reg"]] for r in live if (r["reg"] or "0") >= str(t)], gone=[[r["code"], r["name"], r["gone"]] for r in s if r["gone"]], idx=ix, k={r["code"]: [r["kind"], 1 if halt(r) else 0, r["state"] or "", r["warn"] or "", r["name"], r["mk"]] for r in live}), ensure_ascii=False, separators=(",", ":")))
def bulk_ok(b, sample, day):
    """일괄 응답이 day 의 값인지 종목별 응답과 맞춰 본다. 5종목 이상, 세 투자자 금액이 모두 같아야 쓴다"""
    n = 0
    for c, rows in sample.items():
        x, y = b.get(c), rows.get(day)
        if not y: continue
        if not x or any(x.get(f"{z}_{k}") != y.get(f"{z}_{k}") for z in "aq" for k in ("ind", "frg", "org")): return False, n
        n += any(y.get(f"a_{k}") for k in ("ind", "frg", "org"))
    return n >= 5, n
def collect(scope="all", budget=9000):
    from progress import Progress
    t = now(); today = ymd(t); stop = time.time() + budget; api = None
    try:
        api = K.from_vault(vault.open_vault()); api.login(); ref = api.flow("005930", today); days = sorted(ref); last = days[-1] if days else None
        if not last: raise K.Stop("삼성전자 기준 자료가 비어 있습니다.")
        live = last == today and hm(t) < CLOSE; target = days[-2] if live else last; note("run", "수급을 받는 중입니다", d=target)
        print(f"기준 거래일 {target}" + (", 장중이라 오늘 값은 관심종목과 TOP 30만 잠정으로 받습니다" if live else "")); err = None
        if (db.meta("listed_at") or "") < today:
            try: listing(api, t)
            except K.Stop as e:
                if e.kind in ("auth", "ip", "net"): raise
                print("상장 종목 정보:", e)
        first, others = order(); first = list(dict.fromkeys(["005930"] + first))
        with db.use() as c:
            st = {r["code"]: dict(r) for r in c.execute("select * from fstat")}; fin = {r[0]: r[1] for r in c.execute("select code,fin from flow where dt=?", (target,))}; pg_ = {r[0]: r[1] for r in c.execute("select code,max(dt) from prog group by code")}
        final = is_final(target, t)
        def stale(x):
            s = st.get(x)
            if not s or (s["last"] or "") < target: return True
            return final and x in fin and not fin[x]              # 1차로 받은 당일 값은 18:30 이후 한 번 더 확인
        def one(x):
            """한 종목을 받아 바로 저장한다. 중간에 끊겨도 여기까지는 남는다"""
            rows = ref if x == "005930" else api.flow(x, today)
            with db.use() as c: save(c, x, rows, t, "ka10059"); c.execute("insert into fstat values(?,?,?,?,0) on conflict(code) do update set last=excluded.last,at=excluded.at,err=excluded.err,tries=0", (x, target, int(time.time()), None if rows else "자료 없음"))
            return rows
        def run(lst, label, always=False):
            todo = [x for x in lst if always or stale(x)]; p = Progress(label, len(lst)); p.add("skip", len(lst) - len(todo)) if len(lst) > len(todo) else None; got = {}; bad = 0
            for x in todo:
                if time.time() > stop: print("이번 실행 시간을 다 써서 나머지는 다음 실행이 이어 받습니다"); return got, False
                try: got[x] = one(x); p.add("ok" if got[x] else "skip"); bad = 0
                except K.Stop as e:
                    if e.kind in ("auth", "ip", "busy", "none"): raise
                    bad += 1; p.add("fail")
                    with db.use() as c: c.execute("insert into fstat values(?,null,?,?,1) on conflict(code) do update set err=excluded.err,at=excluded.at,tries=tries+1", (x, int(time.time()), str(e)[:120]))
                    if bad >= 5: raise K.Stop("연달아 5종목에 실패해 멈췄습니다. " + str(e), e.kind)
            return got, True
        got, done = run(first, "수급 관심종목·TOP 30", live); todo = [x for x in first if live or pg_.get(x, "") < target or final and got.get(x)]; p = Progress("프로그램 관심종목·TOP 30", len(todo))
        for x in todo:
            try:
                r = api.prog(x, today); p.add("ok" if r else "skip")
                with db.use() as c: c.executemany("insert into prog values(?,?,?,?,?) on conflict(code,dt) do update set a=excluded.a,q=excluded.q,at=excluded.at", [(x, d, a, q, int(time.time())) for d, (a, q) in r.items() if d < today or not live])
            except K.Stop as e:
                if e.kind in ("auth", "ip", "busy"): raise
                p.add("fail")
        industries(api, days if not live else days[:-1], t); summary()                              # 관심종목부터 화면에 보인다
        if scope == "all" and done and not live:
            lack = [x for x in others if stale(x)]; prev = days[days.index(target) - 1]; only = [x for x in lack if (st.get(x, {}).get("last") or "") >= prev]
            if target == last and len(only) > 200:                # 하루치만 빠졌으면 전 종목 일괄 조회로 한 번에 채운다
                try:
                    b = api.bulk(); smp = {x: v for x, v in got.items() if v} or {x: api.flow(x, today) for x in first[:8]}; good, n = bulk_ok(b, smp, target)
                    print(f"전 종목 일괄 조회 {len(b)}종목, 종목별 조회와 대조 {n}종목 {'일치, 사용' if good else '불일치, 종목별로 받습니다'}")
                    if good:
                        with db.use() as c:
                            for x in only:
                                if x in b: save(c, x, {target: b[x]}, t, "ka10066"); c.execute("insert into fstat values(?,?,?,null,0) on conflict(code) do update set last=excluded.last,at=excluded.at,err=null,tries=0", (x, target, int(time.time()))); st[x] = dict(last=target); fin[x] = int(final)
                except K.Stop as e:
                    if e.kind in ("auth", "ip", "net"): raise
                    print("일괄 조회 대신 종목별로 받습니다:", e)
            _, done = run(others, "수급 전체 종목")
        n = summary(); note("live" if live else "ok" if done else "part", f"{n['have']}종목" + ("" if done else ", 나머지는 다음 실행에 이어 받습니다"), ok=int(time.time()), d=n["d"], fin=n["fin"], calls=api.calls); print("수급 끝", {k: n[k] for k in ("d", "fin", "have", "n")}, "요청", api.calls); return done
    except K.Stop as e:
        note(dict(auth="auth", ip="ip", net="net", busy="busy", none="none").get(e.kind, "fail"), str(e)); summary(); raise
    finally:
        if api: api.logout()
def industries(api, days, t):
    from progress import Progress
    with db.use() as c: have = {(r[0], r[1]): r[2] for r in c.execute("select mk,dt,min(at) from indflow group by mk,dt")}
    todo = [(m, d) for d in days[-60:] for m in "01" if (m, d) not in have or have[m, d] < D.datetime.strptime(d + "1830", "%Y%m%d%H%M").replace(tzinfo=KST).timestamp() and is_final(d, t)]; p = Progress("업종별 수급", len(todo))
    for m, d in todo:
        try: r = api.sectors(m, d)
        except K.Stop as e:
            if e.kind in ("auth", "ip", "busy"): raise
            p.add("fail"); continue
        p.add("ok" if r else "skip")
        with db.use() as c: c.executemany(f"insert into indflow values(?,?,?,?,{','.join('?' * len(db.INV))},?) on conflict(mk,cd,dt) do update set {','.join(f'a_{k}=excluded.a_{k}' for k in db.INV)},at=excluded.at", [(m, x["cd"], x["nm"], d, *[None if x[f"a_{k}"] is None else x[f"a_{k}"] * 100 for k in db.INV], int(time.time())) for x in r])      # 억원 → 백만원
def cut(v, n): x = v[-n:]; return None if len(x) < n or None in x else sum(x)
def streak(v):
    if not v or not v[-1]: return 0
    s = 1 if v[-1] > 0 else -1; n = 0
    for x in reversed(v):
        if x is None or x * s <= 0: break
        n += 1
    return n * s
def summary():
    """화면용 요약. 창은 거래일 기준이고, 그 사이 하루라도 빠지면 합계를 내지 않는다"""
    with db.use() as c:
        D_ = [r[0] for r in c.execute("select dt from flow where code='005930' order by dt desc limit 60")][::-1]
        if not D_: return dict(have=0, n=0, d=None, fin=0)
        pos = {d: i for i, d in enumerate(D_)}; box = {}; f0 = {}
        for r in c.execute(f"select code,dt,close,vol,fin,{','.join(COL)} from flow where dt>=?", (D_[0],)):
            if r["dt"] in pos: box.setdefault(r["code"], [None] * len(D_))[pos[r["dt"]]] = r
        prog = {}
        for r in c.execute("select code,dt,a from prog where dt>=?", (D_[0],)):
            if r[1] in pos: prog.setdefault(r[0], [None] * len(D_))[pos[r[1]]] = r[2]
        ind = c.execute("select * from indflow where dt>=? order by dt", (D_[0],)).fetchall(); chk = {r["code"]: dict(r) for r in c.execute("select * from fstat")}
    z = latest(); info = {r["id"][:6]: r for r in (z.get("rows") or []) + rest()}; out = {}; secs = {}
    for code, rs in box.items():
        a = {k: [r and r[f"a_{k}"] for r in rs] for k in db.INV}; o = dict(d=max(r["dt"] for r in rs if r), a={k: [cut(v, n) for n in WIN] for k, v in a.items()}, q={k: [cut([r and r[f"q_{k}"] for r in rs], n) for n in WIN] for k in ("ind", "frg", "org", "pen")} | {k: [cut([r and r[f"q_{k}"] for r in rs], 1)] for k in db.INV if k not in ("ind", "frg", "org", "pen")}, s=[streak(a[k]) for k in ("ind", "frg", "org", "pen")], v=[cut([r and r["close"] and r["vol"] is not None and r["close"] * r["vol"] / 1e6 or (0 if r and r["vol"] == 0 else None) for r in rs], n) for n in WIN])
        f, g = o["s"][1], o["s"][2]; o["b"] = min(abs(f), abs(g)) * (1 if f > 0 else -1) if f * g > 0 else 0
        if code in prog: o["p"] = [cut(prog[code], n) for n in WIN]
        r = info.get(code); bo = r and r.get("bo")
        if bo and bo.get("d"):
            for key, day in (("bo", bo["d"]), ("cd", bo.get("cd"))):
                i = pos.get((day or "").replace("-", ""))
                if i is not None and i >= 5: o[key] = [day, *[[cut(a[k][:i], 5), a[k][i], (sum(a[k][i:]) if None not in a[k][i:] else None)] for k in ("frg", "org")]]      # [직전 5일, 당일, 그날부터 지금까지]
        out[code] = o
        if r and o["d"] == D_[-1]:
            q = secs.setdefault(r["s"], dict(n=0, a={k: [[], [], [], []] for k in ("ind", "frg", "org", "pen")})); q["n"] += 1
            for k in q["a"]:
                for i in range(4):
                    if o["a"][k][i] is not None: q["a"][k][i].append(o["a"][k][i])
    tot = {}
    for r in info.values(): tot[r["s"]] = tot.get(r["s"], 0) + 1
    secs = {k: dict(n=v["n"], of=tot.get(k, 0), a={x: [sum(y) if y and len(y) >= .8 * v["n"] else None for y in w] for x, w in v["a"].items()}) for k, v in secs.items()}
    I = {}
    for r in ind:
        if r["dt"] in pos: I.setdefault((r["mk"], r["cd"]), dict(mk="코스피" if r["mk"] == "0" else "코스닥", cd=r["cd"], nm=r["nm"], r=[None] * len(D_)))["r"][pos[r["dt"]]] = r
    inds = [dict(mk=x["mk"], cd=x["cd"], nm=x["nm"], a={k: [cut([y and y[f"a_{k}"] for y in x["r"]], n) for n in WIN] for k in db.INV}, **({"day": {k: [y and y[f"a_{k}"] for y in x["r"]] for k in ("ind", "frg", "org")}} if x["cd"] in ("001", "101") else {})) for x in I.values()]
    ref = box["005930"][-1]; n = max(len(info), 1); have = sum(o["d"] == D_[-1] for c, o in out.items() if c in info)
    res = dict(at=int(time.time()), d=D_[-1], days=D_, fin=int(ref["fin"]), live=int(D_[-1] == ymd(now()) and hm(now()) < CLOSE), n=n, have=have, win=WIN, inv=NAME, src="키움 REST API ka10059·ka10066(종목별), ka90013(프로그램), ka10051(업종별), 조회 시장 KRX", k=out, secs=secs, inds=inds, failn=sum(bool(s["err"]) for s in chk.values()), fail=[[c, s["err"], s["tries"]] for c, s in chk.items() if s["err"]][:80])
    (place.OUT / "flow").mkdir(exist_ok=True); place.write(place.OUT / "flow/sum.json", json.dumps(res, ensure_ascii=False, separators=(",", ":"))); write_listing(); return dict(d=res["d"], fin=res["fin"], have=have, n=n)
def detail(code):
    with db.use() as c:
        r = [dict(x) for x in c.execute(f"select dt,close,vol,fin,src,at,{','.join(COL)} from flow where code=? order by dt desc limit 250", (code,))]; p = {x[0]: [x[1], x[2]] for x in c.execute("select dt,a,q from prog where code=? order by dt desc limit 250", (code,))}; s = c.execute("select * from fstat where code=?", (code,)).fetchone(); i = c.execute("select * from stock where code=?", (code,)).fetchone()
    return dict(code=code, rows=r, prog=p, stat=dict(s) if s else None, info=dict(i) if i else None, inv=NAME)
def test():
    """연결 테스트. 단계별 결과와 삼성전자 5거래일을 돌려준다"""
    S = []; t = now(); api = None; r = dict(at=int(time.time()), steps=S, rows=[])
    try:
        v = vault.open_vault(); api = K.from_vault(v); S.append(["저장된 인증키 읽기", 1, "Windows 자격 증명 관리자"]); api.login(); S.append(["키움 인증과 등록 IP", 1, "접근토큰을 받았습니다"])
        rows = api.flow("005930", ymd(t)); days = sorted(rows, reverse=True); S.append(["삼성전자 005930 투자자별 조회(ka10059)", int(len(days) >= 20), f"{len(days)}거래일, 최근 {days[0] if days else '없음'}"])
        if days:
            gap = [abs(sum(rows[d].get("q_" + k) or 0 for k in ("ind", "frg", "org", "corp", "natfor"))) / rows[d]["vol"] for d in days[:20] if rows[d].get("vol")]; S.append(["부호 점검: 투자자 순매수 수량의 합이 0에 가까움", int(bool(gap) and max(gap) < .01), f"거래량의 {max(gap) * 100:.2f}% 이내" if gap else "계산 못 함"])
            u = [abs(rows[d]["a_frg"] * 1e6 / rows[d]["q_frg"] / rows[d]["close"] - 1) for d in days[1:20] if rows[d].get("q_frg") and rows[d].get("a_frg") and rows[d].get("close") and abs(rows[d]["q_frg"]) > 1e5]; u.sort(); m = u[len(u) // 2] if u else None; S.append(["단위 점검: 금액(백만원) ÷ 수량(주) ≈ 주가", int(m is not None and m < .1), f"외국인 기준 중간값 차이 {m * 100:.1f}%" if m is not None else "계산 못 함"])
            p = api.prog("005930", ymd(t)); S.append(["프로그램 매매(ka90013)", int(bool(p)), f"{len(p)}거래일"]); q = api.sectors("0", days[0] if hm(t) >= CLOSE or days[0] < ymd(t) else days[1]); S.append(["업종별 수급(ka10051)", int(len(q) > 10), f"{len(q)}개 업종"])
            r["rows"] = [dict(dt=d, close=rows[d]["close"], live=int(d == ymd(t) and hm(t) < CLOSE), **{f"{z}_{k}": rows[d].get(f"{z}_{k}") for z in "aq" for k in ("ind", "frg", "org", "pen")}, prog=(p.get(d) or [None])[0]) for d in days[:5]]
        r["ok"] = int(all(x[1] for x in S)); (db.meta("fstate") or {}).get("d") or note("ready" if r["ok"] else "fail", "연결 테스트를 통과했습니다" if r["ok"] else "연결 테스트에서 확인할 항목이 있습니다")
    except (K.Stop, vault.VaultError) as e: S.append(["연결", 0, str(e)]); r["ok"] = 0; r["kind"] = getattr(e, "kind", "auth"); note(r["kind"] if r["kind"] in ("auth", "ip", "net", "none") else "fail", str(e))
    finally:
        if api: api.logout()
    db.meta("ktest", r); return r
def main():
    db.init(); m = sys.argv[1] if len(sys.argv) > 1 else "all"
    try:
        if m == "test": r = test(); [print("통과" if x[1] else "확인 필요", x[0], x[2]) for x in r["steps"]]; raise SystemExit(0 if r["ok"] else 1)
        if m == "summary": print(summary()); return
        if not collect("all" if m == "all" else "watch"): raise SystemExit(3)      # 3 = 남은 것이 있음
    except (K.Stop, vault.VaultError) as e: print("[안내]", e); raise SystemExit(4 if getattr(e, "kind", "") in ("auth", "ip", "none") else 1)      # 4 = 사람이 고쳐야 함
if __name__ == "__main__": main()
