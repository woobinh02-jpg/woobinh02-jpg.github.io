"""키움 응답 형식을 흉내 낸 시험용 서버(이 PC 안에서만). 값은 종목코드와 날짜로 정해지는 가짜이며 운영 화면에는 쓰지 않는다."""
import datetime as D, http.server, json, sys, threading, zlib
F59 = ["ind_invsr", "frgnr_invsr", "orgn", "fnnc_invt", "insrnc", "invtrt", "etc_fnnc", "bank", "penfnd_etc", "samo_fund", "natn", "etc_corp", "natfor"]
F51 = ["ind_netprps", "frgnr_netprps", "orgn_netprps", "sc_netprps", "insrnc_netprps", "invtrt_netprps", "bank_netprps", "jnsinkm_netprps", "endw_netprps", "etc_corp_netprps", "native_trmt_frgnr_netprps", "natn_netprps", "samo_fund_netprps"]
sg = lambda v: f"+{v}" if v > 0 else str(v)
class Fake:
    def __init__(s, last="20261230", codes=None, mode=""):
        s.mode, s.calls, s.log = mode, 0, []; s.codes = codes or [f"{i:06d}" for i in range(100000, 100000 + 60 * 10, 10)] + ["005930"]; d = D.datetime.strptime(last, "%Y%m%d"); s.days = []
        while len(s.days) < 130:
            if d.weekday() < 5: s.days.append(d.strftime("%Y%m%d"))
            d -= D.timedelta(days=1)
    def val(s, c, d):
        h = lambda k: zlib.crc32(f"{c}{d}{k}".encode()) % 20001 - 10000
        sub = [h(i) // 10 for i in range(7)]; org = sum(sub); frg = h("f"); corp, nat = h("c") // 50, h("n") // 100; ind = -(org + frg + corp + nat); return [ind, frg, org, *sub, corp, nat]
    def px(s, d): return 50000 + s.days.index(d) * 10
    def rows59(s, c, tp, dt):
        o = []
        for d in [x for x in s.days if x <= dt][:100]:
            q = [v * 1000 for v in s.val(c, d)]; p = s.px(d); i = s.days.index(d); v = [round(x * p / 1e6) for x in q] if tp == "1" else q
            o.append(dict(dt=d, cur_prc=sg(p), pred_pre=sg(p - s.px(s.days[i + 1])), flu_rt="+10", acc_trde_qty=str(9_000_000_00), **{k: sg(x) for k, x in zip(F59, v)}))
        return o
    def reply(s, api, b):
        s.calls += 1; s.log.append(api)
        if api == "au10001": return dict(return_code=3, return_msg="인증에 실패했습니다[8010:Token을 발급받은 IP와 서비스를 요청한 IP가 동일하지 않습니다]") if s.mode == "ip" else dict(return_code=0, token="T" * 40)
        if api == "au10002": return dict(return_code=0)
        if s.mode == "429" and s.calls % 7 == 0: return 429
        if s.mode == "die" and s.calls > 60: return 500
        if api == "ka10059": return dict(return_code=0, stk_invsr_orgn=s.rows59(b["stk_cd"], b["amt_qty_tp"], b["dt"]) if b["stk_cd"] in s.codes else [])
        if api == "ka10066":
            o = []
            for c in s.codes if b["mrkt_tp"] == "001" else []: r = s.rows59(c, b["amt_qty_tp"], s.days[1] if s.mode == "olddate" else s.days[0])[0]; o.append(dict(stk_cd=c + "_AL", cur_prc=r["cur_prc"], trde_qty=r["acc_trde_qty"], **{k: r[k] for k in F59[:-1]}))
            return dict(return_code=0, opaf_invsr_trde=o)
        if api == "ka90013": return dict(return_code=0, stk_daly_prm_trde_trnsn=[dict(dt=d, prm_netprps_amt=sg(s.val(b["stk_cd"], d)[1] // 3), prm_netprps_qty="5", stex_tp="KRX") for d in s.days[:60]])
        if api == "ka10051": return dict(return_code=0, inds_netprps=[dict(inds_cd=("0" if b["mrkt_tp"] == "0" else "1") + f"{i:02d}_AL", inds_nm=n, **{k: sg(v) for k, v in zip(F51, s.val(str(i), b["base_dt"]))}) for i, n in enumerate(["종합", "대형주"] + [f"업종{i}" for i in range(12)], 1)])
        if api == "ka10099": return dict(return_code=0, list=[dict(code=c, name=f"종목{c}", marketCode=b["mrkt_tp"], state="거래정지" if c.endswith("50") else "증거금100%", auditInfo="정상", regDay="20200101", listCount="1000000", orderWarning="0") for c in (s.codes + [f"{i:06d}" for i in range(300000, 320000, 10)] if b["mrkt_tp"] == "0" else [])])
        if api == "ka10014": return dict(return_code=0, shrts_trnsn=[dict(dt=d, close_pric=sg(s.px(d)), trde_qty="1000000", shrts_qty=str(50000 + i * 100), trde_wght=f"+{5 + i % 7 / 10:.2f}", shrts_avg_pric=str(s.px(d) - 500)) for i, d in enumerate(s.days[:85])])
        if api == "ka20068": return dict(return_code=0, dbrt_trde_trnsn=[dict(dt=d, rmnd=str(9000000 - i * 10000), remn_amt=str(450000 - i * 500)) for i, d in enumerate(s.days[:85])])
        if api == "ka10013": return dict(return_code=0, crd_trde_trend=[dict(dt=d, remn_rt="+0.35" if i else "") for i, d in enumerate(s.days[:30])])
        if api == "ka10101": return dict(return_code=0, list=[dict(code="150", name="코스닥 150")])
        if api == "ka20002": return dict(return_code=0, inds_stkpc=[dict(stk_cd=f"{i:06d}") for i in range(200000, 201500, 10)])
        return dict(return_code=1, return_msg="없는 기능")
    def start(s, port=0):
        me = s
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(s, *a): pass
            def do_POST(s):
                b = json.loads(s.rfile.read(int(s.headers["Content-Length"]))); r = me.reply(s.headers["api-id"], b); c = r if isinstance(r, int) else 200; d = json.dumps(dict(return_code=5, return_msg="허용된 요청 개수를 초과하였습니다") if r == 429 else {} if isinstance(r, int) else r).encode(); s.send_response(c); s.send_header("Content-Length", str(len(d))); s.end_headers(); s.wfile.write(d)
        s.srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H); s.srv.daemon_threads = True; threading.Thread(target=s.srv.serve_forever, daemon=True).start(); return f"http://127.0.0.1:{s.srv.server_address[1]}"
if __name__ == "__main__":
    import time
    codes = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None; print(Fake(codes=codes).start(int(sys.argv[1])), flush=True); time.sleep(1e9)
