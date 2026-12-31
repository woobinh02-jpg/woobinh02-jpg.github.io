"""산업·자금·위험 자료: 증시자금, 품목별 수출, 제조업 재고, 미국 에너지, 금융스트레스, 공급망 압력, 미국 기업 설비투자 → extra.json
키가 없는 자료는 '설정 대기'로 남기고 나머지는 계속한다. 공식 자료를 내려받은 CSV(자료이름,날짜,값)도 같은 자리에서 읽는다.
정한 공식 주소에만 요청하고, 다른 주소로 넘기면 받지 않는다. 키는 로그와 결과에 남기지 않는다."""
import paths
import csv, datetime as D, io, json, os, re, struct, time, urllib.error, urllib.parse as P, urllib.request as U, xml.etree.ElementTree as ET
OUT = paths.OUT / "extra.json"; INBOX = paths.STATE / "extra"; KST = D.timezone(D.timedelta(hours=9)); HOSTS = {"apis.data.go.kr", "kosis.kr", "api.eia.gov", "www.financialresearch.gov", "www.newyorkfed.org", "data.sec.gov", "api.stlouisfed.org"}
class Same(U.HTTPRedirectHandler):
    def redirect_request(s, req, fp, code, msg, hd, new):
        if P.urlsplit(new).scheme != "https" or P.urlsplit(new).hostname not in HOSTS: raise OSError("허용하지 않은 주소로 넘어가 받지 않았습니다")
        return super().redirect_request(req, fp, code, msg, hd, new)
WEB = U.build_opener(Same)
def get(u, limit=30 << 20, **h):
    x = P.urlsplit(u)
    if x.scheme != "https" or x.hostname not in HOSTS: raise OSError("허용하지 않은 주소입니다")
    for i in range(2):
        try:
            with WEB.open(U.Request(u, headers={"User-Agent": "Mozilla/5.0"} | h), timeout=40) as r: b = r.read(limit + 1)
            if len(b) > limit: raise OSError("응답이 너무 큽니다")
            return b
        except urllib.error.HTTPError: raise
        except OSError:
            if i: raise
            time.sleep(3)
class Wait(Exception): """키나 활용 신청이 필요함"""
def key(n):
    v = (os.getenv(n) or "").strip()
    if not v: raise Wait("키 등록 필요")
    return v
S = lambda id, name, unit, per, d, v, **k: dict(id=id, name=name, unit=unit, per=per, d=d, v=v, **k)
ym = lambda k: (lambda t: f"{t.year}{t.month:02d}")(D.date(*(lambda m: (m // 12, m % 12 + 1))((D.datetime.now(KST).year * 12 + D.datetime.now(KST).month - 1) - k), 1))
# ---------- 공공데이터포털 ----------
def portal(path, **q):
    k = key("DATA_GO_KR_SERVICE_KEY"); k = P.unquote(k) if "%" in k else k; b = get(f"https://apis.data.go.kr/{path}?" + P.urlencode(dict(serviceKey=k) | q)); t = b.decode("utf-8", "replace")
    if "SERVICE_KEY_IS_NOT_REGISTERED" in t or "SERVICE KEY IS NOT REGISTERED" in t or "Forbidden" in t[:80]: raise Wait("이 자료의 활용 신청이 아직 승인되지 않았습니다")
    if "LIMITED_NUMBER" in t: raise OSError("오늘 호출 한도를 넘었습니다")
    return t
def kofia():
    """금융투자협회 통계. 기준일 다음 영업일 오후에 올라오므로 기준일과 받은 날이 다르다. 순자산 증가는 자금 유입과 다르다"""
    beg = (D.datetime.now(KST) - D.timedelta(days=500)).strftime("%Y%m%d"); end = (D.datetime.now(KST) + D.timedelta(days=1)).strftime("%Y%m%d"); o = []; W = {"getSecuritiesMarketTotalCapitalInfo": {"invrDpsgAmt": "투자자예탁금", "ucolMny": "위탁매매 미수금", "brkTrdUcolMnyVsOppsTrdAmt": "반대매매 금액"}, "getGrantingOfCreditBalanceInfo": {"crdTrFingWhl": "신용거래융자 잔고", "crdTrFingScrs": "신용거래융자(유가증권)", "crdTrFingKosdaq": "신용거래융자(코스닥)", "dpsgScrtMogFing": "예탁증권 담보융자"}}
    for op, F in W.items():
        j = json.loads(portal("1160100/service/GetKofiaStatisticsInfoService/" + op, resultType="json", numOfRows=1000, pageNo=1, beginBasDt=beg, endBasDt=end)); r = j["response"]["body"]["items"]; r = r.get("item", []) if isinstance(r, dict) else []; r = [r] if isinstance(r, dict) else r; r.sort(key=lambda x: x["basDt"])
        for f, n in F.items():
            x = [(f"{q['basDt'][:4]}-{q['basDt'][4:6]}-{q['basDt'][6:]}", float(q[f]) / 1e8) for q in r if q.get(f) not in (None, "", " ")]      # 원 → 억 원. 응답에 없는 항목은 만들지 않는다
            if x: o.append(S("kofia:" + f, n, "억 원", "D", [a for a, _ in x], [round(b, 1) for _, b in x]))
    return o
# 품목 분류표: (이름, HS, 확인한 범위). HS 2022 기준이며 개정되면 시계열이 끊길 수 있다
HS = [("반도체(집적회로)", "8542", "전자집적회로 전체. 메모리와 비메모리를 함께 담는다"), ("변압기(대형 유입식)", "850423", "용량 10,000kVA를 넘는 유입식 변압기"), ("전선·케이블", "8544", "절연 전선·케이블. 광케이블을 포함한다"), ("리튬이온 배터리", "850760", "리튬이온 축전지. 셀·모듈·팩을 함께 담는다")]
def customs():
    """품목·국가별 월 수출. 금액은 달러(FOB), 중량은 kg. 달러/kg 은 제품 구성에 좌우되는 참고치다"""
    o = []
    for n, hs, _ in HS:
        for cc, cn in (("", "전체"), ("US", "미국")):
            m = {}
            for a, b in ((25, 13), (12, 1)):                     # 한 번에 1년까지만 조회된다
                q = dict(strtYymm=ym(a), endYymm=ym(b), hsSgn=hs) | (dict(cntyCd=cc) if cc else {}); t = portal("1220000/nitemtrade/getNitemtradeList", **q)
                if "<resultCode>" in t and not re.search(r"<resultCode>0+</resultCode>", t) and not cc: break      # 국가를 비운 조회를 받아 주지 않으면 전체 합계만 건너뛴다
                for x in ET.fromstring(t).iter("item"):
                    y = (x.findtext("year") or "").strip()
                    if re.fullmatch(r"\d{4}\.\d\d", y): e = m.setdefault(y.replace(".", "-"), [0., 0.]); e[0] += float(x.findtext("expDlr") or 0); e[1] += float(x.findtext("expWgt") or 0)      # '총계' 행은 더하지 않는다
            d = sorted(m)
            if d: o += [S(f"exp:{hs}:{cc or 'ALL'}", f"{n} 수출액, {cn}", "백만 달러", "M", d, [round(m[k][0] / 1e6, 2) for k in d]), S(f"wgt:{hs}:{cc or 'ALL'}", f"{n} 수출중량, {cn}", "톤", "M", d, [round(m[k][1] / 1e3, 1) for k in d])]
    return o
def why(e):
    """제공처가 밝힌 거절 이유의 짧은 이름만. 키가 섞일 수 있는 문장은 남기지 않는다"""
    try: b = e.read(4000).decode("utf-8", "replace")
    except Exception: return ""
    m = re.search(r'"code"\s*:\s*"([A-Z_]{4,40})"', b); return ", " + m[1] if m else ""
KT = "https://kosis.kr/openapi/"
def kj(path, **q):
    r = json.loads(get(KT + path + "?" + P.urlencode(dict(apiKey=key("KOSIS_API_KEY"), format="json", jsonVD="Y", orgId="101") | q)))
    if isinstance(r, dict) and r.get("err"):
        if r["err"] in ("10", "11"): raise Wait("KOSIS가 키를 거절했습니다")
        raise OSError(("KOSIS: " + str(r.get("errMsg")))[:70])
    return r
IND = r"^(제조업|.*(반도체|전자 ?부품|전기장비|자동차|화학|1차 ?금속|기계 및 장비|의약품|식료품|운송장비).*)$"
def kosis():
    """시도/산업별 광공업생산지수(DT_1F02001)의 전국 계절조정 생산·출하·재고와 제조업 재고율(DT_1F02013). 한 번에 4만 칸까지라 전국만 고른다"""
    M = kj("statisticsData.do", method="getMeta", type="ITM", tblId="DT_1F02001"); all_ = next((x["ITM_ID"] for x in M if x.get("ITM_NM", "").strip() == "전국"), None); I = [x["ITM_ID"] for x in M if x.get("OBJ_ID") == "ITEM" and "계절조정" in x.get("ITM_NM", "")]
    if not all_ or not I: raise ValueError("KOSIS 표 구성이 달라졌습니다")
    q = dict(method="getList", itmId="".join(i + " " for i in I), prdSe="M", newEstPrdCnt=37); r = kj("Param/statisticsParameterData.do", tblId="DT_1F02001", objL1=all_, objL2="ALL", **q); g = {}
    for x in r:
        n, t = x.get("C2_NM", "").strip(), x.get("ITM_NM", ""); k = next((w for w in ("재고", "출하", "생산") if w in t), None)
        if not k or not re.match(IND, n): continue
        try: g.setdefault((n, k), {})[x["PRD_DE"][:4] + "-" + x["PRD_DE"][4:6]] = float(x["DT"])
        except (ValueError, TypeError): continue                      # '-' 는 자료 없음이다. 0으로 바꾸지 않는다
    if not g: raise ValueError("KOSIS 응답에 쓸 값이 없습니다")
    o = [S(f"kosis:{n}:{k}", f"{n} {k}지수(계절조정)", "2020=100", "M", sorted(m), [m[d] for d in sorted(m)], tbl="시도/산업별 광공업생산지수", note="최근 두 달은 잠정치") for (n, k), m in sorted(g.items(), key=lambda z: (z[0][0] != "제조업", z[0]))[:45]]
    m = {x["PRD_DE"][:4] + "-" + x["PRD_DE"][4:6]: float(x["DT"]) for x in kj("Param/statisticsParameterData.do", tblId="DT_1F02013", objL1="ALL", **q | dict(itmId="ALL")) if re.fullmatch(r"-?[\d.]+", str(x.get("DT")))}
    return ([S("kosis:ratio", "제조업 재고율(재고÷출하)", "%", "M", sorted(m), [m[d] for d in sorted(m)], tbl="제조업 재고율", note="높아지면 만든 것이 덜 팔려 쌓인다는 뜻")] if m else []) + o
def eia():
    k = key("EIA_API_KEY"); o = []
    for sid, id, n, u in (("PET.WCESTUS1.W", "eia:crude", "미국 원유 재고(전략비축유 제외)", "천 배럴"), ("NG.NW2_EPG0_SWO_R48_BCF.W", "eia:gas", "미국 천연가스 저장량", "십억 입방피트"), ("EBA.US48-ALL.D.HL", "eia:load", "미국 본토 전력수요", "MWh")):
        j = json.loads(get(f"https://api.eia.gov/v2/seriesid/{sid}?" + P.urlencode(dict(api_key=k, length=5000)), **{"User-Agent": "MarketScreener/2.4 (personal research)"})); x = sorted((r["period"], float(r["value"])) for r in j["response"]["data"] if r.get("value") is not None)
        if id == "eia:load":                                      # 시간 자료 → 하루 평균(24시간이 다 있는 날만)
            m = {}; [m.setdefault(a[:10], []).append(b) for a, b in x]; x = [(a, round(sum(b) / len(b))) for a, b in sorted(m.items()) if len(b) >= 24]
        if x: o.append(S(id, n, u, "D" if id == "eia:load" else "W", [a for a, _ in x][-160:], [b for _, b in x][-160:], note="날씨와 계절에 크게 좌우됨" if id != "eia:crude" else ""))
    return o
def fsi():
    r = list(csv.DictReader(io.StringIO(get("https://www.financialresearch.gov/financial-stress-index/data/fsi.csv").decode("utf-8-sig"))))[-560:]
    return [S("ofr:" + c, n, "", "D", [x["Date"] for x in r if x.get(c)], [float(x[c]) for x in r if x.get(c)], note="0이 장기 평균, 클수록 긴장") for c, n in (("OFR FSI", "OFR 금융스트레스지수"), ("Credit", "금융스트레스: 신용"), ("Funding", "금융스트레스: 자금조달"))]
def xls(b):
    """옛 엑셀(BIFF8)에서 시트별 숫자 칸만 읽는다 → {시트: {(행, 열): 값}}"""
    ss = 1 << struct.unpack_from("<H", b, 30)[0]; sec = lambda i: b[(i + 1) * ss:(i + 2) * ss]; fat = []; n = struct.unpack_from("<I", b, 44)[0]; dif = [x for x in struct.unpack_from("<109I", b, 76) if x < 0xFFFFFFFA]; [fat.extend(struct.unpack(f"<{ss // 4}I", sec(x))) for x in dif[:n]]
    def chain(i):
        o = []; seen = set()
        while i < 0xFFFFFFFA and i not in seen: seen.add(i); o.append(sec(i)); i = fat[i]
        return b"".join(o)
    d = chain(struct.unpack_from("<I", b, 48)[0]); W = None
    for i in range(0, len(d), 128):
        e = d[i:i + 128]; nm = e[:max(0, struct.unpack_from("<H", e, 64)[0] - 2)].decode("utf-16le", "ignore")
        if nm in ("Workbook", "Book"): W = chain(struct.unpack_from("<I", e, 116)[0])[:struct.unpack_from("<I", e, 120)[0]]
    if not W: raise ValueError("엑셀 형식이 달라졌습니다")
    def rk(v): x = struct.unpack("<d", b"\0\0\0\0" + struct.pack("<I", v & 0xFFFFFFFC))[0] if not v & 2 else float(struct.unpack("<i", struct.pack("<I", v))[0] >> 2); return x / 100 if v & 1 else x
    o, cur, i = {}, {}, 0; bof = {}
    while i + 4 <= len(W):
        t, l = struct.unpack_from("<HH", W, i); r = W[i + 4:i + 4 + l]
        if t == 0x85: off, = struct.unpack_from("<I", r); q, u = r[6], r[7]; bof[off] = r[8:8 + q * (2 if u & 1 else 1)].decode("utf-16le" if u & 1 else "latin1", "ignore")
        elif t == 0x809: cur = o.setdefault(bof.get(i, i), {}) if i in bof else {}
        elif t == 0x203: a, c = struct.unpack_from("<HH", r); cur[a, c] = struct.unpack_from("<d", r, 6)[0]
        elif t == 0x27E: a, c, _, v = struct.unpack_from("<HHHI", r); cur[a, c] = rk(v)
        elif t == 0xBD:
            a, c = struct.unpack_from("<HH", r)
            for z in range((l - 6) // 6): cur[a, c + z] = rk(struct.unpack_from("<I", r, 4 + z * 6 + 2)[0])
        i += 4 + l
    return o
def gscpi():
    RAW = [get("https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx")]; O = xls(RAW[0])
    m = max(O.values(), key=len); v = [m[k] for k in sorted(m) if k[1] == 1 and abs(m[k]) < 10]; M = {n: i for i, n in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
    t = [f"{y.decode()}-{M[a.decode()]:02d}" for a, y in re.findall(rb"\d{1,2}-([A-Z][a-z]{2})-(\d{4})", RAW[0].replace(b"\0", b"")) if a.decode() in M]; d = sorted(set(t))
    if len(d) != len(v) or len(v) < 100: raise ValueError("표 구성이 달라졌습니다")      # 날짜 글자와 숫자의 개수가 맞아야만 쓴다
    return [S("ny:gscpi", "글로벌 공급망 압력지수", "", "M", d[-60:], [round(b, 2) for b in v[-60:]], note="0이 장기 평균, 클수록 병목이 심함. 지난 값도 다시 고쳐진다")]
CAP = {"MSFT": 789019, "GOOGL": 1652044, "AMZN": 1018724, "META": 1326801, "ORCL": 1341439}
def capex():
    """미국 주요 기업의 분기 설비투자(현금흐름표). 누계 공시는 앞 분기를 빼서 분기로 만든다. AI 지출만 따로 추정하지 않는다"""
    o = []; ua = "ThesisDesk research " + (os.getenv("TD_SEC_CONTACT") or "")
    if not os.getenv("TD_SEC_CONTACT"): raise Wait("연락용 이메일 등록 필요")
    for t, c in CAP.items():
        m = {}
        for tag in ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"):
            try: j = json.loads(get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{c:010d}/us-gaap/{tag}.json", **{"User-Agent": ua}))
            except urllib.error.HTTPError as e:
                if e.code == 404: continue
                raise
            for x in j["units"].get("USD", []):
                if x.get("start"): m[x["start"], x["end"]] = max(m.get((x["start"], x["end"]), ("", 0)), (x["filed"], x["val"]))      # 같은 기간은 가장 늦게 낸(정정한) 값
        q = {}
        for (a, b), (f, v) in sorted(m.items(), key=lambda z: z[0][1]):
            n = (D.date.fromisoformat(b) - D.date.fromisoformat(a)).days
            if 80 <= n <= 100: q[b] = (v, f)
            elif n > 100:
                prev = [y for (p, r), (_, y) in m.items() if p == a and 80 <= (D.date.fromisoformat(b) - D.date.fromisoformat(r)).days <= 100]
                if prev and b not in q: q[b] = (v - prev[0], f)
        d = sorted(q)[-9:]
        if d: o.append(S("capex:" + t, t + " 분기 설비투자", "십억 달러", "Q", d, [round(q[x][0] / 1e9, 2) for x in d], filed=[q[x][1] for x in d]))
        time.sleep(.2)
    return o
def alfred():
    """처음 발표된 값(수정 전). 과거 판단을 되짚을 때 지금의 수정된 값 대신 쓴다"""
    k = key("FRED_API_KEY"); o = []
    for i, n, u in (("CPIAUCSL", "미국 소비자물가지수, 첫 발표값", "지수"), ("PAYEMS", "미국 비농업 고용, 첫 발표값", "천 명"), ("INDPRO", "미국 산업생산, 첫 발표값", "지수")):
        q = lambda **a: json.loads(get("https://api.stlouisfed.org/fred/series/observations?" + P.urlencode(dict(series_id=i, api_key=k, file_type="json", observation_start=str(D.date.today() - D.timedelta(days=800))) | a)))["observations"]
        a = [(x["date"][:7], float(x["value"]), x["realtime_start"]) for x in q(output_type=4, realtime_start="1776-07-04", realtime_end="9999-12-31") if x["value"] != "."]; b = {x["date"][:7]: float(x["value"]) for x in q() if x["value"] != "."}
        if a: o.append(S("first:" + i, n, u, "M", [x[0] for x in a], [x[1] for x in a], pub=[x[2] for x in a], now=[b.get(x[0]) for x in a]))
    return o
# id: (이름, 쓰임새, 안내 주소, 받는 함수, 필요한 키, 무료 범위와 한도, 새 값이 나오는 때, 며칠 넘으면 늦은 것)
SRC = {"kofia": ("금융투자협회 증시자금·신용공여", "빚으로 산 주식과 대기 자금의 크기", "https://www.data.go.kr/data/15094809/openapi.do", kofia, "DATA_GO_KR_SERVICE_KEY", "무료. 활용 신청 필요, 개발 계정은 하루 호출 한도 있음", "기준일 다음 영업일 오후 1시 이후", 6),
 "customs": ("관세청 품목·국가별 수출", "반도체·변압기·전선·배터리의 실제 수출", "https://www.data.go.kr/data/15100475/openapi.do", customs, "DATA_GO_KR_SERVICE_KEY", "무료. 활용 신청 필요(증시자금과 따로)", "다음 달 15일 무렵", 50),
 "kosis": ("통계청 제조업 생산·출하·재고", "산업 재고가 쌓이는지 줄어드는지", "https://kosis.kr/openapi/devGuide/devGuide_0201List.do", kosis, "KOSIS_API_KEY", "무료. 회원 가입 뒤 키 신청", "다음 달 말", 70),
 "eia": ("미국 EIA 에너지", "원유·가스 재고와 전력수요", "https://www.eia.gov/opendata/", eia, "EIA_API_KEY", "무료. 이메일로 키 신청", "원유 수요일, 가스 목요일", 12),
 "fsi": ("OFR 금융스트레스지수", "신용·자금조달 위험", "https://www.financialresearch.gov/financial-stress-index/", fsi, None, "무료, 키 없음", "2영업일 뒤", 7),
 "gscpi": ("뉴욕 연은 공급망 압력지수", "운송·제조 병목", "https://www.newyorkfed.org/research/policy/gscpi", gscpi, None, "무료, 키 없음", "매달 초", 70),
 "capex": ("SEC 미국 기업 설비투자", "빅테크 투자가 국내 반도체·전력기기로 이어지는지", "https://www.sec.gov/search-filings/edgar-application-programming-interfaces", capex, None, "무료, 키 없음. GitHub 서버에서는 거절될 수 있음", "분기 실적 공시일", 130),
 "alfred": ("ALFRED 첫 발표값", "나중에 고쳐진 통계로 과거를 판단하지 않기", "https://fred.stlouisfed.org/docs/api/fred/alfred.html", alfred, "FRED_API_KEY", "무료. FRED 키를 그대로 씀", "각 지표 발표일", 60),
 "tsmc": ("TSMC 월매출", "반도체 위탁생산 수요", "https://investor.tsmc.com/english/monthly-revenue/2026", None, None, "자동 수집 허용 여부가 분명하지 않아 직접 입력만 지원", "매달 10일 무렵", 45)}
def inbox(text):
    """CSV 검사: 자료이름,날짜,값[,단위]. 날짜는 YYYY-MM 또는 YYYY-MM-DD. 문제가 있으면 줄 번호와 함께 알린다 → (자료, 오류)"""
    r = list(csv.reader(io.StringIO(text.lstrip("\ufeff")))); bad, g = [], {}
    if not r or [x.strip() for x in r[0][:3]] != ["자료이름", "날짜", "값"]: return [], ["첫 줄은 '자료이름,날짜,값' 이어야 합니다"]
    for i, x in enumerate(r[1:], 2):
        if not any(x): continue
        try:
            n, d, v = x[0].strip(), x[1].strip(), float(x[2].replace(",", "")); D.date.fromisoformat(d if len(d) == 10 else d + "-01")
            if not n or not re.fullmatch(r"\d{4}-\d\d(-\d\d)?", d) or v != v or abs(v) > 1e18: raise ValueError
            q = g.setdefault(n[:60], {"u": (x[3].strip()[:12] if len(x) > 3 else ""), "m": {}})
            if d in q["m"]: bad.append(f"{i}번째 줄: 같은 날짜가 두 번 있습니다"); continue
            q["m"][d] = v
        except (ValueError, IndexError): bad.append(f"{i}번째 줄: 날짜나 값의 형식이 맞지 않습니다")
    return [S("csv:" + n, n, q["u"], "M" if len(next(iter(q["m"]))) == 7 else "D", sorted(q["m"]), [q["m"][k] for k in sorted(q["m"])], hand=1) for n, q in g.items() if q["m"]], bad[:20]
def main(only=None):
    try: old = json.loads((OUT if OUT.exists() else paths.CACHE / "extra.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): old = dict(src=[], series=[])
    o0 = {x["id"]: x for x in old["src"]}; keep = {}; [keep.setdefault(s["src"], []).append(s) for s in old["series"] if not s.get("hand")]; src, ser = [], []; now = int(time.time()); today = D.datetime.now(KST).date()      # 파일로 넣은 값은 매번 파일에서 다시 읽는다
    for id, (n, use, url, f, k, free, when, late) in SRC.items():
        a = o0.get(id, {}); st, msg, new = "ok", "", None
        hand = INBOX / f"{id}.csv"
        if f and (not a.get("at") or now - a["at"] > 6 * 3600 or a.get("st") != "ok" or only):
            try:
                new = f()
                if not new: raise ValueError("받은 값이 없습니다")
            except Wait as e: st, msg = "key", str(e)
            except Exception as e:
                c = getattr(e, "code", None); w = why(e) if c else ""; st, msg = "fail", f"접속이 거절됐습니다(HTTP {c}{w})" if c in (401, 403) else f"응답 오류(HTTP {c})" if c else (str(e)[:80] if type(e) in (OSError, ValueError) else type(e).__name__)
        elif not f: st, msg = "hand", "직접 입력"
        x = [dict(s, src=id) for s in new] if new else keep.get(id, []) if st != "hand" else []; at = now if new else a.get("at")
        if hand.exists():
            h, _ = inbox(hand.read_text(encoding="utf-8")); x = [s for s in x if not s.get("hand")] + [dict(s, src=id) for s in h]
            if h and st in ("key", "hand", "fail"): st, msg = "csv", "내려받은 파일로 채움"
        d = max((s["d"][-1] for s in x), default=None); age = (today - D.date.fromisoformat(d if len(d) == 10 else d + "-28")).days if d else None; v = sum(len(s["v"]) for s in x); mis = sum(q is None for s in x for q in s["v"])
        if st == "ok" and age is not None and age > late: st, msg = "late", f"마지막 값이 {age}일 전입니다"
        src.append(dict(id=id, name=n, use=use, url=url, key=k, free=free, when=when, st=st, msg=msg, d=d, at=at, n=len(x), miss=round(mis / v * 100, 1) if v else None, try_=now)); ser += x; print(n, st, msg, len(x))
    t = OUT.with_name("extra.tmp"); t.write_text(json.dumps(dict(at=now, src=src, series=ser, hs=HS), ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8"); paths.swap(t, OUT)
    if not paths.LOCAL and paths.CACHE.exists(): (paths.CACHE / "extra.json").write_text(OUT.read_text(encoding="utf-8"), encoding="utf-8")      # 배포 때마다 다시 받지 않게 작업 저장소에 남긴다
if __name__ == "__main__": main()
