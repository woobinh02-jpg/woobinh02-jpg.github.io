"""작업 관리: 작업별 독립 실행, 겹침 방지 잠금, 진행 기록, 제한된 재시도.  python -m desk.jobs auto|now|<작업 이름…>"""
import concurrent.futures as F, datetime as D, json, os, re, shutil, subprocess, sys, threading, time
from . import db, place, vault
from .flows import now, ymd, hm
P = place.APP / "pipeline"
# 이름: (제목, 명령, 시간 제한(초), 필요한 키, 재시도)
JOBS = {
 "series": ("시세·지표", ["pipeline/collect.py"], 900, None, 2), "scan": ("전체 종목 시세와 주도주 계산", ["pipeline", "scan.run"], 3600, None, 1),
 "news": ("뉴스", ["pipeline/news.py"], 600, None, 1), "calendar": ("일정", ["pipeline/calendar_kst.py"], 300, None, 1), "econ": ("경제지표", ["pipeline/econ.py"], 900, None, 1),
 "listed": ("상장사 목록", ["pipeline/listed.py"], 3600, "dart", 1), "filings": ("공시", ["pipeline/dart_all.py", "filings"], 1200, "dart", 2), "dart": ("관심 기업 상세 공시·실적", ["pipeline/dart.py"], 900, "dart", 1),
 "fin": ("분기 실적", ["pipeline/dart_all.py", "fin"], 5400, "dart", 1), "shares": ("주식 수", ["pipeline", "scan.shares"], 3600, "dart", 1), "extra": ("산업·자금·위험 자료", ["pipeline/extra.py"], 1200, None, 0), "telegram": ("텔레그램 받기·보내기", ["-m", "desk.telegram"], 300, "tg", 0),
 "thesis": ("자동 가설", ["-m", "desk.thesis"], 1200, None, 1),
 "deals": ("공급계약 공시 원문", ["pipeline/deals.py"], 900, "dart", 1), "funds": ("구루별 재무 지표", ["pipeline/funds.py"], 5400, None, 1), "f13": ("미국 기관 보유 공시(13F)", ["pipeline/f13.py"], 1800, None, 1), "research": ("통합 시황", ["pipeline/research.py"], 600, None, 1),
 "flow": ("종목별 수급", ["-m", "desk.flows", "all"], 10800, "kiwoom", 1), "flowwatch": ("관심종목 수급", ["-m", "desk.flows", "watch"], 1800, "kiwoom", 0), "backup": ("자동 백업", ["-m", "desk.backup", "auto"], 3600, "backup", 0)}
class Busy(Exception): pass
class Lock:
    """운영체제 잠금. 프로그램이 갑자기 꺼지면 운영체제가 풀어 주므로 잠금 파일이 남아도 막히지 않는다"""
    def __init__(s, name): s.p = place.RUN / f"{name}.lock"; s.h = None
    def __enter__(s):
        place.RUN.mkdir(parents=True, exist_ok=True); s.h = open(s.p, "a+b")
        try:
            if os.name == "nt": import msvcrt; s.h.seek(0); msvcrt.locking(s.h.fileno(), msvcrt.LK_NBLCK, 1)
            else: import fcntl; fcntl.flock(s.h, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: s.h.close(); s.h = None; raise Busy(s.p.stem) from None
        return s
    def __exit__(s, *a):
        if os.name == "nt": import msvcrt; s.h.seek(0); msvcrt.locking(s.h.fileno(), msvcrt.LK_UNLCK, 1)
        s.h.close()
def busy(name):
    try:
        with Lock(name): return False
    except Busy: return True
def stat(name, **k):
    f = place.RUN / f"{name}.json"
    try: old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError): old = {}
    if k:
        old |= k
        for i in range(5):
            try: place.write(f, json.dumps(old, ensure_ascii=False)); break
            except PermissionError: time.sleep(.05 * (i + 1))      # 화면이 읽는 순간과 겹친 경우
    return old
def secrets():
    v = vault.open_vault(); return {k: x for k in ("DART_API_KEY", "ECOS_API_KEY", "FRED_API_KEY", "DATA_GO_KR_SERVICE_KEY", "KOSIS_API_KEY", "EIA_API_KEY") if (x := v.get("Api/" + k))}
def env(name):
    e = {k: v for k, v in os.environ.items() if not re.search(r"(DART|ECOS|FRED|KOSIS|EIA)_API_KEY$|SERVICE_KEY$", k)} | dict(TD_OUT=str(place.OUT), TD_CACHE=str(place.CACHE), TD_STATE=str(place.STATE), THESIS_HOME=str(place.HOME), PYTHONUTF8="1", PYTHONUNBUFFERED="1", TD_FIN_BUDGET="2400", TD_FUND_S="1800", TD_BRIEF=place.machine().get("brief") or "07:10,17:10")
    if (c := place.machine().get("contact")): e["TD_SEC_CONTACT"] = c
    if JOBS[name][3] == "dart" or name in ("econ", "series", "funds", "extra"): e |= secrets()
    return e
def seed():
    """처음 실행: 프로그램에 든 날짜별 공식 기록·상장사 목록을 내 자료 폴더로 옮긴다. 이미 있는 파일은 건드리지 않는다"""
    place.ready(); w = place.APP / "web/data"
    if (w / "config.json").exists(): shutil.copyfile(w / "config.json", place.OUT / "config.json")
    for a, b in ((w / "scan/hist", place.OUT / "scan/hist"), (P / "data", place.STATE)):
        for f in a.rglob("*.json") if a.exists() else []:
            t = b / f.relative_to(a)
            if not t.exists(): t.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, t)
    if (w / "hypotheses.json").exists() and not (place.OUT / "hypotheses.json").exists(): shutil.copyfile(w / "hypotheses.json", place.OUT / "hypotheses.json")
def run(name, trig="수동"):
    title, cmd, limit, need, tries = JOBS[name]; have = vault.have()
    if need and not have[need]: stat(name, st="key", msg="키 등록 필요" if need != "backup" else "복구 암호를 먼저 정하세요", at=int(time.time())); return "key"
    try:
        with Lock(name):
            full = [place.python(True), "-m", cmd[1]] if cmd[0] == "pipeline" else [place.python(True), *cmd] if cmd[0] == "-m" else [place.python(True), str(place.APP / cmd[0]), *cmd[1:]]; cwd = P if cmd[0].startswith("pipeline") else place.APP; hide = list(secrets().values()) if need == "dart" or name in ("econ", "funds", "extra") else []; log = place.LOGS / f"{name}.log"; t0 = int(time.time())
            with db.use() as c: rid = c.execute("insert into runs(job,trig,start,st) values(?,?,?,'run')", (name, trig, t0)).lastrowid
            stat(name, st="run", start=t0, pid=os.getpid(), prog=None, line="", trig=trig, msg="", at=t0, hist=[]); code, line = 1, ""
            for k in range(tries + 1):
                if k: w = 20 * 3 ** (k - 1); stat(name, msg=f"{w}초 뒤 다시 시도합니다({k}/{tries})"); time.sleep(w)
                if log.exists() and log.stat().st_size > 2_000_000: log.replace(log.with_suffix(".old.log"))
                with open(log, "a", encoding="utf-8") as h:
                    h.write(f"\n=== {now():%Y-%m-%d %H:%M:%S} {title} ({trig}, 시도 {k + 1})\n"); h.flush(); kw = dict(creationflags=0x08000000) if os.name == "nt" else {}      # 검은 창을 띄우지 않는다
                    q = subprocess.Popen(full, cwd=cwd, env=env(name), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **kw); hist = []; seen = 0.; big = threading.Timer(limit, q.kill); big.start()
                    try:
                        for s in q.stdout:
                            s = s.rstrip()
                            for x in hide: s = s.replace(x, "***")
                            if s.startswith("@P "):
                                try: p = json.loads(s[3:])
                                except ValueError: continue
                                n = time.time(); hist = [x for x in hist if x[2] == p["stage"] and n - x[0] < 180] + [(n, p["done"], p["stage"])]; dt = hist[-1][0] - hist[0][0]; dn = hist[-1][1] - hist[0][1]; p["speed"] = round(dn / dt * 60, 1) if dt >= 10 and dn > 0 else None; p["eta"] = int((p["total"] - p["done"]) / dn * dt) if p["speed"] and p["total"] else None
                                stat(name, prog=p, at=int(n))
                                if n - seen >= 60 or p["total"] and p["done"] >= p["total"]: seen = n; h.write(f"{now():%H:%M:%S} {p['stage']} {p['done']}/{p['total']} 성공 {p.get('ok', 0)} 제외 {p.get('skip', 0)} 실패 {p.get('fail', 0)} 속도 {p['speed'] or '추정 불가'}건/분 남은 시간 {str(p['eta'] // 60) + '분' if p['eta'] else '추정 불가'}\n"); h.flush()
                            elif s: line = s[:300]; h.write(s[:2000] + "\n"); h.flush(); stat(name, line=line, at=int(time.time()))
                        code = q.wait()
                    finally: big.cancel()
                if code in (0, 3, 4): break
            st = {0: "ok", 3: "part", 4: "act"}.get(code, "fail")
            with db.use() as c: c.execute("update runs set stop=?,st=?,msg=? where id=?", (int(time.time()), st, line, rid))
            stat(name, st=st, stop=int(time.time()), msg=line, **(dict(ok=int(time.time())) if st in ("ok", "part") else {})); return st
    except Busy: return "busy"
def health():
    """꺼진 채 '실행 중'으로 남은 기록 정리"""
    for n in JOBS:
        if stat(n).get("st") == "run" and not busy(n):
            stat(n, st="cut", msg="실행 도중 프로그램이 꺼졌습니다. 받은 자료는 보존돼 있고 다음 실행이 이어 받습니다.", stop=int(time.time()))
            with db.use() as c: c.execute("update runs set st='cut',stop=?,msg='도중에 꺼짐' where job=? and st='run'", (int(time.time()), n))
def due(t, force=False):
    """지금 해야 할 작업. 예약 실행은 30분마다 이 판단만 하고, 할 일이 없으면 바로 끝난다"""
    a = {n: stat(n) for n in JOBS}; T = time.time(); ok = lambda n: a[n].get("ok") or 0; day = lambda x: ymd(D.datetime.fromtimestamp(x, t.tzinfo)) if x else ""; today = ymd(t); m = hm(t); wk = t.weekday() < 5; busyhr = wk and 700 <= m <= 2130 or t.weekday() == 5 and m < 1000
    # 간격은 끝난 시각이 아니라 시작한 시각부터 잰다(오래 걸린 작업이 한 번씩 건너뛰지 않게). 일부만 성공했으면 다음 차례에 바로 다시 한다
    fresh = lambda n, mins: a[n].get("st") != "part" and ok(n) and T - min(ok(n), a[n].get("start") or ok(n)) < mins * 60; out = []
    for n in ("series", "scan", "news", "filings"):
        if force or not fresh(n, 25 if busyhr else 720): out.append(n)
    for n in ("econ", "calendar", "listed", "shares", "dart"):
        if force and n in ("econ", "calendar", "dart") or day(ok(n)) != today: out.append(n)
    try: full = json.loads((place.OUT / "dart_fin_meta.json").read_text(encoding="utf-8")).get("full")
    except (OSError, ValueError): full = False
    if day(ok("fin")) != today or not full and T - ok("fin") >= 1500: out.append("fin")
    for n in ("funds", "f13"):
        if day(ok(n)) != today or a[n].get("st") == "part" and T - ok(n) >= 1500: out.append(n)
    if "filings" in out: out.append("deals")
    if "scan" not in out and T - max(ok("scan"), a["scan"].get("start") or 0) > 1500 and not all((place.CACHE / f"base-{k}.npz").exists() for k in ("KR", "US")): out.append("scan")      # 가설 계산에 쓰는 바탕 자료가 아직 없으면 순위부터 다시 계산한다
    if force or not fresh("extra", 360): out.append("extra")
    if out: out += ["research", "thesis"]
    tg = db.meta("tg") or {}
    if tg.get("recv") or tg.get("send"): out.append("telegram")
    s = db.meta("fstate") or {}; mark = lambda h, mi: t.replace(hour=h, minute=mi, second=0, microsecond=0).timestamp(); f = ok("flow"); part = a["flow"].get("st") in ("part", "cut", "fail")
    slot = max([x for x in ([mark(17, 10), mark(18, 40)] if wk else []) if x <= T] + [mark(8, 0) if m >= 800 else 0])      # 17:10 1차, 18:40 재확인, 아침에 전날 값 재확인
    if f < slot or part and T - max(ok("flow"), a["flow"].get("stop") or 0) >= 1500 and a["flow"].get("st") != "act": out.append("flow")
    if force and "flow" not in out: out.append("flowwatch")
    if day(ok("backup")) != today and (m >= 1740 or day(ok("backup")) < ymd(t - D.timedelta(days=1))): out.append("backup")
    return out
def cycle(names, trig):
    """시세와 순위를 먼저 끝내고, 느린 작업(실적·수급)은 따로 돌린다. 한 작업의 실패가 다른 작업을 막지 않는다"""
    res = {}
    def seq(ns):
        for n in ns:
            if n in names:
                try: res[n] = run(n, trig)
                except Exception as e: res[n] = "fail"; stat(n, st="fail", msg=type(e).__name__, stop=int(time.time()))
    lanes = (["listed", "series", "scan", "research", "thesis"], ["calendar", "news", "econ", "extra"], ["filings", "deals", "dart", "fin", "shares"], ["f13", "funds"], ["flow", "flowwatch"])
    if "scan" in names and not (place.OUT / "scan/latest-KR.json").exists(): seq(["listed", "series", "scan", "thesis"]); names = [n for n in names if n not in lanes[0]]      # 처음에는 화면에 필요한 것부터
    with F.ThreadPoolExecutor(5) as ex: list(ex.map(seq, lanes))
    seq(["research", "thesis", "telegram"])                                          # 느린 작업(공시 원문·재무·수급)까지 끝난 뒤 한 번 더 반영한다
    seq(["backup"])                                            # 다른 작업이 실패해도 메모와 매매 기록은 백업한다
    return res
def main():
    db.init(); seed(); health(); a = sys.argv[1:] or ["auto"]
    if a[0] in ("auto", "now"):
        if a[0] == "auto" and "--force" not in a and not place.machine()["auto"]: return print("자동 갱신이 꺼져 있습니다")
        trig = "예약" if a[0] == "auto" else "수동"; stat("_auto", at=int(time.time()), trig=trig)
        names = due(now(), a[0] == "now"); print("할 일", names); r = cycle(names, trig) if names else {}; stat("_auto", done=int(time.time()), res=r); return print(r)
    if a[0] == "retry": a = [n for n in JOBS if stat(n).get("st") in ("fail", "cut", "part", "act")]
    print(cycle([n for n in a if n in JOBS], "수동"))
if __name__ == "__main__": main()
