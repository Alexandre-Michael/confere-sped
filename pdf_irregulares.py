"""Relatório em PDF das pendências da conferência de SPED.

Desenhado "na mão" (sem biblioteca externa, para não pesar o pacote): faixa de
título, cartões de resumo, tabela com status coloridos e rodapé em todas as
páginas. Fontes padrão do PDF (Helvetica), com acentos (WinAnsi).
"""
from datetime import datetime

# Larguras (1/1000 em) dos caracteres 32..255 (cp1252) das fontes padrão do PDF
_LARGURAS = {
  "F1": [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556,
    556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778,
    722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278,
    278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 761, 556, 556, 222, 556,
    333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 556, 611, 556, 556, 222, 222, 333, 333, 350, 556, 1000,
    333, 1000, 500, 333, 944, 556, 500, 667, 278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556,
    584, 333, 737, 333, 400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611,
    667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778,
    778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 500,
    556, 556, 556, 556, 278, 278, 278, 278, 556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556,
    556, 500, 556, 500,
  ],
  "F2": [
    278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556,
    556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778,
    722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333,
    278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
    611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584, 761, 556, 611, 278, 556,
    500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 611, 611, 611, 611, 278, 278, 500, 500, 350, 556, 1000,
    333, 1000, 556, 333, 944, 611, 500, 667, 278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556,
    584, 333, 737, 333, 400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611,
    722, 722, 722, 722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778,
    778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 556,
    556, 556, 556, 556, 278, 278, 278, 278, 611, 611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611,
    611, 556, 611, 556,
  ],
}

LARG, ALT = 595.0, 842.0                   # A4 em pontos
MARGEM = 40.0

# Cores (RGB 0-1)
AZUL = (0.106, 0.231, 0.384)               # faixa / títulos
AZUL_CLARO = (0.918, 0.945, 0.976)
CINZA_TEXTO = (0.35, 0.38, 0.42)
CINZA_LINHA = (0.85, 0.87, 0.90)
LISTRA = (0.972, 0.976, 0.984)
BRANCO, PRETO = (1, 1, 1), (0.12, 0.13, 0.15)

# Níveis de status: (ordem, cor forte, cor de fundo, rótulo do cartão)
NIVEIS = {
    "irregular": (0, (0.753, 0.173, 0.173), (0.992, 0.906, 0.906), "Irregulares"),
    "sem_acesso": (1, (0.851, 0.420, 0.039), (0.996, 0.937, 0.871), "Sem acesso"),
    "erro": (2, (0.494, 0.204, 0.616), (0.953, 0.918, 0.973), "Erros"),
    "verificar": (3, (0.600, 0.431, 0.000), (0.996, 0.969, 0.851), "Verificar"),
    "ignorado": (4, (0.45, 0.47, 0.50), (0.937, 0.941, 0.949), "Ignorados"),
}
VERDE = ((0.106, 0.541, 0.259), (0.898, 0.961, 0.914))


def largura(texto, tam, negrito=False):
    tab = _LARGURAS["F2" if negrito else "F1"]
    total = 0
    for b in str(texto).encode("cp1252", "replace"):
        total += tab[b - 32] if 32 <= b <= 255 else 500
    return total * tam / 1000.0


def cortar(texto, tam, maximo, negrito=False):
    """Corta com reticências para caber em `maximo` pontos."""
    texto = str(texto)
    if largura(texto, tam, negrito) <= maximo:
        return texto
    while texto and largura(texto + "…", tam, negrito) > maximo:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def quebrar(texto, tam, maximo, negrito=False):
    """Quebra em linhas que caibam em `maximo` pontos."""
    linhas, atual = [], ""
    for palavra in str(texto).split():
        teste = f"{atual} {palavra}".strip()
        if largura(teste, tam, negrito) <= maximo or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = palavra
    return linhas + ([atual] if atual else [])


def _esc(s):
    b = str(s).encode("cp1252", "replace")
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").decode("latin-1")


class _Pagina:
    def __init__(self):
        self.ops = []

    def cor(self, rgb, contorno=False):
        self.ops.append("%.3f %.3f %.3f %s" % (*rgb, "RG" if contorno else "rg"))

    def ret(self, x, y, w, h, preench, raio=0, contorno=None, espessura=0.8):
        """Retângulo (y = base, em coordenadas do PDF), opcionalmente arredondado."""
        self.cor(preench)
        if contorno:
            self.cor(contorno, True)
            self.ops.append(f"{espessura:.2f} w")
        if raio:
            k, r = 0.5523 * raio, raio
            self.ops.append(
                f"{x + r:.2f} {y:.2f} m {x + w - r:.2f} {y:.2f} l "
                f"{x + w - r + k:.2f} {y:.2f} {x + w:.2f} {y + r - k:.2f} {x + w:.2f} {y + r:.2f} c "
                f"{x + w:.2f} {y + h - r:.2f} l "
                f"{x + w:.2f} {y + h - r + k:.2f} {x + w - r + k:.2f} {y + h:.2f} {x + w - r:.2f} {y + h:.2f} c "
                f"{x + r:.2f} {y + h:.2f} l "
                f"{x + r - k:.2f} {y + h:.2f} {x:.2f} {y + h - r + k:.2f} {x:.2f} {y + h - r:.2f} c "
                f"{x:.2f} {y + r:.2f} l "
                f"{x:.2f} {y + r - k:.2f} {x + r - k:.2f} {y:.2f} {x + r:.2f} {y:.2f} c h")
        else:
            self.ops.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        self.ops.append("B" if contorno else "f")

    def linha(self, x1, y1, x2, y2, rgb=CINZA_LINHA, espessura=0.6):
        self.cor(rgb, True)
        self.ops.append(f"{espessura:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def texto(self, x, y, s, tam=10, rgb=PRETO, negrito=False, alinhar="esq"):
        if alinhar == "dir":
            x -= largura(s, tam, negrito)
        elif alinhar == "centro":
            x -= largura(s, tam, negrito) / 2
        self.cor(rgb)
        self.ops.append(f"BT /{'F2' if negrito else 'F1'} {tam:.2f} Tf {x:.2f} {y:.2f} Td ({_esc(s)}) Tj ET")

    def conteudo(self):
        return "\n".join(self.ops).encode("latin-1")


def _gravar(caminho, paginas):
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            5: ("<< /Title (%s) /Creator (Robo de conferencia SPED) >>"
                % "Conferencia de SPED - pendencias").encode()}
    kids = []
    for i, pg in enumerate(paginas):
        n_pag, n_cont = 6 + 2 * i, 7 + 2 * i
        c = pg.conteudo()
        objs[n_cont] = b"<< /Length %d >>\nstream\n" % len(c) + c + b"\nendstream"
        objs[n_pag] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {LARG:.0f} {ALT:.0f}] "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {n_cont} 0 R >>").encode()
        kids.append(f"{n_pag} 0 R")
    objs[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    saida, offs = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), {}
    for n in sorted(objs):
        offs[n] = len(saida)
        saida += b"%d 0 obj\n" % n + objs[n] + b"\nendobj\n"
    xref, total = len(saida), max(objs) + 1
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % total
    for n in range(1, total):
        saida += b"%010d 00000 n \n" % offs[n]
    saida += b"trailer\n<< /Size %d /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (total, xref)
    with open(caminho, "wb") as f:
        f.write(saida)


# Colunas da tabela
_COL_N, _COL_EMP, _COL_SIT = MARGEM, MARGEM + 26, MARGEM + 335
_FIM = LARG - MARGEM


def gerar(caminho, itens, info):
    """Grava o PDF.

    itens: [{"nome", "cnpj", "situacao" (texto), "nivel" (chave de NIVEIS)}], já ordenados.
    info:  {"empresa", "ano", "referencia", "intervalo", "alerta", "planilha",
            "regulares" (nº de clientes 100% regulares), "consultados" (nº de clientes)}
    """
    gerado = datetime.now().strftime("%d/%m/%Y às %H:%M")
    paginas = []

    def nova_pagina(primeira):
        pg = _Pagina()
        paginas.append(pg)
        if primeira:
            # Faixa de título
            pg.ret(0, ALT - 118, LARG, 118, AZUL)
            pg.ret(0, ALT - 122, LARG, 4, (0.851, 0.420, 0.039))           # filete laranja
            pg.texto(MARGEM, ALT - 40, info["empresa"].upper(), 9.5, (0.78, 0.84, 0.92), True)
            pg.texto(MARGEM, ALT - 70, "Conferência de SPED", 24, BRANCO, True)
            pg.texto(MARGEM, ALT - 92, "Relatório de pendências — EFD ICMS/IPI e EFD-Contribuições",
                     11, (0.86, 0.90, 0.95))
            pg.texto(_FIM, ALT - 40, f"Ano conferido: {info['ano']}", 10, BRANCO, True, "dir")
            pg.texto(_FIM, ALT - 56, f"Data de referência: {info['referencia']}", 9, (0.86, 0.90, 0.95),
                     alinhar="dir")
            pg.texto(_FIM, ALT - 70, f"Gerado em {gerado}", 9, (0.86, 0.90, 0.95), alinhar="dir")
            if info.get("intervalo"):
                pg.texto(_FIM, ALT - 84, info["intervalo"], 9, (1.0, 0.85, 0.65), True, "dir")
            y = ALT - 140
            if info.get("alerta"):                                          # ex.: conferência parcial
                laranja = NIVEIS["sem_acesso"]
                pg.ret(MARGEM, y - 26, _FIM - MARGEM, 26, laranja[2], raio=5)
                pg.ret(MARGEM, y - 26, 4, 26, laranja[1])
                pg.texto(MARGEM + 16, y - 17, info["alerta"], 9.5, laranja[1], True)
                y -= 38
            return y
        # Páginas seguintes: cabeçalho compacto
        pg.ret(0, ALT - 34, LARG, 34, AZUL)
        pg.texto(MARGEM, ALT - 22, f"{info['empresa']} · Conferência de SPED {info['ano']}", 9.5, BRANCO, True)
        pg.texto(_FIM, ALT - 22, f"Referência {info['referencia']}", 9, (0.86, 0.90, 0.95), alinhar="dir")
        return ALT - 56

    y = nova_pagina(True)

    # ---- Cartões de resumo
    cont = {k: 0 for k in NIVEIS}
    for it in itens:
        cont[it["nivel"]] += 1
    cartoes = [(VERDE[0], VERDE[1], info.get("regulares", 0), "Em dia")]
    cartoes += [(NIVEIS[k][1], NIVEIS[k][2], cont[k], NIVEIS[k][3])
                for k in sorted(NIVEIS, key=lambda k: NIVEIS[k][0]) if cont[k] or k in ("irregular",)]
    esp = 8.0
    w = (_FIM - MARGEM - esp * (len(cartoes) - 1)) / len(cartoes)
    for i, (forte, fundo, n, rotulo) in enumerate(cartoes):
        x = MARGEM + i * (w + esp)
        pg = paginas[-1]
        pg.ret(x, y - 58, w, 58, fundo, raio=6)
        pg.ret(x, y - 58, 4, 58, forte)
        pg.texto(x + 14, y - 30, str(n), 22, forte, True)
        pg.texto(x + 14, y - 47, rotulo, 9, CINZA_TEXTO, True)
    y -= 76
    pg.texto(MARGEM, y, f"{info.get('consultados', 0)} cliente(s) conferido(s) nesta execução. "
                        "Abaixo, só os que precisam de atenção (uma linha por empresa).", 9, CINZA_TEXTO)
    y -= 16

    # ---- Aviso da planilha
    aviso = ("Para os detalhes (meses faltantes, prazos, arquivos encontrados e mensagens da Receita), "
             f"consulte a planilha gerada junto com este PDF: {info['planilha']}")
    linhas_aviso = quebrar(aviso, 9, _FIM - MARGEM - 30)
    h = 14 + 12 * len(linhas_aviso)
    pg.ret(MARGEM, y - h, _FIM - MARGEM, h, AZUL_CLARO, raio=5)
    pg.ret(MARGEM, y - h, 4, h, AZUL)
    for j, l in enumerate(linhas_aviso):
        pg.texto(MARGEM + 16, y - 15 - 12 * j, l, 9, AZUL)
    y -= h + 20

    # ---- Tabela
    def cabecalho_tabela(pg, y):
        pg.ret(MARGEM, y - 20, _FIM - MARGEM, 20, AZUL)
        for x, t in ((_COL_N + 4, "Nº"), (_COL_EMP, "EMPRESA / CNPJ"), (_COL_SIT, "SITUAÇÃO")):
            pg.texto(x, y - 13.5, t, 8, BRANCO, True)
        return y - 20

    if not itens:
        pg.ret(MARGEM, y - 70, _FIM - MARGEM, 70, VERDE[1], raio=8)
        pg.ret(MARGEM, y - 70, 5, 70, VERDE[0])
        pg.texto(MARGEM + 22, y - 32, "Nenhuma pendência encontrada.", 16, VERDE[0], True)
        pg.texto(MARGEM + 22, y - 52, "Todos os clientes conferidos estão com os SPEDs em dia.", 10, CINZA_TEXTO)
    else:
        y = cabecalho_tabela(pg, y)
        larg_sit = _FIM - _COL_SIT - 16
        for i, it in enumerate(itens, 1):
            sit = quebrar(it["situacao"], 8.5, larg_sit, True)
            alt = max(30.0, 12 + 11 * len(sit))
            if y - alt < 60:                      # não cabe: nova página com o cabeçalho da tabela
                y = nova_pagina(False)
                pg = paginas[-1]
                y = cabecalho_tabela(pg, y)
            forte, fundo = NIVEIS[it["nivel"]][1], NIVEIS[it["nivel"]][2]
            if i % 2 == 0:
                pg.ret(MARGEM, y - alt, _FIM - MARGEM, alt, LISTRA)
            meio = y - alt / 2 - 3
            pg.texto(_COL_N + 4, meio, str(i), 8.5, CINZA_TEXTO)
            pg.texto(_COL_EMP, meio + 5, cortar(it["nome"], 9, _COL_SIT - _COL_EMP - 14, True), 9, PRETO, True)
            pg.texto(_COL_EMP, meio - 6.5, it["cnpj"], 7.5, CINZA_TEXTO)
            # Etiqueta colorida da situação
            pg.ret(_COL_SIT - 4, y - alt + 4, _FIM - _COL_SIT + 2, alt - 8, fundo, raio=4)
            pg.ret(_COL_SIT - 4, y - alt + 4, 3, alt - 8, forte)
            topo = y - alt / 2 + (len(sit) - 1) * 5.5 - 3
            for j, l in enumerate(sit):
                pg.texto(_COL_SIT + 4, topo - 11 * j, l, 8.5, forte, True)
            pg.linha(MARGEM, y - alt, _FIM, y - alt)
            y -= alt

    # ---- Rodapé em todas as páginas
    total = len(paginas)
    for n, pg in enumerate(paginas, 1):
        pg.linha(MARGEM, 50, _FIM, 50, CINZA_LINHA, 0.8)
        pg.texto(MARGEM, 37, f"{info['empresa']} · Relatório gerado pelo ConfereSPED",
                 7.5, CINZA_TEXTO)
        pg.texto(MARGEM, 26, cortar(f"Detalhes completos na planilha: {info['planilha']}", 7.5, 420),
                 7.5, CINZA_TEXTO)
        pg.texto(_FIM, 37, f"Página {n} de {total}", 7.5, CINZA_TEXTO, True, "dir")
        if info.get("creditos"):                              # créditos do sistema, em linha própria
            pg.texto(LARG / 2, 12, info["creditos"], 7, (0.55, 0.58, 0.62), alinhar="centro")
    _gravar(caminho, paginas)
    return caminho
