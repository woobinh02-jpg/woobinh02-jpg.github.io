"""한 종목의 공매도·대차·신용 추이. 화면에서 불러올 때만 키움에 묻고, 같은 날 받은 값은 다시 묻지 않는다. 조회만 한다"""
import datetime as D, json, re, time
from . import kiwoom as K, jobs, place, vault
from .flows import now, ymd
def rows(L, f): return {str(r["dt"]): {a: K.num(r.get(b)) for a, b in f.items()} for r in L or [] if re.fullmatch(r"\d{8}", str(r.get("dt", "")))}
def path(c): return place.CACHE / "short" / f"{c}.json"
def cached(c):
    try: return json.loads(path(c).read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
def get(c, fetch=False):
    o = cached(c); t = now(); slot = lambda x: (x - D.timedelta(hours=18, minutes=30)).date()      # 저녁 집계가 끝나는 때를 하루의 경계로 본다
    if o and (not fetch or slot(D.datetime.fromtimestamp(o["at"], t.tzinfo)) == slot(t)): return o
    if not fetch: return None
    if jobs.busy("flowwatch"): raise K.Stop("관심종목 수급을 받는 중입니다. 끝난 뒤 다시 누르세요")
    try:
        with jobs.Lock("flow"):
            api = K.from_vault(vault.open_vault()); a, b = ymd(t - D.timedelta(days=150)), ymd(t); err = []
            try:
                api.login(); R = {}
                for k, (tr, body, key, f) in dict(s=("ka10014", dict(stk_cd=c, tm_tp="1", strt_dt=a, end_dt=b), "shrts_trnsn", dict(px="close_pric", w="trde_wght", q="shrts_qty", avg="shrts_avg_pric")), l=("ka20068", dict(strt_dt=a, end_dt=b, all_tp="0", stk_cd=c), "dbrt_trde_trnsn", dict(q="rmnd", a="remn_amt")), c=("ka10013", dict(stk_cd=c, dt=b, qry_tp="1"), "crd_trde_trend", dict(r="remn_rt"))).items():
                    L, cont = [], None
                    try:
                        for _ in range(5):
                            L += api._post(tr, body, cont=cont).get(key) or []; cont = api.next
                            if not cont or len(L) >= 90: break
                        R[k] = rows(L, f)
                        if not R[k]: err.append(tr)
                    except K.Stop as e:
                        if e.kind in ("auth", "ip", "net", "none"): raise
                        err.append(tr); R[k] = {}
            finally: api.logout()
    except jobs.Busy: raise K.Stop("종목별 수급을 받는 중입니다. 끝난 뒤 다시 누르세요") from None
    ds = sorted(set().union(*R.values()))[-90:]
    if not ds: raise K.Stop("키움이 이 종목의 공매도·대차 자료를 주지 않았습니다")
    o = dict(at=int(time.time()), d=[f"{x[:4]}-{x[4:6]}-{x[6:]}" for x in ds], miss=err, **{n: [abs(v) if (v := (R[k].get(x) or {}).get(f)) is not None else None for x in ds] for n, k, f in (("w", "s", "w"), ("sq", "s", "q"), ("avg", "s", "avg"), ("px", "s", "px"), ("lq", "l", "q"), ("la", "l", "a"), ("cr", "c", "r"))})
    path(c).parent.mkdir(parents=True, exist_ok=True); place.write(path(c), json.dumps(o, ensure_ascii=False, separators=(",", ":"))); return o
