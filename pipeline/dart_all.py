"""국내 상장사 전체의 공시와 분기 실적. 인증키는 환경변수 DART_API_KEY.
  python dart_all.py           둘 다 (공개 사이트의 자동 실행)
  python dart_all.py filings   공시만: 날짜별 전체 목록을 받아 회사에 연결 → dart_all.json
  python dart_all.py fin       실적만: 다중회사 주요계정을 90개사씩 → dart_fin.json
두 작업은 저장 파일이 따로라서 하나가 늦거나 실패해도 다른 쪽에 영향이 없다."""
import datetime as D, io, json, os, pathlib, re, sys, time, zipfile, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
import dart
from progress import Progress
from scan import source as S
OUT, FIN = S.OUT / "dart_all.json", S.OUT / "dart_fin.json"; KEEP, KEEPF, ARCH = S.CACHE / "dart_all.json", S.CACHE / "dart_fin.json", S.STATE / "filings.json"; DAYS = 14; BUDGET = int(os.getenv("TD_FIN_BUDGET") or 300)
def load(p): return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
def dump(p, o): t = p.with_name(p.name + ".tmp"); t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"); S.paths.swap(t, p)      # 쓰다 끊겨도 앞 결과가 남는다
def corp_codes(ids):
    f = S.CACHE / "corp_code.json"; code = {k: v for k, v in (load(f) or load(KEEP).get("code") or {}).items() if k in ids}
    if len(code) < len(ids) and (not f.exists() or time.time() - f.stat().st_mtime > 86400):
        z = zipfile.ZipFile(io.BytesIO(dart.api("corpCode.xml"))); code = {(c.findtext("stock_code") or "").strip(): c.findtext("corp_code").strip() for c in X.fromstring(z.read(z.namelist()[0])).iter("list") if (c.findtext("stock_code") or "").strip() in ids}; dump(f, code)
    return code
def base():
    today = D.datetime.now(D.timezone(D.timedelta(hours=9))).date(); ids = {r["id"][:6]: r["id"] for r in S.universe("KR")[0]}; code = corp_codes(ids); return today, ids, {v: ids[k] for k, v in code.items()}
def filings():
    today, ids, back = base(); old = load(KEEP); old.get("fin") and not KEEPF.exists() and dump(KEEPF, {k: old.get(k) for k in ("fin", "fin_at", "n")})      # 예전 한 파일 형식에서 옮김
    since = str(today - D.timedelta(days=DAYS)); wide = old.get("fil_n", 0) < len(ids) * .95
    last = D.date.fromisoformat(old["upto"]) if old.get("upto") and not wide else None; redo = max(today - D.timedelta(days=89), min(today - D.timedelta(days=2), last - D.timedelta(days=1))) if last else today - D.timedelta(days=DAYS)      # 마지막 성공일부터(한 요청의 기간은 3개월 이내)
    arch = load(ARCH) if S.paths.LOCAL else {}; fil = {}; n = 0
    for i, x in old.get("fil", {}).items(): fil[i] = [f for f in x if since <= f["d"] < str(redo)]
    for cls in "YK":
        page, pg = 1, None
        while page <= 400:
            for k in range(4):
                try: j = json.loads(dart.api("list.json", bgn_de=redo.strftime("%Y%m%d"), end_de=today.strftime("%Y%m%d"), corp_cls=cls, page_no=page, page_count=100)); break
                except Exception:
                    if k == 3: raise
                    time.sleep(3 * 2 ** k)
            n += 1
            if j["status"] == "013": break
            if j["status"] != "000": raise RuntimeError("DART " + j["status"])
            pg = pg or Progress("공시 " + dict(Y="코스피", K="코스닥")[cls], j["total_page"]); pg.add()
            for r in j["list"]:
                i = back.get(r["corp_code"])
                if i and dart.NOISE not in r["report_nm"]:
                    f = dict(d=f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:]}", t=re.sub(r"\s+", " ", r["report_nm"]).strip(), u="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + r["rcept_no"], by=r["flr_nm"]); fil.setdefault(i, []).append(f); arch[r["rcept_no"]] = [i, f["d"], f["t"], f["by"]]
            if page >= j["total_page"]: break
            page += 1; time.sleep(.05)
    for i in fil: fil[i] = sorted({f["u"]: f for f in fil[i]}.values(), key=lambda f: f["u"], reverse=True)[:12]
    dump(KEEP, dict(at=int(time.time()), fil=fil, fil_n=len(ids), upto=str(today))); dump(OUT, dict(at=int(time.time()), since=since, n=len(ids), fil={i: x[:6] for i, x in fil.items() if x}))
    if S.paths.LOCAL: dump(ARCH, arch)                      # 접수번호가 열쇠라 중복되지 않고, 정정 공시는 별도 접수번호로 함께 남는다
    print(f"공시 요청 {n}회, 기간 {redo}~{today}, 최근 {DAYS}일 공시 있는 종목 {sum(bool(x) for x in fil.values())}" + (f", 보관 {len(arch)}건" if S.paths.LOCAL else ""))
def fins():
    today, ids, back = base(); old = load(KEEPF) or {k: v for k, v in load(KEEP).items() if k in ("fin", "fin_at", "n")}; grown = old.get("n", 0) < len(ids) * .95; fin, fin_at = old.get("fin", {}), old.get("fin_at", 0); full = True; none = old.get("none", [])
    if time.time() - fin_at > 20 * 3600 or not fin or grown:
        cs = sorted(back); raw = S.CACHE / "dart_rows.json"; box = {}; job = []; keep = ("fs_div", "sj_div", "account_nm", "thstrm_amount", "thstrm_add_amount")
        # 다 받은 (연도, 보고서, 묶음)을 done 에 적어 두고, 한 번에 BUDGET 초까지만 받는다. 남은 것은 다음 실행이 이어 받는다
        saved = json.loads(raw.read_text(encoding="utf-8")) if raw.exists() else {}; same = saved.get("cs") == cs; done = {tuple(x) for x in saved.get("done", [])} if same else set(); stop = time.time() + BUDGET
        if same: box = {tuple([*k.split("|")[:1], int(k.split("|")[1]), k.split("|")[2]]): [dict(zip(keep, r)) for r in v] for k, v in saved["box"].items()}
        term = [(y, rc) for y in (today.year - 2, today.year - 1, today.year) for rc, q in dart.Q if D.date(y, q * 3, 28) <= today]
        if same and saved.get("full"): done -= {x for x in done if x[:2] in term[-2:]}      # 지난 보고서는 보관본을 쓰고, 최근 두 개만 매일 다시 받는다
        job = [(y, rc, k) for y, rc in reversed(term) for k in range(0, len(cs), 90) if (y, rc, k) not in done]
        def pull(j):
            y, rc, k = j
            if time.time() > stop: return j, None
            err = ""
            for n in range(2):
                try: return j, dart.js("fnlttMultiAcnt.json", corp_code=",".join(cs[k:k + 90]), bsns_year=y, reprt_code=rc)
                except Exception as e: err = type(e).__name__; time.sleep(2)
            print("실적 묶음 실패", y, rc, k, err); return j, None
        pg = Progress("실적 묶음", len(term) * -(-len(cs) // 90)); pg.add("skip", len(done))
        with ThreadPoolExecutor(6) as ex:
            for (y, rc, k), rows in ex.map(pull, job):
                if rows is None: continue
                pg.add(); done.add((y, rc, k))
                for c in cs[k:k + 90]: box.pop((c, y, rc), None)
                for r in rows: box.setdefault((r["corp_code"], y, rc), []).append({z: r.get(z) for z in keep})
        full = all((y, rc, k) in done for y, rc in term for k in range(0, len(cs), 90)); print("실적 묶음", len(done), "/", len(term) * -(-len(cs) // 90))
        dump(raw, dict(cs=cs, full=full, done=sorted(done), box={"|".join(map(str, k)): [[r[z] for z in keep] for r in v] for k, v in box.items()}))
        mine = {}
        for k in box: mine.setdefault(k[0], []).append(k)
        one = dart.js; new = {}
        try:
            for c in cs:
                dart.js = lambda path, corp_code, bsns_year, reprt_code: box.get((corp_code, bsns_year, reprt_code), [])
                try: x = dart.quarters(c, today)[-9:]
                except Exception as e: print("실적 계산 실패", back[c], type(e).__name__); continue
                eq = None
                for (cc, y, rc), rows in sorted(((k, box[k]) for k in mine.get(c, [])), key=lambda z: (z[0][1], [a for a, _ in dart.Q].index(z[0][2])), reverse=True):
                    for fs in ("CFS", "OFS"):
                        r = next((r for r in rows if r["fs_div"] == fs and r["account_nm"].replace(" ", "") == "자본총계"), None)
                        if r and dart.amount(r["thstrm_amount"]): eq = [f"{y}-{dict(dart.Q)[rc]}Q", dart.amount(r["thstrm_amount"])]; break
                    if eq: break
                if x: new[back[c]] = dict(q=x, eq=eq)
        finally: dart.js = one
        if full and len(new) >= len(fin) * .8: fin, fin_at = new, int(time.time()); none = [back[c] for c in cs if back[c] not in new]      # 다 받았는데 없는 회사 = 보고서 미제출
        else: fin = {**{i: v for i, v in new.items()}, **{i: v for i, v in fin.items() if len(v["q"]) >= len(new.get(i, {"q": []})["q"])}}      # 받는 중에도 먼저 온 최신 분기부터 보여 준다
    dump(KEEPF, dict(fin=fin, fin_at=fin_at, none=none, n=len(ids) if full and fin_at > old.get("fin_at", 0) or not grown else old.get("n", 0))); dump(FIN, fin); dump(S.OUT / "dart_fin_meta.json", dict(at=int(time.time()), fin_at=fin_at, n=len(ids), have=len(fin), full=full, none=none))
    s = fin.get("005930.KS"); print(f"실적 {len(fin)}/{len(ids)}, 미제출 {len(none)}, 자본 {sum(bool(v['eq']) for v in fin.values())}, {'전부 확인' if full else '나머지는 다음 실행에 이어 받음'}, 삼성전자", s and (s["q"][-1], s["eq"]))
    return full
def main():
    if not os.getenv("DART_API_KEY"): return print("DART 키 없음, 건너뜀")
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"; err = None
    for f in dict(filings=[filings], fin=[fins]).get(mode, [filings, fins]):
        try: f()
        except Exception as e: err = e; print(f.__name__, "실패:", type(e).__name__, str(e)[:40] if isinstance(e, RuntimeError) else "")
    if err: raise SystemExit(1)
if __name__ == "__main__": main()
