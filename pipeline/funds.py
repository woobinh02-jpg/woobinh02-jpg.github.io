"""구루별 조건에 쓰는 재무 지표 → fund-KR.json, fund-US.json.  python funds.py [kr|us|calc]
한국: DART 전체 재무제표(연간 두 개로 최대 6년, 최근 분기 하나). 거래와 시가총액이 큰 회사부터 정해진 시간만큼 받고 다음 실행이 이어 받는다.
미국: SEC XBRL frames(한 항목을 전 회사가 한 번에). 값이 없으면 비워 두고 0으로 채우지 않는다."""
import paths
import datetime as D, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import dart
from progress import Progress
from scan import source as S
KEEP = {m: paths.CACHE / f"funds-{m}.json" for m in ("KR", "US")}; BUDGET = int(os.getenv("TD_FUND_S") or 200); UA = "ThesisDesk research " + (os.getenv("TD_SEC_CONTACT") or "woobinh02-jpg@users.noreply.github.com"); RULES = json.loads((paths.ROOT / "pipeline/guru_rules.json").read_text(encoding="utf-8")); TAX = .25
def load(p, d=None):
    try: return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {} if d is None else d
def put(p, o): p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(p.name + ".tmp"); t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8"); paths.swap(t, p)
# ---------- 한국 ----------
ID = dict(rev=["ifrs-full_Revenue"], ebit=["dart_OperatingIncomeLoss", "ifrs-full_ProfitLossFromOperatingActivities"], ni=["ifrs-full_ProfitLoss"], eps=["ifrs-full_BasicEarningsLossPerShare"], ca=["ifrs-full_CurrentAssets"], cl=["ifrs-full_CurrentLiabilities"], cash=["ifrs-full_CashAndCashEquivalents"], ppe=["ifrs-full_PropertyPlantAndEquipment"], eq=["ifrs-full_Equity"], nci=["ifrs-full_NoncontrollingInterests"], inv=["ifrs-full_Inventories"], ta=["ifrs-full_Assets"], cfo=["ifrs-full_CashFlowsFromUsedInOperatingActivities"], capex=["ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"])
NM = dict(rev=r"^(매출액|수익\(매출액\)|영업수익|매출)$", ebit=r"^영업이익(\(손실\))?$|^영업손실$", ni=r"^(당기순이익|분기순이익|반기순이익|당기순손익)(\(손실\))?$", ppe=r"^유형자산$", inv=r"^재고자산$")
SJ = dict(rev="IS CIS", ebit="IS CIS", ni="IS CIS", eps="IS CIS", cfo="CF", capex="CF"); DEBT = re.compile(r"차입금|차입부채|사채|유동성장기부채"); NOT = re.compile(r"할증|할인|자산|전환권|상환|발행비|이자|평가|파생|리스|예수")
def extract(rows):
    """한 보고서 → {항목: {열: 금액}}. 열은 응답의 열 이름 그대로"""
    COL = ("thstrm_amount", "thstrm_add_amount", "frmtrm_amount", "frmtrm_q_amount", "frmtrm_add_amount", "bfefrmtrm_amount"); fl = lambda s: float(s.replace(",", "")) if s and re.fullmatch(r"-?[\d,]+(\.\d+)?", s.strip()) else None; o = {}
    val = lambda r: {c: v for c in COL if (v := fl((r.get(c) or "").strip())) is not None}
    for k, ids in ID.items():
        R = [r for r in rows if r["sj_div"] in SJ.get(k, "BS").split()]; r = next((r for i in ids for r in R if r.get("account_id") == i and val(r)), None) or (next((r for r in R if re.match(NM[k], re.sub(r"\s", "", r["account_nm"])) and val(r)), None) if k in NM else None)
        if r: o[k] = val(r)
    d = {}; n = 0
    for r in rows:
        if r["sj_div"] == "BS" and DEBT.search(r["account_nm"]) and not NOT.search(r["account_nm"]):
            n += 1
            for c, v in val(r).items(): d[c] = d.get(c, 0) + v
    if n: o["debt"] = d
    elif "cl" in o and "eq" in o: o["debt"] = {c: 0. for c in o["eq"]}; o["nodebt"] = 1        # 재무상태표에 차입 계정이 한 줄도 없음
    return o
def term(today):
    """지금 공개돼 있어야 하는 가장 최근 분기 보고서와 최근 사업보고서 연도"""
    y, md = today.year, today.month * 100 + today.day; return ((y, "11014") if md >= 1116 else (y, "11012") if md >= 816 else (y, "11013") if md >= 517 else (y - 1, "11014")), (y - 1 if md >= 401 else y - 2)
def kr(today):
    import dart_all
    if not dart.KEY: return print("DART 키가 없어 한국 재무제표를 받지 않았습니다")
    z = load(paths.OUT / "scan/latest-KR.json"); R = z.get("rows", []) + load(paths.OUT / "scan/rest-KR.json").get("rows", []); ids = {r["id"][:6]: r["id"] for r in R}; code = dart_all.corp_codes(ids); K = load(KEEP["KR"]); (qy, qr), ay = term(today)
    size = {r["id"]: (r.get("mc") or 0) + 20 * (r.get("v20") or 0) for r in R}; order = [i for i in sorted(size, key=lambda i: -size[i]) if i[:6] in code][:1500]; job = [(i, y, rc) for i in order for y, rc in ((ay, "11011"), (qy, qr), (ay - 3, "11011"))]
    old = lambda k: k in K and (K[k].get("d") or time.time() - K[k]["at"] < 5 * 86400); todo = [j for j in job if not old(f"{j[0]}|{j[1]}|{j[2]}")]; pg = Progress("재무제표", len(job)); pg.add("skip", len(job) - len(todo)); stop = time.time() + BUDGET; bad = 0
    def one(j):
        i, y, rc = j
        if time.time() > stop: return
        try:
            for fs in ("CFS", "OFS"):
                rows = dart.js("fnlttSinglAcntAll.json", corp_code=code[i[:6]], bsns_year=y, reprt_code=rc, fs_div=fs)
                if rows: return j, dict(at=int(time.time()), fs=fs, no=rows[0]["rcept_no"], d=extract(rows))
            return j, dict(at=int(time.time()), d=None)
        except Exception as e: return j, type(e).__name__ + str(e)[-4:]
    with ThreadPoolExecutor(5) as ex:
        for r in ex.map(one, todo):
            if not r: continue
            if isinstance(r[1], str):
                bad += 1; pg.add("fail"); 
                if bad <= 3: print("재무제표 실패", r[0], r[1])
                if bad >= 40: stop = 0
            else: K["|".join(map(str, r[0]))] = r[1]; pg.add()
    put(KEEP["KR"], K); left = sum(not old(f"{a}|{b}|{c}") for a, b, c in job); print("한국 재무제표", len(job) - left, "/", len(job), "실패", bad); return left
def kr_rec(K, i, today):
    (qy, qr), ay = term(today); g = lambda y, rc: (K.get(f"{i}|{y}|{rc}") or {}).get("d"); A, A0, Q = g(ay, "11011"), g(ay - 3, "11011"), g(qy, qr)
    if not A: return None
    TH, PV, PP = "thstrm_amount", "frmtrm_amount", "bfefrmtrm_amount"; Y = {}
    for rep, base in ((A0, ay - 3), (A, ay)):
        for c, y in ((PP, base - 2), (PV, base - 1), (TH, base)) if rep else ():
            for k, v in rep.items():
                if isinstance(v, dict) and c in v: Y.setdefault(y, {})[k] = v[c]
    o = dict(Y={y: v for y, v in sorted(Y.items())}, end=f"{ay}-12", src=[["사업보고서 " + str(ay), (K.get(f"{i}|{ay}|11011") or {}).get("no")]], fs=(K.get(f"{i}|{ay}|11011") or {}).get("fs")); q = Q or {}; last = Y[ay]; same = qy > ay; o["bs"] = {k: (q.get(k) or {}).get(TH, last.get(k)) if same and "ca" in q else last.get(k) for k in ("ca", "cl", "cash", "ppe", "eq", "nci", "inv", "debt")}
    def ttm(k):
        a = last.get(k); x = q.get(k) or {}
        if not same: return a
        c, p = (x.get("thstrm_add_amount", x.get(TH) if qr == "11013" or k in ("cfo", "capex") else None), x.get("frmtrm_add_amount", x.get(PV, x.get("frmtrm_q_amount")) if qr == "11013" or k in ("cfo", "capex") else None)); return a + c - p if None not in (a, c, p) else None
    o["ttm"] = {k: ttm(k) for k in ("rev", "ebit", "ni", "cfo", "capex")}
    if same and Q:
        o["src"].append([{"11013": "1분기", "11012": "반기", "11014": "3분기"}[qr] + f"보고서 {qy}", K[f"{i}|{qy}|{qr}"]["no"]]); o["end"] = f"{qy}-" + {"11013": "03", "11012": "06", "11014": "09"}[qr]; e = q.get("eps") or {}; o["q"] = dict(eps=e.get(TH), eps0=e.get("frmtrm_q_amount"), inv0=(q.get("inv") or {}).get(PV))
    return o
# ---------- 미국 ----------
US_Q = dict(rev=["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax"], ebit=["OperatingIncomeLoss"], ni=["NetIncomeLoss", "ProfitLoss"]); US_A = US_Q | dict(cfo=["NetCashProvidedByUsedInOperatingActivities"], capex=["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"])
US_I = dict(ca=["AssetsCurrent"], cl=["LiabilitiesCurrent"], cash=["CashAndCashEquivalentsAtCarryingValue"], ppe=["PropertyPlantAndEquipmentNet"], eq=["StockholdersEquity"], nci=["MinorityInterest"], inv=["InventoryNet"], ltd=["LongTermDebtNoncurrent"], ltc=["LongTermDebtCurrent", "DebtCurrent"], ltt=["LongTermDebt"], stb=["ShortTermBorrowings", "CommercialPaper"])
def frame(tag, unit, per): return {x["cik"]: x["val"] for x in json.loads(S.http(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/{unit}/{per}.json", ua=UA, t=90))["data"]}
def quarters(today, n=9):
    y, q = today.year, (today.month - 1) // 3 + 1; o = []
    for _ in range(n): q -= 1; y, q = (y - 1, 4) if q == 0 else (y, q); o.append((y, q))
    return o[::-1]
def us(today):
    K = load(KEEP["US"])
    if K.get("at") and time.time() - K["at"] < 20 * 3600 and not K.get("fail"): return print("미국 재무 지표는 오늘 이미 받았습니다")
    cik = {r["cik"] for r in S.universe("US")[0]}; F = K.get("f", {}); bad = []; Q = quarters(today); job = []
    for k, tags in US_Q.items(): job += [(k, t, "USD", f"CY{y}Q{q}") for y, q in Q for t in tags]
    job += [("eps", "EarningsPerShareDiluted", "USD-per-shares", f"CY{y}Q{q}") for y, q in Q]; job += [(k, t, "USD", f"CY{y}") for k, tags in US_A.items() for y in range(today.year - 7, today.year) for t in tags] + [("eps", "EarningsPerShareDiluted", "USD-per-shares", f"CY{y}") for y in (today.year - 2, today.year - 1)]
    job += [(k, t, "USD", f"CY{y}Q{q}I") for k, tags in US_I.items() for y, q in [*Q[-3:], (Q[-1][0] - 1, Q[-1][1]), *[(y, 4) for y in range(today.year - 7, today.year)]] for t in tags]; job = list(dict.fromkeys(job)); new = lambda p: any(p.startswith(f"CY{y}Q{q}") for y, q in Q[-3:]) or p in (f"CY{today.year - 1}",); todo = [j for j in job if "|".join(j) not in F or new(j[3])]; pg = Progress("SEC 재무 항목", len(job)); pg.add("skip", len(job) - len(todo)); stop = time.time() + max(BUDGET, 300)
    for j in todo:
        if time.time() > stop: bad.append("시간"); break
        try: F["|".join(j)] = {str(c): v for c, v in frame(j[1], j[2], j[3]).items() if c in cik}; pg.add()
        except Exception as e:
            if "404" in str(e): F["|".join(j)] = {}; pg.add("skip")      # 아직 그 분기를 낸 회사가 없음
            else: bad.append(j[1] + j[3]); pg.add("fail"); print("SEC 실패", j[1], j[3], type(e).__name__, str(e)[:30])
            if "403" in str(e) or "429" in str(e): print("SEC가 이 네트워크의 접속을 거절해 멈춥니다. 다음 실행에서 다시 확인합니다"); break
        time.sleep(.12)
        if len(bad) > 15: break
    keep = {"|".join(j) for j in job}; put(KEEP["US"], dict(at=int(time.time()), fail=len(bad), f={k: v for k, v in F.items() if k in keep})); print("SEC 재무", len(todo) - len(bad), "/", len(todo), "실패", len(bad)); return len(bad)
def us_rec(F, c, today):
    Q = quarters(today); u = lambda k: "USD-per-shares" if k == "eps" else "USD"; tg = US_A | US_I | dict(eps=["EarningsPerShareDiluted"])
    def g(k, per): return next((v for t in tg[k] if (v := (F.get(f"{k}|{t}|{u(k)}|{per}") or {}).get(c)) is not None), None)
    def fq(k, y, q):
        v = g(k, f"CY{y}Q{q}")
        if v is None and q == 4:                              # 10-K 에는 4분기만 따로 적지 않는 회사가 많다. 연간에서 앞 세 분기를 뺀다
            a = g(k, f"CY{y}"); p = [g(k, f"CY{y}Q{n}") for n in (1, 2, 3)]
            if a is not None and None not in p: return a - sum(p)
        return v
    n = next((j for j in range(len(Q) - 1, len(Q) - 4, -1) if fq("ni", *Q[j]) is not None or fq("rev", *Q[j]) is not None), None)
    if n is None or n < 5: return None
    y, q = Q[n]; four = Q[n - 3:n + 1]; s = lambda k: sum(v) if None not in (v := [fq(k, *x) for x in four]) else None; bs = {k: g(k, f"CY{y}Q{q}I") for k in US_I}; d = None
    if bs["ltt"] is not None and bs["ltd"] is None: d = bs["ltt"] + (bs["stb"] or 0)
    elif bs["ltd"] is not None: d = bs["ltd"] + (bs["ltc"] or 0) + (bs["stb"] or 0)
    Y = {}
    for yy in range(today.year - 7, today.year):
        r = {k: g(k, f"CY{yy}") for k in US_A} | {k: g(k, f"CY{yy}Q4I") for k in ("eq", "cash", "inv", "ltd", "ltc", "ltt", "stb")}
        if r["ltd"] is not None or r["ltt"] is not None: r["debt"] = (r["ltd"] + (r["ltc"] or 0) if r["ltd"] is not None else r["ltt"]) + (r["stb"] or 0)
        if r["ni"] is not None or r["rev"] is not None: Y[yy] = {k: v for k, v in r.items() if v is not None}
    a = max(Y) if Y else None; return dict(Y=Y, end=f"{y}-{q * 3:02d}", src=[[f"10-Q·10-K {y}년 {q}분기", None]], fs="연결", bs={k: bs[k] for k in ("ca", "cl", "cash", "ppe", "eq", "nci", "inv")} | dict(debt=d), ttm={k: s(k) for k in ("rev", "ebit", "ni")} | dict(cfo=Y[a].get("cfo") if a else None, capex=Y[a].get("capex") if a else None), q=dict(eps=fq("eps", y, q), eps0=fq("eps", y - 1, q), inv0=g("inv", f"CY{y - 1}Q{q}I"), rev=fq("rev", y, q), rev0=fq("rev", y - 1, q), inv_yoy=1))
# ---------- 지표 ----------
CYC = {"반도체", "철강·금속", "에너지화학", "조선", "자동차", "건설", "소재·건자재", "운송", "소재", "에너지", "기계", "로봇·기계", "전자부품"}
def metrics(rec, r, z, quarters_=None, big=1e13):
    """한 종목의 지표. 재무(rec)가 없으면 가격 지표만 채운다"""
    sec = next((x for x in z["secs"] if x["name"] == r["s"]), {}); g = lambda d, n: (d or {}).get(n, (d or {}).get(str(n))); b = z["bench"]; m = dict(rsp=r.get("rsp"), hi=r.get("hi"), mx20=r.get("mx20"), sec_x=g(sec.get("x"), 20), sec_sh=g(sec.get("dsh"), 20), sec_up=sec.get("up"), mkt60=b.get("g60"), mc=r.get("mc")); why = {}; pct = lambda a, b: (a / b - 1) * 100 if a is not None and b is not None and b > 0 else None
    f = quarters_[-1] if quarters_ else None; y = next((x for x in quarters_ or [] if f and x["q"] == f"{int(f['q'][:4]) - 1}{f['q'][4:]}"), None); y2 = next((x for x in quarters_ or [] if f and x["q"] == f"{int(f['q'][:4]) - 2}{f['q'][4:]}"), None); q = (rec or {}).get("q") or {}
    if q.get("rev") is not None: m["rev_g"] = pct(q["rev"], q.get("rev0"))
    elif f and y: m["rev_g"] = pct(f.get("rev"), y.get("rev"))
    a, b0 = (q.get("eps"), q.get("eps0")) if q.get("eps") is not None and q.get("eps0") is not None else (f.get("net"), y.get("net")) if f and y else (None, None); m["eps_g"] = pct(a, b0)
    if q.get("eps") is None and a is not None: why["eps_g"] = "EPS가 없어 순이익으로 계산"
    if a is not None and b0 is not None:
        m["eps_k"] = "흑자 유지" if a > 0 and b0 > 0 else "흑자전환" if a > 0 else "적자전환" if b0 > 0 else "적자 유지"
        if b0 <= 0: why["eps_g"] = f"전년 같은 분기가 적자라 증가율을 내지 않음({m['eps_k']})"
        elif y2 and y and y2.get("net") and y.get("net") and y2["net"] > 0 and y["net"] < y2["net"] * .5: why["eps_g"] = "전년 같은 분기 이익이 그 전해의 절반보다 적어 기저효과 가능"
    if rec:
        Y = {int(k): v for k, v in rec["Y"].items()}; ys = sorted(Y); ni = [Y[k].get("ni") for k in ys]; T, B = rec["ttm"], rec["bs"]
        if len([x for x in ni[-4:] if x is not None]) == 4: m["ni_up"] = sum(b > a for a, b in zip(ni[-4:], ni[-3:]))
        if len(ni) >= 4 and None not in (ni[-1], ni[-4]):
            if ni[-1] > 0 and ni[-4] > 0: m["cagr"] = ((ni[-1] / ni[-4]) ** (1 / 3) - 1) * 100
            else: why["cagr"] = "3년 사이 적자가 있어 성장률을 내지 않음"
        ro = []; om = []; fc = []
        for k in ys:
            v = Y[k]; ic = v["eq"] + v["debt"] - v["cash"] if all(x in v for x in ("eq", "debt", "cash")) else None
            if ic and ic > 0 and "ebit" in v: ro.append((k, v["ebit"] * (1 - TAX) / ic * 100))
            if v.get("rev") and "ebit" in v and v["rev"] > 0: om.append((k, v["ebit"] / v["rev"] * 100))
            if "cfo" in v and "capex" in v: fc.append((k, v["cfo"] - abs(v["capex"])))
        m["roic_n"] = len(ro)
        if ro: x = [b for _, b in ro]; m["roic_avg"], m["roic_min"] = sum(x) / len(x), min(x)
        if len(om) >= 3: x = [b for _, b in om]; a_ = sum(x) / len(x); m["opm_avg"] = a_; m["opm_sd"] = (sum((b - a_) ** 2 for b in x) / (len(x) - 1)) ** .5
        if len(fc) >= 3: m["fcf_pos"] = sum(b > 0 for _, b in fc) / len(fc) * 100; m["fcf"] = fc[-1][1]
        m["hist"] = dict(y=ys, roic=[next((round(b, 1) for a, b in ro if a == k), None) for k in ys], opm=[next((round(b, 1) for a, b in om if a == k), None) for k in ys], ni=ni, fcf=[next((b for a, b in fc if a == k), None) for k in ys])
        m["ebit"] = T.get("ebit"); d, c, n = B.get("debt"), B.get("cash"), B.get("nci") or 0
        if None not in (d, c) and r.get("mc"): m["ev"] = r["mc"] + d + n - c
        if None not in (B.get("ca"), B.get("cl"), B.get("ppe")): x = B["ca"] - B["cl"]; m["cap"] = max(x, 0) + B["ppe"]; m["nwc"] = x
        if m.get("ebit") is not None and m.get("ev", 0) > 0: m["ey"] = m["ebit"] / m["ev"] * 100
        if m.get("ebit") is not None and m.get("cap", 0) > 0: m["roc"] = m["ebit"] / m["cap"] * 100
        if None not in (d, c):
            nd = d - c; m["nd"] = nd
            if m.get("ebit") and m["ebit"] > 0: m["nd_ebit"] = nd / m["ebit"]
            if B.get("eq") and B["eq"] > 0: m["nd_eq"] = nd / B["eq"] * 100
        if T.get("ni") and T["ni"] > 0 and r.get("mc"): m["per"] = r["mc"] / T["ni"]
        if m.get("per") and (m.get("cagr") or 0) > 0: m["peg"] = m["per"] / m["cagr"]
        elif "cagr" not in why and m.get("cagr") is not None and m["cagr"] <= 0: why["peg"] = "성장률이 0 이하라 계산하지 않음"
        i1, i0 = B.get("inv"), q.get("inv0"); ig = pct(i1, i0); rg = m.get("rev_g") if q.get("inv_yoy") else pct(T.get("rev"), Y[ys[-1]].get("rev")) if ys else None
        if i1 is not None and i1 == 0: m["inv_gap"] = 0
        elif ig is not None and rg is not None: m["inv_gap"] = ig - rg; why["inv_gap"] = "재고는 " + ("작년 같은 때" if q.get("inv_yoy") else "작년 말") + " 대비, 매출은 " + ("같은 분기" if q.get("inv_yoy") else "최근 12개월과 작년") + " 비교"
        pbr = r["mc"] / B["eq"] if r.get("mc") and B.get("eq") and B["eq"] > 0 else None; m["pbr"] = pbr; cg = m.get("cagr")
        m["type"], m["type_why"] = ("회생주", "최근 3년 안에 적자가 있었고 지금은 흑자") if any(x is not None and x < 0 for x in ni[-3:]) and (T.get("ni") or 0) > 0 else ("자산주", f"PBR {pbr:.2f}배이고 순현금") if pbr and pbr < .6 and m.get("nd", 1) < 0 else ("경기순환주", f"{r['s']} 업종") if r["s"] in CYC else ("고성장주", f"3년 순이익 연평균 {cg:.0f}% 성장") if cg is not None and cg >= 20 else ("대형우량주", f"3년 연평균 {cg:.0f}% 성장, 큰 시가총액") if cg is not None and cg >= 5 and (r.get("mc") or 0) >= big else ("저성장주", f"3년 연평균 {cg:.0f}%") if cg is not None and cg < 5 else (None, "자료 부족")
    rd = lambda v: v if not isinstance(v, float) else round(v, 2 if abs(v) < 1e5 else 0); return {k: rd(v) for k, v in m.items() if v is not None}, why
def judge(m, rules, x=None):
    """조건마다 [통과 True/False/None(자료 없음)]. 자료 없음은 탈락이 아니라 판정 유보다"""
    o = []
    for i, r in enumerate(rules):
        v = m.get(r["m"]); t = (x or {}).get(i, r["x"]); o.append(None if v is None else v >= t if r["op"] == ">=" else v > t if r["op"] == ">" else v <= t if r["op"] == "<=" else v < t)
    return o
def rank_green(M, sect, skip):
    e = [i for i, m in M.items() if m.get("ey") is not None and m.get("roc") is not None and m.get("ebit", 0) > 0 and sect[i] not in skip]; a = {i: n for n, i in enumerate(sorted(e, key=lambda i: -M[i]["ey"]), 1)}; b = {i: n for n, i in enumerate(sorted(e, key=lambda i: -M[i]["roc"]), 1)}
    for n, i in enumerate(sorted(e, key=lambda i: (a[i] + b[i], a[i])), 1): M[i] |= dict(mg=n, r_ey=a[i], r_roc=b[i])
    return len(e)
def calc(today):
    fin = load(paths.OUT / "dart_fin.json") or {i: dict(q=c["fin"]) for i, c in (load(paths.OUT / "dart.json").get("corps") or {}).items() if c.get("fin")}
    for mk in ("KR", "US"):
        z = load(paths.OUT / f"scan/latest-{mk}.json")
        if not z: continue
        dy = load(paths.OUT / f"scan/days-{mk}.json").get("b", []); z["bench"]["g60"] = round((dy[-1] / (sum(dy[-60:]) / 60) - 1) * 100, 2) if len(dy) >= 60 else None; R = [r for r in z["rows"] + load(paths.OUT / f"scan/rest-{mk}.json").get("rows", []) if r.get("c") is not None]; K = load(KEEP[mk]); cik = {r["id"]: str(r["cik"]) for r in S.universe("US")[0]} if mk == "US" else {}; M = {}; W = {}; SR = {}
        for r in R:
            rec = kr_rec(K, r["id"], today) if mk == "KR" else us_rec(K.get("f", {}), cik.get(r["id"]), today) if K.get("f") else None; q = [x for x in (fin.get(r["id"]) or {}).get("q", [])] if mk == "KR" else None
            if mk == "KR" and q and (today.year * 4 + (today.month - 1) // 3) - (int(q[-1]["q"][:4]) * 4 + int(q[-1]["q"][5]) - 1) > 3: q = None
            m, w = metrics(rec, r, z, q, 1e13 if mk == "KR" else 2e11); M[r["id"]] = m; W[r["id"]] = w
            if rec: SR[r["id"]] = dict(end=rec["end"], src=rec["src"], fs=rec["fs"], bs={k: v for k, v in rec["bs"].items() if v is not None}, ttm={k: v for k, v in rec["ttm"].items() if v is not None})
        sect = {r["id"]: r["s"] for r in R}; ng = rank_green(M, sect, set(RULES["skip"])); hit = {}
        for s in RULES["list"]: hit[s["k"]] = [i for i in M if (s["k"] not in ("green",) or sect[i] not in RULES["skip"]) and all(judge(M[i], s["rules"]))]
        put(paths.OUT / f"fund-{mk}.json", dict(at=int(time.time()), d=z["d"], prov=z.get("prov"), n=len(R), have=len(SR), ranked=ng, rules=RULES, hit=hit, k={i: dict(m=M[i], w=W[i] or None, **(SR.get(i) or {})) for i in M})); log(mk, z, hit, today); print(mk, "재무 확보", len(SR), "/", len(R), {k: len(v) for k, v in hit.items()})
def log(mk, z, hit, today):
    """확정 종가 날짜마다 통과 명단을 한 번만 남긴다. 명단에 새로 든 날(직전 20거래일에 없었음)을 신호로 보고 그 뒤 성과를 잰다"""
    f = paths.OUT / f"guru/log-{mk}.json"; L = load(f, []) or []; d = z["d"]
    if not z.get("prov") and not any(x["d"] == d for x in L): L = sorted([*L, dict(d=d, ver=RULES["ver"], hit=hit)], key=lambda x: x["d"])[-500:]; put(f, L)
    dy = load(paths.OUT / f"scan/days-{mk}.json"); D_, B = dy.get("d", []), dy.get("b", []); at = {x: i for i, x in enumerate(D_)}; sx = {s["name"]: s["ix"] for s in z["secs"]}; sec = {r["id"]: r["s"] for r in z["rows"]}; ev = []
    for n, x in enumerate(L):
        if x["d"] not in at or n == 0: continue                # 첫 기록일의 명단은 언제 들어왔는지 알 수 없어 신호로 세지 않는다
        for k, ids in x["hit"].items():
            for i in ids:
                if any(i in p["hit"].get(k, []) for p in L[max(0, n - 20):n]): continue
                p = load(paths.OUT / f"scan/px/{i.replace('.KS', '').replace('.KQ', '').replace('.', '-').lower()}.json"); t = at[x["d"]]; e = dict(k=k, id=i, d=x["d"], ver=x["ver"], h={})
                if p:
                    c = lambda q: p["c"][q - p["s"]] if 0 <= q - p["s"] < len(p["c"]) else None; s = sx.get(sec.get(i)); so = lambda q: s[q - len(D_) + len(s)] if s and q - len(D_) + len(s) >= 0 else None
                    for h in (1, 5, 20, 60):
                        if t + h < len(D_) and c(t) and c(t + h): r = (c(t + h) / c(t) - 1) * 100; w = [v for q in range(t, t + h + 1) if (v := c(q))]; pk = w[0]; dd = 0; [dd := min(dd, v / (pk := max(pk, v)) - 1) for v in w]; e["h"][h] = [round(r, 2), round(r - (B[t + h] / B[t] - 1) * 100, 2), round(r - (so(t + h) / so(t) - 1) * 100, 2) if so(t) and so(t + h) else None, round(dd * 100, 2)]
                ev.append(e)
    put(paths.OUT / f"guru/perf-{mk}.json", dict(at=int(time.time()), since=L[0]["d"] if L else None, days=len(L), ev=ev[-2000:], new={k: [i for i in v if len(L) > 1 and i not in L[-2]["hit"].get(k, [])] for k, v in hit.items()}, out={k: [i for i in (L[-2]["hit"].get(k, []) if len(L) > 1 else []) if i not in v] for k, v in hit.items()}))
def main():
    today = D.datetime.now(D.timezone(D.timedelta(hours=9))).date(); a = sys.argv[1:] or ["kr", "us", "calc"]; left = 0
    for n, f in (("kr", kr), ("us", us)):
        if n in a:
            try: left += f(today) or 0
            except Exception as e: print(n, "실패", type(e).__name__, str(e)[:80].replace(dart.KEY or "\0", "***")); left += 1
    if "calc" in a: calc(today)
    if left and paths.LOCAL: raise SystemExit(3)
if __name__ == "__main__": main()
