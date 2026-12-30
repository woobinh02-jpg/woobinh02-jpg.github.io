"""조건 검색용 기술적 지표. 점수·단계 판정에는 쓰지 않는다. 종목마다 거래된 날만 이어서 오늘 값 하나를 낸다.
하루 변동이 상·하한을 크게 넘으면(한국 31%, 미국 60%) 감자·분할 같은 기업행동으로 보고 그 앞 시세와 잇지 않는다(단계 판정과 같은 기준). brk 는 그날이 며칠 전인지다.
이력이 모자라거나 분모가 0이면 None 으로 두고 0으로 채우지 않는다. '며칠 전' 값은 0이 오늘이고, 60거래일 안에 없으면 None 이다."""
import numpy as np
MA = (5, 10, 20, 60, 120, 200); PAIR = ((5, 20), (20, 60), (60, 120)); BACK = 60
COLS = ["r3", "r10", "ytd"] + [f"g{n}" for n in MA] + ["arr", "s20", "s60"] + [f"gc{a}" for a, _ in PAIR] + [f"dc{a}" for a, _ in PAIR] + ["up20", "up60", "dn20", "h20", "h60", "hd", "pos", "rng10", "rng20", "atr", "dd", "rt",
        "vup", "v5", "rsi", "stk", "macd", "mg", "md", "bb", "bw", "gap", "body", "clv", "wick", "day", "us", "ds", "brk"]
def sma(x, n):
    o = np.full(len(x), np.nan)
    if len(x) >= n: s = np.cumsum(np.insert(x, 0, 0.)); o[n - 1:] = (s[n:] - s[:-n]) / n
    return o
def ema(x, n):
    """처음 n개의 단순평균에서 시작하는 지수평균"""
    o = np.full(len(x), np.nan)
    if len(x) < n: return o
    e = o[n - 1] = float(np.mean(x[:n])); k = 2 / (n + 1)
    for i in range(n, len(x)): e = o[i] = e + k * (x[i] - e)
    return o
def rsi(c, n=14):
    """Wilder 방식"""
    if len(c) <= n: return None
    d = np.diff(c); u, w = np.maximum(d, 0), np.maximum(-d, 0); a, b = float(np.mean(u[:n])), float(np.mean(w[:n]))
    for x, y in zip(u[n:], w[n:]): a += (x - a) / n; b += (y - b) / n
    return 50. if a + b == 0 else 100 * a / (a + b)
def since(a, b, up=True):
    """a 가 b 를 위로(아래로) 넘어선 마지막 날이 며칠 전인가"""
    s = (a > b) if up else (a < b); ok = np.isfinite(a) & np.isfinite(b); x = np.where(s[1:] & ~s[:-1] & ok[1:] & ok[:-1])[0]
    if not len(x): return None
    n = len(a) - 2 - int(x[-1]); return n if n <= BACK else None
def streak(d):
    n = 0
    for x in d[::-1]:
        if not x > 0: break
        n += 1
    return n
def one(o, h, l, c, v, days):
    """o~v: 거래된 날만 모은 배열(마지막이 오늘), days: 그 날짜들"""
    n = len(c); z = dict.fromkeys(COLS); m = {k: sma(c, k) for k in MA}; pc = lambda a, b: (a / b - 1) * 100 if b and np.isfinite(b) else None
    for k in (3, 10):
        if n > k: z[f"r{k}"] = pc(c[-1], c[-1 - k])
    y = [i for i, d in enumerate(days) if d[:4] < days[-1][:4]]
    if y: z["ytd"] = pc(c[-1], c[y[-1]])
    for k in MA: z[f"g{k}"] = pc(c[-1], m[k][-1])
    a = [m[k][-1] for k in (5, 20, 60, 120)]
    if np.isfinite(a).all(): z["arr"] = 1 if a[0] > a[1] > a[2] > a[3] else -1 if a[0] < a[1] < a[2] < a[3] else 0
    for k in (20, 60):
        if n >= k + 5: z[f"s{k}"] = pc(m[k][-1], m[k][-6])
        z[f"up{k}"] = since(c, m[k])
    z["dn20"] = since(c, m[20], False)
    for p, q in PAIR: z[f"gc{p}"], z[f"dc{p}"] = since(m[p], m[q]), since(m[p], m[q], False)
    for k in (20, 60):
        if n > k: z[f"h{k}"] = pc(c[-1], h[-1 - k:-1].max())            # 오늘을 뺀 직전 k일 최고가와 비교. 0 이상이면 돌파
    if n >= 120:
        w, lw = h[-252:], l[-252:]; i = len(w) - 1 - int(np.argmax(w[::-1])); z["hd"] = len(w) - 1 - i; z["pos"] = (c[-1] - lw.min()) / (w.max() - lw.min()) * 100 if w.max() > lw.min() else None
    for k in (10, 20):
        if n >= k: z[f"rng{k}"] = pc(h[-k:].max(), l[-k:].min())
    if n >= 21:
        tr = np.maximum(h[-20:], c[-21:-1]) - np.minimum(l[-20:], c[-21:-1]); z["atr"] = float(np.mean(tr)) / c[-1] * 100
        mid, sd = m[20][-1], float(np.std(c[-20:]))
        if sd > 0: z["bb"] = (c[-1] - (mid - 2 * sd)) / (4 * sd) * 100; z["bw"] = 4 * sd / mid * 100
    if n >= 60:                                                          # 최근 60일 종가 고점 → 그 뒤 저점까지의 낙폭과, 거기서 되찾은 비율
        w = c[-60:]; i = len(w) - 1 - int(np.argmax(w[::-1])); lo = w[i:].min(); z["dd"] = pc(lo, w[i])
        if w[i] > lo: z["rt"] = (c[-1] - lo) / (w[i] - lo) * 100
    val = c * v
    if n >= 20: z["v5"] = float(np.mean(val[-5:]) / np.mean(val[-20:]))
    z["vup"] = streak(np.diff(val[-BACK:])); z["rsi"] = rsi(c); z["us"], z["ds"] = streak(np.diff(c[-BACK:])), streak(-np.diff(c[-BACK:]))
    if n >= 16:
        k = [(c[-1 - i] - l[n - 14 - i:n - i].min()) / x * 100 if (x := h[n - 14 - i:n - i].max() - l[n - 14 - i:n - i].min()) > 0 else np.nan for i in range(3)]; z["stk"] = float(np.mean(k)) if np.isfinite(k).all() else None
    if n >= 35:
        q = ema(c, 12) - ema(c, 26); g = np.concatenate([np.full(25, np.nan), ema(q[25:], 9)]); z["macd"] = 1 if q[-1] > g[-1] else 0; z["mg"], z["md"] = since(q, g), since(q, g, False)
    if n > 1: z["gap"] = pc(o[-1], c[-2]); z["day"] = (h[-1] - l[-1]) / c[-2] * 100
    z["body"] = pc(c[-1], o[-1]); r = h[-1] - l[-1]
    if r > 0: z["clv"] = (c[-1] - l[-1]) / r * 100; z["wick"] = (h[-1] - max(o[-1], c[-1])) / r * 100
    return z
def table(days, A, ids, jump=31):
    """{종목: [COLS 순서의 값]}. 오늘 거래가 없는 종목은 넣지 않는다"""
    out = {}; T = len(days) - 1
    for j, i in enumerate(ids):
        x = A[:, :, j]; ok = np.isfinite(x[:4]).all(0) & (x[4] > 0)
        if not ok[T]: continue
        x = x[:, ok]; d = [days[t] for t in np.where(ok)[0]]; b = np.where(np.abs(x[3, 1:] / x[3, :-1] - 1) * 100 > jump)[0]; k = int(b[-1]) + 1 if len(b) else 0; x = x[:, k:]
        z = one(x[0], x[:4].max(0), x[:4].min(0), x[3], x[4], d[k:]); z["brk"] = len(d) - 1 - k if k else None      # 고가·저가가 종가를 못 담는 원자료가 드물게 있어 네 값의 최대·최소를 쓴다
        out[i] = [None if (v := z[k]) is None or not np.isfinite(v) else int(v) if isinstance(v, (int, np.integer)) else round(float(v), 2) for k in COLS]
    return out
