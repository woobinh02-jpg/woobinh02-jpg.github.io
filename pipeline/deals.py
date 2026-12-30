"""단일판매ㆍ공급계약 공시의 원문에서 금액·상대방·기간·매출 대비 비중만 뽑는다(DART document.xml). 원문 전체는 저장하지 않는다. 한 번 읽은 공시는 다시 받지 않는다."""
import paths
import html, io, json, os, re, time, zipfile
import dart
from progress import Progress
OUT, KEEP = paths.OUT / "deals.json", paths.CACHE / "deals.json"; BUDGET = int(os.getenv("TD_DEAL_N") or 90)
def text(b):
    z = zipfile.ZipFile(io.BytesIO(b)); raw = z.read(sorted(z.namelist(), key=len)[0])
    for e in ("utf-8", "cp949", "utf-16"):
        try: s = raw.decode(e); break
        except UnicodeError: s = raw.decode("utf-8", "replace")
    return flat(s)
def flat(s):
    """표를 '칸|칸' 한 줄로 편다"""
    s = re.sub(r"<(style|script).*?</\1>", "", s, flags=re.S | re.I); s = re.sub(r"</(t[dheu]|p|div|span)>", "|", s, flags=re.I); s = html.unescape(re.sub(r"<[^>]+>", "", s)); s = re.sub(r"[\s\xa0]+", " ", s); return re.sub(r"(\s*\|\s*)+", "|", s)
def parse(s):
    """정정 공시는 앞쪽에 정정 전·후 표가 있으므로 마지막 '계약내역'부터 읽는다"""
    k = [m.start() for m in re.finditer(r"2\s*\.\s*계약\s*내역", s)]
    if not k: return None
    a = s[k[-1]:]; h = s[:k[-1]]; num = lambda t: int(t.replace(",", "")) if t and re.fullmatch(r"[\d,]+", t) else None
    def after(p, t=a, v=r"([^|]*)"): m = re.search(p + r"\s*\|" + v, t); return m[1].strip() if m else None
    o = {}; amt = num(after(r"계약금액\s*총액\s*\(원\)")) or num(after(r"확정\s*계약금액")) or num(after(r"계약금액\s*\(원\)")); o["amt"] = amt; c = num(after(r"조건부\s*계약금액")); o["cond"] = 1 if c else 0
    o["rev"] = num(after(r"최근\s*매출액\s*\(원\)")); p = after(r"매출액\s*대비\s*\(%\)"); o["pct"] = float(p.replace(",", "")) if p and re.fullmatch(r"[\d,.]+", p) and p != "." else None
    cp = after(r"3\s*\.\s*계약\s*상대방?"); o["cp"] = None if cp in ("-", "", None) else cp[:60]
    m = re.search(r"계약\s*기간\s*\|\s*시작일\s*\|\s*([\d-]{10})\s*\|\s*종료일\s*\|\s*([\d-]{10})", a); o["s"], o["e"] = (m[1], m[2]) if m else (None, None); o["sign"] = after(r"계약\s*\(수주\)\s*일자", v=r"\s*(\d{4}-\d\d-\d\d)")
    n = re.findall(r"체결계약명\s*\|([^|]+)", h) or re.findall(r"1\s*\.\s*판매[ㆍ·‧・]\s*공급계약\s*내용\s*\|([^|]+)", h); o["name"] = n[-1].strip()[:80] if n else None
    if o["amt"] and o["rev"] and o["pct"] is not None and abs(o["amt"] / o["rev"] * 100 - o["pct"]) > max(1, o["pct"] * .05): o["chk"] = 1      # 금액÷매출액이 적힌 비율과 다르면 표시
    o["hold"] = after(r"유보기한", v=r"\s*(\d{4}-\d\d-\d\d)")
    return o if o["amt"] or o["name"] else None
def main():
    old = json.loads(KEEP.read_text(encoding="utf-8")) if KEEP.exists() else {}; f = paths.OUT / "dart_all.json"; put = lambda p, o: (p.with_name(p.name + ".tmp").write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"), paths.swap(p.with_name(p.name + ".tmp"), p))
    if not f.exists(): return print("공시 목록이 아직 없습니다")
    L = sorted({x["u"].split("=")[-1] for v in json.loads(f.read_text(encoding="utf-8"))["fil"].values() for x in v if "공급계약" in x["t"]}, reverse=True); todo = [n for n in L if n not in old or old[n].get("err", 0) and old[n]["err"] < 3]
    if dart.KEY and todo:
        pg = Progress("계약 공시 원문", len(todo)); t0 = time.time()
        for n in todo[:BUDGET]:
            try: x = parse(text(dart.api("document.xml", rcept_no=n))); old[n] = x or dict(none=1)
            except Exception as e: old[n] = dict(err=old.get(n, {}).get("err", 0) + 1); print("원문 실패", n, type(e).__name__)
            pg.add(); time.sleep(.1)
            if time.time() - t0 > 240: break
        put(KEEP, dict(sorted(old.items())[-3000:]))
    good = {n: old[n] for n in L if old.get(n, {}).get("name") or old.get(n, {}).get("amt")}; put(OUT, dict(at=int(time.time()), n=len(L), k=good)); print("계약 공시", len(L), "읽음", len(good), "형식이 달라 못 읽음", sum(bool(old.get(n, {}).get("none")) for n in L), "실패", sum(bool(old.get(n, {}).get("err")) for n in L), "남음", max(0, len(todo) - BUDGET), "비율 확인 필요", sum(bool(x.get("chk")) for x in good.values()))
if __name__ == "__main__": main()
