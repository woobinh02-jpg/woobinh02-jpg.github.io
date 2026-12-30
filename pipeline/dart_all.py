"""탐색 종목군(국내) 전체의 최근 공시와 분기 실적 → web/data/dart_all.json. 인증키는 환경변수 DART_API_KEY.
실적은 '다중회사 주요계정'으로 한 번에 100개 회사씩 받아 20시간마다, 공시는 날짜별 전체 목록에서 골라 매번 갱신한다."""
import datetime as D, io, json, os, pathlib, re, time, zipfile, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
import dart
from scan import source as S
OUT, FIN = S.ROOT / "web/data/dart_all.json", S.ROOT / "web/data/dart_fin.json"; KEEP = S.CACHE / "dart_all.json"; DAYS = 14; BUDGET = 300
def main():
    if not os.getenv("DART_API_KEY"): return print("DART 키 없음, 건너뜀")
    old = json.loads(KEEP.read_text()) if KEEP.exists() else {}; today = D.datetime.now(D.timezone(D.timedelta(hours=9))).date(); ids = {r["id"][:6]: r["id"] for r in S.universe("KR")[0]}
    code = old.get("code") or {}; grown = old.get("n", 0) < len(ids) * .95      # 종목군이 넓어지면 공시와 실적을 처음부터 다시 받는다
    if len(code) < len(ids) * .9:
        z = zipfile.ZipFile(io.BytesIO(dart.api("corpCode.xml"))); code = {(c.findtext("stock_code") or "").strip(): c.findtext("corp_code").strip() for c in X.fromstring(z.read(z.namelist()[0])).iter("list") if (c.findtext("stock_code") or "").strip() in ids}
    back = {v: ids[k] for k, v in code.items()}; fil = {}; since = str(today - D.timedelta(days=DAYS)); redo = today - D.timedelta(days=2 if old.get("fil") and old.get("fil_n", 0) >= len(ids) * .95 else DAYS)
    for i, x in old.get("fil", {}).items(): fil[i] = [f for f in x if since <= f["d"] < str(redo)]
    n = 0
    for cls in "YK":
        page = 1
        while page <= 60:
            j = json.loads(dart.api("list.json", bgn_de=redo.strftime("%Y%m%d"), end_de=today.strftime("%Y%m%d"), corp_cls=cls, page_no=page, page_count=100)); n += 1
            if j["status"] == "013": break
            if j["status"] != "000": raise RuntimeError("DART " + j["status"])
            for r in j["list"]:
                i = back.get(r["corp_code"])
                if i and dart.NOISE not in r["report_nm"]: fil.setdefault(i, []).append(dict(d=f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:]}", t=re.sub(r"\s+", " ", r["report_nm"]).strip(), u="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + r["rcept_no"], by=r["flr_nm"]))
            if page >= j["total_page"]: break
            page += 1; time.sleep(.05)
    for i in fil: fil[i] = sorted({f["u"]: f for f in fil[i]}.values(), key=lambda f: f["u"], reverse=True)[:12]
    fin, fin_at = old.get("fin", {}), old.get("fin_at", 0)
    if time.time() - fin_at > 20 * 3600 or not fin or grown:
        cs = sorted(back); raw = S.CACHE / "dart_rows.json"; box = {}; job = []; keep = ("fs_div", "sj_div", "account_nm", "thstrm_amount", "thstrm_add_amount")
        # 다 받은 (연도, 보고서, 묶음)을 done 에 적어 두고, 한 번에 BUDGET 초까지만 받는다. 남은 것은 다음 실행이 이어 받는다
        saved = json.loads(raw.read_text()) if raw.exists() else {}; same = saved.get("cs") == cs; done = {tuple(x) for x in saved.get("done", [])} if same else set(); stop = time.time() + BUDGET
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
        with ThreadPoolExecutor(6) as ex:
            for (y, rc, k), rows in ex.map(pull, job):
                if rows is None: continue
                done.add((y, rc, k))
                for c in cs[k:k + 90]: box.pop((c, y, rc), None)
                for r in rows: box.setdefault((r["corp_code"], y, rc), []).append({z: r.get(z) for z in keep})
        full = all((y, rc, k) in done for y, rc in term for k in range(0, len(cs), 90)); print("실적 묶음", len(done), "/", len(term) * -(-len(cs) // 90))
        raw.write_text(json.dumps(dict(cs=cs, full=full, done=sorted(done), box={"|".join(map(str, k)): [[r[z] for z in keep] for r in v] for k, v in box.items()}), ensure_ascii=False, separators=(",", ":")))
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
        if full and len(new) >= len(fin) * .8: fin, fin_at = new, int(time.time())
    res = dict(at=int(time.time()), fin_at=fin_at, fil=fil, fin=fin); KEEP.parent.mkdir(exist_ok=True); KEEP.write_text(json.dumps(dict(res, code=code, n=len(ids) if fin_at > old.get("fin_at", 0) or not grown else old.get("n", 0), fil_n=len(ids)), ensure_ascii=False)); FIN.write_text(json.dumps(fin, ensure_ascii=False, separators=(",", ":"))); OUT.write_text(json.dumps(dict(at=res["at"], fil={i: x[:6] for i, x in fil.items()}), ensure_ascii=False, separators=(",", ":")))
    s = fin.get("005930.KS"); print(f"공시 요청 {n}회, 공시 있는 종목 {len(fil)}, 실적 {len(fin)}/{len(ids)}, 자본 {sum(bool(v['eq']) for v in fin.values())}, 삼성전자", s and (s["q"][-1], s["eq"]))
if __name__ == "__main__": main()
