"""국내 상장사 전체 목록 → pipeline/data/listed.json {종목코드: {n 이름, m Y(코스피)/K(코스닥)/-(상장 아님), i 업종코드(KSIC)}}.
출처: DART 고유번호 파일과 기업개황. 새 회사는 바로, 기존 회사는 60일마다 나눠서 다시 확인한다. 우선주·ETF·코넥스는 들어가지 않는다."""
import io, json, os, pathlib, time, zipfile, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
import dart, paths, progress
OUT = paths.STATE / "listed.json"
def main(limit=4500):
    if not os.getenv("DART_API_KEY"): return print("DART 키 없음, 건너뜀")
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}; now = int(time.time() / 86400)
    if old and max(v["t"] for v in old.values()) == now: return print("상장사 목록은 오늘 확인함", sum(v["m"] in "YK" for v in old.values()))
    z = zipfile.ZipFile(io.BytesIO(dart.api("corpCode.xml"))); code = {}
    for c in X.fromstring(z.read(z.namelist()[0])).iter("list"):
        s = (c.findtext("stock_code") or "").strip()
        if len(s) == 6: code[s] = (c.findtext("corp_code").strip(), c.findtext("corp_name").strip())
    todo = sorted((c for c in code if c not in old or now - old[c]["t"] >= 60), key=lambda c: old.get(c, {}).get("t", 0))[:limit if len(old) < 1000 else 150]; bad = []
    pg = progress.Progress("상장사 확인", len(todo))
    def one(c):
        for k in range(3):
            try:
                j = json.loads(dart.api("company.json", corp_code=code[c][0]))
                if j.get("status") != "000": raise RuntimeError(j.get("status"))
                pg.add(); return c, dict(n=(j.get("stock_name") or code[c][1]).strip(), m=j["corp_cls"] if j["corp_cls"] in "YK" else "-", i=j.get("induty_code") or "", t=now)
            except Exception as e: err = str(e) if isinstance(e, RuntimeError) else type(e).__name__; time.sleep(1 + 2 * k)
        bad.append(err); pg.add("fail"); return c, None
    with ThreadPoolExecutor(5) as ex: new = {c: v for c, v in ex.map(one, todo) if v}
    res = {c: v for c, v in (old | new).items() if c in code}
    if res: OUT.write_text(json.dumps(dict(sorted(res.items())), ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"'), encoding="utf-8")
    print("DART 종목코드", len(code), "확인", len(new), "실패", len(bad), bad[:3], "상장", {m: sum(v["m"] == m for v in res.values()) for m in "YK-"})
if __name__ == "__main__": main()
