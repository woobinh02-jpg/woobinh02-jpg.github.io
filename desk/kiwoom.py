"""키움 REST API 조회 전용 연결. ALLOWED 밖의 API(주문·계좌·잔고)는 부를 수 없다. 토큰은 메모리에만 두고 끝날 때 폐기한다."""
import datetime as D, json, os, re, ssl, time, urllib.error, urllib.request
HOST = os.getenv("THESIS_KIWOOM_TEST") if (os.getenv("THESIS_KIWOOM_TEST") or "").startswith("http://127.0.0.1:") else "https://api.kiwoom.com"      # 시험용 가짜 서버는 이 PC 안 주소만 허용
ALLOWED = {"au10001": "/oauth2/token", "au10002": "/oauth2/revoke", "ka10059": "/api/dostk/stkinfo", "ka10066": "/api/dostk/mrkcond", "ka10099": "/api/dostk/stkinfo", "ka10101": "/api/dostk/stkinfo", "ka20002": "/api/dostk/sect", "ka10051": "/api/dostk/sect", "ka90013": "/api/dostk/mrkcond", "ka10014": "/api/dostk/shsa", "ka20068": "/api/dostk/slb", "ka10013": "/api/dostk/stkinfo"}
KST = D.timezone(D.timedelta(hours=9))
F59 = dict(ind="ind_invsr", frg="frgnr_invsr", org="orgn", fin="fnnc_invt", ins="insrnc", trust="invtrt", etcf="etc_fnnc", bank="bank", pen="penfnd_etc", pef="samo_fund", natn="natn", corp="etc_corp", natfor="natfor")
F51 = dict(ind="ind_netprps", frg="frgnr_netprps", org="orgn_netprps", fin="sc_netprps", ins="insrnc_netprps", trust="invtrt_netprps", etcf="jnsinkm_netprps", bank="bank_netprps", pen="endw_netprps", pef="samo_fund_netprps", natn="natn_netprps", corp="etc_corp_netprps", natfor="native_trmt_frgnr_netprps")
class Stop(Exception):
    """사용자에게 그대로 보여 줄 안내. kind: auth 인증, ip IP, net 연결, busy 한도, api 그 밖"""
    def __init__(s, msg, kind="api"): super().__init__(msg); s.kind = kind
HELP = {8001: ("앱키나 시크릿키가 맞지 않습니다. 키움에서 다시 발급받아 등록하세요.", "auth"), 8002: ("앱키나 시크릿키가 맞지 않습니다. 키움에서 다시 발급받아 등록하세요.", "auth"), 8010: ("키움에 등록한 IP와 지금 인터넷의 IP가 다릅니다.", "ip"),
        8030: ("모의투자용 키로 보입니다. 실전투자용 키가 필요합니다.", "auth"), 8031: ("모의투자용 키로 보입니다. 실전투자용 키가 필요합니다.", "auth"), 8040: ("지정 단말기 인증에 실패했습니다. 키움에 등록한 IP를 확인하세요.", "ip"), 8050: ("지정 단말기 인증에 실패했습니다. 키움에 등록한 IP를 확인하세요.", "ip"), 1700: ("요청이 너무 잦습니다. 잠시 뒤 다시 하세요.", "busy")}
IP_HELP = " 와이파이·핫스팟·VPN이 바뀌면 IP도 바뀝니다. 키움 REST API 홈페이지의 IP 등록 메뉴에 지금 IP를 추가한 뒤 연결 테스트를 다시 누르세요. 저장된 과거 자료는 계속 볼 수 있습니다."
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(s, *a, **k): return None
def num(x):
    """'+61300', '-61779', '--335' 형태. 빈 값은 0이 아니라 None"""
    m = re.fullmatch(r"([+-]*)([\d,]+)(\.\d+)?", str("" if x is None else x).strip())
    if not m: return None
    v = float(m[2].replace(",", "") + (m[3] or "")); v = int(v) if v == int(v) else v
    return -v if "-" in m[1] else v
def bare(c): return re.sub(r"_(AL|NX)$", "", str(c or "").strip()).lstrip("A")
def base(r):
    c, d = num(r.get("cur_prc")), num(r.get("pred_pre")); return None if c is None or d is None else abs(c) - d
class Kiwoom:
    def __init__(s, appkey, secretkey, gap=.55):
        s._a, s._s, s._t = appkey, secretkey, None; s.last, s.gap, s.gap0, s.calls, s.next = {}, {}, gap if HOST.startswith("https") else 0, 0, None
        s._open = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context())).open
    def __repr__(s): return "<Kiwoom>"
    def _clean(s, t):
        for x in (s._a, s._s, s._t):
            if x: t = t.replace(x, "***")
        return t
    def _post(s, api, body, auth=True, cont=None):
        if api not in ALLOWED: raise Stop("허용하지 않은 기능입니다. 조회만 할 수 있습니다.")
        renewed = False; k = 0
        while True:
            h = {"Content-Type": "application/json;charset=UTF-8", "api-id": api, "User-Agent": "ThesisDeskLocal/1.0"}
            if auth: h["authorization"] = "Bearer " + (s._t or "")
            if cont: h.update({"cont-yn": "Y", "next-key": cont})
            g = s.gap.get(api, s.gap0); time.sleep(max(0, g - (time.monotonic() - s.last.get(api, 0)))); s.last[api] = time.monotonic(); s.next = None; s.calls += 1; http = 200      # 한도는 API 종류별로 센다
            try:
                with s._open(urllib.request.Request(HOST + ALLOWED[api], json.dumps(body).encode(), h, method="POST"), timeout=20) as r:
                    j = json.loads(r.read()); hd = getattr(r, "headers", None) or {}; s.next = hd.get("next-key") if hd.get("cont-yn") == "Y" else None
            except urllib.error.HTTPError as e:
                http = e.code
                try: j = json.loads(e.read())
                except Exception: j = {}
                if not isinstance(j, dict): j = {}
                if http != 429 and j.get("return_code") in (None, 0):
                    if http >= 500 and k < 3: k += 1; time.sleep(2 ** k); continue
                    raise Stop(f"키움 서버가 요청을 거절했습니다(HTTP {http}).", "net" if http >= 500 else "api") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
                if k < 3: k += 1; time.sleep(2 ** k); continue
                raise Stop("키움 서버에 연결하지 못했습니다. 인터넷 연결과 VPN·보안 프로그램을 확인하세요.", "net") from None
            except ValueError: raise Stop("키움 서버의 응답을 읽지 못했습니다. 점검 시간일 수 있으니 잠시 뒤 다시 하세요.", "net") from None
            code = int(j.get("return_code") or 0)
            if code == 0 and http != 429: return j
            s.next = None; msg = s._clean(str(j.get("return_msg", ""))); m = re.search(r"\[(\d{4})", msg); code = int(m[1]) if m and code not in HELP else code
            if http == 429 or code in (5, 1700, 1701, 1702):
                if k >= 6: raise Stop("키움의 호출 한도에 계속 걸립니다. 남은 종목은 다음 실행에서 이어 받습니다.", "busy")
                s.gap[api] = min(2.0, g * 1.3); k += 1; time.sleep(min(30, 1.5 ** k)); continue            # 한도에 걸리면 간격을 늘리고 기다린다
            if code in (8003, 8005, 8006, 8009, 8103) and auth and not renewed: renewed = True; s.login(); continue       # 토큰 만료: 한 번만 다시 받는다
            t, kind = HELP.get(code, ("", "api")); raise Stop(f"키움 응답: {msg} (코드 {code}) {t}".strip() + (IP_HELP if kind == "ip" else ""), kind)
    def login(s):
        j = s._post("au10001", dict(grant_type="client_credentials", appkey=s._a, secretkey=s._s), False); s._t = j.get("token")
        if not s._t: raise Stop("키움이 접근토큰을 주지 않았습니다. 잠시 뒤 다시 하세요.", "auth")
        return s
    def logout(s):
        if s._t:
            try: s._post("au10002", dict(appkey=s._a, secretkey=s._s, token=s._t), False)
            except Stop: pass
        s._t = None
    def pages(s, api, body, key, most=60):
        out, cont = [], None
        for _ in range(most):
            out += s._post(api, body, cont=cont).get(key) or []; cont = s.next
            if not cont: return out
        raise Stop(f"{api} 의 이어지는 쪽이 {most}쪽을 넘었습니다.")
    def flow(s, code, day):
        """종목별 투자자 순매수 100거래일. {날짜: {close, vol, a_*(백만원), q_*(주)}}  조회 시장은 KRX"""
        out = {}
        for z, tp in (("q", "2"), ("a", "1")):
            rows = s._post("ka10059", dict(dt=day, stk_cd=code, amt_qty_tp=tp, trde_tp="0", unit_tp="1")).get("stk_invsr_orgn") or []; rows = sorted((r for r in rows if re.fullmatch(r"\d{8}", str(r.get("dt", "")))), key=lambda r: r["dt"], reverse=True)
            for i, r in enumerate(rows):
                o = out.setdefault(r["dt"], {}); o |= {f"{z}_{k}": num(r.get(f)) for k, f in F59.items()}
                if z == "q": b = base(rows[i - 1]) if i else None; c = num(r.get("cur_prc")); o["close"] = b or (abs(c) if c is not None else None); o["vol"] = num(r.get("acc_trde_qty"))      # 지난 날의 종가는 다음 날의 '현재가 − 전일대비'가 공식값
        return {d: o for d, o in out.items() if "a_frg" in o and "q_frg" in o}
    def bulk(s):
        """전 종목의 최근 거래일 투자자별 순매수. 응답에 날짜가 없어, 쓰기 전에 표본을 flow() 와 맞춰 봐야 한다"""
        out = {}
        for mk in ("001", "101"):
            for z, tp in (("a", "1"), ("q", "2")):
                for r in s.pages("ka10066", dict(mrkt_tp=mk, amt_qty_tp=tp, trde_tp="0", stex_tp="1"), "opaf_invsr_trde", 200):
                    c = bare(r.get("stk_cd")); o = out.setdefault(c, {}); o |= {f"{z}_{k}": num(r.get(f)) for k, f in F59.items() if f in r}; v = num(r.get("cur_prc")); o["close"] = abs(v) if v is not None else None; o["vol"] = num(r.get("trde_qty"))
        return {c: o for c, o in out.items() if "a_frg" in o and "q_frg" in o}
    def prog(s, code, day):
        out, cont, L = {}, None, []
        for _ in range(4):                                       # 한 번에 20거래일쯤 온다. 60일 합계를 낼 만큼만 이어 받는다
            L += s._post("ka90013", dict(amt_qty_tp="1", stk_cd=code, date=day), cont=cont).get("stk_daly_prm_trde_trnsn") or []; cont = s.next
            if not cont or len(L) >= 65: break
        for r in L:
            if re.fullmatch(r"\d{8}", str(r.get("dt", ""))) and str(r.get("stex_tp", "KRX")).strip() in ("KRX", "통합", ""): out[r["dt"]] = (num(r.get("prm_netprps_amt")), num(r.get("prm_netprps_qty")))
        return out
    def sectors(s, mk, day):
        """업종별 투자자 순매수(억원). mk: 0 코스피, 1 코스닥"""
        return [dict(cd=bare(r.get("inds_cd")), nm=str(r.get("inds_nm", "")).strip(), **{f"a_{k}": num(r.get(f)) for k, f in F51.items()}) for r in s.pages("ka10051", dict(mrkt_tp=mk, amt_qty_tp="0", base_dt=day, stex_tp="1"), "inds_netprps")]
    def stocks(s):
        out = {}
        for tp, m in (("0", "KOSPI"), ("10", "KOSDAQ")):
            for r in s.pages("ka10099", dict(mrkt_tp=tp), "list", 200):
                c = bare(r.get("code"))
                if re.fullmatch(r"[0-9][0-9A-Z]{5}", c) and str(r.get("marketCode", tp)).strip() in ("", tp): out[c] = dict(code=c, name=str(r.get("name", "")).strip(), mk=m, state="|".join(x for x in (str(r.get("state", "")).strip(), str(r.get("auditInfo", "")).strip()) if x and x != "정상"), warn=str(r.get("orderWarning", "")).strip(), reg=str(r.get("regDay", "")).strip(), shares=num(r.get("listCount")), cls=str(r.get("companyClassName", "")).strip(), up=str(r.get("upName", "")).strip())
        return list(out.values())
    def members(s):
        """코스피200·코스닥150 구성 종목"""
        res = {}; cd = {"KOSPI200": ("2", "201")}
        for r in s._post("ka10101", dict(mrkt_tp="1")).get("list") or []:
            if re.sub(r"\s", "", str(r.get("name", ""))).upper() in ("코스닥150", "KOSDAQ150"): cd["KOSDAQ150"] = ("1", bare(r["code"]))
        for k, (tp, c) in cd.items(): res[k] = sorted({bare(r.get("stk_cd")) for r in s.pages("ka20002", dict(mrkt_tp=tp, inds_cd=c, stex_tp="1"), "inds_stkpc")})
        return res
def read_key(path):
    raw = path.read_bytes()[:4096]; t = ""
    for enc in ("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp949"):
        try: t = raw.decode(enc).strip().strip("\"'"); break
        except UnicodeError: pass
    if not re.fullmatch(r"[A-Za-z0-9_\-+/=.]{16,1000}", t): raise Stop("키 파일의 형식이 예상과 다릅니다. 키움에서 받은 원본 파일인지 확인하세요.")
    return t
def pick_pair(paths):
    """고른 파일 두 개를 이름으로 구분한다. 이름 전체를 정해 두지 않고 appkey / secretkey 가 들어 있는지만 본다"""
    a = [p for p in paths if "appkey" in p.name.lower()]; b = [p for p in paths if "secretkey" in p.name.lower()]
    if len(paths) != 2 or len(a) != 1 or len(b) != 1: raise Stop("이름에 appkey 가 들어간 파일 하나와 secretkey 가 들어간 파일 하나, 모두 두 개를 함께 고르세요.")
    return read_key(a[0]), read_key(b[0])
def from_vault(v):
    a, k = v.get("Kiwoom/appkey"), v.get("Kiwoom/secretkey")
    if not a or not k: raise Stop("키움 인증키가 아직 없습니다. 설정에서 '키움 연결'을 누르세요.", "none")
    return Kiwoom(a, k)
