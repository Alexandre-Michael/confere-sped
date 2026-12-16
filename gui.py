"""ConfereSPED — interface gráfica do robô de conferência de SPED no ReceitanetBX."""
import logging
import os
import queue
import re
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

import config
import robo

# ---------------------------------------------------------------- tema
BG = "#0A0F1E"          # fundo da janela
PAINEL = "#111933"      # cartões
PAINEL2 = "#18213F"     # campos
BORDA = "#243056"
TEXTO = "#E8EEFA"
SUB = "#8B9AC0"
APAGADO = "#4A5678"
AZUL = "#3B82F6"
AZUL2 = "#2563EB"
CIANO = "#22D3EE"
LARANJA = "#F28C28"     # cor de destaque
VERDE = "#22C55E"
VERMELHO = "#EF4444"
AMARELO = "#EAB308"
ROXO = "#A855F7"
CONSOLE = "#070B16"


def _fonte(*familias):
    disponiveis = set(tkfont.families())
    return next((f for f in familias if f in disponiveis), "TkDefaultFont")


class _FilaLog(logging.Handler):
    def __init__(self, fila):
        super().__init__()
        self.fila = fila
        self.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))

    def emit(self, record):
        self.fila.put((record.levelno, self.format(record)))


class Botao(tk.Label):
    """Botão plano com cor, hover e estado desligado (tk.Button não deixa estilizar no Windows)."""

    ESTILOS = {
        "primario": (AZUL, AZUL2, "#FFFFFF"),
        "perigo": ("#3A1420", "#56182A", "#FF8A8A"),
        "alerta": ("#3A2A0E", "#523B12", "#FFC768"),
        "fantasma": (PAINEL2, "#223061", TEXTO),
        "sucesso": ("#123524", "#18492F", "#7CF0A8"),
    }

    def __init__(self, pai, texto, comando, estilo="fantasma", fonte=None, padx=14, pady=8, **kw):
        self.cor, self.cor_hover, self.cor_texto = self.ESTILOS[estilo]
        super().__init__(pai, text=texto, bg=self.cor, fg=self.cor_texto, cursor="hand2",
                         font=fonte, padx=padx, pady=pady, **kw)
        self.comando, self.ligado = comando, True
        self.bind("<Enter>", lambda e: self.ligado and self.config(bg=self.cor_hover))
        self.bind("<Leave>", lambda e: self.config(bg=self.cor if self.ligado else PAINEL2))
        self.bind("<Button-1>", lambda e: self.ligado and self.comando())

    def ativar(self, ligado):
        self.ligado = ligado
        self.config(bg=self.cor if ligado else PAINEL2, fg=self.cor_texto if ligado else APAGADO,
                    cursor="hand2" if ligado else "arrow")

    def state(self, estados):            # compatível com o jeito antigo (ttk)
        self.ativar("disabled" not in estados)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ConfereSPED")
        self.configure(bg=BG)
        self._icone_janela()
        # Tamanhos em pixels acompanham o zoom do Windows (125% etc.), como as letras
        self.z = max(1.0, self.winfo_fpixels("1i") / 96.0)
        larg = min(int(1240 * self.z), self.winfo_screenwidth() - 40)
        alt = min(int(800 * self.z), self.winfo_screenheight() - 80)
        self.geometry(f"{larg}x{alt}+{max((self.winfo_screenwidth() - larg) // 2, 0)}+20")
        self.minsize(min(int(1080 * self.z), larg), min(int(640 * self.z), alt))

        f = _fonte("Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans")
        m = _fonte("Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono")
        self.F = {
            "titulo": (f, 20, "bold"), "sub": (f, 10), "rotulo": (f, 9, "bold"), "campo": (f, 10),
            "texto": (f, 10), "botao": (f, 10, "bold"), "grande": (f, 13, "bold"), "num": (f, 22, "bold"),
            "mini": (f, 8, "bold"), "mono": (m, 9), "logo": (f, 15, "bold"),
        }
        self._estilo_ttk()

        self.fila = queue.Queue()
        robo.configurar_log(config.PASTA_SAIDA)
        logging.getLogger().addHandler(_FilaLog(self.fila))

        self.parar = threading.Event()
        self.cancelar = threading.Event()
        self.pedido_rdp = threading.Event()    # Ctrl+Shift+F11: fechar o RDP entre um cliente e outro
        self.trabalhando = False
        self.ouvinte_f12 = None
        self._prog = None                      # painel ao vivo da conferência
        self.hud = None                        # mini-painel flutuante durante a conferência
        self._modo_visao = None

        self._total, self._ignorados, self._contado = None, 0, None
        self._montar()
        for var in (self.var_planilha, self.var_de, self.var_ate):
            var.trace_add("write", self._contar_clientes)
        self._vigiar_status()
        self.after(200, self._drenar_log)
        self.after(60, self._animar)
        self.protocol("WM_DELETE_WINDOW", self._fechar)

    # ------------------------------------------------------------------ peças visuais
    def _estilo_ttk(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("Escuro.Vertical.TScrollbar", background=PAINEL2, troughcolor=CONSOLE,
                     bordercolor=CONSOLE, arrowcolor=SUB, lightcolor=PAINEL2, darkcolor=PAINEL2)
        st.map("Escuro.Vertical.TScrollbar", background=[("active", BORDA)])

    def _cartao(self, pai, titulo, icone="", acento=AZUL):
        quadro = tk.Frame(pai, bg=PAINEL, highlightthickness=1, highlightbackground=BORDA)
        topo = tk.Frame(quadro, bg=PAINEL)
        topo.pack(fill="x", padx=16, pady=(12, 6))
        tk.Frame(topo, bg=acento, width=3, height=14).pack(side="left", padx=(0, 8))
        tk.Label(topo, text=f"{icone}  {titulo}".strip().upper(), bg=PAINEL, fg=SUB,
                 font=self.F["rotulo"]).pack(side="left")
        corpo = tk.Frame(quadro, bg=PAINEL)
        corpo.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        return quadro, corpo, topo

    def _campo(self, pai, var, largura=12):
        return tk.Entry(pai, textvariable=var, width=largura, bg=PAINEL2, fg=TEXTO, insertbackground=CIANO,
                        relief="flat", font=self.F["campo"], highlightthickness=1,
                        highlightbackground=BORDA, highlightcolor=AZUL, disabledbackground=PAINEL2)

    def _grade_inline(self, pai, campos):
        """Duas colunas de [rótulo][campo] na mesma linha (compacto)."""
        for i, (rotulo, var, larg) in enumerate(campos):
            if rotulo is None:
                continue
            lin, col = divmod(i, 2)
            tk.Label(pai, text=rotulo, bg=PAINEL, fg=SUB, font=self.F["sub"], anchor="w").grid(
                row=lin, column=col * 2, sticky="w", padx=(0 if col == 0 else 12, 8), pady=4)
            self._campo(pai, var, larg).grid(row=lin, column=col * 2 + 1, sticky="w", ipady=4, pady=4)

    def _grade_campos(self, pai, campos, colunas=2):
        for i, (rotulo, var, larg) in enumerate(campos):
            if rotulo is None:
                continue
            lin, col = divmod(i, colunas)
            tk.Label(pai, text=rotulo, bg=PAINEL, fg=SUB, font=self.F["sub"], anchor="w").grid(
                row=lin * 2, column=col, sticky="w", padx=(0, 14), pady=(6, 2))
            self._campo(pai, var, larg).grid(row=lin * 2 + 1, column=col, sticky="we", padx=(0, 14), ipady=5)
        for c in range(colunas):
            pai.grid_columnconfigure(c, weight=1)

    # ------------------------------------------------------------------ tela
    def _montar(self):
        self._cabecalho()
        rod = tk.Frame(self, bg=BG)
        rod.pack(side="bottom", fill="x", padx=18, pady=(8, 10))
        self.var_rodape = tk.StringVar(value="Pronto.")
        tk.Label(rod, textvariable=self.var_rodape, bg=BG, fg=SUB, font=self.F["sub"], anchor="w").pack(
            side="left", fill="x", expand=True)
        tk.Label(rod, text=config.CREDITOS, bg=BG, fg=APAGADO, font=self.F["sub"]).pack(side="right")

        corpo = tk.Frame(self, bg=BG)
        corpo.pack(fill="both", expand=True, padx=18, pady=(14, 0))
        esq = tk.Frame(corpo, bg=BG, width=int(440 * self.z))
        esq.pack(side="left", fill="y")
        esq.pack_propagate(False)
        dir_ = tk.Frame(corpo, bg=BG)
        dir_.pack(side="left", fill="both", expand=True, padx=(16, 0))

        # ---- Planilha
        q, c, _ = self._cartao(esq, "Planilha de clientes", "▤", CIANO)
        q.pack(fill="x")
        self.var_planilha = tk.StringVar()
        linha = tk.Frame(c, bg=PAINEL)
        linha.pack(fill="x")
        self._campo(linha, self.var_planilha, 10).pack(side="left", fill="x", expand=True, ipady=6)
        Botao(linha, "Escolher…", self._escolher, "fantasma", self.F["botao"], padx=12, pady=6).pack(
            side="left", padx=(8, 0))
        self.var_contagem = tk.StringVar(value="Escolha a planilha para ver quantos clientes podem ser consultados.")
        tk.Label(c, textvariable=self.var_contagem, bg=PAINEL, fg=CIANO, font=self.F["sub"],
                 wraplength=360, justify="left", anchor="w").pack(fill="x", pady=(10, 0))

        # ---- Parâmetros
        q, c, _ = self._cartao(esq, "Parâmetros", "◷", AZUL)
        q.pack(fill="x", pady=(12, 0))
        self.var_hoje = tk.StringVar(value=date.today().strftime("%d/%m/%Y"))
        self.var_ano = tk.StringVar(value=str(config.ANO))
        self.var_cert = tk.StringVar(value=config.CERTIFICADO_CONTEM)
        self.var_escritorio = tk.StringVar(value=config.NOME_ESCRITORIO)
        self.var_dia = tk.StringVar(value=str(config.EFD_ICMS_IPI_DIA_VENCIMENTO))
        self.var_dia_contrib = tk.StringVar(value=str(config.EFD_CONTRIB_DIA_UTIL))
        self.var_de = tk.StringVar()
        self.var_ate = tk.StringVar()
        self.var_pausa = tk.StringVar(value=str(config.PAUSA))
        self._grade_inline(c, [("Data de referência", self.var_hoje, 11), (None, None, None),
                               ("Do cliente nº", self.var_de, 6), ("até o nº", self.var_ate, 6)])
        tk.Label(c, text="Intervalo vazio = do primeiro ao último cliente.", bg=PAINEL, fg=APAGADO,
                 font=self.F["sub"], anchor="w").grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))

        # ---- Avançado (recolhível)
        q, c, topo = self._cartao(esq, "Avançado", "⚙", LARANJA)
        q.pack(fill="x", pady=(12, 0))
        self.btn_avancado = tk.Label(topo, text="Mostrar ▾", bg=PAINEL, fg=CIANO, font=self.F["rotulo"],
                                     cursor="hand2")
        self.btn_avancado.pack(side="right")
        self.btn_avancado.bind("<Button-1>", lambda e: self._alternar_avancado())
        topo.bind("<Button-1>", lambda e: self._alternar_avancado())
        self._corpo_avancado = c
        self.frm_avancado = av = tk.Frame(c, bg=PAINEL)
        tk.Label(c, text="Fica salvo até você mudar ou restaurar os padrões.", bg=PAINEL, fg=APAGADO,
                 font=self.F["sub"], anchor="w").pack(fill="x")
        self.vars_datas = {k["chave"]: (tk.StringVar(), tk.StringVar()) for k in config.CONSULTAS}
        self._datas_mostradas = {}
        le = tk.Frame(av, bg=PAINEL)
        le.pack(fill="x", pady=(2, 0))
        tk.Label(le, text="Nome do escritório", bg=PAINEL, fg=SUB, font=self.F["sub"]).pack(side="left", padx=(0, 8))
        self._campo(le, self.var_escritorio, 20).pack(side="left", fill="x", expand=True, ipady=4)
        campos = [("Ano conferido", self.var_ano, 10), ("Certificado", self.var_cert, 8),
                  ("EFD (dia)", self.var_dia, 10), ("Contrib. (dia)", self.var_dia_contrib, 8)]
        for k in config.CONSULTAS:
            ini, fim = self.vars_datas[k["chave"]]
            curto = "EFD de" if k["chave"] == "EFD_ICMS_IPI" else "Contrib. de"
            campos += [(curto, ini, 10), ("até", fim, 9)]
        campos += [("Pausa (s)", self.var_pausa, 10)]
        grade = tk.Frame(av, bg=PAINEL)
        grade.pack(fill="x", pady=(2, 0))
        self._grade_inline(grade, campos)
        Botao(grade, "↺  Restaurar padrões", self._restaurar_padroes, "fantasma", self.F["botao"],
              padx=10, pady=4).grid(row=(len(campos) - 1) // 2, column=2, columnspan=2, sticky="w", padx=(12, 0))
        for chave, (v_ini, v_fim) in self.vars_datas.items():      # datas alteradas e salvas
            salvas = (config.DATAS_PESQUISA.get(chave) or ["", ""]) + ["", ""]
            v_ini.set(salvas[0])
            v_fim.set(salvas[1])
        self.var_ano.trace_add("write", self._atualizar_datas)
        self.var_hoje.trace_add("write", self._atualizar_datas)
        self._atualizar_datas()

        # ---- ReceitanetBX (detalhes)
        q, c, _ = self._cartao(esq, "ReceitanetBX", "◉", VERDE)
        q.pack(fill="x", pady=(12, 0))
        self._cartao_rfb = q
        self.lbl_rfb = tk.Label(c, bg=PAINEL, fg=SUB, font=self.F["sub"], wraplength=370, justify="left",
                                anchor="w")
        self.lbl_rfb.pack(fill="x")
        lr = tk.Frame(c, bg=PAINEL)
        lr.pack(fill="x", pady=(10, 0))
        self.btns_rfb = [Botao(lr, "Abrir ReceitanetBX", self._abrir_rfb, fonte=self.F["botao"], pady=5),
                         Botao(lr, "Testar conexão", self._testar, fonte=self.F["botao"], pady=5)]
        for b in self.btns_rfb:
            b.pack(side="left", padx=(0, 8))

        # ======== Coluna da direita
        # ---- Comandos
        q, c, _ = self._cartao(dir_, "Comandos", "▶", AZUL)
        q.pack(fill="x")
        l1 = tk.Frame(c, bg=PAINEL)
        l1.pack(fill="x")
        self.btn_iniciar = Botao(l1, "▶   INICIAR CONFERÊNCIA", self._iniciar, "primario", self.F["grande"],
                                 padx=26, pady=12)
        self.btn_iniciar.pack(side="left")
        self.btn_parar = Botao(l1, "■  Parar (F12)", self._pedir_parada, "alerta", self.F["botao"], pady=12)
        self.btn_parar.pack(side="left", padx=(10, 0))
        self.btn_cancelar = Botao(l1, "✕  Interromper sem salvar", self._cancelar, "perigo", self.F["botao"],
                                  pady=12)
        self.btn_cancelar.pack(side="left", padx=(10, 0))
        l2 = tk.Frame(c, bg=PAINEL)
        l2.pack(fill="x", pady=(10, 0))
        self.btn_pasta = Botao(l2, "↗  Abrir relatórios", self._abrir_pasta, "sucesso", self.F["botao"], pady=6)
        self.btn_pasta.pack(side="right")
        self.btn_simular = Botao(l2, "Simular", self._simular, fonte=self.F["botao"], pady=6)
        self.btn_casos = Botao(l2, "Simulação de casos", self._simulacao, fonte=self.F["botao"], pady=6)
        self.btn_whats = Botao(l2, "", self._janela_whatsapp, fonte=self.F["botao"], pady=6)
        self.btn_whats.pack(side="right", padx=(0, 8))
        self._rotulo_whats()
        l3 = tk.Frame(c, bg=PAINEL)
        l3.pack(fill="x", pady=(10, 0))
        self.btn_rdp = Botao(l3, "⏏  Iniciar e desconectar RDP", lambda: self._iniciar(desconectar_rdp=True),
                             fonte=self.F["botao"], pady=6)
        self.btn_rdp.pack(side="left")
        tk.Label(l3, text="fecha a Área de Trabalho Remota sem bloquear a VM; o robô continua",
                 bg=PAINEL, fg=APAGADO, font=self.F["sub"]).pack(side="left", padx=(10, 0))
        for b in (self.btn_simular, self.btn_casos):
            b.pack(side="left", padx=(0, 8))
        self.btn_parar.ativar(False)
        self.btn_cancelar.ativar(False)

        # ---- Painel ao vivo
        q, c, topo = self._cartao(dir_, "Conferência ao vivo", "◆", CIANO)
        q.pack(fill="x", pady=(12, 0))
        self.var_fase = tk.StringVar(value="Aguardando início")
        tk.Label(topo, textvariable=self.var_fase, bg=PAINEL, fg=APAGADO, font=self.F["rotulo"]).pack(side="right")
        cards = tk.Frame(c, bg=PAINEL)
        cards.pack(fill="x")
        self.vars_kpi = {}
        for i, (chave, rotulo, cor) in enumerate((("clientes", "CLIENTES", CIANO), ("irregulares", "IRREGULARES", VERMELHO),
                                                  ("outros", "OUTRAS PENDÊNCIAS", AMARELO),
                                                  ("tempo", "TEMPO RESTANTE", VERDE))):
            k = tk.Frame(cards, bg=PAINEL2, highlightthickness=0)
            k.grid(row=0, column=i, sticky="we", padx=(0 if i == 0 else 10, 0))
            cards.grid_columnconfigure(i, weight=1, uniform="kpi")
            tk.Frame(k, bg=cor, height=3).pack(fill="x")
            v = tk.StringVar(value="—")
            self.vars_kpi[chave] = v
            tk.Label(k, textvariable=v, bg=PAINEL2, fg=cor, font=self.F["num"], anchor="w").pack(
                fill="x", padx=14, pady=(8, 0))
            tk.Label(k, text=rotulo, bg=PAINEL2, fg=SUB, font=self.F["mini"], anchor="w").pack(
                fill="x", padx=14, pady=(0, 10))
        self.barra = tk.Canvas(c, height=12, bg=PAINEL, highlightthickness=0)
        self.barra.pack(fill="x", pady=(14, 4))
        self.barra.bind("<Configure>", lambda e: self._desenhar_barra())
        self.var_atual = tk.StringVar(value="Nenhuma conferência em andamento.")
        tk.Label(c, textvariable=self.var_atual, bg=PAINEL, fg=TEXTO, font=self.F["texto"], anchor="w").pack(fill="x")

        # ---- Console
        q, c, topo = self._cartao(dir_, "Console", "›_", VERDE)
        q.pack(fill="both", expand=True, pady=(12, 0))
        self.btn_limpar = Botao(topo, "Limpar console", self._limpar_console, fonte=self.F["mini"], padx=10, pady=3)
        self.btn_limpar.pack(side="right")
        moldura = tk.Frame(c, bg=CONSOLE, highlightthickness=1, highlightbackground=BORDA)
        moldura.pack(fill="both", expand=True)
        self.txt = tk.Text(moldura, bg=CONSOLE, fg="#C8D3EA", insertbackground=CIANO, relief="flat",
                           font=self.F["mono"], wrap="word", padx=12, pady=10, state="disabled",
                           selectbackground="#23356B", borderwidth=0, highlightthickness=0)
        rolagem = ttk.Scrollbar(moldura, orient="vertical", command=self.txt.yview,
                                style="Escuro.Vertical.TScrollbar")
        self.txt.configure(yscrollcommand=rolagem.set)
        rolagem.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="both", expand=True)
        for tag, cor in (("hora", APAGADO), ("erro", "#FF6B6B"), ("aviso", "#FFC857"), ("ok", "#4ADE80"),
                         ("irr", "#FF8A8A"), ("cliente", CIANO), ("info", "#C8D3EA")):
            self.txt.tag_configure(tag, foreground=cor)
        self.txt.tag_configure("cliente", font=(self.F["mono"][0], 9, "bold"))


    def _cabecalho(self):
        cab = tk.Canvas(self, height=96, bg=BG, highlightthickness=0)
        cab.pack(fill="x")
        self._cab = cab
        self.var_pilula = ("…", SUB)
        cab.bind("<Configure>", lambda e: self._desenhar_cabecalho())

    def _desenhar_cabecalho(self):
        c, w, h = self._cab, self._cab.winfo_width(), 96
        c.delete("all")
        # Degradê azul-noite -> azul, com brilho no meio
        a, b = (10, 15, 30), (19, 44, 102)
        passos = 80
        for i in range(passos):
            t = i / (passos - 1)
            t = 1 - abs(2 * t - 1) ** 1.6                              # mais claro no centro
            cor = "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))
            x0 = w * i / passos
            c.create_rectangle(x0, 0, x0 + w / passos + 1, h, fill=cor, outline="")
        c.create_rectangle(0, h - 3, w, h, fill=LARANJA, outline="")
        c.create_rectangle(0, h - 3, w * 0.35, h, fill=CIANO, outline="")
        # Logo do ConfereSPED (se a pasta assets faltar, volta às iniciais do escritório)
        logo = self._logo(54)
        if logo:
            c.create_image(49, 47, image=logo)
        else:
            self._ret_arred(c, 22, 20, 76, 74, 13, LARANJA)
            c.create_text(49, 47, text=self._iniciais(), fill="#FFFFFF", font=self.F["logo"])
        c.create_text(92, 24, text=config.NOME_ESCRITORIO.upper(), anchor="w", fill="#9FB3E6",
                      font=self.F["mini"])
        c.create_text(92, 48, text="ConfereSPED", anchor="w", fill="#FFFFFF", font=self.F["titulo"])
        c.create_text(92, 76, text="EFD ICMS/IPI  •  EFD-Contribuições  •  ReceitanetBX", anchor="w",
                      fill=SUB, font=self.F["sub"])
        # Pílula de status do ReceitanetBX
        texto, cor = self.var_pilula
        larg = tkfont.Font(font=self.F["botao"]).measure(texto) + 46
        x1 = w - 22
        self._ret_arred(c, x1 - larg, 32, x1, 62, 15, "#0E1631", contorno=cor)
        c.create_oval(x1 - larg + 14, 42, x1 - larg + 24, 52, fill=cor, outline="")
        c.create_text(x1 - larg + 32, 47, text=texto, anchor="w", fill=TEXTO, font=self.F["botao"])

    def _logo(self, tam):
        """Logo no tamanho pronto mais próximo de `tam` px (assets/logo_<tam>.png), ou None."""
        cache = self.__dict__.setdefault("_logos", {})
        pasta = os.path.join(config.BASE_DIR, "assets")
        try:
            prontos = [int(n[5:-4]) for n in os.listdir(pasta)
                       if n.startswith("logo_") and n.endswith(".png") and n[5:-4].isdigit()]
        except OSError:
            return None
        if not prontos:
            return None
        t = min(prontos, key=lambda p: abs(p - tam))
        if t not in cache:
            try:
                cache[t] = tk.PhotoImage(file=os.path.join(pasta, f"logo_{t}.png"))
            except tk.TclError:
                return None
        return cache[t]

    def _icone_janela(self):
        """Ícone da janela e da barra de tarefas (vale também para as janelas filhas)."""
        try:
            ico = os.path.join(config.BASE_DIR, "assets", "icone.ico")
            if os.name == "nt" and os.path.exists(ico):
                self.iconbitmap(default=ico)
            else:
                imgs = [i for i in (self._logo(16), self._logo(32), self._logo(64)) if i]
                if imgs:
                    self.iconphoto(True, *imgs)
        except tk.TclError:
            pass

    @staticmethod
    def _iniciais():
        """Logo: iniciais do nome do escritório (ex.: "Seu Escritório Contábil" -> "SE")."""
        palavras = [p for p in config.NOME_ESCRITORIO.split() if p[:1].isalnum()]
        return "".join(p[0] for p in palavras[:2]).upper() or "SP"

    @staticmethod
    def _ret_arred(c, x0, y0, x1, y1, r, cor, contorno=""):
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        c.create_polygon(pts, smooth=True, fill=cor, outline=contorno, width=1.5 if contorno else 0)

    # ------------------------------------------------------------------ painel ao vivo
    def _desenhar_barra(self):
        c = self.barra
        w, h = max(c.winfo_width(), 10), 12
        c.delete("all")
        self._ret_arred(c, 0, 0, w, h, 6, PAINEL2)
        p = self._prog
        frac = (p["feitos"] / p["total"]) if p and p["total"] else 0
        if frac > 0:
            fim = max(w * frac, 12)
            passos = 24
            for i in range(passos):                                   # degradê azul -> ciano
                t = i / (passos - 1)
                cor = "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in ((59, 34), (130, 211), (246, 238)))
                x0 = fim * i / passos
                c.create_rectangle(x0, 0, x0 + fim / passos + 1, h, fill=cor, outline="")
            self._ret_arred(c, 0, 0, fim, h, 6, "", contorno="")
        if p and self.trabalhando:                                    # brilho correndo na barra
            limite = w * frac if frac > 0 else w
            x = (time.time() * 180) % (limite + 80) - 60
            x0, x1 = max(x, 0), min(x + 60, limite)
            if x1 > x0:
                cor = "#7DD3FC" if frac > 0 else "#2A3A6E"
                c.create_rectangle(x0, 3, x1, h - 3, fill=cor, outline="")

    def _animar(self):
        if self.trabalhando and self._prog:
            self._desenhar_barra()
            self._desenhar_hud(so_barra=True)
            if self.hud is not None and time.time() - getattr(self, "_topo_em", 0) > 2:
                self._topo_em = time.time()              # o robô traz o ReceitanetBX à frente:
                try:                                     # recoloca o mini-painel por cima, sem foco
                    import telas
                    if getattr(self, "_hud_hwnd", None):
                        telas.manter_no_topo(self._hud_hwnd)
                    else:
                        self.hud.attributes("-topmost", True)
                except Exception:
                    pass
        self.after(60, self._animar)

    def _progresso_inicio(self, total):
        self._prog = {"total": total, "feitos": 0, "inicio": time.time(), "irr": set(), "outros": set(),
                      "atual": None}
        self.var_fase.set("EM ANDAMENTO")
        self._atualizar_kpis()

    def _atualizar_kpis(self):
        p = self._prog
        if not p:
            return
        self.vars_kpi["clientes"].set(f"{p['feitos']}/{p['total']}")
        self.vars_kpi["irregulares"].set(str(len(p["irr"])))
        self.vars_kpi["outros"].set(str(len(p["outros"] - p["irr"])))
        if p["total"] and p["feitos"] >= p["total"]:
            self.vars_kpi["tempo"].set("concluído")
        elif p["feitos"]:
            seg = (time.time() - p["inicio"]) / p["feitos"] * (p["total"] - p["feitos"])
            self.vars_kpi["tempo"].set(f"{int(seg // 3600)}h{int(seg % 3600 // 60):02d}" if seg >= 3600
                                       else f"{int(seg // 60)}min" if seg >= 60 else "<1min")
        else:
            self.vars_kpi["tempo"].set("calculando")
        pct = int(100 * p["feitos"] / p["total"]) if p["total"] else 0
        self.title(f"{pct}% · {p['feitos']}/{p['total']} · ConfereSPED" if self.trabalhando
                   else "ConfereSPED")
        self._desenhar_barra()
        self._desenhar_hud()

    # ------------------------------------------------------------------ ver a conferência
    def _acompanhar(self):
        """Durante a conferência: janela grande oculta e mini-painel no canto.

        O mini-painel fica sempre por cima e não recebe clique nem teclado (o clique
        atravessa até o ReceitanetBX), então não atrapalha o robô.
        """
        try:
            self._modo_visao = "hud"
            self.withdraw()            # ocultar (minimizar pode esconder o mini-painel junto)
            self._abrir_hud()
        except Exception as e:
            logging.debug("Mini-painel indisponível (%s); minimizando", e)
            self._modo_visao = None
            self._fechar_hud()
            self.deiconify()
            self.iconify()

    def _abrir_hud(self):
        z = self.z
        w, h = int(400 * z), int(186 * z)
        self.hud = hud = tk.Toplevel(self)
        hud.overrideredirect(True)
        hud.attributes("-topmost", True)
        try:
            hud.attributes("-alpha", 0.93)
        except tk.TclError:
            pass
        x, y = self.winfo_screenwidth() - w - 18, self.winfo_screenheight() - h - 60
        try:
            import telas
            mons = telas.monitores()
            if mons:
                esq, topo, dir_, base = mons[0]
                x, y = dir_ - w - 16, base - h - 16
        except Exception:
            pass
        hud.geometry(f"{w}x{h}+{x}+{y}")
        self.hud_tela = tk.Canvas(hud, width=w, height=h, bg=PAINEL, highlightthickness=0)
        self.hud_tela.pack(fill="both", expand=True)
        hud.update_idletasks()
        try:
            import telas
            self._hud_hwnd = int(hud.wm_frame(), 16)
            telas.atravessavel(self._hud_hwnd)                # clique e teclado passam direto
            telas.manter_no_topo(self._hud_hwnd)
        except Exception as e:
            self._hud_hwnd = None
            logging.debug("Mini-painel sem modo 'atravessável': %s", e)
        self._topo_em = time.time()
        self._desenhar_hud()

    def _fechar_hud(self):
        if self.hud is not None:
            try:
                self.hud.destroy()
            except tk.TclError:
                pass
            self.hud = None

    def _desenhar_hud(self, so_barra=False):
        if self.hud is None or not self._prog:
            return
        c, z, p = self.hud_tela, self.z, self._prog
        w, h = int(c.cget("width")), int(c.cget("height"))
        bx0, by0, bx1, by1 = 16 * z, 70 * z, w - 16 * z, 80 * z
        frac = p["feitos"] / p["total"] if p["total"] else 0
        if not so_barra:
            c.delete("all")
            c.create_rectangle(0, 0, w, h, fill=PAINEL, outline=BORDA)
            c.create_rectangle(0, 0, w, 3 * z, fill=LARANJA, outline="")
            c.create_rectangle(0, 0, w * 0.4, 3 * z, fill=CIANO, outline="")
            logo = self._logo(32 * z)
            if logo:
                c.create_image(30 * z, 30 * z, image=logo)
            else:
                self._ret_arred(c, 14 * z, 14 * z, 46 * z, 46 * z, 8 * z, LARANJA)
                c.create_text(30 * z, 30 * z, text=self._iniciais(), fill="#FFFFFF", font=self.F["botao"])
            c.create_text(56 * z, 22 * z, text="CONFERESPED", anchor="w", fill=SUB, font=self.F["mini"])
            c.create_text(56 * z, 40 * z, text=f"{p['feitos']}/{p['total']} clientes  ·  "
                          f"{int(100 * frac)}%", anchor="w", fill=TEXTO, font=self.F["grande"])
            c.create_text(w - 16 * z, 22 * z, text=self.vars_kpi["tempo"].get(), anchor="e", fill=VERDE,
                          font=self.F["botao"])
            c.create_text(w - 16 * z, 40 * z, text="restante", anchor="e", fill=SUB, font=self.F["mini"])
            atual = p["atual"] or "iniciando…"
            c.create_text(16 * z, 100 * z, text=f"Agora: {atual}"[:52], anchor="w", fill=CIANO,
                          font=self.F["sub"])
            c.create_text(16 * z, 124 * z, text=f"● Irregulares: {len(p['irr'])}", anchor="w", fill="#FF8A8A",
                          font=self.F["mini"])
            c.create_text(140 * z, 124 * z, text=f"● Outras pendências: {len(p['outros'] - p['irr'])}",
                          anchor="w", fill=AMARELO, font=self.F["mini"])
            c.create_line(16 * z, 138 * z, w - 16 * z, 138 * z, fill=BORDA)
            c.create_text(16 * z, 153 * z, text="F12  parar e salvar", anchor="w", fill=SUB, font=self.F["mini"])
            c.create_text(w - 16 * z, 153 * z, text="Ctrl+Shift+F12  parar SEM salvar", anchor="e",
                          fill="#FF8A8A", font=self.F["mini"])
            c.create_text(16 * z, 171 * z, text="Ctrl+Shift+F11  fechar o RDP sem bloquear a VM", anchor="w",
                          fill=CIANO, font=self.F["mini"])
            resta = self.JANELA_CONFIRMAR - (time.time() - getattr(self, "_cancelar_armado_em", 0))
            if 0 < resta <= self.JANELA_CONFIRMAR and not self.cancelar.is_set():
                c.create_rectangle(1, 140 * z, w - 1, h - 1, fill="#5A1620", outline="#FF8A8A")
                c.create_text(w / 2, 155 * z, text="Descartar TODA a conferência?", fill="#FFFFFF",
                              font=self.F["botao"])
                c.create_text(w / 2, 173 * z, text=f"Aperte Ctrl+Shift+F12 de novo em {int(resta) + 1}s "
                              "· ignore para continuar", fill="#FFC9C9", font=self.F["mini"])
        c.delete("barra")
        c.create_rectangle(bx0, by0, bx1, by1, fill=PAINEL2, outline="", tags="barra")
        if frac > 0:
            c.create_rectangle(bx0, by0, bx0 + (bx1 - bx0) * frac, by1, fill=AZUL, outline="", tags="barra")
        limite = (bx1 - bx0) * (frac if frac > 0 else 1)
        x = (time.time() * 160) % (limite + 60) - 40
        x0, x1 = max(x, 0), min(x + 40, limite)
        if x1 > x0:
            c.create_rectangle(bx0 + x0, by0 + 2, bx0 + x1, by1 - 2, fill="#7DD3FC" if frac > 0 else "#2A3A6E",
                               outline="", tags="barra")

    _RX_CLIENTE = re.compile(r"\[(\d+)/(\d+)\]\s+(.*?)\s+\(\d")

    def _ler_progresso(self, msg):
        """Atualiza o painel ao vivo a partir das linhas do log do robô."""
        p = self._prog
        if not p or not self.trabalhando:
            return
        m = self._RX_CLIENTE.search(msg)
        if m:
            if p["atual"] is not None:
                p["feitos"] += 1
            p["atual"] = m.group(3)
            self.var_atual.set(f"Conferindo agora:  {m.group(3)}   (nº {m.group(1)} de {m.group(2)})")
        elif p["atual"]:
            if "Irregular (" in msg:
                p["irr"].add(p["atual"])
            elif any(t in msg for t in ("Sem acesso", "Erro no login", "Erro em ", "Verificar (")):
                p["outros"].add(p["atual"])
        self._atualizar_kpis()

    def _progresso_fim(self, texto, cor):
        p = self._prog
        if p and cor == VERDE and not self.parar.is_set():
            p["feitos"] = p["total"]                       # terminou normalmente: 100%
        self.var_fase.set(texto.split(":")[0].upper())
        self.var_atual.set(texto)
        self._atualizar_kpis()
        self.title("ConfereSPED")

    def _alternar_avancado(self):
        # Com o Avançado aberto, o cartão de detalhes do ReceitanetBX sai (o resumo
        # continua no topo) para tudo caber na tela
        if self.frm_avancado.winfo_ismapped():
            self.frm_avancado.pack_forget()
            self.btn_avancado.config(text="Mostrar ▾")
            self._cartao_rfb.pack(fill="x", pady=(12, 0))
        else:
            self.frm_avancado.pack(fill="x", pady=(6, 0))
            self.btn_avancado.config(text="Ocultar ▴")
            self._cartao_rfb.pack_forget()

    def _datas_padrao(self):
        """{chave: (início, fim)} padrão para o ano e a data de referência da tela."""
        try:
            ano = int(self.var_ano.get())
            hoje = datetime.strptime(self.var_hoje.get().strip(), "%d/%m/%Y").date()
        except ValueError:
            return None
        return {c["chave"]: config.datas_padrao(c, ano, hoje) for c in config.CONSULTAS}

    def _atualizar_datas(self, *_):
        """Mantém as datas no padrão se o usuário não as mudou (ex.: trocou o ano)."""
        novos = self._datas_padrao()
        if novos is None:
            return
        for chave, (v_ini, v_fim) in self.vars_datas.items():
            antigos = self._datas_mostradas.get(chave, ("", ""))
            for var, antigo, novo in ((v_ini, antigos[0], novos[chave][0]), (v_fim, antigos[1], novos[chave][1])):
                if var.get().strip() in ("", antigo):
                    var.set(novo)
        self._datas_mostradas = novos

    def _restaurar_padroes(self):
        self.var_ano.set(str(date.today().year))
        self.var_cert.set("")
        self.var_escritorio.set("Seu Escritório Contábil")
        self.var_dia.set("25")
        self.var_dia_contrib.set("10")
        self.var_pausa.set("0.8")
        self._datas_mostradas = {}
        for v_ini, v_fim in self.vars_datas.values():
            v_ini.set("")
            v_fim.set("")
        self._atualizar_datas()
        self._salvar_config()

    def _ler_avancado(self):
        """Valores do Avançado validados (levanta ValueError com a mensagem)."""
        ano = int(self.var_ano.get())
        if not 2000 <= ano <= 2100:
            raise ValueError("ano conferido inválido")
        dia, dia_contrib = int(self.var_dia.get()), int(self.var_dia_contrib.get())
        if not 1 <= dia <= 28:
            raise ValueError("o dia do prazo EFD ICMS/IPI deve estar entre 1 e 28")
        if not 1 <= dia_contrib <= 20:
            raise ValueError("o dia útil do prazo Contribuições deve estar entre 1 e 20")
        pausa = float(self.var_pausa.get().replace(",", "."))
        if not 0.2 <= pausa <= 5:
            raise ValueError("a pausa entre ações deve estar entre 0,2 e 5 segundos")
        padrao = self._datas_padrao() or {}
        datas, alteradas = {}, {}
        for c in config.CONSULTAS:
            v_ini, v_fim = self.vars_datas[c["chave"]]
            ini = datetime.strptime(v_ini.get().strip(), "%d/%m/%Y").date()
            fim = datetime.strptime(v_fim.get().strip(), "%d/%m/%Y").date()
            if ini > fim:
                raise ValueError(f"{c['rotulo']}: a data inicial é depois da final")
            datas[c["chave"]] = (ini, fim)
            # Grava só o que difere do padrão: o resto continua acompanhando o ano/data
            p_ini, p_fim = padrao.get(c["chave"], ("", ""))
            alteradas[c["chave"]] = [v_ini.get().strip() if v_ini.get().strip() != p_ini else "",
                                     v_fim.get().strip() if v_fim.get().strip() != p_fim else ""]
        return dict(ano=ano, dia=dia, dia_contrib=dia_contrib, pausa=pausa, datas=datas, alteradas=alteradas,
                    cert=self.var_cert.get().strip(),
                    escritorio=self.var_escritorio.get().strip() or "Seu Escritório Contábil")

    def _salvar_config(self, v=None):
        """Aplica e grava o Avançado. Sem `v`, lê da tela e ignora valores inválidos."""
        if v is None:
            try:
                v = self._ler_avancado()
            except ValueError:
                return
        config.ANO = v["ano"]
        for c in config.CONSULTAS:
            ini, fim = v["datas"][c["chave"]]
            c["data_inicio"], c["data_fim"] = ini.strftime("%d/%m/%Y"), fim.strftime("%d/%m/%Y")
        # Ano igual ao atual não é gravado: assim ele vira sozinho no ano seguinte
        escolhido = 0 if v["ano"] == date.today().year else v["ano"]
        if v["escritorio"] != config.NOME_ESCRITORIO:
            config.NOME_ESCRITORIO = v["escritorio"]
            self._desenhar_cabecalho()
        config.salvar(ANO_ESCOLHIDO=escolhido, NOME_ESCRITORIO=v["escritorio"], CERTIFICADO_CONTEM=v["cert"], PAUSA=v["pausa"],
                      EFD_ICMS_IPI_DIA_VENCIMENTO=v["dia"], EFD_CONTRIB_DIA_UTIL=v["dia_contrib"],
                      DATAS_PESQUISA=v["alteradas"])

    def _vigiar_status(self):
        """Atualiza a situação do ReceitanetBX a cada 3 s (ele pode ser fechado a qualquer hora)."""
        self._atualizar_status()
        self.after(3000, self._vigiar_status)

    def _atualizar_status(self):
        try:
            import lancador
            pasta = lancador.pasta_receitanet()
            jar, _ = lancador.jar_e_classe(pasta)
            jre = lancador.pasta_jre()
            situacao = lancador.situacao()
            pilula = {"robo": ("ReceitanetBX conectado", VERDE),
                      "normal": ("Feche o ReceitanetBX normal", AMARELO),
                      None: ("ReceitanetBX fechado", SUB)}[situacao]
            estado = {"robo": "aberto pelo robô", "normal": "ABERTO PELO ATALHO NORMAL (feche antes de iniciar)",
                      None: "fechado (o robô abre sozinho)"}[situacao]
            self.lbl_rfb.config(text=f"Situação: {estado}\nInstalação: {pasta}\n{jar}\nJava do robô: {jre}",
                                fg=SUB)
        except Exception as e:
            pilula = ("ReceitanetBX não encontrado", VERMELHO)
            self.lbl_rfb.config(text=f"Problema: {e}", fg="#FF8A8A")
        if pilula != getattr(self, "var_pilula", None):
            self.var_pilula = pilula
            self._desenhar_cabecalho()

    # ------------------------------------------------------------------ log
    def _drenar_log(self):
        try:
            while True:
                nivel, msg = self.fila.get_nowait()
                hora, _, texto = msg.partition("  ")
                if nivel >= logging.ERROR:
                    tag = "erro"
                elif nivel >= logging.WARNING:
                    tag = "aviso"
                elif self._RX_CLIENTE.search(texto):
                    tag = "cliente"
                elif "Irregular (" in texto:
                    tag = "irr"
                elif ": Regular (" in texto or "concluída" in texto or "verificações OK" in texto:
                    tag = "ok"
                else:
                    tag = "info"
                self.txt.config(state="normal")
                self.txt.insert("end", hora + "  ", "hora")
                self.txt.insert("end", texto + "\n", tag)
                self.txt.see("end")
                self.txt.config(state="disabled")
                self.var_rodape.set(texto[:150])
                self._ler_progresso(texto)
        except queue.Empty:
            pass
        self.after(200, self._drenar_log)

    # ------------------------------------------------------------------ ações
    def _contar_clientes(self, *_):
        """Mostra quantos clientes da planilha podem ser consultados e o intervalo escolhido."""
        arq = self.var_planilha.get().strip()
        if not os.path.isfile(arq):
            self._total = None
            self.var_contagem.set("Escolha a planilha para ver quantos clientes podem ser consultados.")
            return
        if getattr(self, "_contado", None) != (arq, os.path.getmtime(arq)):
            try:
                from planilha import ler_clientes
                clientes, ignorados = ler_clientes(arq)
            except BaseException as e:          # ler_clientes usa SystemExit para coluna ausente
                self._total, self._contado = None, None
                self.var_contagem.set(f"Não consegui ler a planilha: {e}")
                return
            self._total, self._ignorados = len(clientes), len(ignorados)
            self._contado = (arq, os.path.getmtime(arq))
        texto = (f"{self._total} cliente(s) podem ser consultados ("
                 f"{' / '.join(sorted(r.title() for r in config.REGIMES_CONSULTADOS))}, ativos)")
        if self._ignorados:
            texto += f"; {self._ignorados} ignorado(s)"
        try:
            de, ate = self._numero(self.var_de), self._numero(self.var_ate)
        except ValueError:
            texto += ".\nIntervalo inválido: use só números."
        else:
            try:
                de, ate = robo.intervalo(self._total, de, ate)
                if (de, ate) != (1, self._total):
                    texto += f".\nNesta execução: do cliente {de} ao {ate} ({ate - de + 1} clientes)."
            except ValueError as e:
                texto += f".\nIntervalo inválido: {e}."
        self.var_contagem.set(texto)

    @staticmethod
    def _numero(var):
        txt = var.get().strip()
        return int(txt) if txt else None

    def _escolher(self):
        arq = filedialog.askopenfilename(title="Planilha de clientes",
                                         filetypes=[("Excel", "*.xlsx"), ("Todos", "*.*")])
        if arq:
            self.var_planilha.set(arq)

    def _abrir_pasta(self):
        os.makedirs(config.PASTA_RELATORIOS, exist_ok=True)
        os.startfile(config.PASTA_RELATORIOS)

    def _parametros(self, exige_planilha=True):
        try:
            hoje = datetime.strptime(self.var_hoje.get().strip(), "%d/%m/%Y").date()
            de, ate = self._numero(self.var_de), self._numero(self.var_ate)
            avancado = self._ler_avancado()
        except ValueError as e:
            messagebox.showerror("Parâmetros", f"Confira os parâmetros: {e}")
            return None
        planilha = self.var_planilha.get().strip()
        if exige_planilha and not os.path.isfile(planilha):
            messagebox.showerror("Planilha", "Escolha a planilha de clientes.")
            return None
        if exige_planilha:
            self._contar_clientes()
            if not self._total:
                messagebox.showerror("Planilha", self.var_contagem.get() if self._total is None
                                     else "Nenhum cliente da planilha pode ser consultado.")
                return None
            try:
                robo.intervalo(self._total, de, ate)
            except ValueError as e:
                messagebox.showerror("Intervalo de clientes", f"Confira o intervalo: {e}")
                return None
        self._salvar_config(avancado)
        return planilha, hoje, de, ate

    def _simulacao(self):
        """Roda todos os casos contra um ReceitanetBX falso, num processo separado."""
        import subprocess
        import sys
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--simulacao"]
        else:
            cmd = [sys.executable, os.path.join(config.BASE_DIR, "gui.py"), "--simulacao"]
        resumo_arq = os.path.join(config.PASTA_SAIDA, "simulacao_ultima.txt")

        def tarefa():
            logging.info("Simulação de casos iniciada (não abre o ReceitanetBX; leva alguns segundos)...")
            if os.path.exists(resumo_arq):
                os.remove(resumo_arq)
            subprocess.run(cmd, cwd=config.BASE_DIR, timeout=600,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not os.path.exists(resumo_arq):
                raise RuntimeError("A simulação não terminou; veja o log mais recente na pasta saida.")
            with open(resumo_arq, encoding="utf-8") as f:
                relatorio, resumo = (f.read().splitlines() + ["", ""])[:2]
            logging.info(resumo)
            return relatorio

        def fim(relatorio, erro):
            if erro:
                messagebox.showerror("Simulação de casos", str(erro))
            elif relatorio and messagebox.askyesno(
                    "Simulação de casos", "Simulação concluída. Abrir o relatório (aba Gabarito)?"):
                os.startfile(relatorio)

        self._em_segundo_plano(tarefa, "Simulação de casos", ao_fim=fim)

    def _simular(self):
        p = self._parametros()
        if p:
            try:
                robo.resumo_planejado(*p)
            except BaseException as e:      # ler_clientes usa SystemExit para coluna ausente
                logging.error("Erro ao ler a planilha: %s", e)

    def _abrir_rfb(self):
        import lancador
        self._em_segundo_plano(lancador.abrir, "Abrir ReceitanetBX")

    def _testar(self):
        if self._parametros(exige_planilha=False) is None:
            return
        self._em_segundo_plano(robo.testar_conexao, "Teste de conexão")

    def _iniciar(self, desconectar_rdp=False):
        p = self._parametros()
        if not p:
            return
        aviso = ("O robô abre o ReceitanetBX sozinho (o aberto pelo atalho normal precisa estar fechado).\n\n"
                 "Durante a conferência, não use o mouse nem o teclado.\n"
                 "F12: parar guardando o que já foi conferido.\n"
                 "Ctrl+Shift+F12 duas vezes (em até 5 s): parar SEM salvar (descarta o relatório).")
        if desconectar_rdp:
            import telas
            if not telas.em_rdp():
                messagebox.showinfo("Desconectar RDP", "Este programa não está numa Área de Trabalho Remota: "
                                                       "a conferência vai iniciar normalmente.")
                desconectar_rdp = False
            else:
                aviso = ("A janela da Área de Trabalho Remota vai FECHAR e o robô continua trabalhando na VM.\n"
                         "O Windows vai pedir confirmação de administrador.\n\n"
                         "Para acompanhar depois, conecte pelo RDP de novo (a sessão estará como deixou)\n"
                         "e, para sair, aperte Ctrl+Shift+F11 em vez de fechar no X.\n"
                         "O resultado chega no WhatsApp, se estiver ligado.\n\n" + aviso)
        if not messagebox.askokcancel("Iniciar", aviso):
            return
        if desconectar_rdp:
            import telas
            ok, msg = telas.desconectar_rdp_sem_bloquear()
            if not ok:
                if not messagebox.askyesno("Desconectar RDP", f"Não consegui desconectar: {msg}.\n\n"
                                                              "Iniciar a conferência mesmo assim (com o RDP aberto)?"):
                    return
            else:
                logging.info("RDP desconectado sem bloquear a tela (%s). A conferência começa em instantes.", msg)
                # espera a sessão ir para o console (a resolução da tela pode mudar) antes de começar
                for b in (self.btn_iniciar, self.btn_rdp):
                    b.ativar(False)
                self.after(5000, lambda: self._comecar(p))
                return
        self._comecar(p)

    def _comecar(self, p):
        self.parar.clear()
        self.cancelar.clear()
        de, ate = robo.intervalo(self._total, p[2], p[3])
        self._progresso_inicio(ate - de + 1)
        self._ligar_f12()
        self._acompanhar()
        self.pedido_rdp.clear()
        self._em_segundo_plano(lambda: robo.executar(*p, parar=self.parar, cancelar=self.cancelar,
                                                     entre_clientes=self._entre_clientes),
                               "Conferência",
                               ao_fim=self._fim_conferencia)

    def _fim_conferencia(self, resultado, erro):
        self._desligar_f12()
        self._fechar_hud()
        self._modo_visao = None
        self._trazer_para_frente()
        # Sem janelas de pergunta no fim: tudo automático, só registra no console/log
        if self.cancelar.is_set():
            logging.warning("Conferência interrompida. Nenhum relatório foi salvo.")
            self._progresso_fim("Interrompida sem salvar", VERMELHO)
        elif erro:
            logging.error("A conferência parou com erro: %s", erro)
            self._progresso_fim("Parou com erro (veja o console)", VERMELHO)
        elif resultado:
            logging.info("Conferência concluída. Planilha e PDF em: %s", os.path.dirname(os.path.abspath(resultado)))
            self._progresso_fim("Parada a pedido: relatório parcial salvo" if self.parar.is_set()
                                else "Conferência concluída: planilha e PDF salvos", VERDE)

    def _trazer_para_frente(self):
        """Mostra o painel grande na frente de tudo (o Windows às vezes só pisca na barra de tarefas)."""
        self.deiconify()
        self.state("normal")
        self.lift()
        self.attributes("-topmost", True)          # passa por cima do ReceitanetBX...
        self.after(1500, lambda: self.attributes("-topmost", False))   # ...e depois volta ao normal
        try:
            self.focus_force()
            if os.name == "nt":
                import ponte
                ponte.para_frente(int(self.wm_frame(), 16))
        except Exception:
            pass

    # ------------------------------------------------------------------ WhatsApp
    def _rotulo_whats(self):
        ligado = config.WHATSAPP_ATIVO and config.WHATSAPP_TOKEN and (
            config.WHATSAPP_GRUPO or getattr(config, "WHATSAPP_NUMERO", ""))
        self.btn_whats.config(text="WhatsApp: ligado ●" if ligado else "WhatsApp: desligado",
                              fg="#7CF0A8" if ligado else TEXTO)
        self.btn_whats.cor_texto = "#7CF0A8" if ligado else TEXTO

    def _janela_whatsapp(self):
        """Configuração do envio do PDF pelo WhatsApp (a API é definida em whatsapp_api.py)."""
        if getattr(self, "_jan_whats", None) is not None and self._jan_whats.winfo_exists():
            self._jan_whats.lift()
            return
        import whatsapp
        z = self.z
        j = self._jan_whats = tk.Toplevel(self, bg=PAINEL)
        j.title("WhatsApp · envio do PDF")
        j.geometry(f"{int(580 * z)}x{int(620 * z)}")
        j.transient(self)
        v_ativo = tk.BooleanVar(value=config.WHATSAPP_ATIVO)
        v_token = tk.StringVar(value=config.WHATSAPP_TOKEN)
        v_grupo = tk.StringVar(value=config.WHATSAPP_GRUPO)
        v_nome = tk.StringVar(value=config.WHATSAPP_GRUPO_NOME)
        v_msg = tk.StringVar(value="")
        v_numero = tk.StringVar(value=getattr(config, "WHATSAPP_NUMERO", ""))
        try:
            com_lista = whatsapp.lista_grupos_disponivel()
        except Exception:
            com_lista = False

        cab = tk.Frame(j, bg=PAINEL)
        cab.pack(fill="x", padx=22, pady=(18, 4))
        tk.Label(cab, text="Envio automático pelo WhatsApp", bg=PAINEL, fg=TEXTO, font=self.F["grande"]).pack(anchor="w")
        tk.Label(cab, text="Ao terminar a conferência, o PDF de pendências é enviado ao grupo escolhido. Funciona com "
                 "qualquer API de WhatsApp: a chamada da API fica no arquivo whatsapp_api.py (veja o README).",
                 bg=PAINEL, fg=SUB, font=self.F["sub"], wraplength=int(510 * z), justify="left").pack(anchor="w")

        corpo = tk.Frame(j, bg=PAINEL)
        corpo.pack(fill="both", expand=True, padx=22, pady=8)
        tk.Checkbutton(corpo, text="  Enviar o PDF ao terminar cada conferência", variable=v_ativo,
                       bg=PAINEL, fg=TEXTO, selectcolor=PAINEL2, activebackground=PAINEL, activeforeground=TEXTO,
                       font=self.F["botao"], anchor="w", highlightthickness=0).pack(fill="x", pady=(4, 12))

        tk.Label(corpo, text="Chave / token da sua API de WhatsApp", bg=PAINEL, fg=SUB,
                 font=self.F["sub"]).pack(anchor="w")
        lt = tk.Frame(corpo, bg=PAINEL)
        lt.pack(fill="x", pady=(2, 12))
        campo_token = self._campo(lt, v_token, 40)
        campo_token.config(show="•")
        campo_token.pack(side="left", fill="x", expand=True, ipady=5)

        def mostrar():
            campo_token.config(show="" if campo_token.cget("show") else "•")
        Botao(lt, "mostrar", mostrar, fonte=self.F["mini"], padx=8, pady=5).pack(side="left", padx=(8, 0))

        tk.Label(corpo, text="Grupo que recebe o PDF", bg=PAINEL, fg=SUB, font=self.F["sub"]).pack(anchor="w")
        lg = tk.Frame(corpo, bg=PAINEL2)
        lg.pack(fill="x", pady=(2, 4))
        rotulo_grupo = tk.Label(lg, bg=PAINEL2, fg=TEXTO, font=self.F["campo"], anchor="w", padx=8, pady=6)
        rotulo_grupo.pack(side="left", fill="x", expand=True)

        def mostrar_grupo(*_):
            rotulo_grupo.config(text=(f"{v_nome.get()}  ({v_grupo.get()})" if v_grupo.get()
                                      else "nenhum grupo escolhido"))
        mostrar_grupo()
        tk.Label(corpo, text="Número reserva (com DDD) — recebe o PDF se o grupo falhar ou não estiver escolhido",
                 bg=PAINEL, fg=SUB, font=self.F["sub"], wraplength=int(530 * z), justify="left").pack(
            anchor="w", pady=(8, 0))
        self._campo(corpo, v_numero, 22).pack(anchor="w", pady=(2, 0), ipady=4)

        # Busca + lista (aparecem depois de "Escolher grupo…")
        area = tk.Frame(corpo, bg=PAINEL)
        v_busca = tk.StringVar()
        lb = tk.Frame(area, bg=PAINEL)
        lb.pack(fill="x", pady=(6, 4))
        tk.Label(lb, text="Buscar:", bg=PAINEL, fg=SUB, font=self.F["sub"]).pack(side="left")
        campo_busca = self._campo(lb, v_busca, 20)
        campo_busca.pack(side="left", fill="x", expand=True, padx=(6, 6), ipady=4)
        lista = tk.Listbox(area, bg=CONSOLE, fg=TEXTO, selectbackground=AZUL, relief="flat", height=7,
                           font=self.F["campo"], highlightthickness=1, highlightbackground=BORDA)
        lista.pack(fill="x")
        grupos, visiveis = [], []

        def filtrar(*_):
            termo = v_busca.get().strip().lower()
            visiveis[:] = [g for g in grupos if termo in g[0].lower()]
            lista.delete(0, "end")
            for nome, _jid in visiveis:
                lista.insert("end", f"  {nome}")
        v_busca.trace_add("write", filtrar)

        def em_fundo(tarefa, depois):
            def corpo_():
                try:
                    r, e = tarefa(), None
                except Exception as ex:
                    r, e = None, ex
                self.after(0, lambda: depois(r, e))
            threading.Thread(target=corpo_, daemon=True).start()

        def buscar():
            if not com_lista:                                   # API sem lista de grupos: digita o ID
                from tkinter import simpledialog
                gid = simpledialog.askstring("ID do grupo", "O whatsapp_api.py não lista os grupos.\n"
                                             "Cole o ID do grupo no formato da sua API\n"
                                             "(deixe vazio para não usar grupo):",
                                             initialvalue=v_grupo.get(), parent=j)
                if gid is not None:
                    v_grupo.set(gid.strip())
                    v_nome.set("grupo" if gid.strip() else "")
                    mostrar_grupo()
                return
            if not v_token.get().strip():
                v_msg.set("Cole a chave da API primeiro.")
                return
            v_msg.set("Buscando os grupos do número conectado…")

            def pronto(r, e):
                if e:
                    v_msg.set(f"Não consegui buscar os grupos: {e}")
                    return
                grupos[:] = sorted(r, key=lambda g: g[0].lower())
                filtrar()
                area.pack(fill="x", before=rodape)
                campo_busca.focus_set()
                v_msg.set(f"{len(grupos)} grupo(s). Digite parte do nome para filtrar e clique no grupo. "
                          "Criou agora? Espere 1 ou 2 minutos e clique em Atualizar lista."
                          if grupos else "Nenhum grupo encontrado. Confira se o número conectado participa do "
                          "grupo.")
            em_fundo(lambda: whatsapp.listar_grupos(v_token.get().strip()), pronto)

        def escolher(_e=None):
            if lista.curselection():
                nome, jid = visiveis[lista.curselection()[0]]
                v_nome.set(nome)
                v_grupo.set(jid)
                mostrar_grupo()
                v_msg.set(f"Grupo escolhido: {nome}")
        lista.bind("<<ListboxSelect>>", escolher)
        Botao(lb, "↻ Atualizar lista", lambda: buscar(), fonte=self.F["mini"], padx=8, pady=4).pack(side="left")
        Botao(lg, "Escolher grupo…" if com_lista else "Digitar ID do grupo…", buscar,
              fonte=self.F["mini"], padx=10, pady=5).pack(side="right", padx=4)

        def salvar(fechar=True):
            if v_numero.get().strip() and not whatsapp.numero_e164(v_numero.get()):
                v_msg.set("Número reserva inválido: use DDD + número, ex.: 79 99999-0000.")
                return
            config.salvar(WHATSAPP_ATIVO=bool(v_ativo.get()), WHATSAPP_TOKEN=v_token.get().strip(),
                          WHATSAPP_GRUPO=v_grupo.get().strip(), WHATSAPP_GRUPO_NOME=v_nome.get().strip(),
                          WHATSAPP_NUMERO=v_numero.get().strip())
            self._rotulo_whats()
            if v_ativo.get() and not (v_token.get().strip() and (v_grupo.get().strip() or v_numero.get().strip())):
                v_msg.set("Salvo, mas o envio só funciona com a chave e um grupo ou número.")
            elif fechar:
                j.destroy()

        def testar():
            token = v_token.get().strip()
            alvos = ([("grupo", v_grupo.get().strip())] if v_grupo.get().strip() else []) + \
                    ([("número reserva", whatsapp.numero_e164(v_numero.get()))]
                     if whatsapp.numero_e164(v_numero.get()) else [])
            if not (token and alvos):
                v_msg.set("Preencha a chave e escolha um grupo ou digite um número para testar.")
                return
            v_msg.set("Enviando mensagem de teste…")
            texto = (f"✅ Teste do ConfereSPED ({config.NOME_ESCRITORIO}): "
                     "o envio por aqui está funcionando.")

            def tarefa():
                res = []
                for nome, para in alvos:
                    try:
                        whatsapp.enviar_texto(token, para, texto)
                        res.append(f"{nome}: OK")
                    except Exception as e:
                        res.append(f"{nome}: falhou ({e})")
                return res
            em_fundo(tarefa, lambda r, e: v_msg.set(f"Falhou: {e}" if e else "Teste → " + "  |  ".join(r)))

        rodape = tk.Frame(corpo, bg=PAINEL)
        rodape.pack(fill="x", side="bottom")
        tk.Label(rodape, textvariable=v_msg, bg=PAINEL, fg=CIANO, font=self.F["sub"], anchor="w",
                 wraplength=int(510 * z), justify="left").pack(fill="x", pady=(8, 8))
        bts = tk.Frame(rodape, bg=PAINEL)
        bts.pack(fill="x")
        Botao(bts, "Salvar", salvar, "primario", self.F["botao"], padx=22, pady=8).pack(side="right")
        Botao(bts, "Enviar teste", testar, "sucesso", self.F["botao"], pady=8).pack(side="right", padx=8)
        Botao(bts, "Cancelar", j.destroy, fonte=self.F["botao"], pady=8).pack(side="left")
        tk.Label(corpo, text="A chave fica salva só neste computador (configuracoes.json).", bg=PAINEL,
                 fg=APAGADO, font=self.F["sub"]).pack(anchor="w", pady=(6, 0))

    def _cancelar(self):
        if not self.trabalhando or self.cancelar.is_set():
            return
        if messagebox.askyesno("Interromper sem salvar",
                               "Parar agora e DESCARTAR o relatório desta conferência?\n\n"
                               "(Para parar guardando o que já foi conferido, use \"Parar (F12)\".)"):
            self.cancelar.set()
            self.parar.set()
            logging.warning("Interrupção pedida: parando sem salvar...")

    def _limpar_console(self):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.configure(state="disabled")

    def _pedir_parada(self):
        if self.trabalhando:
            self.parar.set()
            logging.warning("Parada pedida: termina a consulta atual e para.")

    def _ligar_f12(self):
        try:
            from pynput import keyboard

            def tecla(k):
                if k == keyboard.Key.f11 and self._ctrl_shift_apertados():
                    self.after(0, self._pedir_fechar_rdp)
                elif k == keyboard.Key.f12:
                    # Ctrl+Shift+F12: para SEM salvar. F12 sozinho: para guardando o que já foi feito.
                    # (Lê o estado real das teclas no Windows; o robô nunca segura Ctrl+Shift.)
                    if self._ctrl_shift_apertados():
                        self.after(0, self._cancelar_pelo_atalho)
                    else:
                        self.after(0, self._pedir_parada)
            self.ouvinte_f12 = keyboard.Listener(on_press=tecla)
            self.ouvinte_f12.start()
        except Exception as e:
            logging.warning("Atalho F12 indisponível (%s); use o botão Parar.", e)

    @staticmethod
    def _ctrl_shift_apertados():
        try:
            import ctypes
            estado = ctypes.windll.user32.GetAsyncKeyState
            return bool(estado(0x11) & 0x8000) and bool(estado(0x10) & 0x8000)   # VK_CONTROL, VK_SHIFT
        except Exception:
            return False

    def _pedir_fechar_rdp(self):
        """Ctrl+Shift+F11: fecha o RDP sem bloquear a VM, entre um cliente e outro."""
        if not self.trabalhando or self.pedido_rdp.is_set():
            return
        self.pedido_rdp.set()
        logging.warning("Ctrl+Shift+F11: o RDP será fechado sem bloquear a VM ao terminar o cliente atual "
                        "(confirme o pedido de administrador do Windows).")

    def _entre_clientes(self):
        """Chamado pelo robô antes de cada cliente (fora de qualquer clique ou leitura de tela)."""
        if not self.pedido_rdp.is_set():
            return
        self.pedido_rdp.clear()
        import telas
        if not telas.em_rdp():
            logging.info("Ctrl+Shift+F11: o programa não está numa Área de Trabalho Remota; nada a fechar.")
            return
        ok, msg = telas.desconectar_rdp_sem_bloquear()
        if not ok:
            logging.warning("Não consegui fechar o RDP sem bloquear: %s. A conferência continua.", msg)
            return
        fim = time.time() + 30
        while telas.em_rdp() and time.time() < fim:        # espera a sessão ir para o console
            time.sleep(1)
        time.sleep(5)                                       # a resolução da tela pode mudar
        logging.info("RDP fechado sem bloquear a tela (%s). A conferência continua.", msg)

    JANELA_CONFIRMAR = 5          # segundos para apertar Ctrl+Shift+F12 de novo

    def _cancelar_pelo_atalho(self):
        """Ctrl+Shift+F12 durante a conferência. Confirmação = apertar DE NOVO em até 5 s
        (uma janela de "tem certeza?" roubaria o teclado do robô no meio de um cliente)."""
        if not self.trabalhando or self.cancelar.is_set():
            return
        armado = getattr(self, "_cancelar_armado_em", 0)
        if time.time() - armado > self.JANELA_CONFIRMAR:
            self._cancelar_armado_em = time.time()
            logging.warning("Ctrl+Shift+F12: para DESCARTAR esta conferência, aperte Ctrl+Shift+F12 de novo "
                            "em até %d s. (Para fechar o RDP o atalho é Ctrl+Shift+F11.)", self.JANELA_CONFIRMAR)
            for s in range(self.JANELA_CONFIRMAR + 1):          # contagem no mini-painel
                self.after(s * 1000, self._desenhar_hud)
            return
        self._cancelar_armado_em = 0
        self.cancelar.set()
        self.parar.set()
        logging.warning("Ctrl+Shift+F12: parando SEM salvar (o relatório desta conferência será descartado)...")

    def _desligar_f12(self):
        if self.ouvinte_f12:
            self.ouvinte_f12.stop()
            self.ouvinte_f12 = None

    def _em_segundo_plano(self, tarefa, nome, ao_fim=None):
        if self.trabalhando:
            return
        self.trabalhando = True
        self._botoes(False)

        def corpo():
            resultado, erro = None, None
            try:
                resultado = tarefa()
            except BaseException as e:
                erro = e
                logging.exception("%s falhou", nome)
            self.after(0, lambda: self._terminou(resultado, erro, ao_fim))

        threading.Thread(target=corpo, daemon=True).start()

    def _terminou(self, resultado, erro, ao_fim):
        self.trabalhando = False
        self._botoes(True)
        self._atualizar_status()
        if ao_fim:
            ao_fim(resultado, erro)
        elif erro:
            messagebox.showerror("Erro", str(erro))

    def _botoes(self, livre):
        estado = "!disabled" if livre else "disabled"
        for w in (self.btn_simular, self.btn_casos, self.btn_iniciar, self.btn_rdp, *self.btns_rfb):
            w.state([estado])
        self.btn_parar.state(["disabled" if livre else "!disabled"])
        self.btn_cancelar.state(["disabled" if livre else "!disabled"])

    def _fechar(self):
        if self.trabalhando and not messagebox.askyesno("Sair", "A conferência está rodando. Sair mesmo assim?"):
            return
        self.parar.set()
        self._desligar_f12()
        self._fechar_hud()
        self._salvar_config()                     # guarda o Avançado mesmo sem ter conferido
        self.destroy()


def autoteste():
    """Usado pelo build.py: confere se o .exe tem tudo o que precisa."""
    import sys
    import traceback
    linhas, ok = [], True
    for nome in ("receitanet", "jab", "lancador", "ponte", "analise", "simulacao.casos",
                 "pdf_irregulares", "whatsapp", "telas",
                 "JABWrapper.context_tree", "pynput.keyboard", "pynput.mouse", "win32gui",
                 "win32clipboard", "openpyxl"):
        try:
            __import__(nome)
            linhas.append(f"OK   import {nome}")
        except BaseException:
            ok = False
            linhas.append(f"FALHA import {nome}\n{traceback.format_exc()}")
    try:
        import ctypes
        import jab
        dll = jab.localizar_dll()
        os.add_dll_directory(os.path.dirname(dll))
        ctypes.WinDLL(dll)
        linhas.append(f"OK   Java do robô e DLL do Access Bridge: {dll}")
    except BaseException as e:
        ok = False
        linhas.append(f"FALHA Java/DLL do Access Bridge: {e}")
    with open(os.path.join(config.BASE_DIR, "autoteste.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    import sys
    if "--simulacao" in sys.argv:
        from simulacao.casos import main as simular_casos
        simular_casos()
    if "--autoteste" in sys.argv:
        autoteste()
    if os.name == "nt":
        import ponte
        ponte.ligar_dpi()     # antes de criar janelas, para prints e cliques em pixels reais
    App().mainloop()
