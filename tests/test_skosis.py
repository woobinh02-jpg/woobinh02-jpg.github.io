"""통계청·EIA·SEC 받기: 실제 응답 모양을 흉내 낸 시험"""
import io, json, os, pathlib, sys, unittest, urllib.error, urllib.parse as P
from unittest import mock
R = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R / "pipeline")]
import extra as X
from scan import source
META = [dict(OBJ_ID="A", ITM_ID="00", ITM_NM="전국"), dict(OBJ_ID="A", ITM_ID="11", ITM_NM="서울특별시")] + [dict(OBJ_ID="ITEM", ITM_ID=f"T{i}", ITM_NM=n) for i, n in enumerate(("생산지수(원지수)", "생산자제품 재고지수(원지수)", "생산지수(계절조정)", "생산자제품 출하지수(계절조정)", "생산자제품 재고지수(계절조정)"), 1)]
class T(unittest.TestCase):
    def setUp(s): s.e = mock.patch.dict(os.environ, dict(KOSIS_API_KEY="k", EIA_API_KEY="e")); s.e.start(); s.u = []
    def tearDown(s): s.e.stop()
    def web(s, u, **h):
        s.u.append(u); q = dict(P.parse_qsl(P.urlsplit(u).query))
        if q["method"] == "getMeta": return json.dumps(META).encode()
        if q["tblId"] == "DT_1F02013": return json.dumps([dict(PRD_DE="202611", DT="108.3"), dict(PRD_DE="202610", DT="103.7")]).encode()
        N = {"T3": "생산지수(계절조정)", "T4": "생산자제품 출하지수(계절조정)", "T5": "생산자제품 재고지수(계절조정)"}
        return json.dumps([dict(C1_NM="전국", C2_NM=c, ITM_NM=N[t], PRD_DE=d, DT=v) for c in ("총지수", "제조업", "전자부품, 컴퓨터, 영상, 음향 및 통신장비 제조업", "광업") for t in q["itmId"].split() for d, v in (("202610", "100.5"), ("202611", "-" if c == "광업" else "119.2"))]).encode()
    def test_kosis(s):
        with mock.patch.object(X, "get", s.web): r = X.kosis()
        s.assertEqual(r[0]["name"], "제조업 재고율(재고÷출하)"); s.assertEqual(r[0]["v"], [103.7, 108.3]); n = [x["name"] for x in r]; s.assertIn("제조업 재고지수(계절조정)", n); s.assertFalse([x for x in n if "총지수" in x or x.startswith("광업")]); s.assertEqual(len(r), 7)
        q = dict(P.parse_qsl(P.urlsplit(s.u[1]).query)); s.assertEqual((q["objL1"], q["objL2"], q["itmId"].split()), ("00", "ALL", ["T3", "T4", "T5"]))
    def test_kosis_error(s):
        with mock.patch.object(X, "get", lambda u, **h: b'{"err":"11","errMsg":"x"}'), s.assertRaises(X.Wait): X.kosis()
        with mock.patch.object(X, "get", lambda u, **h: b'{"err":"30","errMsg":"no data"}'), s.assertRaises(OSError): X.kosis()
    def test_reason_has_no_secret(s):
        e = urllib.error.HTTPError("u?api_key=SECRET", 403, "x", None, io.BytesIO(b'{"error":{"code":"API_KEY_INVALID","message":"SECRET"}}')); s.assertEqual(X.why(e), ", API_KEY_INVALID"); s.assertEqual(X.why(urllib.error.HTTPError("u", 403, "x", None, io.BytesIO(b"<html>SECRET"))), "")
    def test_sec_needs_contact(s):
        with mock.patch.dict(os.environ): os.environ.pop("TD_SEC_CONTACT", None); s.assertRaises(X.Wait, X.capex)
        with mock.patch.object(source.U, "urlopen", side_effect=AssertionError), s.assertRaises(urllib.error.HTTPError): source.http("https://data.sec.gov/x", ua="ThesisDesk research ")
if __name__ == "__main__": unittest.main()
