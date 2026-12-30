"""저장 위치. 기본은 저장소 안이고, 개인용(desk)은 환경변수로 사용자 데이터 폴더를 지정한다. 코드 폴더에는 개인 자료를 쓰지 않는다."""
import datetime, os, pathlib, time
def utc(ts):
    """유닉스 시각 → UTC. 윈도우의 fromtimestamp 는 1970년 이전(음수)에서 오류가 나므로 더해서 구한다"""
    return datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(seconds=ts)
def swap(t, p):
    """다 쓴 파일로 한 번에 바꾼다. 윈도우에서 화면이 읽는 순간과 겹치면 잠깐 기다린다"""
    for i in range(12):
        try: return t.replace(p)
        except PermissionError:
            if i == 11: raise
            time.sleep(.05 * (i + 1))
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(os.getenv("TD_OUT") or ROOT / "web/data")            # 화면이 읽는 자료
CACHE = pathlib.Path(os.getenv("TD_CACHE") or ROOT / ".cache")          # 원시 시세 등 작업용
STATE = pathlib.Path(os.getenv("TD_STATE") or ROOT / "pipeline/data")   # 상장사 목록, 주식 수
LOCAL = bool(os.getenv("TD_OUT"))
for p in (OUT, CACHE, STATE): p.mkdir(parents=True, exist_ok=True)
