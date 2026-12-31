import sys, pathlib, warnings; import numpy as np
warnings.filterwarnings("ignore"); sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pipeline"))
from scan import source as S, shares as SH, run as R
from scan.build import Market, load
def old_lead(M):
    T, K = len(M.days), len(M.secs); L = np.full((T, K), -1); sw = 0
    for k in range(K):
        j = np.where(M.sec == k)[0]; cur, run, cand = -1, 0, -1
        for t in range(M.t0, T):
            w = np.where(M.ok[t, j], M.total[t, j], -1); top = j[int(np.argmax(w))] if w.max() > 0 else -1
            if top < 0: L[t, k] = cur; continue
            if cur < 0: cur = top
            elif top != cur:
                run = run + 1 if top == cand else 1; cand = top
                if run >= 3: cur = top; run = 0; cand = -1; sw += 1
            else: run = 0; cand = -1
            L[t, k] = cur
    return L, sw
for mk in ("KR", "US"):
    rows, _ = S.universe(mk); px = {r["id"]: S.read(r["id"]) for r in rows}; rows = [r for r in rows if px[r["id"]]]; b = S.read(S.BENCH[mk]); sh = SH.load()
    days, A, B, N = load(rows, 0, {k: v["b"] for k, v in px.items() if v}, b["b"], {k: v["n"] for k, v in sh.items() if v.get("n")}); M = Market(mk, rows, days, A, B, N); T = len(days); f = M.f; Q = M.pw
    print("=====", mk, days[0], days[-1], T, "종목", len(rows), "섹터", len(M.secs), "시작", days[M.t0])
    oi = M.srk <= np.maximum(1, np.sum(~np.isnan(M.srk), 1)[:, None] * .3); ni = Q["inn"]; t1 = max(M.t0, 100)
    for nm, I in (("전 기준", oi), ("새 기준", ni)):
        out = []
        for h in (5, 10, 20):
            d, a = [], []
            for t in range(t1, T - h):
                fw = (M.sidx[t + h] / M.sidx[t] - 1) * 100; g = M.sn[t] >= 3; 
                if (I[t] & g).any(): d.append(fw[I[t] & g].mean() - fw[g].mean()); a.append(fw[I[t] & g].mean() - (B[t + h] / B[t] - 1) * 100)
            out.append(f"{h}일 섹터평균대비 {np.mean(d):+.2f} (양수 {np.mean(np.array(d) > 0) * 100:.0f}%, 독립표본약 {len(d) // h}) 지수대비 {np.mean(a):+.2f}")
        ch = np.mean([(I[t] ^ I[t - 1]).sum() for t in range(t1, T)]); print(nm, "평균 개수", round(I[t1:].sum(1).mean(), 1), "하루 교체", round(ch, 2), "시장에 진 섹터 비율", round(np.mean(M.sx[20][t1:][I[t1:]] <= 0) * 100, 1), "|", " / ".join(out))
    OL, sw = old_lead(M); cols = np.arange(len(M.secs))
    for nm, L, n in (("전 선도주", OL, sw), ("새 선도주", M.lead, sum(len(x) for x in M.lead_log))):
        ds = [(t, k, L[t, k]) for t in range(t1, T) for k in cols if L[t, k] >= 0]; q = lambda x: round(np.mean([x[t, i] for t, _, i in ds]) * 100, 1); res = []
        for h in (5, 10, 20):
            z = [((M.C[t + h, i] / M.C[t, i] - 1) * 100 - (M.sidx[t + h, k] / M.sidx[t, k] - 1) * 100) for t, k, i in ds if t + h < T and np.isfinite(M.C[t + h, i] / M.C[t, i])]; res.append(f"{h}일 섹터대비 평균 {np.mean(z):+.2f} 중앙 {np.median(z):+.2f}")
        print(nm, "섹터-일", len(ds), "/", (T - t1) * len(M.secs), "교체", n, "섹터에 진 날%", q(f["sx20"] <= 0), "시장에 진 날%", q(f["mx20"] <= 0), "약화단계%", q(M.stage == 7), "순위밖%", q(~M.ok), "20일 하락%", q(f["r20"] < 0), "|", " / ".join(res))
    t = T - 1; Z = M.sectors(t); nmz = {r["id"]: r["name"] for r in rows}
    for z in sorted(Z, key=lambda z: z["lk"] or 99): k = z["ix"]; i = OL[t, k]; print(z["lk"], "전", z["rk"], z["name"], z["ls"], z["lp"], z["state"], "| 새", nmz.get(z["lead"]), "| 전", rows[i]["name"] if i >= 0 else None, round(f["r20"][t, i], 1), round(f["sx20"][t, i], 1), "|", z["why"])
