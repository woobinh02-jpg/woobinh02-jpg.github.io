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
    try:                                                            # 미국 관보: 관세·수출통제·반덤핑 원문. 제목에 정책 낱말이 있을 때만
        q = "https://www.federalregister.gov/api/v1/documents.json?per_page=60&order=newest&conditions%5Bterm%5D=" + "%28tariff+%7C+%22export+controls%22+%7C+%22Section+232%22+%7C+%22Section+301%22+%7C+Korea%29" + "&conditions%5Bpublication_date%5D%5Bgte%5D=" + time.strftime("%Y-%m-%d", time.gmtime(time.time() - 7 * 86400)) + "".join(f"&fields%5B%5D={f}" for f in ("title", "publication_date", "html_url"))
        for d in json.loads(U.urlopen(U.Request(q, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()).get("results", []):
            t = d["title"]
            if not re.search(r"tariff|duties|export control|entity list|Section (232|301)|onshoring|(Korea.*(dumping|countervailing)|(dumping|countervailing).*Korea)", t, re.I): continue
            g = [k for k, w in dict(반도체=r"semiconductor|integrated circuit|polysilicon|export control|entity list", 자동차=r"automobile|vehicle|auto parts|tire", 철강=r"steel|aluminum|copper", **{"태양광·에너지": r"solar|polysilicon|photovoltaic", "2차전지": r"batter|lithium|graphite", "바이오": r"pharmaceutical|drug"}).items() if re.search(w, t, re.I)]
            push({"t": t[:180], "u": d["html_url"], "s": "미국 관보", "at": when(time.strftime("%a, %d %b %Y 13:45:00 GMT", time.strptime(d["publication_date"], "%Y-%m-%d"))), "g": g or ["지정학·유가"], "k": []})
    except Exception as e: bad.append("federalregister"); print("실패", "미국 관보", type(e).__name__)
    for src, url in FEEDS:
        try:
            root = X.fromstring(U.urlopen(U.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            for i in root.iter("item"):
                t = html.unescape(i.findtext("title") or "").strip(); u = (i.findtext("link") or "").strip()
                if not t or not u.startswith("http") or re.match(r"\[(표|인사|부고|게시판|포토)", t) or re.search(r"고민이라면|스탁론", t): continue
                tags = [k for k, w in TAGS.items() if any(x in t for x in w)]; st = [k for k, n in STOCKS.items() if ALIAS.get(k, n) in t]
                if src == "미 연준" and not tags: tags = ["금리·연준"] if "monetary" in u else []
                if src == "한국은행": tags = tags or ["금리·연준"]; t = re.sub(r"^\[보도자료\]\s*", "", t)
                if src == "미 FDA": tags = ["바이오"] if re.search(r"approv|authoriz|clinical trial|GLP|biosimilar", t, re.I) else []
                if src == "엔비디아": tags = ["반도체"] if not re.search(r"\?|game|geforce", t, re.I) else []
                if tags or st: push({"t": t, "u": u, "s": src, "at": when(i.findtext("pubDate")), "g": tags, "k": st})
        except Exception as e: bad.append(url); print("실패", url, e)
    for n in old:
        if not re.search(r"고민이라면|스탁론", n["t"]): push(n)
    cut = time.time() - 7 * 86400
    items = sorted((n for n in items if n["at"] > cut or (n["s"] in ("미 연준", "한국은행", "미 FDA", "엔비디아", "미국 관보") and n["at"] > cut - 21 * 86400)), key=lambda n: -n["at"])[:400]
    OUT.write_text(json.dumps({"at": int(time.time()), "failed": bad, "items": items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return items
if __name__ == "__main__":
    x = main(); print(len(x)); [print(n["s"], n["t"], n["g"], n["k"]) for n in x[:70]]
