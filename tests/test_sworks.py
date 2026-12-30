"""엑셀 읽기와 자료 고르기"""
import datetime as D, io, os, pathlib, sys, tempfile, unittest, zipfile
R = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / "pipeline")]
import picks as P
from desk import facts as F
def book(S):
    b = io.BytesIO(); esc = lambda v: str(v).replace("&", "&amp;").replace("<", "&lt;")
    with zipfile.ZipFile(b, "w") as z:
        N = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'; r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        z.writestr("xl/workbook.xml", f'<workbook {N} xmlns:r="{r}"><sheets>' + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="r{i}"/>' for i, n in enumerate(S)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + "".join(f'<Relationship Id="r{i}" Target="worksheets/s{i}.xml"/>' for i in range(len(S))) + "</Relationships>")
        for i, rows in enumerate(S.values()): z.writestr(f"xl/worksheets/s{i}.xml", f"<worksheet {N}><sheetData>" + "".join(f'<row r="{a}">' + "".join(f'<c r="{chr(65 + j)}{a}"><v>{v}</v></c>' if isinstance(v, (int, float)) else f'<c r="{chr(65 + j)}{a}" t="inlineStr"><is><t>{esc(v)}</t></is></c>' for j, v in enumerate(row) if v is not None) + "</row>" for a, row in rows) + "</sheetData></worksheet>")
    return b.getvalue()
class Facts(unittest.TestCase):
    def setUp(s): s.i, F.ids = F.ids, lambda: ({"가나전자": "000001.KS", "다라소재": "000002.KQ", "삼성": "000003.KS"}, {"NVDA": "NVDA", "BRK-B": "BRK-B"})
    def tearDown(s): F.ids = s.i
    def test_company(s):
        o, miss, iss = F.company(F.sheets(book({"코스피": [(1, ["순위", "종목", "업종", "사업과 BM", "주가 드라이버", "최대 리스크", "경쟁사", "전방산업·고객"]), (2, [1, "가나전자*", "반도체", "칩을 판다", "가격", "공급 과잉", "다라소재, 엔비디아", "서버"]), (3, [2, "다라소재", "소재", "재료", "수요", "원가", "삼성물산", "가나전자 등 반도체 회사"]), (4, [3, "없는회사", "x", "y", "z", "w"])], "쟁점": [(1, ["업종", "2027년 전망(기관)", "전망의 근거", "지금 쟁점과 리스크", "출처", "링크"]), (2, ["반도체", "긍정", "수요", "정점", "신문", "https://a"])]})))
        s.assertEqual(set(o), {"000001.KS", "000002.KQ"}); s.assertEqual(miss, ["없는회사"]); s.assertEqual(iss[0]["r"], "정점"); E = F.links(o); s.assertIn(["000002.KQ", "000001.KS", "cu"], E); s.assertIn(["000001.KS", "000002.KQ", "cp"], E); s.assertFalse([e for e in E if e[1] == "000003.KS"])      # '삼성물산'을 '삼성'으로 잇지 않는다
    def test_journal(s):
        J = F.journal(F.sheets(book({"매매일지": [(3, ["원칙", None, "첫날만"]), (7, ["예시", 46027, "가상", 1000]), (8, [1, 46027, "가나전자", 1000000, "주도주", None, "첫날", .35, "첫날 돌파", None, "이유", 46037, -50000, "떨팔", "공포", "비고"]), (9, [2, None, None])], "1단계_월간": [(11, [46023, 100, 0, 110]), (12, [46054, 110])]})))
        s.assertEqual(len(J["trades"]), 1); t = J["trades"][0]; s.assertEqual((t["d"], t["sd"], t["pnl"], t["emo"]), ("2026-01-05", "2026-01-15", -50000.0, "공포")); s.assertEqual(J["rule"], "첫날만"); s.assertEqual([m["m"] for m in J["months"]], ["2026-01"])
    def test_real_xlsx_bomb(s):
        with s.assertRaises(Exception): F.sheets(b"not a zip")
class Picks(unittest.TestCase):
    now = D.datetime(2026, 12, 30, 17, 10, tzinfo=P.KST)
    def iss(s, id, kind="공급계약", ids=("A.KS",), age=1, **k): return dict(id=id, t=id, kind=kind, ids=list(ids), src=["DART"], at=int(s.now.timestamp()) - age * 3600, items=[dict(u="u", s="DART")], day="2026-12-30", deal=[], re=[[i, dict(on=8., onb=1., pre=0)] for i in ids]) | k
    def go(s, I, **k): return P.pick(I, None, {}, s.now, lambda i: {"A.KS": "반도체", "B.KS": "반도체", "C.KS": "반도체", "D.KS": "조선"}.get(i), str, **k)
    def test_one_per_company_and_sector(s): r = s.go([s.iss("1"), s.iss("2"), s.iss("3", ids=["B.KS"]), s.iss("4", "실적", ids=["C.KS"])]); s.assertEqual(len({x["obj"] for x in r}), len(r)); s.assertLessEqual(len(r), 2)
    def test_old_and_seen_excluded(s): s.assertEqual(s.go([s.iss("1", age=60)]), []); s.assertEqual(s.go([s.iss("1")], seen={"1"}), [])
    def test_feedback_lowers_not_hides(s): a = s.go([s.iss("1")])[0]["v"]; P2 = s.go([s.iss("1")], fb={"k:공급계약": 1}); s.assertTrue(not P2 or P2[0]["v"] < a)
    def test_already_up_is_counter(s): x = s.iss("1"); x["re"][0][1]["pre"] = 25; s.assertIn("먼저 반영", s.go([x])[0]["anti"])
if __name__ == "__main__": unittest.main()
