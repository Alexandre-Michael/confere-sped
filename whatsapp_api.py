"""SUA API DE WHATSAPP — o único arquivo que você edita para ligar o envio do PDF.

O ConfereSPED não vem preso a nenhuma API. Escreva dentro das funções abaixo a
chamada da API que você usa; o resto (grupo, número reserva, tentativas,
interface) já está pronto em whatsapp.py.

  token   a chave digitada na interface (botão "WhatsApp")
  para    o ID do grupo (como a sua API usa) ou o número, ex.: +5579999990000

Se algo der errado, levante ErroWhatsApp("motivo") — ele aparece no console.
Para chamadas HTTP, use pedir(metodo, url, cabecalhos, corpo), que devolve o JSON.

Exemplo completo e pronto (WasenderAPI): exemplos/whatsapp_api_wasender.py.
No executável (.exe), depois de editar este arquivo rode o build.bat de novo.
"""
from whatsapp import ErroWhatsApp, pedir  # noqa: F401  (pedir: use nas suas funções)

# True se você implementar listar_grupos(): o botão "Escolher grupo…" mostra a lista.
# False: na interface você digita o ID do grupo.
LISTA_GRUPOS = False


def enviar_texto(token, para, texto):
    """Envia uma mensagem de texto. Usado pelo botão "Enviar teste"."""
    raise ErroWhatsApp("envio pelo WhatsApp não configurado: escreva a chamada da sua API em whatsapp_api.py")
    # Exemplo:
    # pedir("POST", "https://sua-api.com/send-text",
    #       {"Authorization": f"Bearer {token}"},
    #       {"to": para, "text": texto})


def enviar_arquivo(token, para, caminho, legenda):
    """Envia o PDF (caminho no disco) com a legenda (resumo da conferência)."""
    raise ErroWhatsApp("envio pelo WhatsApp não configurado: escreva a chamada da sua API em whatsapp_api.py")
    # Exemplo para uma API que recebe o arquivo em base64:
    # import base64, os
    # with open(caminho, "rb") as f:
    #     b64 = base64.b64encode(f.read()).decode()
    # pedir("POST", "https://sua-api.com/send-document",
    #       {"Authorization": f"Bearer {token}"},
    #       {"to": para, "caption": legenda, "fileName": os.path.basename(caminho), "base64": b64})


def listar_grupos(token):
    """Opcional (só com LISTA_GRUPOS = True): devolve [(nome do grupo, id do grupo), ...]."""
    return []
