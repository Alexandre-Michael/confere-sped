"""Converte as linhas da tabela de resultados em competências entregues."""
import re
from datetime import datetime

# Datas "dd/mm/aaaa" ou "aaaa-mm-dd", com ou sem hora logo depois
_DATA = re.compile(r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})([ T]\d{2}:\d{2}(?::\d{2})?)?")
_MES_ANO = re.compile(r"^\s*(\d{2})/(\d{4})\s*$")
_MEIA_NOITE = re.compile(r"[ T]00:00(?::00)?")


def _para_data(txt):
    fmt = "%d/%m/%Y" if "/" in txt else "%Y-%m-%d"
    return datetime.strptime(txt, fmt)


def _meses_entre(ini, fim):
    a, m = ini.year, ini.month
    while (a, m) <= (fim.year, fim.month):
        yield a, m
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)


def linhas_da_copia(texto):
    """Texto copiado de uma tabela Java (Ctrl+C) → lista de linhas de células."""
    return [l.split("\t") for l in texto.replace("\r", "").split("\n") if l.strip()]


def periodo_da_linha(celulas):
    """(início, fim) do período escriturado numa linha, ou None se não der para saber.

    Usa as datas SEM hora (a data de envio/entrega vem com hora). Aceita o
    período em duas células ou numa só ("01/01/2026 a 31/01/2026"), e também
    "mm/aaaa".
    """
    sem_hora = []
    for c in celulas:
        for m in _DATA.finditer(str(c or "")):
            # Período vem sem hora (EFD: "01/01/2026") ou com hora zerada
            # (Contribuições: "2026-10-01T00:00:00"); a entrega tem hora real.
            if not m.group(2) or _MEIA_NOITE.fullmatch(m.group(2)):
                try:
                    sem_hora.append(_para_data(m.group(1)))
                except ValueError:
                    pass
    if len(sem_hora) >= 2 and sem_hora[0] <= sem_hora[1]:
        return sem_hora[0], sem_hora[1]
    for c in celulas:
        if m := _MES_ANO.match(str(c or "")):
            d = datetime(int(m.group(2)), int(m.group(1)), 1)
            return d, d
    return None


def primeira_competencia(*listas_de_linhas):
    """(ano, mes) mais antigo com SPED entregue, juntando as pesquisas dos sistemas; ou None."""
    todas = set()
    for linhas in listas_de_linhas:
        todas |= competencias_entregues(linhas)[0]
    return min(todas) if todas else None


def competencias_entregues(linhas):
    """Devolve (competências entregues, linhas cujo período não foi reconhecido)."""
    entregues, sem_periodo = set(), []
    for celulas in linhas:
        p = periodo_da_linha(celulas)
        if p is None:
            sem_periodo.append(celulas)
        else:
            entregues.update(_meses_entre(*p))
    return entregues, sem_periodo


_TIPO = re.compile(r"^\s*(original|retificadora|substituta)\s*$", re.I)


def detalhes_da_linha(celulas):
    """Campos legíveis de uma linha do resultado, para a aba 'Arquivos encontrados'."""
    p = periodo_da_linha(celulas)
    transmissao = tipo = ""
    for c in celulas:
        txt = str(c or "")
        if not tipo and _TIPO.match(txt):
            tipo = txt.strip()
        for m in _DATA.finditer(txt):
            if not transmissao and m.group(2) and not _MEIA_NOITE.fullmatch(m.group(2)):
                try:
                    d = _para_data(m.group(1))
                    transmissao = d.strftime("%d/%m/%Y") + " " + m.group(2).strip(" T")[:5]
                except ValueError:
                    pass
    if p:
        ini, fim = p
        comp = f"{ini:%m/%Y}" if (ini.year, ini.month) == (fim.year, fim.month) else f"{ini:%m/%Y} a {fim:%m/%Y}"
        return comp, f"{ini:%d/%m/%Y}", f"{fim:%d/%m/%Y}", transmissao, tipo
    return "(não reconhecido)", "", "", transmissao, tipo
