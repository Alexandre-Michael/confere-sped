"""Mouse, teclado, área de transferência e janelas do Windows.

Não usa Java Access Bridge: o Java que vem com o ReceitanetBX não tem esse
módulo. Tudo é feito como uma pessoa faria (cliques, teclas e Ctrl+C).
"""
import ctypes
import time

import win32clipboard
import win32con
import win32gui
import win32process
import win32ui
from pynput.keyboard import Controller as Teclado, Key
from pynput.mouse import Button, Controller as Mouse

import config

_TECLAS = {"ctrl": Key.ctrl, "shift": Key.shift, "enter": Key.enter, "tab": Key.tab,
           "escape": Key.esc, "space": Key.space, "home": Key.home, "end": Key.end,
           "down": Key.down, "up": Key.up, "left": Key.left, "right": Key.right,
           "f2": Key.f2, "delete": Key.delete}


def ligar_dpi():
    """Coordenadas em pixels físicos (necessário com zoom do Windows > 100%).

    Precisa ser chamado antes de qualquer janela ser criada no processo.
    """
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# ---------------------------------------------------------------------- janelas
def janelas_visiveis():
    """[(hwnd, titulo, dono, pid)] de janelas visíveis, da frente para trás."""
    lista = []

    def cb(h, _):
        if win32gui.IsWindowVisible(h):
            dono = win32gui.GetWindow(h, win32con.GW_OWNER)
            pid = win32process.GetWindowThreadProcessId(h)[1]
            lista.append((h, win32gui.GetWindowText(h), dono, pid))
        return True

    win32gui.EnumWindows(cb, None)
    return lista


def caminho_processo(pid):
    """Caminho do executável de um processo (funciona entre 32 e 64 bits)."""
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.c_ulong(1024)
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k32.CloseHandle(h)


def janelas_receitanet():
    """Janelas visíveis do ReceitanetBX (pelo caminho do processo), da frente para trás."""
    import os
    meu_pid, cache, achadas = os.getpid(), {}, []
    for h, titulo, dono, pid in janelas_visiveis():
        if pid == meu_pid:
            continue
        if pid not in cache:
            caminho = caminho_processo(pid).lower()
            cache[pid] = "receitanet" in caminho and "receitanetsped" not in caminho
        if cache[pid] and win32gui.GetWindowRect(h)[2] - win32gui.GetWindowRect(h)[0] > 50:
            achadas.append((h, titulo, dono, pid))
    return achadas


def para_frente(hwnd):
    """Traz a janela para frente sem apertar teclas (Alt ativaria o menu do Java)."""
    u32 = ctypes.windll.user32
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    if u32.GetForegroundWindow() != hwnd:
        # O Windows bloqueia a troca: anexa a entrada à janela da frente e tenta de novo
        frente = u32.GetForegroundWindow()
        t_frente = u32.GetWindowThreadProcessId(frente, None)
        t_meu = ctypes.windll.kernel32.GetCurrentThreadId()
        u32.AttachThreadInput(t_meu, t_frente, True)
        try:
            u32.BringWindowToTop(hwnd)
            u32.SetForegroundWindow(hwnd)
        finally:
            u32.AttachThreadInput(t_meu, t_frente, False)
    if u32.GetForegroundWindow() != hwnd:
        # Com alguém conectado pelo RDP, o Windows recusa trocar a janela da frente a pedido
        # de um programa (a pessoa "está usando"). Um clique na barra de título conta como
        # ação do usuário e o Windows aceita. Só clica se a barra estiver visível (nada por cima).
        try:
            l, t, r, _b = win32gui.GetWindowRect(hwnd)
            x, y = (l + r) // 2, t + 15
            raiz = win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), win32con.GA_ROOT)
            if raiz == hwnd:
                m = Mouse()
                m.position = (x, y)
                time.sleep(0.1)
                m.click(Button.left, 1)
        except Exception:
            pass
    time.sleep(0.4)
    return u32.GetForegroundWindow() == hwnd


def maximizar(hwnd):
    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    time.sleep(0.5)


def tela_para_janela(hwnd, x, y):
    return win32gui.ScreenToClient(hwnd, (x, y))


def janela_para_tela(hwnd, x, y):
    return win32gui.ClientToScreen(hwnd, (int(x), int(y)))


def capturar(hwnd, caminho):
    """Salva um print (.bmp) da janela. Usado para registrar mensagens de erro."""
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - t
    dc_tela = win32gui.GetWindowDC(0)
    dc = win32ui.CreateDCFromHandle(dc_tela)
    mem = dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(dc, w, h)
    mem.SelectObject(bmp)
    mem.BitBlt((0, 0), (w, h), dc, (l, t), win32con.SRCCOPY)
    bmp.SaveBitmapFile(mem, caminho)
    win32gui.DeleteObject(bmp.GetHandle())
    mem.DeleteDC()
    dc.DeleteDC()
    win32gui.ReleaseDC(0, dc_tela)


# ---------------------------------------------------------------------- área de transferência
def _abrir_clipboard():
    for _ in range(20):
        try:
            win32clipboard.OpenClipboard()
            return
        except Exception:
            time.sleep(0.1)
    raise RuntimeError("Área de transferência ocupada por outro programa")


def limpar_clipboard():
    _abrir_clipboard()
    try:
        win32clipboard.EmptyClipboard()
    finally:
        win32clipboard.CloseClipboard()


def ler_clipboard():
    _abrir_clipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT) or ""
        return ""
    finally:
        win32clipboard.CloseClipboard()


# ---------------------------------------------------------------------- entrada
def esperar_teclas_soltas(max_espera=5):
    """Espera a pessoa soltar Ctrl, Shift, Alt e Windows (ex.: apertando Ctrl+Shift+F11 pelo
    RDP). Senão elas se misturam às teclas do robô: o Ctrl+T vira Ctrl+Shift+T e não abre nada."""
    estado = ctypes.windll.user32.GetAsyncKeyState
    fim = time.time() + max_espera
    while time.time() < fim and any(estado(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
        time.sleep(0.1)


class Entrada:
    def __init__(self):
        self.mouse, self.teclado = Mouse(), Teclado()

    def clicar(self, x, y, duplo=False):
        self.mouse.position = (int(x), int(y))
        time.sleep(0.15)
        self.mouse.click(Button.left, 2 if duplo else 1)
        time.sleep(config.PAUSA)

    def teclas(self, *nomes, vezes=1):
        """Pressiona as teclas juntas (ex.: teclas('ctrl', 'a'))."""
        ks = [_TECLAS.get(n, n) for n in nomes]
        esperar_teclas_soltas()
        for _ in range(vezes):
            for k in ks:
                self.teclado.press(k)
            for k in reversed(ks):
                self.teclado.release(k)
            time.sleep(0.12)

    def digitar(self, texto):
        esperar_teclas_soltas()
        self.teclado.type(texto)
        time.sleep(0.2)
