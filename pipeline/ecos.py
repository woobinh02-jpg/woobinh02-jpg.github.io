"""한국은행 ECOS. 인증키는 환경변수 ECOS_API_KEY."""
import json, os, datetime as D, urllib.request as U
DAILY = {"KR3Y": ("817Y002", "D", "010200000", "국고채 3년"), "KR10Y": ("817Y002", "D", "010210000", "국고채 10년"), "KRAA": ("817Y002", "D", "010300000", "회사채 AA− 3년"),
         "KRCD": ("817Y002", "D", "010502000", "CD 91일"), "KRBASE": ("722Y001", "D", "0101000", "한국 기준금리")}
def fetch(stat, cyc, item, days):
    key = os.environ["ECOS_API_KEY"]; n = 10 if key == "sample" else 5000; days = 9 if key == "sample" and cyc == "D" else days
    a, b = D.date.today() - D.timedelta(days=days), D.date.today(); f = "%Y%m%d" if cyc == "D" else "%Y%m"
    j = json.loads(U.urlopen(f"https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/{n}/{stat}/{cyc}/{a.strftime(f)}/{b.strftime(f)}/{item}", timeout=40).read())
    if "StatisticSearch" not in j: raise RuntimeError(j.get("RESULT", {}).get("MESSAGE", "응답 오류"))
    t = lambda s: f"{s[:4]}-{s[4:6]}" + (f"-{s[6:]}" if len(s) == 8 else "")
    return [(t(r["TIME"]), float(r["DATA_VALUE"])) for r in j["StatisticSearch"]["row"] if r["DATA_VALUE"]]
