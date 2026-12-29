"""주요 일정 → web/data/calendar.json. 시각은 모두 한국시간. FOMC 는 연준 페이지에서 확인하고, 실패하면 아래 목록을 쓴다."""
import json, re, pathlib, datetime as D, urllib.request as U
from zoneinfo import ZoneInfo
OUT = pathlib.Path(__file__).parent.parent / "web/data/calendar.json"; NY, SEOUL = ZoneInfo("America/New_York"), ZoneInfo("Asia/Seoul")
BLS, BOK, FED = "https://www.bls.gov/schedule/2027/home.htm", "https://www.bok.or.kr", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
JOBS = "01-08 02-05 03-05 04-02 05-07 06-04 07-02 08-06 09-03 10-08 11-05 12-03".split()
CPI = "01-13 02-11 03-10 04-13 05-12 06-10 07-14 08-11 09-14 10-14 11-10 12-10".split()
PPI = "01-14 02-12 03-12 04-14 05-13 06-11 07-15 08-10 09-10 10-15 11-12 12-15".split()
JOLTS = "01-05 02-02 03-09 03-30 05-04 06-02 06-29 08-03 08-31 10-05 11-02 12-01".split()
KRW = "01-14 02-25 04-09 05-27 07-15 08-26 10-15 11-25".split()
FOMC = [(m, d) for m, d in ((1, 27), (3, 17), (4, 28), (6, 9), (7, 28), (9, 15), (10, 27), (11, 17))]
def us(y, md, hh, mm):
    m, d = map(int, md.split("-")); return D.datetime(y, m, d, hh, mm, tzinfo=NY).astimezone(SEOUL)
def nth(y, m, wd, n):
    d = D.date(y, m, 1); return d + D.timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))
def main():
    ev = []; note = "연준 공식 일정"
    def put(t, title, region, level, why, src, tags, clock=True): ev.append(dict(d=str(t.date()) if isinstance(t, D.datetime) else str(t), t=t.strftime("%H:%M") if clock else "", title=title, region=region, level=level, why=why, src=src, tags=tags))
    y = 2027; ref = lambda i: f"{(i + 11) % 12 + 1}월"
    for i, x in enumerate(JOBS): put(us(y, x, 8, 30), f"미국 {ref(i)} 고용보고서", "US", 3, "일자리와 임금이 금리 경로를 바꿉니다", BLS, ["금리·연준", "물가·경기"])
    for i, x in enumerate(CPI): put(us(y, x, 8, 30), f"미국 {ref(i)} 소비자물가", "US", 3, "근원물가의 전월비가 핵심입니다", BLS, ["금리·연준", "물가·경기"])
    for i, x in enumerate(PPI): put(us(y, x, 8, 30), f"미국 {ref(i)} 생산자물가", "US", 2, "PCE 물가를 가늠하는 재료입니다", BLS, ["물가·경기"])
    for x in JOLTS: put(us(y, x, 10, 0), "미국 구인·이직 보고서", "US", 1, "노동시장의 수요를 봅니다", BLS, ["물가·경기"])
    for x in KRW: put(D.date(y, *map(int, x.split("-"))), "한국은행 기준금리 결정", "KR", 3, "국내 금리와 원화, 은행·건설주에 직접 영향을 줍니다", BOK, ["금리·연준", "환율"], False)
    try:
        h = U.urlopen(U.Request(FED, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8", "replace"); i = h.index("2027 FOMC"); t = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", h[i:i + 9000]))
        M = "January February March April May June July August September October November December".split()
        got = [(M.index(a) + 1, int(b)) for a, b in re.findall(r"(%s) \d+-(\d+)\*?" % "|".join(M), t.split("Note:")[0])]
        fomc = got if len(got) == 8 else FOMC
    except Exception as e: print("FOMC 확인 실패, 저장된 일정 사용", e); fomc = FOMC
    for m, d in fomc: put(D.datetime(y, m, d, 14, 0, tzinfo=NY).astimezone(SEOUL), "FOMC 금리 결정", "US", 3, "결정문과 기자회견의 표현 변화가 중요합니다", FED, ["금리·연준", "환율"])
    for d, t, r in ((D.date(2026, 12, 31), "한국 증시 연말 휴장", "KR"), (D.date(2027, 1, 1), "한국·미국 증시 새해 휴장", "KR")): put(d, t, r, 1, "거래가 없는 날입니다", "", ["증시"], False)
    for m in range(1, 13):
        put(nth(y, m, 3, 2), "국내 옵션 만기" if m % 3 else "국내 선물·옵션 동시 만기", "KR", 1 if m % 3 else 2, "장 막판 수급이 흔들릴 수 있습니다. 휴장일과 겹치면 앞당겨집니다", "", ["증시"], False)
        put(nth(y, m, 4, 3), "미국 옵션 만기" if m % 3 else "미국 선물·옵션 동시 만기", "US", 1 if m % 3 else 2, "거래량과 변동성이 커질 수 있습니다. 휴장일과 겹치면 앞당겨집니다", "", ["증시"], False)
    ev.sort(key=lambda e: (e["d"], e["t"])); OUT.write_text(json.dumps(dict(events=ev), ensure_ascii=False, separators=(",", ":"))); print(len(ev), fomc, ev[:9])
if __name__ == "__main__": main()
