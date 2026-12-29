"""관심종목 공시와 분기 실적(금융감독원 DART) → web/data/dart.json. 인증키는 환경변수 DART_API_KEY."""
import json, os, io, re, time, zipfile, pathlib, datetime as D, urllib.request as U, urllib.parse as P, xml.etree.ElementTree as X
from universe import YAHOO
OUT = pathlib.Path(__file__).parent.parent / "web/data/dart.json"
KEY = os.getenv("DART_API_KEY")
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
    """분기별 금액. 1~3분기는 3개월 금액, 4분기는 연간에서 3분기 누적을 뺀 값"""
    out = []
    for y in (today.year - 2, today.year - 1, today.year):
        cum = {}
        for code, q in Q:
            if D.date(y, q * 3, 28) > today: break
            rows = js("fnlttSinglAcnt.json", corp_code=corp, bsns_year=y, reprt_code=code); time.sleep(.05)
            if not rows: continue
            rec = {"q": f"{y}-{q}Q"}
            for k, w in (("rev", ("매출액", "영업수익", "수익(매출액)")), ("op", ("영업이익", "영업손실")), ("net", ("당기순이익", "당기순손실", "분기순이익", "반기순이익"))):
                r = pick(rows, w); a = amount(r["thstrm_amount"]) if r else None; add = amount(r.get("thstrm_add_amount")) if r else None
                if q == 4: a = a - cum[k] if a is not None and cum.get(k) is not None else None
                elif q == 3: cum[k] = add
                rec[k] = a
            if any(rec[k] is not None for k in ("rev", "op", "net")): out.append(rec)
    return out[-9:]
def main():
    if not KEY:
        OUT.write_text(json.dumps(dict(on=False, corps={}))); print("DART 키 없음"); return
    old = json.loads(OUT.read_text()).get("corps", {}) if OUT.exists() else {}
    want = {l[0].split(".")[0]: l[0] for l in YAHOO if l[2] == "stock" and l[3] == "KR"}; code = {}
    for c in X.fromstring(zipfile.ZipFile(io.BytesIO(api("corpCode.xml"))).read("CORPCODE.xml")).iter("list"):
        s = (c.findtext("stock_code") or "").strip()
        if s in want: code[want[s]] = c.findtext("corp_code").strip()
    today = D.date.today(); res = {}
    for t, corp in code.items():
        try:
            f = [dict(d=f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:]}", t=r["report_nm"].strip(), by=r["flr_nm"], u="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + r["rcept_no"])
                 for r in js("list.json", corp_code=corp, bgn_de=(today - D.timedelta(days=90)).strftime("%Y%m%d"), page_count=30)]
            res[t] = dict(filings=f, fin=quarters(corp, today))
        except Exception as e:
            print("실패", t, type(e).__name__); res[t] = old.get(t, dict(filings=[], fin=[]))
    OUT.write_text(json.dumps(dict(on=True, at=int(time.time()), corps=res), ensure_ascii=False, separators=(",", ":"))); print({k: (len(v["filings"]), len(v["fin"])) for k, v in res.items()})
if __name__ == "__main__": main()
