"""python -m unittest discover -s tests   (여기 쓰는 가격은 모두 시험용 가상 값이며 화면에 나가지 않는다)"""
import pathlib, sys, unittest, math, json, warnings
import numpy as np
warnings.filterwarnings("ignore"); sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pipeline"))
from scan import calc, stage, score, build, sector as SC
NAN = float("nan"); P = stage.PARAM["KR"]
class Calc(unittest.TestCase):
    def test_formula(s):
        a, b = calc.ret(110, 100), calc.ret(105, 100)
        s.assertAlmostEqual(a, 10); s.assertAlmostEqual(calc.excess(a, b), 5); s.assertAlmostEqual(calc.rs_index(110, 105, 100, 100), 104.7619, 3)
    def test_pct_tie_missing(s):
        p = calc.pct(np.array([1, 2, 2, 3, NAN]), 2); s.assertEqual(p[1], p[2]); s.assertEqual(p[0], 0); s.assertEqual(p[3], 100); s.assertTrue(math.isnan(p[4]))
        s.assertTrue(np.isnan(calc.pct(np.array([1., 2.]), 20)).all())
    def test_rank_tie(s): s.assertEqual(calc.rank_desc(np.array([5, 9, 9, 1.])).tolist(), [3, 1, 1, 4])
class Grade(unittest.TestCase):
    def test_s_needs_both(s):
        s.assertEqual(score.grade(92, 95, 95)[0], "S"); g, why = score.grade(92, 95, 80); s.assertEqual(g, "A"); s.assertIn("거래대금", why); s.assertEqual(score.grade(92, NAN, 95)[0], "A")
    def test_edges(s): s.assertEqual([score.grade(x, 99, 99)[0] for x in (90, 89.99, 80, 70, 60, 59.9)], ["S", "A", "A", "B", "C", "D"])
    def test_weights(s):
        s.assertEqual(sum(m[2] for m in score.MODEL), 100); [s.assertEqual(sum(v[1] for v in m[3]), 100, m[0]) for m in score.MODEL]
def path(moves, vols, base=100., n0=70):
    """평평한 70일 뒤 moves(종가 변화율 %) 를 잇는다. 고가 부근 마감"""
    c = [base * (1 + .002 * (i % 2)) for i in range(n0)]; v = [1000.] * n0
    for m, q in zip(moves, vols): c.append(c[-1] * (1 + m / 100)); v.append(1000. * q)
    o = [c[0]] + c[:-1]; h = [max(a, b) * 1.001 for a, b in zip(o, c)]; l = [min(a, b) * .999 for a, b in zip(o, c)]
    return o, h, l, c, v, [100.] * len(c)
def go(m, q): return stage.run(*path(m, q), P)[70:]
class Stage(unittest.TestCase):
    def test_first_burst_once(s):
        r = go([10, 5, 6, 7, 5], [5, 4, 4, 4, 4]); s.assertEqual(r[0]["stage"], 1); s.assertEqual(sum(x["new"] for x in r), 1); s.assertEqual(r[1]["stage"], 2); s.assertIn("통과", r[1]["note"])
    def test_needs_value(s): s.assertNotEqual(go([10], [1.2])[0]["stage"], 1)
    def test_fail_and_first_day_kept(s):
        r = go([10, -12], [5, 3]); s.assertEqual(r[0]["stage"], 1); s.assertIn("실패", r[1]["note"]); s.assertEqual(go([10], [5])[0], r[0])
    def test_wait_then_pass(s):
        r = go([10, -7, 8], [5, 1, 2]); s.assertIn("대기", r[1]["note"]); s.assertIn("통과", r[2]["note"])
    def test_correction_and_again(s):
        r = go([10, 5, 5, -9, -1, 6, 8], [5, 4, 3, 1, 1, 2, 6]); st = [x["stage"] for x in r]; s.assertEqual(st[3], 4); s.assertIn("첫 조정", r[3]["note"]); s.assertIn(5, st[5:])
    def test_hot(s): s.assertIn(6, [x["stage"] for x in go([20, 12, 12, 10, 8], [5, 5, 5, 5, 5])])
    def test_weak(s): s.assertIn(7, [x["stage"] for x in go([10, 5, -8, -9], [5, 4, 1, 1])])
    def test_restart_after_fail(s):
        r = go([10, -12, 0, 0, 0, 18], [5, 3, 1, 1, 1, 9]); s.assertEqual(sum(x["new"] for x in r), 2)
    def test_split_not_burst(s):
        r = go([400], [9])[0]; s.assertEqual(r["stage"], -1); s.assertIn("기업행동", r["note"])
    def test_halt(s):
        o, h, l, c, v, b = path([10, 0, 5], [5, 0, 3]); o[71] = h[71] = l[71] = c[71] = NAN; v[71] = 0; r = stage.run(o, h, l, c, v, b, P)[70:]
        s.assertEqual(r[1]["stage"], 1); s.assertTrue(r[1]["halt"]); s.assertIn("통과", r[2]["note"])
    def test_short(s): s.assertEqual({x["stage"] for x in stage.run(*path([], [], n0=40), P)}, {-2})
    def test_no_lookahead(s):
        rng = np.random.default_rng(3); m = (rng.normal(.2, 3, 200)).tolist(); q = np.exp(rng.normal(0, .7, 200)).tolist(); full = stage.run(*path(m, q), P)
        for k in (20, 77, 150): s.assertEqual(stage.run(*path(m[:k], q[:k]), P), full[:70 + k])
def market(T=300, N=40, seed=1, cut=None):
    g = np.random.default_rng(seed); r = g.normal(.05, 2, (T, N)); C = 100 * np.cumprod(1 + r / 100, 0); O = np.vstack([C[:1], C[:-1]]); H = np.maximum(O, C) * 1.004; L = np.minimum(O, C) * .996; V = np.exp(g.normal(10, .5, (T, N))); B = 1000 * np.cumprod(1 + g.normal(.03, 1, T) / 100)
    A = np.array([O, H, L, C, V]); rows = [dict(id=f"T{j}", name=f"시험{j}", sector="ABCD"[j % 4], exch="X") for j in range(N)]; days = [str(np.datetime64("2025-01-01") + i) for i in range(T)]; k = cut or T
    return rows, days[:k], A[:, :k].copy(), B[:k], g.uniform(1e6, 1e9, N)
class Whole(unittest.TestCase):
    @classmethod
    def setUpClass(c): c.M = build.Market("KR", *market(), minval=0)
    def test_rank_order(s):
        T = 299; j = np.argsort(s.M.rank[T]); x = s.M.total[T][j][:int(s.M.ok[T].sum())]; s.assertTrue((np.diff(x) <= 1e-9).all()); s.assertEqual(int(np.nanmin(s.M.rank[T])), 1)
    def test_past_unchanged(s):
        """뒤에 날이 더 붙어도 과거의 점수·순위·단계가 바뀌지 않는다"""
        m = build.Market("KR", *market(cut=280), minval=0); np.testing.assert_allclose(m.total[200:], s.M.total[200:280], rtol=1e-9); np.testing.assert_array_equal(m.rank[200:], s.M.rank[200:280]); np.testing.assert_array_equal(m.stage, s.M.stage[:280]); np.testing.assert_array_equal(m.lead[200:], s.M.lead[200:280])
    def test_missing_not_zero(s):
        r, d, A, B, sh = market(); sh = sh.copy(); sh[5] = NAN; A[:, :260, 7] = NAN; m = build.Market("KR", r, d, A, B, sh, minval=0); x = m.row(299, 5); s.assertLess(x["cv"], 100); s.assertTrue(x["ok"]); s.assertIsNone(x["mc"]); y = m.row(299, 7); s.assertFalse(y["ok"]); s.assertIsNone(y["rk"]); s.assertIn("이력 부족", y["miss"])
    def test_liquidity(s):
        """거래대금 기준 미달 종목은 순위·백분위·섹터 평균에서 빠지고, 행과 수익률은 남는다"""
        r, d, A, B, sh = market(); A[4][:, 3] = 1.; m = build.Market("KR", r, d, A, B, sh, minval=1e4); x = m.row(299, 3); s.assertFalse(x["ok"]); s.assertTrue(x["low"]); s.assertIsNone(x["rk"]); s.assertIsNotNone(x["r20"]); s.assertEqual(int(m.ok[299].sum()), 39)
        A2 = A.copy(); A2[:4, 280:, 3] *= 5; n = build.Market("KR", r, d, A2, B, sh, minval=1e4); np.testing.assert_allclose(n.total[299], m.total[299]); np.testing.assert_allclose(n.sidx[299], m.sidx[299])
    def test_no_down_day(s):
        r, d, A, B, sh = market(); B = np.linspace(1000, 2000, 300); m = build.Market("KR", r, d, A, B, sh, minval=0); s.assertTrue(np.isnan(m.f["down"][299]).all()); s.assertTrue(np.isfinite(m.comp["defense"][299]).all())
    def test_after_pending(s):
        a = s.M.after(295, 0); s.assertIsNotNone(a["h"][1]); s.assertIsNone(a["h"][5])
    def test_fresh_unknown_when_short(s): s.assertIsNone(s.M.row(s.M.t0 + 3, 0)["fresh"])
    def test_recount(s):
        b = s.M.breadth(299); r = s.M.f["r1"][299]; s.assertEqual((b["up"], b["dn"], b["n"]), (int((r > 0).sum()), int((r < 0).sum()), 40))
class Sector(unittest.TestCase):
    """섹터 12개. 섹터 0은 꾸준히 강하고 섹터 1은 꾸준히 약하다"""
    @classmethod
    def mk(c, T=300, cut=None, drift=(.6, -.6), bench=.03):
        g = np.random.default_rng(5); K, n = 12, 6; N = K * n; sec = np.repeat(np.arange(K), n); r = g.normal(.05, 1, (T, N)); r[:, sec == 0] += drift[0]; r[:, sec == 1] += drift[1]
        C = 100 * np.cumprod(1 + r / 100, 0); O = np.vstack([C[:1], C[:-1]]); V = np.exp(g.normal(10, .3, (T, N))); V[:, ::n] *= 9; V[:, 1::n] *= 8; A = np.array([O, np.maximum(O, C) * 1.004, np.minimum(O, C) * .996, C, V]); B = 1000 * np.cumprod(1 + (g.normal(0, .3, T) + bench) / 100); k = cut or T
        return build.Market("KR", [dict(id=f"T{j}", name=f"시험{j}", sector=f"S{sec[j]:02d}", exch="X") for j in range(N)], [str(np.datetime64("2025-01-01") + np.timedelta64(i, "D")) for i in range(k)], A[:, :k].copy(), B[:k], g.uniform(1e6, 1e9, N), minval=0)
    @classmethod
    def setUpClass(c): c.M = c.mk()
    def test_weights(s): s.assertEqual(sum(m[2] for m in SC.MODEL), 100); [s.assertEqual(sum(v[1] for v in m[3]), m[2]) for m in SC.MODEL]
    def test_strong_first_weak_last(s): r = s.M.pw["rank"][299]; s.assertLessEqual(r[0], 2); s.assertGreaterEqual(r[1], 10); s.assertIn(SC.state(s.M.pw, 299, 0)[0], ("주도 유지", "주도력 확대", "주도력 둔화")); s.assertEqual(SC.state(s.M.pw, 299, 1)[0], "비주도")
    def test_losing_to_market_is_never_leading(s): m = s.mk(bench=1.5); s.assertFalse(m.pw["inn"][100:].any())
    def test_leader_is_qualified_when_chosen(s):
        """새로 뽑힌 날의 선도주는 언제나 자격이 있다. 자격을 잃으면 3거래일 안에 바뀌거나 비워진다"""
        L, el = s.M.lead, s.M.el
        for k in range(L.shape[1]):
            for t in range(s.M.t0 + 3, 300):
                i = L[t, k]
                if i >= 0 and i != L[t - 1, k]: s.assertTrue(el[t, i])
                if i >= 0 and L[t - 1, k] == i and L[t - 2, k] == i: s.assertTrue(el[t - 2:t + 1, i].any())
    def test_no_leader_in_falling_sector(s): m = s.mk(drift=(.6, -3)); s.assertTrue((m.lead[150:, 1] == -1).mean() > .95)
    def test_past_unchanged(s): m = s.mk(cut=280); np.testing.assert_array_equal(m.lead, s.M.lead[:280][:, :]) if m.t0 == s.M.t0 else np.testing.assert_allclose(m.pw["score"][150:], s.M.pw["score"][150:280]); np.testing.assert_allclose(m.pw["score"][200:], s.M.pw["score"][200:280])
    def test_cap_weighted(s):
        r = np.array([[0., 0, 0], [10, 0, 0]]); w = SC.weighted(r, np.array([[8., 1, 1], [8, 1, 1]]), np.ones((2, 3), bool), np.zeros(3, int), 1); s.assertAlmostEqual(w[1, 0], 8); s.assertTrue(np.isnan(SC.weighted(r, np.array([[8., NAN, 1]] * 2), np.ones((2, 3), bool), np.zeros(3, int), 1)[1, 0]))
    def test_row_and_sectors_serialise(s): z = s.M.sectors(299); json.dumps(z, allow_nan=False); s.assertEqual(len(z[0]["lp"]), 4)
if __name__ == "__main__": unittest.main()
