"""Automação do ReceitanetBX pelo Java Access Bridge.

O robô abre o ReceitanetBX com o Java próprio (lancador.py) e interage com os
elementos pelo nome e pelo tipo: sem posições de tela e sem calibração.
Sempre que possível usa ações de acessibilidade (clicar, selecionar, gravar
texto); teclado e mouse ficam como plano B.
"""
import logging
import os
import time
from datetime import datetime

import config
import lancador
import ponte
from jab import Jab
from planilha import formatar_cnpj, normalizar, so_digitos

log = logging.getLogger("receitanet")

_CONTEINERES = {"panel", "table", "scroll pane", "viewport", "layered pane", "root pane",
                "frame", "dialog", "filler", "internal frame", "page tab list", "page tab",
                "scroll bar", "split pane", "tool bar", "menu bar", "menu", "list", "desktop pane"}
_BOTOES_MENSAGEM = ("OK", "Ok", "Sim", "Fechar", "Confirmar")


class ErroReceitanet(Exception):
    pass


class ErroLogin(ErroReceitanet):
    pass


class Cancelado(BaseException):
    """Botão "Interromper sem salvar": derruba a conferência na hora, sem ser tratado
    como erro de login/consulta (por isso não herda de Exception)."""


def _casa(texto, alvo, exato=True):
    a, b = normalizar(texto), normalizar(alvo)
    return a == b if exato else (b != "" and a.startswith(b))


class Receitanet:
    def __init__(self):
        lancador.abrir()
        self.jab = Jab()
        self.ent = ponte.Entrada()
        self.principal = None
        self._escala = None
        self.cancelar = None               # threading.Event do "Interromper sem salvar"
        self.zerar_tempos()

    # ------------------------------------------------------------------ medição de tempo
    def zerar_tempos(self):
        self.tempos = {"leituras": 0, "leitura_s": 0.0, "etapas": []}

    def checar_cancelamento(self):
        if self.cancelar is not None and self.cancelar.is_set():
            raise Cancelado()

    def _ler_tela(self, funcao, *args):
        self.checar_cancelamento()         # o robô relê a tela a cada poucos segundos
        t = time.time()
        try:
            return funcao(*args)
        finally:
            self.tempos["leituras"] += 1
            self.tempos["leitura_s"] += time.time() - t

    def resumo_tempos(self):
        t = self.tempos
        etapas = " | ".join(f"{nome} {seg:.0f}s" for nome, seg in t["etapas"])
        return f"{etapas} | releu a tela {t['leituras']}x ({t['leitura_s']:.0f}s no total)"

    def garantir_aberto(self):
        """Reabre o ReceitanetBX se ele foi fechado (ex.: entre uma conferência e outra)."""
        if lancador.abrir():
            self.principal = None          # é outra janela; o 1º login vem com "Entrar"

    # ------------------------------------------------------------------ janelas
    def janelas(self):
        """Janelas do ReceitanetBX (com Access Bridge), da frente para trás."""
        return [h for h, _t, _d, _p in ponte.janelas_visiveis() if self.jab.eh_java(h)]

    def usar_janela(self, hwnd):
        self._ler_tela(self.jab.usar_janela, hwnd)

    @property
    def hwnd(self):
        return self.jab.hwnd

    def janela_frente(self, espera=30):
        fim = time.time() + espera
        while True:
            js = self.janelas()
            if js:
                self.usar_janela(js[0])
                return js[0]
            if time.time() > fim:
                raise ErroReceitanet("Nenhuma janela do ReceitanetBX visível.")
            time.sleep(1)

    def atualizar(self):
        self._ler_tela(self.jab.atualizar)

    def trazer_frente(self):
        ponte.para_frente(self.hwnd)

    def despejar_arvore(self, caminho):
        """Grava a árvore de elementos de todas as janelas do ReceitanetBX (diagnóstico)."""
        atual = self.hwnd
        with open(caminho, "w", encoding="utf-8") as f:
            if not self.janelas():
                f.write("Nenhuma janela do ReceitanetBX visível (fechado, minimizado ou travado).\n")
            for h in self.janelas():
                try:
                    self.usar_janela(h)
                    f.write(f"===== Janela hwnd={h} título={ponte.win32gui.GetWindowText(h)!r}\n")
                    f.write(repr(self.jab.arvore) + "\n\n")
                except Exception as e:
                    f.write(f"===== Janela hwnd={h}: erro {e}\n")
        if atual and atual in self.janelas():
            self.usar_janela(atual)

    def capturar(self, hwnd, prefixo):
        os.makedirs(config.PASTA_SAIDA, exist_ok=True)
        caminho = os.path.join(config.PASTA_SAIDA, f"{prefixo}_{datetime.now():%H%M%S}.bmp")
        try:
            ponte.capturar(hwnd, caminho)
            return caminho
        except Exception as e:
            log.warning("Não consegui salvar o print: %s", e)
            return None

    # ------------------------------------------------------------------ elementos
    def nos(self, papel=None, nome=None, exato=True, visiveis=True):
        achados = []
        for n in self.jab.arvore:
            ci = n.context_info
            if papel and ci.role_en_US != papel:
                continue
            if nome is not None and not _casa(ci.name, nome, exato):
                continue
            if visiveis and "showing" not in ci.states_en_US:
                continue
            achados.append(n)
        return achados

    def _ordenar_y(self, nos):
        return sorted(nos, key=lambda n: (n.context_info.y, n.context_info.x))

    def _para_tela(self, x, y):
        """Coordenadas do Java -> pixels da tela, em qualquer monitor e com qualquer zoom.

        Compara onde o Java diz que a janela está com o retângulo real dela no
        Windows. (Antes usava o zoom do monitor principal a partir de 0,0, e o
        clique caía no lugar errado com a janela em outro monitor.)
        """
        if config.ESCALA_TELA:
            return x * config.ESCALA_TELA, y * config.ESCALA_TELA
        try:
            jx, jy, jw, jh = self.jab.retangulo_janela()
            esq, topo, dir_, base = ponte.win32gui.GetWindowRect(self.hwnd)
            if jw > 0 and jh > 0:
                return esq + (x - jx) * (dir_ - esq) / jw, topo + (y - jy) * (base - topo) / jh
        except Exception as e:
            log.debug("Não consegui medir a janela (%s); usando o zoom do monitor principal", e)
        if self._escala is None:
            self._escala = ponte.ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100
        return x * self._escala, y * self._escala

    def clicar_mouse(self, no):
        """Plano B: clique físico no centro do elemento."""
        ci = no.context_info
        if ci.width <= 0 or ci.height <= 0:
            raise ErroReceitanet(f"Elemento '{ci.name}' sem posição na tela")
        self.trazer_frente()
        self.ent.clicar(*self._para_tela(ci.x + ci.width / 2, ci.y + ci.height / 2))

    def acionar(self, no):
        """Aciona botão/link/menu pela ação de acessibilidade; mouse se não houver ação.

        O nome da ação vem no idioma do Java ("clicar" em português, "click" em inglês).
        """
        try:
            acoes = no.get_actions()
            nome = next((a for a in acoes if normalizar(a).startswith(("click", "clic"))), None)
            nome = nome or (acoes[0] if acoes else None)
            if nome:
                no.do_action(nome)
                time.sleep(config.PAUSA)
                return
        except Exception as e:
            log.debug("Ação de acessibilidade falhou (%s); usando o mouse", e)
        self.clicar_mouse(no)

    def apertar(self, nome_botao, exato=True):
        """Botão visível com esse nome; senão, item de menu com o mesmo nome."""
        botoes = self.nos("push button", nome_botao, exato)
        if not botoes:
            botoes = [n for n in self.nos("menu item", nome_botao, exato, visiveis=False)
                      if "enabled" in n.context_info.states_en_US]
        if not botoes:
            raise ErroReceitanet(f"Botão '{nome_botao}' não encontrado")
        self.acionar(botoes[0])

    def definir_campo(self, campo, texto, digitos=None):
        """Grava o texto no campo e confere. `digitos`: conferir só os números."""
        alvo = digitos or texto

        def confere():
            self.atualizar()
            lido = self._mesmo_no(campo)
            val = self.jab.texto(lido) if lido else ""
            return (so_digitos(val) == alvo) if digitos else (alvo in val)

        try:
            self.jab.definir_texto(campo, texto)
            time.sleep(0.4)
            if confere():
                return
        except Exception:
            pass
        self.trazer_frente()
        self.jab.focar(campo)
        time.sleep(0.3)
        self.ent.teclas("ctrl", "a")
        self.ent.digitar(digitos or texto)
        time.sleep(0.4)
        if not confere():
            log.warning("Não confirmei o valor digitado no campo (esperado %s)", alvo)

    def _mesmo_no(self, no):
        """Reencontra um elemento após atualizar a árvore (mesmo papel e posição)."""
        ci = no.context_info
        for n in self.nos(ci.role_en_US):
            c = n.context_info
            if (c.x, c.y, c.width) == (ci.x, ci.y, ci.width):
                return n
        return None

    # ------------------------------------------------------------------ tabelas
    def ler_tabela(self, tabela, como_nos=False):
        tabela.refresh()
        cols = self.jab.info_tabela(tabela).columnCount
        filhos = tabela.children
        if not cols or not filhos:
            return []
        if not como_nos:
            filhos = [f.context_info.name for f in filhos]
        return [filhos[i:i + cols] for i in range(0, len(filhos), cols)]

    def _celula(self, tabela, linha, col):
        cols = self.jab.info_tabela(tabela).columnCount
        self.jab.selecionar_indice(tabela, linha * cols + col)
        self.trazer_frente()
        self.jab.focar(tabela)
        time.sleep(0.4)

    def editar_celula(self, tabela, linha, col, valor):
        self._celula(tabela, linha, col)
        self.ent.teclas("f2")
        self.ent.teclas("ctrl", "a")
        self.ent.digitar(valor)
        self.ent.teclas("enter")
        time.sleep(config.PAUSA)

    def alternar_celula(self, tabela, linha, col):
        self._celula(tabela, linha, col)
        self.ent.teclas("space")
        time.sleep(config.PAUSA)

    # ------------------------------------------------------------------ listas
    def _valor_combo(self, combo):
        combo.refresh()
        if combo.context_info.name:
            return combo.context_info.name
        try:
            w = self.jab.w
            sel = w.get_accessible_selection_from_context(combo.context, 0)
            return w.get_context_info(sel).name
        except Exception:
            return ""

    def _itens_combo(self, combo):
        combo.refresh()
        return [n.context_info.name for n in combo.traverse()
                if n is not combo and n.context_info.role_en_US in ("label", "list item")
                and n.parent is not None and n.parent.context_info.role_en_US == "list"]

    @staticmethod
    def _esperar(condicao, maximo, intervalo=0.2):
        """Confere `condicao` a cada `intervalo` s e segue assim que for verdadeira.

        Substitui as pausas fixas: o tempo máximo é o mesmo de antes, mas na
        maioria das vezes a tela responde antes e o robô não fica parado à toa.
        """
        fim = time.time() + maximo
        while True:
            try:
                if condicao():
                    return True
            except Exception:
                pass
            if time.time() >= fim:
                return False
            time.sleep(intervalo)

    def selecionar_combo(self, combo, texto, reler=True, digitar=True):
        if _casa(self._valor_combo(combo), texto) or _casa(self._valor_combo(combo), texto, False):
            return
        itens = self._itens_combo(combo)
        idx = next((i for i, t in enumerate(itens) if _casa(t, texto)), None)
        if idx is None:
            idx = next((i for i, t in enumerate(itens) if _casa(t, texto, False)), None)
        def escolhido():
            v = self._valor_combo(combo)
            return _casa(v, texto) or _casa(v, texto, False)

        if idx is not None:
            self.jab.selecionar_indice(combo, idx)
            self._esperar(escolhido, config.PAUSA * 2)
        if not escolhido() and not digitar:
            raise ErroReceitanet(f"Lista não respondeu ao escolher '{texto}' (tela mudou?)")
        if not escolhido():
            # Plano B: a lista aceita digitação (testado no ReceitanetBX)
            self.trazer_frente()
            self.jab.focar(combo)
            time.sleep(0.3)
            self.ent.digitar(texto)
            self._esperar(escolhido, config.PAUSA * 2)
        valor = self._valor_combo(combo)
        if not (_casa(valor, texto) or _casa(valor, texto, False)):
            raise ErroReceitanet(f"Não consegui escolher '{texto}' na lista (ficou '{valor}'; opções: {itens})")
        if reler:
            self.atualizar()

    # ------------------------------------------------------------------ mensagens
    # 1º login: botão "Entrar". Depois de "Trocar o perfil", a mesma tela vem com "Trocar perfil".
    _BOTOES_LOGIN = ("Entrar", "Trocar perfil")

    def _botao_login(self):
        return next((b for b in self._BOTOES_LOGIN if self.nos("push button", b)), None)

    def _eh_login(self):
        return self._botao_login() is not None and bool(self.nos("combo box"))

    def ler_mensagem_frente(self, ignorar=()):
        """Se houver janela de mensagem à frente: salva print, lê o texto, fecha e devolve o texto."""
        js = self.janelas()
        if not js or js[0] in ignorar:
            return None
        anterior = self.hwnd
        self.usar_janela(js[0])
        if self._eh_login() or not any(self.nos("push button", b) for b in _BOTOES_MENSAGEM):
            if anterior != js[0] and anterior in self.janelas():
                self.usar_janela(anterior)     # (se é a mesma janela, a leitura já está fresca)
            return None
        textos = [self.jab.texto(n) or n.context_info.name for n in self.nos()
                  if n.context_info.role_en_US in ("label", "text", "text area", "paragraph", "option pane")]
        texto = " | ".join(dict.fromkeys(t for t in textos if t)) or "(mensagem sem texto legível)"
        time.sleep(0.5)             # o Java ainda está desenhando a janela: sem isso o print sai em branco
        img = self.capturar(js[0], "mensagem")
        log.info("Mensagem do ReceitanetBX: %s%s", texto, f" (print: {img})" if img else "")
        for b in _BOTOES_MENSAGEM:
            if self.nos("push button", b):
                self.apertar(b)
                break
        if anterior in self.janelas():
            self.usar_janela(anterior)
        return texto

    # ------------------------------------------------------------------ login
    def _abrir_login(self):
        js = self.janelas()
        if not (self.principal and js and js[0] == self.principal):
            # Algo além da tela principal está na frente (1º login, janela de login já
            # aberta, mensagem...): olha o que é. Se a principal está na frente, pula
            # direto para o Ctrl+T (economiza ~4 releituras da tela).
            self.janela_frente()
            if self._eh_login():
                return
            self.ler_mensagem_frente()
            self.janela_frente()
            if self._eh_login():
                return
        # Pelo atalho Ctrl+T (menu Arquivo > "Trocar o perfil"). NÃO usar a ação de
        # acessibilidade do menu: ela abre uma janela modal e a chamada não retorna,
        # travando o robô. O botão "Trocar Perfil" da barra não tem nome.
        for _tentativa in range(2):
            ponte.para_frente(self.principal or self.hwnd)
            time.sleep(0.5)
            self.ent.teclas("ctrl", "t")
            fim = time.time() + 15
            while time.time() < fim:
                time.sleep(0.5)
                js = self.janelas()
                if self.principal and js and js[0] == self.principal:
                    continue                     # a janela de login ainda não abriu
                self.janela_frente()
                if self._eh_login():
                    return
                for b in ("Sim", "OK"):          # eventual confirmação de troca de perfil
                    if self.nos("push button", b):
                        self.apertar(b)
                        break
        raise ErroReceitanet("A janela de troca de perfil não abriu (Ctrl+T)")

    def fazer_login(self, cnpj):
        t0 = time.time()
        try:
            return self._fazer_login(cnpj)
        finally:
            self.tempos["etapas"].append(("login", time.time() - t0))

    def _fazer_login(self, cnpj):
        cnpj = so_digitos(cnpj).zfill(14)
        alvo = formatar_cnpj(cnpj)
        self._abrir_login()
        dialogo = self.hwnd

        # 1) certificado
        certificado = None
        for t in self.nos("table"):
            for i, linha in enumerate(self.ler_tabela(t)):
                if any(normalizar(config.CERTIFICADO_CONTEM) in normalizar(c) for c in linha):
                    certificado = (t, i)
                    break
            if certificado:
                break
        if certificado is None:
            raise ErroLogin(f"Certificado contendo '{config.CERTIFICADO_CONTEM}' não está na lista")
        tabela, linha = certificado
        self.jab.selecionar_indice(tabela, linha * self.jab.info_tabela(tabela).columnCount)
        time.sleep(0.3)

        # 2) perfil Procurador
        combos = self._ordenar_y(self.nos("combo box"))
        self.selecionar_combo(combos[0], "Procurador")

        # 3) Quem você representa? CNPJ + número
        # (Falta de campo aqui é tela ainda se redesenhando, ex.: o RDP acabou de conectar,
        # e não recusa da Receita: por isso ErroReceitanet, que o robô tenta de novo.)
        combos = self._ordenar_y(self.nos("combo box"))
        if len(combos) < 2:
            raise ErroReceitanet("O campo 'Quem você representa?' não apareceu")
        self.selecionar_combo(combos[1], "CNPJ")
        fim = time.time() + 5
        while True:
            combos = self._ordenar_y(self.nos("combo box"))
            campos = []
            if len(combos) >= 2:
                c2 = combos[1].context_info
                campos = [n for n in self.nos("text")
                          if n.context_info.x > c2.x and abs(n.context_info.y - c2.y) <= 10]
            if campos or time.time() > fim:
                break
            time.sleep(0.5)
            self.atualizar()
        if not campos:
            raise ErroReceitanet("Campo do CNPJ representado não encontrado")
        self.definir_campo(campos[0], alvo, digitos=cnpj)

        # 4) Entrar (ou "Trocar perfil") e aguardar
        self.apertar(self._botao_login() or "Entrar")
        fim = time.time() + config.TEMPO_MAX_LOGIN
        while time.time() < fim:
            time.sleep(0.8)
            msg = self.ler_mensagem_frente(ignorar=(dialogo,))
            if msg:
                raise ErroLogin(f"Login recusado: {msg}")
            js = self.janelas()
            if not js or js[0] == dialogo:
                continue                     # ainda autenticando
            if self.hwnd != js[0]:
                self.usar_janela(js[0])      # (ler_mensagem_frente pode já ter lido esta janela)
            if self._eh_login():
                continue
            nomes = " ".join(n.context_info.name for n in self.nos() if n.context_info.name)
            if alvo in nomes:
                self.principal = js[0]
                log.info("Logado como procurador de %s", alvo)
                return
        raise ErroLogin(f"Não confirmei o login (não apareceu 'Representando o CNPJ {alvo}')")

    # ------------------------------------------------------------------ pesquisa
    # ---- Filtros: rótulos numa LISTA à esquerda e valores numa TABELA de 1 coluna à direita
    @staticmethod
    def _valor(no):
        """Texto de uma célula (o checkbox vem como 'true'/'false' no nome virtual)."""
        return no.context_info.name or (no.virtual_accessible_name or "")

    def _filtros(self):
        """(rotulos, nos_dos_rotulos, tabela_de_valores) da área 'refinar a busca'."""
        for lista in self.nos("list"):
            itens = [n for n in lista.children if n.context_info.role_en_US in ("label", "list item")]
            rotulos = [normalizar(n.context_info.name).rstrip(" *") for n in itens]
            if not any(r.startswith("data") for r in rotulos):
                continue
            for t in self.nos("table"):
                info = self.jab.info_tabela(t)
                if info.columnCount == 1 and info.rowCount == len(itens):
                    return rotulos, itens, t
        return None, None, None

    def _valores_filtros(self):
        rotulos, _itens, tabela = self._filtros()
        if tabela is None:
            return {}
        tabela.refresh()
        return dict(zip(rotulos, (self._valor(c) for c in tabela.children)))

    @staticmethod
    def _linha(rotulos, tipo):
        """Linha do filtro: aceita 'Data Inicio', 'Data de início', 'Data Inicial' etc."""
        chaves = {"inicio": ("inicio", "inicial"), "fim": ("fim", "final"), "ultimo": ("ultimo arquivo",)}[tipo]
        for i, r in enumerate(rotulos):
            if (tipo == "ultimo" or r.startswith("data")) and any(k in r for k in chaves):
                return i
        return None

    def _ponto_celula(self, tabela, item_rotulo, dx=12):
        """Centro vertical da linha (pelo rótulo, que tem posição) na coluna de valores."""
        t, r = tabela.context_info, item_rotulo.context_info
        return t.x + dx, r.y + r.height / 2

    def _mouse_celula(self, tabela, item_rotulo, duplo=False, dx=12):
        x, y = self._ponto_celula(tabela, item_rotulo, dx)
        self.trazer_frente()
        self.ent.clicar(*self._para_tela(x, y), duplo=duplo)

    @staticmethod
    def _mesma_data(lido, valor):
        return sorted(so_digitos(lido)) == sorted(so_digitos(valor)) and len(so_digitos(lido)) == 8

    def _preencher_filtros(self, consulta, hoje):
        def data(txt):
            return txt.replace("{ano}", str(config.ANO)).replace("{hoje}", hoje.strftime("%d/%m/%Y"))

        rotulos, itens, tabela = self._filtros()
        if tabela is None:
            raise ErroReceitanet("Área de filtros (Data início / Data fim) não encontrada")

        for tipo, valor in (("inicio", data(consulta["data_inicio"])), ("fim", data(consulta["data_fim"]))):
            linha = self._linha(rotulos, tipo)
            if linha is None:
                raise ErroReceitanet(f"Filtro de data '{tipo}' não está na tela: {rotulos}")
            # 1ª tentativa: seleciona a célula pela acessibilidade e digita (F2 = editar)
            self._celula(tabela, linha, 0)
            self.ent.teclas("f2")
            self.ent.teclas("ctrl", "a")
            self.ent.digitar(valor)
            self.ent.teclas("enter")

            def gravou(rot=rotulos[linha], valor=valor):
                return self._mesma_data(self._valores_filtros().get(rot, ""), valor)

            if not self._esperar(gravou, config.PAUSA * 2):
                # 2ª tentativa: duplo clique na célula
                self._mouse_celula(tabela, itens[linha], duplo=True, dx=60)
                self.ent.teclas("ctrl", "a")
                self.ent.digitar(valor)
                self.ent.teclas("enter")
                self._esperar(gravou, config.PAUSA * 2)
            lido = self._valores_filtros().get(rotulos[linha], "")
            if not self._mesma_data(lido, valor):
                raise ErroReceitanet(f"O filtro '{rotulos[linha]}' ficou {lido!r} (esperado {valor})")

        if consulta.get("ultimo_arquivo"):
            linha = self._linha(rotulos, "ultimo")
            if linha is None:
                log.warning("Caixa 'Último arquivo transmitido' não encontrada")
            else:
                def marcada():
                    # Relê só a tabela de filtros (a janela inteira acabou de ser relida
                    # depois das listas)
                    return normalizar(self._valores_filtros().get(rotulos[linha], "")) == "true"

                # Lê duas vezes antes de clicar: se já estiver marcada, não toca nela
                ja_marcada = marcada()
                if not ja_marcada:
                    time.sleep(config.PAUSA)
                    ja_marcada = marcada()
                if not ja_marcada:
                    # UMA ação só (clique). Nunca alternar de novo: a leitura logo após o
                    # clique pode vir atrasada e uma 2ª ação desmarcaria a caixa.
                    self._mouse_celula(tabela, itens[linha])
                    # O clique só abre a edição da célula; o valor só vale depois de
                    # confirmado com Enter (igual às datas). Sem isso a pesquisa saía
                    # com a caixa desmarcada.
                    time.sleep(config.PAUSA)
                    self.ent.teclas("enter")
                    self._esperar(marcada, config.PAUSA * 5, intervalo=0.4)
                    estado = self._valores_filtros().get(rotulos[linha], "")
                    if normalizar(estado) != "true":
                        log.warning("A caixa 'Último arquivo transmitido' foi clicada, mas a leitura "
                                    "devolveu %r; seguindo (não muda a conferência)", estado)

    def _tabela_resultados(self):
        tabelas = [t for t in self.nos("table") if (self.jab.info_tabela(t).columnCount or 0) >= 5]
        return max(tabelas, key=lambda t: self.jab.info_tabela(t).columnCount) if tabelas else None

    def resultados(self):
        t = self._tabela_resultados()
        return [l for l in self.ler_tabela(t) if any(l)] if t is not None else []

    _LISTAS = ("sistema", "tipo_arquivo", "tipo_pesquisa")

    def _selecionar_listas(self, consulta):
        """Escolhe sistema, tipo de arquivo e tipo de pesquisa.

        Rápido: relê a janela inteira só depois da última lista (é quando aparecem os
        filtros) e então confere as três na tela. Se alguma não estiver certa (o
        ReceitanetBX pode recriar as listas ao trocar o sistema), refaz do jeito
        antigo, relendo a tela depois de cada lista.
        """
        def escolher(i, rapido):
            combos = self._ordenar_y(self.nos("combo box"))
            if len(combos) <= i:
                raise ErroReceitanet(f"Lista nº {i + 1} da pesquisa não encontrada")
            # No modo rápido não relê a tela a cada lista (relê uma vez no fim) e não
            # digita (plano B): com a leitura velha, o texto poderia cair em outra lista.
            self.selecionar_combo(combos[i], consulta[self._LISTAS[i]], reler=not rapido,
                                  digitar=not rapido)

        try:
            for i in range(len(self._LISTAS)):
                escolher(i, rapido=True)
            self.atualizar()
            combos = self._ordenar_y(self.nos("combo box"))
            if len(combos) >= len(self._LISTAS) and all(
                    _casa(self._valor_combo(combos[i]), consulta[c]) or
                    _casa(self._valor_combo(combos[i]), consulta[c], False)
                    for i, c in enumerate(self._LISTAS)):
                return
            log.debug("Listas não conferem após o modo rápido; refazendo uma a uma")
        except ErroReceitanet as e:
            log.debug("Modo rápido das listas falhou (%s); refazendo uma a uma", e)
            self.atualizar()
        for i in range(len(self._LISTAS)):
            escolher(i, rapido=False)

    def consultar(self, consulta, hoje, cnpj):
        """Faz uma pesquisa e devolve (linhas_da_tabela, mensagens)."""
        t0 = time.time()
        if self.hwnd != self.principal:
            self.usar_janela(self.principal)
        if not self.nos(nome="Pesquisa de arquivos"):
            links = [n for n in self.nos(nome="Pesquisa")
                     if n.context_info.role_en_US not in ("menu", "label")]
            if links:
                self.acionar(min(links, key=lambda n: n.context_info.x))
                self.atualizar()

        self._selecionar_listas(consulta)

        self._preencher_filtros(consulta, hoje)
        antes = tuple(map(tuple, self.resultados()))
        t1 = time.time()
        self.apertar("Pesquisar")
        linhas, mensagens = self._aguardar_resultados(antes)
        curto = "EFD" if "Fiscal" in consulta["rotulo"] else "Contrib."
        self.tempos["etapas"] += [(f"{curto} preencher", t1 - t0), (f"{curto} aguardar resultado", time.time() - t1)]
        self._conferir_cnpj(linhas, cnpj)
        return linhas, mensagens

    def _conferir_cnpj(self, linhas, cnpj):
        """Garante que os resultados são do cliente logado (raiz do CNPJ)."""
        raiz = so_digitos(cnpj)[:8]
        for l in linhas:
            for c in l:
                d = so_digitos(c)
                if len(c) >= 10 and ("/" in c or len(d) == 14) and len(d) >= 8:
                    if d[:8] != raiz:
                        raise ErroReceitanet(f"O resultado é do CNPJ {c}, não do cliente {formatar_cnpj(cnpj)}")
                    break

    def _aguardar_resultados(self, antes):
        """Espera a tabela de resultados mudar e estabilizar.

        Para ganhar tempo, entre uma verificação e outra relê só a TABELA, não a janela
        inteira. A janela inteira é relida a cada 3 s, ao voltar de uma mensagem e
        antes de concluir "sem resultado", caso o ReceitanetBX tenha trocado a tabela
        por outra (aí a antiga nunca mudaria).
        """
        mensagens, ultimo = [], None
        inicio = time.time()
        time.sleep(1)
        releu_em = None
        while time.time() - inicio < config.TEMPO_MAX_PESQUISA:
            msg = self.ler_mensagem_frente(ignorar=(self.principal,))
            if msg:
                mensagens.append(msg)
            completa = (msg or self.hwnd != self.principal or releu_em is None
                        or time.time() - releu_em >= 3)
            if completa:
                self.usar_janela(self.principal)
                releu_em = time.time()
            linhas = self.resultados()
            assinatura = tuple(map(tuple, linhas))
            if assinatura != antes:
                if assinatura == ultimo:
                    return linhas, mensagens      # estabilizou
                ultimo = assinatura
            elif time.time() - inicio > config.TEMPO_SEM_RESULTADO:
                if not completa:
                    releu_em = None               # confere com a janela inteira antes de desistir
                    continue
                return [], mensagens              # nada novo veio desta pesquisa
            # Resultado ainda não veio: confere de novo logo. Já veio: espera 1,5 s (como
            # antes) para confirmar que a tabela terminou de carregar e não está pela metade.
            time.sleep(1.5 if ultimo is not None else 0.8)
        raise ErroReceitanet("Tempo esgotado esperando o resultado da pesquisa")
