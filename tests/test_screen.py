"""조건 검색 지표. 가격은 모두 시험용 가상 값이다"""
import pathlib, sys, unittest
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pipeline"))
from scan import tech as X
def bars(c, v=None): c = np.array(c, float); return c.copy(), c * 1.01, c * .99, c, np.array(v if v is not None else [1000.] * len(c), float)
days = lambda n: [str(np.datetime64("2026-01-01") + np.timedelta64(i, "D")) for i in range(n)]
run = lambda c, v=None: X.one(*bars(c, v), days(len(c)))
class Tech(unittest.TestCase):
    def test_ma_gap(s):
        z = run([100.] * 19 + [120.]); s.assertAlmostEqual(z["g20"], (120 / 101 - 1) * 100, 6); s.assertIsNone(z["g60"]); s.assertIsNone(z["arr"])
    def test_array_and_streak(s):
        z = run([100 + i for i in range(130)]); s.assertEqual(z["arr"], 1); s.assertEqual(z["ds"], 0); s.assertEqual(z["us"], 59); s.assertEqual(z["rsi"], 100); s.assertEqual(run([300 - i for i in range(130)])["arr"], -1)
    def test_rsi_flat_and_known(s):
        s.assertEqual(run([100.] * 30)["rsi"], 50); s.assertIsNone(run([100.] * 14)["rsi"])
        c = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28]; s.assertAlmostEqual(X.rsi(np.array(c)), 70.46, 1)      # 널리 쓰는 Wilder 예제
    def test_cross_days(s):
        c = [100 - i * .5 for i in range(60)] + [90, 95, 100]; z = run(c); s.assertIsNotNone(z["up20"]); s.assertLessEqual(z["up20"], 2); s.assertIsNone(run([100.] * 80)["gc5"])
        c += [101] * 3; s.assertEqual(run(c)["up20"], z["up20"] + 3)
    def test_break_uses_prior_days_only(s): z = run([100.] * 25 + [102.]); s.assertAlmostEqual(z["h20"], (102 / 101 - 1) * 100, 6)
    def test_half_back(s): z = run([100.] * 60 + [200, 150, 100, 150]); s.assertAlmostEqual(z["dd"], -50); s.assertAlmostEqual(z["rt"], 50)
    def test_no_future(s):
        c = list(100 + np.cumsum(np.sin(np.arange(150)))); s.assertEqual(run(c[:120]), run(c[:120])); a = X.table(days(150), np.array(bars(c))[:, :, None], ["A"]); s.assertEqual(len(a["A"]), len(X.COLS))
    def test_halt_is_absent_not_zero(s):
        A = np.array(bars([100.] * 40))[:, :, None]; A[4, -1] = 0; s.assertEqual(X.table(days(40), A, ["A"]), {}); A = np.array(bars([100.] * 5))[:, :, None]; r = dict(zip(X.COLS, X.table(days(5), A, ["A"])["A"])); s.assertIsNone(r["g20"]); s.assertIsNone(r["macd"])
    def test_corporate_action_cuts_history(s):
        c = [1000.] * 80 + [100.] * 10; r = dict(zip(X.COLS, X.table(days(90), np.array(bars(c))[:, :, None], ["A"])["A"])); s.assertEqual(r["brk"], 9); s.assertEqual(r["r3"], 0); s.assertIsNone(r["r10"]); s.assertIsNone(r["g20"])
    def test_macd_needs_history(s): s.assertIsNone(run([100.] * 34)["macd"]); s.assertEqual(run([100 + i ** 1.5 for i in range(60)])["macd"], 1)
if __name__ == "__main__": unittest.main()
