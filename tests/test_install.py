"""설치기의 폴더 바꾸기"""
import importlib.util, pathlib, tempfile, unittest
from unittest import mock
S = importlib.util.spec_from_file_location("inst", pathlib.Path(__file__).resolve().parents[1] / "setup/install.py"); I = importlib.util.module_from_spec(S); S.loader.exec_module(I)
class Swap(unittest.TestCase):
    def setUp(s):
        s.t = tempfile.TemporaryDirectory(); H = pathlib.Path(s.t.name); I.APP, I.NEW, I.OLD = H / "app", H / "app.new", H / "app.old"
        for d, v in ((I.APP, "old"), (I.NEW, "new")): (d / "desk").mkdir(parents=True); (d / "desk/a.py").write_text(v)
        (I.APP / "desk/gone.py").write_text("x"); (I.NEW / "desk/b.py").write_text("new")
    def tearDown(s): s.t.cleanup()
    def check(s): s.assertEqual(sorted(x.name for x in I.APP.rglob("*.py")), ["a.py", "b.py"]); s.assertEqual((I.APP / "desk/a.py").read_text(), "new"); s.assertFalse(I.NEW.exists())
    def test_rename(s): s.assertEqual(I.swap(1, 0), "rename"); s.check()
    def test_locked_folder(s):
        with mock.patch.object(pathlib.Path, "replace", side_effect=PermissionError): s.assertEqual(I.swap(2, 0), "copy")
        s.check()
    def test_failed_copy_restores(s):
        c = I.shutil.copytree
        def f(a, b, *r, **k):
            if a == I.NEW: (I.APP / "desk/a.py").write_text("half"); raise PermissionError
            return c(a, b, *r, **k)
        with mock.patch.object(pathlib.Path, "replace", side_effect=PermissionError), mock.patch.object(I.shutil, "copytree", f), s.assertRaises(PermissionError): I.swap(1, 0)
        s.assertEqual((I.APP / "desk/a.py").read_text(), "old")
if __name__ == "__main__": unittest.main()
