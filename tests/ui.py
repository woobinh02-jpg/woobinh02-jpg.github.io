"""브라우저 동작 점검.  python tests/ui.py [주소]   (기본 http://localhost:8123/ , web 폴더를 띄워 두고 실행. playwright 필요)"""
import json, pathlib, sys, tempfile
from playwright.sync_api import sync_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8123/"; R = []
def ok(name, c, note=""): R.append(bool(c)); print("통과" if c else "실패", name, note if not c else "")
with sync_playwright() as p:
    b = p.chromium.launch(); c = b.new_context(viewport=dict(width=1440, height=900), accept_downloads=True); g = c.new_page(); err = []; sent = []
    g.on("pageerror", lambda e: err.append(str(e)[:200])); g.on("console", lambda m: err.append(m.text[:200]) if m.type == "error" else None); g.on("request", lambda r: sent.append((r.method, r.url)))
    g.on("dialog", lambda d: d.accept("시험 그룹") if d.type == "prompt" else d.accept())
    go = lambda h: (g.goto(BASE + "#" + h), g.wait_for_selector("main h1"), g.wait_for_timeout(900))
    T = lambda s: g.locator(s).first.inner_text()
    go("today"); ok("홈: 주도주 표", g.locator("#w-lead tbody tr").count() == 8)
    for h, k in (("today", "today"), ("market", "market"), ("macro", "macro"), ("stock", "stock"), ("thesis", "notes"), ("feed", "feed"), ("sector-kr-semi", "sectors"), ("stock-005930", "stock"), ("sector", "sectors"), ("news", "feed")):
        go(h); g.reload(); g.wait_for_selector("main h1"); ok(f"예전 주소 #{h} 새로고침", g.locator(f"#nav a[data-tab={k}][aria-current]").count() == 1)
    go("scan"); n = g.locator("#scgrid tbody tr").count(); ok("탐색기 TOP 30", n == 30, n)
    full = g.evaluate("[...document.querySelectorAll('#scgrid tbody tr')].map(r=>[r.dataset.pick,r.cells[0].innerText.trim()])")
    g.select_option('[data-f="scan.sec"]', index=1); g.wait_for_timeout(300); sub = g.evaluate("[...document.querySelectorAll('#scgrid tbody tr')].map(r=>[r.dataset.pick,r.cells[0].innerText.trim()])"); ok("필터해도 전체 순위 유지", all(x in full for x in sub)); g.click("[data-scanreset]"); g.wait_for_timeout(200)
    for k in "new first day2 run corr def vol rs chg risk ipo my top".split(): g.click(f'[data-v="scan.pre={k}"]'); g.wait_for_timeout(120); ok(f"조건 묶음 {k}", g.locator(f'[data-v="scan.pre={k}"][aria-pressed=true]').count() == 1)
    g.click('[data-v="scan.pre=vol"]'); g.click('[data-sort="scan:vr"]'); g.wait_for_timeout(200); g.evaluate("scrollTo(0,300)"); g.wait_for_timeout(200); s = g.locator("#scgrid tbody tr").first.get_attribute("data-pick"); y0 = g.evaluate("scrollY")
    g.locator("#scgrid a.nmk").first.click(); g.wait_for_timeout(1000); ok("종목 상세로 이동", "#stock-" in g.url); g.go_back(); g.wait_for_timeout(1200)
    ok("뒤로가기: 필터·정렬 유지", g.locator('[data-v="scan.pre=vol"][aria-pressed=true]').count() == 1 and g.locator("#scgrid tbody tr").first.get_attribute("data-pick") == s); ok("뒤로가기: 스크롤 유지", abs(g.evaluate("scrollY") - y0) < 5, (y0, g.evaluate("scrollY")))
    g.click("[data-scanreset]"); g.wait_for_timeout(300); g.locator(".scb").first.click(); g.wait_for_timeout(1500); ok("상세 패널: 점수 근거 7항목", g.locator("#panel .cp").count() == 7); ok("상세 패널: 차트 2개", g.locator("#panel .lc svg").count() == 2); g.keyboard.press("Escape"); ok("Esc로 패널 닫기", g.locator("#panel").is_hidden())
    i0 = g.locator("#scgrid [data-star]").first.get_attribute("data-star"); g.locator("#scgrid [data-star]").first.click(); g.reload(); g.wait_for_selector("#scgrid"); g.wait_for_timeout(400); ok("별표 새로고침 뒤 유지", g.locator(f'#scgrid [data-star="{i0}"][aria-pressed=true]').count() == 1)
    go("watch"); ok("관심목록 표시", g.locator(".wl tbody tr").count() == 1); g.click("[data-gnew]"); g.wait_for_timeout(300); g.click("[data-iadd]"); g.fill("#sq", "SK하이닉스"); g.locator("[data-pk]").first.click(); g.fill("#sq", "반도체 바스켓"); g.locator("[data-pk]").first.click(); g.fill("#sq", "ZZZZ9"); g.locator("[data-raw]").click(); g.wait_for_timeout(500)
    ok("그룹에 종목·섹터·미수집 종목 추가", g.locator(".wl tbody tr").count() == 3); ok("미수집 종목은 수집 대기", g.locator(".wl .chip.pv").count() == 1); g.locator(".memo").first.fill("비공개 메모 7731"); g.locator('[data-mv="1:-1"]').click(); g.wait_for_timeout(300); ok("순서 바꾸기", "반도체" in g.locator(".wl tbody tr").first.inner_text()); g.reload(); g.wait_for_selector(".wl"); ok("그룹·메모 유지", "7731" in str(g.evaluate("[...document.querySelectorAll('.memo')].map(e=>e.value)"))); g.wait_for_timeout(900); ok("그룹 성과 차트", g.locator("#gpc svg").count() == 1)
    go("stock-000660"); g.locator("main [data-cmp]").first.click(); g.wait_for_timeout(1500); lg = T(".lg"); ok("SK하이닉스·반도체·코스피 비교", "SK하이닉스" in lg and "반도체" in lg and g.locator('[data-f="cmp.b"]').input_value() == "^KS11", lg)
    for n in ("20", "120", "ytd"):
        g.click(f'[data-v="cmp.n={n}"]'); g.wait_for_timeout(600)
        for m, r in (("ex", 1), ("rs", 2)):
            g.click(f'[data-v="cmp.mode={m}"]'); g.wait_for_timeout(500); a = g.locator(".lg b").first.inner_text().rstrip("%p"); col = {"20": 3, "120": 5, "ytd": 7}[n]; t = g.evaluate(f"document.querySelector('#cmpt tbody').rows[{r}].cells[{col}].innerText").rstrip("%p").replace("−", "-").replace("+", ""); ok(f"차트와 표 일치 {n} {m}", abs(float(a) - float(t)) < .11, (a, t))
    old = T("#cmpt"); g.select_option('[data-f="cmp.b"]', "^GSPC"); g.wait_for_timeout(1000); ok("벤치마크를 바꾸면 표도 바뀐다", T("#cmpt") != old); ok("한·미 혼합 비교는 전날 값 안내", "전날 값" in T("#cmpn"))
    go("replay"); d = g.locator("#rpd").input_value(); txt = T("#rp"); ok("복기: 처음엔 결과 숨김", g.locator(".aft").count() == 0 and "이후 결과 보기" in txt); g.locator("[data-rpc]").first.click(); g.wait_for_timeout(900); lab = g.locator("#rpch svg").get_attribute("aria-label"); ok("복기 차트는 그날까지만", d in lab and "까지" in lab, lab); g.locator("[data-close]").click(); g.click("[data-reveal]"); g.wait_for_timeout(700); ok("이후 결과 공개", g.locator(".aft").count() > 100); ok("끝나지 않은 기간은 미확정", "미확정" in T("#rp"))
    go("replay"); g.click('[data-v="rep.view=study"]'); g.wait_for_timeout(700); ok("조건별 성과 표", g.locator("#rp tbody tr").count() >= 12)
    go("sectors"); g.click('[data-v="sec.tab=heat"]'); g.wait_for_timeout(600); ok("히트맵", g.locator("#tree button").count() > 200); g.screenshot(path="/tmp/heat.png"); g.click('[data-v="sec.tab=rot"]'); g.wait_for_timeout(1500); ok("순환 차트", g.locator(".rp").count() == 10); g.screenshot(path="/tmp/rot.png")
    g.click('[data-v="sec.kind=etf"]'); g.wait_for_timeout(1500); ok("순환 차트 ETF", g.locator(".rp").count() >= 10); g.click('[data-v="sec.tab=chg"]'); g.wait_for_timeout(300); ok("교체 기록", g.locator(".plain li").count() > 5)
    go("notes"); g.locator("[data-noteon]").first.click(); g.fill("[name=title]", "시험 가설"); g.click("#tg"); g.fill("#ip input", "SK하이닉스"); g.locator("[data-ip]").first.click(); g.fill("[name=inv]", "20일선 이탈"); g.fill("[name=review]", "2026-01-02"); g.locator("#dlg .btn.pr").click(); g.wait_for_timeout(400); ok("가설 저장, 검토일 지난 표시", "검토 필요" in T(".nt")); go("today"); ok("홈에 검토할 가설", "시험 가설" in T("#w-hyp"))
    go("trades"); g.click("[data-tadd]"); g.click("#tt"); g.fill("#ip input", "SK하이닉스"); g.locator("[data-ip]").first.click(); r = g.locator(".fr"); day = d
    for k, (pr, q) in enumerate(((100, 10), (120, 10))): r.nth(k).locator("[name=price]").fill(str(pr)); r.nth(k).locator("[name=qty]").fill(str(q)); r.nth(k).locator("[name=fd]").fill(day)
    g.click("#sb"); g.wait_for_timeout(700); ok("당시 순위 불러오기", "재구성" in T("#sn") or "저장본" in T("#sn"), T("#sn")); g.locator("#dlg form .btn.pr").last.click(); g.wait_for_timeout(500); ok("매매 통계", "+20.00%" in T("main") and "소표본" in T("main"))
    with g.expect_download() as dl: g.click("[data-tcsv]")
    f = dl.value.path(); g.locator("[data-tedit]").first.click(); g.click("#td"); g.wait_for_timeout(300); g.set_input_files("#tin", files=[dict(name="a.csv", mimeType="text/csv", buffer=pathlib.Path(f).read_bytes())]); g.wait_for_timeout(600); ok("매매 CSV 왕복", "+20.00%" in T("main"))
    go("settings")
    with g.expect_download() as dl: g.click("[data-bk]")
    raw = pathlib.Path(dl.value.path()).read_bytes(); ok("백업에 개인 기록 포함", "7731".encode() in raw); g.evaluate("localStorage.removeItem('td.v1')"); g.reload(); g.wait_for_selector("#imp", state="attached"); g.wait_for_timeout(500); g.set_input_files("#imp", files=[dict(name="b.json", mimeType="application/json", buffer=raw)]); g.wait_for_timeout(300); g.click("#im1"); g.wait_for_timeout(400); go("watch"); ok("백업 복원", g.locator(".gtabs button").count() == 3)
    go("settings")
    with g.expect_download() as dl: g.click("[data-wcsv]")
    cs = pathlib.Path(dl.value.path()).read_bytes(); g.evaluate("localStorage.removeItem('td.v1')"); g.reload(); g.wait_for_selector("#wimp", state="attached"); g.wait_for_timeout(500); g.set_input_files("#wimp", files=[dict(name="w.csv", mimeType="text/csv", buffer=cs)]); g.wait_for_timeout(500); go("watch"); ok("관심목록 CSV 왕복", g.locator(".gtabs button").count() == 3 and "4" in str(g.evaluate("JSON.parse(localStorage['td.v1']).groups.reduce((a,g)=>a+g.items.length,0)")))
    go("settings"); g.select_option("#af [name=k]", "rk"); g.select_option("#af [name=op]", "<="); g.fill("#af [name=x]", "300"); g.locator("#af button").click(); g.wait_for_timeout(400); ok("알림 조건과 표시", g.locator("[data-badge]").inner_text() not in ("", "0")); g.locator('[data-w="strength"]').first.fill("40"); g.locator('[data-w="strength"]').first.press("Tab"); go("scan"); g.wait_for_timeout(900); ok("내 산식 열", "내 점수" in T("#scgrid thead")); off = g.evaluate("[...document.querySelectorAll('#scgrid tbody tr')].map(r=>[r.dataset.pick,r.cells[0].innerText.trim()])"); ok("내 산식이 공식 순위를 바꾸지 않음", off == full)
    go("today"); g.click('[data-v="home.edit=1"]'); g.wait_for_timeout(200); g.uncheck('[data-wt-on="news"]'); g.wait_for_timeout(200); g.reload(); g.wait_for_selector("#w-sum"); ok("위젯 숨기기 유지", g.locator("#w-news").count() == 0)
    g.click("#theme"); g.click("#hue"); g.reload(); g.wait_for_selector("main h1"); ok("밝은 화면·색 전환 유지", g.evaluate("[document.documentElement.dataset.theme,document.documentElement.dataset.hue].join()") == "light,global")
    ok("개인 기록을 밖으로 보내지 않음", all(m == "GET" and "7731" not in u for m, u in sent), [x for x in sent if x[0] != "GET"][:3]); ok("콘솔 오류 없음", not err, sorted(set(err))[:5])
    # 자료 실패: 탐색 자료만 없을 때와 전체 실패
    c2 = b.new_context(viewport=dict(width=390, height=844), is_mobile=True, has_touch=True); q = c2.new_page(); q.route("**/data/scan/**", lambda r: r.abort()); q.goto(BASE + "#scan"); q.wait_for_selector("main h1"); q.wait_for_timeout(600); ok("탐색 자료 실패 문구", q.locator("[data-state=fail]").count() > 0); q.goto(BASE + "#today"); q.wait_for_timeout(700); ok("탐색 자료가 없어도 홈은 열림", "코스피" in q.inner_text("main") or "미국 10년" in q.inner_text("main"))
    q.unroute("**/data/scan/**"); q.reload(); q.wait_for_timeout(1500); q.locator("#w-lead tr[data-pick] td").first.click(); q.wait_for_timeout(900); ok("모바일 패널 전체 화면", q.evaluate("document.querySelector('#panel').getBoundingClientRect().width") == 390); q.locator("[data-panelclose]").click(); q.click("#moreb"); q.wait_for_timeout(400); ok("모바일 더보기 메뉴", q.evaluate("document.querySelector('#nav').getBoundingClientRect().left") == 0)
    for h in "today market macro sectors flow scan stock watch compare notes thesis replay monthly trades feed settings stock-000660 sector-kr-semi".split():
        q.goto(BASE + "#" + h); q.wait_for_timeout(900); w = q.evaluate("document.documentElement.scrollWidth"); ok(f"모바일 가로 밀림 없음 #{h}", w <= 390, w)
    b.close()
print(f"\n{sum(R)}/{len(R)} 통과"); sys.exit(0 if all(R) else 1)
