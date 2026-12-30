"""공식 RSS에서 제목·링크만 수집해 분류한다. 본문은 저장하지 않는다."""
import paths
import json, re, time, html, pathlib, datetime as D, urllib.request as U, xml.etree.ElementTree as X
from email.utils import parsedate_to_datetime
from universe import FEEDS, TAGS, YAHOO
OUT = paths.OUT / "news.json"
STOCKS = {l[0]: l[1] for l in YAHOO if l[2] == "stock"}; ALIAS = {"161390.KS": "한국타이어"}
def when(s):
    try: t = parsedate_to_datetime(s)
    except Exception: t = D.datetime.strptime(s.strip(), "%Y-%m-%d %H:%M:%S")
    return int((t if t.tzinfo else t.replace(tzinfo=D.timezone(D.timedelta(hours=9)))).timestamp())
def main():
    old = json.loads(OUT.read_text(encoding="utf-8"))["items"] if OUT.exists() else []
    seen, items, bad = set(), [], []; now = int(time.time()); first = {n["u"]: n.get("f") or n["at"] for n in old}      # f: 처음 수집한 시각
    def push(n):
        k = re.sub(r"\W", "", n["t"])[:28]
        if n["u"] in seen: return
        if k in seen:                                            # 제목이 같은 전재 기사는 하나로 두고 매체만 덧붙인다
            m = next((x for x in items if re.sub(r"\W", "", x["t"])[:28] == k), None)
            if m and n["s"] != m["s"] and all(n["s"] != y[0] for y in m.get("x", [])): m.setdefault("x", []).append([n["s"], n["u"], n["at"]])
            return
        seen.update((k, n["u"])); n.setdefault("f", first.get(n["u"]) or now); items.append(n)
    for src, url in FEEDS:
        try:
            root = X.fromstring(U.urlopen(U.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            for i in root.iter("item"):
                t = html.unescape(i.findtext("title") or "").strip(); u = (i.findtext("link") or "").strip()
                if not t or not u.startswith("http") or re.match(r"\[(표|인사|부고|게시판|포토)", t) or re.search(r"고민이라면|스탁론", t): continue
                tags = [k for k, w in TAGS.items() if any(x in t for x in w)]; st = [k for k, n in STOCKS.items() if ALIAS.get(k, n) in t]
                if src == "미 연준" and not tags: tags = ["금리·연준"] if "monetary" in u else []
                if tags or st: push({"t": t, "u": u, "s": src, "at": when(i.findtext("pubDate")), "g": tags, "k": st})
        except Exception as e: bad.append(url); print("실패", url, e)
    for n in old:
        if not re.search(r"고민이라면|스탁론", n["t"]): push(n)
    cut = time.time() - 7 * 86400
    items = sorted((n for n in items if n["at"] > cut or (n["s"] == "미 연준" and n["at"] > cut - 21 * 86400)), key=lambda n: -n["at"])[:400]
    OUT.write_text(json.dumps({"at": int(time.time()), "failed": bad, "items": items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return items
if __name__ == "__main__":
    x = main(); print(len(x)); [print(n["s"], n["t"], n["g"], n["k"]) for n in x[:70]]
