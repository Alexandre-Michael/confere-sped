"""Cálculo das competências cuja entrega já venceu."""
from datetime import date, timedelta
from functools import lru_cache

import config


def _pascoa(ano):
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    mes = (h + l - 7 * m + 90) // 25
    return date(ano, mes, (h + l - 7 * m + 33 * mes + 19) % 32)


@lru_cache(maxsize=None)
def feriados(ano):
    """Feriados nacionais do ano (+ Carnaval, ponto facultativo federal) + FERIADOS_EXTRAS."""
    p = _pascoa(ano)
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (12, 25)]
    if ano >= 2024:
        fixos.append((11, 20))                  # Consciência Negra (Lei 14.759/2023)
    moveis = [p - timedelta(days=48), p - timedelta(days=47),   # Carnaval (seg e ter)
              p - timedelta(days=2),                            # Sexta-feira Santa
              p + timedelta(days=60)]                           # Corpus Christi
    return frozenset([date(ano, m, d) for m, d in fixos] + moveis
                     + [d for d in getattr(config, "FERIADOS_EXTRAS", ()) if d.year == ano])


def _mes_seguinte(ano, mes, n=1):
    total = ano * 12 + (mes - 1) + n
    return total // 12, total % 12 + 1


def eh_dia_util(d: date) -> bool:
    return d.weekday() < 5 and d not in feriados(d.year)


def enesimo_dia_util(ano, mes, n):
    d = date(ano, mes, 1)
    contados = 0
    while True:
        if eh_dia_util(d):
            contados += 1
            if contados == n:
                return d
        d += timedelta(days=1)


def vencimento(chave, ano, mes) -> date:
    """Data limite de entrega da competência mes/ano."""
    if chave == "EFD_ICMS_IPI":
        a, m = _mes_seguinte(ano, mes, 1)
        return date(a, m, config.EFD_ICMS_IPI_DIA_VENCIMENTO)
    if chave == "EFD_CONTRIB":
        a, m = _mes_seguinte(ano, mes, 2)
        return enesimo_dia_util(a, m, config.EFD_CONTRIB_DIA_UTIL)
    raise ValueError(f"Consulta desconhecida: {chave}")


def competencias_devidas(chave, ano, hoje: date):
    """Competências (ano, mes) do ano cujo prazo já passou em `hoje`."""
    return [(ano, m) for m in range(1, 13) if vencimento(chave, ano, m) < hoje]
