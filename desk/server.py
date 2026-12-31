"""로컬 화면 서버. 127.0.0.1 에만 열고, 주소(Host)와 요청 출처를 확인한다. 인증키는 어떤 응답에도 넣지 않는다."""
import base64, hashlib, hmac, http.server, json, mimetypes, os, pathlib, re, secrets, subprocess, sys, threading, time, urllib.parse
from . import VERSION, backup, db, diag, flows, jobs, kiwoom, place, schedule, shorts, telegram, vault
WEB = place.APP / "web"; TOKEN = secrets.token_urlsafe(32); WRITE = threading.Lock(); LOOP = "127.0.0.1"
mimetypes.add_type("text/javascript", ".js")
def spawn(*a, window=False):
    kw = dict(creationflags=0x00000008 | 0x00000200) if os.name == "nt" else dict(start_new_session=True)      # 서버를 꺼도 작업은 이어진다
    return subprocess.Popen([place.python(), "-m", *a], cwd=place.APP, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=os.environ | dict(PYTHONUTF8="1"), **kw)
def state():
    jobs.health(); m = place.machine(); J = []
    for n, j in jobs.JOBS.items(): s = jobs.stat(n); s.pop("hist", None); s.pop("pid", None); J.append(dict(k=n, t=j[0], need=j[3], **{a: b for a, b in s.items() if a not in ("k", "t")}))
    with db.use() as c: R = [dict(r) for r in c.execute("select job,trig,start,stop,st,msg from runs order by id desc limit 40")]; F = c.execute("select count(*), sum(err is not null) from fstat").fetchone()
    B = backup.listing(); L = db.meta("backups") or []
    return dict(v=VERSION, now=int(time.time()), jobs=J, runs=R, auto=m["auto"], contact=m.get("contact") or "", sched=diag.once("sch", 20, schedule.state), last=jobs.stat("_auto"), keys=vault.have(), flow=db.meta("fstate"), fcount=[F[0], F[1] or 0], ktest=db.meta("ktest"), dialog=db.meta("dialog"),
                backup=dict(folder=m["backup"], daily=m["daily"], monthly=m["monthly"], files=B, last=L[-1] if L else None, ok=next((x for x in reversed(L) if x["ok"]), None), preview=backup.preview(), restored=db.meta("restored"), local=m["backup"].startswith(str(place.HOME))), size=diag.sizes(), missing=diag.once("miss", 30, diag.missing), home=str(place.HOME), personal=dict(rev=db.personal()["rev"], at=db.personal()["at"]), win=os.name == "nt")
class Http(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"; server_version = "MarketScreener"; sys_version = ""
    def log_message(s, *a): pass
    def guard(s, write):
        """True 면 통과. 원격(본인 기기)에서 온 요청이면 s.remote 를 켠다"""
        s.remote = False; h = (s.headers.get("Host") or "").lower(); port = s.server.server_address[1]; rh = (place.machine().get("remote_host") or "").lower(); proxied = any(k.lower().startswith(("x-forwarded", "forwarded", "tailscale-", "via")) for k in s.headers.keys())
        if h in (f"{LOOP}:{port}", f"localhost:{port}") and not proxied: base = {f"http://{LOOP}:{port}", f"http://localhost:{port}"}
        elif rh and h == rh and s.headers.get("Tailscale-User-Login"): s.remote = True; base = {f"https://{rh}"}
        else: return False
        if s.path.startswith(("/api", "/data")) and s.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"): return False
        o = s.headers.get("Origin")
        if o and o.lower() not in base or write and not o: return False
        return True
    def out(s, code, body=b"", ct="application/json; charset=utf-8", **h):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        s.send_response(code); s.send_header("Content-Type", ct); s.send_header("Content-Length", str(len(body)))
        for k, v in dict({"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin"}, **{k.replace("_", "-"): v for k, v in h.items()}).items(): s.send_header(k, v)
        s.end_headers()
        if s.command != "HEAD": s.wfile.write(body)
    def token(s): return hmac.compare_digest(s.headers.get("X-Desk", ""), TOKEN)
    def do_HEAD(s): s.do_GET()
    def do_GET(s):
        try: s.get()
        except (ConnectionError, TimeoutError): pass
        except Exception as e: s.fail(e)
    def fail(s, e):
        try: s.out(500, dict(err=f"처리하지 못했습니다({type(e).__name__})"))
        except Exception: s.close_connection = True
    def get(s):
        if not s.guard(False): return s.out(403, dict(err="이 주소로는 열 수 없습니다"))
        u = urllib.parse.urlsplit(s.path); p = urllib.parse.unquote(u.path)
        if p == "/api/ping": return s.out(200, dict(app="market-screener", home=hashlib.sha256(str(place.HOME).encode()).hexdigest()[:16], v=VERSION))
        if p.startswith("/api/"):
            if not s.token(): return s.out(403, dict(err="화면을 새로고침하세요"))
            if p == "/api/personal": return s.out(200, db.personal())
            if m := re.fullmatch(r"/api/flow/(\d[0-9A-Z]{5})", p): return s.out(200, flows.detail(m[1]))
            if s.remote: return s.out(403, dict(err="이 기능은 노트북에서만 쓸 수 있습니다"))
            if m := re.fullmatch(r"/api/short/(\d[0-9A-Z]{5})", p): return s.out(200, shorts.get(m[1]) or {})
            if p == "/api/state": return s.out(200, state())
            if p == "/api/tg": return s.out(200, telegram.view())
            if p == "/api/diag": return s.out(200, diag.load())
            if m := re.fullmatch(r"/api/log/(\w+)", p):
                f = place.LOGS / f"{m[1]}.log"; return s.out(200, dict(t=f.read_text(encoding="utf-8", errors="replace")[-12000:] if m[1] in jobs.JOBS and f.exists() else "기록이 없습니다"))
            return s.out(404, dict(err="없는 기능"))
        if p in ("/", "/index.html"):
            h = (WEB / "index.html").read_text(encoding="utf-8"); h = h.replace('<meta charset="utf-8">', f'<meta charset="utf-8"><meta name="td-local" content="{TOKEN}"{" data-remote" if s.remote else ""}>', 1); hs = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()}'" for x in re.findall(r"<script>(.*?)</script>", h, re.S))
            return s.out(200, h.encode(), "text/html; charset=utf-8", Content_Security_Policy=f"default-src 'none'; script-src 'self' {hs}; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; font-src https://cdn.jsdelivr.net; img-src 'self' data:; connect-src 'self'; frame-src https://t.me; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        for root, rel in ([(place.OUT, p[6:])] if p.startswith("/data/") else [(WEB, p[1:])]):
            f = (root / rel).resolve()
            if root.resolve() in f.parents and f.is_file() and not (root == WEB and "data" in f.relative_to(WEB.resolve()).parts[:1]):
                t = f.stat(); e = f'"{t.st_mtime_ns:x}-{t.st_size:x}"'
                if s.headers.get("If-None-Match") == e: return s.out(304, b"", ETag=e)
                ct = mimetypes.guess_type(f.name)[0] or "application/octet-stream"; return s.out(200, f.read_bytes(), ct + ("; charset=utf-8" if ct.startswith("text") or "json" in ct else ""), ETag=e)
        s.out(204 if p.startswith("/data/") else 404, b"" if p.startswith("/data/") else dict(err="없는 파일"))      # 아직 받지 않은 자료
    def do_PUT(s): s.do_POST()
    def do_POST(s):
        try: s.post()
        except (ConnectionError, TimeoutError): pass
        except Exception as e: s.fail(e)
    def post(s):
        n = int(s.headers.get("Content-Length") or 0)
        if n > 30 << 20 or n < 0: s.close_connection = True; return s.out(413, dict(err="너무 큽니다"))
        raw = s.rfile.read(n)
        if not s.guard(True) or not s.token() or not (s.headers.get("Content-Type") or "").startswith("application/json"): return s.out(403, dict(err="허용하지 않은 요청입니다. 화면을 새로고침하세요"))
        try: b = json.loads(raw or b"{}"); assert isinstance(b, dict)
        except (ValueError, AssertionError): return s.out(400, dict(err="형식이 맞지 않습니다"))
        p = urllib.parse.urlsplit(s.path).path
        if p == "/api/personal":
            try:
                with WRITE: return s.out(200, dict(rev=db.save_personal(b.get("data"), b.get("rev"), str(b.get("why", "")))))
            except db.Conflict as e: return s.out(409, dict(err="다른 창에서 먼저 바뀌었습니다", rev=e.args[0]))
            except ValueError as e: return s.out(400, dict(err=str(e)))
        if s.remote: return s.out(403, dict(err="이 기능은 노트북에서만 쓸 수 있습니다"))
        r = s.admin(p[5:], b); s.out(*(r if isinstance(r, tuple) else (200, r or dict(ok=1))))
    def admin(s, a, b):
        if a == "run":
            w = b.get("what"); arg = [w] if w in ("now", "retry") or w in jobs.JOBS else None
            if not arg: return 400, dict(err="없는 작업입니다")
            if w in jobs.JOBS and jobs.busy(w): return 409, dict(err="이미 실행 중입니다. 겹쳐 실행하지 않습니다")
            spawn("desk.jobs", *arg); return
        if a == "short":
            c = str(b.get("c") or "")
            if not re.fullmatch(r"\d[0-9A-Z]{5}", c): return 400, dict(err="국내 종목만 조회합니다")
            try: return shorts.get(c, True)
            except (kiwoom.Stop, vault.VaultError) as e: return 409, dict(err=str(e))
        if a == "ktest":
            with WRITE: return flows.test()
        if a == "dialog":
            w = b.get("what")
            if w not in ("kiwoom", "data", "telegram", "folder", "password", "restore"): return 400, dict(err="없는 창입니다")
            q = getattr(s.server, "dlg", None)
            if q and q.poll() is None: return 409, dict(err="이미 열린 창이 있습니다. 작업 표시줄을 확인하세요")
            s.server.dlg = spawn("desk.dialogs", w); return
        if a == "forget":
            w = dict(kiwoom=["Kiwoom/appkey", "Kiwoom/secretkey"], data=["Api/DART_API_KEY", "Api/ECOS_API_KEY", "Api/FRED_API_KEY", "Api/DATA_GO_KR_SERVICE_KEY", "Api/KOSIS_API_KEY", "Api/EIA_API_KEY"]).get(b.get("what"))
            if not w: return 400, dict(err="없는 항목입니다")
            v = vault.open_vault(); [v.delete(x) for x in w]; return
        if a == "auto":
            try: r = schedule.on() if b.get("on") else schedule.off()
            except RuntimeError as e: return 500, dict(err=str(e))
            finally: diag._c.pop("sch", None)
            return dict(ok=1, msg=r)
        if a == "backup": spawn("desk.backup", "manual"); return
        if a == "keep":
            d, m = int(b.get("daily", 7)), int(b.get("monthly", 12))
            if not (1 <= d <= 60 and 0 <= m <= 60): return 400, dict(err="일별은 1~60, 월별은 0~60 사이로 정하세요")
            place.machine(daily=d, monthly=m); return
        if a == "restore":
            try:
                with WRITE: return backup.apply()
            except backup.BackupError as e: return 409, dict(err=str(e))
        if a == "restore-cancel": backup.cancel(); return
        if a == "tg":
            w = b.get("what")
            try:
                with WRITE:
                    if w == "pair": return telegram.pair()
                    if w in ("yes", "no"): telegram.confirm(w == "yes")
                    elif w == "unlink": telegram.unlink()
                    elif w == "test": telegram.test()
                    elif w == "set" and b.get("k") in ("recv", "send", "reply"):
                        if b.get("on") and b["k"] == "send" and not telegram.conf()["chat"]: return 409, dict(err="먼저 본인 확인을 마치세요")
                        telegram.conf(**{b["k"]: bool(b.get("on"))})
                    else: return 400, dict(err="없는 항목입니다")
            except telegram.Fail as e: return 409, dict(err=str(e))
            return telegram.view()
        if a == "contact":
            t = str(b.get("t") or "").strip()
            if t and not re.fullmatch(r"[\w.+-]{1,64}@[\w-]+(\.[\w-]+)+", t): return 400, dict(err="이메일 주소 형식이 아닙니다")
            if re.search(r"@(naver\.com|.*noreply\..*)$", t, re.I): return 400, dict(err="SEC가 이 메일 주소를 받아 주지 않습니다. 학교 메일이나 Gmail 주소를 넣어 주세요")
            place.machine(contact=t); t and spawn("desk.jobs", "extra", "f13"); return
        if a == "book":
            import base64
            from . import facts
            try: C, miss, iss, J = facts.read([base64.b64decode(x, validate=True) for x in (b.get("files") or [])[:8]])
            except Exception as e: return 400, dict(err="엑셀을 읽지 못했습니다. .xlsx 파일인지 확인하세요" + (f" ({e})" if isinstance(e, ValueError) and "큽니다" in str(e) else ""))
            if C or iss: facts.save(C, iss)
            return dict(n=len(C), miss=miss, iss=len(iss), journal=J)
        if a == "times":
            t = str(b.get("t"))
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d,([01]\d|2[0-3]):[0-5]\d", t) or not t[:5] < "09:00" <= "15:40" <= t[6:]: return 400, dict(err="장전은 09:00 전, 마감은 15:40 뒤로 정하세요")
            place.machine(brief=t); return
        if a == "csv":
            sys.path.insert(0, str(place.APP / "pipeline")) if str(place.APP / "pipeline") not in sys.path else None
            import extra; k = b.get("src")
            if k not in extra.SRC: return 400, dict(err="없는 자료입니다")
            f = place.STATE / "extra" / f"{k}.csv"
            if b.get("text") is None: f.unlink(missing_ok=True); return
            ok, bad = extra.inbox(str(b["text"])[:5_000_000])
            if bad or not ok: return 400, dict(err="파일을 넣지 않았습니다. " + " / ".join(bad[:4] or ["값이 없습니다"]))
            f.parent.mkdir(parents=True, exist_ok=True); place.write(f, str(b["text"])); spawn("desk.jobs", "extra", "thesis"); return dict(ok=1, msg=f"{len(ok)}개 자료, {sum(len(x['v']) for x in ok)}개 값을 넣었습니다")
        if a == "quit": threading.Thread(target=s.server.shutdown, daemon=True).start(); return
        return 404, dict(err="없는 기능")
class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True; allow_reuse_address = os.name != "nt"      # 윈도우에서는 다른 프로그램과 주소가 겹치지 않게 한다
def open_server():
    p0 = place.machine()["port"]
    for p in [p0, *range(47821, 47841)]:
        try: s = Server((LOOP, p), Http)
        except OSError: continue
        if p != p0: place.machine(port=p)
        return s
    raise SystemExit("빈 포트를 찾지 못했습니다")
def main():
    db.init(); jobs.seed()
    try: lock = jobs.Lock("_server"); lock.__enter__()
    except jobs.Busy: return print("이미 실행 중입니다")
    s = open_server(); info = place.RUN / "server.json"; place.write(info, json.dumps(dict(port=s.server_address[1], pid=os.getpid(), token=TOKEN))); print("열림", s.server_address)
    threading.Thread(target=telegram.loop, daemon=True).start()
    if "--quiet" not in sys.argv:
        if not (place.OUT / "scan/latest-KR.json").exists(): spawn("desk.jobs", "now")
        elif place.machine()["auto"]: schedule.upgrade(); spawn("desk.jobs", "auto")                     # 꺼져 있던 동안의 것을 보충
    try: s.serve_forever()
    except KeyboardInterrupt: pass
    finally: s.server_close(); info.unlink(missing_ok=True); lock.__exit__()
if __name__ == "__main__": main()
