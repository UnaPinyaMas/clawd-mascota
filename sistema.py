"""Todo lo que habla con Windows: área de trabajo, ventanas abiertas, inactividad, app en primer plano,
uso de CPU, pantalla completa, arranque con Windows, instancia única, icono de la bandeja y configuración.
Solo usa la biblioteca estándar (ctypes y winreg)."""
import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import winreg
from pathlib import Path

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi
shell32 = ctypes.windll.shell32

LRESULT = ctypes.c_ssize_t
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetForegroundWindow.restype = wt.HWND
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HMONITOR
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.LoadImageW.restype = wt.HANDLE
user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPVOID]
user32.LoadIconW.restype = wt.HICON
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, wt.LPVOID, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CreateMutexW.restype = wt.HANDLE
kernel32.GetModuleHandleW.restype = wt.HMODULE


def reloj_preciso(activar=True):
    """Reloj de Windows a 1 ms. Por defecto va a 15,6 ms y un "espera 16 ms" acaba siendo 31 ms (~32 fps)."""
    winmm = ctypes.windll.winmm
    (winmm.timeBeginPeriod if activar else winmm.timeEndPeriod)(1)


def area_de_trabajo():
    r = wt.RECT()
    user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
    return r.left, r.top, r.right, r.bottom


def cursor():
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


# ---------- ventanas como plataformas ----------
_EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [_EnumWindowsProc, wt.LPARAM]
_CLASES_IGNORADAS = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW",
                     "Windows.UI.Core.CoreWindow", "NotifyIconOverflowWindow"}


def _rect(hwnd):
    """Rectángulo visible de la ventana (sin la sombra invisible de Windows 10/11)."""
    r = wt.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:  # EXTENDED_FRAME_BOUNDS
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def rect_ventana(hwnd):
    """Dónde está ahora una ventana concreta, o None si ya no se ve. Es barato: se puede llamar cada fotograma."""
    if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return None
    l, t, r, b = _rect(hwnd)
    return (l, t, r, b) if r > l else None


def _oculta(hwnd):
    v = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), ctypes.sizeof(v))         # DWMWA_CLOAKED
    return v.value != 0


def ventanas_visibles(propio_pid):
    """Ventanas normales que se ven, de la de más arriba a la de más abajo: [(hwnd, l, t, r, b)]."""
    res = []
    pid = wt.DWORD()
    clase = ctypes.create_unicode_buffer(256)

    def mirar(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == propio_pid or user32.GetWindowLongW(hwnd, -20) & 0x80:   # GWL_EXSTYLE, WS_EX_TOOLWINDOW
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        user32.GetClassNameW(hwnd, clase, 256)
        if clase.value in _CLASES_IGNORADAS or _oculta(hwnd):
            return True
        l, t, r, b = _rect(hwnd)
        if r - l >= 120 and b - t >= 60:
            res.append((hwnd, l, t, r, b))
        return True

    user32.EnumWindows(_EnumWindowsProc(mirar), 0)
    return res


def plataformas(ventanas, techo):
    """Trozos del borde de arriba de cada ventana que no tapa otra de encima: [(hwnd, x0, x1, y, izquierda)]."""
    res = []
    for i, (h, l, t, r, b) in enumerate(ventanas):
        if t <= techo + 20:                       # maximizada o pegada arriba: para eso ya está el techo
            continue
        tramos = [(l, r)]
        for _, l2, t2, r2, b2 in ventanas[:i]:
            if t2 < t + 2 and b2 > t:             # una ventana de encima tapa esa altura
                nuevos = []
                for a, z in tramos:
                    if r2 <= a or l2 >= z:
                        nuevos.append((a, z))
                        continue
                    if l2 > a:
                        nuevos.append((a, l2))
                    if r2 < z:
                        nuevos.append((r2, z))
                tramos = nuevos
        res += [(h, a, z, t, l) for a, z in tramos if z - a >= 100]
    return res


# ---------- lo que está haciendo la persona ----------
class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def segundos_inactivo():
    li = _LASTINPUTINFO(ctypes.sizeof(_LASTINPUTINFO), 0)
    user32.GetLastInputInfo(ctypes.byref(li))
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def app_en_primer_plano():
    """(nombre del .exe en minúsculas, título de la ventana, hwnd)."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", "", None
    n = user32.GetWindowTextLengthW(hwnd)
    titulo = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, titulo, n + 1)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    h = kernel32.OpenProcess(0x1000, False, pid.value)                 # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        tam = wt.DWORD(1024)
        ruta = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, ruta, ctypes.byref(tam)):
            exe = os.path.basename(ruta.value).lower()
        kernel32.CloseHandle(h)
    return exe, titulo.value, hwnd


EDITORES = {"code.exe", "cursor.exe", "windsurf.exe", "devenv.exe", "pycharm64.exe", "idea64.exe", "rider64.exe",
            "webstorm64.exe", "clion64.exe", "studio64.exe", "sublime_text.exe", "notepad++.exe", "zed.exe",
            "windowsterminal.exe", "wt.exe", "unrealeditor.exe", "unity.exe"}
NAVEGADORES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe"}
REPRODUCTORES = {"vlc.exe", "mpc-hc64.exe", "potplayer64.exe", "potplayermini64.exe", "wmplayer.exe", "video.ui.exe"}
CHATS = {"discord.exe", "whatsapp.exe", "telegram.exe", "slack.exe", "teams.exe", "ms-teams.exe"}


def categoria_app(exe, titulo):
    """'codigo', 'video', 'musica', 'chat', 'juegos' o None."""
    t = titulo.lower()
    if exe == "spotify.exe" or any(w in t for w in ("spotify", "youtube music", "soundcloud", "deezer", "apple music")):
        return "musica"
    if exe in REPRODUCTORES or (exe in NAVEGADORES and any(w in t for w in (
            "youtube", "netflix", "twitch", "prime video", "disney+", "hbo", "max", "crunchyroll", "vimeo", "movistar+"))):
        return "video"
    if exe in EDITORES:
        return "codigo"
    if exe in CHATS:
        return "chat"
    if exe in ("steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "battle.net.exe"):
        return "juegos"
    return None


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def pantalla_completa(hwnd):
    """¿La ventana tapa el monitor entero (juego, vídeo a pantalla completa, presentación)?"""
    if not hwnd:
        return False
    clase = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, clase, 256)
    if clase.value in _CLASES_IGNORADAS:
        return False
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


class MedidorCPU:
    def __init__(self):
        self.antes = self._leer()

    @staticmethod
    def _leer():
        idle, kern, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
        return idle.value, kern.value, user.value

    def uso(self):
        """Porcentaje de CPU usado desde la última llamada."""
        i, k, u = self._leer()
        pi, pk, pu = self.antes
        self.antes = (i, k, u)
        total = (k - pk) + (u - pu)                 # el tiempo de kernel ya incluye el inactivo
        return 0.0 if total <= 0 else max(0.0, 100.0 * (1 - (i - pi) / total))


# ---------- arranque con Windows e instancia única ----------
_CLAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NOMBRE = "ClawdMascota"


def comando_arranque(script):
    if getattr(sys, "frozen", False):                # Clawd.exe: se arranca a sí mismo
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else exe}" "{script}"'


def arranque_activado():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _CLAVE_RUN) as k:
            winreg.QueryValueEx(k, _NOMBRE)
        return True
    except OSError:
        return False


def poner_arranque(activar, script):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _CLAVE_RUN, 0, winreg.KEY_SET_VALUE) as k:
        if activar:
            winreg.SetValueEx(k, _NOMBRE, 0, winreg.REG_SZ, comando_arranque(script))
        else:
            try:
                winreg.DeleteValue(k, _NOMBRE)
            except FileNotFoundError:
                pass


_mutex = None


def instancia_unica():
    """False si ya hay otro Clawd abierto (para no tener dos al arrancar con Windows y abrirlo a mano)."""
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, "Local\\ClawdMascota")
    return kernel32.GetLastError() != 183            # ERROR_ALREADY_EXISTS


# ---------- configuración ----------
RUTA_CONFIG = Path(os.environ.get("APPDATA", str(Path.home()))) / "ClawdMascota" / "config.json"
POR_DEFECTO = {
    "textos": True,                    # bocadillos con frases
    "raton": True,                     # reacciones al ratón
    "reaccionar_apps": True,           # reacciona a lo que haces (apps, inactividad, CPU)
    "ventanas": True,                  # se sube a las ventanas
    "disfraces": True,                 # va solo al armario a disfrazarse y lleva gorros de temporada
    "esconder_pantalla_completa": True,
    "actividad": "normal",             # tranquilo, normal, hiperactivo
    "cumpleanos": None,                # "DD-MM"
    "arranque_configurado": False,     # la primera vez se activa el arranque con Windows
}


def cargar_config():
    cfg = dict(POR_DEFECTO)
    try:
        cfg.update(json.loads(RUTA_CONFIG.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def guardar_config(cfg):
    try:
        RUTA_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        RUTA_CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# ---------- icono en la bandeja (junto al reloj) ----------
_WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", _WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON)]


user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.LPVOID]
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]
_MSG_BANDEJA = 0x8001                                # WM_APP + 1


class Bandeja:
    """Icono junto al reloj. Un clic solo deja `clic_pendiente` a True: abrir un menú de Tk aquí dentro
    (en mitad del aviso de Windows) cuelga Python al elegir una opción, así que lo abre el bucle de Clawd."""

    def __init__(self, ruta_icono, tip):
        self.clic_pendiente = False
        self._proc = _WNDPROC(self._wndproc)        # hay que guardarlo para que no lo borre el recolector
        hinst = kernel32.GetModuleHandleW(None)
        wc = _WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = "ClawdBandeja"
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, "ClawdBandeja", "Clawd", 0, 0, 0, 0, 0, None, None, hinst, None)
        self._msg_barra = user32.RegisterWindowMessageW("TaskbarCreated")   # si se reinicia el explorador
        icono = user32.LoadImageW(None, str(ruta_icono), 1, 0, 0, 0x10 | 0x40)  # IMAGE_ICON, FROMFILE|DEFAULTSIZE
        self.nid = _NOTIFYICONDATAW()
        self.nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        self.nid.hWnd = self.hwnd
        self.nid.uID = 1
        self.nid.uFlags = 0x1 | 0x2 | 0x4                # NIF_MESSAGE | NIF_ICON | NIF_TIP
        self.nid.uCallbackMessage = _MSG_BANDEJA
        self.nid.hIcon = icono or user32.LoadIconW(None, ctypes.c_void_p(32512))
        self.nid.szTip = tip
        shell32.Shell_NotifyIconW(0, ctypes.byref(self.nid))  # NIM_ADD

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == _MSG_BANDEJA and (lp & 0xFFFF) in (0x0202, 0x0205):   # botón izquierdo o derecho soltado
                user32.SetForegroundWindow(hwnd)
                self.clic_pendiente = True
                return 0
            if msg == self._msg_barra:
                shell32.Shell_NotifyIconW(0, ctypes.byref(self.nid))
                return 0
        except Exception:                            # un error aquí no debe tumbar a Clawd
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def mostrar_menu(self, opciones):
        """Menú nativo de Windows junto al icono. opciones: [(texto, marcado, acción) o None para una raya].
        Es nativo porque un menú de Tk abierto desde la bandeja a veces no se cierra y deja a Clawd parado."""
        menu = user32.CreatePopupMenu()
        for i, op in enumerate(opciones, 1):
            if op is None:
                user32.AppendMenuW(menu, 0x800, 0, None)                    # MF_SEPARATOR
            else:
                user32.AppendMenuW(menu, 0x8 if op[1] else 0, i, op[0])     # MF_CHECKED / MF_STRING
        p = wt.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        user32.SetForegroundWindow(self.hwnd)                               # sin esto el menú no se cierra al pinchar fuera
        elegido = user32.TrackPopupMenu(menu, 0x100 | 0x80 | 0x20 | 0x2, p.x, p.y, 0, self.hwnd, None)
        user32.PostMessageW(self.hwnd, 0, 0, 0)                             # WM_NULL: cierre limpio
        user32.DestroyMenu(menu)
        if elegido:
            opciones[elegido - 1][2]()

    def quitar(self):
        shell32.Shell_NotifyIconW(2, ctypes.byref(self.nid))  # NIM_DELETE
