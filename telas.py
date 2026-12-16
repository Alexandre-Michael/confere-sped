"""Monitores e janelas, para a interface acompanhar a conferência sem atrapalhar o robô.

Só Windows (ctypes). Fora dele, ou se algo falhar, as funções devolvem valores
neutros e a interface volta ao jeito antigo (minimizar).
"""
import ctypes
import os
from ctypes import wintypes

WINDOWS = os.name == "nt"

GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x00080000, 0x00000020
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x08000000


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _ret(r):
    return (r.left, r.top, r.right, r.bottom)


def monitores():
    """Área útil (sem a barra de tarefas) de cada monitor: [(esq, topo, dir, base)], o principal primeiro."""
    if not WINDOWS:
        return []
    u = ctypes.windll.user32
    achados = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, _hdc, _r, _l):
        mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
        if u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            achados.append((bool(mi.dwFlags & 1), _ret(mi.rcWork)))
        return True

    u.EnumDisplayMonitors(None, None, PROC(cb), 0)
    achados.sort(key=lambda a: not a[0])           # principal primeiro
    return [r for _p, r in achados]


def monitor_de(hwnd):
    """Área útil do monitor onde está a janela (o que tiver mais da janela)."""
    if not WINDOWS:
        return None
    u = ctypes.windll.user32
    hmon = u.MonitorFromWindow(wintypes.HWND(hwnd), 2)  # MONITOR_DEFAULTTONEAREST
    mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
    return _ret(mi.rcWork) if u.GetMonitorInfoW(hmon, ctypes.byref(mi)) else None


def janelas_java():
    """Janelas visíveis de processos java/javaw (o ReceitanetBX do robô ou o normal)."""
    if not WINDOWS:
        return []
    import ponte
    meu, achadas, cache = os.getpid(), [], {}
    for h, _t, _d, pid in ponte.janelas_visiveis():
        if pid == meu:
            continue
        if pid not in cache:
            cache[pid] = os.path.basename(ponte.caminho_processo(pid).lower()) in ("javaw.exe", "java.exe")
        if cache[pid]:
            try:
                r = ponte.win32gui.GetWindowRect(h)
            except Exception:
                continue
            if r[2] - r[0] > 200 and r[3] - r[1] > 150:
                achadas.append(h)
    return achadas


def em_rdp():
    """True se este programa está rodando numa sessão de Área de Trabalho Remota."""
    return WINDOWS and bool(ctypes.windll.user32.GetSystemMetrics(0x1000))   # SM_REMOTESESSION


def estado_tela():
    """(em RDP?, largura, altura) da tela: muda quando o RDP conecta ou desconecta."""
    if not WINDOWS:
        return (False, 0, 0)
    u = ctypes.windll.user32
    return (em_rdp(), u.GetSystemMetrics(0), u.GetSystemMetrics(1))


def esperar_tela_estavel(firme=3, max_espera=20):
    """Espera a tela ficar `firme` segundos sem mudar (RDP conectando/desconectando).
    Devolve True se ela mudou durante a espera."""
    import time
    inicio = ultimo = estado_tela()
    desde, fim = time.time(), time.time() + max_espera
    while time.time() < fim:
        time.sleep(0.5)
        agora = estado_tela()
        if agora != ultimo:
            ultimo, desde = agora, time.time()
        elif time.time() - desde >= firme:
            break
    return ultimo != inicio


def desconectar_rdp_sem_bloquear():
    """Passa a sessão do RDP para o console da VM (tscon): a janela do RDP fecha, mas a
    tela continua desbloqueada e o robô segue. Pede confirmação de administrador (UAC).

    Devolve (ok, mensagem).
    """
    if not WINDOWS:
        return False, "só funciona no Windows"
    sessao = wintypes.DWORD()
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sessao))
    tscon = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tscon.exe")
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", tscon, f"{sessao.value} /dest:console", None, 0)
    if r <= 32:
        return False, ("a confirmação de administrador foi recusada" if r == 5 or r == 1223
                       else f"o Windows recusou o comando tscon (código {r})")
    return True, f"sessão {sessao.value} passada para o console"


def manter_no_topo(hwnd):
    """Põe a janela por cima de tudo SEM ativá-la (não rouba o teclado do robô)."""
    if not WINDOWS:
        return False
    HWND_TOPMOST = wintypes.HWND(-1)
    SWP = 0x0001 | 0x0002 | 0x0010 | 0x0040        # NOSIZE | NOMOVE | NOACTIVATE | SHOWWINDOW
    return bool(ctypes.windll.user32.SetWindowPos(wintypes.HWND(hwnd), HWND_TOPMOST, 0, 0, 0, 0, SWP))


def atravessavel(hwnd):
    """Janela que não recebe clique nem foco: o mouse "atravessa" até o que está embaixo."""
    if not WINDOWS:
        return False
    u = ctypes.windll.user32
    get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
    put = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
    estilo = get(wintypes.HWND(hwnd), GWL_EXSTYLE)
    put(wintypes.HWND(hwnd), GWL_EXSTYLE,
        estilo | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
    return True
