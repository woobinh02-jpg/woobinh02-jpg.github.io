"""내 PC 창으로 받는 입력(키 파일, 키, 복구 암호, 폴더). 웹 화면에는 값을 보내지 않는다.  python -m desk.dialogs kiwoom|data|folder|password|restore"""
import json, pathlib, sys, time
from . import db, kiwoom as K, place, vault
def out(ok, msg, **k): db.meta("dialog", dict(what=sys.argv[1], ok=int(ok), msg=msg, at=int(time.time()), **k))
def root():
    import tkinter as tk
    r = tk.Tk(); r.withdraw(); r.title("Market Screener"); r.attributes("-topmost", True); r.update(); return r
def form(r, title, text, fields, check):
    """fields: [(이름, 가리기)]. check(값들) 이 오류 문구를 돌려주면 창을 유지한다"""
    import tkinter as tk
    w = tk.Toplevel(r); w.title(title); w.attributes("-topmost", True); w.resizable(False, False); tk.Label(w, text=text, justify="left", wraplength=430, padx=18, pady=12).grid(columnspan=2, sticky="w"); E = []
    for i, (n, hide) in enumerate(fields, 1): tk.Label(w, text=n, padx=18).grid(row=i, column=0, sticky="w"); e = tk.Entry(w, width=38, show="●" if hide else ""); e.grid(row=i, column=1, padx=(0, 18), pady=4); E.append(e)
    er = tk.Label(w, fg="#c0392b", wraplength=430, justify="left"); er.grid(columnspan=2, sticky="w", padx=18); res = []
    def go(*_):
        v = [e.get().strip() for e in E]; w.config(cursor="watch"); w.update(); m = check(v); w.config(cursor="")
        if m: er.config(text=m)
        else: res.append(v); w.destroy()
    b = tk.Frame(w); b.grid(columnspan=2, sticky="e", padx=18, pady=12); tk.Button(b, text="취소", width=9, command=w.destroy).pack(side="left", padx=6); tk.Button(b, text="확인", width=9, command=go).pack(side="left"); w.bind("<Return>", go); w.bind("<Escape>", lambda e: w.destroy()); w.protocol("WM_DELETE_WINDOW", w.destroy); E[0].focus_force(); r.wait_window(w); return res[0] if res else None
def kiwoom(r):
    from tkinter import filedialog, messagebox
    f = filedialog.askopenfilenames(parent=r, title="키움 키 파일 2개 고르기 (appkey, secretkey). Ctrl 을 누른 채 두 개를 누르세요", filetypes=[("텍스트 파일", "*.txt"), ("모든 파일", "*.*")])
    if not f: return out(0, "취소했습니다")
    ak, sk = K.pick_pair([pathlib.Path(x) for x in f]); api = K.Kiwoom(ak, sk).login()              # 먼저 키움에 확인하고, 통과한 키만 저장한다
    try: v = vault.open_vault(); v.set("Kiwoom/appkey", ak); v.set("Kiwoom/secretkey", sk)
    finally: api.logout()
    out(1, "키움에 확인한 뒤 Windows 자격 증명 관리자에 저장했습니다"); messagebox.showinfo("키움 연결", "저장했습니다. 화면에서 '연결 테스트'를 누르세요.\n\n키 파일 원본은 그대로 두었습니다. 다른 사람이 볼 수 없는 곳에 보관하세요.", parent=r)
def data(r):
    import re, urllib.request, urllib.parse
    v = vault.open_vault(); N = [("DART_API_KEY", "DART (공시·실적)", r"[0-9a-f]{40}"), ("ECOS_API_KEY", "한국은행 ECOS", r"[A-Z0-9]{20}"), ("FRED_API_KEY", "FRED (미국 지표)", r"[0-9a-f]{32}"), ("DATA_GO_KR_SERVICE_KEY", "공공데이터포털 (수출·증시자금)", r"[\w%+/=\-]{30,200}"), ("KOSIS_API_KEY", "KOSIS (제조업 재고)", r"[\w=+/]{20,100}"), ("EIA_API_KEY", "EIA (미국 에너지)", r"[0-9A-Za-z]{30,60}")]
    def test(n, x):
        if n == "DATA_GO_KR_SERVICE_KEY": return None              # 자료마다 활용 신청이 따로라 한 번의 호출로 맞는 키인지 가를 수 없다. 실제 받기 결과는 데이터 연결 현황에서 확인한다
        u = {"DART_API_KEY": "https://opendart.fss.or.kr/api/company.json?" + urllib.parse.urlencode(dict(crtfc_key=x, corp_code="00126380")), "ECOS_API_KEY": f"https://ecos.bok.or.kr/api/KeyStatisticList/{x}/json/kr/1/1", "FRED_API_KEY": "https://api.stlouisfed.org/fred/series?" + urllib.parse.urlencode(dict(series_id="GDP", api_key=x, file_type="json")), "KOSIS_API_KEY": "https://kosis.kr/openapi/statisticsSearch.do?" + urllib.parse.urlencode(dict(method="getList", apiKey=x, format="json", jsonVD="Y", searchNm="제조업", resultCount=1)), "EIA_API_KEY": "https://api.eia.gov/v2/petroleum?" + urllib.parse.urlencode(dict(api_key=x))}[n]
        try: t = urllib.request.urlopen(u, timeout=20).read().decode("utf-8", "replace")
        except Exception as e: return "연결하지 못했습니다" if getattr(e, "code", 0) not in (400, 401, 403) else "제공처가 키를 거절했습니다"
        return None if {"DART_API_KEY": '"000"', "ECOS_API_KEY": "KeyStatisticList", "FRED_API_KEY": "seriess", "KOSIS_API_KEY": "TBL_ID", "EIA_API_KEY": "routes"}[n] in t else "제공처가 키를 거절했습니다"
    def check(x):
        if not any(x): return "하나 이상 입력하세요. 비워 둔 칸은 바꾸지 않습니다."
        for (n, t, p), a in zip(N, x):
            if a and not re.fullmatch(p, a): return f"{t} 키의 형식이 예상과 다릅니다."
        for (n, t, p), a in zip(N, x):
            if a and (m := test(n, a)): return f"{t}: {m}"
        for (n, t, p), a in zip(N, x):
            if a: v.set("Api/" + n, a)
    h = vault.have(v); ok = form(r, "공시·지표 키 등록", "각 기관에서 받은 키를 붙여 넣으세요(Ctrl+V). 제공처에 확인한 뒤 이 PC의 자격 증명 관리자에만 저장합니다. 비워 둔 칸은 지금 상태를 유지합니다.", [(f"{t}{' (등록됨)' if h[k] else ''}", True) for (n, t, p), k in zip(N, ("dart", "ecos", "fred", "portal", "kosis", "eia"))], check); out(bool(ok), "키를 저장했습니다" if ok else "취소했습니다")
    if ok:                                                        # 넣은 키가 바로 쓰이도록 이어서 받는다
        import subprocess
        from . import place
        subprocess.Popen([place.python(), "-m", "desk.jobs", "econ", "extra"], cwd=place.APP, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def telegram(r):
    import re, urllib.request
    v = vault.open_vault()
    def check(x):
        if not re.fullmatch(r"\d{6,12}:[\w-]{30,60}", x[0]): return "봇 토큰의 형식이 예상과 다릅니다. BotFather가 준 글자를 그대로 붙여 넣으세요."
        try: ok = b'"ok":true' in urllib.request.urlopen(f"https://api.telegram.org/bot{x[0]}/getMe", timeout=20).read()
        except Exception as e: return "텔레그램이 토큰을 거절했습니다" if getattr(e, "code", 0) in (401, 404) else "텔레그램에 연결하지 못했습니다"
        if not ok: return "텔레그램이 토큰을 거절했습니다"
        v.set("Telegram/token", x[0])
    ok = form(r, "텔레그램 봇 토큰 등록", "BotFather에게 받은 토큰을 붙여 넣으세요(Ctrl+V). 이 PC의 자격 증명 관리자에만 저장하고 화면·기록·백업에는 남기지 않습니다.", [("봇 토큰", True)], check); out(bool(ok), "봇 토큰을 저장했습니다" if ok else "취소했습니다")
def folder(r):
    from tkinter import filedialog, messagebox
    d = filedialog.askdirectory(parent=r, title="백업을 저장할 폴더", initialdir=place.machine()["backup"])
    if not d: return out(0, "취소했습니다")
    p = pathlib.Path(d); t = p / ".thesis-write-test"
    if p == place.DATA or place.DATA in p.parents or place.APP in p.parents or p == place.APP: raise K.Stop("프로그램이나 자료 폴더 안은 고를 수 없습니다.")
    try: t.write_text("x"); t.unlink()
    except OSError: raise K.Stop("그 폴더에 쓸 수 없습니다.") from None
    sync = any(x in str(p).lower() for x in ("onedrive", "google drive", "googledrive", "내 드라이브", "my drive", "dropbox", "icloud"))
    if sync and not messagebox.askyesno("동기화 폴더", "클라우드와 동기화되는 폴더로 보입니다. 여기에 두면 암호화된 백업 파일이 그 서비스로 올라갑니다. 계속할까요?", parent=r): return out(0, "취소했습니다")
    place.machine(backup=str(p)); out(1, "백업 폴더를 바꿨습니다. 전에 만든 백업은 옛 폴더에 그대로 있습니다", sync=int(sync))
def password(r):
    from . import backup as B
    def check(x):
        if len(x[0]) < 10: return "10자 이상으로 정하세요."
        if x[0] != x[1]: return "두 칸이 다릅니다."
        B.set_password(vault.open_vault(), x[0])
    ok = form(r, "복구 암호 정하기", "노트북이 바뀌었을 때 백업을 여는 유일한 암호입니다. 이 프로그램도 암호를 알려 줄 수 없으니 종이나 비밀번호 관리자에 따로 적어 두세요. 암호를 바꾸면 전에 만든 백업은 예전 암호로 열립니다.", [("복구 암호", True), ("한 번 더", True)], check); out(bool(ok), "복구 암호를 정했습니다" if ok else "취소했습니다")
def restore(r):
    from tkinter import filedialog
    from . import backup as B
    f = filedialog.askopenfilename(parent=r, title="복원할 백업 파일", initialdir=place.machine()["backup"], filetypes=[("Market Screener 백업", "*.tdbk")])
    if not f: return out(0, "취소했습니다")
    def check(x):
        try: B.prepare(f, x[0])
        except B.BackupError as e: return str(e)
    ok = form(r, "복구 암호", f"{pathlib.Path(f).name}\n확인을 누르면 파일을 풀어 검사합니다. 지금 자료는 아직 바뀌지 않습니다.", [("복구 암호", True)], check); out(bool(ok), "백업을 검사했습니다. 화면에서 내용을 보고 복원을 누르세요" if ok else "취소했습니다")
def main():
    db.init(); w = sys.argv[1]; r = None
    try: r = root(); dict(kiwoom=kiwoom, data=data, telegram=telegram, folder=folder, password=password, restore=restore)[w](r)
    except ImportError: out(0, "이 PC의 파이썬에 창 기능(tkinter)이 없습니다. python.org 에서 받은 파이썬으로 다시 설치하세요.")
    except (K.Stop, vault.VaultError) as e:
        out(0, str(e))
        if r: from tkinter import messagebox; messagebox.showwarning("Market Screener", str(e), parent=r)
    except Exception as e: out(0, f"예상하지 못한 문제입니다({type(e).__name__})")
if __name__ == "__main__": main()
