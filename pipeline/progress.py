"""진행 상황 출력. 개인용 작업 관리자가 '@P {...}' 줄을 읽어 화면에 보여 준다. 5초마다 또는 묶음이 끝날 때 한 줄"""
import json, threading, time
class Progress:
    def __init__(s, stage, total, every=5): s.stage, s.total, s.every = stage, total, every; s.c = dict(ok=0, skip=0, fail=0); s.t = 0; s.lock = threading.Lock(); s.show(True)
    def add(s, kind="ok", n=1):
        with s.lock: s.c[kind] += n
        s.show()
    def show(s, force=False):
        with s.lock:
            done = sum(s.c.values())
            if not force and done < s.total and time.time() - s.t < s.every: return
            s.t = time.time(); print("@P " + json.dumps(dict(stage=s.stage, total=s.total, done=done, **s.c, at=int(s.t)), ensure_ascii=False), flush=True)
