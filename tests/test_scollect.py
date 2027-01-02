"""새해 첫 고시 전에 올해 재무부 파일이 없어도(404) 작년 금리를 잃지 않는지 확인"""
import datetime as D, json, pathlib, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pipeline"))
import collect
Y = D.date.today().year
def run(bad, code):
    def get(u):
        yy = int(u.split("/all?")[0][-4:])
        if yy == bad: raise collect.U.HTTPError(u, code, "x", {}, None)
        return f'Date,"2 Yr","10 Yr","30 Yr","10 YR"\n12/31/{yy},4.9,5.21,5.5,2.9\n'
    with tempfile.TemporaryDirectory() as t:
        out = pathlib.Path(t) / "series.json"; (out.parent / "config.json").write_text('{"sectors":{}}')
        px = ({"2026-01-02": 1.0}, None, 0, "x")
        with mock.patch.multiple(collect, OUT=out, get=get, yahoo=lambda *a: px), mock.patch.object(collect.time, "sleep"), mock.patch.dict("os.environ", {"ECOS_API_KEY": ""}), mock.patch("builtins.print"): collect.main()
        j = json.loads(out.read_text()); return {s["id"]: s for s in j["series"]}, j["failed"]
class T(unittest.TestCase):
    def test_no_file_for_new_year(self):
        s, bad = run(Y, 404); self.assertEqual((s["UST10Y"]["d"], s["UST10Y"]["v"], bad), ([f"{Y-1}-12-31"], [5.21], []))
    def test_other_errors_still_fail(self):
        self.assertIn("UST10Y", run(Y, 500)[1]); self.assertIn("UST10Y", run(Y - 1, 404)[1])
if __name__ == "__main__": unittest.main()
