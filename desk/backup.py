"""암호화 백업과 복원.  python -m desk.backup auto|manual
파일 하나 = 머리말(소금값·버전) + AES-256-GCM 으로 4MB 씩 암호화한 tar.gz. 열쇠는 복구 암호에서 scrypt 로 만든다.
인증키·토큰·복구 암호는 자료 폴더에 있지 않으므로 들어가지 않고, 만들 때 한 번 더 확인한다."""
import base64, datetime as D, hashlib, io, json, os, pathlib, re, shutil, sqlite3, struct, sys, tarfile, time
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from . import VERSION, db, place, vault
MAGIC, EXT, CHUNK, LOGN = b"TDBK1\n", ".tdbk", 4 << 20, 16
NAME = re.compile(r"MarketScreener-(\d{8})-(\d{6})-(auto|manual)\.tdbk")
class BackupError(Exception): pass
def derive(pw, salt, logn=LOGN): return Scrypt(salt=salt, length=32, n=2 ** logn, r=8, p=1).derive(pw.encode("utf-8"))
def set_password(v, pw):
    """암호 자체는 저장하지 않는다. 자동 백업에 쓸 열쇠와 소금값만 자격 증명 관리자에 둔다"""
    if len(pw) < 10: raise BackupError("복구 암호는 10자 이상으로 정하세요.")
    s = os.urandom(16); v.set("Backup/key", base64.b64encode(s + derive(pw, s)).decode())
def key(v):
    x = v.get("Backup/key")
    if not x: raise BackupError("복구 암호를 아직 정하지 않았습니다.")
    b = base64.b64decode(x); return b[:16], b[16:]
class Enc(io.RawIOBase):
    def __init__(s, f, k, salt):
        s.f, s.g, s.n, s.i, s.b = f, AESGCM(k), os.urandom(7), 0, bytearray(); s.head = MAGIC + bytes([LOGN]) + salt + s.n; f.write(s.head)
    def writable(s): return True
    def write(s, d):
        s.b += d
        while len(s.b) > CHUNK: s._put(bytes(s.b[:CHUNK]), 0); del s.b[:CHUNK]
        return len(d)
    def _put(s, d, last): c = s.g.encrypt(s.n + struct.pack(">IB", s.i, last), d, s.head); s.f.write(struct.pack(">I", len(c)) + c); s.i += 1
    def finish(s): s._put(bytes(s.b), 1); s.b.clear()
class Dec(io.RawIOBase):
    """순서가 바뀌거나 잘리거나 한 글자라도 달라지면 오류가 난다"""
    def __init__(s, f, pw=None, k=None):
        s.f = f; h = f.read(len(MAGIC) + 24)
        if len(h) < len(MAGIC) + 24 or not h.startswith(MAGIC): raise BackupError("이 프로그램이 만든 백업 파일이 아니거나 파일 앞부분이 손상됐습니다.")
        n = len(MAGIC); logn = h[n]
        if not 14 <= logn <= 20: raise BackupError("백업 파일의 머리말이 손상됐습니다.")
        s.head, s.n = h, h[n + 17:n + 24]; s.g = AESGCM(k or derive(pw, h[n + 1:n + 17], logn)); s.i, s.b, s.end, s.nx = 0, b"", False, f.read(4)
    def readable(s): return True
    def readinto(s, m):
        while not s.b and not s.end:
            if len(s.nx) < 4: raise BackupError("백업 파일이 중간에 잘려 있습니다.")
            n = struct.unpack(">I", s.nx)[0]
            if n > CHUNK + 16: raise BackupError("백업 파일이 손상됐습니다.")
            c = s.f.read(n); s.nx = s.f.read(4); s.end = not s.nx
            try: s.b = s.g.decrypt(s.n + struct.pack(">IB", s.i, int(s.end)), c, s.head)
            except InvalidTag: raise BackupError("복구 암호가 다르거나 파일이 손상됐습니다." if s.i == 0 else "백업 파일의 일부가 손상됐거나 잘려 있습니다.") from None
            s.i += 1
        k = min(len(m), len(s.b)); m[:k] = s.b[:k]; s.b = s.b[k:]; return k
def files():
    for part in place.PARTS[1:]:
        for f in sorted((place.DATA / part).rglob("*")):
            if f.is_file() and not f.name.endswith((".tmp", ".lock", ".npz")): yield f.relative_to(place.DATA).as_posix(), f
def snapshot(dst):
    a = db.connect(); b = sqlite3.connect(dst)
    try: a.backup(b); b.execute("pragma journal_mode=delete")
    finally: a.close(); b.close()
def sha(f):
    h = hashlib.sha256()
    with open(f, "rb") as r:
        while x := r.read(1 << 20): h.update(x)
    return h.hexdigest()
def hist_range():
    o = {}
    for m in ("KR", "US"): d = sorted(p.stem for p in (place.OUT / "scan/hist" / m).glob("*.json")); o[f"과거 순위 {m}"] = f"{len(d)}일 ({d[0]}~{d[-1]})" if d else "없음"
    return o
def summary_of(root):
    """자료 폴더(또는 풀어 놓은 백업)의 항목별 개수"""
    c = db.counts(root / "desk.db"); n = lambda p, g="*.json": sum(1 for _ in (root / p).rglob(g)) if (root / p).exists() else 0
    for m in ("KR", "US"): d = sorted(p.stem for p in (root / "out/scan/hist" / m).glob("*.json")); c[f"과거 순위 {m}"] = f"{len(d)}일 ({d[0]}~{d[-1]})" if d else "없음"
    c["시세 종목"] = n("cache/px")
    for f, k in (("out/dart_fin.json", "실적 회사"), ("state/filings.json", "보관 공시"), ("state/listed.json", "상장사 목록")):
        try: c[k] = len(json.loads((root / f).read_text(encoding="utf-8")))
        except (OSError, ValueError): c[k] = 0
    return c
def leak_check(v):
    """혹시라도 자료 폴더에 인증키가 들어 있으면 백업을 만들지 않는다"""
    bad = [x.encode() for n in vault.NAMES if (x := v.get(n)) and len(x) >= 16]
    if not bad: return
    for n, f in [("desk.db", place.DB)] + [(n, f) for n, f in files() if not n.startswith(("cache/px", "out/scan/px"))]:
        d = f.read_bytes()
        if any(b in d for b in bad): raise BackupError(f"{n} 에 인증키로 보이는 값이 있어 백업을 멈췄습니다.")
def verify(path, k=None, pw=None, out=None):
    """전체를 다시 풀어 목록·해시·DB 무결성을 확인한다. out 을 주면 그 폴더에 풀어 둔다"""
    keep = out is not None; out = pathlib.Path(out or place.RUN / f"verify-{os.getpid()}"); shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True); man = None; done = set()
    try:
        with open(path, "rb") as f:
            r = io.BufferedReader(Dec(f, pw, k), 1 << 20)
            try:
                with tarfile.open(fileobj=r, mode="r|gz") as t:
                    for m in t:
                        if m.name == "manifest.json": man = json.loads(t.extractfile(m).read()); continue
                        p = pathlib.PurePosixPath(m.name)
                        if not man or not m.isfile() or p.is_absolute() or ".." in p.parts or p.parts[0] not in place.PARTS or m.name not in man["files"]: raise BackupError("백업 안에 예상하지 못한 항목이 있습니다.")
                        q = out / m.name; q.parent.mkdir(parents=True, exist_ok=True); h = hashlib.sha256(); s = t.extractfile(m)
                        with open(q, "wb") as w:
                            while x := s.read(1 << 20): h.update(x); w.write(x)
                        if h.hexdigest() != man["files"][m.name]: raise BackupError(f"{m.name} 의 내용이 기록과 다릅니다.")
                        done.add(m.name)
                while r.read(1 << 20): pass
            except (tarfile.TarError, EOFError, OSError) as e:
                if isinstance(e, BackupError): raise
                raise BackupError("백업 파일의 압축이 손상됐습니다.") from None
        if not man or done != set(man["files"]): raise BackupError("백업에 빠진 파일이 있습니다.")
        if man["schema"] > db.SCHEMA: raise BackupError(f"더 새 버전({man['app']})으로 만든 백업입니다. 프로그램을 최신으로 설치한 뒤 복원하세요.")
        c = sqlite3.connect(out / "desk.db"); good = c.execute("pragma integrity_check").fetchone()[0]; c.close()
        if good != "ok": raise BackupError("백업 속 데이터베이스가 손상됐습니다.")
        n = summary_of(out)                                      # 예전 백업에는 새 항목(가설 기록)의 개수가 없으므로 있는 항목만 대조한다
        if {k: v for k, v in n.items() if k in man["counts"]} != man["counts"]: raise BackupError("백업 속 항목 수가 기록과 다릅니다.")
        return man | dict(counts=n)
    finally:
        if not keep: shutil.rmtree(out, ignore_errors=True)
def make(why="manual", v=None):
    from .jobs import Lock
    v = v or vault.open_vault(); salt, k = key(v); t = D.datetime.now(D.timezone(D.timedelta(hours=9))); tmp = place.RUN / "backup"; dst = pathlib.Path(place.machine()["backup"]); name = f"MarketScreener-{t:%Y%m%d-%H%M%S}-{why}{EXT}"; res = dict(at=int(time.time()), why=why, ok=0)
    try:
        with Lock("_backup"):
            shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True); leak_check(v); snapshot(tmp / "desk.db"); fs = [("desk.db", tmp / "desk.db")]; stage = tmp / "s"
            for n, f in files():                                   # 수집 중에 바뀌어도 어긋나지 않게 먼저 사본을 만든다
                q = stage / n; q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, q); fs.append((n, q))
            shutil.copyfile(tmp / "desk.db", stage / "desk.db") if stage.exists() else (stage.mkdir(), shutil.copyfile(tmp / "desk.db", stage / "desk.db"))
            man = dict(app=VERSION, schema=db.SCHEMA, at=int(time.time()), counts=summary_of(stage), files={n: sha(f) for n, f in fs}, last={k_: j.get("ok") for k_, j in _jobs().items()}, note="키움 수급 원자료는 본인 조회용입니다. 다른 사람에게 주거나 공개하지 마세요. 인증키·토큰·복구 암호는 들어 있지 않습니다.")
            if shutil.disk_usage(tmp).free < 200 << 20: raise BackupError("디스크 여유가 200MB보다 적습니다.")
            f = tmp / name
            with open(f, "wb") as w:
                e = Enc(w, k, salt)
                with tarfile.open(fileobj=e, mode="w|gz", compresslevel=6) as tar:
                    b = json.dumps(man, ensure_ascii=False).encode(); i = tarfile.TarInfo("manifest.json"); i.size = len(b); tar.addfile(i, io.BytesIO(b))
                    for n, p in fs: tar.add(p, n, recursive=False)
                e.finish()
            verify(f, k=k); h = sha(f)                              # 검증이 끝난 파일만 저장 폴더로 보낸다
            try: dst.mkdir(parents=True, exist_ok=True); part = dst / ("~" + name + ".tmp"); shutil.copyfile(f, part)
            except OSError as x: raise BackupError(f"백업 폴더에 쓰지 못했습니다({type(x).__name__}). 외장 저장장치가 연결돼 있는지, 공간이 있는지 확인하세요.") from None
            if sha(part) != h: part.unlink(missing_ok=True); raise BackupError("저장 폴더로 옮긴 파일이 원본과 다릅니다.")
            part.replace(dst / name); res |= dict(ok=1, name=name, size=(dst / name).stat().st_size, counts=man["counts"], removed=prune(dst), msg="검증 완료")
    except BackupError as x: res["msg"] = str(x)
    except Exception as x: res["msg"] = f"백업 실패({type(x).__name__})" if type(x).__name__ != "Busy" else "다른 백업이 진행 중입니다"
    finally: shutil.rmtree(tmp, ignore_errors=True)
    L = (db.meta("backups") or [])[-60:]; db.meta("backups", L + [res]); return res
def _jobs():
    from .jobs import JOBS, stat
    return {n: stat(n) for n in JOBS}
def listing(dst=None):
    dst = pathlib.Path(dst or place.machine()["backup"]); o = []
    if dst == place.HOME / "backup" and not dst.exists(): return o      # 아직 첫 백업 전
    try:
        for f in sorted(dst.iterdir(), reverse=True):
            if m := NAME.fullmatch(f.name): o.append(dict(name=f.name, day=m[1], t=m[2], why=m[3], size=f.stat().st_size))
    except OSError: return None
    return o
def prune(dst):
    """자동 백업만 정리한다. 최근 며칠과 달마다 마지막 하나를 남기고, 손으로 만든 백업과 다른 파일은 건드리지 않는다"""
    m = place.machine(); L = [x for x in listing(dst) or [] if x["why"] == "auto"]; days, months, keep = set(), set(), set()
    for x in L:
        if x["day"] not in days and len(days) < max(1, m["daily"]): days.add(x["day"]); keep.add(x["name"])
        if x["day"][:6] not in months and len(months) < max(0, m["monthly"]): months.add(x["day"][:6]); keep.add(x["name"])
    out = []
    for x in L:
        f = pathlib.Path(dst) / x["name"]
        if x["name"] in keep: continue
        with open(f, "rb") as r: mine = r.read(len(MAGIC)) == MAGIC
        if mine: f.unlink(); out.append(x["name"])
    return out
# ---------------------------------------------------------------- 복원
STAGE = lambda: place.HOME / "restore"
def prepare(path, pw):
    """풀어서 검사만 한다. 지금 자료는 그대로다"""
    man = verify(path, pw=pw, out=STAGE() / "new"); p = dict(name=pathlib.Path(path).name, at=man["at"], app=man["app"], counts=man["counts"], now=summary_of(place.DATA), last=man["last"], ready=int(time.time())); place.write(STAGE() / "preview.json", json.dumps(p, ensure_ascii=False)); return p
def preview():
    try: return json.loads((STAGE() / "preview.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
def cancel(): shutil.rmtree(STAGE(), ignore_errors=True)
def apply():
    """지금 자료를 옆으로 옮기고 백업 자료를 넣는다. 하나라도 어긋나면 처음 상태로 되돌린다"""
    from .jobs import JOBS, Busy, Lock
    p = preview()
    if not p: raise BackupError("먼저 백업 파일을 고르세요.")
    locks = []; old = place.HOME / f"before-restore-{D.datetime.now():%Y%m%d-%H%M%S}"; moved, put = [], []
    try:
        try:
            for n in list(JOBS) + ["_backup"]: l = Lock(n); l.__enter__(); locks.append(l)
        except Busy as b: raise BackupError(f"'{JOBS.get(str(b), ('백업',))[0]}' 작업이 끝난 뒤 다시 누르세요.") from None
        with db.use() as c: c.execute("pragma wal_checkpoint(truncate)")
        old.mkdir()
        try:
            for n in [*place.PARTS, "desk.db-wal", "desk.db-shm"]:
                a = place.DATA / n
                if a.exists(): _mv(a, old / n); moved.append(n)
            for n in place.PARTS:
                a = STAGE() / "new" / n
                if a.exists(): _mv(a, place.DATA / n); put.append(n)
            db.init()
            if {k: v for k, v in summary_of(place.DATA).items() if k in p["counts"]} != p["counts"]: raise BackupError("복원한 자료의 항목 수가 백업과 다릅니다.")
        except Exception as e:
            for n in place.PARTS:                                  # 새로 넣은 것과 그 사이 만들어진 빈 폴더를 치운다
                if n in moved or n in put: shutil.rmtree(place.DATA / n, ignore_errors=True) if (place.DATA / n).is_dir() else (place.DATA / n).unlink(missing_ok=True)
            for n in ("desk.db-wal", "desk.db-shm"): (place.DATA / n).unlink(missing_ok=True)
            for n in moved: _mv(old / n, place.DATA / n)
            old.rmdir(); cancel(); raise BackupError("복원하지 못해 원래 자료로 되돌렸습니다. " + (str(e) if isinstance(e, BackupError) else type(e).__name__)) from None
        r = dict(at=int(time.time()), name=p["name"], before=p["now"], backup=p["counts"], after=summary_of(place.DATA), old=old.name); db.meta("restored", r); cancel(); return r
    finally:
        for l in reversed(locks): l.__exit__()
def _mv(a, b):
    for i in range(8):
        try: return a.replace(b)
        except PermissionError:
            if i == 7: raise
            time.sleep(.25 * (i + 1))      # 백신이나 화면이 잠깐 잡고 있는 경우
def main():
    db.init(); r = make(sys.argv[1] if sys.argv[1:] and sys.argv[1] in ("auto", "manual") else "manual"); print(r["msg"], r.get("name", ""), r.get("size", "")); raise SystemExit(0 if r["ok"] else 1)
if __name__ == "__main__": main()
