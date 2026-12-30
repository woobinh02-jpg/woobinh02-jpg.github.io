"""폴더 위치. 프로그램(app)·내 자료(data)·백업(backup)·기록(logs)을 나눈다. 특정 PC의 사용자 이름이나 드라이브를 적지 않는다."""
import json, os, pathlib, sys, time
def swap(t, p):
    """다 쓴 파일로 한 번에 바꾼다. 윈도우에서 화면이 읽는 순간과 겹치면 잠깐 기다린다"""
    for i in range(12):
        try: return t.replace(p)
        except PermissionError:
            if i == 11: raise
            time.sleep(.05 * (i + 1))
APP = pathlib.Path(__file__).resolve().parents[1]
HOME = pathlib.Path(os.getenv("THESIS_HOME") or (APP.parent if APP.name == "app" else pathlib.Path.home() / "ThesisDesk")).resolve()
DATA, LOGS, RUN = HOME / "data", HOME / "logs", HOME / "run"
DB, OUT, CACHE, STATE = DATA / "desk.db", DATA / "out", DATA / "cache", DATA / "state"
PARTS = ("desk.db", "out", "cache", "state")          # 백업·복원 대상
MACHINE = HOME / "machine.json"                       # 이 PC 에만 해당하는 설정(포트, 백업 폴더, 자동 갱신). 백업에 넣지 않는다
def ready():
    for p in (DATA, LOGS, RUN, OUT, CACHE, STATE): p.mkdir(parents=True, exist_ok=True)
def write(p, text):
    t = p.with_name(p.name + ".tmp"); t.write_text(text, encoding="utf-8"); swap(t, p)
def machine(**new):
    try: m = json.loads(MACHINE.read_text(encoding="utf-8"))
    except (OSError, ValueError): m = {}
    m = dict(port=47821, backup=str(HOME / "backup"), daily=7, monthly=12, auto=False) | m
    if new: m |= new; HOME.mkdir(parents=True, exist_ok=True); write(MACHINE, json.dumps(m, ensure_ascii=False, indent=1))
    return m
def python(window=False):
    """설치 때 만든 전용 파이썬. window=False 면 검은 창이 뜨지 않는 실행 파일"""
    e = pathlib.Path(sys.executable)
    if os.name == "nt":
        w = e.with_name("python.exe" if window else "pythonw.exe")
        return str(w if w.exists() else e)
    return str(e)
