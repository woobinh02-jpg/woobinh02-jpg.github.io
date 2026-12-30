"""외부 자료 연결: 주소 제한, CSV 검사, 수출 통계 해석, 주제 집계, 사례 계산. 네트워크를 쓰지 않는다"""
import datetime as D, json, os, pathlib, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
import cases, extra as X, topics as TP
class Extra(unittest.TestCase):
    def test_hosts(self):
        for u in ("http://apis.data.go.kr/x", "https://evil.com/", "https://127.0.0.1/", "https://apis.data.go.kr.evil.com/"):
            with self.assertRaises(OSError): X.get(u)
        with self.assertRaises(OSError): X.Same().redirect_request(None, None, 302, "", {}, "https://evil.com/")
    def test_csv(self):
        s, b = X.inbox("자료이름,날짜,값,단위\nTSMC 월매출,2026-10,\"1,250\",억\nTSMC 월매출,2026-11,300,억\n"); self.assertEqual((b, s[0]["v"], s[0]["d"], s[0]["unit"]), ([], [1250., 300.], ["2026-10", "2026-11"], "억"))
        for t in ("날짜,값\n", "자료이름,날짜,값\na,2026-13,1", "자료이름,날짜,값\na,2026-11,x", "자료이름,날짜,값\na,2026-11,1\na,2026-11,2"): self.assertTrue(X.inbox(t)[1])
    def test_customs(self):
        """'총계' 행은 더하지 않고, 나라별 행은 달마다 합친다"""
        xml = "<r><items><item><year>총계</year><expDlr>999</expDlr><expWgt>9</expWgt></item><item><year>2026.10</year><expDlr>2000000</expDlr><expWgt>1000</expWgt></item><item><year>2026.10</year><expDlr>1000000</expDlr><expWgt>3000</expWgt></item></items></r>"
        with mock.patch.object(X, "portal", return_value=xml), mock.patch.object(X, "HS", X.HS[:1]): s = X.customs()
        self.assertEqual((s[0]["d"], s[0]["v"], s[1]["v"]), (["2026-10"], [6.0], [8.0]))      # 두 번(1년씩) 불러 같은 달이 겹치면 합쳐지므로 시험에서는 두 배
    def test_no_key(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(X, "OUT", pathlib.Path(t) / "extra.json"), mock.patch.object(X, "INBOX", pathlib.Path(t)), mock.patch.object(X.paths, "CACHE", pathlib.Path(t) / "none"), mock.patch.object(X, "get", side_effect=OSError("끊김")), mock.patch.dict(os.environ, {}, clear=False), mock.patch("builtins.print"):
            [os.environ.pop(k, None) for k in ("DATA_GO_KR_SERVICE_KEY", "KOSIS_API_KEY", "EIA_API_KEY", "FRED_API_KEY")]; (pathlib.Path(t) / "customs.csv").write_text("자료이름,날짜,값\n변압기,2026-11,5", encoding="utf-8"); X.main(); z = {s["id"]: s for s in json.loads(X.OUT.read_text(encoding="utf-8"))["src"]}
        self.assertEqual((z["kofia"]["st"], z["customs"]["st"], z["fsi"]["st"], z["tsmc"]["st"]), ("key", "csv", "fail", "hand"))
class Case(unittest.TestCase):
    def test_yoy3(self):
        d = [f"{2025 + k // 12}-{k % 12 + 1:02d}" for k in range(15)]; s = dict(d=d, v=[1] * 12 + [2, 2, 2]); self.assertEqual(cases.yoy3(s), 100.); self.assertIsNone(cases.yoy3(dict(d=d[:5] + d[6:] + ["2026-05"], v=s["v"])))
    def test_unit_price_reading(self):
        d = [f"{2025 + k // 12}-{k % 12 + 1:02d}" for k in range(15)]; m = lambda i, k: dict(id=i, name=i, d=d, v=[1.] * 12 + [k] * 3, src="customs", unit=""); c = cases.build(dict(series=[m("exp:850423:US", 2.), m("wgt:850423:US", 1.25)], src=[]), {"HG=F": dict(d=["a"] * 61, v=[1.] * 60 + [1.2])}, None)[1]; self.assertEqual(c["rows"][2]["v"], 60.0); self.assertIn("비용 전가", c["read"])
class Topic(unittest.TestCase):
    def go(self, today, past, hour=12, srcs=("가", "나")):
        K = TP.KST; now = D.datetime(2026, 12, 23, hour, tzinfo=K); st = {}; I = []; row = {"A": ("KR", dict(s="반도체"))}; day = now.date(); ds = []
        while len(ds) < 20:
            day -= D.timedelta(days=1)
            if day.weekday() < 5: ds.append(day)
        for d in ds:
            for k in range(past): st[f"{d}{k}"] = [str(d), int(D.datetime(d.year, d.month, d.day, 9 if k % 2 == 0 else 20, tzinfo=K).timestamp()), ["반도체"], ["A"], list(srcs), "기타"]
        for k in range(today): I.append(dict(id=f"t{k}", at=int(now.timestamp()) - 60, ids=["A"], src=list(srcs[:1]), kind="기타", t="제목"))
        return TP.build(I, now, row, TP.update(I, now, row, st))
    def test_same_time_median(self): r = self.go(6, 4); e = next(x for x in r["list"] if x["t"] == "s"); self.assertEqual((e["n"], e["med"], e["x"]), (6, 2, 3.0))      # 20시 기사는 12시 비교에서 빠진다
    def test_new_when_zero(self): e = self.go(3, 0); self.assertEqual(e["list"][0]["med"], None)
    def test_source_outage(self): self.assertTrue(self.go(2, 2, srcs=("가", "나", "다"))["thin"])
if __name__ == "__main__": unittest.main()
