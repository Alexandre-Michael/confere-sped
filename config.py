"""ConfereSPED — configurações do robô de conferência de SPED no ReceitanetBX.

Tudo que pode mudar sem mexer na lógica fica aqui.
"""
import json
import os
import sys
from datetime import date

# Pasta do programa: ao lado do .exe quando empacotado, senão a pasta do código
BASE_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))

# --- Ano conferido -----------------------------------------------------------
# Padrão: o ano atual (vira sozinho a cada ano). Se for trocado na interface
# (Avançado) para outro ano, fica gravado em ANO_ESCOLHIDO até ser trocado de
# novo ou "Restaurar padrões". 0 = seguir o ano atual.
ANO_ESCOLHIDO = 0
ANO = date.today().year

# --- Filtro da planilha de clientes -------------------------------------------
REGIMES_CONSULTADOS = {"LUCRO REAL", "LUCRO PRESUMIDO"}
PULAR_INATIVOS = True

# Nomes das colunas na planilha (comparação sem acento e sem maiúsculas)
COLUNA_NOME = "Nome"
COLUNA_CNPJ = "CNPJ"
COLUNA_ATIVO = "Ativo/inativo"
COLUNA_REGIME = "Regime federal"

# --- ReceitanetBX ------------------------------------------------------------
# Pasta da instalação. None = procura sozinho em "Program Files (x86)\Programas RFB".
PASTA_RECEITANET = None
# Trecho do "Emitido para" do certificado usado no login
# Nome do escritório: aparece no cabeçalho da interface, no PDF e na mensagem do WhatsApp
# (também editável na interface, em Avançado)
NOME_ESCRITORIO = "Seu Escritório Contábil"

# Parte do nome do certificado digital (do escritório/procurador) que aparece na
# lista do ReceitanetBX. Vazio = usa o primeiro certificado da lista.
CERTIFICADO_CONTEM = ""

# Tempos máximos (segundos)
TEMPO_MAX_LOGIN = 120
TEMPO_MAX_PESQUISA = 120
# Se a tabela de resultados não mudar em X segundos após "Pesquisar",
# considera que a pesquisa voltou vazia
TEMPO_SEM_RESULTADO = 20
# "Nenhum dos servidores respondeu": espera estes segundos e pesquisa de novo (uma vez para cada)
ESPERAS_SERVIDOR = (20, 60)
# Pausa curta entre ações na tela (aumente se o PC for lento)
PAUSA = 0.8
# Zoom do Windows (1.25 = 125%). None = detecta sozinho. Se o robô clicar
# "um pouco ao lado" dos campos, ajuste aqui.
ESCALA_TELA = None

# --- Prazos legais -------------------------------------------------------------
# EFD ICMS/IPI: dia do mês seguinte à competência. O padrão nacional
# (Ajuste SINIEF 02/2009) é dia 25; alguns estados usam outro dia.
# Confira o prazo do seu estado e ajuste aqui.
EFD_ICMS_IPI_DIA_VENCIMENTO = 25

# EFD-Contribuições: 10º dia útil do 2º mês seguinte à competência.
EFD_CONTRIB_DIA_UTIL = 10

# Feriados: os nacionais são calculados sozinhos para QUALQUER ano (prazos.py):
# datas fixas + Carnaval (seg e ter), Sexta-feira Santa e Corpus Christi, que
# dependem da Páscoa. Aqui só entram feriados EXTRAS que você queira contar
# (estaduais, municipais, ponte...), no formato date(ano, mês, dia).
FERIADOS_EXTRAS = set()

# --- Consultas -------------------------------------------------------------------
# Textos das listas como aparecem no ReceitanetBX. A comparação ignora
# acentos e maiúsculas, então "Escrituracao" casa com "Escrituração".
# {ano} e {hoje} são trocados na execução.
def datas_padrao(consulta, ano, hoje):
    """(início, fim) padrão da pesquisa, já com {ano} e {hoje} trocados."""
    def troca(txt):
        return txt.replace("{ano}", str(ano)).replace("{hoje}", hoje.strftime("%d/%m/%Y"))
    return troca(PADRAO_DATAS[consulta["chave"]][0]), troca(PADRAO_DATAS[consulta["chave"]][1])


CONSULTAS = [
    {
        "chave": "EFD_ICMS_IPI",
        "rotulo": "SPED Fiscal - EFD ICMS IPI",
        "sistema": "SPED Fiscal - EFD ICMS IPI",
        "tipo_arquivo": "Escrituração Fiscal Digital",
        "tipo_pesquisa": "Por Período da Escrituração",
        "data_inicio": "01/01/{ano}",
        "data_fim": "31/12/{ano}",
        "ultimo_arquivo": True,
    },
    {
        "chave": "EFD_CONTRIB",
        "rotulo": "SPED Contribuições",
        "sistema": "SPED Contribuições",
        "tipo_arquivo": "Escrituração",
        "tipo_pesquisa": "Período de Entrega",
        "data_inicio": "01/01/{ano}",
        "data_fim": "{hoje}",
        "ultimo_arquivo": False,
    },
]

# Datas padrão de cada pesquisa (a interface pode trocar, só para aquela sessão)
PADRAO_DATAS = {c["chave"]: (c["data_inicio"], c["data_fim"]) for c in CONSULTAS}

PASTA_SAIDA = os.path.join(BASE_DIR, "saida")            # logs, diagnósticos e prints
PASTA_RELATORIOS = os.path.join(BASE_DIR, "relatorios")  # planilhas e PDFs das conferências

# --- WhatsApp (envio do PDF de pendências ao fim da conferência) ----------------
# A API é definida por você no whatsapp_api.py. Configure pelo botão "WhatsApp" da interface.
WHATSAPP_ATIVO = False
WHATSAPP_TOKEN = ""          # chave/token da sua API
WHATSAPP_GRUPO = ""          # ID do grupo no formato da sua API
WHATSAPP_GRUPO_NOME = ""
WHATSAPP_NUMERO = ""         # número reserva (com DDD): recebe o PDF se o grupo falhar ou não existir

# --- Configurações editáveis pela interface (gravadas em configuracoes.json) ---
ARQUIVO_CONFIG = os.path.join(BASE_DIR, "configuracoes.json")
# Datas de pesquisa que o usuário alterou na interface: {chave: [início, fim]}.
# "" = segue o padrão (01/01 e 31/12 do ano conferido, ou a data de referência).
DATAS_PESQUISA = {}
EDITAVEIS = ("ANO_ESCOLHIDO", "NOME_ESCRITORIO", "CERTIFICADO_CONTEM", "EFD_ICMS_IPI_DIA_VENCIMENTO", "EFD_CONTRIB_DIA_UTIL",
             "PAUSA", "DATAS_PESQUISA",
             "WHATSAPP_ATIVO", "WHATSAPP_TOKEN", "WHATSAPP_GRUPO", "WHATSAPP_GRUPO_NOME",
             "WHATSAPP_NUMERO")


def carregar():
    """Aplica o configuracoes.json (se existir) por cima dos valores acima."""
    try:
        with open(ARQUIVO_CONFIG, encoding="utf-8") as f:
            dados = json.load(f)
    except (FileNotFoundError, ValueError):
        return
    g = globals()
    for chave in EDITAVEIS:
        if chave in dados:
            g[chave] = type(g[chave])(dados[chave])


def salvar(**valores):
    g = globals()
    for chave, valor in valores.items():
        if chave in EDITAVEIS:
            g[chave] = type(g[chave])(valor)
    with open(ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
        json.dump({c: g[c] for c in EDITAVEIS}, f, ensure_ascii=False, indent=2)


carregar()
ANO = ANO_ESCOLHIDO or date.today().year


# Créditos exibidos no rodapé da interface
CREDITOS = "Desenvolvido por Alexandre-Michael"
# No PDF o nome do escritório já aparece no rodapé; aqui só a autoria do sistema (vazio = nada)
CREDITOS_PDF = ""          # vazio = sem créditos no PDF
