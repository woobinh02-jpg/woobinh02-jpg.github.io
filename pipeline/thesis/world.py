"""가설 엔진이 보는 세계. 확정된 종가만 담고, 각 시장의 날짜 축에 맞춰 '그날 마감 때 이미 알려진 값'으로 정렬한다.
한국 날짜에 미국 값을 붙일 때는 전날까지의 미국 종가만 쓴다. 뒤 날짜를 잘라내도(cut) 앞의 계산이 바뀌지 않는다."""
import json
import numpy as np
BM = {"KR": "^KS11", "US": "^GSPC"}; KEYS = ("C", "val", "sidx", "share", "sn", "srk", "rank", "new", "line", "corr", "B")
class World:
    def __init__(s, mk, series, ctx=None):
        """mk: {"KR": {days, C, …}} , series: [{id,name,region,d,v,unit}] , ctx: 사건·수급처럼 날짜 축이 없는 자료"""
        s.m = mk; s.S = {x["id"]: x for x in series}; s.ctx = ctx or {}; s.c = {}
        for z in mk.values(): z["T"] = len(z["days"]); z["ix"] = {d: i for i, d in enumerate(z["days"])}; z["col"] = {i: j for j, i in enumerate(z["ids"])}; z["sx"] = {n: k for k, n in enumerate(z["secs"])}
    def cut(s, **day):
        """day 까지만 남긴 세계(시험과 날짜순 재현용)"""
        M = {}
        for k, z in s.m.items():
            n = sum(d <= day[k] for d in z["days"]) if k in day else z["T"]; M[k] = {a: (b[:n] if a in KEYS or a == "days" else b) for a, b in z.items()}
        lim = max(day.values()); return World(M, [{**x, "v": x["v"][:n], "d": x["d"][:n]} for x in s.S.values() for n in [sum(d <= lim for d in x["d"])]], s.ctx)
    def memo(s, k, f):
        if k not in s.c: s.c[k] = f()
        return s.c[k]
    def align(s, i, mk):
        """지표 i 를 mk 시장 날짜에 맞춘 배열. 아직 알려지지 않은 날의 값은 직전 값을 쓴다"""
        def f():
            x = s.S[i]; side = "left" if mk == "KR" and x["region"] != "KR" else "right"; k = np.searchsorted(x["d"], s.m[mk]["days"], side) - 1; v = np.array(x["v"], float); return np.where(k >= 0, v[np.maximum(k, 0)], np.nan) if len(v) else np.full(s.m[mk]["T"], np.nan)
        return s.memo(("a", i, mk), f)
    def r1(s, mk): return s.memo(("r1", mk), lambda: np.vstack([np.full((1, s.m[mk]["C"].shape[1]), np.nan), s.m[mk]["C"][1:] / s.m[mk]["C"][:-1] - 1]).astype("f4"))
    def basket(s, mk, cols):
        """고정한 종목들의 동일가중(매일 다시 맞춤) 지수. 그날 두 종가가 모두 있는 종목만 평균한다. 하루 60% 넘는 변화는 기업행동으로 보고 뺀다"""
        r = s.r1(mk)[:, cols]; r = np.where(np.abs(r) > .6, np.nan, r); n = np.sum(np.isfinite(r), 1); return 100 * np.cumprod(1 + np.where(n > 0, np.nansum(r, 1) / np.maximum(n, 1), 0)), n
    def board(s, b):
        """시장별 전 종목(코스피 .KS, 코스닥 .KQ, S&P 500)"""
        mk = "US" if b == "SPX" else "KR"; e = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}.get(b, ""); return mk, np.array([j for j, i in enumerate(s.m[mk]["ids"]) if i.endswith(e)], int)
    def px(s, i, mk):
        def f():
            z = s.m[mk]
            if i == BM[mk]: return z["B"].astype(float)
            if i.startswith("sec:"): k = z["sx"].get(i.split(":", 2)[2]); return np.full(z["T"], np.nan) if k is None else z["sidx"][:, k].astype(float)
            if i.startswith("ew:"): return s.basket(mk, s.board(i[3:])[1])[0]
            if i in z["col"]: return z["C"][:, z["col"][i]].astype(float)
            return s.align(i, mk) if i in s.S else np.full(z["T"], np.nan)
        return s.memo(("p", i, mk), f)
    def panel(s, ids, mk): return s.memo(("n", mk, len(ids), ids[0] if ids else "", ids[-1] if ids else ""), lambda: np.column_stack([s.px(i, mk) for i in ids]) if ids else np.zeros((s.m[mk]["T"], 0)))
    def name(s, i, mk="KR"):
        if i.startswith("sec:"): return i.split(":", 2)[2]
        if i.startswith("ew:"): return {"KOSPI": "코스피 전 종목 동일가중", "KOSDAQ": "코스닥 전 종목 동일가중", "SPX": "S&P 500 종목 동일가중"}[i[3:]]
        for z in s.m.values():
            if i in z["col"]: return str(z["names"][z["col"][i]])
        return s.S[i]["name"] if i in s.S else i
    def next_us(s, i):
        """한국 거래일 t 마감 뒤부터 다음 한국 거래일 전까지 끝난 미국장들의 누적 변화(%). 다음 날 개장 전에 이미 알 수 있는 값이다"""
        def f():
            x = s.S[i]; d = s.m["KR"]["days"]; v = np.array(x["v"], float); a = np.searchsorted(x["d"], d, "left") - 1; b = np.append(a[1:], len(v) - 1); ok = (a >= 0) & (b > a); o = np.full(len(d), np.nan); o[ok] = (v[b[ok]] / v[a[ok]] - 1) * 100; return o
        return s.memo(("nu", i), f)
def lag(x, n): o = np.full(x.shape, np.nan); o[n:] = x[:-n] if n else x; return o
def ret(x, n): return (x / lag(x, n) - 1) * 100
def load(cache, out, ctx=None):
    """작업 폴더의 배열과 지표를 읽는다. 장중 값이면 마지막 날을 떼고, 그 값은 live 에 따로 둔다"""
    M, live = {}, {}
    for mk in ("KR", "US"):
        f = cache / f"base-{mk}.npz"
        if not f.exists(): continue
        with np.load(f) as q: z = {k: q[k] for k in q.files}
        z["days"] = [str(x) for x in z["days"]]; z["ids"] = [str(x) for x in z["ids"]]; z["secs"] = [str(x) for x in z["secs"]]
        if str(z["prov"][0]) == "live": live[mk] = {k: z[k][-1] for k in ("C", "B", "sidx")} | dict(day=z["days"][-1], at=int(z["at"][0])); z |= {k: z[k][:-1] for k in KEYS + ("days",)}
        M[mk] = z
    S = []
    for x in json.loads((out / "series.json").read_text(encoding="utf-8"))["series"]:
        d, v = x["d"], x["v"]
        if x.get("live") and d and d[-1] == x["live"]: d, v = d[:-1], v[:-1]
        S.append({**x, "d": d, "v": v})
    try: X = json.loads((out / "extra.json").read_text(encoding="utf-8"))["series"]
    except (OSError, ValueError, KeyError): X = []
    for x in X:                                                   # 이틀 뒤에 나오는 지수라, 값마다 두 영업일 뒤 날짜를 붙여 미리 안 것으로 만들지 않는다
        if x["id"].startswith("ofr:") and len(x["d"]) > 30: S.append(dict(id=x["id"], name=x["name"], region="US", grp="risk", d=x["d"][2:], v=x["v"][:-2]))
    return World(M, S, ctx), live
