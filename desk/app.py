"""바탕화면 아이콘이 여는 시작점.  python -m desk.app [stop]   이미 실행 중이면 화면만 연다."""
import hashlib, json, os, sys, time, urllib.request, webbrowser
from . import place
def ping(port):
    try: j = json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/ping", timeout=2).read()); return j.get("app") == "market-screener" and j.get("home") == hashlib.sha256(str(place.HOME).encode()).hexdigest()[:16] and j
    except (OSError, ValueError): return False
def info():
    try: return json.loads((place.RUN / "server.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
def up(): i = info(); return i.get("port") if i and ping(i["port"]) else None
def stop():
    i = info()
    if not up(): return print("실행 중이 아닙니다")
    u = f"http://127.0.0.1:{i['port']}"; urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(u + "/api/quit", b"{}", {"X-Desk": i["token"], "Origin": u, "Content-Type": "application/json"}), timeout=5).read()
    for _ in range(40):
        if not up(): return print("종료했습니다")
        time.sleep(.25)
def main():
    if "stop" in sys.argv: return stop()
    p = up()
    if not p:
        from .server import spawn
        spawn("desk.server")
        for _ in range(120):
            time.sleep(.25); p = up()
            if p: break
    if p: webbrowser.open(f"http://127.0.0.1:{p}/") if "--no-browser" not in sys.argv else print(p); return
    msg = f"시작하지 못했습니다. {place.LOGS} 폴더의 기록을 확인하세요."
    if os.name == "nt": import ctypes; ctypes.windll.user32.MessageBoxW(0, msg, "Market Screener", 0x30)
    print(msg); raise SystemExit(1)
if __name__ == "__main__": main()
