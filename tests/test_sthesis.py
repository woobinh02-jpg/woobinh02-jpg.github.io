"""자동 가설 인수 시험. 만든 시세로 하루씩 공개하며 등록 → 재평가 → 판정까지 돌린다. 운영 기록과 무관하다"""
import datetime as D, json, pathlib, sys, tempfile, unittest
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pipeline"))
import brief as B
from thesis import core, engine as E, links, rules, run as RN, world
KST = E.KST
def cal(mk, n, end="2026-12-23"):
    o, d = [], D.date.fromisoformat(end)
    while len(o) < n:
        if E.is_open(mk, d): o.append(str(d))
        d -= D.timedelta(days=1)
    return o[::-1]
def make(seed=3, T=420, n=12, secs=("반도체", "AI 전력설비", "바이오")):
    g = np.random.default_rng(seed); M = {}
    for mk in ("KR", "US"):
        N = n * len(secs); days = cal(mk, T); mkt = g.normal(.0003, .01, T); sec = np.repeat(np.arange(len(secs)), n); sf = g.normal(0, .008, (T, len(secs))); r = mkt[:, None] + sf[:, sec] + g.normal(0, .012, (T, N)); r[0] = 0; C = 100 * np.cumprod(1 + r, 0); val = np.abs(g.normal(1e10, 3e9, (T, N))) + 1e9
        sidx = np.column_stack([100 * np.cumprod(1 + r[:, sec == k].mean(1)) for k in range(len(secs))]); share = np.column_stack([val[:, sec == k].sum(1) for k in range(len(secs))]) / val.sum(1)[:, None] * 100
        M[mk] = dict(days=days, C=C, val=val, sidx=sidx, share=share, sn=np.full((T, len(secs)), n), srk=np.ones((T, len(secs))), sec=sec, secs=list(secs), ids=[f"{mk}{i:03d}" + (".KS" if mk == "KR" else "") for i in range(N)], names=[f"종목{i}" for i in range(N)], rank=np.tile(np.arange(1, N + 1), (T, 1)).astype(float), new=np.zeros((T, N), bool), line=np.full((T, N), np.nan), corr=np.zeros((T, N)), B=100 * np.cumprod(1 + mkt))
    S = [dict(id="^KS11", name="코스피", region="KR", d=M["KR"]["days"], v=list(M["KR"]["B"])), dict(id="^GSPC", name="S&P 500", region="US", d=M["US"]["days"], v=list(M["US"]["B"])), dict(id="^SOX", name="필라델피아 반도체", region="US", d=M["US"]["days"], v=list(100 * np.cumprod(1 + g.normal(0, .015, T)))), dict(id="KRW=X", name="원달러", region="FX", d=M["US"]["days"], v=list(1400 * np.cumprod(1 + g.normal(0, .004, T))))]
    return world.World(M, S)
def clone(W): return world.World({k: {a: (b.copy() if hasattr(b, "copy") else b) for a, b in z.items() if a not in ("T", "ix", "col", "sx")} for k, z in W.m.items()}, [dict(x, d=list(x["d"]), v=list(x["v"])) for x in W.S.values()], W.ctx)
at = lambda day, h=17, m=10: D.datetime.fromisoformat(f"{day}T{h:02d}:{m:02d}:00+09:00")
class Mem:
    def __init__(s): s.h, s.m = {}, {"legacy": 1, "lweek": "x"}
    def load(s): return json.loads(json.dumps(s.h)), json.loads(json.dumps(s.m))
    def save(s, H, m): s.h, s.m = json.loads(json.dumps(H)), json.loads(json.dumps(m))
    def past(s): return []
def go(st, W, now, **k):
    with tempfile.TemporaryDirectory() as t:
        o, d = RN.OUT, RN.DIR; RN.OUT = pathlib.Path(t); RN.DIR = RN.OUT / "thesis"
        try: (RN.DIR).mkdir(); (RN.DIR / "links.json").write_text("{}"); st.m["lweek"] = "%d-%02d" % now.isocalendar()[:2]; import io, contextlib
        except OSError: raise
        try:
            with contextlib.redirect_stdout(io.StringIO()): RN.go(st, now, W=W, live={}, **k)
            return json.loads((RN.DIR / "index.json").read_text())
        finally: RN.OUT, RN.DIR = o, d
def one(W, rid="lead-KR", need=6):
    """재현하기 좋은 신호 한 건: (규칙, 열, 날짜 번호)"""
    r = next(x for x in rules.build(W) if x.id == rid); a, b = np.where(r.fire); i = [q for q in range(len(a)) if 200 < a[q] < W.m["KR"]["T"] - need][-1]; return r, int(b[i]), int(a[i])
class Life(unittest.TestCase):
    def test_flow(self):
        """입력 없이: 신호 → 자동 등록 → 하루씩 재평가 → 만기 판정. 두 번 돌려도 하나, 만기는 그대로, T+3에는 2거래일 남음"""
        W = make(); r, j, t = one(W); days = W.m["KR"]["days"]; st = Mem(); key = E.hid("auto", r.id, r.ver, r.objs[j], days[t]); us = lambda d: max(x for x in W.m["US"]["days"] if x < d)
        for k in range(6):
            X = W.cut(KR=days[t + k], US=us(days[t + k])); ix = go(st, X, at(days[t + k])); a = json.dumps(st.h, sort_keys=True); go(st, X, at(days[t + k], 18)); b = {i: {q: v for q, v in h.items() if q != "chk"} for i, h in st.h.items()}
            self.assertEqual({i: {q: v for q, v in h.items() if q != "chk"} for i, h in json.loads(a).items()}, b); h = st.h[key]
            if k == 0: first = json.dumps(h["vers"][0]); due = h["due"]; self.assertEqual(h["st"], "open"); self.assertEqual(due, days[t + 5]); self.assertTrue(any(x["id"] == key for x in ix["list"]))
            self.assertEqual(json.dumps(h["vers"][0]), first); self.assertEqual(h["due"], due)
            if k == 3: self.assertEqual(next(x for x in ix["list"] if x["id"] == key)["left"], 2)
        self.assertEqual(h["st"], "done"); self.assertEqual(h["out"]["day"], days[t + 5]); self.assertTrue(all(v["asof"] < days[t + 5] for v in h["vers"]))
        P, Q = W.px(r.objs[j], "KR"), W.m["KR"]["B"]; self.assertAlmostEqual(h["out"]["y"], ((P[t + 5] / P[t]) - (Q[t + 5] / Q[t])) * 100, 3); self.assertEqual(h["res"], "yes" if h["out"]["y"] > 0 else "no")
    def test_sleep(self):
        """며칠 꺼져 있다 켜면: 만기는 판정하고, 만기 뒤 자료로 전망을 고치지 않으며, 지난 신호는 등록하지 않고 놓친 것으로만 남긴다"""
        W = make(); r, j, t = one(W, need=9); days = W.m["KR"]["days"]; st = Mem(); us = lambda d: max(x for x in W.m["US"]["days"] if x < d); go(st, W.cut(KR=days[t], US=us(days[t])), at(days[t])); ix = go(st, W.cut(KR=days[t + 8], US=us(days[t + 8])), at(days[t + 8])); h = st.h[E.hid("auto", r.id, r.ver, r.objs[j], days[t])]
        self.assertEqual((h["st"], h["out"]["day"], len(h["vers"])), ("done", days[t + 5], 1)); self.assertTrue(all(x["t0"] in (days[t], days[t + 8]) or x["mk"] == "US" for x in st.h.values()))
        gone = {(a, b, d) for run in st.m["runs"] for a, b, d in run["miss"]}; want = {(q.id, q.objs[c], days[k]) for q in rules.build(W.cut(KR=days[t + 8], US=us(days[t + 8]))) if q.mk == "KR" for k in range(t + 1, t + 8) for c in np.where(q.fire[k])[0]}; self.assertTrue(want <= gone and want)
    def test_late_not_registered(self):
        """다음 장이 열린 뒤에는 어제 신호를 '사전 전망'으로 등록하지 않는다"""
        W = make(); r, j, t = one(W); d = W.m["KR"]["days"]; st = Mem(); go(st, W.cut(KR=d[t], US=max(x for x in W.m["US"]["days"] if x < d[t])), at(d[t + 1], 9, 5)); self.assertFalse([h for h in st.h.values() if h["mk"] == "KR"])
    def test_user(self):
        """내 문장과 예상은 보존하고, 가설 참거짓과 내 적중을 따로 판정한다"""
        W = make(); d = W.m["KR"]["days"]; t = 300; o = W.m["KR"]["ids"][0]; hy = [dict(id="a1", d=d[t], pxd=d[t], q="내 질문", mine="내 해석", view="no", mk="KR", obj=o, rule=dict(t="rel", a=o, b="^KS11", n=5), at=1), dict(id="a2", d=d[t], q="숫자 없는 질문", view="yes", mk="KR", rule=dict(t="man"))]; st = Mem(); go(st, W.cut(KR=d[t + 6]), at(d[t + 6]), hy=hy); h = st.h["ua1"]; ok = h["res"] == "yes"
        self.assertEqual((h["q"], h["why"], h["kind"], h["out"]["mine"], h["out"]["hit0"]), ("내 질문", "내 해석", "user", not ok, None)); self.assertEqual(st.h["ua2"]["st"], "open")
class Judge(unittest.TestCase):
    def put(self, path, bench, sec=None, h=5, metric="rel", halt=None, **k):
        W = make(T=260); z = W.m["KR"]; t = z["T"] - 1 - len(path); j = 0
        for i, (a, b) in enumerate(zip(path, bench), 1): z["C"][t + i, j] = z["C"][t, j] * (1 + a / 100); z["B"][t + i] = z["B"][t] * (1 + b / 100)
        if halt: z["C"][t + halt, j] = np.nan; z["val"][t + halt, j] = 0
        en = E.Engine(W, at(z["days"][-1])); x = en.ask("t", "user", "mine", "", "", "KR", z["ids"][0], "^KS11" if metric == "rel" else None, h, metric, k.pop("op", ">"), "?", z["days"][t], **k); en.step(x); return x
    def test_zero_edge(self): x = self.put([1, 2, 3, 2, 2], [1, 1, 1, 1, 2]); self.assertEqual((x["res"], abs(x["out"]["y"]) < 1e-6), ("no", True))
    def test_behind_then_ahead(self): x = self.put([-3, -2, -1, 0, 3], [0, 0, 0, 0, 1]); self.assertEqual(x["res"], "yes"); self.assertLess(min(a[1] for a in x["log"]), 0)
    def test_halt(self): x = self.put([1] * 5, [0] * 5, halt=5); self.assertEqual((x["res"], x["out"]["y"]), ("na", None)); self.assertIn("거래정지", x["out"]["why"])
    def test_line(self): self.assertEqual(self.put([0], [0], h=1, metric="line", op=">=", line=1.)["res"], "yes"); self.assertEqual(self.put([0], [0], h=1, metric="line", op=">=", line=1e9)["res"], "no"); self.assertEqual(self.put([-80], [0], h=1, metric="line", op=">=", line=1.)["res"], "void")
    def test_second(self):
        """섹터 수익률은 이겼지만 오른 종목이 과반이 아니면 '확산 미확인'"""
        W = make(T=300); z = W.m["KR"]; t = z["T"] - 6; k = 1; c = np.where(z["sec"] == k)[0]
        for i in range(1, 6): z["B"][t + i] = z["B"][t]; z["C"][t + i, c] = z["C"][t, c] * (1 - .002 * i); z["C"][t + i, c[0]] = z["C"][t, c[0]] * (1 + .08 * i)
        W = clone(W); en = E.Engine(W, at(z["days"][-1])); r = en.by["lead-KR"]; h = en.make(r, r.objs.index("sec:KR:AI 전력설비"), t); en.step(h); self.assertEqual((h["res"], h["out"]["second"]["st"]), ("yes", "no"))
        z = W.m["KR"]; q = c[: int(len(c) * .3)]; z["C"][t + 5, q] = np.nan; W = clone(W); en = E.Engine(W, at(z["days"][-1])); h = en.make(en.by["lead-KR"], r.objs.index("sec:KR:AI 전력설비"), t); en.step(h); self.assertEqual((h["st"], h["out"]["second"]["st"]), ("done", "na"))      # 구성 종목 80%를 확인하지 못하면 보조 판정만 유보
        z = W.m["KR"]; z["C"][t + 5, c[:8]] = np.nan; W = clone(W); en = E.Engine(W, at(z["days"][-1])); h = en.make(en.by["lead-KR"], r.objs.index("sec:KR:AI 전력설비"), t); en.step(h); self.assertEqual(h["res"], "na")
    def test_revised_close(self):
        W = make(T=260); z = W.m["KR"]; t = z["T"] - 8; en = E.Engine(W, at(z["days"][-1])); h = en.ask("t", "user", "mine", "", "", "KR", z["ids"][0], "^KS11", 5, "rel", ">", "?", z["days"][t]); en.step(h); y, res = h["out"]["y"], h["res"]; z["C"][t + 5, 0] *= 1.5; W2 = clone(W); E.Engine(W2, at(z["days"][-1])).step(h); self.assertEqual((h["out"]["y"], h["res"]), (y, res)); self.assertEqual(len(h["rev"]), 1); self.assertFalse(E.Engine(W2, at(z["days"][-1])).step(h))
    def test_counts(self):
        """상회 예상 뒤 실패, 미상회 예상 뒤 적중, 유보, 자료 부족이 따로 세진다"""
        s = E.stats([["d", "o", "yes", 1, 0, -2, 0, None, None], ["d", "o", "no", -1, 0, -2, 0, None, None], ["d", "o", None, 1, 0, 2, 1, None, None], ["d", "o", "yes", 1, 0, None, None, None, None]]); self.assertEqual((s["all"], s["judged"], s["na"], s["hold"], s["call"], s["hit"], s["upno"], s["dnok"]), (4, 3, 1, 1, 2, 1, 1, 1))
class Causal(unittest.TestCase):
    def test_future_does_not_matter(self):
        """뒤 날짜의 시세를 바꾸거나 잘라내도 그 전의 신호·최초 전망·유사 사례가 같다"""
        W = make(); r, j, t = one(W, need=30); X = clone(W); d = W.m["KR"]["days"]
        for z in X.m.values(): z["C"][t + 1:] *= 1.7; z["B"][t + 1:] *= .6; z["sidx"][t + 1:] *= 2.; z["share"][t + 1:] = 5; z["val"][t + 1:] = 1.
        for V in (X, W.cut(KR=d[t], US=max(x for x in W.m["US"]["days"] if x < d[t]))):
            q = next(x for x in rules.build(V) if x.id == r.id); a, b = core.Calc(W, r), core.Calc(V, q); self.assertTrue((r.fire[:t + 1] == q.fire[:t + 1]).all()); self.assertEqual(a.first(t, j), b.first(t, j)); self.assertEqual(a.like(t, j), b.like(t, j)); self.assertEqual(a.evid(t, j), b.evid(t, j))
    def test_only_settled_cases(self): W = make(); r, j, t = one(W); a, b, n, _ = core.Calc(W, r).pool(t, j); self.assertTrue((a + r.h <= t).all())
    def test_holidays(self):
        """한국 날짜에는 전날까지의 미국 종가만. 미국만 연 날은 다음 한국 거래일로 모인다"""
        W = make(); k, u = W.m["KR"]["days"], W.S["^SOX"]; a = W.align("^SOX", "KR")
        for i in (50, 200, 419): x = [v for d, v in zip(u["d"], u["v"]) if d < k[i]]; self.assertEqual(a[i], x[-1])
        n = W.next_us("^SOX"); i = 300; q = [v for d, v in zip(u["d"], u["v"]) if k[i] <= d < k[i + 1]]; p = [v for d, v in zip(u["d"], u["v"]) if d < k[i]][-1]; self.assertAlmostEqual(n[i], (q[-1] / p - 1) * 100)
    def test_reset(self): self.assertEqual(list(rules.once([0, 1, 1, 0, 1, 1])), [False, True, False, False, True, False])
    def test_compound(self):
        """갱신 전망은 종목과 지수를 각각 이어 곱한 뒤 뺀다"""
        W = make(); r, j, t = one(W, need=20); c = core.Calc(W, r); f = c.later(t, t + 3, j, 4., 1.); a, *_ = c.pool(t + 3, j); P, Q = c.P[:, j], c.B; y = (1.04 * P[a + 5] / P[a + 3] - 1.01 * Q[a + 5] / Q[a + 3]) * 100; self.assertAlmostEqual(f["val"], np.median(y), 1)
class Links(unittest.TestCase):
    def test_noise_and_real(self):
        """잡음에서는 거의 통과하지 않고, 심어 둔 선행 관계는 찾아낸다. 검증 구간은 학습 구간과 겹치지 않는다"""
        W = make(seed=11, T=480); e = links.explore(W, "KR"); self.assertLessEqual(e["passed"], 1); self.assertGreater(e["tried"], 100); self.assertLess(e["split"][1], e["split"][2])
        z = W.m["KR"]; x = np.append(0, np.diff(np.log(W.align("^SOX", "KR")))); x = np.nan_to_num(x); s = np.zeros(z["T"]); s[1:] = 1.2 * x[:-1]; z["sidx"][:, 2] = z["B"] * np.exp(np.cumsum(s + np.random.default_rng(1).normal(0, .004, z["T"]))); V = clone(W); e = links.explore(V, "KR"); self.assertTrue(any(q["ok"] and q["x"] == "^SOX" and q["yn"] == "바이오" and q["h"] == 1 for q in e["list"]))
        r = dict(mk=[e]); L = links.adopt(r, None, V, "2026-12-23"); self.assertEqual(links.adopt(r, L, V, "2026-12-30"), L); self.assertTrue(links.made(V, L))
if __name__ == "__main__": unittest.main()
