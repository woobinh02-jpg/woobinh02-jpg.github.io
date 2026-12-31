"""Market Screener 개인용(내 PC 전용). 화면은 web/, 수집·계산은 pipeline/ 을 그대로 쓰고, 여기에는 로컬 서버·저장·예약·수급·백업만 둔다."""
import sys as _s
VERSION = "2.4.2"
for _f in (_s.stdout, _s.stderr):                          # 윈도우 콘솔 글자표에 없는 문자를 찍다가 멈추지 않게 한다
    if hasattr(_f, "reconfigure"): _f.reconfigure(errors="replace")
