"""시세 저장소 → 점수·단계·섹터·건전성·사후 성과 계산. 파일 입출력은 run.py 가 맡는다."""
import datetime as D
import numpy as np
from . import stage as ST
from .calc import NAN, lag, roll, pct, rank_desc
from .score import features, score, grade, MODEL, MIN_VAL
TOP = 30; HZ = (1, 5, 10, 20, 60)
CAP = {"KR": (10e12, 1e12), "US": (200e9, 10e9)}
f1 = lambda x, d=2: None if x is None or not np.isfinite(x) else round(float(x), d)
def load(rows, bench, px, bpx, shares):
    """rows: 종목군, px: {id: {날짜: [시,고,저,종,거래량]}}, bpx: 벤치마크 {날짜: [..]}"""
    cnt = {}
    for r in rows:
        for d in px.get(r["id"], {}): cnt[d] = cnt.get(d, 0) + 1
    days = [d for d in sorted(bpx) if cnt.get(d, 0) >= len(rows) * .5]; at = {d: i for i, d in enumerate(days)}
    A = np.full((5, len(days), len(rows)), NAN)
    for j, r in enumerate(rows):
        for d, b in px.get(r["id"], {}).items():
            if d in at: A[:, at[d], j] = b
    A[0:4][:, ~(A[4] > 0)] = NAN                       # 거래가 없던 날은 값이 없는 것으로 본다
    return days, A, np.array([bpx[d][3] for d in days], float), np.array([shares.get(r["id"], NAN) for r in rows], float)
class Market:
    def __init__(s, mk, rows, days, A, B, shares, hist=230, minval=None):
        s.mk, s.rows, s.days, s.B = mk, rows, days, B; s.minval = MIN_VAL[mk] if minval is None else minval; s.O, s.H, s.L, s.C, s.V = A; s.shares = shares; T, N = s.C.shape
        s.secs = sorted({r["sector"] for r in rows}); s.sec = np.array([s.secs.index(r["sector"]) for r in rows]); s.t0 = max(0, T - hist)
        with np.errstate(all="ignore"):
            s.f = features(s.C, s.H, s.L, s.V, B, s.sec, shares, s.minval); s.comp, s.total, s.cover, s.P, s.ok = score(s.f, s.t0)
            s.sp = np.array([pct(x) for x in s.comp["strength"]]); s.vp = np.array([pct(x) for x in s.comp["value"]])
        s.rank = np.full((T, N), NAN)
        for t in range(s.t0, T):                         # 동점이면 20일 평균 거래대금이 큰 쪽이 앞
            j = np.where(s.ok[t])[0]; o = j[np.lexsort((-np.nan_to_num(s.f["val20"][t, j]), -np.round(s.total[t, j], 6)))]; s.rank[t, o] = np.arange(1, len(o) + 1)
        b = B.tolist(); s.st = [ST.run(*(x[:, j].tolist() for x in (s.O, s.H, s.L, s.C, s.V)), b, ST.PARAM[mk]) for j in range(N)]
        s.stage = np.array([[z["stage"] for z in x] for x in s.st]).T; s._sector_days()
    # ---------- 섹터 ----------
    def _sector_days(s):
        T = len(s.days); S = len(s.secs); r = s.f["r1"]; s.sidx = np.full((T, S), 100.); s.sn = np.zeros((T, S)); val = np.nan_to_num(s.f["val"]); tot = val.sum(1)
        s.share = np.zeros((T, S)); s.lead = np.full((T, S), -1); s.lead_log = [[] for _ in range(S)]
        for k in range(S):
            j = np.where(s.sec == k)[0]; x = np.where(np.vstack([s.f["E"][:1], s.f["E"][:-1]])[:, j], r[:, j], NAN); n = np.sum(~np.isnan(x), 1); s.sn[:, k] = n; m = np.where(n > 0, np.nansum(x, 1) / np.maximum(n, 1), 0); s.sidx[:, k] = 100 * np.cumprod(1 + m / 100)
            s.share[:, k] = np.where(tot > 0, val[:, j].sum(1) / np.where(tot > 0, tot, 1) * 100, NAN)
            cur, run, cand = -1, 0, -1                    # 선도주: 섹터 안 점수 1위. 다른 종목이 3거래일 연속 앞서야 바뀐 것으로 본다
            for t in range(s.t0, T):
                w = np.where(s.ok[t, j], s.total[t, j], -1); top = j[int(np.argmax(w))] if w.max() > 0 else -1
                if top < 0: s.lead[t, k] = cur; continue
                if cur < 0: cur = top
                elif top != cur:
                    run = run + 1 if top == cand else 1; cand = top
                    if run >= 3:
                        s.lead_log[k].append(dict(d=s.days[t], a=s.rows[cur]["id"], b=s.rows[top]["id"], why=f"점수 {f1(s.total[t, top], 1)} 대 {f1(s.total[t, cur], 1)}, 20일 수익률 {f1(s.f['r20'][t, top], 1)}% 대 {f1(s.f['r20'][t, cur], 1)}%")); cur = top; run = 0; cand = -1
                else: run = 0; cand = -1
                s.lead[t, k] = cur
        b = lambda n: s.B / lag(s.B, n) - 1; s.sx = {n: (s.sidx / lag(s.sidx, n) - 1 - b(n)[:, None]) * 100 for n in (1, 5, 20, 60)}; 
        for n in s.sx: s.sx[n][s.sn < 3] = NAN          # 거래되는 종목이 3개 미만인 섹터는 비교하지 않는다
        s.srk = np.array([rank_desc(x) for x in s.sx[20]])
    def sector_state(s, t, k):
        S = max(1, int(np.sum(~np.isnan(s.srk[t])))); hi, mid = S * .3, S * .6; rk = s.srk[:, k]; now = rk[t]; rec = rk[max(0, t - 20):t]; old = rk[max(0, t - 60):max(0, t - 20)]; sh = s.share[:, k]; s5, s20 = np.nanmean(sh[max(0, t - 4):t + 1]), np.nanmean(sh[max(0, t - 19):t + 1]); x5 = s.sx[5][t, k]
        if np.isnan(now) or len(rec) < 20 or np.isnan(rec).any(): return "판정 불가", "20일 순위 기록 부족"
        was = (rec <= hi).any(); why = f"20일 성과 {int(now)}위/{S}, 5일 초과 {x5:+.1f}%p, 거래대금 비중 5일 {s5:.1f}% (20일 평균 {s20:.1f}%)"
        if now <= hi:
            if not was: return ("재부상" if len(old) and (old <= hi).any() else "신규 등장"), why
            if x5 > 0 and s5 > s20 * 1.1: return "주도력 확대", why
            if x5 < 0 and s5 < s20: return "주도력 둔화", why
            return "주도 유지", why
        if was: return ("주도력 둔화" if now <= mid else "주도권 이탈"), why
        return "비주도", why
    def sectors(s, t):
        o = []; top = s.rank[t] <= TOP
        for k, name in enumerate(s.secs):
            if np.isnan(s.srk[t, k]): continue
            j = np.where((s.sec == k) & s.f["E"][t])[0]; v = s.f["val"][t, j]; r5 = s.f["r5"][t, j]; hi = s.f["hi252"][t, j]; r1 = s.f["r1"][t, j]; st, why = s.sector_state(t, k); g = lambda a: f1(a, 2); vs = np.sort(v[~np.isnan(v)])[::-1]; sh = s.share[:, k]; Tn = s.total[t, j]
            bo = [(s.st[i][t]["cy"]["at"], i) for i in j if s.st[i][t]["cy"] and s.st[i][t]["cy"].get("days") is not None]
            o.append(dict(name=name, n=len(j), ix=k, all=int((s.sec == k).sum()), valid=int((~np.isnan(r1)).sum()), idx=g(s.sidx[t, k]), r={n: g((s.sidx[t, k] / s.sidx[t - n, k] - 1) * 100) if t >= n else None for n in (1, 5, 20, 60)}, x={n: g(s.sx[n][t, k]) for n in (1, 5, 20, 60)}, rk=f1(s.srk[t, k], 0), rk5=f1(s.srk[t - 5, k], 0) if t >= 5 else None, rk20=f1(s.srk[t - 20, k], 0) if t >= 20 else None,
                share=g(sh[t]), dsh={n: g(sh[t] - sh[t - n]) if t >= n else None for n in (1, 5, 20)}, up=f1(np.mean(r1[~np.isnan(r1)] > 0) * 100, 0) if (~np.isnan(r1)).any() else None, hi=f1(np.nanmean(s.f["newhi"][t, j]) * 100, 0) if (~np.isnan(hi)).any() else None, near=f1(np.mean(hi[~np.isnan(hi)] >= -3) * 100, 0) if (~np.isnan(hi)).any() else None,
                top=int(top[j].sum()), sa=int(np.sum(s.ok[t, j] & (Tn >= 80))), conc=f1(vs[0] / vs.sum() * 100, 0) if len(vs) else None, state=st, why=why, lead=s.rows[s.lead[t, k]]["id"] if s.lead[t, k] >= 0 else None, first=dict(id=s.rows[min(bo)[1]]["id"], d=s.days[min(bo)[0]], spread=len(bo)) if bo else None,
                log=[x for x in s.lead_log[k] if x["d"] <= s.days[t]][-5:]))
        return o
    def role(s, t, j):
        k = s.sec[j]; m = np.where((s.sec == k) & s.ok[t])[0]
        if not s.ok[t, j] or len(m) < 3 or s.lead[t, k] < 0: return None
        L_ = s.lead[t, k]; r5, r20 = s.f["r5"][t, j], s.f["r20"][t, j]
        if s.stage[t, j] == 7: return "주도권 약화"
        if j == L_: return "선도주"
        if s.total[t, j] >= s.total[t, L_] - 5 and r20 > np.nanmedian(s.f["r20"][t, m]): return "공동 주도주"
        if r5 >= (15 if s.mk == "KR" else 8) and s.P["val"][t, j] < 50: return "단기 급등주"
        if r5 > 0 and r20 < s.f["r20"][t, L_] and s.f["r5"][t, j] > np.nanmedian(s.f["r5"][t, m]): return "후발주"
        return None
    # ---------- 종목 ----------
    def risks(s, t, j):
        o = []; f = s.f; p = ST.PARAM[s.mk]; g = (s.C[t, j] / f["ma20"][t, j] - 1) * 100
        if g >= p["hot_gap"]: o.append(f"20일선과 {g:.0f}% 벌어짐")
        if f["r20"][t, j] >= p["hot_r20"]: o.append(f"20일 {f['r20'][t, j]:.0f}% 급등")
        if s.C[t, j] < f["ma20"][t, j] and t and s.C[t - 1, j] >= f["ma20"][t - 1, j]: o.append("20일선 이탈")
        if f["hi252"][t, j] <= -20: o.append(f"52주 고점 대비 {f['hi252'][t, j]:.0f}%")
        rk = s.rank[max(s.t0, t - 10):t, j]
        if len(rk) and np.nanmin(rk, initial=999) <= TOP and not s.rank[t, j] <= TOP * 2: o.append("10거래일 안에 상위권에서 60위 밖으로 밀림")
        if f["rshigh"][t, j] <= -10 and f["hi60"][t, j] > -5: o.append("가격은 고점권인데 상대강도는 약해짐")
        return o
    def row(s, t, j, detail=True):
        f, r = s.f, s.rows[j]; g = lambda k, d=2: f1(f[k][t, j], d); z = s.st[j][t]; cy = z["cy"]; hist = s.rank[max(s.t0, t - 20):t, j]; n20 = t - max(s.t0, t - 20); top = hist <= TOP; now20 = s.rank[max(s.t0, t - 19):t + 1, j] <= TOP; gr, why = grade(s.total[t, j], s.sp[t, j], s.vp[t, j]) if s.ok[t, j] else (None, None); mc = f["mcap"][t, j]; A_, B_ = CAP[s.mk]
        run = 0
        for x in s.rank[s.t0:t + 1, j][::-1]:
            if not x <= TOP: break
            run += 1
        o = dict(id=r["id"], n=r["name"], s=r["sector"], x=r["exch"], ok=bool(s.ok[t, j]), rk=f1(s.rank[t, j], 0), pr=f1(s.rank[t - 1, j], 0) if t > s.t0 else None, sc=f1(s.total[t, j], 1), ps=f1(s.total[t - 1, j], 1) if t > s.t0 else None, g=gr, gw=why, cv=f1(s.cover[t, j], 0), k=[f1(s.comp[m[0]][t, j], 1) for m in MODEL],
            c=f1(s.C[t, j], 4), r1=g("r1"), r5=g("r5"), r20=g("r20"), r60=g("r60"), r120=g("r120"), r252=g("r252"), val=g("val", 0), v20=g("val20", 0), vr=g("vr"), vk=g("valrank", 0), vj=g("vjump", 0), mx1=g("mx1"), mx5=g("mx5"), mx20=g("mx20"), mx60=g("mx60"), sx5=g("sx5"), sx20=g("sx20"), **{f"bx{n}": f1((s.C[t, j] / s.C[t - n, j] - s.sidx[t, s.sec[j]] / s.sidx[t - n, s.sec[j]]) * 100) if t >= n and s.sn[t, s.sec[j]] >= 3 else None for n in (5, 20, 60)}, rsp=f1(np.nanmean([s.P["rstrend"][t, j], s.P["rshigh"][t, j]]) if not np.isnan(s.P["rstrend"][t, j]) else NAN, 0),
            hi=g("hi252", 1), hi60=g("hi60", 1), lo=g("lo252", 1), rsh=g("rshigh"), ch=g("ch120"), nh=bool(f["newhi"][t, j] == 1), dn=g("down"), mc=f1(mc, 0), cap=None if np.isnan(mc) else "대형" if mc >= A_ else "중형" if mc >= B_ else "소형", ma=[bool(s.C[t, j] > f[f"ma{n}"][t, j]) if np.isfinite(f[f"ma{n}"][t, j]) else None for n in (20, 60, 120, 200)],
            st=int(z["stage"]), sn=z["note"], bo=None if not cy or cy.get("days") is None else dict(d=s.days[cy["at"]], n=cy["days"], line=f1(cy["line"], 4), c=f1(cy["close"], 4), r=f1(cy["ret"]), ck=cy["check"], redo=cy["redo"], corr=cy["n_corr"], cd=None if cy.get("corr1") is None else s.days[cy["corr1"]]), t20=int(now20.sum()), run=run, fresh=None if n20 < 20 else bool(s.rank[t, j] <= TOP and not top.any()), risk=s.risks(t, j), role=s.role(t, j), first=r.get("first"))
        if not s.ok[t, j]:
            from .score import CORE; miss = [k for k in CORE if np.isnan(f[k][t, j])]; o["low"] = bool(f["val20"][t, j] < s.minval); o["wy"] = "halt" if np.isnan(s.C[t, j]) else "low" if o["low"] else "short" if miss else "cover"; o["miss"] = "20일 평균 거래대금 10억 원 미만" if o["low"] else "당일 거래 없음" if np.isnan(s.C[t, j]) else ("이력 부족: " + ", ".join(miss) if miss else f"충족률 {s.cover[t, j]:.0f}%"); o["ref"] = int(np.sum(s.total[t][s.ok[t]] > s.total[t, j]) + 1) if np.isfinite(s.total[t, j]) else None
        return o
    def detail(s, t, j): return {k: [f1(s.f[k][t, j], 4 if abs(np.nan_to_num(s.f[k][t, j])) < 1000 else 0), f1(s.P[k][t, j], 1)] for _, _, _, vs in MODEL for k, *_ in vs}
    def breadth(s, t):
        f = s.f; r = f["r1"][t]; ok = ~np.isnan(r); n = int(ok.sum()); a = lambda k: (int(np.sum(s.C[t] > f[k][t])), int(np.sum(np.isfinite(f[k][t]) & ok))); hi = np.isfinite(f["hi252"][t]) & ok; v = np.sort(f["val"][t][ok])[::-1]
        return dict(n=n, up=int((r[ok] > 0).sum()), dn=int((r[ok] < 0).sum()), hi=int(np.nansum(f["newhi"][t])), lo=int(np.nansum(f["newlo"][t])), hn=int(hi.sum()), ma20=a("ma20"), ma60=a("ma60"), ma200=a("ma200"), ew1=f1(np.nanmean(r)), ew5=f1(np.nanmean(f["r5"][t])), ew20=f1(np.nanmean(f["r20"][t])), b1=f1((s.B[t] / s.B[t - 1] - 1) * 100), b5=f1((s.B[t] / s.B[t - 5] - 1) * 100), b20=f1((s.B[t] / s.B[t - 20] - 1) * 100), val=f1(np.nansum(f["val"][t]), 0), top10=f1(v[:10].sum() / v.sum() * 100, 1) if n else None, **s.spread(t))
    def spread(s, t):
        """종목 간 등락 차이: 1일 수익률의 90백분위 − 10백분위(%p). 하루 상·하한을 크게 넘는 값은 기업행동으로 보고 뺀다. 20개 미만이면 내지 않는다"""
        r = np.where(np.abs(s.f["r1"][t]) > ST.PARAM[s.mk]["jump"], NAN, s.f["r1"][t]); mc = s.f["mcap"][t]; A_, B_ = CAP[s.mk]
        def q(m): x = r[m & ~np.isnan(r)]; return [f1(np.percentile(x, 90) - np.percentile(x, 10)), len(x)] if len(x) >= 20 else [None, len(x)]
        return dict(dsp=q(np.ones(len(r), bool)), dcap={"대형": q(mc >= A_), "중형": q((mc >= B_) & (mc < A_)), "소형": q(mc < B_)}, rcap={k: [f1(np.nanmean(x)), len(x)] if len(x := r[m & ~np.isnan(r)]) >= 5 else [None, len(x)] for k, m in (("대형", mc >= A_), ("중형", (mc >= B_) & (mc < A_)), ("소형", mc < B_))})
    def sec_spread(s, t, k):
        r = s.f['r1'][t, s.sec == k]; r = r[~np.isnan(r) & (np.abs(r) <= ST.PARAM[s.mk]['jump'])]; return [f1(np.percentile(r, 90) - np.percentile(r, 10)), len(r)] if len(r) >= 10 else [None, len(r)]
    def turnover(s, t):
        a, b = ({j for j in np.where(s.rank[x] <= TOP)[0]} for x in (t, t - 1)); nm = lambda q: [s.rows[j]["id"] for j in sorted(q, key=lambda j: np.nan_to_num(s.rank[t, j], nan=9999))]
        return dict(keep=len(a & b), base=len(b), inn=nm(a - b), out=nm(b - a))
    # ---------- 사후 성과 ----------
    def after(s, t, j):
        """신호일 종가 이후 h거래일. 아직 지나지 않은 기간은 None(미확정)"""
        o = {}; T = len(s.days); c0 = s.C[t, j]
        for h in HZ:
            if t + h >= T: o[h] = None; continue
            w = s.C[t + 1:t + h + 1, j]; w = w[~np.isnan(w)]
            if not len(w): o[h] = None; continue
            r = (w[-1] / c0 - 1) * 100; o[h] = [f1(r), f1(r - (s.B[t + h] / s.B[t] - 1) * 100), f1((w.max() / c0 - 1) * 100), f1((w.min() / c0 - 1) * 100)]
        k = 0
        for x in s.rank[t + 1:, j]:
            if not x <= TOP: break
            k += 1
        return dict(h=o, hold=k, open=bool(t + 1 + k >= T))
    def study(s, gap=20, cost=.3):
        """조건별 비교. 같은 종목의 같은 신호는 gap거래일 안에 다시 나와도 한 번만 센다. 체결은 다음 거래일 시가, 왕복 비용 cost%"""
        T, N = s.C.shape; t1 = max(s.t0, 120); big = CAP[s.mk]; G = {}; b60 = roll(s.B, 60, np.mean, 60)
        def add(name, t, j):
            e = G.setdefault(name, []); 
            if any(x[1] == j and t - x[0] < gap for x in e[-400:]): return
            e.append((t, j))
        for t in range(t1, T - 1):
            vk, r1k = s.f["valrank"][t], rank_desc(np.where(s.f["E"][t], s.f["r1"][t], NAN))
            for j in np.where(s.ok[t])[0]:
                tot = s.total[t, j]; g = grade(tot, s.sp[t, j], s.vp[t, j])[0]; z = s.st[j][t]
                if g in ("S", "A"): add("등급 " + g, t, j)
                if s.rank[t, j] <= TOP: add("TOP 30", t, j); add("TOP 30, 지수가 60일선 " + ("위" if s.B[t] > b60[t] else "아래"), t, j); mc = s.f["mcap"][t, j]; (add("TOP 30 대형주", t, j) if mc >= big[0] else add("TOP 30 소형주", t, j) if mc < big[1] else None)
                if z["new"]: add("첫 발산", t, j)
                if z["stage"] in (5, 6): add("재발산·과열", t, j)
                if z["stage"] == 2: add("이튿날 검증 통과", t, j) if "통과" in z["note"] else add("이튿날 검증 실패", t, j) if "실패" in z["note"] else None
                if vk[j] <= TOP: add("거래대금 상위 30", t, j)
                if r1k[j] <= TOP: add("상승률 상위 30", t, j)
                rl = s.role(t, j) if s.rank[t, j] <= TOP * 3 else None
                if rl in ("선도주", "후발주"): add(rl, t, j)
        out = []; EW = {h: np.array([np.nanmean(np.where(s.f["E"][t], (s.C[t + h] / s.C[t] - 1) * 100, NAN)) if t + h < T else NAN for t in range(T)]) for h in HZ}
        for name, ev in G.items():
            q = dict(name=name, n=len(ev), h={})
            for h in HZ:
                x = [(s.C[t + h, j] / s.C[t, j] - 1) * 100 - (s.B[t + h] / s.B[t] - 1) * 100 for t, j in ev if t + h < T and np.isfinite(s.C[t + h, j])]; w = [(s.C[t + h, j] / s.C[t, j] - 1) * 100 - EW[h][t] for t, j in ev if t + h < T and np.isfinite(s.C[t + h, j])]; e = [(s.C[t + h, j] / s.O[t + 1, j] - 1) * 100 - cost - (s.B[t + h] / s.B[t] - 1) * 100 for t, j in ev if t + h < T and np.isfinite(s.C[t + h, j]) and np.isfinite(s.O[t + 1, j])]
                q["h"][h] = dict(n=len(x), avg=f1(np.mean(x)), med=f1(np.median(x)), win=f1(np.mean(np.array(x) > 0) * 100, 0), p10=f1(np.percentile(x, 10)), p25=f1(np.percentile(x, 25)), p75=f1(np.percentile(x, 75)), p90=f1(np.percentile(x, 90)), ew=f1(np.mean(w)), sim=f1(np.mean(e)) if e else None) if x else None
            w = sorted(((f1((s.C[t + 20, j] / s.C[t, j] - 1) * 100 - (s.B[t + 20] / s.B[t] - 1) * 100), s.days[t], s.rows[j]["name"], s.rows[j]["id"]) for t, j in ev if t + 20 < T and np.isfinite(s.C[t + 20, j])), key=lambda x: x[0]); q["worst"] = w[:5]; out.append(q)
        order = ["등급 S", "등급 A", "TOP 30", "첫 발산", "재발산·과열", "이튿날 검증 통과", "이튿날 검증 실패", "거래대금 상위 30", "상승률 상위 30", "선도주", "후발주", "TOP 30, 지수가 60일선 위", "TOP 30, 지수가 60일선 아래", "TOP 30 대형주", "TOP 30 소형주"]; out.sort(key=lambda q: order.index(q["name"]))
        return dict(frm=s.days[t1], to=s.days[-1], gap=gap, cost=cost, groups=out)
    def monthly(s, n=7):
        """월별 주도주·주도 섹터·거래대금 집중도. 월 수익률은 전월 마지막 종가 기준"""
        ms = sorted({d[:7] for d in s.days})[-n:]; o = []; prev = None; lead = {}
        for m in ms:
            t = [i for i, d in enumerate(s.days) if d[:7] == m]; a, b = t[0] - 1, t[-1]
            if a < 0: continue
            r = np.where(s.f["E"][b], (s.C[b] / s.C[a] - 1) * 100, NAN); order = [j for j in np.argsort(-np.nan_to_num(r, nan=-1e9)) if np.isfinite(r[j])][:20]; v = np.nansum(s.f["val"][t], 0); tot = v.sum(); sr = np.where(s.sn[b] >= 3, (s.sidx[b] / s.sidx[a] - 1) * 100, NAN); so = [i for i in np.argsort(-np.nan_to_num(sr, nan=-1e9)) if np.isfinite(sr[i])]; br = (s.B[b] / s.B[a] - 1) * 100
            part = [t[:len(t) // 3 or 1], t[len(t) // 3:2 * len(t) // 3], t[2 * len(t) // 3:]]; seg = []
            for nm, q in zip(("월초", "중순", "월말"), part):
                if not q: continue
                x = np.where(s.sn[q[-1]] >= 3, (s.sidx[q[-1]] / s.sidx[q[0] - 1] - 1) * 100, -99); vv = np.nansum(s.f["val"][q], 0); k = np.argsort(-x)[:3]; seg.append(dict(name=nm, a=s.days[q[0]], b=s.days[q[-1]], bench=f1((s.B[q[-1]] / s.B[q[0] - 1] - 1) * 100), secs=[[s.secs[i], f1(x[i], 1)] for i in k], conc=f1(np.sort(vv)[::-1][:10].sum() / vv.sum() * 100, 1), vtop=[s.rows[i]["id"] for i in np.argsort(-vv)[:5]]))
            wk = {}
            for i in t: wk.setdefault(D.date.fromisoformat(s.days[i]).isocalendar()[:2], []).append(i)
            weeks = []
            for q in wk.values():
                x = np.where(s.sn[q[-1]] >= 3, (s.sidx[q[-1]] / s.sidx[q[0] - 1] - 1) * 100, NAN); y = np.where(s.f["E"][q[-1]], (s.C[q[-1]] / s.C[q[0] - 1] - 1) * 100, NAN); k = [i for i in np.argsort(-np.nan_to_num(x, nan=-1e9)) if np.isfinite(x[i])]; i5 = np.argsort(-np.nan_to_num(y, nan=-1e9))[:3]
                weeks.append(dict(a=s.days[q[0]], b=s.days[q[-1]], bench=f1((s.B[q[-1]] / s.B[q[0] - 1] - 1) * 100), best=[[s.secs[i], f1(x[i], 1)] for i in k[:2]], worst=[s.secs[k[-1]], f1(x[k[-1]], 1)], stocks=[[s.rows[i]["id"], f1(y[i], 1)] for i in i5]))
            b1 = [(f1((s.B[i] / s.B[i - 1] - 1) * 100), s.days[i]) for i in t]; b1.sort(); top3 = [s.secs[i] for i in so[:5]]; cur = {s.rows[j]["id"] for j in order}
            for j in order: lead[s.rows[j]["id"]] = lead.get(s.rows[j]["id"], 0) + 1 if prev is None or s.rows[j]["id"] in prev["ids"] else 1
            o.append(dict(m=m, a=s.days[t[0]], b=s.days[b], open=m == s.days[-1][:7], bench=f1(br), ew=f1(np.nanmean(r)), worst=b1[0], best=b1[-1], stocks=[dict(id=s.rows[j]["id"], r=f1(r[j], 1), mc=f1(s.C[b, j] * s.shares[j], 0), run=lead[s.rows[j]["id"]]) for j in order], secs=[[s.secs[i], f1(sr[i], 1), f1(sr[i] - br, 1)] for i in so], fade=[x for x in (prev["secs"] if prev else []) if x not in top3], newsec=[x for x in top3 if prev and x not in prev["secs"]], conc=f1(np.sort(v)[::-1][:10].sum() / tot * 100, 1), seg=seg, weeks=weeks)); prev = dict(ids=cur, secs=top3)
        return o
