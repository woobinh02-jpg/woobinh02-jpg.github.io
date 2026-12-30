"""수집: 장중 봉 제외, 액면분할 감지, 실패 시 직전 결과 유지, 저장본 덮어쓰기 금지"""
import json, pathlib, sys, tempfile, time, unittest, datetime as D
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pipeline"))
from scan import source as S, run as R
NOW = int(time.time())
def chart(days, close, vol, live=False, mul=1):
    ts = [NOW - 86400 * (days - 1 - i) for i in range(days)]; q = dict(open=close, high=[None if c is None else c * 1.01 for c in close], low=[None if c is None else c * .99 for c in close], close=close, volume=vol)
    p = dict(start=NOW - 3600, end=NOW + 3600) if live else dict(start=NOW - 90000, end=NOW - 50000)
    return json.dumps({"chart": {"result": [{"meta": {"gmtoffset": 0, "regularMarketTime": ts[-1], "currentTradingPeriod": {"regular": p}, "longName": "시험"}, "timestamp": ts, "indicators": {"quote": [q]}}]}}).encode()
class Src(unittest.TestCase):
    def setUp(s):
        s.t = tempfile.TemporaryDirectory(); s.p = mock.patch.object(S, "PX", pathlib.Path(s.t.name)); s.p.start()
    def tearDown(s): s.p.stop(); s.t.cleanup()
    def get(s, *a, **k):
        with mock.patch.object(S, "http", return_value=chart(*a, **k)): return S.bars("X", "2y")[0]
    def test_live_excluded(s): s.assertEqual(len(s.get(5, [1, 2, 3, 4, 5.], [9] * 5, live=True)), 4); s.assertEqual(len(s.get(5, [1, 2, 3, 4, 5.], [9] * 5)), 5)
    def test_empty_today(s): s.assertEqual(len(s.get(5, [1, 2, 3, 4, None], [9, 9, 9, 9, 0])), 4)
    def test_merge_split_fail(s):
        with mock.patch.object(S, "http", return_value=chart(30, [100.] * 30, [9] * 30)): S.update(["X"])
        a = S.read("X")["b"]
        with mock.patch.object(S, "http", return_value=chart(30, [100.] * 30, [9] * 30)): S.update(["X"])
        s.assertEqual(S.read("X")["b"], a)                                              # 두 번 실행해도 같다
        calls = []
        def split(u, *x, **k): calls.append(u); return chart(30, [50.] * 30, [18] * 30)
        with mock.patch.object(S, "http", side_effect=split): S.update(["X"])
        s.assertEqual({v[3] for v in S.read("X")["b"].values()}, {50.}); s.assertEqual(len(calls), 2)      # 가격이 달라지면 전체를 다시 받는다
        b = S.read("X")["b"]
        with mock.patch.object(S, "http", side_effect=OSError("끊김")), mock.patch.object(S.time, "sleep"): bad = S.update(["X"])
        s.assertEqual(bad[0][0], "X"); s.assertEqual(S.read("X")["b"], b)
class Keep(unittest.TestCase):
    def test_failure_keeps_last(s):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); k = t / "keep"; k.mkdir(); (k / "latest-KR.json").write_text('{"ok":1}')
            with mock.patch.object(R, "OUT", t / "out"), mock.patch.object(R, "KEEP", k), mock.patch.object(R, "build", side_effect=RuntimeError("시험")), mock.patch.object(sys, "argv", ["run"]): R.main()
            s.assertEqual((t / "out/latest-KR.json").read_text(), '{"ok":1}')
    def test_saved_not_overwritten(s): s.assertIn("if not f.exists():", pathlib.Path(R.__file__).read_text())
class OldDates(unittest.TestCase):
    def test_before_1970(self):
        """윈도우에서 IBM·코카콜라·S&P 500 이 모두 실패했던 원인"""
        import paths
        self.assertEqual(str(paths.utc(-252322200).date()), "1962-01-02"); self.assertEqual(str(paths.utc(0)), "1970-01-01 00:00:00+00:00")


class Dst(unittest.TestCase):
    def test_summer_midnight(self):
        """겨울 시차(-5시간)로 여름 자정 봉을 읽어도 날짜가 하루 밀리지 않는다"""
        import collect, datetime as D
        ts = lambda *a: int(D.datetime(*a, tzinfo=D.timezone.utc).timestamp()); d = collect.bars([ts(2026, 7, 6, 4), ts(2026, 12, 7, 5), ts(2026, 7, 7, 13, 30)], [1, 2, 3], -18000); self.assertEqual(list(d), ["2026-07-06", "2026-12-07", "2026-07-07"])
if __name__ == "__main__": unittest.main()
