"""Versões falsas de ponte, jab e lancador, ligadas à Tela simulada.

São instaladas em sys.modules ANTES de importar o receitanet, então o robô roda
exatamente o mesmo código da conferência real, só que contra a tela simulada.
"""
import sys
import types

ESTADO = {"tela": None}


def _tela():
    return ESTADO["tela"]


# ------------------------------------------------------------------ ponte
ponte = types.ModuleType("ponte")
ponte.win32gui = types.SimpleNamespace(GetWindowText=lambda h: "Receitanet BX",
                                      GetWindowRect=lambda h: _tela().retangulo_fisico())
ponte.ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(
    shcore=types.SimpleNamespace(GetScaleFactorForDevice=lambda i: 125)))
ponte.janelas_visiveis = lambda: [(h, "Receitanet BX", 0, 1) for h in _tela().ordem()]
ponte.para_frente = lambda h: True
ponte.ligar_dpi = lambda: None


def _capturar(hwnd, caminho):
    with open(caminho, "wb") as f:
        f.write(b"")


ponte.capturar = _capturar


class _Entrada:
    def clicar(self, x, y, duplo=False):
        _tela().mouse(x, y, duplo)

    def teclas(self, *nomes, vezes=1):
        for _ in range(vezes):
            _tela().tecla(tuple(nomes))

    def digitar(self, texto):
        _tela().digitar(texto)


ponte.Entrada = _Entrada

# ------------------------------------------------------------------ jab
jab = types.ModuleType("jab")


class Foto:
    """Cópia de um elemento no momento da leitura, como o Access Bridge entrega.

    Só reflete mudanças da tela quando o robô relê (usar_janela/atualizar) ou chama
    refresh() neste elemento. Assim a simulação pega o erro de "esqueceu de reler".
    Ações, seleção e texto vão direto para o elemento real (como no Java).
    """

    def __init__(self, orig, parent=None):
        self.orig, self.parent = orig, parent
        self.refresh()

    def refresh(self):
        import copy
        _tela().tick()
        o = self.orig
        self.context_info = copy.copy(o.context_info)
        self.virtual_accessible_name = o.virtual_accessible_name
        self.cols, self.rows = getattr(o, "cols", 0), getattr(o, "rows", 0)
        self.children = [Foto(c, self) for c in o.children]
        self.context = self

    def traverse(self):
        yield self
        for c in self.children:
            yield from c.traverse()

    __iter__ = traverse

    def get_actions(self):
        return self.orig.get_actions()

    def do_action(self, nome):
        return self.orig.do_action(nome)

    def selecionar(self, i):
        return self.orig.selecionar(i)

    @property
    def valor(self):
        return self.orig.valor

    @valor.setter
    def valor(self, v):
        self.orig.valor = v


def _real(no):
    return no.orig if isinstance(no, Foto) else no


class _Wrapper:
    def get_accessible_selection_from_context(self, ctx, i):
        return ctx

    def get_context_info(self, obj):
        return obj.context_info


class _Jab:
    def __init__(self):
        self.w, self.hwnd, self.arvore = _Wrapper(), None, None

    def eh_java(self, h):
        return True

    def usar_janela(self, h):
        self.hwnd, self.arvore = h, Foto(_tela().janela(h))

    def atualizar(self):
        self.usar_janela(self.hwnd)

    def texto(self, no):
        return no.valor if no.context_info.accessibleText else no.context_info.name

    def definir_texto(self, no, texto):
        no.valor = texto

    def focar(self, no):
        _tela().foco = _real(no)

    def selecionar_indice(self, no, i):
        no.selecionar(i)

    def retangulo_janela(self):
        return 0, 0, 1280, 960

    def info_tabela(self, no):
        return types.SimpleNamespace(columnCount=no.cols, rowCount=no.rows)


jab.Jab = _Jab

# ------------------------------------------------------------------ lancador
lancador = types.ModuleType("lancador")
lancador.abrir = lambda espera=90: False


def instalar(tela):
    """Liga os módulos falsos à tela simulada (antes de importar receitanet/robo)."""
    ESTADO["tela"] = tela
    for nome in ("receitanet",):
        sys.modules.pop(nome, None)
    sys.modules.update({"ponte": ponte, "jab": jab, "lancador": lancador})
