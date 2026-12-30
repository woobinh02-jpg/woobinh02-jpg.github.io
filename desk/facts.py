"""내 엑셀 읽기(종목 정리, 개인투자 복기). 표준 라이브러리만 쓰고, 셀의 글자와 값만 읽는다. 결과는 내 PC 의 자료 폴더에만 둔다.  python -m desk.facts 파일.xlsx …"""
import datetime as D, io, json, re, sys, time, zipfile, xml.etree.ElementTree as ET
from . import place
N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"; R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
FILE = lambda: place.OUT / "facts.json"
def col(ref): n = 0; [n := n * 26 + ord(c) - 64 for c in re.match(r"[A-Z]+", ref)[0]]; return n - 1
def sheets(b):
    """{시트 이름: [[값, …], …]} . 수식은 저장된 계산값을 쓴다"""
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if sum(i.file_size for i in z.infolist()) > 200 << 20: raise ValueError("파일이 너무 큽니다")
        ss = [] if "xl/sharedStrings.xml" not in z.namelist() else ["".join(t.text or "" for t in s.iter(N + "t")) for s in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(N + "si")]
        rel = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}; o = {}
        for s in ET.fromstring(z.read("xl/workbook.xml")).iter(N + "sheet"):
            p = rel[s.get(R + "id")].lstrip("/"); p = p if p.startswith("xl/") else "xl/" + p; rows = []
            for r in ET.fromstring(z.read(p)).iter(N + "row"):
                v = []
                for c in r.iter(N + "c"):
                    i = col(c.get("r")); t = c.get("t"); x = c.find(N + "v"); y = "".join(q.text or "" for q in c.iter(N + "t")) if t == "inlineStr" else None if x is None or x.text is None else ss[int(x.text)] if t == "s" else x.text if t in ("str", "b", "e") else float(x.text)
                    if y not in (None, "") and i < 60: v += [None] * (i + 1 - len(v)); v[i] = y
                while len(rows) < int(r.get("r")) - 1: rows.append([])
                rows.append(v)
            o[s.get("name")] = rows
    return o
F = {"bm": r"^(사업과 )?BM$", "dr": r"주가 드라이버", "rk": r"리스크$", "gr": r"성장동력", "cp": r"^경쟁사", "cu": r"^전방", "g": r"^(업종|섹터)$", "n": r"^(종목|기업)$", "t": r"^티커$"}
def ids():
    m, u = {}, {}
    for k in ("latest-KR", "rest-KR", "latest-US", "rest-US"):
        try: L = json.loads((place.OUT / f"scan/{k}.json").read_text(encoding="utf-8"))["rows"]
        except (OSError, ValueError, KeyError): continue
        for r in L: (m if k.endswith("KR") else u).setdefault(r["n"] if k.endswith("KR") else r["id"], r["id"])
    return m, u
key = lambda s: re.sub(r"[\s*·&().,㈜-]|주식회사", "", str(s)).lower()
def company(S):
    """종목 정리 시트들 → {id: 항목}, 연결하지 못한 이름, 업종 쟁점. 같은 종목이 여러 시트에 있으면 먼저 나온 것을 쓰고 빈칸만 채운다"""
    m, u = ids(); m = {key(k): v for k, v in m.items()}; al = {"IPARK현대산업개발": "294870.KS", "KCC": "002380.KS", "LG씨엔에스": "064400.KS", "LS ELECTRIC": "010120.KS", "삼성에스디에스": "018260.KS"}; m |= {key(k): v for k, v in al.items()}; o, miss, iss = {}, [], []
    for nm, rows in S.items():
        h = [str(x or "").strip() for x in (rows[0] if rows else [])]
        if "지금 쟁점과 리스크" in h:
            for r in rows[1:]:
                r = r + [None] * (len(h) - len(r)); d = dict(zip(h, r))
                if d.get("업종"): iss.append(dict(g=d["업종"], v=d.get("2027년 전망(기관)"), w=d.get("전망의 근거"), r=d.get("지금 쟁점과 리스크"), s=d.get("출처"), u=d.get("링크")))
            continue
        c = {k: next((i for i, x in enumerate(h) if re.search(p, x)), None) for k, p in F.items()}
        if c["n"] is None or c["bm"] is None: continue
        for r in rows[1:]:
            v = {k: (str(r[i]).strip() if i is not None and i < len(r) and r[i] is not None else "") for k, i in c.items()}
            if not v["n"]: continue
            i = u.get(v["t"].split("/")[0].strip().replace(".", "-")) if v["t"] else m.get(key(v["n"]))
            if not i:
                if any(v[k] for k in ("bm", "dr")): miss.append(v["n"])
                continue
            x = o.setdefault(i, dict(src=nm)); [x.__setitem__(k, v[k][:900]) for k in ("g", "bm", "dr", "rk", "gr", "cp", "cu") if v[k] and not x.get(k)]
    o = {i: x for i, x in o.items() if any(x.get(k) for k in ("bm", "dr", "rk", "gr"))}; return o, sorted(set(miss)), iss
AL = {"하이닉스": "000660.KS", "현대자동차": "005380.KS", "현대모비스": "012330.KS", "엔비디아": "NVDA", "애플": "AAPL", "테슬라": "TSLA", "마이크론": "MU", "마이크로소프트": "MSFT", "구글": "GOOGL", "알파벳": "GOOGL", "아마존": "AMZN", "aws": "AMZN", "메타": "META", "msd": "MRK", "브로드컴": "AVGO", "인텔": "INTC", "amd": "AMD", "보잉": "BA", "일라이릴리": "LLY", "ge버노바": "GEV", "퀄컴": "QCOM", "오라클": "ORCL", "캐터필러": "CAT", "버티브": "VRT", "화이자": "PFE", "lgcns": "LG씨엔에스", "삼성sds": "삼성에스디에스"}
def links(o):
    """경쟁사·전방사 칸에 적힌 이름 가운데 상장사로 확인되는 것만 잇는다 → [[적은 회사, 적힌 회사, 'cu'|'cp'], …]. 낱말 전체가 이름과 같을 때만 인정한다"""
    m, u = ids(); nm = {key(k): v for k, v in m.items()}; ok = set(u.values()) | set(m.values()); nm |= {k: v for k, v in AL.items() if v in ok}; E = []
    for i, x in o.items():
        for k in ("cu", "cp"):
            for w in re.split(r"[,·/()\[\].;]|\s+", x.get(k) or ""):
                j = next((nm[c] for c in (key(w), key(re.sub(r"(등의?|의|과|와|및|은|는|이|가|을|를|향|에|에서|로|으로)$", "", w))) if c in nm and (len(c) >= 3 or k == "cp" and len(c) == 2 and key(w) == c and w.isupper())), None)
                if j and j != i and (i.endswith((".KS", ".KQ")) or not j.endswith((".KS", ".KQ"))): E.append([i, j, k])
    return [list(e) for e in dict.fromkeys(map(tuple, E))]
day = lambda v: str(D.date(1899, 12, 30) + D.timedelta(days=int(v))) if isinstance(v, float) and 30000 < v < 80000 else None
def journal(S):
    """개인투자 복기의 매매일지·1단계·월간시황·주도주기록 → 화면이 합칠 기록. 예시 줄은 넣지 않는다"""
    T, A, M, L = [], [], {}, []; s = lambda v: "" if v is None else str(v).strip()
    J = S.get("매매일지") or []; g = lambda r, i: r[i] if i < len(r) else None
    for r in J[7:]:
        if not s(g(r, 2)) or not isinstance(g(r, 3), float) or not day(g(r, 1)): continue
        T.append(dict(d=day(g(r, 1)), name=s(g(r, 2)), amt=g(r, 3), type=s(g(r, 4)), type2=s(g(r, 5)), when=s(g(r, 6)), low=g(r, 7) if isinstance(g(r, 7), float) else None, buy=s(g(r, 8)), buy2=s(g(r, 9)), why=s(g(r, 10)), sd=day(g(r, 11)), pnl=g(r, 12) if isinstance(g(r, 12), float) else None, sell=s(g(r, 13)), emo=s(g(r, 14)), post=s(g(r, 15))))
    for r in (S.get("1단계_월간") or [])[10:22]:
        if day(g(r, 0)) and isinstance(g(r, 3), float): A.append(dict(m=day(g(r, 0))[:7], a=g(r, 1) if isinstance(g(r, 1), float) else None, io=g(r, 2) or 0., b=g(r, 3)))
    for r in (S.get("주도주기록") or [])[5:]:
        if s(g(r, 3)): L.append(dict(m=(day(g(r, 0)) or "")[:7], g=s(g(r, 1)), k=s(g(r, 2)), n=s(g(r, 3)), r=g(r, 4) if isinstance(g(r, 4), float) else None, mc=g(r, 5) if isinstance(g(r, 5), float) else None, w=s(g(r, 6)), a=day(g(r, 7)), why=s(g(r, 8)), pw=s(g(r, 9)), z=day(g(r, 10)), end=s(g(r, 12)), me=s(g(r, 13)), le=s(g(r, 14)), src=s(g(r, 15))))
    p = next((s(x) for x in (J[2][1:] if len(J) > 2 else []) if s(x)), ""); return dict(trades=T, months=A, leads=L, rule=p)
def read(files):
    """여러 파일을 한 번에. 파일마다 종류를 시트 이름으로 가려낸다"""
    C, miss, iss, J = {}, [], [], None
    for b in files:
        S = sheets(b)
        if "매매일지" in S: J = journal(S); continue
        o, q, w = company(S); [C.setdefault(i, x) for i, x in o.items()]; miss += q; iss += w
    return C, sorted(set(miss)), iss, J
def save(C, iss):
    """있던 내용에 더한다. 새 파일에 있는 종목은 새 내용으로 바꾼다"""
    try: old = json.loads(FILE().read_text(encoding="utf-8"))
    except (OSError, ValueError): old = dict(k={}, iss=[])
    k = old["k"] | C; o = dict(at=int(time.time()), k=k, iss=iss or old["iss"], e=links(k)); place.write(FILE(), json.dumps(o, ensure_ascii=False, separators=(",", ":"))); return o
if __name__ == "__main__":
    C, miss, iss, J = read([open(f, "rb").read() for f in sys.argv[1:]]); o = save(C, iss); print("종목", len(C), "연결 못 함", len(miss), miss[:30], "업종 쟁점", len(iss), "관계", len(o["e"]), "매매", J and len(J["trades"]))
