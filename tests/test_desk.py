"""개인용(desk) 시험: 수급 수집·이어받기·집계, 잠금, 백업·손상·복원, 저장 충돌. 임시 폴더만 쓴다."""
import base64, contextlib, io, json, os, pathlib, shutil, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "pipeline")]
from fake_kiwoom import Fake
try: import cryptography
except ImportError: cryptography = None
TMP = pathlib.Path(tempfile.mkdtemp()); os.environ |= dict(THESIS_HOME=str(TMP), THESIS_SECRET_KIWOOM_APPKEY="A" * 40, THESIS_SECRET_KIWOOM_SECRETKEY="S" * 40, THESIS_KIWOOM_TEST="http://127.0.0.1:1"); os.environ.pop("TD_OUT", None)
from desk import db, flows, jobs, kiwoom as K, place, vault
if cryptography: from desk import backup
def quiet(f, *a):
    with contextlib.redirect_stdout(io.StringIO()) as o: r = f(*a)
    return r, o.getvalue()
def rows(q, *a):
    with db.use() as c: return [tuple(r) for r in c.execute(q, a)]
class Base(unittest.TestCase):
    def setUp(s):
        for n in ("data", "run", "backup"): shutil.rmtree(TMP / n, ignore_errors=True)
        db.init(); (place.OUT / "scan").mkdir(); s.f = Fake(); K.HOST = s.f.start(); os.environ["THESIS_NOW"] = "2026-12-30T17:10:00"; s.sleep, K.time.sleep = K.time.sleep, lambda x: None
        z = [dict(id=c + ".KS", rk=i + 1, s="반도체" if i % 2 else "은행", n=c, bo=dict(d="2026-12-15", cd="2026-12-22", corr=1, n=11) if i == 0 else None) for i, c in enumerate(s.f.codes[:50])]; place.write(place.OUT / "scan/latest-KR.json", json.dumps(dict(d="2026-12-30", rows=z))); s.p = dict(groups=[dict(id="g", name="관심", items=[dict(id=s.f.codes[55] + ".KS", memo="메모 7731")])], trades=[dict(id="t", fills=[1, 2])], notes=[dict(id="n")]); db.save_personal(s.p, 0)
    def tearDown(s): s.f.srv.shutdown(); s.f.srv.server_close(); K.time.sleep = s.sleep
class Flow(Base):
    def test_order(s): a, b = flows.order(); s.assertEqual(a[0], s.f.codes[55]); s.assertEqual(a[1:4], s.f.codes[:3]); s.assertEqual(len(a), 31); s.assertFalse(set(a) & set(b))
    def test_units_signs_and_windows(s):
        quiet(flows.collect, "watch"); z = json.loads((place.OUT / "flow/sum.json").read_text(encoding="utf-8")); c = s.f.codes[0]; k = z["k"][c]; r = sorted(s.f.rows59(c, "1", "20261230"), key=lambda r: r["dt"])
        for i, n in enumerate((1, 5, 20, 60)):
            for a, b in dict(frg="frgnr_invsr", org="orgn", pen="penfnd_etc", ind="ind_invsr").items(): s.assertEqual(k["a"][a][i], sum(int(x[b]) for x in r[-n:]))
        s.assertEqual(z["d"], "20261230"); s.assertEqual(z["fin"], 0); s.assertEqual(k["bo"][0], "2026-12-15"); d = [x["dt"] for x in r]; i = d.index("20261215"); s.assertEqual(k["bo"][1], [sum(int(x["frgnr_invsr"]) for x in r[i - 5:i]), int(r[i]["frgnr_invsr"]), sum(int(x["frgnr_invsr"]) for x in r[i:])])
        s.assertEqual(rows("select close from flow where code=? and dt='20261229'", c)[0][0], s.f.px("20261229"))
    def test_sum_does_not_double_count(s):
        """기관합계 = 하위 기관 7개. 섹터 합계는 기관합계만 쓴다"""
        quiet(flows.collect, "all"); z = json.loads((place.OUT / "flow/sum.json").read_text(encoding="utf-8")); q = z["secs"]["은행"]; codes = [c for i, c in enumerate(s.f.codes[:50]) if not i % 2]; s.assertEqual(q["a"]["org"][0], sum(z["k"][c]["a"]["org"][0] for c in codes)); s.assertEqual(q["n"], 25)
        a = s.f.val(codes[0], "20261230"); s.assertEqual(a[2], sum(a[3:10]))
    def test_missing_is_not_zero(s):
        quiet(flows.collect, "watch"); c = s.f.codes[1]
        with db.use() as x: x.execute("delete from flow where code=? and dt='20261228'", (c,))
        quiet(flows.summary); k = json.loads((place.OUT / "flow/sum.json").read_text(encoding="utf-8"))["k"][c]; s.assertIsNotNone(k["a"]["frg"][0]); s.assertIsNone(k["a"]["frg"][1]); s.assertNotIn(s.f.codes[45], json.loads((place.OUT / "flow/sum.json").read_text(encoding="utf-8"))["k"])
    def test_resume_after_failure(s):
        s.f.mode = "die"
        with s.assertRaises(K.Stop): quiet(flows.collect, "all")
        a = rows("select count(*) from fstat where last='20261230'")[0][0]; s.assertGreater(a, 5); s.f.mode = ""; n = s.f.log.count("ka10059"); quiet(flows.collect, "all"); s.assertEqual(s.f.log.count("ka10059") - n, 2 + 2 * (2061 - a)); m = s.f.log.count("ka10059"); quiet(flows.collect, "all"); s.assertEqual(s.f.log.count("ka10059") - m, 2)      # 다시 실행하면 기준 종목만 확인
    def test_recheck_after_1830(s):
        quiet(flows.collect, "watch"); s.assertEqual(rows("select sum(fin) from flow where dt='20261230'")[0][0], 0); os.environ["THESIS_NOW"] = "2026-12-30T18:40:00"; quiet(flows.collect, "watch"); s.assertEqual(rows("select min(fin) from flow where dt='20261230'")[0][0], 1); s.assertEqual(rows("select code,dt,count(*) from flow group by 1,2 having count(*)>1"), [])
    def test_intraday(s):
        os.environ["THESIS_NOW"] = "2026-12-30T11:00:00"; quiet(flows.collect, "all"); s.assertEqual(db.meta("fstate")["st"], "live"); s.assertEqual(rows("select count(*) from fstat")[0][0], 32); s.assertEqual(rows("select max(last) from fstat")[0][0], "20261229")
    def test_bulk_used_only_when_dates_match(s):
        s.f.codes = [f"{i:06d}" for i in range(100000, 104000, 10)] + ["005930"]
        for mode, src in (("", "ka10066"), ("olddate", "ka10059")):
            with db.use() as c: [c.execute(f"delete from {t}") for t in ("flow", "fstat", "stock")]; c.execute("delete from meta where k='listed_at'")
            s.f.mode = mode; s.f.days.insert(0, "20261231") if "20261231" not in s.f.days else None; os.environ["THESIS_NOW"] = "2026-12-30T18:40:00"; quiet(flows.collect, "all"); os.environ["THESIS_NOW"] = "2026-12-31T18:40:00"; _, o = quiet(flows.collect, "all"); s.assertIn("일치, 사용" if src == "ka10066" else "불일치", o); s.assertEqual({r[0] for r in rows("select distinct src from flow where dt='20261231' and code='102000'")}, {src}); c = "102000"; s.assertEqual(rows("select a_frg from flow where dt='20261231' and code=?", c)[0][0], int(s.f.rows59(c, "1", "20261231")[0]["frgnr_invsr"]))
    def test_ip_error_keeps_data(s):
        quiet(flows.collect, "watch"); n = rows("select count(*) from flow"); s.f.mode = "ip"
        with s.assertRaises(K.Stop) as e: quiet(flows.collect, "all")
        s.assertEqual(e.exception.kind, "ip"); s.assertEqual(db.meta("fstate")["st"], "ip"); s.assertEqual(rows("select count(*) from flow"), n); r, _ = quiet(flows.test); s.assertEqual((r["ok"], r["kind"]), (0, "ip"))
    def test_rate_limit(s): s.f.mode = "429"; quiet(flows.collect, "watch"); s.assertEqual(rows("select count(*) from fstat where err is not null")[0][0], 0)
    def test_connection_test(s): r, _ = quiet(flows.test); s.assertEqual(r["ok"], 1, r["steps"]); s.assertEqual(len(r["rows"]), 5); s.assertNotIn("A" * 40, json.dumps(r))
    def test_only_queries(s):
        with s.assertRaises(K.Stop): K.Kiwoom("a", "b")._post("kt10000", {})
        s.assertFalse([k for k in K.ALLOWED if k.startswith("kt")])
    def test_pick_pair(s):
        d = TMP / "k"; d.mkdir(exist_ok=True); a, b = d / "x_appkey.txt", d / "x_secretkey.txt"; a.write_text("A" * 30); b.write_text("B" * 30); s.assertEqual(K.pick_pair([b, a]), ("A" * 30, "B" * 30))
        with s.assertRaises(K.Stop): K.pick_pair([a])
        s.assertTrue(a.exists() and b.exists())
class Store(Base):
    def test_conflict(s):
        with s.assertRaises(db.Conflict): db.save_personal(s.p, 0)
        s.assertEqual(db.save_personal(s.p, 1), 2)
    def test_lock(s):
        with jobs.Lock("scan"):
            s.assertTrue(jobs.busy("scan")); s.assertEqual(quiet(jobs.run, "scan")[0], "busy")
        s.assertFalse(jobs.busy("scan"))
    def test_cut_job_is_reported(s): jobs.stat("scan", st="run"); jobs.health(); s.assertEqual(jobs.stat("scan")["st"], "cut")
    def test_due(s):
        import datetime as D, time
        t = flows.now(); T = time.time(); real = jobs.time.time
        def at(x): os.environ["THESIS_NOW"] = x; n = flows.now(); jobs.time.time = lambda: n.timestamp(); return n
        try:
            n = at("2026-12-30T17:10:05"); s.assertIn("flow", jobs.due(n)); jobs.stat("flow", ok=int(n.timestamp()) + 60, st="ok"); s.assertNotIn("flow", jobs.due(at("2026-12-30T17:40:00"))); s.assertIn("flow", jobs.due(at("2026-12-30T18:40:10")))      # 재확인
            jobs.stat("flow", ok=int(at("2026-12-30T18:50:00").timestamp())); s.assertNotIn("flow", jobs.due(at("2026-12-30T20:10:00"))); s.assertIn("flow", jobs.due(at("2026-12-31T09:00:00")))      # 다음 날 켰을 때 보충
            [jobs.stat(x, ok=int(at("2026-12-30T10:00:00").timestamp()), st="ok") for x in jobs.JOBS]; s.assertNotIn("scan", jobs.due(at("2026-12-30T10:10:00"))); s.assertIn("scan", jobs.due(at("2026-12-30T10:40:00"))); b = int(at("2026-12-30T10:10:00").timestamp()); jobs.stat("scan", start=b, ok=b + 480); s.assertIn("scan", jobs.due(at("2026-12-30T10:40:00"))); s.assertNotIn("scan", jobs.due(at("2026-12-30T10:30:00"))); jobs.stat("scan", st="part"); s.assertIn("scan", jobs.due(at("2026-12-30T10:20:00")))
        finally: jobs.time.time = real
class FakeTg:
    """텔레그램 응답을 흉내 낸 시험 서버(이 PC 안에서만)"""
    def __init__(s):
        import http.server, threading
        s.up, s.log, s.hook, s.mode = [], [], "", ""; me = s
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(q, *a): pass
            def do_POST(q):
                b = json.loads(q.rfile.read(int(q.headers["Content-Length"])) or b"{}"); m = q.path.rsplit("/", 1)[1]; me.log.append((m, b))
                if me.mode == "drop" and m == "sendMessage": q.close_connection = True; return
                if me.mode == "deny": q.send_response(401); q.end_headers(); q.wfile.write(b'{"ok":false,"description":"Unauthorized"}'); return
                r = dict(getMe=dict(username="mybot"), getWebhookInfo=dict(url=me.hook), getUpdates=[u for u in me.up if u["update_id"] >= b.get("offset", 0)]).get(m, True); d = json.dumps(dict(ok=True, result=r)).encode(); q.send_response(200); q.send_header("Content-Length", str(len(d))); q.end_headers(); q.wfile.write(d)
        s.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.srv.serve_forever, daemon=True).start(); s.n = 100
    def say(s, text, uid=7, chat=7, typ="private", **k): s.n += 1; s.up.append(dict(update_id=s.n, message=dict(message_id=s.n, chat=dict(id=chat, type=typ), text=text, **{"from": dict(id=uid, is_bot=False, first_name="우빈")}, **k)))
    def sent(s): return [b for m, b in s.log if m == "sendMessage"]
class Telegram(Base):
    def setUp(s):
        super().setUp(); from desk import telegram as TG; s.t = TG; s.g = FakeTg(); s.h, TG.HOST = TG.HOST, f"http://127.0.0.1:{s.g.srv.server_address[1]}"; os.environ["THESIS_SECRET_TELEGRAM_TOKEN"] = "123456789:" + "T" * 35
    def tearDown(s): s.t.HOST = s.h; s.g.srv.shutdown(); s.g.srv.server_close(); os.environ.pop("THESIS_SECRET_TELEGRAM_TOKEN"); os.environ["THESIS_NOW"] = "2026-12-30T17:10:00"; super().tearDown()
    def lib(s): return (db.personal()["data"] or {}).get("lib", [])
    def link(s): c = s.t.pair()["code"]; s.g.say("/start " + c); quiet(s.t.tick); s.t.confirm(True); s.t.conf(recv=True, reply=True)
    def brief(s, ses="close", at="2026-12-30T17:20:00"): import datetime as D; place.write(place.OUT / "thesis/brief.json", json.dumps(dict(at=int(D.datetime.fromisoformat(at + "+09:00").timestamp()), ses=ses, day=at[:10], kr="2026-12-30", us="2026-12-29", tg="요약 글", nt="# 긴 글"))) if (place.OUT / "thesis").mkdir(exist_ok=True) is None else 0
    def test_off_by_default(s): s.g.say("https://a.com/x"); quiet(s.t.tick); s.assertEqual(s.g.log, []); s.assertEqual(s.lib(), [])
    def test_pairing_needs_code_and_confirm(s):
        s.t.conf(recv=True); s.g.say("안녕"); quiet(s.t.tick); s.assertIsNone(s.t.conf()["wait"]); c = s.t.pair()["code"]; s.g.say("00000000" if c != "00000000" else "11111111", uid=9, chat=9); s.g.say(c); quiet(s.t.tick); w = s.t.conf(); s.assertEqual((w["wait"]["uid"], w["uid"]), (7, None)); s.assertEqual(s.g.sent(), []); s.assertNotIn("uid", json.dumps(s.t.view()["wait"])); s.t.confirm(True); s.assertEqual(s.t.conf()["chat"], 7)
    def test_only_me(s):
        s.link(); s.g.say("https://a.com/1 #반도체", uid=9, chat=9); s.g.say("https://a.com/2", uid=7, chat=-5, typ="group"); s.g.say("https://a.com/3", uid=9, chat=7); quiet(s.t.tick); s.assertEqual(s.lib(), []); s.assertEqual(s.g.sent(), [])
    def test_save_dedupe_restart(s):
        s.link(); s.g.say("https://www.yna.co.kr/view/A1?utm_source=t#top #전력기기 #변압기 미국 수출 증가가 마진으로 이어질까?"); s.g.say("https://www.yna.co.kr/view/A1 #구리"); quiet(s.t.tick); L = s.lib(); s.assertEqual(len(L), 1); s.assertEqual((L[0]["u"], L[0]["tags"], L[0]["q"], L[0]["st"]), ("https://www.yna.co.kr/view/A1", ["전력기기", "변압기", "구리"], "미국 수출 증가가 마진으로 이어질까?", "원문 확인 대기")); quiet(s.t.tick); s.assertEqual(len(s.lib()), 1); db.meta("tg", s.t.conf() | dict(off=0)); quiet(s.t.tick); s.assertEqual(len(s.lib()), 1)      # 같은 업데이트가 다시 와도 한 건
        s.g.up.append(dict(update_id=999, callback_query=dict(id="q", data=f"t:{L[0]['id']}:방산", message=dict(chat=dict(id=7)), **{"from": dict(id=7)}))); quiet(s.t.tick); s.assertIn("방산", s.lib()[0]["tags"])
    def test_refuses(s):
        s.link(); n = len(s.g.sent())
        for x, k in (("https://t.me/+AbCdEf", {}), ("https://t.me/joinchat/xx", {}), ("https://t.me/c/123/4", {}), ("https://a.com/?access_token=zz", {}), ("http://127.0.0.1:47821/x", {}), ("http://192.168.0.1/x", {}), ("https://a.com/ok", dict(forward_origin=dict(type="channel"))), ("https://a.com/ok2", dict(has_protected_content=True))): s.g.say(x, **k)
        quiet(s.t.tick); s.assertEqual(s.lib(), []); s.assertEqual(len(s.g.sent()) - n, 8); s.g.say("https://t.me/s/channel_a/55"); quiet(s.t.tick); s.assertEqual(s.lib()[0]["u"], "https://t.me/channel_a/55")
    def test_webhook_conflict(s):
        s.g.hook = "https://other"
        with s.assertRaisesRegex(s.t.Fail, "webhook"): s.t.pair()
        s.assertFalse([m for m, _ in s.g.log if "ebhook" in m and m != "getWebhookInfo"])
    def pick(s, k="2026-12-30-close"):
        x = dict(id="d1", t="가나전자: 단일판매ㆍ공급계약체결", kind="공급계약", u="https://dart.fss.or.kr/x", s="DART", at=0, obj="005930.KS", n="가나전자", sec="반도체", why=["관심목록에 있는 종목", "당일 시장보다 +5.0%p"], anti="반대", next="확인", hs=[], v=60, sc={}); y = x | dict(id="n2", t="정책 발표", obj=None, n=None, kind="규제·정책", sec=None)
        place.write(place.OUT / "picks.json", json.dumps(dict(at=1, k=k, list=[x, y], hist=[dict(k=k, L=[x, y])]))); return x
    def tap(s, d, uid=7): s.g.n += 1; s.g.up.append(dict(update_id=s.g.n, callback_query=dict(id="q", data=d, message=dict(chat=dict(id=7)), **{"from": dict(id=uid)}))); quiet(s.t.tick)
    def test_picks_buttons(s):
        s.link(); s.brief(); s.pick(); os.environ["THESIS_NOW"] = "2026-12-30T17:21:00"; s.t.conf(send=True); quiet(s.t.tick); quiet(s.t.tick); m = [x for x in s.g.sent() if "먼저 확인할" in x["text"]]; s.assertEqual(len(m), 1); s.assertNotIn("관심목록", m[0]["text"]); K = m[0]["reply_markup"]["inline_keyboard"]; s.assertEqual([len(r) for r in K], [3, 2]); s.assertTrue(all(len(b["callback_data"].encode()) <= 64 for r in K for b in r))
        s.tap("p:d1:hy", uid=9); s.assertFalse((db.personal()["data"] or {}).get("hy")); s.tap("p:d1:hy"); s.tap("p:d1:hy"); s.tap("p:d1:st"); s.tap("p:n2:no"); s.tap("p:zz:no"); d = db.personal()["data"]
        s.assertEqual([(h["rule"]["t"], h["obj"], h["rule"]["n"]) for h in d["hy"]], [("rel", "005930.KS", 10)]); s.assertEqual([i["id"] for g in d["groups"] for i in g["items"]].count("005930.KS"), 1); s.assertEqual([(p["id"], p["a"]) for p in d["pk"]], [("n2", "no"), ("d1", "st"), ("d1", "hy")])
    def test_holiday_close_skipped(s):
        s.link(); s.t.conf(send=True); s.brief("close", "2026-12-31T17:20:00"); n = len(s.g.sent()); os.environ["THESIS_NOW"] = "2026-12-31T17:21:00"; quiet(s.t.tick); s.assertEqual(s.t.conf()["sent"]["2026-12-31-close"], "holiday"); s.assertEqual(len(s.g.sent()), n)
    def test_brief_once(s):
        s.link(); s.brief(); os.environ["THESIS_NOW"] = "2026-12-30T17:21:00"; quiet(s.t.tick); s.assertEqual(s.g.sent(), []); s.t.conf(send=True); quiet(s.t.tick); quiet(s.t.tick); s.assertEqual([x["text"] for x in s.g.sent()], ["요약 글"]); s.assertEqual({x["chat_id"] for x in s.g.sent()}, {7})
    def test_brief_unsure_and_missed(s):
        s.link(); s.t.conf(send=True); s.brief(); os.environ["THESIS_NOW"] = "2026-12-30T17:21:00"; s.g.mode = "drop"; quiet(s.t.tick); s.assertEqual(s.t.conf()["sent"]["2026-12-30-close"], "unsure"); s.g.mode = ""; n = len(s.g.sent()); quiet(s.t.tick); s.assertEqual(len(s.g.sent()), n)
        s.brief("pre", "2026-12-30T11:00:00"); os.environ["THESIS_NOW"] = "2026-12-30T11:01:00"; quiet(s.t.tick); s.assertEqual(s.t.conf()["sent"]["2026-12-30-pre"], "missed"); s.assertEqual(len(s.g.sent()), n)
    def test_stop_unlink_and_no_token_leak(s):
        s.link(); s.t.conf(send=True); s.g.say("/stop"); quiet(s.t.tick); s.assertFalse(s.t.conf()["send"]); s.g.mode = "deny"; _, o = quiet(s.t.tick); s.assertNotIn("T" * 35, o + json.dumps(s.t.view(), ensure_ascii=False)); s.assertIn("거절", s.t.conf()["err"]); s.t.unlink(); s.assertIsNone(s.t.conf()["chat"])
class Thesis(Base):
    """가설 기록: SQLite 왕복, 판(전망) 불변, 두 번 실행, 구조 변경 전 원본, 백업과 복원"""
    def world(s):
        import test_sthesis as Q; return Q, Q.make()
    def go(s, Q, W, t, **k):
        from desk import thesis as D; from thesis import run as RN
        o, d = RN.OUT, RN.DIR; RN.OUT, RN.DIR = place.OUT, place.OUT / "thesis"; day = W.m["KR"]["days"][t]
        try: return quiet(lambda: RN.go(D.SqlStore(), Q.at(day), W=W.cut(KR=day, US=max(x for x in W.m["US"]["days"] if x < day)), live={}, **k))
        finally: RN.OUT, RN.DIR = o, d
    def test_life_and_restore(s):
        Q, W = s.world(); r, j, t = Q.one(W); s.go(Q, W, t); a = rows("select id, data from hypover order by id, no"); n = len(rows("select id from hypo")); s.assertGreater(n, 0); s.go(Q, W, t); s.assertEqual(rows("select id, data from hypover order by id, no"), a); s.assertEqual(len(rows("select id from hypo")), n)
        for k in range(1, 6): s.go(Q, W, t + k)
        key = Q.E.hid("auto", r.id, r.ver, r.objs[j], W.m["KR"]["days"][t]); s.assertEqual(rows("select st from hypo where id=?", key), [("done",)]); first = dict(a); s.assertEqual(rows("select data from hypover where id=? and no=1", key)[0][0], first[key])      # 최초 전망은 그대로
        if cryptography:
            v = type("V", (vault.EnvVault,), dict(set=lambda s, n, v: os.environ.__setitem__(s.key(n), v)))(); backup.set_password(v, "correct horse battery"); keep, vault.open_vault = vault.open_vault, lambda: v
            try:
                q, _ = quiet(backup.make, "manual"); s.assertEqual(q["ok"], 1, q); full = rows("select id, no, data from hypover order by id, no")
                with db.use() as c: c.execute("delete from hypo"); c.execute("delete from hypover")
                quiet(backup.prepare, TMP / "backup" / q["name"], "correct horse battery"); quiet(backup.apply); s.assertEqual(rows("select id, no, data from hypover order by id, no"), full)
            finally: vault.open_vault = keep
    def test_migration_keeps_original(s):
        with db.use() as c: c.execute("drop table hypo"); c.execute("drop table hypover"); c.execute("insert into personal(at,why,data) values(1,'x','{\"groups\":[],\"notes\":[{\"id\":\"n1\"}]}')"); c.execute("pragma user_version=1")
        db.init(); s.assertTrue((place.DATA / "desk-before-v2.db").exists()); s.assertEqual(db.personal()["data"]["notes"], [{"id": "n1"}]); s.assertEqual(rows("select count(*) from hypo"), [(0,)])
    def test_flow_units(s):
        from desk import thesis as D; quiet(flows.collect, "watch"); c = s.f.codes[0]; q = D.flow()[c + ".KS"]["2026-12-30"]; a = rows("select a_frg, a_org from flow where code=? and dt='20261230'", c)[0]; s.assertEqual(q, (a[0] + a[1]) * 1e6)
@unittest.skipUnless(cryptography, "cryptography 없음")
class Backup(Base):
    def setUp(s):
        super().setUp(); quiet(flows.collect, "watch"); (place.OUT / "scan/hist/KR").mkdir(parents=True); [place.write(place.OUT / f"scan/hist/KR/2026-12-{d}.json", json.dumps(dict(d=d, x=os.urandom(3000).hex()))) for d in (28, 29, 30)]; (place.CACHE / "px").mkdir(); place.write(place.CACHE / "px/a.json", "x" * 9_000_000); s.v = type("V", (vault.EnvVault,), dict(set=lambda s, n, v: os.environ.__setitem__(s.key(n), v)))(); backup.set_password(s.v, "correct horse battery"); vault.open_vault = lambda: s.v; s.r, _ = quiet(backup.make, "manual"); s.assertEqual(s.r["ok"], 1, s.r); s.file = TMP / "backup" / s.r["name"]
    def test_roundtrip_to_empty_pc(s):
        before = backup.summary_of(place.DATA); raw = s.file.read_bytes(); s.assertNotIn("메모 7731".encode(), raw); hist = (place.OUT / "scan/hist/KR/2026-12-28.json").read_bytes(); keep = TMP / "usb.tdbk"; shutil.copy(s.file, keep); shutil.rmtree(TMP / "data"); db.init(); s.assertEqual(db.counts()["관심그룹"], 0)      # 새 PC
        p, _ = quiet(backup.prepare, keep, "correct horse battery"); s.assertEqual(p["now"]["수급(종목·일)"], 0); r, _ = quiet(backup.apply); s.assertEqual({k: v for k, v in r["after"].items()}, before | {"실행 기록": before["실행 기록"]}); s.assertEqual((place.OUT / "scan/hist/KR/2026-12-28.json").read_bytes(), hist); s.assertEqual(db.personal()["data"], s.p); s.assertTrue((TMP / r["old"] / "desk.db").exists()); s.assertTrue(flows.detail(s.f.codes[0])["rows"])
    def test_wrong_password_and_damage(s):
        with s.assertRaisesRegex(backup.BackupError, "암호가 다르거나"): backup.prepare(s.file, "wrong wrong wrong")
        raw = bytearray(s.file.read_bytes()); n = db.counts()
        for name, bad in (("가운데 1바이트", raw[:len(raw) // 2] + bytes([raw[len(raw) // 2] ^ 1]) + raw[len(raw) // 2 + 1:]), ("잘림", raw[:-5000]), ("다른 파일", b"hello" * 100), ("빈 파일", b"")):
            f = TMP / "bad.tdbk"; f.write_bytes(bad)
            with s.assertRaises(backup.BackupError, msg=name): backup.prepare(f, "correct horse battery")
        s.assertEqual(db.counts(), n)
    def test_no_secrets_inside(s):
        out = TMP / "x"; backup.verify(s.file, pw="correct horse battery", out=out); key = base64.b64decode(s.v.get("Backup/key")); bad = [b"A" * 40, b"S" * 40, s.v.get("Backup/key").encode(), key[16:]]
        for f in out.rglob("*"):
            if f.is_file(): d = f.read_bytes(); [s.assertNotIn(b, d) for b in bad]
        place.write(place.OUT / "leak.json", "A" * 40); r, _ = quiet(backup.make); s.assertEqual(r["ok"], 0); s.assertIn("인증키", r["msg"])
    def test_rollback(s):
        quiet(backup.prepare, s.file, "correct horse battery"); db.save_personal(s.p | dict(notes=[]), 1); n = db.counts(); real = backup.summary_of; backup.summary_of = lambda r: (_ for _ in ()).throw(OSError("disk"))
        try:
            with s.assertRaisesRegex(backup.BackupError, "되돌렸습니다"): backup.apply()
        finally: backup.summary_of = real
        s.assertEqual(db.counts(), n); s.assertEqual(db.personal()["rev"], 2)
    def test_restore_waits_for_jobs(s):
        quiet(backup.prepare, s.file, "correct horse battery")
        with jobs.Lock("flow"), s.assertRaisesRegex(backup.BackupError, "수급"): backup.apply()
    def test_prune(s):
        d = TMP / "p"; shutil.rmtree(d, ignore_errors=True); d.mkdir(); mk = lambda n, b=backup.MAGIC: (d / n).write_bytes(b + b"x")
        for i in range(1, 29): mk(f"MarketScreener-202612{i:02d}-180000-auto.tdbk")
        for m in range(1, 12): mk(f"MarketScreener-2026{m:02d}15-180000-auto.tdbk")
        mk("MarketScreener-20260101-000000-manual.tdbk"); (d / "내 사진.tdbk").write_bytes(b"1"); (d / "MarketScreener-20200101-000000-auto.tdbk").write_bytes(b"other"); out = backup.prune(d); left = {p.name for p in d.iterdir()}; s.assertEqual(len([x for x in left if "-auto" in x]), 7 + 11 + 1); s.assertIn("내 사진.tdbk", left); s.assertIn("MarketScreener-20260101-000000-manual.tdbk", left); s.assertIn("MarketScreener-20200101-000000-auto.tdbk", left); s.assertEqual(len(out), 21)
    def test_missing_drive(s):
        place.machine(backup=str(s.file / "없는 폴더")); r, _ = quiet(backup.make); place.machine(backup=str(TMP / "backup")); s.assertEqual(r["ok"], 0); s.assertIn("외장", r["msg"]); s.assertTrue(s.file.exists())
if __name__ == "__main__": unittest.main()
