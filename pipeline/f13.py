"""미국 13F 보고 내역(SEC EDGAR) → f13.json. 분기 말 보유분과 접수일을 나눠 적는다. 수량 변화와 평가액 변화는 따로 본다.
공매도, 정확한 매수일과 단가, 분기 말 이후의 보유는 이 보고서로 알 수 없다."""
import paths
import datetime as D, json, os, re, time, xml.etree.ElementTree as X
from scan import source as S
UA = "ThesisDesk research " + (os.getenv("TD_SEC_CONTACT") or "woobinh02-jpg@users.noreply.github.com"); OUT, KEEP = paths.OUT / "f13.json", paths.CACHE / "f13.json"
# (CIK, 기관, 함께 거론되는 투자자, 이름 확인용 낱말). 기관의 보고이며 투자자 개인의 계좌가 아니다
WHO = [(1067983, "버크셔 해서웨이", "워런 버핏", "BERKSHIRE"), (1536411, "듀케인 패밀리 오피스", "스탠리 드러켄밀러", "DUQUESNE"), (1510387, "고담 에셋 매니지먼트", "조엘 그린블라트", "GOTHAM"), (1061768, "바우포스트 그룹", "세스 클라먼", "BAUPOST"), (949509, "오크트리 캐피털", "하워드 막스", "OAKTREE"), (1029160, "소로스 펀드 매니지먼트", "조지 소로스", "SOROS"), (1350694, "브리지워터 어소시에이츠", "레이 달리오가 세운 회사", "BRIDGEWATER"), (1037389, "르네상스 테크놀로지스", "제임스 사이먼스가 세운 회사", "RENAISSANCE")]
def get(u): time.sleep(.15); return S.http(u, ua=UA, t=60)
def tag(e): return e.tag.split("}")[-1]
def table(b):
    """정보표 → {(cusip, 종류, 옵션): [이름, 평가액, 수량, 단위]}. 같은 증권이 운용자별로 나뉜 줄은 더한다"""
    o = {}
    for t in X.fromstring(b).iter():
        if tag(t) != "infoTable": continue
        v = {tag(e): (e.text or "").strip() for e in t.iter()}; k = "|".join((v.get("cusip", "").upper(), v.get("putCall", "") or "")); q = float(v.get("sshPrnamt") or 0); a = float(v.get("value") or 0); r = o.setdefault(k, [v.get("nameOfIssuer", ""), 0., 0., v.get("sshPrnamtType", "SH"), v.get("titleOfClass", "")]); r[1] += a; r[2] += q
    return o
def merge(fs):
    """원보고와 정정 보고를 접수 순서대로 합친다. RESTATEMENT 는 통째로 바꾸고 NEW HOLDINGS 는 더한다"""
    cur = {}; note = []
    for f in sorted(fs, key=lambda f: (f["filed"], f["no"])):
        if not f["amend"] or f["amend"] == "RESTATEMENT": cur = dict(f["t"])
        else: cur = cur | f["t"]
        if f["amend"]: note.append(f"{f['filed']} 정정({'전체 다시 제출' if f['amend'] == 'RESTATEMENT' else '누락분 추가'})")
    return cur, note
SPLIT = [2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 50, 1.5, 1.25]
def split(q0, v0, q1, v1):
    """수량 배수와 단가 배수가 정확히 맞물리면 분할·병합으로 본다"""
    if min(q0, v0, q1, v1) <= 0: return None
    a = q1 / q0; p = (v1 / q1) / (v0 / q0)
    for s in SPLIT:
        for k in (s, 1 / s):
            if abs(a / k - 1) < .005 and abs(p * k - 1) < .35: return k
    return None
def compare(a, b, big=400):
    """이전(a) → 이번(b). 평가액이 아니라 수량으로 신규·확대·축소·이탈을 정한다. 식별번호만 바뀐 것으로 보이면 이탈·신규로 나누지 않는다"""
    tot = sum(x[1] for x in b.values()) or 1; o = []; gone = {k: v for k, v in a.items() if k not in b}
    for k, (n, v, q, u, cl) in b.items():
        p = a.get(k); st = "신규"; ch = None; no = None
        if not p:
            m = next((g for g, w in gone.items() if g.split("|")[1] == k.split("|")[1] and w[0][:14] == n[:14] and w[4] == cl and .5 <= q / (w[2] or 1) <= 2), None)
            if m: p = gone.pop(m); no = "식별번호(CUSIP)가 바뀐 것으로 보임"
        if p:
            s = split(p[2], p[1], q, v); base = p[2] * (s or 1); ch = (q / base - 1) * 100 if base else None; st = "유지" if ch is None or abs(ch) < .5 else "확대" if ch > 0 else "축소"
            if s and abs(q / p[2] / s - 1) < .005: no = f"{'분할' if s > 1 else '병합'} {s if s > 1 else 1 / s:g}대 1로 보여 수량을 맞춰 비교"
        o.append([k.split("|")[0], n, k.split("|")[1], round(v), round(q), round(v / tot * 100, 2), st, None if ch is None else round(ch, 1), None if not p else round(v - p[1]), no, u])
    o.sort(key=lambda r: -r[3]); out = [[k.split("|")[0], v[0], k.split("|")[1], round(v[1]), round(v[2])] for k, v in sorted(gone.items(), key=lambda x: -x[1][1])]; return dict(rows=o[:big], n=len(o), tot=round(tot), out=out[:120], nout=len(out), cnt={s: sum(r[6] == s for r in o) for s in ("신규", "확대", "축소", "유지")})
def names():
    norm = lambda n: re.sub(r"\b(INC|CORP|CO|COS|LTD|PLC|NEW|DEL|CL [A-C]|COM|THE|HLDGS?|HOLDINGS?|GROUP|COMPANIES|COMPANY|CORPORATION|INCORPORATED|CLASS [A-C])\b|[^A-Z0-9 ]", "", n.upper().replace("&", " ")).split()
    ids = {str(r["cik"]): r["id"] for r in S.universe("US")[0]}; m = {}
    try:
        for x in json.loads(get("https://www.sec.gov/files/company_tickers.json")).values():
            if str(x["cik_str"]) in ids: m.setdefault(" ".join(norm(x["title"]))[:16], ids[str(x["cik_str"])])
    except Exception as e: print("종목 이름표 실패", type(e).__name__)
    return lambda n: m.get(" ".join(norm(n))[:16])
def one(cik, nm, who, word, K):
    s = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    if word not in s["name"].upper(): raise ValueError("CIK 이름 불일치 " + s["name"][:40])
    r = s["filings"]["recent"]; L = [dict(form=r["form"][i], per=r["reportDate"][i], filed=r["filingDate"][i], no=r["accessionNumber"][i]) for i in range(len(r["form"])) if r["form"][i] in ("13F-HR", "13F-HR/A")]; per = sorted({x["per"] for x in L}, reverse=True)[:5]; Q = {}
    for p in per:
        fs = []
        for x in L:
            if x["per"] != p: continue
            if x["no"] not in K:
                base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{x['no'].replace('-', '')}"; it = [i["name"] for i in json.loads(get(base + "/index.json"))["directory"]["item"] if i["name"].lower().endswith(".xml")]; am = ""
                if x["form"].endswith("/A"): h = get(f"{base}/primary_doc.xml").decode("utf-8", "replace"); m = re.search(r"amendmentType>\s*([^<]+)<", h); am = "RESTATEMENT" if not m or "RESTATE" in m[1].upper() else "NEW HOLDINGS"
                t = {}
                for f in it:
                    if f.lower() != "primary_doc.xml":
                        b = get(f"{base}/{f}")
                        if b"infoTable" in b: t = table(b); break
                K[x["no"]] = dict(amend=am, t=t)
            fs.append(x | K[x["no"]])
        if fs: Q[p] = (merge(fs), min(f["filed"] for f in fs), [f["no"] for f in fs])
    ps = sorted(Q, reverse=True); out = []
    for a, b in zip(ps, [*ps[1:], None]):
        (t, note), filed, nos = Q[a]
        if b is None: break
        c = compare(Q[b][0][0], t); out.append(dict(per=a, filed=filed, prev=b, note=note, url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{nos[0].replace('-', '')}/", **c))
    return dict(cik=cik, name=nm, who=who, sec=s["name"], q=out[:4])
def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if old.get("at") and time.time() - old["at"] < 20 * 3600 and not old.get("bad"): return print("13F는 오늘 이미 확인했습니다")
    K = json.loads(KEEP.read_text(encoding="utf-8")) if KEEP.exists() else {}; R, bad = [], []; prev = {x["cik"]: x for x in old.get("list", [])}
    for w in WHO:
        try: R.append(one(*w, K))
        except Exception as e:
            bad.append(w[1]); print("13F 실패", w[1], type(e).__name__, str(e)[:80])
            if w[0] in prev: R.append(prev[w[0]] | dict(stale=1))
            if "403" in str(e) or "429" in str(e): print("SEC가 이 네트워크의 접속을 거절해 멈춥니다. 다음 실행에서 다시 확인합니다"); R += [prev[x[0]] | dict(stale=1) for x in WHO[WHO.index(w) + 1:] if x[0] in prev]; bad += [x[1] for x in WHO[WHO.index(w) + 1:]]; break
    if not R:
        if not OUT.exists(): OUT.write_text(json.dumps(dict(at=0, bad=bad, ids={}, list=[])), encoding="utf-8")
        print("받은 13F가 없습니다"); raise SystemExit(3 if paths.LOCAL else 0)
    f = names(); ids = {}
    for x in R:
        for q in x["q"]:
            for r in q["rows"] + q["out"]:
                if r[0] not in ids and (i := f(r[1])): ids[r[0]] = i
    use = {n for n in K}; t = KEEP.with_name("f13.tmp"); t.write_text(json.dumps(K, separators=(",", ":")), encoding="utf-8"); paths.swap(t, KEEP); t = OUT.with_name("f13.json.tmp"); t.write_text(json.dumps(dict(at=int(time.time()), bad=bad, ids=ids, list=R), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"); paths.swap(t, OUT); print("13F", [(x["name"], x["q"][0]["per"] if x["q"] else None, x["q"][0]["n"] if x["q"] else 0) for x in R], "실패", bad, "보관", len(use))
if __name__ == "__main__": main()
