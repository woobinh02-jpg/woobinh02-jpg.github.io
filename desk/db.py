"""SQLite 저장소. 개인 기록과 수급 원자료, 실행 기록을 둔다."""
import contextlib, json, sqlite3, time
from . import place
SCHEMA = 2
INV = ["ind", "frg", "org", "fin", "ins", "trust", "etcf", "bank", "pen", "pef", "natn", "corp", "natfor"]      # 개인 외국인 기관합계 | 금융투자 보험 투신 기타금융 은행 연기금 사모 국가 | 기타법인 내외국인
SQL = f"""
create table if not exists meta(k text primary key, v text);
create table if not exists personal(rev integer primary key autoincrement, at integer, why text, data text);
create table if not exists flow(code text, dt text, close real, vol real, {",".join(f"a_{k} real,q_{k} real" for k in INV)}, src text, at integer, fin integer, primary key(code, dt)) without rowid;
create table if not exists prog(code text, dt text, a real, q real, at integer, primary key(code, dt)) without rowid;
create table if not exists indflow(mk text, cd text, nm text, dt text, {",".join(f"a_{k} real" for k in INV)}, at integer, primary key(mk, cd, dt)) without rowid;
create table if not exists fstat(code text primary key, last text, at integer, err text, tries integer default 0);
create table if not exists stock(code text primary key, name text, mk text, kind text, state text, warn text, reg text, shares real, seen text, first_seen text, gone text);
create table if not exists idx(ix text, code text, at integer, primary key(ix, code));
create table if not exists runs(id integer primary key autoincrement, job text, trig text, start integer, stop integer, st text, msg text);
create table if not exists hypo(id text primary key, kind text, rule text, ver text, mk text, obj text, t0 text, due text, st text, res text, made integer, data text) without rowid;
create table if not exists hypover(id text, no integer, asof text, at integer, data text, primary key(id, no)) without rowid;
create index if not exists runs_job on runs(job, start);
"""
def connect(path=None, ro=False):
    c = sqlite3.connect(path or place.DB, timeout=30); c.row_factory = sqlite3.Row
    if not ro: c.execute("pragma journal_mode=wal"); c.execute("pragma synchronous=normal")
    return c
@contextlib.contextmanager
def use(path=None):
    c = connect(path)
    try:
        with c: yield c
    finally: c.close()
def init():
    place.ready()
    with use() as c:
        v = c.execute("pragma user_version").fetchone()[0]
        if v > SCHEMA: raise RuntimeError(f"자료가 더 새 버전({v})으로 만들어졌습니다. 프로그램을 최신으로 설치하세요.")
        if 0 < v < SCHEMA and not (keep := place.DATA / f"desk-before-v{SCHEMA}.db").exists():      # 구조를 바꾸기 전 원본을 그대로 남긴다
            with contextlib.closing(sqlite3.connect(keep)) as b: c.backup(b)
        c.executescript(SQL); c.execute(f"pragma user_version={SCHEMA}")
def meta(k, v=None):
    with use() as c:
        if v is not None: c.execute("insert into meta values(?,?) on conflict(k) do update set v=excluded.v", (k, json.dumps(v, ensure_ascii=False))); return v
        r = c.execute("select v from meta where k=?", (k,)).fetchone(); return json.loads(r[0]) if r else None
class Conflict(Exception): pass
def personal():
    with use() as c:
        r = c.execute("select rev, at, data from personal order by rev desc limit 1").fetchone()
        return dict(rev=r["rev"], at=r["at"], data=json.loads(r["data"])) if r else dict(rev=0, at=None, data=None)
def save_personal(data, rev, why=""):
    """화면이 알고 있던 판(rev)과 다르면 거절한다. 최근 200판과 날짜별 마지막 판을 남긴다"""
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list): raise ValueError("형식이 맞지 않습니다")
    with use() as c:
        c.execute("begin immediate"); cur = c.execute("select coalesce(max(rev),0) from personal").fetchone()[0]
        if rev != cur: raise Conflict(cur)
        n = c.execute("insert into personal(at,why,data) values(?,?,?)", (int(time.time()), why[:60], json.dumps(data, ensure_ascii=False, separators=(",", ":")))).lastrowid
        if n % 25 == 0: c.execute("delete from personal where rev<=?-200 and rev not in (select max(rev) from personal group by (at+32400)/86400)", (n,))
        return n
def counts(path=None):
    """항목별 개수와 날짜 범위. 이전·복원 전후를 대조할 때 쓴다"""
    c = connect(path, ro=bool(path))
    try:
        r = c.execute("select data from personal order by rev desc limit 1").fetchone(); d = json.loads(r[0]) if r else {}; o = pcount(d)
        for t, k in (("flow", "수급(종목·일)"), ("prog", "프로그램(종목·일)"), ("indflow", "업종 수급(업종·일)"), ("stock", "종목 정보"), ("runs", "실행 기록")): o[k] = c.execute(f"select count(*) from {t}").fetchone()[0]
        have = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
        for t, k in (("hypo", "가설 기록"), ("hypover", "가설 전망 이력")): o[k] = c.execute(f"select count(*) from {t}").fetchone()[0] if t in have else 0
        a, b = c.execute("select min(dt),max(dt) from flow").fetchone(); o["수급 기간"] = f"{a}~{b}" if a else "없음"
        return o
    finally: c.close()
def pcount(d):
    g = d.get("groups") or []; mats = d.get("mats") or {}
    return {"관심그룹": len(g), "관심항목": sum(len(x.get("items", [])) for x in g), "그룹 메모·종목 메모": sum(bool(x.get("memo")) for x in g) + sum(bool(i.get("memo")) for x in g for i in x.get("items", [])), "가설": len(d.get("notes") or []), "매매 기록": len(d.get("trades") or []), "체결": sum(len(t.get("fills", [])) for t in d.get("trades") or []), "월별 메모": len(d.get("months") or {}), "재료": sum(len(v) for v in mats.values()), "알림 조건": len(d.get("alerts") or []), "저장한 조건": len(d.get("screens") or []), "비교 설정": len(d.get("compares") or [])}
