"""반복되는 주제 찾기: 사건 단위로 묶은 뉴스·공시에서 업종과 종목별 고유 사건 수를 세고, 지난 비교일의 같은 시각까지와 견준다 → topics.json
전재 기사는 이미 한 사건으로 묶여 있다. 수집처가 늘거나 멈춘 날을 급증·급감으로 오해하지 않게 출처 수도 함께 본다."""
import paths
import datetime as D, json, statistics as ST
KST = D.timezone(D.timedelta(hours=9)); F = paths.STATE / "topics.json"; OUT = paths.OUT / "topics.json"
def update(I, now, row, st):
    """사건을 처음 본 시각과 함께 쌓는다. 45일이 지난 것은 지운다"""
    for x in I:
        if x["id"] in st: continue
        ts = x.get("at") or int(now.timestamp()); day = x.get("day") or str(D.datetime.fromtimestamp(ts, KST).date())
        if x.get("day") and x["day"] != str(now.date()): ts = int(D.datetime.fromisoformat(x["day"] + "T23:59:00+09:00").timestamp())      # 공시는 시각이 없다. 처음 본 날이 아니면 그날 끝으로 둔다
        st[x["id"]] = [day, ts, sorted({row[i][1]["s"] for i in x["ids"] if i in row and row[i][1].get("s")}), x["ids"][:4], x["src"][:6], x["kind"]]
    old = str(now.date() - D.timedelta(days=45)); return {k: v for k, v in st.items() if v[0] >= old}
def build(I, now, row, st):
    today = str(now.date()); hm = now.hour * 60 + now.minute; by = {}; src = {}
    for d, ts, secs, ids, ss, _ in st.values():
        t = D.datetime.fromtimestamp(ts, KST); src.setdefault(d, set()).update(ss)
        if d != str(t.date()) or t.hour * 60 + t.minute > hm and t.hour * 60 + t.minute != 1439: continue
        for k in [("s", x) for x in secs] + [("i", x) for x in ids]: by.setdefault(k, {}).setdefault(d, 0); by[k][d] += 1
    past = [d for d in sorted(src) if d < today and D.date.fromisoformat(d).weekday() < 5][-20:]; n0 = len(src.get(today, ())); m0 = ST.median(len(src[d]) for d in past) if past else 0; o = []
    for (t, k), v in by.items():
        n = v.get(today, 0)
        if n < 2 or len(past) >= 5 and n <= ST.median(v.get(d, 0) for d in past): continue
        med = ST.median(v.get(d, 0) for d in past) if len(past) >= 5 else None; r = row[k][1] if t == "i" and k in row else None
        ev = [x for x in I if (k in x["ids"] if t == "i" else any(i in row and row[i][1].get("s") == k for i in x["ids"])) and (x.get("day") or str(D.datetime.fromtimestamp(x["at"], KST).date())) == today]
        o.append(dict(t=t, k=k, n=n, med=med, new=med == 0, x=None if not med else round(n / med, 1), ev=[[x["id"], x["t"], x["kind"]] for x in ev[:4]], sec=k if t == "s" else r and r.get("s"), kinds=sorted({x["kind"] for x in ev})))
    return dict(at=int(now.timestamp()), day=today, hm=now.strftime("%H:%M"), days=len(past), src=[n0, m0], thin=bool(len(past) >= 5 and m0 and n0 < .6 * m0), list=sorted(o, key=lambda x: (-(x["n"] - (x["med"] or 0)), x["k"]))[:40])
def run(I, now, row):
    try: st = json.loads(F.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    st = update(I, now, row, st); F.parent.mkdir(parents=True, exist_ok=True); w = lambda p, x: (t := p.with_name(p.name + ".tmp"), t.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"), paths.swap(t, p)); w(F, st); r = build(I, now, row, st); w(OUT, r); print("주제", len(r["list"]), "비교일", r["days"])
