"""설치본 만들기:  python setup/build.py <출력 폴더>   개인 자료·수집 결과·이력은 넣지 않는다."""
import pathlib, shutil, sys, zipfile
R = pathlib.Path(__file__).resolve().parents[1]; O = pathlib.Path(sys.argv[1]); O.mkdir(parents=True, exist_ok=True)
SKIP = lambda p: "__pycache__" in p.parts or p.name.endswith((".tmp", ".pyc"))
pick = [f for d in ("desk", "pipeline", "setup", "docs") for f in (R / d).rglob("*") if f.is_file() and not SKIP(f)] + [f for f in (R / "web").rglob("*") if f.is_file() and not SKIP(f) and (f.relative_to(R / "web").parts[0] != "data" or f.name in ("config.json", "hypotheses.json") and len(f.relative_to(R / "web").parts) == 2 or "hist" in f.parts)]
with zipfile.ZipFile(O / "program.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z: [z.write(f, f.relative_to(R).as_posix()) for f in sorted(pick)]
for n in ("install.bat", "install.py"): shutil.copyfile(R / "setup" / n, O / n)
print(len(pick), "개 파일", (O / "program.zip").stat().st_size)
