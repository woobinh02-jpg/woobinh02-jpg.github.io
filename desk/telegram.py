"""개인 봇: 내가 보낸 공개 링크를 자료함에 담고, 동의한 경우에만 브리핑을 보낸다.  python -m desk.telegram tick
받기와 보내기는 따로 켜며 처음에는 꺼져 있다. 노트북에서 확인한 본인의 1대1 대화만 처리한다. 전달한 글의 본문·첨부는 저장하지 않고, 받은 주소를 자동으로 열지도 않는다."""
import datetime as D, json, os, re, secrets as R, sys, time, urllib.error, urllib.parse as P, urllib.request as U
from . import db, place, vault
from .flows import now
HOST = os.getenv("THESIS_TG_TEST") if (os.getenv("THESIS_TG_TEST") or "").startswith("http://127.0.0.1:") else "https://api.telegram.org"      # 시험용 가짜 서버는 이 PC 안 주소만 허용
BASE = dict(recv=False, send=False, reply=False, uid=None, chat=None, name="", off=0, pair=None, wait=None, sent={}, err="", at=None, bot="", ok=False)
TAGS = ["반도체", "전력기기", "2차전지", "바이오", "조선", "방산", "금리", "환율"]
class NoRedirect(U.HTTPRedirectHandler):
    def redirect_request(s, *a): return None
WEB = U.build_opener(NoRedirect)
class Fail(Exception): pass
class Unsure(Fail): """보냈는지 알 수 없음. 다시 보내지 않는다"""
def conf(**k):
    c = BASE | (db.meta("tg") or {})
    if k: c |= k; db.meta("tg", c)
    return c
def call(m, wait=20, **a):
    """토큰은 주소에 들어가므로 오류 문구에 주소를 남기지 않는다"""
    t = vault.open_vault().get("Telegram/token")
    if not t: raise Fail("봇 토큰이 없습니다")
    try:
        with WEB.open(U.Request(f"{HOST}/bot{t}/{m}", json.dumps(a).encode(), {"Content-Type": "application/json"}), timeout=wait + 10) as r: j = json.loads(r.read(5 << 20))
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read(4096)).get("description", "")
        except ValueError: d = ""
        raise Fail({401: "텔레그램이 토큰을 거절했습니다. 새 토큰을 등록하세요", 409: "다른 프로그램이 같은 봇으로 받고 있습니다", 403: "봇이 이 대화에 보낼 수 없습니다. 대화에서 봇을 시작하세요"}.get(e.code, f"텔레그램 오류 {e.code} {d[:60]}")) from None
    except (OSError, ValueError) as e: raise (Unsure if m == "sendMessage" else Fail)("텔레그램 응답을 받지 못했습니다") from None
    if not j.get("ok"): raise Fail("텔레그램이 요청을 거절했습니다")
    return j["result"]
# ---------- 연결 ----------
def pair():
    """10분 동안만 쓰는 연결 번호. 이 번호를 봇에게 보낸 사람을 '확인 대기'로만 올린다"""
    c = f"{R.randbelow(10 ** 8):08d}"; me = call("getMe"); hook(); conf(pair=dict(c=c, until=int(time.time()) + 600, n=0), wait=None, bot=me.get("username", ""), err=""); return dict(code=c, bot=me.get("username", ""))
def hook():
    if call("getWebhookInfo").get("url"): raise Fail("이 봇에는 다른 서비스의 webhook이 걸려 있습니다. 임의로 바꾸지 않습니다. 새 봇을 만들어 쓰는 편이 안전합니다")
def confirm(yes):
    c = conf(); w = c["wait"]
    if not w: raise Fail("확인할 계정이 없습니다")
    return conf(wait=None, pair=None, **(dict(uid=w["uid"], chat=w["chat"], name=w["name"], ok=True) if yes else {}))
def unlink(): vault.open_vault().delete("Telegram/token"); db.meta("tg", dict(BASE)); return True
# ---------- 자료함 ----------
SECRET = re.compile(r"(token|key|secret|sig|signature|password|passwd|auth|session|code|access)", re.I)
def clean(u):
    """(정리한 주소, 문제). 비공개 초대 링크와 인증값이 든 주소는 받지 않는다"""
    x = P.urlsplit(u.strip().rstrip(").,]"))
    if x.scheme not in ("http", "https") or not x.hostname or "." not in x.hostname or x.username or x.password or re.fullmatch(r"[\d.]+|\[.*\]", x.netloc.split(":")[0]) or x.hostname.endswith((".local", ".internal", ".lan")): return None, "공개된 웹 주소가 아닙니다"
    h = x.hostname.lower().removeprefix("www.")
    if h in ("t.me", "telegram.me"):
        if re.match(r"/(\+|joinchat|c/)", x.path): return None, "비공개 초대 링크나 비공개 채널 주소는 저장하지 않습니다"
        m = re.fullmatch(r"/(?:s/)?([A-Za-z]\w{3,31})(?:/(\d+))?/?", x.path)
        return (f"https://t.me/{m[1]}" + (f"/{m[2]}" if m[2] else ""), None) if m else (None, "알아볼 수 없는 텔레그램 주소입니다")
    q = [(a, b) for a, b in P.parse_qsl(x.query, keep_blank_values=True) if not re.match(r"utm_|fbclid|gclid|igsh", a)]
    if any(SECRET.search(a) for a, _ in q): return None, "인증값이 들어 있을 수 있는 주소라 저장하지 않습니다"
    return P.urlunsplit(("https" if x.scheme == "https" else "http", x.hostname.lower() + (f":{x.port}" if x.port and x.port not in (80, 443) else ""), x.path.rstrip("/") or "/", P.urlencode(sorted(q)), "")), None
def item(text):
    """한 줄 글 → 자료 한 건. 주소, #태그, 나머지는 내 질문"""
    m = re.search(r"https?://\S+", text); u, bad = clean(m[0]) if m else (None, None); t = text.replace(m[0], " ") if m else text; tags = list(dict.fromkeys(x[:20] for x in re.findall(r"#([\w가-힣]+)", t)))[:8]; q = re.sub(r"\s+", " ", re.sub(r"#[\w가-힣]+", " ", t)).strip()[:500]
    return dict(id="b" + R.token_hex(5), at=int(time.time()), u=u, tags=tags, q=q, ids=[], via="봇", st="원문 확인 대기"), bad
def keep(x):
    """개인 기록의 자료함에 더한다. 같은 주소는 한 건으로 합친다. 화면이 동시에 저장하면 다시 읽고 합친다"""
    for _ in range(6):
        p = db.personal(); d = p["data"] or dict(v=1, groups=[dict(id="g1", name="관심", items=[], log=[])]); L = d.setdefault("lib", []); o = next((y for y in L if x["u"] and y.get("u") == x["u"]), None)
        if o: o["tags"] = list(dict.fromkeys([*o.get("tags", []), *x["tags"]]))[:12]; o["q"] = o.get("q") if x["q"] in (o.get("q") or "") else " / ".join(filter(None, [o.get("q"), x["q"]]))[:800]
        else: L.insert(0, x)
        try: db.save_personal(d, p["rev"], "봇 자료"); return (o or x)["id"], bool(o)
        except db.Conflict: continue
    raise Fail("자료함이 바쁩니다")
def tag(i, t):
    for _ in range(6):
        p = db.personal(); d = p["data"] or {}; o = next((y for y in d.get("lib", []) if y["id"] == i), None)
        if not o or t in o["tags"]: return bool(o)
        o["tags"].append(t)
        try: db.save_personal(d, p["rev"], "봇 태그"); return True
        except db.Conflict: continue
def picks():
    try: return json.loads((place.OUT / "picks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
def react(i, a):
    """오늘의 자료 버튼. 내 기록에만 적는다. hy 가설로 추적, st 관심 등록, no 관련 없음"""
    z = picks() or {}; x = next((y for y in z.get("list", []) if y["id"] == i), None) or next((y for q in reversed(z.get("hist", [])) for y in q["L"] if y["id"] == i), None)
    if not x: return "지난 자료라 찾지 못했습니다"
    for _ in range(6):
        p = db.personal(); d = p["data"] or dict(v=1, groups=[dict(id="g1", name="관심", items=[], log=[])]); L = d.setdefault("pk", []); o = x.get("obj"); t = now(); say = ""
        if any(y["id"] == i and y["a"] == a for y in L): return "이미 처리했습니다"
        if a == "hy":
            mk = "KR" if not o or o.endswith((".KS", ".KQ")) else "US"; b = (d.get("benchFor") or {}).get(o) or ("^KS11" if mk == "KR" else "^GSPC"); r = dict(t="rel", a=o, b=b, n=10) if o else dict(t="man")
            d.setdefault("hy", []).insert(0, dict(id="u" + R.token_hex(5), d=f"{t:%Y-%m-%d}", at=int(time.time()), q=f"{x['n']}: 이 소식이 나온 뒤 10거래일 동안 시장보다 더 오를까? ({x['t'].split(': ')[-1][:40]})" if o else x["t"][:80] + ": 이 소식의 영향이 실제 숫자로 이어질까?", fact=f"{x['t']} {x['u']}"[:400], mine="", anti=x.get("anti") or "", view="hold", rule=r, due=None if o else f"{t + D.timedelta(days=30):%Y-%m-%d}", obj=o, mk=mk, px=None, pxd=None, src="pick:" + i, sig=None, **{"from": "오늘의 자료"})); say = "가설로 추적합니다. 10거래일 뒤 시장과 비교해 판정합니다" if o else "질문으로 저장했습니다. 30일 뒤 직접 판정합니다"
        elif a == "st":
            if not o: return "연결된 종목이 없는 소식입니다"
            G = d["groups"][0]; any(y["id"] == o for g in d["groups"] for y in g["items"]) or (G["items"].append(dict(id=o, rk0=None, g0=None, d=f"{t:%Y-%m-%d}", px=None)), G.setdefault("log", []).append(dict(d=f"{t:%Y-%m-%d}", act="add", id=o, w=1))); say = f"{x['n']}을(를) 관심목록에 넣었습니다"
        else: say = "비슷한 유형을 앞으로 덜 보여 드립니다"
        L.insert(0, dict(id=i, a=a, k=x.get("kind"), sec=x.get("sec"), at=int(time.time()))); del L[400:]
        try: db.save_personal(d, p["rev"], "오늘의 자료"); return say
        except db.Conflict: continue
    return "저장이 겹쳤습니다. 다시 눌러 주세요"
def pickmsg(k):
    """그 회차에 고른 자료 한 통. 관심목록에 있다는 이유는 보내지 않는다"""
    z = picks()
    if not z or z.get("k") != k or not z["list"]: return None
    T, K = ["오늘 먼저 확인할 자료"], []
    for n, x in enumerate(z["list"], 1):
        w = [y for y in x["why"] if "관심목록" not in y]; T.append(f"\n{n}. {x['t'][:90]}" + (f"\n왜: {', '.join(w)}" if w else "") + f"\n반대로 보면: {x['anti']}\n확인할 것: {x['next']}\n{x['u']}"); K.append([dict(text=f"{n} {t}", callback_data=f"p:{x['id']}:{a}") for a, t in (("hy", "가설로 추적"), ("st", "관심 등록"), ("no", "관련 없음")) if a != "st" or x["obj"]])
    return dict(text="\n".join(T)[:4000], reply_markup=dict(inline_keyboard=K))
# ---------- 받기 ----------
def one(u, c):
    q = u.get("callback_query"); m = u.get("message")
    if q:
        g = q.get("message", {}).get("chat", {})
        if q["from"]["id"] == c["uid"] and g.get("id") == c["chat"] and (z := re.fullmatch(r"t:(\w+):(.{1,20})", q.get("data", ""))): ok = tag(z[1], z[2]); c["reply"] and call("answerCallbackQuery", callback_query_id=q["id"], text=f"#{z[2]} 붙였습니다" if ok else "자료를 찾지 못했습니다")
        elif q["from"]["id"] == c["uid"] and g.get("id") == c["chat"] and (z := re.fullmatch(r"p:([\w-]{1,40}):(hy|st|no)", q.get("data", ""))): s = react(z[1], z[2]); call("answerCallbackQuery", callback_query_id=q["id"], text=s[:190])
        return
    if not m or m.get("chat", {}).get("type") != "private" or m.get("from", {}).get("is_bot"): return
    uid, chat, t = m["from"]["id"], m["chat"]["id"], (m.get("text") or "").strip(); w = c["pair"]
    if w and time.time() < w["until"] and w["n"] < 5 and re.fullmatch(r"(/start )?\d{8}", t):
        if R.compare_digest(t[-8:], w["c"]): c["wait"] = dict(uid=uid, chat=chat, name=" ".join(filter(None, [m["from"].get("first_name"), m["from"].get("last_name")]))[:40], user=m["from"].get("username", "")); c["pair"] = None
        else: w["n"] += 1
        return
    if not c["uid"] or uid != c["uid"] or chat != c["chat"]: return      # 모르는 사람에게는 답도 하지 않고 기록도 남기지 않는다
    say = lambda s, **k: c["reply"] and call("sendMessage", chat_id=chat, text=s, **k)
    if t in ("/stop", "/중지"): c["send"] = False; return say("브리핑 발송을 껐습니다. 다시 켜기는 노트북 설정에서 합니다.")
    if m.get("forward_origin") or m.get("has_protected_content") or not t: return say("전달한 글과 첨부는 저장하지 않습니다. 공개 게시물 주소를 복사해 #태그와 함께 보내 주세요.")
    if t.startswith("/"): return say("공개 주소와 #태그, 궁금한 점을 한 번에 보내면 자료함에 담습니다. 예: https://… #전력기기 마진으로 이어질까?")
    x, bad = item(t)
    if bad: return say(bad)
    if not x["u"] and not x["q"]: return
    i, dup = keep(x); say("이미 있는 자료에 합쳤습니다." if dup else "자료함에 담았습니다. 원문은 아직 확인하지 않은 상태입니다.", reply_markup=dict(inline_keyboard=[[dict(text="#" + a, callback_data=f"t:{i}:{a}") for a in TAGS[k:k + 4]] for k in (0, 4)]))
def pull(wait=0):
    c = conf()
    if not (c["recv"] or c["pair"] and time.time() < c["pair"]["until"]): return 0
    r = call("getUpdates", wait=wait, offset=c["off"], timeout=wait, limit=100, allowed_updates=["message", "callback_query"]); gap = c["at"] and time.time() - c["at"] > 86400
    for u in r:
        if u["update_id"] < c["off"]: continue
        c = conf(); bad = ""
        try: one(u, c)
        except Fail as e: bad = str(e)
        f = conf(); db.meta("tg", c | dict(off=u["update_id"] + 1, err=bad, recv=f["recv"], reply=f["reply"], send=c["send"] and f["send"]))      # 하나 처리할 때마다 자리를 저장해 다시 켜도 두 번 담지 않는다
    conf(at=int(time.time()), **(dict(gap=int(time.time())) if gap else {})); return len(r)
# ---------- 보내기 ----------
def slots():
    m = re.fullmatch(r"(\d\d):(\d\d),(\d\d):(\d\d)", place.machine().get("brief") or "07:10,17:10"); a = [int(x) for x in m.groups()] if m else [7, 10, 17, 10]; return dict(pre=(a[0], a[1]), close=(a[2], a[3]))
def brief():
    try: return json.loads((place.OUT / "thesis/brief.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
def push():
    """정해진 시각 뒤 3시간 안에, 그 회차 자료가 준비됐을 때 한 번만 보낸다. 놓친 회차는 보내지 않고 화면에서만 보여 준다"""
    c = conf(); b = brief(); t = now()
    if not c["send"] or not c["chat"] or not b or b["day"] != f"{t:%Y-%m-%d}" or t.weekday() >= 5: return None
    h, m = slots()[b["ses"]]; s = t.replace(hour=h, minute=m, second=0, microsecond=0); k = f"{b['day']}-{b['ses']}"
    if t < s or b["at"] < s.timestamp() - 1800 or k in c["sent"]: return None
    if t > s + D.timedelta(hours=3): conf(sent=dict(list(c["sent"].items())[-40:]) | {k: "missed"}); return "missed"
    from pipeline.brief import KRX
    if b["ses"] == "close" and f"{t:%Y-%m-%d}" in KRX: conf(sent=dict(list(c["sent"].items())[-40:]) | {k: "holiday"}); return "holiday"      # 한국 휴장일에는 아침 한 번만
    r = deliver(k, b["tg"]); x = pickmsg(k)
    if r == "ok" and x and c.get("pick", True): deliver(k + "-picks", x["text"], reply_markup=x["reply_markup"])
    return r
def deliver(k, text, **a):
    c = conf(); S = dict(list(c["sent"].items())[-40:]); conf(sent=S | {k: "try"})      # 보내기 전에 적어 두어, 도중에 꺼져도 두 번 보내지 않는다
    try: call("sendMessage", chat_id=c["chat"], text=text[:4000], link_preview_options=dict(is_disabled=True), **a); r, e = "ok", ""
    except Unsure as x: r, e = "unsure", str(x) + ". 도착했는지 텔레그램에서 확인하세요. 다시 보내지 않습니다"
    except Fail as x: r, e = "fail", str(x)
    conf(sent=S | {k: r}, err=e); return r
def test():
    b = brief()
    if not conf()["chat"]: raise Fail("먼저 본인 확인을 마치세요")
    if not b: raise Fail("보낼 브리핑이 아직 없습니다")
    r = deliver(f"test-{int(time.time())}", "[시험] " + b["tg"])
    if r != "ok": raise Fail(conf()["err"])
    x = pickmsg((picks() or {}).get("k"))
    if x: deliver(f"test-{int(time.time())}-picks", x["text"], reply_markup=x["reply_markup"])
def tick(wait=0):
    r = None
    try: n = pull(wait); r = push(); c = conf(); print("받음", n, "보냄", r or "없음"); (c["err"] and r is None and not n) and conf(err="")
    except Fail as e: conf(err=str(e)); print(str(e)); return False
    return True
def loop():
    """프로그램이 켜져 있는 동안 받기. 예약 작업과 겹치지 않게 같은 잠금을 쓴다"""
    from . import jobs
    while True:
        c = conf()
        if not (c["recv"] or c["send"] or c["pair"]) or not vault.have().get("tg"): time.sleep(5); continue
        try:
            with jobs.Lock("telegram"): ok = tick(25)
        except jobs.Busy: ok = False
        except Exception as e: conf(err=type(e).__name__); ok = False
        time.sleep(1 if ok else 30)
def view():
    """화면에 보여 줄 상태. 토큰과 계정 번호는 넣지 않는다"""
    c = conf(); b = brief(); s = c["sent"]; return dict(have=vault.have().get("tg"), recv=c["recv"], send=c["send"], reply=c["reply"], linked=bool(c["ok"]), name=c["name"], bot=c["bot"], pair=c["pair"] and dict(c=c["pair"]["c"], until=c["pair"]["until"]), wait=c["wait"] and dict(name=c["wait"]["name"], user=c["wait"]["user"]), err=c["err"], at=c["at"], gap=c.get("gap"), sent=list(s.items())[-6:], pick=(pickmsg((picks() or {}).get("k")) or {}).get("text"), brief=b, times=place.machine().get("brief") or "07:10,17:10")
if __name__ == "__main__": db.init(); sys.exit(0 if tick() else 1)
