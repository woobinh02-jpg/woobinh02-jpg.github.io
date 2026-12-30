"""가설의 한살이: 신호 → 등록과 최초 전망 → 새 자료마다 재평가 → 만기 판정. 저장은 바깥(store)에 맡긴다.
지키는 것: 최초 전망·만기·판정 기준은 다시 쓰지 않는다 / 만기 자료가 있으면 전망을 고치지 않고 먼저 판정한다 / 같은 입력으로 두 번 돌려도 결과가 같다 / 지난 신호를 뒤늦게 전망으로 등록하지 않는다"""
import datetime as D, json
import numpy as np
import brief as B
from . import core, links, rules
from .core import Calc, hid, r2
from .world import BM
KST = D.timezone(D.timedelta(hours=9)); us_closed = set()
def is_open(mk, d): return B.trading(d) if mk == "KR" else d.weekday() < 5 and d not in B.nyse(d.year)
def after(mk, day, n):
    """day 다음 n번째 거래일(거래소 달력)"""
    d = D.date.fromisoformat(day)
    while n > 0:
        d += D.timedelta(days=1)
        if is_open(mk, d): n -= 1
    return str(d)
def deadline(mk, day):
    """day 종가로 낸 전망을 등록할 수 있는 마지막 시각: 다음 장이 열리기 전"""
    d = D.date.fromisoformat(after(mk, day, 1)); return D.datetime(d.year, d.month, d.day, 9 if mk == "KR" else 22, 0 if mk == "KR" else 30, tzinfo=KST)
class Spec(rules.Rule):
    """저장된 기록만으로 되살린 규칙(내 가설, 사건 가설, 판이 바뀐 옛 규칙)"""
def spec_of(h, W):
    mk = h["mk"]; T = W.m[mk]["T"]; j = W.m[mk]["ix"].get(h["t0"], -1); L = np.full((T, 1), np.nan)
    if h.get("line") and j >= 0: L[j, 0] = h["line"]
    return Spec(id=h["rule"], ver=h["ver"], name=h.get("rn", ""), grp=h["grp"], mk=mk, h=h["h"], metric=h["metric"], op=h["op"], thr=h["thr"], bench=h["bench"], objs=[h["obj"]], fire=np.zeros((T, 1), bool), line=L, feat=[], evid=rules.macro_ev(W, mk, 1) if h["metric"] != "line" else [], second=h.get("second"), prem=tuple(h.get("prem", ())))
class Engine:
    def __init__(s, W, now, live=None, L=None): s.W, s.now, s.live = W, now, live or {}; s.rules = rules.build(W) + links.made(W, L); s.by = {r.id: r for r in s.rules}; s.k = {}
    def calc(s, r):
        if id(r) not in s.k: s.k[id(r)] = (r, Calc(s.W, r))
        return s.k[id(r)][1]
    def of(s, h):
        r = s.by.get(h["rule"]); 
        if r and r.ver == h["ver"] and h["obj"] in r.objs: c = s.calc(r); return r, c, r.objs.index(h["obj"])
        r = spec_of(h, s.W); return r, Calc(s.W, r), 0
    # ---------- 등록 ----------
    def make(s, r, j, t, kind="auto", ts=None, extra=None):
        W, z = s.W, s.W.m[r.mk]; o = r.objs[j]; c = s.calc(r); day = z["days"][t]; f = c.first(t, j); fix = None
        if o.startswith("sec:"): q = np.where((z["sec"] == z["sx"][o.split(":", 2)[2]]) & np.isfinite(z["C"][t]) & (z["val"][t] > 0))[0]; fix = dict(how="동일가중, 매일 다시 맞춤", ids=[z["ids"][i] for i in q])
        elif o.startswith("ew:"): mk, q = W.board(o[3:]); q = [i for i in q if np.isfinite(z["C"][t, i]) and z["val"][t, i] > 0]; fix = dict(how="동일가중, 매일 다시 맞춤", ids=[z["ids"][i] for i in q])
        nm = W.name(o, r.mk); ts = ts or int(s.now.timestamp())
        h = dict(id=hid(kind, r.id, r.ver, o, day), kind=kind, rule=r.id, ver=r.ver, rn=r.name, grp=r.grp, mk=r.mk, obj=o, name=nm, bench=r.bench, h=r.h, metric=r.metric, op=r.op, thr=r.thr, second=r.second, prem=list(r.prem), q=r.q(nm), trig=r.trig, crit=r.crit(W, o), why=r.why, anti=r.anti, see=r.see, inv=r.inv, note=r.note,
                 obs=[[a, u, r2(x[t, j])] for a, u, x in r.obs], t0=day, due=after(r.mk, day, r.h), made=ts, cut=dict(KR=W.m["KR"]["days"][-1] if "KR" in W.m else None, US=W.m["US"]["days"][-1] if "US" in W.m else None), fix=fix, line=r2(r.line[t, j], 4) if r.metric == "line" else None, cfg=dict(rules.CFG), st="open", chk=ts, log=[], **(extra or {}))
        e = c.evid(t, j); h["vers"] = [dict(no=1, asof=day, ts=ts, left=r.h, state="watch", ev=e, **s.slim(f))]; h["disc"] = getattr(r, "disc", None); return h
    @staticmethod
    def slim(f): return {k: f.get(k) for k in ("view", "val", "q1", "q3", "win", "n", "ind", "why")} | dict(base=f["base"] and dict(med=f["base"]["med"], win=f["base"]["win"], n=f["base"]["n"], near=f["base"].get("near")))
    def scan(s, store, seen):
        """오늘(마지막 확정일)의 신호를 등록한다. 그 사이 놓친 날의 신호는 등록하지 않고 개수만 남긴다"""
        new, again, missed = [], [], []
        opened = {(h["rule"], h["obj"]): h for h in store.values() if h["st"] == "open" and h["kind"] == "auto"}
        for r in s.rules:
            z = s.W.m[r.mk]; T = z["T"]; ok = s.now < deadline(r.mk, z["days"][-1])
            for j in np.where(r.fire[-1])[0]:
                key = hid("auto", r.id, r.ver, r.objs[j], z["days"][-1])
                if key in store: continue
                if not ok: missed.append([r.id, r.objs[j], z["days"][-1]]); continue
                p = opened.get((r.id, r.objs[j]))
                if p and p["t0"] != z["days"][-1]:
                    if z["days"][-1] not in p.setdefault("again", []): p["again"].append(z["days"][-1]); again.append(p["id"])
                    continue
                h = s.make(r, int(j), T - 1); store[h["id"]] = h; new.append(h["id"])
            for t in range(T - 2, max(0, T - 12), -1):
                if not seen.get(r.mk) or z["days"][t] <= seen[r.mk]: break
                missed += [[r.id, r.objs[j], z["days"][t]] for j in np.where(r.fire[t])[0] if hid("auto", r.id, r.ver, r.objs[j], z["days"][t]) not in store]
        return new, again, missed
    # ---------- 실제 경로 ----------
    def series(s, h, c, j, t0):
        """등록할 때 고정한 구성 종목으로 다시 잰 대상과 비교지수의 누적 수익률(%)"""
        z = s.W.m[h["mk"]]; P = c.P[:, j]; cov = None
        if h.get("fix"): q = [z["col"][i] for i in h["fix"]["ids"] if i in z["col"]]; P, n = s.W.basket(h["mk"], np.array(q, int)); cov = np.isfinite(z["C"][:, q]).sum(1) / max(1, len(h["fix"]["ids"]))
        ro = (P / P[t0] - 1) * 100; rb = (c.B / c.B[t0] - 1) * 100 if c.B is not None else np.zeros(len(P)); return ro, rb, cov
    def value(s, h, c, j, t0, t):
        """t일까지의 결과. 반환: (값, 대상 수익률, 비교 수익률, 문제)"""
        z = s.W.m[h["mk"]]; o = h["obj"]
        if h["metric"] == "line":
            p, v = c.P[t, j], c.P[t0, j]
            if not np.isfinite(p) or o in z["col"] and z["val"][t, z["col"][o]] <= 0: return None, None, None, "거래정지이거나 종가를 받지 못함"
            if abs(p / v - 1) > (.31 if h["mk"] == "KR" else .6): return None, None, None, "void:하루 가격제한폭을 넘는 변화라 액면분할 같은 기업행동으로 보고 기준선을 쓸 수 없음"
            return r2((p / h["line"] - 1) * 100), r2((p / v - 1) * 100), 0., None
        ro, rb, cov = s.series(h, c, j, t0)
        if cov is not None and cov[t] < .5: return None, None, None, f"신호일 구성 종목 가운데 종가를 확인한 비율이 {cov[t] * 100:.0f}%뿐이라 판정하지 않음"
        if o in z["col"] and (not np.isfinite(c.P[t, j]) or z["val"][t, z["col"][o]] <= 0): return None, None, None, "거래정지이거나 종가를 받지 못함"
        if not np.isfinite(ro[t]) or not np.isfinite(rb[t]): return None, None, None, "종가를 받지 못함"
        return r2(ro[t] - rb[t], 4), r2(ro[t]), r2(rb[t]), None
    # ---------- 재평가와 판정 ----------
    def step(s, h, upto=None):
        """h 를 최신 확정일까지 하루씩 진행한다. 바뀐 게 있으면 True"""
        if h["st"] == "done": return s.recheck(h)
        z = s.W.m[h["mk"]]; t0 = z["ix"].get(h["t0"]); ts = int(s.now.timestamp()); T = (upto if upto is not None else z["T"] - 1)
        if h["metric"] in ("man", "fin"): return s.manual(h)
        if t0 is None: return False
        r, c, j = s.of(h); ch = False; last = h["log"][-1][0] if h["log"] else h["t0"]; V = h["vers"]
        for t in range(z["ix"].get(last, t0) + 1, min(T, t0 + h["h"]) + 1):
            k = t - t0; y, ro, rb, err = s.value(h, c, j, t0, t); day = z["days"][t]
            if k == h["h"]: s.settle(h, c, j, t0, t, y, ro, rb, err, ts); return True
            if t < min(T, t0 + h["h"] - 1) and t0 + h["h"] <= T: h["log"].append([day, y, None, None]); ch = True; continue      # 이미 만기가 지났다: 경로만 채우고 전망은 고치지 않는다
            f = c.later(t0, t, j, ro, rb) if err is None and r.fire.any() else dict(view=None, val=None, base=None, why="비슷한 과거 사례가 없어 수치 전망은 계속 유보합니다.") if err is None else None
            if t0 + h["h"] <= T: f = None
            h["log"].append([day, y, f and f["val"], f and f["base"] and f["base"]["med"]]); ch = True
            if f is None or h.get("pause"): continue                  # 추적을 멈춘 가설도 경로와 만기 결과는 남긴다
            e = c.evid(t, j); st, mv, q = core.state(V[0], f, y, (V[0]["q3"] - V[0]["q1"]) if V[0].get("q3") is not None else None, V[0]["ev"], e, r)
            bad = getattr(r, "bad", None); dead = h.get("dead") or (day if bad and y is not None and bad(t0, t, j, y) else None)
            if dead and not h.get("dead"): h["dead"] = dead
            if dead: st = "void"
            a = {x["k"]: x for x in V[-1]["ev"]}; add = [x["t"] for x in e if x["s"] == 1 and (a.get(x["k"]) or {}).get("s") != 1]; gone = [x["t"] for x in e if x["s"] != 1 and (a.get(x["k"]) or {}).get("s") == 1]; con = [x["t"] for x in e if x["s"] == -1 and (a.get(x["k"]) or {}).get("s") != -1]
            jump = V[-1].get("val") is not None and f["val"] is not None and abs(f["val"] - V[-1]["val"]) >= max(.3, .25 * ((V[0]["q3"] or 0) - (V[0]["q1"] or 0)))
            if st != V[-1]["state"] or f["view"] != V[-1]["view"] or add or gone or con or jump:
                V.append(dict(no=len(V) + 1, asof=day, ts=ts, left=h["h"] - k, state=st, y=y, ev=e, add=add, gone=gone, con=con, chg=s.reason(h, V[-1], f, y, st, add, gone, con), **s.slim(f)))
        h["chk"] = ts; s.prov(h, c, j, t0); return ch
    def reason(s, h, a, f, y, st, add, gone, con):
        o = []; u = "%" if h["metric"] == "dir" else "%p"
        if st == "void": o.append("미리 정한 무효화 조건에 해당합니다. 결과는 원래 만기까지 계속 기록합니다")
        if y is not None: o.append(f"신호일 이후 {'시장 대비 ' if h['bench'] else ''}{y:+.2f}{u}".replace("-", "−"))
        if f["val"] is not None and a.get("val") is not None: o.append(f"전망 {a['val']:+.2f}{u} → {f['val']:+.2f}{u}".replace("-", "−"))
        if add: o.append("새로 뒷받침: " + ", ".join(add))
        if gone: o.append("사라진 근거: " + ", ".join(gone))
        if con and set(con) - set(gone): o.append("새 반대 근거: " + ", ".join(x for x in con if x not in gone))
        return ". ".join(o) + "."
    def settle(s, h, c, j, t0, t, y, ro, rb, err, ts):
        z = s.W.m[h["mk"]]; V = h["vers"]; h["log"].append([z["days"][t], y, None, None]); h["chk"] = ts; h.pop("live", None)
        if err: h |= dict(st="done", res="void" if err.startswith("void:") else "na", out=dict(day=z["days"][t], ts=ts, y=None, why=err.replace("void:", ""))); return
        ok = bool(c.yes(np.float64(round(y, 4)))) if hasattr(c, "yes") else None; hit = lambda v: None if v is None else (v == "yes") == ok; la = V[-1]
        h |= dict(st="done", res="yes" if ok else "no", out=dict(day=z["days"][t], ts=ts, y=y, ro=ro, rb=rb, hit0=hit(V[0]["view"]), hit1=hit(la["view"]), e0=r2(abs(y - V[0]["val"])) if V[0]["val"] is not None else None, b0=r2(abs(y - V[0]["base"]["med"])) if V[0]["val"] is not None and V[0]["base"] else None,
              up=[[a[0], r2(abs(y - a[2])), r2(abs(y - a[3])) if a[3] is not None else None] for a in h["log"][:-1] if a[2] is not None], second=c.second(t0, t, j) if h.get("second") else None, mine=hit(h.get("mine")) if h.get("mine") in ("yes", "no") else None))
        h["out"]["miss"] = s.miss(h)
    @staticmethod
    def miss(h):
        """오판 원인 후보. 자료로 말할 수 없으면 '원인 미확인'으로 둔다"""
        o = h["out"]; v = h["vers"]
        if o["hit0"] is not False: return None
        a = {e["k"]: e for e in v[0]["ev"]}; f = [e["t"] for e in v[-1]["ev"] if e["s"] is not None and a.get(e["k"]) and a[e["k"]]["s"] is not None and (e["s"] - a[e["k"]]["s"]) * (1 if v[0]["view"] == "yes" else -1) < 0]
        x = []
        if v[0]["win"] is not None and 40 <= v[0]["win"] <= 60: x.append("과거 비율이 반반에 가까워 애초에 근거가 약했습니다")
        if f: x.append("등록 뒤 반대로 바뀐 참고 지표: " + ", ".join(f))
        if v[0].get("q1") is not None and v[0]["q1"] <= o["y"] <= v[0]["q3"]: x.append("결과는 과거 분포의 가운데 절반 안이라 특별한 일이 없어도 나올 수 있는 값입니다")
        return x or ["원인 미확인. 연결할 만한 자료를 찾지 못했습니다"]
    def recheck(s, h):
        """판정 뒤 종가가 고쳐졌으면 원래 판정은 두고 정정 이력만 더한다"""
        if h.get("res") not in ("yes", "no") or h["metric"] in ("man", "fin") or h.get("arch"): return False
        z = s.W.m[h["mk"]]; a, b = z["ix"].get(h["t0"]), z["ix"].get(h["out"]["day"])
        if a is None or b is None or z["T"] - b > 10: return False
        r, c, j = s.of(h); y, *_, err = s.value(h, c, j, a, b)
        prev = h["rev"][-1]["y"] if h.get("rev") else h["out"]["y"]
        if err or y is None or abs(y - prev) < .05: return False
        h.setdefault("rev", []).append(dict(ts=int(s.now.timestamp()), y=y, res="yes" if c.yes(np.float64(y)) else "no", why="뒤늦게 확정된 종가로 다시 계산")); return True
    def prov(s, h, c, j, t0):
        """장중 잠정값. 판정에는 쓰지 않는다"""
        h.pop("live", None); L = s.live.get(h["mk"]); z = s.W.m[h["mk"]]
        if not L or h["st"] != "open": return
        o = h["obj"]; b = 0.
        if h["bench"]:
            if h["bench"] != BM[h["mk"]]: return
            b = L["B"] / c.B[t0] - 1
        if o.startswith("sec:"): p = L["sidx"][z["sx"][o.split(":", 2)[2]]] / c.P[t0, j] - 1
        elif o in z["col"]: p = L["C"][z["col"][o]] / c.P[t0, j] - 1; 
        elif o == BM[h["mk"]]: p = L["B"] / c.P[t0, j] - 1
        else: return
        y = (L["C"][z["col"][o]] / h["line"] - 1) * 100 if h["metric"] == "line" else (p - b) * 100
        if np.isfinite(y): h["live"] = dict(y=r2(y), day=L["day"], at=L["at"])
    # ---------- 내 가설과 사건 가설 ----------
    def manual(s, h):
        """숫자로 정한 기준이 없는 질문, 실적으로 판정하는 질문"""
        if h["metric"] == "fin":
            q = next((x for x in (s.W.ctx.get("fin", {}).get(h["obj"]) or {}).get("q", []) if x["q"] == h["fq"]), None); p = next((x for x in (s.W.ctx.get("fin", {}).get(h["obj"]) or {}).get("q", []) if x["q"] == f"{int(h['fq'][:4]) - 1}{h['fq'][4:]}"), None)
            if q and p and q.get("rev") and p.get("rev"): y = r2((q["rev"] / p["rev"] - 1) * 100); h |= dict(st="done", res="yes" if y > 0 else "no", out=dict(day=str(s.now.date()), ts=int(s.now.timestamp()), y=y, ro=None, rb=None, hit0=None, hit1=None, mine=None, why=f"{h['fq']} 매출 {q['rev'] / 1e8:,.0f}억 원, 1년 전 {p['rev'] / 1e8:,.0f}억 원")); return True
        h["chk"] = int(s.now.timestamp()); return False
    def ask(s, id, kind, rule, rn, grp, mk, obj, bench, n, metric, op, q, t0, **k):
        """규칙 표에 없는 가설 한 건. 과거 사례가 없으므로 전망은 유보하고 결과만 추적한다"""
        ts = int(s.now.timestamp()); z = s.W.m[mk]; ix = z["ix"].get(t0); first = dict(view=None, val=None, q1=None, q3=None, win=None, n=0, ind=0, base=None, why=k.pop("hold", "이 질문과 같은 조건의 과거 사례를 아직 모으지 못해 전망을 유보합니다. 결과는 만기에 기록합니다."))
        h = dict(id=id, kind=kind, rule=rule, ver=k.pop("ver", "1.0"), rn=rn, grp=grp, mk=mk, obj=obj, name=s.W.name(obj, mk) if obj else "", bench=bench, h=n, metric=metric, op=op, thr=0.0, second=None, prem=k.pop("prem", []), q=q, t0=t0, due=k.pop("due", None) or (after(mk, t0, n) if n else None), made=k.pop("made", ts), cut={m: s.W.m[m]["days"][-1] for m in s.W.m}, fix=None, line=k.pop("line", None), st="open", chk=ts, log=[], obs=k.pop("obs", []), **k)
        if metric in ("rel", "dir", "line"):
            if obj.startswith("sec:") and ix is not None: c = np.where((z["sec"] == z["sx"].get(obj.split(":", 2)[2], -1)) & np.isfinite(z["C"][ix]))[0]; h["fix"] = dict(how="동일가중, 매일 다시 맞춤", ids=[z["ids"][i] for i in c]) if len(c) else None
            r = spec_of(h, s.W); h.setdefault("crit", r.crit(s.W, obj)); ev = Calc(s.W, r).evid(ix, 0) if ix is not None else []
        else: ev = []
        h["vers"] = [dict(no=1, asof=t0, ts=ts, left=n, state="watch", ev=ev, **first)]; return h
    # ---------- 화면 자료 ----------
    def detail(s, h):
        """상세 화면용: 과거 분포와 비슷한 사례, 실패 사례. 모두 등록 시점(t0)까지의 자료로만 만든다"""
        z = s.W.m[h["mk"]]; t0 = z["ix"].get(h["t0"]); o = {k: v for k, v in h.items()}
        if t0 is None or h["metric"] in ("man", "fin"): return o
        r, c, j = s.of(h); w = lambda x: [r2(v) for v in x]; e = min(z["T"] - 1, t0 + 60); o["cur"] = dict(d=z["days"][max(0, t0 - 20):e + 1], v=w(c.track(t0, j)), rel=c.B is not None); o["days"] = z["days"][t0:e + 1]
        if not r.fire.any(): return o
        K, use = c.like(t0, j); y = c.y; q = lambda a, b, d=None: dict(d=z["days"][a], o=r.objs[b], n=s.W.name(r.objs[b], h["mk"]), y=r2(y[a, b]), ok=bool(c.yes(y[a, b])), dist=r2(d) if d is not None else None, f=[[nm, r2(f[a, b])] for nm, f in r.feat], v=w(np.where(np.arange(-20, 61) + a <= t0, c.track(a, b), np.nan)))
        o["paths"] = c.paths(t0, j); o["like"] = [q(*x) for x in K]; o["use"] = use; o["now"] = [[nm, r2(f[t0, j])] for nm, f in r.feat]; o["table"] = c.table(t0, j); a, b, n, J = c.pool(t0, j); v = y[a, b]; ok = c.yes(v); g = np.where(~ok)[0]; g = g[np.argsort(-np.abs(v[g]))][:5]; o["fail"] = [q(int(a[i]), int(b[i])) for i in g]
        ds = sorted(set(map(int, a))); o["over"] = dict(all=len(a), days=len(ds), ind=c.indep(a), skip=int(r.fire[:t0 + 1, J].sum()) - len(a)); return o
    def bases(s): return {f"{r.id}": [r.objs[0] if len(r.objs) == 1 else len(r.objs), r.pool] for r in s.rules}
    # ---------- 날짜순 재현 ----------
    def replay(s, store_ids, keep=6, start=120):
        """과거의 하루하루를 그날까지의 자료만으로 다시 살아 본 결과. 실전 기록과 섞지 않는다"""
        R, full = [], {}
        for r in s.rules:
            if getattr(r, "link", 0): continue                   # 같은 기간에서 찾아낸 관계라 재현 성적을 내지 않는다
            c = s.calc(r); z = s.W.m[r.mk]; T = z["T"]; rows = []; a, b = np.where(r.fire[start:max(start, T - r.h)]); a = a + start
            for t, j in zip(a.tolist(), b.tolist()):
                y = c.y[t, j]; f = c.first(t, j)
                if not np.isfinite(y): rows.append([z["days"][t], r.objs[j], f["view"], f["val"], None, None, None, None, None]); continue
                u = un = None
                if r.h >= 5 and f["val"] is not None:
                    k = 3; P = c.P; ro = (P[t + k, j] / P[t, j] - 1) * 100; rb = (c.B[t + k] / c.B[t] - 1) * 100 if c.B is not None else 0
                    if np.isfinite(ro): g = c.later(t, t + k, j, ro, rb); u, un = g["val"], g["base"] and r2(g["base"]["med"])
                rows.append([z["days"][t], r.objs[j], f["view"], f["val"], f["base"] and f["base"]["med"], r2(y), int(c.yes(y)), u, un])
            R.append(dict(id=r.id, ver=r.ver, name=r.name, mk=r.mk, grp=r.grp, h=r.h, u="%" if r.metric == "dir" else "%p", rows=rows if not getattr(r, "heavy", 0) else rows[-60:], stat=stats(rows), half=[stats(rows[:len(rows) // 2]), stats(rows[len(rows) // 2:])]))
            pick = rows[-keep:] if not getattr(r, "disc", None) else rows
            for x in pick if not getattr(r, "heavy", 0) else rows[-2:]: h = s.relive(r, r.objs.index(x[1]), z["ix"][x[0]]); full[h["id"]] = h
        return R, full
    def relive(s, r, j, t):
        """신호 한 건을 등록부터 만기까지 하루씩 다시 진행한다"""
        z = s.W.m[r.mk]; stamp = lambda k: int(D.datetime.fromisoformat(z["days"][k] + "T17:10:00+09:00").timestamp()); keep = s.now; h = s.make(r, j, t, "replay", stamp(t)); lv, s.live = s.live, {}
        try:
            for k in range(t + 1, min(z["T"] - 1, t + r.h) + 1):
                s.now = D.datetime.fromtimestamp(stamp(k), KST); s.step(h, k)
        finally: s.now, s.live = keep, lv
        return h
def stats(rows):
    """[날짜, 대상, 전망, 수치, 평소, 결과, 질문대로?, 3일 뒤 전망, 같은 시점의 평소 전망]"""
    v = [x for x in rows if x[5] is not None]; p = [x for x in v if x[2]]; m = [x for x in v if x[3] is not None and x[4] is not None]; u = [x for x in v if x[7] is not None and x[8] is not None and x[3] is not None]; hit = lambda x: (x[2] == "yes") == bool(x[6]); av = lambda q: r2(np.mean(q)) if q else None
    return dict(all=len(rows), judged=len(v), na=len(rows) - len(v), hold=len(v) - len(p), call=len(p), hit=sum(map(hit, p)), upok=sum(1 for x in p if x[2] == "yes" and hit(x)), upno=sum(1 for x in p if x[2] == "yes" and not hit(x)), dnok=sum(1 for x in p if x[2] == "no" and hit(x)), dnno=sum(1 for x in p if x[2] == "no" and not hit(x)), yes=sum(1 for x in v if x[6]), med=r2(np.median([x[5] for x in v])) if v else None, mae=av([abs(x[5] - x[3]) for x in m]), mae0=av([abs(x[5] - x[4]) for x in m]), nm=len(m),
                u0=av([abs(x[5] - x[3]) for x in u]), u3=av([abs(x[5] - x[7]) for x in u]), un=av([abs(x[5] - x[8]) for x in u]), nu=len(u))
