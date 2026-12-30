"""시가총액 추정에 쓰는 주식 수 → pipeline/data/shares.json {id: {n, d, src}}.  한국: DART 주식총수(보통주 발행주식 총수). 미국: SEC XBRL 표지의 유통주식수.
종류주식이 여러 개인 회사(알파벳, 버크셔 등)는 표지에 종류별로 나뉘어 있어 값이 없으면 비워 둔다."""
import io, json, os, sys, time, zipfile, re, pathlib, datetime as D, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
from . import source as S
OUT = S.STATE / "shares.json"
def load(): return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
def kr(ids):
    key = os.getenv("DART_API_KEY")
    if not key: return {}
    u = "https://opendart.fss.or.kr/api/"; z = zipfile.ZipFile(io.BytesIO(S.http(f"{u}corpCode.xml?crtfc_key={key}", t=90))); m = {c.findtext("stock_code").strip(): c.findtext("corp_code").strip() for c in X.fromstring(z.read(z.namelist()[0])).iter("list") if (c.findtext("stock_code") or "").strip()}; out = {}; y = D.date.today().year
    pg = S.progress.Progress("주식 수", sum(i[:6] in m for i in ids))
    def one(i):
        pg.add()
        for yy, rc in ((y, "11014"), (y, "11012"), (y, "11013"), (y - 1, "11011")):
            try: r = json.loads(S.http(f"{u}stockTotqySttus.json?crtfc_key={key}&corp_code={m[i[:6]]}&bsns_year={yy}&reprt_code={rc}"))
            except Exception: continue
            rows = [(re.sub(r"\s", "", x.get("se") or ""), re.sub(r"[^\d]", "", x.get("istc_totqy") or "")) for x in r.get("list", [])]; rows = [(a, int(n)) for a, n in rows if n and int(n) > 0]
            pick = [n for a, n in rows if "보통" in a or a.startswith("의결권있는")] or ([n for a, n in rows if a == "합계"] if not any("우선" in a or "종류" in a for a, _ in rows) else [])
            if pick: out[i] = dict(n=pick[0], d=(r["list"][0].get("stlm_dt") or f"{yy}"), src="DART 주식총수"); return
            if rows: print("주식 종류 이름 확인 필요", i, yy, rc, [a for a, _ in rows][:6])
    with ThreadPoolExecutor(5) as ex: list(ex.map(one, [i for i in ids if i[:6] in m]))
    return out
def us(rows):
    if not rows: return {}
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
    ids = [r["id"] for r in S.universe("KR")[0]]; miss = [i for i in ids if i not in old]
    if old and age < 7 and not miss and "-f" not in sys.argv: return print("주식 수는 최근 7일 안에 갱신됨", len(old))
    new = {}; full = not old or age >= 7 or "-f" in sys.argv
    for f, a in ((kr, ids if full else miss), (us, S.universe("US")[0] if full else [])):
        try: new |= f(a)
        except Exception as e: print("주식 수 실패", f.__name__, type(e).__name__)
    if os.getenv("DART_API_KEY"):
        for i in ids if full else miss: new.setdefault(i, old.get(i) if (old.get(i) or {}).get("n") else dict(n=None))      # 보고서가 없는 회사는 다음 주에 다시 확인
    for v in new.values(): v["at"] = str(D.date.today())
    if new: OUT.parent.mkdir(exist_ok=True); OUT.write_text(json.dumps(dict(sorted((old | new).items())), ensure_ascii=False, indent=0), encoding="utf-8")
    print("주식 수", sum(bool(v.get("n")) for v in new.values()), "한국", sum(k.endswith((".KS", ".KQ")) for k in new))
if __name__ == "__main__": main()
