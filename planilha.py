"""Leitura da planilha de clientes e gravação do relatório de irregulares."""
import re
import unicodedata
from dataclasses import dataclass

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

import config


def normalizar(txt) -> str:
    txt = unicodedata.normalize("NFKD", str(txt or ""))
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", txt).strip().casefold()


def so_digitos(txt) -> str:
    return re.sub(r"\D", "", str(txt or ""))


def cnpj_valido(cnpj: str) -> bool:
    """Confere os 2 dígitos verificadores (CNPJ com 14 dígitos)."""
    if len(cnpj) != 14 or not cnpj.isdigit() or len(set(cnpj)) == 1:
        return False
    def dv(nums, pesos):
        r = sum(int(n) * p for n, p in zip(nums, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = dv(cnpj[:12], p1)
    return cnpj[12:] == d1 + dv(cnpj[:12] + d1, [6] + p1)


def formatar_cnpj(cnpj: str) -> str:
    c = so_digitos(cnpj).zfill(14)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


@dataclass
class Cliente:
    linha: int
    nome: str
    cnpj: str          # 14 dígitos
    regime: str


def ler_clientes(caminho):
    """Retorna (clientes_para_consultar, ignorados[(nome, motivo)])."""
    wb = load_workbook(caminho, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    linhas = ws.iter_rows(values_only=True)
    cabecalho = [normalizar(c) for c in next(linhas)]

    def col(nome):
        try:
            return cabecalho.index(normalizar(nome))
        except ValueError:
            raise SystemExit(f"Coluna '{nome}' não encontrada na planilha.")

    i_nome, i_cnpj = col(config.COLUNA_NOME), col(config.COLUNA_CNPJ)
    i_ativo, i_regime = col(config.COLUNA_ATIVO), col(config.COLUNA_REGIME)
    regimes = {normalizar(r) for r in config.REGIMES_CONSULTADOS}

    clientes, ignorados = [], []
    for n, row in enumerate(linhas, start=2):
        if not row or not any(row):
            continue
        nome = str(row[i_nome] or "").strip()
        regime = str(row[i_regime] or "").strip()
        if normalizar(regime) not in regimes:
            continue
        if config.PULAR_INATIVOS and normalizar(row[i_ativo]) == "inativo":
            ignorados.append((nome, "Inativo"))
            continue
        cnpj = so_digitos(row[i_cnpj])
        if not cnpj or len(cnpj) > 14:
            ignorados.append((nome, f"CNPJ inválido: {row[i_cnpj]!r}"))
            continue
        if not cnpj_valido(cnpj.zfill(14)):     # o ReceitanetBX trava com CNPJ inválido no login
            ignorados.append((nome, f"CNPJ inválido (dígito verificador não confere): {formatar_cnpj(cnpj)}"))
            continue
        clientes.append(Cliente(n, nome, cnpj.zfill(14), regime))
    wb.close()
    return clientes, ignorados


class Relatorio:
    """Planilha de saída, gravada a cada cliente para não perder nada."""

    CAB_IRREG = ["Nome", "CNPJ", "Regime", "Sistema", "Competência faltante", "Prazo de entrega"]
    CAB_EXEC = ["Nome", "CNPJ", "Regime", "Sistema", "Situação", "Meses faltantes",
                "Arquivos encontrados", "Conferido desde", "Observação"]
    CAB_ARQ = ["Nome", "CNPJ", "Sistema", "Competência", "Período início", "Período fim",
               "Transmitido em", "Tipo", "Linha completa (como veio do ReceitanetBX)"]

    def __init__(self, caminho):
        self.caminho = caminho
        self.wb = Workbook()
        self.irreg = self.wb.active
        self.irreg.title = "Irregulares"
        self.exec = self.wb.create_sheet("Todas as consultas")
        self.res = self.wb.create_sheet("Arquivos encontrados")
        for ws, cab in ((self.irreg, self.CAB_IRREG), (self.exec, self.CAB_EXEC), (self.res, self.CAB_ARQ)):
            ws.append(cab)
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1F4E78")
            ws.freeze_panes = "A2"
        self.salvar()

    def irregular(self, cliente, sistema, competencia, prazo):
        ano, mes = competencia
        self.irreg.append([cliente.nome, formatar_cnpj(cliente.cnpj), cliente.regime,
                           sistema, f"{mes:02d}/{ano}", prazo.strftime("%d/%m/%Y")])

    def execucao(self, cliente, sistema, situacao, detalhe="", faltantes="", arquivos="", desde=""):
        self.exec.append([cliente.nome, formatar_cnpj(cliente.cnpj), cliente.regime,
                          sistema, situacao, faltantes, arquivos, desde, detalhe])
        cor = {"Regular": "C6EFCE", "Irregular": "FFC7CE"}.get(situacao, "FFEB9C")
        self.exec.cell(self.exec.max_row, 5).fill = PatternFill("solid", fgColor=cor)

    def ignorado(self, nome, motivo):
        self.exec.append([nome, "", "", "-", "Ignorado", "", "", "", motivo])

    def resultado(self, cliente, sistema, celulas):
        from analise import detalhes_da_linha
        linha = " | ".join(str(c) for c in celulas if str(c or "").strip())
        self.res.append([cliente.nome, formatar_cnpj(cliente.cnpj), sistema,
                         *detalhes_da_linha(celulas), linha])

    def salvar(self):
        for ws in (self.irreg, self.exec, self.res):
            for i, col in enumerate(ws.columns, start=1):
                larg = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[get_column_letter(i)].width = min(max(12, larg + 2), 60)
        self.wb.save(self.caminho)
