"""ReceitanetBX simulado: mesma estrutura de elementos que o Access Bridge mostra no real.

Estrutura copiada dos diagnósticos do ReceitanetBX 1.10.0:
- login: tabela de certificados, lista de perfil, "Quem você representa?" + campo, Entrar;
- tela principal: rótulo "Representando o CNPJ ...", 3 listas, filtros (rótulos numa
  LISTA + valores numa TABELA de 1 coluna), botão Pesquisar e tabela de resultados;
- botão "Trocar Perfil" sem nome; o menu Arquivo > "Trocar o perfil" (fora da tela) tem;
- ações chamadas "clicar" (Java em português).
"""
LOGIN, PRINCIPAL, MENSAGEM = 2, 1, 3          # "hwnd" das janelas falsas


class _Info:
    def __init__(self, role, name, x, y, w, h, texto):
        self.role_en_US, self.name = role, name
        self.x, self.y, self.width, self.height = x, y, w, h
        self.states_en_US = "enabled,visible,showing"
        self.accessibleText, self.childrenCount = texto, 0


class No:
    def __init__(self, role, name="", x=0, y=0, w=100, h=20, filhos=(), texto=False, acao=None):
        self.context_info = _Info(role, name, x, y, w, h, texto)
        self.context, self.acao, self.valor, self.parent = self, acao, "", None
        self.virtual_accessible_name = name
        self.definir_filhos(filhos)

    def definir_filhos(self, filhos):
        self.children = list(filhos)
        for f in self.children:
            f.parent = self
        self.context_info.childrenCount = len(self.children)

    def traverse(self):
        yield self
        for c in self.children:
            yield from c.traverse()

    __iter__ = traverse

    def refresh(self):
        pass

    def get_actions(self):
        return ["clicar"] if self.acao else []

    def do_action(self, nome):
        if nome != "clicar":
            raise NotImplementedError(nome)      # igual ao Java em português
        self.acao()

    def __repr__(self):
        return f"<{self.context_info.role_en_US} {self.context_info.name!r}>"


class Lista(No):
    def __init__(self, opcoes, y, ao_mudar=None):
        super().__init__("combo box", "", 620, y, 390, 20)
        self.ao_mudar = ao_mudar
        self.opcoes(opcoes)

    def opcoes(self, opcoes):
        self._opcoes = list(opcoes)
        self.context_info.name = ""
        self.definir_filhos([No("list", filhos=[No("label", o) for o in self._opcoes])])

    def selecionar(self, i):
        self.context_info.name = self._opcoes[i]
        if self.ao_mudar:
            self.ao_mudar(self._opcoes[i])


class Tabela(No):
    def __init__(self, cols, x, y):
        super().__init__("table", "", x, y, 538, 274)
        self.cols, self.rows, self.sel = cols, 0, 0

    def carregar(self, celulas, linhas):
        self.definir_filhos(celulas)
        self.rows = linhas

    def selecionar(self, i):
        self.sel = i


def _celula(v):
    return No("label", v)


class Tela:
    """O ReceitanetBX falso. `dados`: {cnpj14: {"procuracao", "efd", "contrib", "cnpj_resultado"}}."""

    def __init__(self, dados):
        self.dados, self.foco, self.editando = dados, None, None
        # Caixa clicada, mas ainda não confirmada (como no JTable real: o clique
        # abre a edição; o valor só vale depois do Enter)
        self.check_pendente = None
        # Janela do ReceitanetBX num 2º monitor, à direita do principal, com zoom 100%
        # (o principal tem 125%). Coordenadas do Java: janela em 0,0 com 1280x960.
        self.monitor = (1920, 50, 1.0)
        self.recriar_listas = True      # ver _sistema
        self.na_tela, self.mensagem, self.cliente = "login", None, None
        self.pesquisas = []                    # (cnpj, sistema, filtros usados) para conferência
        self._montar_principal()
        self._montar_login()

    # ---------------------------------------------------------------- janelas
    def ordem(self):
        js = [MENSAGEM] if self.mensagem else []
        return js + ([LOGIN, PRINCIPAL] if self.na_tela == "login" else [PRINCIPAL])

    def janela(self, h):
        if getattr(self, "_falhas_leitura", 0) > 0:
            self._falhas_leitura -= 1
            raise RuntimeError("Failed to get current accessible value from context")
        if h == LOGIN and getattr(self, "_rdp_pendente", False) and self.quem.context_info.name == "CNPJ":
            self._rdp_pendente, self._campo_fora = False, 2   # o RDP conectou: a tela se redesenha
        if h == LOGIN:
            fora = getattr(self, "_campo_fora", 0) > 0          # campo ainda fora do lugar
            self._campo_fora = max(getattr(self, "_campo_fora", 0) - 1, 0)
            self.campo.context_info.y = 664 if fora else 604
        self.tick()
        return {LOGIN: self.dlg, PRINCIPAL: self.main, MENSAGEM: self.mensagem}[h]

    # ---------------------------------------------------------------- login
    def _montar_login(self, botao="Entrar"):
        # 1º login: botão "Entrar". Depois de "Trocar o perfil": "Trocar perfil" + "Cancelar".
        self.cert = Tabela(5, 481, 369)
        self.cert.carregar([_celula(v) for v in ("", "ESCRITORIO EXEMPLO LTDA:00000000000000",
                                                 "AC EXEMPLO", "25/09/2027", "Internet Explorer")], 1)
        self.perfil = Lista(["Contribuinte", "Procurador", "Representante Legal"], 573, self._perfil)
        self.quem = Lista(["CPF", "CNPJ"], 604)
        self.campo = No("text", "", 624, 604, 437, 21, texto=True)
        self.dlg = No("dialog", "Receitanet BX", filhos=[
            self.cert, No("push button", "Exibir", acao=lambda: None), self.perfil,
            No("label", "Quem você representa?"), self.quem, self.campo,
            No("push button", botao, 943, 604, acao=self._entrar)]
            + ([No("push button", "Cancelar", 1030, 604, acao=lambda: None)] if botao != "Entrar" else []))

    def _perfil(self, valor):
        pass

    def _entrar(self):
        cnpj = "".join(c for c in self.campo.valor if c.isdigit())
        info = self.dados.get(cnpj) or {}
        if info.get("falha_tela_login", 0) > 0:     # entra, mas a leitura da tela falha um instante
            info["falha_tela_login"] -= 1           # (Access Bridge logo depois de abrir, como no real)
            self._falhas_leitura = 1
        assert self.perfil.context_info.name == "Procurador", "perfil não foi Procurador"
        assert self.quem.context_info.name == "CNPJ", "representação não foi CNPJ"
        info = self.dados.get(cnpj)
        if info and info.get("rdp_no_proximo_login"):          # a pessoa conecta o RDP no próximo cliente
            self._rdp_pendente = True
        if not info or not info.get("procuracao", True):
            self.mensagem = No("dialog", "Receitanet BX", filhos=[
                No("label", "O titular do certificado não possui procuração eletrônica para este contribuinte."),
                No("push button", "OK", acao=self._fechar_mensagem)])
            return
        self.cliente, self.na_tela = cnpj, "principal"
        self.rep.context_info.name = f"Representando o CNPJ {cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"
        self.sis.opcoes(self.sis._opcoes)
        self.tipo.opcoes([])
        self.pesq.opcoes([])
        self.rotulos.definir_filhos([])
        self.filtros.carregar([], 0)
        self.resultado.carregar([], 0)

    def _fechar_mensagem(self):
        self.mensagem = None

    def _trocar_perfil(self):
        self.na_tela = "login"
        self._montar_login("Trocar perfil")

    def _menu_trava(self):
        # No real, a ação do menu abre uma janela modal e a chamada de
        # acessibilidade não retorna (o robô travava aqui)
        raise RuntimeError("Ação de acessibilidade travou (janela modal aberta)")

    # ---------------------------------------------------------------- principal
    def _montar_principal(self):
        self.rep = No("label", "Usuário: Aguardando login", 811, 144, 216, 19)
        self.sis = Lista(["SPED Contribuições", "SPED Contábil", "SPED ECF", "SPED EFD-Reinf",
                          "SPED Fiscal - EFD ICMS IPI"], 260, self._sistema)
        self.tipo = Lista([], 286)
        self.pesq = Lista([], 312, self._tipo_pesquisa)
        self.rotulos = No("list", "", 480, 356, 234, 274)
        self.filtros = Tabela(1, 714, 356)
        self.resultado = Tabela(8, 480, 690)
        menu = No("menu item", "Trocar o perfil", acao=self._menu_trava)
        menu.context_info.states_en_US = "enabled,visible,selectable"       # fora da tela, como no real
        self.main = No("frame", "Receitanet BX", filhos=[
            No("push button", "", 466, 172, acao=self._trocar_perfil),         # botão sem nome
            No("push button", "Pesquisa", 285, 156, acao=lambda: None),
            No("label", "Pesquisa de arquivos"), self.rep, menu,
            self.sis, self.tipo, self.pesq, self.rotulos, self.filtros,
            No("push button", "Pesquisar", 824, 637, acao=self._pesquisar), self.resultado])

    def _sistema(self, valor):
        fiscal = "Fiscal" in valor
        # Pior caso: as duas listas de baixo são RECRIADAS ao trocar o sistema
        # (quem guardou as antigas sem reler a tela fica mexendo nas velhas).
        for attr, y, ao_mudar in ((("tipo", 286, None), ("pesq", 312, self._tipo_pesquisa))
                                  if self.recriar_listas else ()):
            nova, velha = Lista([], y, ao_mudar), getattr(self, attr)
            filhos = self.main.children
            filhos[filhos.index(velha)] = nova
            nova.parent = self.main
            setattr(self, attr, nova)
        self.tipo.opcoes(["Escrituração Fiscal Digital"] if fiscal else ["Escrituração"])
        self.pesq.opcoes(["Por Período da Escrituracao"] if fiscal else ["Período de Entrega", "Por Período de Escrituração"])
        self.rotulos.definir_filhos([])
        self.filtros.carregar([], 0)

    def _tipo_pesquisa(self, valor):
        if "Escritura" in valor and "Fiscal" in self.sis.context_info.name:
            linhas = [(" CNPJ do Estabelecimento ", ""), (" Buscar Arquivos de Todos os Estabelecimentos * ", None),
                      (" Inscrição Estadual ", ""), (" Data Inicio * ", ""), (" Data Fim * ", ""),
                      (" Último arquivo transmitido * ", None)]
        else:
            linhas = [("Data de início *", ""), ("Data de fim *", "")]
        self.rotulos.definir_filhos([No("label", r, 480, 356 + 21 * i, 234, 21) for i, (r, _) in enumerate(linhas)])
        celulas = []
        for _, v in linhas:
            if v is None:
                c = No("check box", "")
                c.virtual_accessible_name = "false"
            else:
                c = _celula(v)
            celulas.append(c)
        self.filtros.carregar(celulas, len(celulas))

    # ---------------------------------------------------------------- teclado e mouse
    def tecla(self, teclas):
        t = self.foco
        if teclas == ("ctrl", "t") and self.na_tela == "principal" and not self.mensagem:
            self._trocar_perfil()                     # atalho do menu Arquivo > Trocar o perfil
            return
        if teclas == ("f2",) and isinstance(t, Tabela):
            self.editando = (t, t.sel, "")
        elif teclas == ("enter",) and self.check_pendente is not None:
            c, self.check_pendente = self.check_pendente, None
            c.virtual_accessible_name = "true" if c.virtual_accessible_name == "false" else "false"
        elif teclas == ("enter",) and self.editando:
            tab, i, txt = self.editando
            tab.children[i].context_info.name = txt
            self.editando = None
        elif teclas == ("space",) and isinstance(t, Tabela):
            c = t.children[t.sel]
            c.virtual_accessible_name = "true" if c.virtual_accessible_name == "false" else "false"

    def digitar(self, texto):
        if self.editando:
            tab, i, txt = self.editando
            self.editando = (tab, i, txt + texto)

    def retangulo_fisico(self):
        ox, oy, esc = self.monitor
        return ox, oy, ox + 1280 * esc, oy + 960 * esc

    def mouse(self, x, y, duplo):
        ox, oy, esc = self.monitor
        x, y = (x - ox) / esc, (y - oy) / esc          # pixels da tela -> coordenadas do Java
        if not 0 <= x <= 1280:
            return                                      # clique fora da janela
        for i, r in enumerate(self.rotulos.children):
            ci = r.context_info
            if ci.y <= y <= ci.y + ci.height:
                c = self.filtros.children[i]
                if c.context_info.role_en_US == "check box" and not duplo:
                    self.check_pendente = c

    # ---------------------------------------------------------------- pesquisa
    def _pesquisar(self):
        self.check_pendente = None          # edição não confirmada é descartada
        usados = {r.context_info.name.strip(): (c.context_info.name or c.virtual_accessible_name)
                  for r, c in zip(self.rotulos.children, self.filtros.children)}
        sistema = self.sis.context_info.name
        self.pesquisas.append((self.cliente, sistema, usados))
        info = self.dados[self.cliente]
        chave = "efd" if "Fiscal" in sistema else "contrib"
        falhas = info.setdefault("falhas_servidor", {})
        if falhas.get(chave, 0) > 0:          # Receita fora do ar: mensagem de erro e nenhum resultado
            falhas[chave] -= 1
            self.mensagem = No("dialog", "Receitanet BX", filhos=[
                No("label", "Houve um erro ao realizar a pesquisa."),
                No("label", "Nenhum dos servidores respondeu ao pedido de conexão."),
                No("push button", "OK", acao=self._fechar_mensagem)])
            return
        linhas = info[chave]
        cnpj = info.get("cnpj_resultado") or self.cliente
        linhas = [[c.replace("{cnpj}", cnpj) for c in l] for l in linhas]
        # Pior caso para o robô: a tabela de resultados é trocada por OUTRA a cada
        # pesquisa (quem guardou a antiga sem reler a tela fica olhando a velha).
        # E o resultado demora um pouco para chegar (como a Receita no real).
        nova = Tabela(len(linhas[0]) if linhas else 8, 480, 690)
        nova.carregar([_celula(c) for l in linhas for c in l], len(linhas))
        import time as _t
        self._chegada = (_t.time() + 0.1, nova)

    def tick(self):
        """Aplica o resultado da pesquisa quando chega a hora (chamado a cada leitura)."""
        import time as _t
        if getattr(self, "_chegada", None) and _t.time() >= self._chegada[0]:
            nova, self._chegada = self._chegada[1], None
            filhos = self.main.children
            filhos[filhos.index(self.resultado)] = nova
            nova.parent, self.resultado = self.main, nova
