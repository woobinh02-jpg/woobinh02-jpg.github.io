"""시황·사건·재무·13F 계산 시험. 여기 쓰는 값은 모두 시험용 가상 값이며 화면에 나가지 않는다"""
import datetime as D, math, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pipeline"))
import brief as B, deals as DL, f13 as F, focus as FO, funds as FU, impact as IM, issues as I, research as R, vol as V
KST = D.timezone(D.timedelta(hours=9)); ts = lambda s: int(D.datetime.fromisoformat(s + "+09:00").timestamp())
def ser(v, unit="", live=None, d0="2025-01-01", id="X"): a = D.date.fromisoformat(d0); return dict(id=id, name=id, unit=unit, live=live, d=[str(a + D.timedelta(days=i)) for i in range(len(v))], v=v)
class Vol(unittest.TestCase):
    def test_formula(s):
        c = [100, 101, 99, 102, 103, 101]; r = [math.log(b / a) for a, b in zip(c, c[1:])]; m = sum(r) / 5; s.assertAlmostEqual(V.realized(c, 5), (sum((x - m) ** 2 for x in r) / 4) ** .5 * 252 ** .5 * 100, 10); s.assertIsNone(V.realized(c[1:], 5)); s.assertEqual(V.realized([100] * 6, 5), 0)
    def test_live_bar_excluded(s): s.assertEqual(len(V.closes(ser([1, 2, 3], live=9))), 2)
    def test_percentile_uses_prior_only(s): s.assertEqual(V.pct_of(10, list(range(100))), 11); s.assertIsNone(V.pct_of(1, [1] * 59))
class Rates(unittest.TestCase):
    def mk(s, r5, b5, r20, b20):
        n = 30; f = lambda x5, x20: [2 - x20 / 100] * (n - 20) + [2 - x5 / 100] * 15 + [2.0] * 5; r, b = f(r5, r20), f(b5, b20); r[-1] = b[-1] = 2.0; return {"TIPS10Y": ser(r, "%"), "BEI10Y": ser(b, "%"), "UST10Y": ser([x + y for x, y in zip(r, b)], "%")}
    def test_no_overreading_of_1bp(s): o = FO.rates(s.mk(2, 3, 11, 3)); s.assertEqual([x[:4] for x in o["rows"][:2]], [[5, 5, 2, 3], [20, 14, 11, 3]]); s.assertIn("1bp로 비슷", o["text"]); s.assertIn("20거래일은 +14bp이고 실질금리 쪽", o["text"]); s.assertNotIn("한 가지 이유", o["text"])
    def test_switch_is_told(s): s.assertIn("한 가지 이유로 설명하기 어렵", FO.rates(s.mk(1, 9, 20, 3))["text"])
class Focus(unittest.TestCase):
    def test_units(s):
        m = FO.moves(dict(d=[], v=[2 + i * .001 for i in range(300)], unit="%", per="D")); s.assertEqual(m[1][2], "bp"); s.assertAlmostEqual(m[1][1], .5, 3); s.assertEqual(FO.moves(dict(d=[], v=[100, 110] * 30, unit="원", per="D"))[0][2], "%")
        d = [f"{2024 + i // 12}-{i % 12 + 1:02d}" for i in range(30)]; m = FO.moves(dict(d=d, v=[2.] * 29 + [2.3], unit="%", per="M")); s.assertEqual(m[0][:4], [1, .3, "%p", 100])
    def test_missing_month_is_not_a_one_month_change(s): d = [f"2025-{i:02d}" for i in range(1, 10)] + ["2025-11"]; s.assertEqual([x[0] for x in FO.moves(dict(d=d, v=[1.] * 9 + [5.], unit="%", per="M"))], [3])
class Impact(unittest.TestCase):
    def pair(s, big):
        """닷새마다 지표가 크게 움직이고, 그날 자산도 big 배로 움직인다"""
        x, y = [100.0], [100.0]
        for i in range(1, 400): hot = i % 5 == 0; sg = 1 if i // 5 % 2 else -1; x.append(x[-1] * (1 + sg * (.03 if hot else .002 + i % 7 * .0005))); y.append(y[-1] * (1 + sg * (.01 * big if hot else .01 * (.8 + i % 3 * .2))))
        return ser(x), ser(y, id="^GSPC")
    def go(s, big, k="oil"): a, b = s.pair(big); return IM.measure(k, "CL=F", dict(d=a["d"], v=a["v"], unit="$", per="D"), None, IM.assets({"^GSPC": b}))
    def test_ratio_and_score(s): r = s.go(1.6)["rows"][0]; s.assertAlmostEqual(r["x"], 1.6, 1); s.assertTrue(50 <= r["s"] <= 70); s.assertEqual(r["n"], 50)
    def test_no_reaction_is_zero(s): o = s.go(1.0); s.assertEqual((o["m"], o["v"]), (0, 0))
    def test_never_measures_itself(s): s.assertIsNone(s.go(1.6, "vix"))
    def test_monthly_needs_real_release_dates(s):
        a, b = s.pair(1.6); x = dict(d=["2025-01"], v=[1.], unit="%", per="M"); A = IM.assets({"^GSPC": b}); s.assertIsNone(IM.measure("cpi", "CPILFESL", x, None, A)); o = IM.measure("cpi", "CPILFESL", x, b["d"][100::25], A); s.assertEqual(o["how"], "pub"); s.assertGreater(o["m"], 40)
    def test_korea_reacts_next_trading_day(s): d = ["2026-01-02", "2026-01-05", "2026-01-20"]; s.assertEqual(IM.land(d, ["2026-01-02", "2026-01-05"], True), {"2026-01-05"}); s.assertEqual(IM.land(d, ["2026-01-02", "2026-01-03"], False), {"2026-01-02"})
    def test_yield_in_bp(s): s.assertAlmostEqual(IM.steps([("a", 4.0), ("b", 4.05)], True)[0][1], 5, 6)
    def test_pubs(s): s.assertEqual(R.pubs({"series": [dict(id="first:CPIAUCSL", pub=["2026-01-13"])]}), {"cpi": ["2026-01-13"]}); s.assertEqual(R.pubs(None), {})
class Issue(unittest.TestCase):
    def setUp(s): s.n = I.Names([dict(n="삼성SDI", id="006400.KS"), dict(n="한화시스템", id="272210.KS"), dict(n="동부건설", id="005960.KS"), dict(n="대상", id="001680.KS"), dict(n="우리바이오", id="082850.KQ")])
    def nw(s, t, at="2026-12-30T10:00:00", src="가", u=None): return dict(t=t, u=u or "https://x/" + t, s=src, at=ts(at), g=[], k=[])
    def test_same_event_merges(s):
        c = I.cluster([s.nw("삼성SDI, 1조원 들여 미국 스텔란티스 합작사 지분 전량인수(종합)", src="가"), s.nw("삼성SDI, 美 스텔란티스 보유 합작법인 지분 1조에 인수", src="나"), s.nw("삼성SDI \"미국 계열사에 1조821억원 출자\"", src="다"), s.nw("국고채 금리 대체로 하락")], s.n); s.assertEqual(sorted(len(x["i"]) for x in c), [1, 3])
    def test_different_contracts_stay_apart(s): c = I.cluster([s.nw("한화시스템, 500억 규모 레이더 공급계약 체결"), s.nw("한화시스템, 2300억 규모 레이더 공급계약 체결")], s.n); s.assertEqual(len(c), 2)
    def test_old_repeat_is_new_event(s): s.assertEqual(len(I.cluster([s.nw("한화시스템 레이더 수주"), s.nw("한화시스템 레이더 수주", "2027-01-05T10:00:00")], s.n)), 2)
    def test_amounts(s): s.assertEqual(I.nums("1조821억원 출자"), {("억", 10821)}); s.assertEqual(I.nums("34억 규모"), {("억", 34)}); s.assertTrue(I.near({("억", 10000)}, {("억", 10821)})); s.assertFalse(I.near({("억", 500)}, {("억", 520)}))
    def test_names(s): s.assertEqual(s.n.find("비대상자 삼성SDI가 인수"), ["006400.KS"]); s.assertEqual(s.n.find("우리바이오텍 상장"), [])
    P = {f"2026-12-{d:02d}": v for d, v in zip((21, 22, 23, 24, 28, 29, 30), (100, 101, 102, 103, 104, 110, 121))}
    def test_after_close_is_not_todays_reason(s):
        day, late = I.when(ts("2026-12-29T16:10:00"), "A.KS"); s.assertEqual((day, late), ("2026-12-29", True)); r = I.reaction(s.P, {k: 100 for k in s.P}, {}, day, late, False); s.assertEqual(r["first"], "2026-12-30"); s.assertEqual(r["after"][1][0], 10.0); s.assertAlmostEqual(r["on"], 5.77, 2)
        r = I.reaction(s.P, {k: 100 for k in s.P}, {}, "2026-12-29", False, False); s.assertEqual(r["first"], "2026-12-29")
    def test_after_last_close_waits(s): s.assertEqual(I.reaction(s.P, s.P, {}, "2026-12-30", True, False)["st"], "wait"); s.assertEqual(I.reaction(s.P, s.P, {}, "2027-01-02", False, False)["st"], "wait")
    def test_us_time(s): s.assertEqual(I.when(ts("2026-12-30T07:10:00"), "NVDA"), ("2026-12-29", True))
    def test_correction_attaches_to_original(s):
        f = {"272210.KS": [dict(t="단일판매ㆍ공급계약체결", u="d?rcpNo=20261228000001", d="2026-12-28", by="a"), dict(t="[기재정정]단일판매ㆍ공급계약체결", u="d?rcpNo=20261230000002", d="2026-12-30", by="a"), dict(t="단일판매ㆍ공급계약체결", u="d?rcpNo=20261230000003", d="2026-12-30", by="a")]}
        dl = {"20261228000001": dict(name="레이더", amt=5e10, pct=3.), "20261230000002": dict(name="레이더", amt=6e10, pct=3.6), "20261230000003": dict(name="위성", amt=1e11, pct=6., s="2027-01-01", e="2031-12-31")}
        o = I.build([], f, dl, s.n, lambda i: dict(n="한화시스템"), lambda i: None, ts("2026-12-30T21:00:00")); s.assertEqual(sorted((x["fix"], len(x["items"])) for x in o), [(0, 1), (1, 2)]); s.assertIn("600억", next(x for x in o if x["fix"])["deal"][0]); s.assertIn("한 해 매출로 보면 안", " ".join(next(x for x in o if not x["fix"])["deal"]))
class Deal(unittest.TestCase):
    KQ = "<table><tr><td>1. 판매ㆍ공급계약 내용</td><td>시험 장비</td></tr><tr><td rowspan=8>2. 계약내역</td><td>조건부 계약여부</td><td>미해당</td></tr><tr><td>확정 계약금액</td><td>3,871,324,600</td></tr><tr><td>조건부 계약금액</td><td>-</td></tr><tr><td>계약금액 총액(원)</td><td>3,871,324,600</td></tr><tr><td>최근 매출액(원)</td><td>26,936,831,479</td></tr><tr><td>매출액 대비(%)</td><td>14.37</td></tr><tr><td>3. 계약상대방</td><td>가나 상사</td></tr><tr><td>- 최근 매출액(원)</td><td>-</td></tr><tr><td>5. 계약기간</td><td>시작일</td><td>2026-12-28</td></tr><tr><td>종료일</td><td>2027-07-30</td></tr><tr><td>8. 계약(수주)일자</td><td>2026-12-28</td></tr></table>"
    KS = "<P>정정 전</P><td>2. 계약내역</td><td>계약금액(원)</td><td>1,000</td>" + "<td>1. 판매ㆍ공급계약 구분</td><td>공사수주</td><td>- 체결계약명</td><td>시험 발전소</td><td>2. 계약내역</td><td>계약금액(원)</td><td>30,184,000,000</td><td>최근매출액(원)</td><td>273,192,825,187</td><td>매출액대비(%)</td><td>11.05</td><td>3. 계약상대</td><td>-</td><td>5. 계약기간</td><td>시작일</td><td>2027-02-01</td><td>종료일</td><td>2028-03-31</td><td>7. 계약(수주)일자</td><td>2026-12-24</td>"
    def test_kosdaq(s): o = DL.parse(DL.flat(s.KQ)); s.assertEqual((o["amt"], o["rev"], o["pct"], o["cp"], o["s"], o["e"], o["sign"], o["name"], o["cond"], "chk" in o), (3871324600, 26936831479, 14.37, "가나 상사", "2026-12-28", "2027-07-30", "2026-12-28", "시험 장비", 0, False))
    def test_kospi_after_correction_table(s): o = DL.parse(DL.flat(s.KS)); s.assertEqual((o["amt"], o["pct"], o["cp"], o["name"], o["sign"]), (30184000000, 11.05, None, "시험 발전소", "2026-12-24"))
    def test_unknown_form(s): s.assertIsNone(DL.parse("다른 양식"))
def row(sj, i, nm, th, pv=None, add=None, padd=None, pq=None, bf=None): f = lambda v: None if v is None else f"{v:,}"; return dict(sj_div=sj, account_id=i, account_nm=nm, thstrm_amount=f(th), frmtrm_amount=f(pv), thstrm_add_amount=f(add), frmtrm_add_amount=f(padd), frmtrm_q_amount=f(pq), bfefrmtrm_amount=f(bf))
class Fund(unittest.TestCase):
    T = D.date(2026, 12, 30)
    def store(s):
        an = lambda r, e, n, eq: [row("IS", "ifrs-full_Revenue", "매출액", *[r[2], r[1]], bf=r[0]), row("IS", "dart_OperatingIncomeLoss", "영업이익", e[2], e[1], bf=e[0]), row("IS", "ifrs-full_ProfitLoss", "당기순이익", n[2], n[1], bf=n[0]), row("BS", "ifrs-full_Equity", "자본총계", eq, eq, bf=eq), row("BS", "ifrs-full_CashAndCashEquivalents", "현금및현금성자산", 100, 100, bf=100), row("BS", "-표준계정코드 미사용-", "단기차입금", 200, 200, bf=200), row("BS", "x", "사채", 100, 100, bf=100), row("BS", "x", "사채상환할증금", 999, 999, bf=999), row("CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", 300, 300, bf=300), row("CF", "ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "유형자산의 취득", 100, 100, bf=-100)]
        q = [row("IS", "ifrs-full_Revenue", "매출액", 500, None, 1500, 1200, 400), row("IS", "dart_OperatingIncomeLoss", "영업이익", 90, None, 270, 200, 60), row("IS", "ifrs-full_ProfitLoss", "분기순이익", 70, None, 210, 150, 45), row("IS", "ifrs-full_BasicEarningsLossPerShare", "기본주당이익", 70, None, 210, 150, 50), row("BS", "ifrs-full_CurrentAssets", "유동자산", 900, 800), row("BS", "ifrs-full_CurrentLiabilities", "유동부채", 400, 400), row("BS", "ifrs-full_PropertyPlantAndEquipment", "유형자산", 500, 500), row("BS", "ifrs-full_CashAndCashEquivalents", "현금", 150, 100), row("BS", "ifrs-full_Equity", "자본총계", 1300, 1000), row("BS", "x", "단기차입금", 250, 200), row("BS", "ifrs-full_Inventories", "재고자산", 110, 100)]
        k = lambda x: dict(d=FU.extract(x), no="1", fs="CFS"); return {"A.KS|2025|11011": k(an((1000, 1200, 1600), (150, 180, 260), (100, 130, 200), 1000)), "A.KS|2022|11011": k(an((700, 800, 900), (100, 110, 120), (60, 70, 90), 1000)), "A.KS|2026|11014": k(q)}
    def test_kr_by_hand(s):
        r = FU.kr_rec(s.store(), "A.KS", s.T); s.assertEqual(sorted(r["Y"]), [2020, 2021, 2022, 2023, 2024, 2025]); s.assertEqual(r["ttm"]["ebit"], 260 + 270 - 200); s.assertEqual(r["bs"]["debt"], 250)
        z = dict(secs=[dict(name="기계", x={20: 1}, dsh={20: .5}, up=60)], bench=dict(g60=1)); m, w = FU.metrics(r, dict(s="기계", mc=4000., rsp=90, hi=-3, mx20=5), z, [])
        s.assertAlmostEqual(m["ev"], 4000 + 250 - 150); s.assertAlmostEqual(m["ey"], round(330 / 4100 * 100, 2)); s.assertAlmostEqual(m["roc"], round(330 / (900 - 400 + 500) * 100, 2)); s.assertAlmostEqual(m["eps_g"], 40); s.assertEqual(m["roic_n"], 6); s.assertAlmostEqual(m["roic_min"], round(100 * .75 / 1200 * 100, 2)); s.assertAlmostEqual(m["cagr"], round(((200 / 90) ** (1 / 3) - 1) * 100, 2)); s.assertEqual(m["fcf_pos"], 100)
    def test_missing_holds_not_fails(s): R_ = FU.RULES["list"][1]["rules"]; s.assertEqual(FU.judge({"ebit": 10, "ev": -5}, R_), [True, False, None, None])
    def test_loss_base_has_no_growth(s):
        q = [dict(q="2025-3Q", rev=100, op=1, net=-5), dict(q="2026-3Q", rev=150, op=9, net=8)]; m, w = FU.metrics(None, dict(s="기계"), dict(secs=[], bench={}), q); s.assertNotIn("eps_g", m); s.assertEqual(m["eps_k"], "흑자전환"); s.assertAlmostEqual(m["rev_g"], 50)
    def test_rank_excludes_finance(s): M = {i: dict(ey=a, roc=b, ebit=1) for i, a, b in (("a", 10, 5), ("b", 5, 10), ("c", 20, 20), ("d", 4, 4))}; n = FU.rank_green(M, dict(a="기계", b="기계", c="은행", d="기계"), {"은행"}); s.assertEqual((n, M["a"]["mg"], M["b"]["mg"], M["d"]["mg"], "mg" in M["c"]), (3, 1, 2, 3, False))
    def test_us_q4_from_annual(s):
        F_ = {}; add = lambda k, t, p, v, u="USD": F_.__setitem__(f"{k}|{t}|{u}|{p}", {"1": v})
        for y in (2024, 2025):
            for q in (1, 2, 3): add("ni", "NetIncomeLoss", f"CY{y}Q{q}", 10); add("rev", "Revenues", f"CY{y}Q{q}", 100)
            add("ni", "NetIncomeLoss", f"CY{y}", 50); add("rev", "Revenues", f"CY{y}", 420)
        for q in (1, 2, 3): add("ni", "NetIncomeLoss", f"CY2026Q{q}", 15); add("rev", "Revenues", f"CY2026Q{q}", 130)
        r = FU.us_rec(F_, "1", s.T); s.assertEqual(r["ttm"]["ni"], 45 + 20); s.assertEqual((r["q"]["rev"], r["q"]["rev0"]), (130, 100)); s.assertIsNone(r["bs"]["debt"]); s.assertNotIn("ey", FU.metrics(r, dict(s="정보기술", mc=1e3), dict(secs=[], bench={}), None)[0])
class F13(unittest.TestCase):
    def x(s, *r): return ('<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">' + "".join(f"<infoTable><nameOfIssuer>{n}</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{c}</cusip><value>{v}</value><shrsOrPrnAmt><sshPrnamt>{q}</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>{f'<putCall>{p}</putCall>' if p else ''}</infoTable>" for n, c, v, q, p in r) + "</informationTable>").encode()
    def test_rows_add_and_options_apart(s): t = F.table(s.x(("A", "1", 10, 5, ""), ("A", "1", 20, 10, ""), ("A", "1", 7, 3, "Put"))); s.assertEqual((t["1|"][1:3], t["1|Put"][2]), ([30., 15.], 3.))
    def test_price_rise_is_not_buying(s): r = F.compare({"1|": ["A", 100., 10., "SH", "COM"]}, {"1|": ["A", 200., 10., "SH", "COM"]})["rows"][0]; s.assertEqual((r[6], r[7], r[8]), ("유지", 0, 100))
    def test_split_and_status(s):
        r = F.compare({"1|": ["A", 100., 10., "SH", "COM"], "2|": ["B", 50., 5., "SH", "COM"], "3|": ["C", 9., 9., "SH", "COM"]}, {"1|": ["A", 110., 100., "SH", "COM"], "2|": ["B", 90., 8., "SH", "COM"], "4|": ["D", 5., 1., "SH", "COM"]}); a = {x[1]: x for x in r["rows"]}; s.assertEqual((a["A"][6], a["B"][6], a["D"][6]), ("유지", "확대", "신규")); s.assertIn("분할 10대 1", a["A"][9]); s.assertEqual([x[1] for x in r["out"]], ["C"])
    def test_cusip_change(s): r = F.compare({"1|": ["ACME CORPORATION", 100., 10., "SH", "COM"]}, {"9|": ["ACME CORPORATION", 100., 10., "SH", "COM"]}); s.assertEqual((r["rows"][0][6], r["nout"]), ("유지", 0))
    def test_amendments(s): f = lambda d, a, t: dict(filed=d, no=d, amend=a, t=t); A, N = {"1|": 1}, {"2|": 2}; s.assertEqual(F.merge([f("1", "", A), f("2", "NEW HOLDINGS", N)])[0], {"1|": 1, "2|": 2}); s.assertEqual(F.merge([f("1", "", A), f("2", "RESTATEMENT", N)])[0], N)
class Brief(unittest.TestCase):
    def test_sessions(s): t = lambda x: R.session(D.datetime.fromisoformat(x).replace(tzinfo=KST), 710, 1710); s.assertEqual([t("2026-12-30T07:09"), t("2026-12-30T07:10"), t("2026-12-30T09:00"), t("2026-12-30T17:10"), t("2027-01-02T12:00")], [None, "pre", "live", "close", "close"])
    def test_holidays(s): h, e = B.nyse(2027); s.assertIn(D.date(2027, 3, 26), h); s.assertIn(D.date(2027, 11, 26), e); s.assertFalse(B.trading(D.date(2026, 12, 31))); s.assertIn("연말 휴장", B.closed(D.date(2026, 12, 30))[0]); s.assertEqual(B.nyse(2028)[0].get(D.date(2027, 12, 31)), None)
if __name__ == "__main__": unittest.main()
