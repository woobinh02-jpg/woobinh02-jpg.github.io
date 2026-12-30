"""전망·재평가·판정 계산. 상태를 저장하지 않는 순수 계산만 둔다.
전망에는 '전망 시점 전에 이미 만기가 지난 과거 사례'만 쓰고, 수익률은 대상과 비교지수를 각각 누적한 뒤 뺀다."""
import hashlib
import warnings
import numpy as np
warnings.filterwarnings("ignore", "All-NaN|Mean of empty|Degrees of freedom")
from .world import BM, lag, ret
from .rules import CFG, rv
r2 = lambda x, n=2: None if x is None or not np.isfinite(x) else round(float(x), n) + 0.0
class Calc:
    """규칙 하나의 과거 결과 행렬. y[t,j] = t일 신호 뒤 h거래일 결과(%p 또는 %)"""
    def __init__(s, W, R):
        s.W, s.R = W, R; z = W.m[R.mk]; s.z = z; s.T = z["T"]; s.P = W.panel(R.objs, R.mk).astype(float); s.B = W.px(R.bench, R.mk) if R.bench else None; s.fire = np.asarray(R.fire, bool); s.y = s.out(R.h); s.fc = {}
    def out(s, h, a=0):
        """a거래일 뒤부터 h거래일 뒤까지의 누적 결과. 만기가 아직 오지 않은 날은 빈칸"""
        P, T = s.P, s.T; o = np.full(P.shape, np.nan)
        if T <= h: return o
        if s.R.metric == "line": o[:T - h] = (P[h:] / s.R.line[:T - h] - 1) * 100; return o
        o[:T - h] = P[h:] / P[a:T - h + a] - 1
        if s.B is not None: o[:T - h] -= (s.B[h:] / s.B[a:T - h + a] - 1)[:, None]
        return o * 100
    def yes(s, y): return {">": np.greater, "<": np.less, ">=": np.greater_equal}[s.R.op](y, s.R.thr)
    def pool(s, t, j, h=None):
        """t일에 알 수 있던 과거 사례와 평소 결과. 신호일+기한이 t 이하인 것만"""
        h = h or s.R.h; n = max(0, t - h + 1); own = s.R.pool == "own"; J = slice(j, j + 1) if own else slice(None); F = s.fire[:n, J] & np.isfinite(s.y[:n, J]); a, b = np.where(F); return a, (b + j if own else b), n, J
    def indep(s, days, h=None):
        k, last = 0, -9999
        for d in sorted(set(int(x) for x in days)):
            if d - last >= (h or s.R.h): k += 1; last = d
        return k
    def first(s, t, j):
        """t일 신호에 대한 최초 전망"""
        key = (t, j if s.R.pool == "own" else -1)
        if key not in s.fc: s.fc[key] = s._first(t, j)
        return s.fc[key]
    def _first(s, t, j):
        a, b, n, J = s.pool(t, j); y = s.y[a, b]; base = s.base(n, J, t); return s.judge(y, a, base)
    def base(s, n, J, t):
        if s.R.metric == "line":                                 # 평소 비교: 이미 돌파한 상태의 종목이 다음 날 기준선을 지킨 비율
            q = s.y[:n, J][(s.P[:n, J] > s.R.line[:n, J]) & ~s.fire[:n, J]]
        else: q = s.y[60:n, J].ravel()
        q = q[np.isfinite(q)]
        if len(q) < 30: return None
        v = rv(s.W, BM[s.R.mk], s.R.mk, 20); near = None
        if s.R.metric != "line" and np.isfinite(v[t]):
            w = np.where(np.abs(v[:n] / v[t] - 1) < .25)[0]; w = w[w >= 60]; x = s.y[w][:, J].ravel(); x = x[np.isfinite(x)]; near = dict(n=len(x), med=r2(np.median(x)), win=r2(np.mean(s.yes(x)) * 100, 1)) if len(w) >= 20 else None
        return dict(n=len(q), med=float(np.median(q)), win=float(np.mean(s.yes(q)) * 100), near=near)
    def judge(s, y, days, base):
        ind = s.indep(days); o = dict(n=len(y), ind=ind, days=len(set(map(int, days))), view=None, val=None, base=base and {**base, "med": r2(base["med"]), "win": r2(base["win"], 1)})
        if not len(y): return o | dict(why="과거에 같은 신호가 없어 전망을 유보합니다. 결과만 기록합니다.")
        q1, m, q3 = np.percentile(y, [25, 50, 75]); w = float(np.mean(s.yes(y)) * 100); o |= dict(q1=r2(q1), med=r2(m), q3=r2(q3), win=r2(w, 1))
        if ind < CFG["min_ind"]: return o | dict(why=f"겹치지 않는 과거 사례가 {ind}번뿐이라(최소 {CFG['min_ind']}번) 유사 사례 관찰만 하고 전망을 유보합니다.")
        o["val"] = r2(m)
        if base is None: return o | dict(why="견줄 평소 결과가 부족해 방향 전망을 유보합니다.")
        up = w >= CFG["min_side"] * 100; dn = 100 - w >= CFG["min_side"] * 100; gap = w - base["win"]
        if up and gap >= 5: return o | dict(view="yes", why=f"과거 {len(y)}번 중 {w:.0f}%에서 질문대로 됐고, 평소 비율 {base['win']:.0f}%보다 {gap:.0f}%p 높습니다.")
        if dn and gap <= -5: return o | dict(view="no", why=f"과거 {len(y)}번 중 {100 - w:.0f}%에서 질문과 반대로 됐고, 평소보다 {-gap:.0f}%p 더 자주 반대였습니다.")
        if abs(gap) >= 5: return o | dict(why=f"과거 {len(y)}번 중 {w:.0f}%로 평소 비율 {base['win']:.0f}%와는 다르지만, 한쪽으로 {CFG['min_side'] * 100:.0f}% 넘게 기울지 않아 방향 전망을 유보합니다.")
        return o | dict(why=f"과거 {len(y)}번 중 {w:.0f}%로 평소 비율 {base['win']:.0f}%와 뚜렷한 차이가 없어 방향 전망을 유보합니다(뚜렷한 우위 없음).")
    def later(s, t0, t, j, ro, rb):
        """t0에 등록한 가설을 t일에 다시 본다. 지금까지의 실제 경로(ro, rb: %)에 과거 사례의 남은 구간을 이어 붙인다. 만기는 그대로다"""
        k = t - t0; h = s.R.h; a, b, n, J = s.pool(t, j); B = s.B
        fin = lambda x, c: ((1 + ro / 100) * (s.P[x + h, c] / s.P[x + k, c]) - ((1 + rb / 100) * (B[x + h] / B[x + k]) if B is not None else 1)) * 100
        y = fin(a, b); ok = np.isfinite(y); y, a = y[ok], a[ok]; x = np.arange(60, max(60, n)); bs = np.array([]) 
        if len(x) >= 30: c = np.array([j]) if s.R.pool == "own" else np.arange(s.P.shape[1]); g = ((1 + ro / 100) * (s.P[x + h][:, c] / s.P[x + k][:, c]) - (((1 + rb / 100) * (B[x + h] / B[x + k]))[:, None] if B is not None else 1)) * 100; bs = g[np.isfinite(g)]
        base = dict(n=len(bs), med=float(np.median(bs)), win=float(np.mean(s.yes(bs)) * 100), near=None) if len(bs) >= 30 else None; o = s.judge(y, a, base)
        if o["val"] is not None and base:                         # 남은 구간의 전망: 이미 벌어진 결과가 대부분이면 방향이 저절로 기운다
            w = o["win"]; o["view"] = "yes" if w >= 55 else "no" if w <= 45 else None; o["why"] = f"지금까지의 결과에 과거 {len(y)}번의 남은 {h - k}거래일을 이어 보면 {w:.0f}%에서 질문대로 끝납니다. 같은 상황에서 평소라면 {base['win']:.0f}%입니다."
        return o
    def like(s, t, j, top=5):
        """비슷한 과거 사례. 당시까지의 값으로만 거리를 재고, 이후 수익률은 고르는 데 쓰지 않는다"""
        a, b, n, J = s.pool(t, j)
        if not len(a): return [], []
        X = []; use = []
        for nm, f in s.R.feat:
            v = f[a, b]; ref = f[:t + 1][np.isfinite(f[:t + 1])]; sd = np.std(ref) if len(ref) > 10 else 0; now = f[t, j]
            if sd > 0 and np.isfinite(now): X.append(np.where(np.isfinite(v), np.abs(v - now) / sd, 3)); use.append(nm)
        d = np.mean(X, 0) if X else np.zeros(len(a)); o = []
        for i in np.argsort(d, kind="stable"):                    # 같은 대상의 겹치는 날짜는 가장 가까운 하나만
            if all(b[i] != q[1] or abs(a[i] - q[0]) >= s.R.h for q in o): o.append((int(a[i]), int(b[i]), float(d[i])))
            if len(o) >= top: break
        return o, use
    def track(s, t, j, a=20, b=60):
        """신호일을 100으로 놓은 경로. 비교지수가 있으면 비교지수 대비 상대강도"""
        S = s.P[:, j] / (s.B if s.B is not None else 1); k = np.arange(t - a, t + b + 1); ok = (k >= 0) & (k < s.T); o = np.full(len(k), np.nan); o[ok] = S[k[ok]]; return o / S[t] * 100
    def paths(s, t, j, a=20, b=60):
        A, B, n, J = s.pool(t, j)
        if len(A) > 400: i = np.linspace(0, len(A) - 1, 400).astype(int); A, B = A[i], B[i]
        if len(A) < 3: return None
        M = np.array([np.where(np.arange(-a, b + 1) + x <= t, s.track(x, c, a, b), np.nan) for x, c in zip(A, B)]); n = np.sum(np.isfinite(M), 0); ok = n >= max(3, .5 * len(A)); q = np.full((3, a + b + 1), np.nan); q[:, ok] = np.nanpercentile(M[:, ok], [25, 50, 75], axis=0)
        return dict(n=len(A), q=[[r2(v) for v in x] for x in q])
    def table(s, t, j):
        """기간별 과거 분포: 관측 수, 질문대로 된 비율, 중앙값, 평소와의 차이, 최대 상승·하락, 회복 기간"""
        o = []; a, b = np.where(s.fire[:t + 1]); 
        if s.R.pool == "own": a = a[b == j]; b = np.full(len(a), j)
        for h in (1, 5, 20, 60):
            i = a + h <= t; x, c = a[i], b[i]
            if s.R.metric == "line": x, c = x[:3000], c[:3000]
            if not len(x): o.append(dict(h=h, n=0)); continue
            r = (s.P[x + h, c] / s.P[x, c] - 1) * 100; m = (s.B[x + h] / s.B[x] - 1) * 100 if s.B is not None else (lambda q: (q[x + h] / q[x] - 1) * 100)(s.W.px(BM[s.R.mk], s.R.mk)); e = r - m; ok = np.isfinite(e); r, e = r[ok], e[ok]
            if not len(e): o.append(dict(h=h, n=0)); continue
            y = s.out(h) if s.R.metric != "line" else None; bs = None
            if y is not None: q = y[60:max(60, t - h + 1), j if s.R.pool == "own" else slice(None)].ravel(); q = q[np.isfinite(q)]; bs = r2(np.median(q)) if len(q) > 20 else None
            up = [np.nanmax(s.P[u + 1:u + h + 1, v]) / s.P[u, v] * 100 - 100 for u, v in zip(x[:600], c[:600])]; dn = [np.nanmin(s.P[u + 1:u + h + 1, v]) / s.P[u, v] * 100 - 100 for u, v in zip(x[:600], c[:600])]
            rec = [next((k for k in range(1, 61) if u + k < s.T and u + k <= t and s.P[u + k, v] >= s.P[u, v]), None) for u, v in zip(x[:600], c[:600]) if s.P[u + 1, v] < s.P[u, v]]; rec = [k for k in rec if k]
            o.append(dict(h=h, n=int(len(e)), ind=s.indep(x, h), up=r2(np.mean(r > 0) * 100, 0), win=r2(np.mean(e > 0) * 100, 0), ret=r2(np.median(r)), ex=r2(np.median(e)), base=bs, hi=r2(np.nanmedian(up)), lo=r2(np.nanmedian(dn)), rec=r2(np.median(rec), 0) if len(rec) >= 5 else None))
        return o
    def evid(s, t, j):
        o = []
        for e in s.R.evid:
            v = e["a"][t, j]
            if not np.isfinite(v): o.append(dict(k=e["k"], t=e["t"], u=e["u"], v=None, s=None, src=e["src"])); continue
            x = v * e["sg"]; o.append(dict(k=e["k"], t=e["t"], u=e["u"], v=r2(v + 50 if e["k"] == "part" else v), s=1 if x > e["th"] else -1 if x < -e["th"] else 0, src=e["src"]))
        return o
    def second(s, t0, t, j):
        """보조 질문: 신호일 구성 종목 가운데 지수를 이긴 종목이 절반을 넘는가(80% 이상 확인될 때만)"""
        if s.R.second != "breadth": return None
        k = s.z["sx"][s.R.objs[j].split(":", 2)[2]]; c = np.where((s.z["sec"] == k) & np.isfinite(s.z["C"][t0]) & (s.z["val"][t0] > 0))[0]; a, b = s.z["C"][t0, c], s.z["C"][t, c]; ok = np.isfinite(b); m = s.W.px(BM[s.R.mk], s.R.mk); r = b[ok] / a[ok] - m[t] / m[t0]
        if not len(c) or ok.mean() < CFG["cover"]: return dict(st="na", n=int(ok.sum()), all=len(c))
        w = int((r > 0).sum()); return dict(st="yes" if w * 2 > ok.sum() else "no", w=w, n=int(ok.sum()), all=len(c))
def state(first, cur, path_y, h_iqr, ev0, ev1, R):
    """근거 상태. 새 전망(또는 실제 경로)이 최초보다 유의하게 움직였는지와, 참고 근거가 늘었는지 줄었는지를 견준다"""
    sg = 1 if R.op in (">", ">=") else -1; d = max(.3, .25 * (h_iqr or 2)); a, b = first.get("val"), cur.get("val")
    mv = ((b - a) if a is not None and b is not None else path_y or 0) * sg; p = 1 if mv >= d else -1 if mv <= -d else 0; o = {e["k"]: e["s"] for e in ev0}; q = sum((e["s"] or 0) - (o.get(e["k"]) or 0) for e in ev1 if e["s"] is not None and o.get(e["k"]) is not None); q = 1 if q >= 1 else -1 if q <= -1 else 0
    return ("mixed" if p * q < 0 else "up" if p + q > 0 else "down" if p + q < 0 else "watch"), mv, q
def hid(*a): return hashlib.sha1("|".join(map(str, a)).encode()).hexdigest()[:12]
