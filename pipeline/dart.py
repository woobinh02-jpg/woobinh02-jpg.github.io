"""관심종목 공시와 분기 실적(금융감독원 DART) → web/data/dart.json. 인증키는 환경변수 DART_API_KEY."""
import paths
import json, os, io, re, time, zipfile, pathlib, datetime as D, urllib.request as U, urllib.parse as P, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
from universe import YAHOO
OUT = paths.OUT / "dart.json"
KEY = os.getenv("DART_API_KEY")
_o, _r = (os.getenv("GITHUB_REPOSITORY") or "woobinh02-jpg/woobinh02-jpg.github.io").lower().split("/")
LIVE = f"https://{_o}.github.io/" + ("" if _r == f"{_o}.github.io" else _r + "/") + "data/dart.json"      # 직전 배포본을 재사용해 하루 한 번만 실적을 새로 받는다
NOISE = "소유상황보고서"
Q = [("11013", 1), ("11012", 2), ("11014", 3), ("11011", 4)]
def api(path, **a): return U.urlopen(f"https://opendart.fss.or.kr/api/{path}?" + P.urlencode(dict(crtfc_key=KEY, **a)), timeout=40).read()
def js(path, **a):
    j = json.loads(api(path, **a))
    if j["status"] == "013": return []                       # 조회된 자료 없음
    if j["status"] != "000": raise RuntimeError("DART " + j["status"])
    return j["list"]
def amount(s):
    s = (s or "").replace(",", "").strip(); return int(s) if re.fullmatch(r"-?\d+", s) else None
def pick(rows, words):
    for fs in ("CFS", "OFS"):                                 # 연결 우선, 없으면 별도
        for r in rows:
            if r["fs_div"] == fs and r["sj_div"] in ("IS", "CIS") and any(r["account_nm"].replace(" ", "").startswith(w) for w in words): return r
def quarters(corp, today):
    """분기별 금액. 보고서에 적힌 3개월 금액을 쓰고, 없으면 누적 금액의 차이로 구한다. 4분기는 연간에서 3분기 누적을 뺀 값"""
    out = []
    for y in (today.year - 2, today.year - 1, today.year):
        cum = {k: {0: 0} for k in ("rev", "op", "net")}
        for code, q in Q:
            if D.date(y, q * 3, 28) > today: break
            rows = js("fnlttSinglAcnt.json", corp_code=corp, bsns_year=y, reprt_code=code)
            if not rows: continue
            rec = {"q": f"{y}-{q}Q"}
            for k, w in (("rev", ("매출액", "영업수익", "수익(매출액)")), ("op", ("영업이익", "영업손실")), ("net", ("당기순이익", "당기순손실", "분기순이익", "반기순이익"))):
                r = pick(rows, w); a = amount(r["thstrm_amount"]) if r else None; add = amount(r.get("thstrm_add_amount")) if r else None
                total = a if q in (1, 4) else add
                if total is not None: cum[k][q] = total
                d = cum[k][q] - cum[k][q - 1] if q in cum[k] and q - 1 in cum[k] else None
                v = a if q < 4 and a is not None else d
                if q in (2, 3) and a is not None and d is not None and abs(d - a) > max(abs(a) * .01, 1e8): print("참고: 누적 차이와 다름(과거 분기 재작성 가능)", corp, rec["q"], k, a, d)
                rec[k] = v
            if any(rec[k] is not None for k in ("rev", "op", "net")): out.append(rec)
    return out[-9:]
def main():
    if not KEY:
        OUT.write_text(json.dumps(dict(on=False, corps={})), encoding="utf-8"); print("DART 키 없음"); return
    try: old = json.loads(OUT.read_text(encoding="utf-8")) if paths.LOCAL and OUT.exists() else json.loads(U.urlopen(LIVE, timeout=30).read())
    except Exception: old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if old.get("ver") != 3: old = {}
    prev, code = old.get("corps", {}), old.get("code", {})
    want = {l[0].split(".")[0]: l[0] for l in YAHOO if l[2] == "stock" and l[3] == "KR"}
    if set(want.values()) - set(code):
        for c in X.fromstring(zipfile.ZipFile(io.BytesIO(api("corpCode.xml"))).read("CORPCODE.xml")).iter("list"):
            s = (c.findtext("stock_code") or "").strip()
            if s in want: code[want[s]] = c.findtext("corp_code").strip()
    today, now = D.date.today(), int(time.time())
    def one(t):
        p = prev.get(t, {})
        try:
            f = [dict(d=f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:]}", t=re.sub(r"\s+", " ", r["report_nm"]).strip(), by=r["flr_nm"], u="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + r["rcept_no"])
                 for r in js("list.json", corp_code=code[t], bgn_de=(today - D.timedelta(days=90)).strftime("%Y%m%d"), page_count=100)]
            fresh = p.get("fin") and now - p.get("fin_at", 0) < 20 * 3600
            return t, dict(filings=[x for x in f if NOISE not in x["t"]][:30], insider=sum(NOISE in x["t"] for x in f), fin=p["fin"] if fresh else quarters(code[t], today), fin_at=p["fin_at"] if fresh else now)
        except Exception as e:
            print("실패", t, type(e).__name__); return t, p or dict(filings=[], insider=0, fin=[], fin_at=0)
    with ThreadPoolExecutor(6) as ex: res = dict(ex.map(one, [t for t in want.values() if t in code]))
    OUT.write_text(json.dumps(dict(on=True, ver=3, at=now, code=code, corps=res), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"); print({k: (len(v["filings"]), v.get("insider"), len(v["fin"])) for k, v in res.items()})
if __name__ == "__main__": main()
