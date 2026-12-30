"""Windows 작업 스케줄러 등록. 평일·토요일 07:10~21:10 30분마다(장전 07:10, 마감 17:10 포함), 로그온 2분 뒤에 '할 일이 있는지' 확인한다. 관리자 권한이 필요 없다."""
import os, re, subprocess
from xml.sax.saxutils import escape
from . import place
TASK = "MarketScreener 자동 갱신"
def _run(*a):
    r = subprocess.run(["schtasks", *a], capture_output=True, creationflags=0x08000000 if os.name == "nt" else 0); t = r.stdout + r.stderr
    for e in ("utf-8", "cp949"):
        try: return r.returncode, t.decode(e)
        except UnicodeError: pass
    return r.returncode, t.decode("utf-8", "replace")
def xml(user, logon=True):
    py = place.python()
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"><RegistrationInfo><Description>Market Screener 개인용: 시세·공시·실적·수급 갱신과 백업. 끄려면 화면의 설정에서 '자동 갱신 끄기'를 누르세요.</Description></RegistrationInfo>
<Triggers><CalendarTrigger><Repetition><Interval>PT30M</Interval><Duration>PT14H1M</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition><StartBoundary>2026-01-05T07:10:00+09:00</StartBoundary><Enabled>true</Enabled><ScheduleByWeek><DaysOfWeek><Monday/><Tuesday/><Wednesday/><Thursday/><Friday/><Saturday/></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek></CalendarTrigger>{f"<LogonTrigger><Enabled>true</Enabled><UserId>{escape(user)}</UserId><Delay>PT2M</Delay></LogonTrigger>" if logon else ""}</Triggers>
<Principals><Principal id="Author"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><AllowHardTerminate>true</AllowHardTerminate><StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable><Enabled>true</Enabled><Hidden>false</Hidden><WakeToRun>false</WakeToRun><ExecutionTimeLimit>PT4H</ExecutionTimeLimit><Priority>7</Priority></Settings>
<Actions Context="Author"><Exec><Command>{escape(py)}</Command><Arguments>-m desk.jobs auto</Arguments><WorkingDirectory>{escape(str(place.APP))}</WorkingDirectory></Exec></Actions></Task>'''
def on():
    if os.name != "nt": raise RuntimeError("이 운영체제에서는 cron 등에 'python -m desk.jobs auto' 를 직접 등록하세요.")
    user = f"{os.environ.get('USERDOMAIN', '.')}\\{os.environ['USERNAME']}"; f = place.RUN / "task.xml"; place.RUN.mkdir(parents=True, exist_ok=True); msg = ""
    try:
        for logon in (True, False):                              # 로그온 조건을 막아 둔 PC 에서는 시간 조건만 쓴다(놓친 실행은 켜진 뒤 바로 시작)
            f.write_text(xml(user, logon), encoding="utf-16"); c, msg = _run("/Create", "/TN", TASK, "/XML", str(f), "/F")
            if c == 0: place.machine(auto=True); return "로그온과 시간 예약" if logon else "시간 예약"
    finally: f.unlink(missing_ok=True)
    raise RuntimeError("작업 스케줄러에 등록하지 못했습니다: " + msg.strip()[:200])
def off():
    place.machine(auto=False)
    if os.name == "nt": _run("/Delete", "/TN", TASK, "/F")
def state():
    """실제 등록 여부와 마지막·다음 실행 시각"""
    if os.name != "nt": return dict(on=False, why="Windows 전용")
    c, t = _run("/Query", "/TN", TASK, "/XML")
    if c: return dict(on=False)
    c, v = _run("/Query", "/TN", TASK, "/FO", "CSV", "/NH"); r = re.findall(r'"([^"]*)"', v.splitlines()[0] if v.strip() else ""); return dict(on=True, next=r[1] if len(r) > 1 else None, st=r[2] if len(r) > 2 else None, mine=str(place.APP) in t)
def upgrade():
    """켜 둔 자동 갱신이 예전 시간표(08:10 시작)면 새 시간표로 바꾼다. 꺼 둔 것은 건드리지 않는다"""
    if os.name != "nt" or not place.machine()["auto"]: return False
    c, t = _run("/Query", "/TN", TASK, "/XML")
    if c or "T07:10:00" in t: return False
    try: on(); return True
    except RuntimeError: return False
