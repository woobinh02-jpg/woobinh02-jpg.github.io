"""자동 가설의 규칙 모음. 규칙마다 신호 조건·검증 질문·기한·판정 기준·무효화 조건을 미리 정하고 판 번호를 붙인다.
조건을 바꾸면 ver 를 올린다. 이미 등록한 가설은 등록할 때의 판으로 끝까지 판정한다. 모든 신호는 그날 마감 때 알 수 있던 값만 쓴다."""
import numpy as np
from .world import BM, lag, ret
CFG = dict(min_ind=8, min_side=.55, cover=.8, drop=10.0); BASE = dict(CFG)      # 최소 독립 사례, 한쪽 비율, 자료 충족률, 참여 감소폭(%p)
SEMI = ("반도체", "정보기술"); SKIP = ("스팩", "기타금융")
def once(x):
    """조건이 켜진 첫날만. 꺼졌다가 다시 켜지면 새 사건으로 본다"""
    x = np.asarray(x, bool); o = x.copy(); o[1:] &= ~x[:-1]; o[0] = False; return o
def col(a, n): return np.repeat(np.asarray(a)[:, None], n, 1)
class Rule:
    ver = "1.0"; pool = "own"; op = ">"; thr = 0.0; bench = None; metric = "rel"; second = None; prem = (); note = ""; cap = None
    def __init__(s, **k): s.__dict__.update(k)
    def crit(s, W, o):
        n, b = W.name(o, s.mk), W.name(s.bench, s.mk) if s.bench else ""
        if s.metric == "line": return "다음 거래일 종가가 돌파 기준선 이상이면 확인, 아래면 불일치"
        x = f"신호일 종가부터 {s.h}거래일 뒤 종가까지 {n}의 누적수익률"
        return x + (f"에서 {b}의 누적수익률을 뺀 값이 0%p {'초과면 확인, 0%p 이하면' if s.op == '>' else '미만이면 확인, 0%p 이상이면'} 불일치" if s.bench else f"이 0%{'를 넘으면 확인, 0% 이하면' if s.op == '>' else '보다 낮으면 확인, 0% 이상이면'} 불일치")
def ex(W, mk, ids, n): return ret(W.panel(ids, mk), n) - ret(W.px(BM[mk], mk), n)[:, None]
def secs(W, mk): z = W.m[mk]; return [f"sec:{mk}:{n}" for k, n in enumerate(z["secs"]) if n not in SKIP and z["sn"][-1, k] >= 8]
def secix(W, mk, ids): return [W.m[mk]["sx"][i.split(":", 2)[2]] for i in ids]
def part(W, mk, ids, n=5):
    """섹터 안에서 n거래일 동안 지수를 이긴 종목의 비율(%)"""
    def f():
        z = W.m[mk]; r = ret(z["C"].astype(float), n) - ret(W.px(BM[mk], mk), n)[:, None]; o = np.full((z["T"], len(z["secs"])), np.nan)
        for k in range(len(z["secs"])):
            q = r[:, z["sec"] == k]; m = np.sum(np.isfinite(q), 1); o[:, k] = np.where(m >= 5, np.nansum(q > 0, 1) / np.maximum(m, 1) * 100, np.nan)
        return o
    return W.memo(("part", mk, n), f)[:, secix(W, mk, ids)]
def above(W, b):
    """20일 이동평균 위에 있는 종목의 비율. 5거래일 전과 오늘 모두 계산할 수 있는 같은 종목끼리 견준다 → (비율, 5일 변화, 종목 수, 전체)"""
    def f():
        mk, c = W.board(b); C = W.m[mk]["C"][:, c].astype(float); T = len(C); ma = np.full(C.shape, np.nan); bad = np.isnan(C); cs = np.cumsum(np.where(bad, 0, C), 0); cn = np.cumsum(bad, 0); ma[19:] = (cs[19:] - np.vstack([np.zeros((1, C.shape[1])), cs[:-20]])) / 20
        ma[19:][(cn[19:] - np.vstack([np.zeros((1, C.shape[1]), int), cn[:-20]])) > 0] = np.nan; ok = np.isfinite(ma); up = C > ma; both = ok & np.vstack([np.zeros((5, C.shape[1]), bool), ok[:-5]]); n = both.sum(1); up0 = np.vstack([np.zeros((5, C.shape[1]), bool), up[:-5]])
        a = np.where(n >= 100, (up & both).sum(1) / np.maximum(n, 1) * 100, np.nan); p = np.where(n >= 100, (up0 & both).sum(1) / np.maximum(n, 1) * 100, np.nan); return a, a - p, n, np.full(T, C.shape[1])
    return W.memo(("above", b), f)
def rv(W, i, mk, n): r = np.append(np.nan, np.diff(np.log(W.px(i, mk)))); return W.memo(("rv", i, mk, n), lambda: np.array([np.std(r[t - n + 1:t + 1], ddof=1) * 252 ** .5 * 100 if t >= n else np.nan for t in range(len(r))]))
def ev(k, t, u, sg, a, th=0., src=""): return dict(k=k, t=t, u=u, sg=sg, a=a, th=th, src=src)
def macro_ev(W, mk, n, drop=()):
    """동행 지표: 관찰만 한다(전망 계산에는 넣지 않음)"""
    o = []
    for i, t, sg, dif in (("KRW=X", "원달러 환율 5일 변화", -1, 0), ("HG=F", "구리 5일 변화", 1, 0), ("^SOX", "미국 반도체지수 5일 변화", 1, 0), ("UST10Y", "미국 10년 금리 5일 변화", -1, 1)):
        if i in W.S and i not in drop: a = W.align(i, mk); o.append(ev(i, t, "bp" if dif else "%", sg, col((a - lag(a, 5)) * 100 if dif else ret(a, 5), n), 3 if dif else .5, i))
    return o
def sec_lead(W, mk):
    ids = secs(W, mk); n = len(ids); z = W.m[mk]; k = secix(W, mk, ids); x5 = ex(W, mk, ids, 5); sh = z["share"][:, k] * (100 if np.nanmax(z["share"]) <= 1.5 else 1); up = sh - lag(sh, 5); f = (x5 > 0) & (lag(x5, 1) <= 0) & (up > 0)
    return Rule(id=f"lead-{mk}", name="섹터 주도력 확산", grp="섹터", mk=mk, h=5, bench=BM[mk], objs=ids, fire=f, second="breadth",
        q=lambda o: f"{o} 섹터가 앞으로 5거래일 동안 {W.name(BM[mk], mk)}보다 더 오를까?", trig="5거래일 시장 대비 초과수익률이 어제는 0%p 이하였는데 오늘 0%p를 넘었고, 거래대금 비중도 5거래일 전보다 커진 첫날",
        obs=[("5일 시장 대비", "%p", x5), ("5일 거래대금 비중 변화", "%p", up)], feat=[("20일 시장 대비", ex(W, mk, ids, 20)), ("거래대금 비중 변화", up), ("지수 20일 변동성", col(rv(W, BM[mk], mk, 20), n)), ("지수 20일 수익률", col(ret(W.px(BM[mk], mk), 20), n))],
        evid=[ev("part", "시장을 이긴 구성 종목 비율(5일)", "%", 1, part(W, mk, ids) - 50, 0, "part"), ev("share", "거래대금 비중 5일 변화", "%p", 1, up, 0), ev("x20", "20일 시장 대비", "%p", 1, ex(W, mk, ids, 20), 0)] + macro_ev(W, mk, n),
        why="며칠 뒤처지던 섹터가 시장을 앞지르고 거래도 함께 몰리면, 새 재료를 여러 투자자가 확인하기 시작했을 수 있습니다.", anti="대형 종목 한두 개나 하루짜리 재료가 바스켓을 끌어올렸다면 며칠 안에 되돌려질 수 있습니다.",
        see="시장을 이긴 구성 종목 비율이 절반을 넘는지", inv="신호가 나온 5거래일의 상승분을 모두 되돌리면(신호일 이후 시장 대비 손실이 신호 때의 5일 초과수익보다 커지면) 무효", bad=lambda t0, t, j, y: y < -abs(x5[t0, j]))
def breadth(W, b):
    mk, c = W.board(b); i = {"KOSPI": "^KS11", "KOSDAQ": "^KQ11", "SPX": "^GSPC"}[b]; P = W.px(i, mk); a, d, n, N = above(W, b); r5 = ret(P, 5); f = once((r5 > 0) & (d <= -CFG["drop"])); v = W.m[mk]["val"][:, c]; top = np.sort(v, 1)[:, -10:].sum(1) / np.maximum(v.sum(1), 1) * 100; e = W.px("ew:" + b, mk)
    return Rule(id=f"narrow-{b}", ver="1.0" if CFG["drop"] == 10 else f"1.0-{CFG['drop']:g}p", name="지수와 참여의 엇갈림", grp="시장", mk=mk, h=5, bench=i, op="<", objs=["ew:" + b], fire=col(f, 1), disc="market",
        q=lambda o: f"{W.name(i, mk)}는 오르는데 참여 종목은 줄었습니다. 앞으로 5거래일 동안 {o}이 지수를 밑돌까?", trig=f"지수 5거래일 수익률이 플러스인데, 20일선 위 종목 비율이 5거래일 전보다 {CFG['drop']:g}%p 이상 줄어든 첫날(조정할 수 있는 초기 가정)",
        obs=[("지수 5일 수익률", "%", col(r5, 1)), ("20일선 위 종목 비율", "%", col(a, 1)), ("5일 전 대비", "%p", col(d, 1)), ("비교 가능 종목", "개", col(n, 1)), ("전체 종목", "개", col(N, 1))],
        feat=[("20일선 위 비율", col(a, 1)), ("지수 20일 수익률", col(ret(P, 20), 1)), ("지수 20일 변동성", col(rv(W, i, mk, 20), 1))],
        evid=[ev("a20", "20일선 위 종목 비율의 5일 변화", "%p", -1, col(d, 1), 1), ev("top", "거래대금 상위 10종목 비중의 5일 변화", "%p", 1, col(top - lag(top, 5), 1), .5), ev("ew", "동일가중의 5일 지수 대비", "%p", -1, col(ret(e, 5) - r5, 1), 0)],
        why="몇몇 큰 종목만 지수를 끌고 가면 나머지 종목은 이미 약해지고 있을 수 있습니다.", anti="소수 종목의 상승이 뒤늦게 다른 종목으로 번지면 동일가중이 지수를 따라잡습니다.", see="20일선 위 종목 비율이 다시 늘어나는지",
        inv="20일선 위 종목 비율이 신호 5거래일 전 수준을 되찾으면 전제가 사라진 것으로 봄", bad=lambda t0, t, j, y: a[t] >= a[t0] - d[t0], prem=("소수 대형주 쏠림",))
def first_day(W, mk):
    z = W.m[mk]; K = 100 if mk == "KR" else 60; J = [j for j in range(len(z["ids"])) if np.any(z["new"][:, j])]; ids = [z["ids"][j] for j in J]; f = z["new"][:, J] & (z["rank"][:, J] <= K); C = z["C"][:, J].astype(float); L = z["line"][:, J].astype(float); gap = (C / L - 1) * 100
    v = z["val"][:, J].astype(float); vr = v / np.maximum(W.memo(("v20", mk), lambda: np.vstack([np.full((20, z["val"].shape[1]), np.nan), np.array([z["val"][t - 20:t].mean(0) for t in range(20, z["T"])])]))[:, J], 1)
    return Rule(id=f"day2-{mk}", name="첫 발산 이튿날", grp="종목", mk=mk, h=1, metric="line", op=">=", objs=ids, fire=f, line=L, pool="rule", heavy=1, note=f"공식 순위 {K}위 안 종목의 첫 발산을 모두 등록합니다.",
        q=lambda o: f"{o}의 다음 거래일 종가가 돌파 기준선을 지킬까?", trig=f"공식 순위 {K}위 안 종목에서 첫 발산이 확정된 날", obs=[("기준선 대비", "%", gap), ("당일 등락", "%", ret(C, 1)), ("거래대금(20일 평균 대비)", "배", vr)],
        feat=[("기준선 대비", gap), ("당일 등락", ret(C, 1)), ("거래대금 배수", np.log(np.maximum(vr, .01)))], evid=[], why="돌파한 가격이 다음 날에도 지켜지면 단기 차익 매물을 소화했다고 볼 수 있습니다.", anti="기준선과 멀지 않으면 시장 전체의 하루 등락만으로도 깨집니다.",
        see="다음 거래일 종가와 기준선", inv="하루짜리 가설이라 중간 무효화 조건이 없음")
def sox_next(W):
    ids = ["sec:KR:반도체"]; x = W.next_us("^SOX"); s = W.next_us("^GSPC"); f = (x >= 2) & (x > s); kx = ex(W, "KR", ids, 5)
    return Rule(id="soxnext", name="미국 반도체 강세의 다음 날 전이", grp="해외 전이", mk="KR", h=1, bench="^KS11", objs=ids, fire=col(f, 1), overnight=1, q=lambda o: f"간밤 미국 반도체 강세가 오늘 한국 {o} 섹터로도 이어질까?",
        trig="한국 마감 뒤 끝난 미국장에서 필라델피아 반도체지수가 2% 이상 오르고 S&P 500보다 강했을 때", obs=[("필라델피아 반도체", "%", col(x, 1)), ("S&P 500", "%", col(s, 1))], feat=[("미국 반도체", col(x, 1)), ("한국 반도체 5일 시장 대비", kx)],
        evid=[ev("kx", "한국 반도체 5일 시장 대비", "%p", 1, kx, 0)], why="같은 전방 수요를 공유해 다음 날 국내 메모리·장비주에 기대가 옮겨 올 수 있습니다.", anti="국내 종목이 이미 먼저 올랐거나, 미국 상승이 국내와 무관한 개별 기업 때문일 수 있습니다.", see="한국 장 마감 때 반도체와 코스피의 차이", prem=("미국 반도체 투자",),
        inv="하루짜리 가설이라 중간 무효화 조건이 없음", note="한국 전일 종가부터 재므로 시초가에 이미 반영된 부분이 들어 있습니다.")
def new_top(W, mk):
    ids = secs(W, mk); n = len(ids); r = np.where(np.isfinite(a := ex(W, mk, ids, 20)), a, -99); top = r == r.max(1, keepdims=True); f = once(top); f[:21] = 0
    return Rule(id=f"newtop-{mk}", name="주도 섹터 교체", grp="섹터", mk=mk, h=20, bench=BM[mk], objs=ids, fire=f, pool="rule", second="breadth", q=lambda o: f"새로 1위에 오른 {o} 섹터가 앞으로 20거래일도 시장을 앞설까?", trig="20거래일 시장 대비 수익률이 처음으로 전체 섹터 1위가 된 날",
        obs=[("20일 시장 대비", "%p", a)], feat=[("20일 시장 대비", a), ("5일 시장 대비", ex(W, mk, ids, 5)), ("지수 20일 변동성", col(rv(W, BM[mk], mk, 20), n))], evid=[ev("part", "시장을 이긴 구성 종목 비율(5일)", "%", 1, part(W, mk, ids) - 50, 0, "part"), ev("x5", "5일 시장 대비", "%p", 1, ex(W, mk, ids, 5), 0)] + macro_ev(W, mk, n),
        why="실적 상향과 추종 매수가 이어지면 강세가 한동안 계속될 수 있습니다.", anti="1위에 오른 때는 이미 많이 오른 뒤라 되돌림이 나오기도 쉽습니다.", see="5일 시장 대비가 마이너스로 바뀌는지", inv="신호일 이후 시장 대비 손실이 10%p를 넘으면 무효", bad=lambda t0, t, j, y: y < -10)
def bottom(W, mk):
    ids = secs(W, mk); n = len(ids); r = np.where(np.isfinite(a := ex(W, mk, ids, 20)), a, 99); f = once(r == r.min(1, keepdims=True)); f[:21] = 0
    return Rule(id=f"bottom-{mk}", name="최약 섹터 반등", grp="섹터", mk=mk, h=10, bench=BM[mk], objs=ids, fire=f, pool="rule", q=lambda o: f"가장 약했던 {o} 섹터가 앞으로 10거래일 동안 시장을 앞설까?", trig="20거래일 시장 대비 수익률이 전체 섹터 꼴찌로 내려간 날", obs=[("20일 시장 대비", "%p", a)],
        feat=[("20일 시장 대비", a), ("5일 시장 대비", ex(W, mk, ids, 5)), ("지수 20일 변동성", col(rv(W, BM[mk], mk, 20), n))], evid=[ev("part", "시장을 이긴 구성 종목 비율(5일)", "%", 1, part(W, mk, ids) - 50, 0, "part"), ev("x5", "5일 시장 대비", "%p", 1, ex(W, mk, ids, 5), 0)],
        why="과하게 팔린 뒤에는 되돌림이 나올 수 있습니다.", anti="이익 전망이 실제로 나빠지는 중이라면 싸 보여도 계속 내립니다.", see="시장을 이긴 구성 종목이 늘어나는지", inv="신호일 이후 시장 대비 손실이 7%p를 넘으면 무효", bad=lambda t0, t, j, y: y < -7)
def vol_jump(W, i, mk):
    a, b = rv(W, i, mk, 5), rv(W, i, mk, 60); f = once(a >= 1.8 * b); P = W.px(i, mk)
    return Rule(id=f"volup-{mk}", name="변동성 급등 뒤의 지수", grp="시장", mk=mk, h=10, metric="dir", objs=[i], fire=col(f, 1), q=lambda o: f"변동성이 급등한 {o}가 10거래일 뒤 지금보다 높을까?", trig="5일 실현변동성이 60일 실현변동성의 1.8배 이상으로 처음 커진 날", obs=[("5일 실현변동성", "%", col(a, 1)), ("60일 실현변동성", "%", col(b, 1))],
        feat=[("5일 수익률", col(ret(P, 5), 1)), ("20일 수익률", col(ret(P, 20), 1)), ("변동성 비율", col(a / b, 1))], evid=[ev("rv", "5일 실현변동성의 5일 변화", "%p", -1, col(a - lag(a, 5), 1), 1)] + macro_ev(W, mk, 1), why="투매가 몰린 뒤에는 매물이 정리되며 되돌림이 나오기도 합니다.", anti="변동성이 커진 이유가 풀리지 않으면 하락이 더 이어질 수 있습니다.",
        see="5일 실현변동성이 줄어드는지", inv="지수가 신호일보다 8% 넘게 더 내리면 무효", bad=lambda t0, t, j, y: y < -8)
def spread(W):
    """선도주에서 후발주로: 섹터 안 상위 종목이 앞서간 뒤 나머지가 따라오는가"""
    mk = "KR"; ids = secs(W, mk); z = W.m[mk]; x5 = ex(W, mk, ids, 5); p = part(W, mk, ids); f = once((x5 >= 3) & (p < 40)); n = len(ids)
    return Rule(id="follow-KR", name="소수 종목이 끈 섹터의 확산", grp="섹터", mk=mk, h=10, bench=BM[mk], objs=ids, fire=f, pool="rule", second="breadth", q=lambda o: f"일부 종목만 끌어올린 {o} 섹터가 10거래일 뒤에도 시장을 앞설까?", trig="5일 시장 대비 3%p 이상 올랐는데 시장을 이긴 구성 종목은 40%가 안 되는 첫날", obs=[("5일 시장 대비", "%p", x5), ("시장을 이긴 종목 비율", "%", p)],
        feat=[("5일 시장 대비", x5), ("시장을 이긴 종목 비율", p), ("20일 시장 대비", ex(W, mk, ids, 20))], evid=[ev("part", "시장을 이긴 구성 종목 비율(5일)", "%", 1, p - 50, 0, "part"), ev("x5", "5일 시장 대비", "%p", 1, x5, 0)] + macro_ev(W, mk, n), why="선도주의 재료가 업종 전체의 이야기라면 후발주로 번지면서 섹터 강세가 이어집니다.", anti="그 종목만의 재료였다면 섹터 전체로는 이어지지 않습니다.",
        see="시장을 이긴 구성 종목 비율이 50%를 넘는지", inv="신호일 이후 시장 대비 손실이 5%p를 넘으면 무효", bad=lambda t0, t, j, y: y < -5)
# 거시·해외 지표 가설: (id, 질문, 이유, 반대, 대상, 비교, 기간, 방향, 지표, 지표기간, 부등호, 문턱, bp여부, 공통 전제, 다음에 볼 것)
MAC = [("rate-reit", "금리가 오른 뒤 미국 부동산주가 시장보다 약할까?", "장기금리 상승은 리츠의 조달비용과 할인율을 함께 높입니다.", "성장 기대로 오른 금리라면 임대료 기대가 함께 오릅니다.", "XLRE", "SPY", 10, "<", "UST10Y", 20, 1, .15, 1, "미국 금리", "미국 10년 금리"),
 ("rate-tech", "실질금리가 오른 뒤 미국 기술주가 시장보다 약할까?", "먼 미래 이익의 비중이 큰 업종일수록 실질 할인율에 민감합니다.", "이익 추정치가 더 빨리 오르면 금리 부담을 덮습니다.", "XLK", "SPY", 10, "<", "TIPS10Y", 20, 1, .10, 1, "미국 금리", "물가연동국채 10년 금리"),
 ("rate-krbank", "미국 금리가 오른 뒤 한국 은행주가 시장보다 강할까?", "시장금리가 따라 오르면 은행의 순이자마진 기대가 커집니다.", "경기와 연체 걱정이 함께 커지면 은행주도 약해집니다.", "091170.KS", "^KS11", 10, ">", "UST10Y", 20, 1, .15, 1, "미국 금리", "미국 10년 금리"),
 ("rate-krbio", "미국 금리가 오른 뒤 한국 바이오가 시장보다 약할까?", "이익이 먼 미래에 있는 바이오는 할인율 상승에 취약합니다.", "임상·기술수출 같은 개별 재료가 금리보다 크게 작용할 수 있습니다.", "244580.KS", "^KS11", 10, "<", "UST10Y", 20, 1, .15, 1, "미국 금리", "미국 10년 금리"),
 ("sox-krsemi", "미국 반도체가 급등한 뒤 한국 반도체가 시장을 앞설까?", "메모리·장비 수요 기대가 국내로 옮겨 올 수 있습니다.", "국내 종목이 먼저 올랐다면 뒤늦은 상승 여력은 작습니다.", "sec:KR:반도체", "^KS11", 5, ">", "^SOX", 5, 1, 4, 0, "미국 반도체 투자", "필라델피아 반도체지수"),
 ("sox-krsemi-dn", "미국 반도체가 급락한 뒤 한국 반도체가 시장보다 약할까?", "같은 전방 수요를 공유해 하락도 옮겨 올 수 있습니다.", "코스피에서 반도체 비중이 커서 지수도 함께 내리면 차이가 작습니다.", "sec:KR:반도체", "^KS11", 5, "<", "^SOX", 5, -1, 4, 0, "미국 반도체 투자", "필라델피아 반도체지수"),
 ("nvda-hynix", "엔비디아가 급등한 뒤 SK하이닉스가 코스피보다 강할까?", "HBM 수요 기대를 공유합니다.", "엔비디아만의 재료였다면 이어지지 않습니다.", "000660.KS", "^KS11", 5, ">", "NVDA", 5, 1, 5, 0, "미국 반도체 투자", "엔비디아 주가"),
 ("krw-kospi", "원화가 강해진 뒤 코스피가 오를까?", "환차익 기대가 외국인 매수를 끌어들일 수 있습니다.", "수출 대형주의 원화 환산 이익은 줄어듭니다.", "^KS11", None, 10, ">", "KRW=X", 20, -1, 1, 0, "원달러 환율", "원달러 환율"),
 ("krw-auto", "원화가 약해진 뒤 한국 자동차가 시장보다 강할까?", "수출 비중이 높아 원화 약세가 이익 추정치를 끌어올립니다.", "관세·수요 둔화가 환율 효과를 덮을 수 있습니다.", "sec:KR:자동차", "^KS11", 10, ">", "KRW=X", 20, 1, 1, 0, "원달러 환율", "원달러 환율"),
 ("dxy-gold", "달러가 강해진 뒤 금이 내릴까?", "달러로 표시되는 금은 달러 강세에서 부담이 커집니다.", "불안 때문에 달러와 금이 함께 오르기도 합니다.", "GC=F", None, 10, "<", "DX-Y.NYB", 20, 1, 1, 0, "달러", "달러인덱스"),
 ("oil-xle", "유가가 오른 뒤 미국 에너지주가 시장보다 강할까?", "유가 상승이 생산기업의 현금흐름으로 이어집니다.", "일시적 공급 차질이라면 주가는 따라가지 않습니다.", "XLE", "SPY", 10, ">", "CL=F", 20, 1, 5, 0, "유가", "WTI 유가"),
 ("oil-xle-dn", "유가가 내린 뒤 미국 에너지주가 시장보다 약할까?", "유가 하락은 이익 추정치 하향으로 이어집니다.", "주가가 유가보다 먼저 내렸다면 추가 하락은 작습니다.", "XLE", "SPY", 10, "<", "CL=F", 20, -1, 5, 0, "유가", "WTI 유가"),
 ("cu-fcx", "구리가 오른 뒤 프리포트 맥모란이 시장보다 강할까?", "구리 가격에 대한 이익 민감도가 큽니다.", "광산 가동 차질 같은 회사 사정이 가격 효과를 덮을 수 있습니다.", "FCX", "SPY", 10, ">", "HG=F", 20, 1, 4, 0, "구리", "구리 가격과 재고"),
 ("cu-power", "구리가 오른 뒤 한국 AI 전력설비가 시장보다 강할까?", "전선·변압기 수요가 늘어 구리도 함께 오르는 국면일 수 있습니다.", "원재료비만 오르면 마진이 줄어 오히려 약해질 수 있습니다.", "sec:KR:AI 전력설비", "^KS11", 10, ">", "HG=F", 20, 1, 4, 0, "구리", "구리 가격, 전력기기 수주 공시"),
 ("vix-spx", "공포지수가 급등한 뒤 S&P 500이 반등할까?", "변동성 급등은 단기 투매의 정점과 겹치는 일이 많습니다.", "신용 문제로 번지면 하락이 길어집니다.", "^GSPC", None, 10, ">", "^VIX", 5, 1, 25, 0, "위험 회피", "VIX, 하이일드 스프레드"),
 ("ks-dip", "코스피가 급락한 뒤 2주 안에 되돌릴까?", "반대매매와 투매가 정리되면 기술적 반등이 나올 수 있습니다.", "하락 원인이 남아 있으면 되돌림이 짧습니다.", "^KS11", None, 10, ">", "^KS11", 5, -1, 4, 0, "위험 회피", "20일선 위 종목 비율"),
 ("jpy-nk", "엔화가 약해진 뒤 닛케이가 오를까?", "수출 대형주의 이익이 엔화 약세에서 늘어납니다.", "개입 경계나 금리 인상 기대가 커지면 반대로 움직입니다.", "^N225", None, 10, ">", "JPY=X", 20, 1, 1.5, 0, "엔달러 환율", "엔달러 환율")]
def macro(W):
    o = []
    for id, q, why, anti, tg, b, h, op, sg, n, d, th, bp, prem, see in MAC:
        mk = "KR" if tg.startswith("sec:KR") or tg.endswith(".KS") or tg in ("^KS11", "^N225") else "US"
        if mk not in W.m or sg not in W.S or not np.isfinite(W.px(tg, mk)[-1]): continue
        a = W.align(sg, mk) if sg != tg else W.px(tg, mk); x = (a - lag(a, n)) if bp else ret(a, n); f = once(x * d >= th); x = x * (100 if bp else 1); u = "bp" if bp else "%"; P = W.px(tg, mk); th2 = th * (100 if bp else 1); s = W.name(sg, mk)
        o.append(Rule(id=id, name=s + " 변화의 영향", grp="매크로", mk=mk, h=h, metric="rel" if b else "dir", bench=b, op=op, objs=[tg], fire=col(f, 1), q=lambda _, q=q: q, trig=f"{s}의 {n}거래일 변화가 처음으로 {d * th2:+g}{u}를 {'넘은' if d > 0 else '밑돈'} 날", obs=[(f"{s} {n}일 변화", u, col(x, 1))], prem=(prem,),
            feat=[(f"{s} {n}일 변화", col(x, 1)), ("대상 20일 수익률", col(ret(P, 20), 1)), ("지수 20일 변동성", col(rv(W, BM[mk], mk, 20), 1))], evid=[ev(sg, f"{s} {n}일 변화(신호가 유지되는지)", u, d, col(x, 1), th2 * .5, sg), ev("t5", "대상의 5일 수익률" + (" (비교 대상 대비)" if b else ""), "%p" if b else "%", 1 if op == ">" else -1, col(ret(P, 5) - (ret(W.px(b, mk), 5) if b else 0), 1), .3)],
            why=why, anti=anti, see=see, inv=f"{s}의 {n}거래일 변화가 반대 부호로 바뀌면 전제가 사라진 것으로 봄", bad=lambda t0, t, j, y, x=x, d=d: x[t] * d < 0))
    return o
def risk_gap(W):
    """변동성은 잠잠한데 신용 쪽 긴장은 커질 때"""
    if "ofr:Credit" not in W.S or "^VIX" not in W.S or "US" not in W.m: return []
    v, c = W.align("^VIX", "US"), W.align("ofr:Credit", "US"); dv, dc = ret(v, 20), c - lag(c, 20); P = W.px("^GSPC", "US")
    return [Rule(id="riskgap", name="변동성과 신용위험의 엇갈림", grp="시장", mk="US", h=10, metric="dir", op="<", objs=["^GSPC"], fire=col(once((dv <= 0) & (dc >= .1)), 1), disc="market", prem=("위험 회피",), q=lambda o: "주가 변동성은 줄었는데 신용 긴장은 커졌습니다. 10거래일 뒤 S&P 500이 지금보다 낮을까?", trig="VIX는 20거래일 전보다 낮은데 OFR 신용 스트레스는 0.1 이상 높아진 첫날(신용 지수는 이틀 늦게 나온 값을 씀)", obs=[("VIX 20일 변화", "%", col(dv, 1)), ("신용 스트레스 20일 변화", "", col(dc, 1))],
        feat=[("VIX", col(v, 1)), ("신용 스트레스", col(c, 1)), ("S&P 500 20일 수익률", col(ret(P, 20), 1))], evid=[ev("credit", "신용 스트레스 5일 변화", "", 1, col(c - lag(c, 5), 1), .03), ev("vix", "VIX 5일 변화", "%", 1, col(ret(v, 5), 1), 3)], why="회사채 시장이 주식 시장보다 먼저 위험을 알아차리는 때가 있습니다.", anti="신용 지수의 작은 움직임은 발행 물량 같은 기술적 요인일 수 있습니다.", see="신용 스트레스가 계속 오르는지", inv="신용 스트레스가 20일 전 수준으로 돌아오면 전제가 사라진 것으로 봄", bad=lambda t0, t, j, y: dc[t] <= 0)]
def flow_div(W):
    """가격과 실제 수급의 엇갈림. 증권사에서 받은 실제 순매수가 있을 때만(개인용) 만든다"""
    F = W.ctx.get("flow")
    if not F: return []
    z = W.m["KR"]; ids = secs(W, "KR"); k = secix(W, "KR", ids); net = np.full((z["T"], len(z["secs"])), np.nan); cov = np.zeros((z["T"], len(z["secs"])))
    for c, rows in F.items():
        j = z["col"].get(c)
        if j is None or z["sec"][j] < 0: continue
        for d, v in rows.items():
            t = z["ix"].get(d)
            if t is not None and v is not None: q = z["sec"][j]; net[t, q] = np.nan_to_num(net[t, q]) + v; cov[t, q] += 1
    n5 = sum(lag(net, i) if i else net for i in range(5))[:, k]; c5 = np.min([lag(cov, i) if i else cov for i in range(5)], 0)[:, k]; tot = z["sn"][:, k]; ok = c5 >= CFG["cover"] * tot; x5 = ex(W, "KR", ids, 5); f = once(ok & (x5 >= 2) & (n5 < 0)); n5 = np.where(ok, n5 / 1e8, np.nan)
    return [Rule(id="flowdiv-KR", name="가격과 실제 수급의 엇갈림", grp="수급", mk="KR", h=5, bench="^KS11", op="<", objs=ids, fire=f, pool="rule", q=lambda o: f"외국인과 기관이 팔았는데도 오른 {o} 섹터가 앞으로 5거래일은 시장에 뒤처질까?", trig="5일 시장 대비 2%p 이상 올랐는데 같은 기간 외국인·기관 합계가 순매도인 첫날", obs=[("5일 시장 대비", "%p", x5), ("외국인·기관 5일 순매수", "억 원", n5)],
        feat=[("5일 시장 대비", x5), ("20일 시장 대비", ex(W, "KR", ids, 20))], evid=[ev("net", "외국인·기관 5일 순매수", "억 원", -1, n5, 0, "flow"), ev("part", "시장을 이긴 구성 종목 비율(5일)", "%", -1, part(W, "KR", ids) - 50, 0, "part")], why="큰손이 파는 동안 오른 가격은 개인 매수에 기댄 것이라 이어지기 어려울 수 있습니다.", anti="주체별 순매수는 지난 결과일 뿐이며, 며칠 뒤 매수로 돌아서기도 합니다.",
        see="외국인·기관의 순매수 전환", inv="외국인·기관 5일 합계가 순매수로 바뀌면 전제가 사라진 것으로 봄", bad=lambda t0, t, j, y: n5[t, j] > 0, prem=("외국인 수급",))]
def build(W):
    o = []
    for mk in W.m:
        if W.m[mk]["T"] > 130: o += [sec_lead(W, mk), new_top(W, mk), bottom(W, mk), first_day(W, mk), vol_jump(W, BM[mk], mk)]
    if "KR" in W.m: o += [breadth(W, "KOSPI"), breadth(W, "KOSDAQ"), spread(W)] if "^KQ11" in W.S else [breadth(W, "KOSPI"), spread(W)]
    if "KR" in W.m and "^SOX" in W.S and "반도체" in W.m["KR"]["sx"]: o.append(sox_next(W))
    if "US" in W.m: o.append(breadth(W, "SPX"))
    return o + macro(W) + risk_gap(W) + flow_div(W)
