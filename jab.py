"""Conexão com o Java Access Bridge (leitura e ação sobre a tela Java)."""
import ctypes
import os
import queue
import threading
import time
from ctypes import byref, c_long, wintypes

import lancador

DLL_NOME = "windowsaccessbridge-64.dll"


def localizar_dll():
    pasta = os.path.join(lancador.pasta_jre(), "bin")
    for nome in os.listdir(pasta):
        if nome.lower() == DLL_NOME:
            return os.path.join(pasta, nome)
    raise lancador.ErroLancador(f"{DLL_NOME} não está em {pasta}")


class Jab:
    def __init__(self):
        dll = localizar_dll()
        os.add_dll_directory(os.path.dirname(dll))      # dependências da DLL (vcruntime etc.)
        os.environ["RC_JAVA_ACCESS_BRIDGE_DLL"] = dll

        canal = queue.Queue()
        threading.Thread(target=self._bombear, args=(canal,), daemon=True).start()
        obj = canal.get(timeout=20)
        if isinstance(obj, Exception):
            raise obj
        self.w = obj
        self.arvore = None
        self.hwnd = None
        time.sleep(1)

    @staticmethod
    def _bombear(canal):
        """O Access Bridge conversa pela fila de mensagens do Windows: thread própria."""
        from JABWrapper.jab_wrapper import JavaAccessBridgeWrapper
        u32 = ctypes.windll.user32
        try:
            canal.put(JavaAccessBridgeWrapper(ignore_callbacks=True))
            msg = wintypes.MSG()
            while u32.GetMessageW(byref(msg), 0, 0, 0) > 0:
                u32.TranslateMessage(byref(msg))
                u32.DispatchMessageW(byref(msg))
        except Exception as e:
            canal.put(e)

    # ------------------------------------------------------------------ janelas
    def eh_java(self, hwnd):
        try:
            return bool(self.w._wab.isJavaWindow(hwnd))
        except OSError:
            return False

    def usar_janela(self, hwnd):
        _tolerar_valores()
        from JABWrapper.context_tree import ContextTree
        from JABWrapper.jab_types import JavaObject
        vm, ctx = c_long(), JavaObject()
        self.w._context_callbacks.clear()
        self.w._wab.getAccessibleContextFromHWND(hwnd, byref(vm), byref(ctx))
        if not vm.value or not ctx.value:
            raise RuntimeError(f"Não consegui ler a janela {hwnd} pelo Access Bridge")
        self.w._hwnd, self.w._vmID, self.w.context = hwnd, vm, ctx
        self.hwnd = hwnd
        self.arvore = ContextTree(self.w)

    def atualizar(self):
        self.usar_janela(self.hwnd)

    def retangulo_janela(self):
        """(x, y, largura, altura) da janela atual, nas coordenadas do Java (lidas agora)."""
        ci = self.w.get_context_info(self.arvore.root.context)
        return ci.x, ci.y, ci.width, ci.height

    # ------------------------------------------------------------------ elementos
    def texto(self, no):
        """Texto completo de um campo (o 'name' às vezes é só o rótulo)."""
        ci = no.context_info
        if not ci.accessibleText:
            return ci.name or ""
        try:
            n = self.w.get_context_text_info(no.context, ci.x, ci.y).charCount
            if n <= 0:
                return ""
            return self.w.get_accessible_text_range(no.context, 0, n - 1, n + 1)
        except Exception:
            return ci.name or ""

    def definir_texto(self, no, texto):
        self.w.set_text_contents(no.context, texto)

    def focar(self, no):
        self.w.request_focus(no.context)

    def selecionar_indice(self, no, indice):
        self.w.clear_accessible_selection_from_context(no.context)
        self.w.add_accessible_selection_from_context(no.context, indice)

    def info_tabela(self, no):
        return self.w.get_accessible_table_info(no.context)


def _tolerar_valores():
    """Um elemento com "valor" (barra de rolagem, progresso) que falha ao ser lido não derruba
    a leitura da janela inteira ("Failed to get current accessible value from context", comum
    logo depois de abrir o ReceitanetBX ou enquanto uma tabela recarrega). O robô não usa esses
    valores: fica vazio e segue."""
    from JABWrapper.parsers.value_parser import AccessibleValueParser
    if getattr(AccessibleValueParser, "_tolerante", False):
        return
    original = AccessibleValueParser.parse

    def parse(self, jab_wrapper, context):
        try:
            original(self, jab_wrapper, context)
        except Exception:
            self.current = self.min = self.max = ""
    AccessibleValueParser.parse = parse
    AccessibleValueParser._tolerante = True
