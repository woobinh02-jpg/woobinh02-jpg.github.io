"""설치 도우미. install.bat 이 실행한다. 개인 자료(data, backup)는 건드리지 않고 프로그램(app)만 새것으로 바꾼다."""
import os, pathlib, shutil, struct, subprocess, sys, time, zipfile
HERE = pathlib.Path(__file__).resolve().parent; HOME = pathlib.Path(os.getenv("THESIS_HOME") or pathlib.Path.home() / "ThesisDesk"); APP, NEW, OLD, ENV = HOME / "app", HOME / "app.new", HOME / "app.old", HOME / "env"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python"); PYW = PY.with_name("pythonw.exe") if os.name == "nt" else PY
def say(n, t): print(f"[{n}/6] {t}", flush=True)
def bye(t): print("\n설치하지 못했습니다.\n" + t); sys.exit(1)
def run(*a, **k): return subprocess.run([str(x) for x in a], **k)
def swap(tries=8, wait=2):
    """폴더째 바꾼다. 윈도우에서 다른 작업이 폴더를 잡고 있으면 잠시 기다리고, 그래도 안 되면 폴더는 두고 안의 파일만 바꾼다"""
    for i in range(tries):
        try:
            if APP.exists(): APP.replace(OLD)
            NEW.replace(APP); return "rename"
        except OSError:
            if not APP.exists() and OLD.exists(): OLD.replace(APP)
            if i == 0: print("  이전 작업이 끝나기를 잠시 기다립니다", flush=True)
            time.sleep(wait)
    print("  폴더가 사용 중이라 안의 파일만 새것으로 바꿉니다", flush=True); shutil.rmtree(OLD, ignore_errors=True); shutil.copytree(APP, OLD)
    try:
        shutil.copytree(NEW, APP, dirs_exist_ok=True)
        for f in [x for x in APP.rglob("*") if x.is_file() and not (NEW / x.relative_to(APP)).exists()]:
            try: f.unlink()
            except OSError: pass                     # 남은 옛 파일은 쓰이지 않는다
    except OSError: shutil.copytree(OLD, APP, dirs_exist_ok=True); raise
    shutil.rmtree(NEW, ignore_errors=True); return "copy"
def main():
    if sys.version_info < (3, 10) or struct.calcsize("P") != 8: bye(f"64비트 파이썬 3.10 이상이 필요합니다(지금 {sys.version.split()[0]}). python.org 에서 새로 받으세요.")
    z = HERE / "program.zip"
    if not z.exists(): bye("program.zip 이 없습니다. 압축을 푼 폴더에서 install.bat 을 실행하세요.")
    HOME.mkdir(parents=True, exist_ok=True); say(1, f"설치 위치: {HOME}")
    if PY.exists() and APP.exists(): say(1, "실행 중인 프로그램을 안전하게 끝냅니다"); run(PY, "-m", "desk.app", "stop", cwd=APP)
    say(2, "전용 파이썬 환경을 만듭니다(처음에는 1~2분)")
    if not PY.exists() or run(PY, "-c", "import sys").returncode: shutil.rmtree(ENV, ignore_errors=True); r = run(sys.executable, "-m", "venv", ENV); r.returncode and bye("파이썬 환경을 만들지 못했습니다. python.org 에서 받은 파이썬으로 다시 시도하세요.")
    if run(PY, "-c", "import numpy, cryptography, tzdata", stderr=subprocess.DEVNULL).returncode:
        say(3, "계산(numpy), 백업 암호화(cryptography), 시간대(tzdata) 부품을 받습니다")
        if run(PY, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--only-binary", ":all:", "numpy>=2,<3", "cryptography>=43", "tzdata").returncode: bye("부품을 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행하세요. 파이썬이 아주 최신이라 부품이 아직 없다면 파이썬 3.13 을 설치하세요.")
    else: say(3, "필요한 부품이 이미 있습니다")
    say(4, "프로그램 파일을 넣습니다"); [shutil.rmtree(x, ignore_errors=True) for x in (NEW, OLD)]
    with zipfile.ZipFile(z) as f:
        if any(n.startswith("/") or ".." in pathlib.PurePosixPath(n).parts for n in f.namelist()): bye("program.zip 이 올바르지 않습니다.")
        f.extractall(NEW)
    if run(PY, "-c", "import desk.server, desk.backup, desk.jobs, desk.dialogs", cwd=NEW, env=os.environ | dict(THESIS_HOME=str(HOME))).returncode: shutil.rmtree(NEW, ignore_errors=True); bye("새 프로그램이 이 PC 에서 열리지 않아 이전 상태를 그대로 두었습니다.")
    try: swap()
    except OSError as e: bye(f"프로그램 폴더를 바꾸지 못했습니다({type(e).__name__}: {getattr(e, 'filename', '')}). 노트북을 다시 시작한 뒤 바로 install.bat 을 실행하세요. 이전 프로그램은 그대로입니다.")
    shutil.rmtree(OLD, ignore_errors=True)
    if run(PY, "-c", "from desk import db, jobs; db.init(); jobs.seed()", cwd=APP).returncode: bye("자료 폴더를 준비하지 못했습니다.")
    if run(PY, "-c", "import tkinter", stderr=subprocess.DEVNULL).returncode: print("  [주의] 이 파이썬에는 창 기능(tkinter)이 없어 키 파일을 고르는 창이 열리지 않습니다. python.org 의 파이썬으로 다시 설치하세요.")
    x = sorted(HERE.glob("*.xlsx"))      # 같은 폴더에 내 종목 정리 엑셀이 있으면 함께 넣는다. 실패해도 설치는 계속한다
    if x: print("  종목 정리 엑셀을 읽습니다"); run(PY, "-X", "utf8", "-m", "desk.facts", *x, cwd=APP, env=os.environ | dict(THESIS_HOME=str(HOME))).returncode and print("  엑셀은 넣지 못했습니다. '기업 리서치 > 내 엑셀 가져오기'에서 다시 넣으세요.")
    say(5, "바탕화면에 'Market Screener' 아이콘을 만듭니다")
    if os.name == "nt":
        q = lambda x: "'" + str(x).replace("'", "''") + "'"
        ps = f"$d=[Environment]::GetFolderPath('Desktop');$n=Join-Path $d 'Market Screener.lnk';$o=Join-Path $d 'Thesis Desk.lnk';if((Test-Path $o) -and -not (Test-Path $n)){{Rename-Item $o 'Market Screener.lnk'}};$s=(New-Object -ComObject WScript.Shell).CreateShortcut($n);$s.TargetPath={q(PYW)};$s.Arguments='-m desk.app';$s.WorkingDirectory={q(APP)};$s.IconLocation={q(APP / 'setup/desk.ico')};$s.Description='Market Screener 개인용';$s.Save()"
        if run("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps).returncode: print(f"  아이콘을 만들지 못했습니다. {APP} 폴더의 setup\\start.bat 을 더블클릭해도 열립니다.")
    if "--no-start" not in sys.argv: say(6, "프로그램을 엽니다"); subprocess.Popen([str(PYW), "-m", "desk.app"], cwd=APP)
    print("\n설치가 끝났습니다. 다음부터는 바탕화면의 'Market Screener' 아이콘을 더블클릭하세요.\n이 폴더(설치 파일)는 지워도 됩니다.")
if __name__ == "__main__": main()
