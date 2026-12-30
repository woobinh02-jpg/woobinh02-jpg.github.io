"""시세 단계 판정. 날짜 순서대로 그날까지의 값만 쓴다. 한 번 내린 판정은 뒤의 결과로 바꾸지 않는다."""
import math
import numpy as np
from dataclasses import dataclass, field
NAMES = {-2: "판정 불가", -1: "관찰", 0: "상승 준비", 1: "첫 발산", 2: "이튿날 검증", 3: "상승 지속", 4: "첫 조정", 5: "재발산", 6: "과열", 7: "주도권 약화"}
PARAM = {
    "KR": dict(vr=2.0, close_pos=.6, keep=.5, wait=5, corr=5.0, corr_atr=2.0, redo_vr=1.2, redo_hold=5, hot_gap=25, hot_r20=50, near=5, box=15, weak_ma=3, weak_hold=10, jump=31),
    "US": dict(vr=2.0, close_pos=.6, keep=.5, wait=5, corr=5.0, corr_atr=2.0, redo_vr=1.2, redo_hold=5, hot_gap=15, hot_r20=30, near=5, box=10, weak_ma=3, weak_hold=10, jump=60),
}
nan = lambda x: x is None or math.isnan(x)
@dataclass
class Cycle:
    start: int; line: float; close: float; prev: float; span: int
    peak: float = 0; low: float = 0; fixed: float = 0; n_corr: int = 0; redo: int = 0; redo_at: int = -99; check: str = "wait"; weak_at: int = -1; below: int = 0; corr_at: int = -1
def run(o, h, l, c, v, bench, p):
    """각 입력은 같은 길이의 리스트(결측 NaN). 반환: 날짜별 dict(stage, note, 돌파 정보). 거래정지일은 판정하지 않고 앞 상태를 유지한다."""
    out = []; cy = None; idx = []          # idx: 유효 거래일의 위치
    g = [t for t in range(len(c)) if not (nan(c[t]) or nan(v[t]) or v[t] <= 0)]; A = lambda a: np.array([a[t] for t in g], float); C, H, L, V = map(A, (c, h, l, v))
    def win(a, n, fn, skip=0):          # k번째 값 = 직전 n개(오늘 포함, skip=1이면 오늘 제외). 뒤쪽 창만 쓰므로 미래 값이 섞이지 않는다
        o = np.full(len(a), np.nan)
        if len(a) >= n + skip: z = fn(np.lib.stride_tricks.sliding_window_view(a, n), axis=1); o[n - 1 + skip:] = z[:len(a) - n + 1 - skip]
        return o.tolist()
    pc = np.r_[np.nan, C[:-1]] if len(C) else C; TR = (np.fmax(H, pc) - np.fmin(L, pc)) / pc * 100
    H20, H60, BASE, MA20, MA60, ATR10, ATR20, ATR60, BH, BL = win(H, 20, np.max, 1), win(H, 60, np.max, 1), win(C * V, 20, np.mean, 1), win(C, 20, np.mean), win(C, 60, np.mean), win(TR, 10, np.mean), win(TR, 20, np.mean), win(TR, 60, np.mean), win(H, 20, np.max), win(L, 20, np.min)
    state = -2; note = "가격 이력 61일 미만"
    for t in range(len(c)):
        if nan(c[t]) or nan(v[t]) or v[t] <= 0:
            out.append(dict(stage=state, note="거래 없음, 앞 판정 유지" if idx else note, cy=_pub(cy, None, None), new=False, halt=True)); continue
        idx.append(t); k = len(idx) - 1; new = False
        if k < 61: out.append(dict(stage=-2, note=note, cy=None, new=False)); state = -2; continue
        prev = c[idx[k - 1]]; r = (c[t] / prev - 1) * 100; bp = bench[idx[k - 1]]; x1 = r - (bench[t] / bp - 1) * 100
        base = BASE[k]; vr = c[t] * v[t] / base if base > 0 else float("nan"); h20, h60, ma20, ma60, atr = H20[k], H60[k], MA20[k], MA60[k], ATR20[k]
        r20 = (c[t] / c[idx[k - 20]] - 1) * 100; pos = 1. if h[t] == l[t] and r > 0 else (c[t] - l[t]) / (h[t] - l[t]) if h[t] > l[t] else 0.
        if abs(r) > p["jump"]:                                   # 가격제한폭을 넘는 변동은 액면분할·감자 등으로 보고 판정을 새로 시작한다
            cy = None; state, note = -1, "하루 변동이 가격제한폭을 넘어 기업행동 가능성, 판정 초기화"; out.append(dict(stage=state, note=note, cy=None, new=False)); continue
        burst = c[t] > h20 and vr >= p["vr"] and x1 > 0 and pos >= p["close_pos"]
        if cy is None:
            if burst:
                line, span = (h60, 60) if c[t] > h60 else (h20, 20); cy = Cycle(k, line, c[t], prev, span, peak=c[t]); new = True
                state, note = 1, f"{span}일 고점 {line:,.6g} 돌파, 거래대금 {vr:.1f}배, 시장보다 {x1:+.1f}%p"
            else:
                rng = (BH[k] / BL[k] - 1) * 100; quiet = ATR10[k] < .8 * ATR60[k]
                if c[t] >= h60 * (1 - p["near"] / 100) and (rng <= p["box"] or quiet): state, note = 0, f"60일 고점까지 {(h60 / c[t] - 1) * 100:.1f}%, 20일 변동폭 {rng:.0f}%"
                else: state, note = -1, "뚜렷한 단계 없음"
        elif cy.check == "wait":
            n = k - cy.start; keep = (c[t] - cy.prev) / (cy.close - cy.prev) if cy.close > cy.prev else 0
            if c[t] < cy.line: state, note = 2, f"검증 실패: 종가가 돌파선 {cy.line:,.6g} 아래"; cy.check = "fail"
            elif (n == 1 and keep >= p["keep"]) or c[t] >= cy.close: state, note = 2, f"검증 통과: 돌파선 유지, 첫날 상승폭의 {keep * 100:.0f}% 유지" + (", 추가 신고가" if c[t] > cy.close else ""); cy.check = "pass"
            elif n >= p["wait"]: state, note = -1, f"{n}거래일 동안 통과·실패가 갈리지 않아 검증 종료"; cy.check = "none"
            else: state, note = 2, f"검증 대기: 돌파선은 지켰으나 첫날 상승폭의 {keep * 100:.0f}%만 유지"
            cy.peak = max(cy.peak, c[t])
        else:
            dd = (c[t] / cy.peak - 1) * 100; cy.below = cy.below + 1 if c[t] < ma20 else 0; lim = max(p["corr"], p["corr_atr"] * atr); hot = (c[t] / ma20 - 1) * 100 >= p["hot_gap"] and r20 >= p["hot_r20"]
            broke = c[t] < cy.line or cy.below >= p["weak_ma"]
            if state != 7 and broke: state, note = 7, (f"종가가 돌파선 {cy.line:,.6g} 아래" if c[t] < cy.line else f"20일선 아래에서 {cy.below}거래일"); cy.weak_at = k; cy.fixed = cy.peak
            elif state == 7:
                if c[t] > cy.fixed and vr >= p["redo_vr"]: cy.redo += 1; cy.redo_at = k; cy.peak = c[t]; state, note = 5, f"약화 뒤 전고점 재돌파, 거래대금 {vr:.1f}배"
                elif k - cy.weak_at >= p["weak_hold"] or c[t] < ma60: cy.weak_at = -1; cy.check = "end"; state, note = 7, "약화가 이어져 이번 추세 종료"
                else: note = f"약화 {k - cy.weak_at + 1}거래일째, 고점 대비 {dd:.1f}%"
            elif state == 4:
                cy.low = min(cy.low, c[t])
                if c[t] > cy.fixed:
                    cy.peak = c[t]
                    if vr >= p["redo_vr"]: cy.redo += 1; cy.redo_at = k; state, note = 5, f"조정 뒤 전고점 재돌파, 거래대금 {vr:.1f}배"
                    else: state, note = 3, f"전고점은 넘었으나 거래대금이 {vr:.1f}배에 그침"
                else: note = f"{'첫' if cy.n_corr == 1 else str(cy.n_corr) + '번째'} 조정, 고점 대비 {dd:.1f}%, 거래대금 {vr:.1f}배"
            elif dd <= -lim: cy.n_corr += 1; cy.corr_at = k if cy.n_corr == 1 else cy.corr_at; cy.fixed = cy.peak; cy.low = c[t]; state, note = 4, f"{'첫' if cy.n_corr == 1 else str(cy.n_corr) + '번째'} 조정 시작, 고점 대비 {dd:.1f}% (기준 −{lim:.1f}%)"
            else:
                cy.peak = max(cy.peak, c[t])
                if hot: state, note = 6, f"20일선보다 {(c[t] / ma20 - 1) * 100:.0f}% 위, 20일 {r20:+.0f}%"
                elif k - cy.redo_at < p["redo_hold"]: state, note = 5, f"재발산 {k - cy.redo_at + 1}거래일째"
                else: state, note = 3, "신고가 경신" if c[t] >= cy.peak else f"고점 대비 {dd:.1f}%, 추세 유지"
        out.append(dict(stage=state, note=note, cy=_pub(cy, k, c[t], idx), new=new, vr=vr))
        if cy and cy.check in ("fail", "none", "end"): cy = None       # 다음 거래일부터 새 돌파를 찾는다
    return out
def _pub(cy, k, c, idx=None):
    if cy is None: return None
    if k is None: return dict(at=None, line=cy.line, close=cy.close)
    return dict(at=idx[cy.start], days=k - cy.start, line=cy.line, close=cy.close, prev=cy.prev, span=cy.span, ret=(c / cy.close - 1) * 100, check=cy.check, n_corr=cy.n_corr, redo=cy.redo, peak=cy.peak, corr1=idx[cy.corr_at] if cy.corr_at >= 0 else None)
