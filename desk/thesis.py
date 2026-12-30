"""개인용 가설 실행: 엔진은 공개판과 같고, 저장만 내 PC 의 SQLite 에 한다. 내가 쓴 질문도 함께 판정한다.  python -m desk.thesis"""
import json, os, sys
from . import db, place
os.environ.setdefault("TD_OUT", str(place.OUT)); os.environ.setdefault("TD_CACHE", str(place.CACHE)); os.environ.setdefault("TD_STATE", str(place.STATE)); sys.path.insert(0, str(place.APP / "pipeline"))
class SqlStore:
    """가설 한 줄과 전망 이력을 나눠 둔다. 한 번 쓴 전망(판)은 고치지 않는다"""
    def load(s):
        with db.use() as c:
            V = {}
            for i, d in c.execute("select id, data from hypover order by id, no"): V.setdefault(i, []).append(json.loads(d))
            H = {i: {**json.loads(d), "vers": V.get(i, [])} for i, d in c.execute("select id, data from hypo")}
        return H, db.meta("thesis") or {}
    def save(s, H, meta):
        with db.use() as c:
            c.execute("begin immediate")
            for h in H.values():
                d = json.dumps({k: v for k, v in h.items() if k != "vers"}, ensure_ascii=False, separators=(",", ":"))
                c.execute("insert into hypo values(?,?,?,?,?,?,?,?,?,?,?,?) on conflict(id) do update set st=excluded.st, res=excluded.res, data=excluded.data", (h["id"], h["kind"], h["rule"], h["ver"], h["mk"], h["obj"], h["t0"], h["due"], h["st"], h.get("res"), h["made"], d))
                c.executemany("insert or ignore into hypover values(?,?,?,?,?)", [(h["id"], v["no"], v["asof"], v["ts"], json.dumps(v, ensure_ascii=False, separators=(",", ":"))) for v in h["vers"]])
        db.meta("thesis", meta)
    def past(s): return []
def flow():
    """종목별 외국인+기관합계 순매수(원). 기관 하위 항목은 더하지 않는다"""
    o = {}
    with db.use() as c:
        ex = {r[0]: r[1] for r in c.execute("select code, mk from stock")}
        for code, dt, a, b in c.execute("select code, dt, a_frg, a_org from flow where a_frg is not null and a_org is not null"):
            v = (a + b) * 1e6; d = f"{dt[:4]}-{dt[4:6]}-{dt[6:]}"
            for e in (".KS", ".KQ"): o.setdefault(code + e, {})[d] = v
    return o
def main():
    db.init(); from thesis import run; p = db.personal()["data"] or {}; m = place.machine()
    run.go(SqlStore(), hy=p.get("hy"), flow=flow(), marks=p.get("hyst"), cfg=p.get("hycfg"))
if __name__ == "__main__": main()
