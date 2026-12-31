"""섹터 주도력 점수와 상태, 섹터 선도주 판정. 산식은 docs/METHOD.md '섹터'. 모두 그날까지의 값만 쓴다"""
import numpy as np
from .calc import NAN, lag, roll, pct_rows, rank_desc
VERSION = "sec-2.0"      # 1: 20일 시장 대비 성과 순위만 사용. 2.0: 강도·확산·돈·지속을 함께 보고, 선도주에 자격 조건을 둔다
# (이름, 배점, [(변수, 비중, 설명, 단위)]). 점수는 그날 섹터들 사이의 백분위. 배점은 정한 값이며 과거 성과에 맞춘 것이 아니다
MODEL = [("power", "강도", 45, [("x20", 20, "동일가중 20일 시장 대비", "%p"), ("w20", 10, "시가총액가중 20일 시장 대비", "%p"), ("x60", 10, "동일가중 60일 시장 대비", "%p"), ("x5", 5, "동일가중 5일 시장 대비", "%p")]),
         ("breadth", "확산", 25, [("beat", 15, "20일 수익률이 전체 종목의 가운데 값을 넘은 구성 종목", "%"), ("a20", 10, "20일선 위 구성 종목", "%")]),
         ("money", "돈", 20, [("s20", 10, "거래대금 비중 5일 평균 ÷ 20일 평균", "배"), ("s60", 10, "거래대금 비중 5일 평균 ÷ 60일 평균", "배")]),
         ("hold", "지속", 10, [("days", 10, "최근 20거래일 가운데 20일 성과가 상위 30%였던 날", "일")])]
TOP, MID, MIN_DAYS, SWITCH, LIQ = .3, .6, 3, 3, 70
def weighted(r1, mc, E, sec, S):
    """전날 시가총액으로 가중한 섹터 지수. 시가총액을 아는 종목이 3개 미만인 날은 비운다"""
    T = len(r1); o = np.full((T, S), NAN); w = lag(mc, 1); ok = np.isfinite(r1) & np.isfinite(w) & np.vstack([E[:1], E[:-1]])
    for k in range(S):
        j = sec == k; q = np.where(ok[:, j], w[:, j], 0); n = ok[:, j].sum(1); s = q.sum(1); o[:, k] = np.where(n >= 3, (q * np.nan_to_num(r1[:, j])).sum(1) / np.where(s > 0, s, 1), NAN)
    return o
def power(M):
    """섹터별 변수·항목 점수·총점·순위"""
    f, S = M.f, len(M.secs); T = len(M.days); E = f["E"]; seen = lambda a: np.where(E, a, NAN); V = dict(x5=M.sx[5], x20=M.sx[20], x60=M.sx[60])
    c = weighted(f["r1"], f["mcap"], E, M.sec, S); g = roll(np.log1p(c / 100), 20, np.sum, 20); V["w20"] = (np.exp(g) - 1) * 100 - (M.B / lag(M.B, 20) - 1)[:, None] * 100
    r20 = seen(f["r20"]); med = np.nanmedian(r20, 1)[:, None]; up = np.where(np.isnan(r20), NAN, r20 > med); a20 = np.where(np.isnan(f["ma20"]) | np.isnan(M.C) | ~E, NAN, M.C > f["ma20"]); mean = lambda x, j: np.nanmean(x[:, j], 1) * 100
    V["beat"], V["a20"] = (np.column_stack([mean(x, M.sec == k) for k in range(S)]) for x in (up, a20))
    s5, s20, s60 = (roll(M.share, n, np.nanmean, n) for n in (5, 20, 60)); V["s20"], V["s60"] = (np.where(s > 0, s5 / np.where(s > 0, s, 1), NAN) for s in (s20, s60))
    n = np.sum(~np.isnan(M.srk), 1)[:, None]; hi = np.where(np.isnan(M.srk), NAN, M.srk <= np.maximum(1, n * TOP)); V["days"] = roll(hi, 20, np.nansum, 15)
    thin = M.sn < 3; P, comp, num, den = {}, {}, 0, 0
    for k in V: V[k] = np.where(thin, NAN, V[k]); P[k] = pct_rows(V[k], 5)
    for key, _, pts, vs in MODEL:
        a = sum(np.nan_to_num(P[k]) * w for k, w, *_ in vs); b = sum(np.where(np.isnan(P[k]), 0, w) for k, w, *_ in vs); comp[key] = np.where(b > 0, a / np.where(b > 0, b, 1) * pts / 100, NAN); num = num + a; den = den + b
    score = np.where((den >= 80) & ~np.isnan(V["x20"]), num / np.where(den > 0, den, 1), NAN); rank = np.array([rank_desc(np.round(x, 6)) for x in score])
    N = np.maximum(1, np.sum(~np.isnan(rank), 1))[:, None]; return dict(v=V, p=P, comp=comp, score=score, rank=rank, n=N[:, 0], inn=(rank <= np.maximum(1, N * TOP)) & (V["x20"] > 0), s5=s5, s20=s20)
def state(Q, t, k):
    """(상태, 근거). 시장을 이기지 못한 섹터는 순위가 높아도 주도 섹터로 부르지 않는다"""
    v = {a: b[t, k] for a, b in Q["v"].items()}; N = int(Q["n"][t]); rk = Q["rank"][t, k]
    if np.isnan(rk) or t < 80 or np.isnan(Q["rank"][t - 20:t, k]).any(): return "판정 불가", "20일 순위 기록 부족"
    rec, old = int(Q["inn"][t - 20:t, k].sum()), int(Q["inn"][t - 60:t - 20, k].sum()); s5, s20 = Q["s5"][t, k], Q["s20"][t, k]; w = v["w20"]
    why = f"주도력 {Q['score'][t, k]:.0f}점 {int(rk)}위/{N}, 20일 시장 대비 {v['x20']:+.1f}%p" + ("" if np.isnan(w) else f"(시총가중 {w:+.1f}%p)") + f", 전체 가운데 값을 이긴 종목 {v['beat']:.0f}%, 거래대금 비중 5일 {s5:.1f}% (20일 평균 {s20:.1f}%)"
    if not np.isnan(w) and v["x20"] * w < 0 and abs(v["x20"] - w) >= 5: why += ". 대형주만 강함" if w > 0 else ". 대형주는 약함"
    grow, five = s5 > s20 * 1.1, v["x5"]
    if Q["inn"][t, k]:
        if rec < MIN_DAYS: return ("재부상" if old >= MIN_DAYS else "신규 등장"), why
        if five > 0 and grow: return "주도력 확대", why
        if five < 0 and s5 < s20: return "주도력 둔화", why
        return "주도 유지", why
    if five > 0 and grow and Q["p"]["x5"][t, k] >= 70 and Q["p"]["beat"][t, k] >= 50: return "부상 조짐", why
    if rec >= MIN_DAYS: return ("주도력 둔화" if rk <= max(1, N * MID) and v["x20"] > 0 else "주도권 이탈"), why
    return "비주도", why
def eligible(M):
    """선도주 자격: 정식 순위 종목이 3개 이상인 섹터에서, 20일 동안 시장과 섹터 동료를 모두 이겼고, 섹터 안 20일 평균 거래대금이 상위 30%이며, 추세가 무너지지 않은 종목"""
    f = M.f; n = np.zeros(M.C.shape)
    for k in range(len(M.secs)): j = M.sec == k; n[:, j] = (M.ok[:, j]).sum(1)[:, None]
    return M.ok & (n >= 3) & (f["mx20"] > 0) & (f["sx20"] > 0) & (f["vrank"] >= LIQ) & (M.stage != 7)
def leaders(M, el):
    """(날짜×섹터 선도주 번호, 교체 기록). 자격을 갖춘 종목 중 점수 1위. 같은 종목이 3거래일 연속 앞서거나, 지금 선도주가 3거래일 연속 자격을 잃어야 바뀐다. 자격을 갖춘 종목이 없으면 -1"""
    T, S = len(M.days), len(M.secs); L = np.full((T, S), -1); log = [[] for _ in range(S)]
    g = lambda x: f"{x:.1f}"
    for k in range(S):
        j = np.where(M.sec == k)[0]; cur = prev = cand = -1; run = lost = 0
        for t in range(M.t0, T):
            w = np.where(el[t, j], M.total[t, j], -1); top = int(j[int(np.argmax(w))]) if len(j) and w.max() > 0 else -1
            if cur < 0: new = top
            else:
                run = 0 if top in (cur, -1) else run + 1 if top == cand else 1; cand = top; lost = 0 if el[t, cur] else lost + 1; new = top if max(run, lost) >= SWITCH else cur
            if new != cur:
                if new >= 0 and prev >= 0 and new != prev:
                    r = lambda i: M.f["r20"][t, i]; log[k].append(dict(d=M.days[t], a=M.rows[prev]["id"], b=M.rows[new]["id"], why=("이전 선도주가 자격을 잃음, " if not el[t, prev] else "") + f"점수 {g(M.total[t, new])} 대 {g(M.total[t, prev])}, 20일 수익률 {g(r(new))}% 대 {g(r(prev))}%"))
                if new >= 0: prev = new
                cur = new; run = lost = 0; cand = -1
            L[t, k] = cur
    return L, log
