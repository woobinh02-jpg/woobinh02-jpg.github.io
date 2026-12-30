"""Leadership Score v1. 산식은 docs/METHOD.md 와 같고, 배점은 web/data/scan/model.json 으로도 공개한다."""
import numpy as np
from .calc import NAN, lag, roll, pct_rows, rank_desc
VERSION = "ls-1.1"      # 1.1: 국내 종목군을 상장사 전체로 넓히고, 20일 평균 거래대금 기준(MIN_VAL)을 넘는 종목끼리만 순위를 매긴다
MIN_VAL = {"KR": 1e9, "US": 0}
# 항목: (이름, 배점, [(변수, 항목 안 비중, 설명, 단위)])
MODEL = [
    ("strength", "상승 강도", 20, [("r1", 15, "1일 수익률", "%"), ("r5", 25, "5일 수익률", "%"), ("r20", 30, "20일 수익률", "%"), ("r60", 20, "60일 수익률", "%"), ("accel", 10, "단기 가속도(5일 수익률 − 20일 수익률÷4)", "%p")]),
    ("value", "거래대금", 20, [("val", 25, "당일 거래대금", "원"), ("val20", 25, "20일 평균 거래대금", "원"), ("vr", 25, "당일 ÷ 직전 20일 평균", "배"), ("vjump", 10, "거래대금 순위 상승폭(직전 20일 평균 순위 − 당일 순위)", "계단"), ("turn", 15, "거래대금 ÷ 시가총액", "%")]),
    ("rs", "상대강도", 20, [("sx5", 15, "섹터 동료 평균 대비 5일(자신 제외)", "%p"), ("sx20", 25, "섹터 동료 평균 대비 20일(자신 제외)", "%p"), ("sx60", 15, "섹터 동료 평균 대비 60일(자신 제외)", "%p"), ("rstrend", 20, "시장 대비 상대강도선 ÷ 20일 평균", "%"), ("rshigh", 25, "시장 대비 상대강도선의 120일 고점 대비 위치", "%")]),
    ("impact", "시장 파급력", 10, [("mcap", 40, "시가총액(추정)", "원"), ("mc1", 10, "1일 시총 증가액", "원"), ("mc5", 20, "5일 시총 증가액", "원"), ("vadd", 30, "시장 거래대금 증가에 더한 금액(당일 − 20일 평균)", "원")]),
    ("trend", "추세 지속성", 10, [("hi252", 30, "52주 최고가 대비 위치", "%"), ("hi60", 20, "60일 최고가 대비 위치", "%"), ("slope", 25, "20일선 기울기(5일 변화)", "%"), ("updn", 25, "상승일 거래량 비중 − 하락일 거래량 비중(20일)", "%p")]),
    ("sector", "섹터 주도력", 10, [("srank", 30, "섹터 안 20일 수익률 백분위", "점"), ("vrank", 25, "섹터 안 거래대금 백분위", "점"), ("secx", 25, "소속 섹터의 시장 대비 20일 초과수익률", "%p"), ("secup", 20, "섹터 안 5일 동반 상승 비율", "%")]),
    ("defense", "하락장 방어력", 10, [("down", 50, "최근 20일 중 시장 하락일의 평균 초과수익률", "%p"), ("crash", 20, "최근 20일 중 시장 급락일(−1% 이하)의 평균 초과수익률", "%p"), ("mdd", 30, "최근 20일 최대낙폭", "%")]),
]
CORE = ["r1", "r5", "r20", "r60", "val", "val20", "vr", "rstrend", "sx20"]      # 하나라도 없으면 정식 순위에서 뺀다
MIN_COVER = 85
AS_IS = {"srank", "vrank"}                                                      # 이미 섹터 안 백분위인 변수
def features(C, H, L, V, B, sec, shares, minval=0):
    """sec: 종목별 섹터 번호. shares: 종목별 주식 수(없으면 NaN)"""
    T, N = C.shape; f = {}; R = lambda n: (C / lag(C, n) - 1) * 100; bR = lambda n: ((B / lag(B, n) - 1) * 100)[:, None]
    mean, mx = np.nanmean, np.nanmax
    for n in (1, 5, 20, 60, 120, 252): f[f"r{n}"] = R(n)
    f["accel"] = f["r5"] - f["r20"] / 4
    val = C * V; val[V <= 0] = NAN; f["val"] = val; prior = roll(val, 20, mean, 15, 1); f["val20"] = roll(val, 20, mean, 15); f["val5"] = roll(val, 5, mean, 4)
    f["vr"] = np.where(prior > 0, val / np.where(prior > 0, prior, 1), NAN); f["vadd"] = val - prior
    vr0 = np.array([rank_desc(x) for x in val]); f["valrank"] = vr0; f["vjump"] = np.array([rank_desc(x) for x in prior]) - vr0
    mc = C * shares[None, :]; f["mcap"] = mc; f["turn"] = val / mc * 100; f["mc1"] = mc - lag(mc, 1); f["mc5"] = mc - lag(mc, 5)
    for n in (1, 5, 20, 60, 120): f[f"mx{n}"] = f[f"r{n}"] - bR(n)
    rs = C / B[:, None]; f["rs"] = rs; f["rstrend"] = (rs / roll(rs, 20, mean, 20) - 1) * 100; f["rshigh"] = (rs / roll(rs, 120, mx, 60) - 1) * 100
    f["hi252"] = (C / roll(H, 252, mx, 120) - 1) * 100; f["hi60"] = (C / roll(H, 60, mx, 60) - 1) * 100; f["lo252"] = (C / roll(L, 252, np.nanmin, 120) - 1) * 100
    f["newhi"] = np.where(np.isnan(f["hi252"]), NAN, H >= roll(H, 252, mx, 120)); f["newlo"] = np.where(np.isnan(f["lo252"]), NAN, L <= roll(L, 252, np.nanmin, 120)); f["ch120"] = (C / roll(C, 120, mx, 60) - 1) * 100
    for n in (20, 60, 120, 200): f[f"ma{n}"] = roll(C, n, mean, n)
    f["slope"] = (f["ma20"] / lag(f["ma20"], 5) - 1) * 100
    up, dn, tot = (roll(np.where(np.isnan(f["r1"]), NAN, np.where(c, V, 0.)), 20, np.nansum, 20) for c in (f["r1"] > 0, f["r1"] < 0, f["r1"] > -1e9)); f["updn"] = np.where(tot > 0, (up - dn) / np.where(tot > 0, tot, 1) * 100, NAN)
    f["E"] = f["val20"] >= minval if minval else np.isfinite(C) | True; seen = lambda a: np.where(f["E"], a, NAN)      # 순위 대상. 그날까지의 거래대금만 쓴다
    # 섹터 비교는 자기 자신을 뺀 나머지 종목의 동일가중 평균과 비교한다(다른 종목이 2개 이상일 때만)
    for k in ("sx5", "sx20", "sx60", "srank", "vrank", "secx", "secup"): f[k] = np.full((T, N), NAN)
    for s in np.unique(sec):
        j = np.where(sec == s)[0]
        for n in (5, 20, 60):
            x = seen(f[f"r{n}"])[:, j]; c = np.sum(~np.isnan(x), 1)[:, None]; f[f"sx{n}"][:, j] = np.where(c >= 3, x - (np.nansum(x, 1)[:, None] - x) / np.maximum(c - 1, 1), NAN)
        f["srank"][:, j] = pct_rows(seen(f["r20"])[:, j], 3); f["vrank"][:, j] = pct_rows(seen(f["val20"])[:, j], 3)
        x = seen(f["r20"])[:, j]; ok = np.sum(~np.isnan(x), 1) >= 3; f["secx"][np.ix_(ok, j)] = (np.nanmean(x[ok], 1) - bR(20)[ok, 0])[:, None]
        x = seen(f["r5"])[:, j]; ok = np.sum(~np.isnan(x), 1) >= 3; f["secup"][np.ix_(ok, j)] = (np.nansum(x[ok] > 0, 1) / np.sum(~np.isnan(x[ok]), 1) * 100)[:, None]
    e = f["mx1"]; b1 = bR(1)
    for k, c in (("down", b1 < 0), ("crash", b1 <= -1)):
        n_ok = roll(np.where(np.isnan(e), NAN, np.where(c, 1., 0.)), 20, np.nansum, 20); s = roll(np.where(np.isnan(e), NAN, np.where(c, e, 0.)), 20, np.nansum, 20); f[k] = np.where(n_ok > 0, s / np.where(n_ok > 0, n_ok, 1), NAN)
    f["mdd"] = np.full((T, N), NAN)
    for t in range(19, T):
        w = C[t - 19:t + 1]; ok = ~np.isnan(w).any(0)
        if ok.any(): f["mdd"][t, ok] = ((w[:, ok] / np.maximum.accumulate(w[:, ok], 0) - 1) * 100).min(0)
    return f
def score(f, t0=0):
    """(항목 점수 7개, 총점, 충족률, 백분위 dict). 결측 변수는 빼고 남은 비중으로 다시 나눈다."""
    P = {}; comp = {}; cover = 0; first = f["r1"]
    core = np.all([~np.isnan(f[k]) for k in CORE], axis=0)
    for key, _, pts, vs in MODEL:
        num = np.zeros(first.shape); den = np.zeros(first.shape)
        for k, w, *_ in vs:
            p = f[k] if k in AS_IS else np.full(first.shape, NAN)
            if k not in AS_IS: p[t0:] = pct_rows(np.where(f["E"], f[k], NAN)[t0:])
            P[k] = p; ok = ~np.isnan(p); num += np.where(ok, p, 0) * w; den += np.where(ok, w, 0)
        comp[key] = np.where(den > 0, num / np.where(den > 0, den, 1) * pts / 100, NAN); cover = cover + den / 100 * pts
    pts = {m[0]: m[2] for m in MODEL}; have = sum(np.where(np.isnan(comp[k]), 0, pts[k]) for k in comp); total = np.where(have > 0, sum(np.nan_to_num(comp[k]) for k in comp) / np.where(have > 0, have, 1) * 100, NAN)
    return comp, np.where(f["E"], total, NAN), cover, P, core & f["E"] & (cover >= MIN_COVER)
def grade(total, sp, vp):
    """sp, vp: 상승 강도와 거래대금 항목 점수의 시장 내 백분위"""
    if total is None or np.isnan(total): return None, None
    if total >= 90:
        miss = [n for n, p in (("상승 강도", sp), ("거래대금", vp)) if not p >= 90]
        return ("A", f"90점 이상이지만 {'·'.join(miss)}이 상위 10% 밖") if miss else ("S", None)
    return next(g for g, x in (("A", 80), ("B", 70), ("C", 60), ("D", -1)) if total >= x), None
