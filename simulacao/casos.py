"""Simulação completa: roda o robô de verdade contra um ReceitanetBX falso.

Uso:
    python -m simulacao.casos            (do código-fonte)
    ConfereSPED.exe --simulacao       (do pacote; ou pelo botão na interface)

Data simulada: 11/12/2026, ano conferido 2026. Com isso o robô cobra
EFD ICMS/IPI de 01 a 10/2026 e EFD-Contribuições de 01 a 09/2026.
Gera saida\\simulacao_<hora>\\ com o relatório normal + aba "Gabarito".
"""
import calendar
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

HOJE = date(2026, 12, 11)
ANO = 2026


# ------------------------------------------------------------------ linhas de resultado
def _fim_mes(ano, mes):
    return calendar.monthrange(ano, mes)[1]


def efd(mes, finalidade="Original", ano=ANO):
    """Linha do SPED Fiscal como aparece na tela (datas dd/mm/aaaa, envio com hora)."""
    envio = date(ano, mes, 1) + timedelta(days=45)
    return ["false", "{cnpj}", "271922338", finalidade, f"HASH{ano}{mes:02d}{finalidade[:3].upper()}",
            f"01/{mes:02d}/{ano}", f"{_fim_mes(ano, mes):02d}/{mes:02d}/{ano}",
            f"{envio:%d/%m/%Y} 17:05:12"]


def contrib(mes, ano=ANO):
    """Linha do SPED Contribuições (período com hora zerada, entrega com hora real)."""
    entrega = date(ano, mes, 1) + timedelta(days=55)
    return ["false", "{cnpj}", f"{ano}-{mes:02d}-01T00:00:00",
            f"{ano}-{mes:02d}-{_fim_mes(ano, mes):02d}T00:00:00",
            f"{entrega:%Y-%m-%d}T13:34:37", "Original", f"E48E{ano}{mes:02d}-5"]


def estranho(mes):
    """Formato de data que o robô não conhece (deve gerar 'Verificar', nunca 'Irregular')."""
    return ["false", "{cnpj}", "271922338", "Original", f"HASHX{mes}",
            f"Thu {mes:02d} 00:00:00 BRT 2026", "sem data", "Thu 17:05:12 BRT 2026"]


TODOS_EFD = [efd(m) for m in range(1, 11)]
TODOS_CONTRIB = [contrib(12, 2025)] + [contrib(m) for m in range(1, 10)]   # inclui 12/2025 (fora do ano)

# ------------------------------------------------------------------ casos
# (nº, nome, cnpj na planilha, ativo, regime, dados da tela, esperado EFD, esperado Contribuições, descrição)
CASOS = [
    (1, "CASO 01 EM DIA", "11111111000191", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB},
     ("Regular", ""), ("Regular", ""),
     "Entregou todos os meses nos dois SPEDs"),
    (2, "CASO 02 EFD ATRASADA", "22222222000191", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [efd(m) for m in range(1, 8)], "contrib": TODOS_CONTRIB},
     ("Irregular", "faltam: 08/2026, 09/2026, 10/2026"), ("Regular", ""),
     "EFD ICMS/IPI sem os 3 últimos meses"),
    (3, "CASO 03 CONTRIB BURACOS", "33333333000191", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": [contrib(m) for m in range(1, 10) if m not in (3, 7)]},
     ("Regular", ""), ("Irregular", "faltam: 03/2026, 07/2026"),
     "EFD-Contribuições faltando março e julho"),
    (4, "CASO 04 NADA ENTREGUE", "44444444000191", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [], "contrib": []},
     ("Verificar", "inscrição estadual"), ("Irregular", "pesquisa sem resultados"),
     "Nada nos dois SPEDs: EFD vira Verificar (pode não ter IE), Contribuições é Irregular"),
    (5, "CASO 05 SEM PROCURACAO", "55555555000191", "Ativo", "LUCRO REAL",
     {"procuracao": False, "efd": [], "contrib": []},
     ("Sem acesso", "procuração"), None,
     "Login recusado: sem procuração eletrônica"),
    (6, "CASO 06 DATA DESCONHECIDA", "66666666000191", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [estranho(m) for m in range(1, 11)], "contrib": TODOS_CONTRIB},
     ("Verificar", "sem período reconhecido"), ("Regular", ""),
     "Formato de data desconhecido: pede verificação e NÃO acusa falta"),
    (7, "CASO 07 RETIFICADORA", "77777777000191", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD + [efd(5, "Retificadora"), efd(9, "Retificadora")], "contrib": TODOS_CONTRIB},
     ("Regular", ""), ("Regular", ""),
     "Original + retificadora do mesmo mês contam uma vez só"),
    (8, "CASO 08 OUTRO CNPJ", "88888888000191", "Ativo", "LUCRO PRESUMIDO",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB, "cnpj_resultado": "99999999000199"},
     ("Erro na consulta", "não do cliente"), ("Erro na consulta", "não do cliente"),
     "Resultado de outro CNPJ: o robô recusa em vez de concluir"),
    (9, "CASO 09 INATIVO", "12121212000106", "Inativo", "LUCRO REAL",
     {"efd": [], "contrib": []},
     ("Ignorado", "Inativo"), None,
     "Lucro Real inativo: não é consultado, aparece como Ignorado"),
    (10, "CASO 10 SIMPLES NACIONAL", "13131313000120", "Ativo", "SIMPLES NACIONAL",
     {"efd": [], "contrib": []},
     ("Não consultado", ""), None,
     "Simples Nacional: fora do filtro, não aparece no relatório"),
    (11, "CASO 11 ZERO A ESQUERDA", "812345600090", "Ativo", "LUCRO PRESUMIDO",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB},
     ("Regular", ""), ("Regular", ""),
     "CNPJ que perdeu zeros à esquerda na planilha (completado para 14 dígitos)"),
    (12, "CASO 12 COMECOU EM AGOSTO", "14141414000145", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [efd(m) for m in (8, 9, 10)], "contrib": [contrib(m) for m in (8, 9, 10)]},
     ("Regular", "desde 08/2026"), ("Regular", "desde 08/2026"),
     "Empresa que começou em 08/2026: não cobra jan a jul"),
    (13, "CASO 13 EFD SO DESDE AGOSTO", "15151515000160", "Ativo", "LUCRO REAL",
     {"efd": [efd(m) for m in (8, 9, 10)], "contrib": TODOS_CONTRIB},
     ("Irregular", "faltam: 01/2026, 02/2026, 03/2026, 04/2026, 05/2026, 06/2026, 07/2026"), ("Regular", ""),
     "Contribuições desde 12/2025 provam que a empresa já existia: EFD de jan a jul é cobrada"),
    (14, "CASO 14 COMECOU EM OUTUBRO", "16161616000184", "Ativo", "LUCRO REAL",
     {"efd": [efd(10)], "contrib": [contrib(10)]},
     ("Regular", "desde 10/2026"), ("Regular", "nenhum prazo vencido desde 10/2026"),
     "Começou em 10/2026: a Contribuições de 10 ainda está no prazo"),
    (15, "CASO 15 PAROU DEPOIS DE COMECAR", "17171717000107", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [efd(m) for m in (6, 7, 9, 10)], "contrib": [contrib(m) for m in (6, 7, 8, 9)]},
     ("Irregular", "faltam: 08/2026"), ("Regular", "desde 06/2026"),
     "Começou em 06/2026 e pulou agosto na EFD: só agosto é cobrado"),
    (16, "CASO 16 CNPJ INVALIDO", "12345678000100", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [], "contrib": []},
     ("Ignorado", "dígito verificador"), None,
     "CNPJ com dígito verificador errado: não vai ao ReceitanetBX (lá ele trava)"),
    (17, "CASO 17 RECEITA INSTAVEL", "18181818000113", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB, "falhas_servidor": {"efd": 1}},
     ("Regular", ""), ("Regular", ""),
     "Servidor da Receita falhou 1 vez na EFD: pesquisa de novo e confere normal"),
    (18, "CASO 18 RECEITA FORA DO AR", "19191919000138", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB, "falhas_servidor": {"contrib": 9}},
     ("Regular", ""), ("Erro na consulta", "servidor da Receita"),
     "Servidor da Receita não respondeu em nenhuma tentativa: Erro, NÃO Irregular"),
    (19, "CASO 19 SO SERVICO", "20202020000152", "Ativo", "LUCRO PRESUMIDO",
     {"efd": [], "contrib": TODOS_CONTRIB},
     ("Verificar", "inscrição estadual"), ("Regular", ""),
     "Só serviço: nenhuma EFD ICMS/IPI no ano vira Verificar (pode não ter IE), não Irregular"),
    (20, "CASO 20 TELA FALHOU NO LOGIN", "21212121000177", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB, "falha_tela_login": 1},
     ("Regular", ""), ("Regular", ""),
     "Leitura da tela falhou 1 vez no login (Access Bridge): tenta de novo e confere normal"),
    (21, "CASO 21 ANTES DO RDP", "24242424000120", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB, "rdp_no_proximo_login": True},
     ("Regular", ""), ("Regular", ""),
     "Cliente normal; logo depois a pessoa conecta o RDP (prepara o caso 22)"),
    (22, "CASO 22 RDP CONECTOU NO LOGIN", "23232323000106", "Ativo", "LUCRO REAL",
     {"efd": TODOS_EFD, "contrib": TODOS_CONTRIB},
     ("Regular", ""), ("Regular", ""),
     "RDP conectou no meio do login: a tela se redesenha e o campo do CNPJ some um instante; espera e confere normal"),
]

EFD, CONTRIB = "SPED Fiscal - EFD ICMS IPI", "SPED Contribuições"


def _planilha_clientes(caminho):
    wb = Workbook()
    ws = wb.active
    ws.append(["Nome", "CNPJ", "Ativo/inativo", "Regime federal", "Responsável fiscal"])
    for _n, nome, cnpj, ativo, regime, *_ in CASOS:
        ws.append([nome, int(cnpj), ativo, regime, "Simulação"])     # número, como no Excel real
    wb.save(caminho)


def _cabecalho(ws, cab):
    ws.append(cab)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")


def rodar(pasta_base=None, recriar_listas=True):
    """Executa a simulação. Devolve (relatório, acertos, total)."""
    import config
    from simulacao.modulos_falsos import instalar
    from simulacao.tela_falsa import Tela

    pasta = os.path.join(pasta_base or config.PASTA_SAIDA, f"simulacao_{datetime.now():%Y%m%d_%H%M%S}")
    os.makedirs(pasta, exist_ok=True)
    config.PASTA_SAIDA = config.PASTA_RELATORIOS = pasta    # simulação fica toda na sua pasta
    config.ANO, config.EFD_ICMS_IPI_DIA_VENCIMENTO, config.CERTIFICADO_CONTEM = ANO, 25, "EXEMPLO"
    config.EFD_CONTRIB_DIA_UTIL = 10          # o gabarito usa os prazos padrão
    config.PAUSA, config.TEMPO_SEM_RESULTADO, config.TEMPO_MAX_LOGIN, config.TEMPO_MAX_PESQUISA = 0, 0.3, 5, 10
    time.sleep = lambda s: None          # nada de esperas: a tela simulada responde na hora

    dados = {cnpj.zfill(14): {"procuracao": True, **d} for _n, _nome, cnpj, _a, _r, d, *_ in CASOS}
    tela = Tela(dados)
    tela.recriar_listas = recriar_listas
    instalar(tela)
    import robo

    planilha = os.path.join(pasta, "clientes_simulados.xlsx")
    _planilha_clientes(planilha)
    logging.info("===== SIMULAÇÃO: %d casos, data simulada %s =====", len(CASOS), HOJE.strftime("%d/%m/%Y"))
    relatorio = robo.executar(planilha, HOJE)

    # ---- Gabarito: esperado x obtido
    wb = load_workbook(relatorio)
    obtido = {}
    for nome, _cnpj, _reg, sistema, situacao, faltantes, _arq, desde, obs in \
            wb["Todas as consultas"].iter_rows(min_row=2, values_only=True):
        detalhe = "; ".join(t for t in (f"desde {desde}" if desde else "",
                                        f"faltam: {faltantes}" if faltantes else "", obs or "") if t)
        obtido[(nome, sistema)] = (situacao or "", detalhe)
    gab = wb.create_sheet("Gabarito", 0)
    _cabecalho(gab, ["Caso", "O que testa", "Cliente", "Sistema", "Esperado", "Obtido", "Detalhe obtido", "Resultado"])
    verde, vermelho = PatternFill("solid", fgColor="C6EFCE"), PatternFill("solid", fgColor="FFC7CE")
    acertos = total = 0

    def linha(caso, desc, nome, sistema, esperado, ob):
        nonlocal acertos, total
        sit_esp, trecho = esperado
        sit_ob, det_ob = ob
        ok = sit_ob == sit_esp and trecho.lower() in det_ob.lower()
        total += 1
        acertos += ok
        gab.append([caso, desc, nome, sistema, f"{sit_esp}" + (f" ({trecho})" if trecho else ""),
                    sit_ob, det_ob[:250], "OK" if ok else "DIVERGENTE"])
        gab.cell(gab.max_row, 8).fill = verde if ok else vermelho
        logging.info("Caso %02d %-11s %-28s esperado=%-16s obtido=%-16s %s",
                     caso, "OK" if ok else "DIVERGENTE", sistema, sit_esp, sit_ob, "" if ok else det_ob[:120])

    for n, nome, _cnpj, _a, regime, _d, esp_efd, esp_contrib, desc in CASOS:
        if esp_contrib is None:                         # casos de cliente inteiro (sem acesso/ignorado/fora)
            sistema = "-"
            ob = obtido.get((nome, "-"), ("Não consultado", ""))
            linha(n, desc, nome, "-", esp_efd, ob)
        else:
            linha(n, desc, nome, EFD, esp_efd, obtido.get((nome, EFD), ("(não apareceu)", "")))
            linha(n, desc, nome, CONTRIB, esp_contrib, obtido.get((nome, CONTRIB), ("(não apareceu)", "")))

    # ---- Filtros que o robô preencheu em cada pesquisa
    filt = wb.create_sheet("Filtros usados", 1)
    _cabecalho(filt, ["CNPJ", "Sistema", "Data início", "Data fim", "Último arquivo transmitido", "Resultado"])
    for cnpj, sistema, usados in tela.pesquisas:
        ini = usados.get("Data Inicio *") or usados.get("Data de início *")
        fim = usados.get("Data Fim *") or usados.get("Data de fim *")
        ult = usados.get("Último arquivo transmitido *", "(não se aplica)")
        fim_esp = f"31/12/{ANO}" if "Fiscal" in sistema else HOJE.strftime("%d/%m/%Y")
        ok = ini == f"01/01/{ANO}" and fim == fim_esp and ult in ("true", "(não se aplica)")
        total += 1
        acertos += ok
        filt.append([cnpj, sistema, ini, fim, ult, "OK" if ok else "DIVERGENTE"])
        filt.cell(filt.max_row, 6).fill = verde if ok else vermelho

    for ws in (gab, filt):
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col) + 2))
        ws.freeze_panes = "A2"
    wb.save(relatorio)
    # Nome deixa claro que é simulação (não confundir com uma conferência real)
    simulado = os.path.join(pasta, "SIMULACAO_" + os.path.basename(relatorio))
    os.replace(relatorio, simulado)
    pdf = os.path.splitext(relatorio)[0] + ".pdf"
    if os.path.exists(pdf):
        os.replace(pdf, os.path.join(pasta, "SIMULACAO_" + os.path.basename(pdf)))
    relatorio = simulado

    resumo =f"Simulação: {acertos}/{total} verificações OK. Relatório: {relatorio}"
    logging.info(resumo)
    with open(os.path.join(os.path.dirname(pasta), "simulacao_ultima.txt"), "w", encoding="utf-8") as f:
        f.write(relatorio + "\n" + resumo + "\n")
    return relatorio, acertos, total


def main():
    import config
    import robo
    robo.configurar_log(config.PASTA_SAIDA)
    _rel, acertos, total = rodar()
    sys.exit(0 if acertos == total else 1)


if __name__ == "__main__":
    main()
