"""공통 계산. 모든 함수는 부작용이 없고, 결측은 NaN 으로 두며 0으로 채우지 않는다. 배열은 (거래일 T, 종목 N)."""
import numpy as np
NAN = np.nan


def ret(end, start): return (end / start - 1) * 100
def excess(target, bench): return target - bench
def rs_index(t1, b1, t0, b0): return 100 * (t1 / b1) / (t0 / b0)


def lag(a, n):
    o = np.full_like(a, NAN, dtype=float)
    if n < len(a): o[n:] = a[:len(a) - n]
    return o


def roll(a, n, fn, need=None, skip=0):
    """직전 n일 창(오늘 포함, skip=1이면 오늘 제외). 유효값이 need개 미만이면 NaN"""
    need = need or n; o = np.full(a.shape, NAN)
    for t in range(len(a)):
        e = t + 1 - skip; w = a[max(0, e - n):max(0, e)]
        if len(w) < need: continue
        ok = np.sum(~np.isnan(w), axis=0) >= need
        if np.any(ok):
            if a.ndim == 1: o[t] = fn(w)
            else: o[t, ok] = fn(w[:, ok], axis=0)
    return o


def pct(row, need=20):
    """동일 시장 백분위 0~100. 동점은 평균 순위, 유효 표본이 need개 미만이면 모두 결측"""
    o = np.full(len(row), NAN); ok = ~np.isnan(row); n = ok.sum()
    if n < need or n < 2: return o
    v = row[ok]; s = np.sort(v); o[ok] = (np.searchsorted(s, v, "left") + np.searchsorted(s, v, "right") - 1) / 2 / (n - 1) * 100
    return o


def pct_rows(a, need=20): return np.array([pct(r, need) for r in a])


def rank_desc(row):
    """1이 가장 큼. 동점은 같은 순위(1,2,2,4)"""
    o = np.full(len(row), NAN); ok = ~np.isnan(row); s = np.sort(row[ok]); o[ok] = ok.sum() - np.searchsorted(s, row[ok], "right") + 1
    return o
