"""진단: 디스크, 자료 크기, CPU·메모리, 누락 거래일.  python -m desk.diag"""
import ctypes, json, os, shutil, time
from . import VERSION, db, place
_c = {}
def once(k, sec, f):
    if k not in _c or time.time() - _c[k][0] > sec: _c[k] = (time.time(), f())
    return _c[k][1]
def size(p): return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size if p.exists() else 0
def sizes(): return once("sz", 120, lambda: dict(db=size(place.DB) + size(place.DB.with_name("desk.db-wal")), out=size(place.OUT), cache=size(place.CACHE), state=size(place.STATE), logs=size(place.LOGS), free=shutil.disk_usage(place.HOME).free))
def _times():
    if os.name == "nt":
        a = [ctypes.c_ulonglong() for _ in range(3)]; ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, a)); i, k, u = (x.value for x in a); return i, k + u
    v = list(map(int, open("/proc/stat").readline().split()[1:9])); return v[3] + v[4], sum(v)
def load():
    a = _times(); time.sleep(.4); b = _times(); cpu = round((1 - (b[0] - a[0]) / max(1, b[1] - a[1])) * 100)
    if os.name == "nt":
        class M(ctypes.Structure): _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"x{i}", ctypes.c_ulonglong) for i in range(7)]
        m = M(); m.n = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return dict(cpu=cpu, mem=m.load, total=m.x0, avail=m.x1)
    v = {x.split(":")[0]: int(x.split()[1]) * 1024 for x in open("/proc/meminfo")}; return dict(cpu=cpu, mem=round((1 - v["MemAvailable"] / v["MemTotal"]) * 100), total=v["MemTotal"], avail=v["MemAvailable"])
def missing():
    """최근 60거래일 가운데 당시 저장본이 없는 날(첫 저장본 이후)과 수급이 빈 날"""
    try: days = json.loads((place.OUT / "scan/days-KR.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
    D = days["d"][:-1] if days.get("prov") else days["d"]; D = D[-60:]; have = {p.stem for p in (place.OUT / "scan/hist/KR").glob("*.json")}; first = min(have) if have else "9"
    with db.use() as c: f = {r[0] for r in c.execute("select dt from flow where code='005930'")}
    return dict(hist=[d for d in D if d >= first and d not in have], flow=[d for d in D if d.replace("-", "") not in f] if f else None)
def main():
    from .jobs import JOBS, busy, stat
    db.init(); k = lambda t: time.strftime("%m-%d %H:%M", time.gmtime(t + 32400)) if t else "없음"; print("Market Screener 개인용", VERSION, place.HOME)
    for n, j in JOBS.items():
        s = stat(n); p = s.get("prog") or {}; run = busy(n); print(f"[{'실행 중' if run else s.get('st', '기록 없음')}] {j[0]}  마지막 정상 {k(s.get('ok'))}" + (f"  {p.get('stage')} {p.get('done')}/{p.get('total')} 성공 {p.get('ok')} 제외 {p.get('skip')} 실패 {p.get('fail')} 속도 {p.get('speed') or '추정 불가'}건/분, 마지막 기록 {k(s.get('at'))}" if p else "") + (f"\n    {s.get('msg') or s.get('line') or ''}" if s else ""))
    print("크기(MB)", {a: round(b / 1e6) for a, b in sizes().items()}); print("시스템", load()); print("누락", missing())
if __name__ == "__main__": main()
