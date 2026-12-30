"""인증키 보관. Windows 에서는 자격 증명 관리자, 다른 운영체제에서는 환경변수(읽기만). 값은 화면·로그·백업에 내보내지 않는다."""
import ctypes, os, re
PREFIX = "ThesisDesk/"
NAMES = {"Kiwoom/appkey", "Kiwoom/secretkey", "Api/DART_API_KEY", "Api/ECOS_API_KEY", "Api/FRED_API_KEY", "Api/DATA_GO_KR_SERVICE_KEY", "Api/KOSIS_API_KEY", "Api/EIA_API_KEY", "Telegram/token", "Backup/key"}
class VaultError(Exception): pass
class WinVault:
    def __init__(s):
        from ctypes import wintypes as W
        class CRED(ctypes.Structure):
            _fields_ = [("Flags", W.DWORD), ("Type", W.DWORD), ("TargetName", W.LPWSTR), ("Comment", W.LPWSTR), ("LastWritten", W.FILETIME), ("BlobSize", W.DWORD), ("Blob", ctypes.POINTER(ctypes.c_char)), ("Persist", W.DWORD), ("AttrCount", W.DWORD), ("Attrs", ctypes.c_void_p), ("Alias", W.LPWSTR), ("UserName", W.LPWSTR)]
        s.C, a = CRED, ctypes.WinDLL("advapi32", use_last_error=True); s.a = a
        a.CredWriteW.argtypes = [ctypes.POINTER(CRED), W.DWORD]; a.CredWriteW.restype = W.BOOL
        a.CredReadW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.POINTER(ctypes.POINTER(CRED))]; a.CredReadW.restype = W.BOOL
        a.CredDeleteW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD]; a.CredDeleteW.restype = W.BOOL
        a.CredFree.argtypes = [ctypes.c_void_p]; a.CredFree.restype = None
    def set(s, name, value):
        assert name in NAMES; b = value.encode(); buf = ctypes.create_string_buffer(b, len(b)); c = s.C()
        c.Type, c.TargetName, c.UserName, c.Comment, c.Persist = 1, PREFIX + name, "ThesisDesk", "Market Screener 개인용", 2      # 2 = 이 PC 의 이 사용자만
        c.BlobSize, c.Blob = len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))
        if not s.a.CredWriteW(ctypes.byref(c), 0): raise VaultError(f"자격 증명 관리자에 저장하지 못했습니다(Windows 오류 {ctypes.get_last_error()}).")
        if s.get(name) != value: raise VaultError("저장한 값을 다시 확인하지 못했습니다.")
    def get(s, name):
        p = ctypes.POINTER(s.C)()
        if not s.a.CredReadW(PREFIX + name, 1, 0, ctypes.byref(p)):
            e = ctypes.get_last_error()
            if e == 1168: return None
            raise VaultError(f"자격 증명 관리자를 읽지 못했습니다(Windows 오류 {e}).")
        try: return ctypes.string_at(p.contents.Blob, p.contents.BlobSize).decode()
        finally: s.a.CredFree(p)
    def delete(s, name): return bool(s.a.CredDeleteW(PREFIX + name, 1, 0))
class EnvVault:
    """NAS·리눅스용: THESIS_SECRET_KIWOOM_APPKEY 같은 환경변수에서 읽기만 한다"""
    def key(s, n): return "THESIS_SECRET_" + re.sub(r"\W", "_", n.replace("Api/", "")).upper()
    def get(s, n): return os.environ.get(s.key(n)) or None
    def set(s, n, v): raise VaultError("이 운영체제에서는 환경변수로 등록하세요: " + s.key(n))
    def delete(s, n): return False
def open_vault(): return WinVault() if os.name == "nt" else EnvVault()
def have(v=None):
    """등록 여부만. 값은 돌려주지 않는다"""
    v = v or open_vault()
    try: g = {n: bool(v.get(n)) for n in NAMES}
    except VaultError: g = {n: False for n in NAMES}
    return dict(kiwoom=g["Kiwoom/appkey"] and g["Kiwoom/secretkey"], dart=g["Api/DART_API_KEY"], ecos=g["Api/ECOS_API_KEY"], fred=g["Api/FRED_API_KEY"], portal=g["Api/DATA_GO_KR_SERVICE_KEY"], kosis=g["Api/KOSIS_API_KEY"], eia=g["Api/EIA_API_KEY"], tg=g["Telegram/token"], backup=g["Backup/key"])
