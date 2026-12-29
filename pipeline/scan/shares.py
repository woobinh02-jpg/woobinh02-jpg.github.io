"""시가총액 추정에 쓰는 주식 수 → pipeline/data/shares.json {id: {n, d, src}}.  한국: DART 주식총수(보통주 발행주식 총수). 미국: SEC XBRL 표지의 유통주식수.
종류주식이 여러 개인 회사(알파벳, 버크셔 등)는 표지에 종류별로 나뉘어 있어 값이 없으면 비워 둔다."""
import io, json, os, sys, time, zipfile, re, pathlib, datetime as D, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
from . import source as S
OUT = S.ROOT / "pipeline/data/shares.json"
def load(): return json.loads(OUT.read_text()) if OUT.exists() else {}
def kr(ids):
    key = os.getenv("DART_API_KEY")
    if not key: return {}
    u = "https://opendart.fss.or.kr/api/"; z = zipfile.ZipFile(io.BytesIO(S.http(f"{u}corpCode.xml?crtfc_key={key}", t=90))); m = {c.findtext("stock_code").strip(): c.findtext("corp_code").strip() for c in X.fromstring(z.read(z.namelist()[0])).iter("list") if (c.findtext("stock_code") or "").strip()}; out = {}; y = D.date.today().year
    def one(i):
        for yy, rc in ((y, "11014"), (y, "11012"), (y, "11013"), (y - 1, "11011")):
            try: r = json.loads(S.http(f"{u}stockTotqySttus.json?crtfc_key={key}&corp_code={m[i[:6]]}&bsns_year={yy}&reprt_code={rc}"))
            except Exception: continue
            for x in r.get("list", []):
                n = re.sub(r"[^\d]", "", x.get("istc_totqy") or "")
                if x.get("se", "").replace(" ", "") in ("보통주", "의결권있는주식", "보통주식") and n: out[i] = dict(n=int(n), d=x.get("stlm_dt") or f"{yy}", src="DART 주식총수"); return
    with ThreadPoolExecutor(5) as ex: list(ex.map(one, [i for i in ids if i[:6] in m]))
    return out
def us(rows):
    out = {}; t = D.date.today(); q = [(t.year - (1 if (t.month - 1) // 3 + 1 - k <= 0 else 0), ((t.month - 1) // 3 - k) % 4 + 1) for k in range(4)]; cik = {}
    for r in rows: cik.setdefault(r["cik"], []).append(r["id"])
    for y, n in reversed(q):
        try: d = json.loads(S.http(f"https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{y}Q{n}I.json", ua="ThesisDesk research woobinh02-jpg@users.noreply.github.com", t=90))
        except Exception as e: print("SEC", y, n, type(e).__name__, str(e)[:60]); continue
        for x in d["data"]:
            if len(cik.get(x["cik"], [])) == 1 and x["val"] > 1e6: out[cik[x["cik"]][0]] = dict(n=int(x["val"]), d=x["end"], src="SEC XBRL")
    return out
def main():
    old = load(); age = (time.time() - max([time.mktime(time.strptime(v["at"], "%Y-%m-%d")) for v in old.values()], default=0)) / 86400
    if old and age < 7 and "-f" not in sys.argv: return print("주식 수는 최근 7일 안에 갱신됨", len(old))
    new = {}
    for f, a in ((kr, [r["id"] for r in S.universe("KR")[0]]), (us, S.universe("US")[0])):
        try: new |= f(a)
        except Exception as e: print("주식 수 실패", f.__name__, type(e).__name__)
    for v in new.values(): v["at"] = str(D.date.today())
    if new: OUT.parent.mkdir(exist_ok=True); OUT.write_text(json.dumps(dict(sorted((old | new).items())), ensure_ascii=False, indent=0))
    print("주식 수", len(new), "한국", sum(k.endswith((".KS", ".KQ")) for k in new))
if __name__ == "__main__": main()
