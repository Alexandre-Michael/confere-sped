"""Envio do PDF de pendências pelo WhatsApp.

Esta parte é fixa: configuração, destinos (grupo e número reserva) e a ordem de
tentativa. A chamada à API de WhatsApp fica no whatsapp_api.py, que é onde
você define a API que quiser usar.

Configuração (botão "WhatsApp" da interface, gravada no configuracoes.json):
WHATSAPP_ATIVO, WHATSAPP_TOKEN, WHATSAPP_GRUPO, WHATSAPP_GRUPO_NOME e WHATSAPP_NUMERO.
"""
import json
import logging
import time
import urllib.error
import urllib.request

import config


class ErroWhatsApp(Exception):
    pass


def pedir(metodo, url, cabecalhos=None, corpo=None, tentativas=2):
    """Pedido HTTP simples para usar no whatsapp_api.py (sem bibliotecas extras).

    `corpo`: dict/list vira JSON; bytes vão como estão. Devolve o JSON da resposta
    (ou {"texto": ...} se não for JSON). Erros viram ErroWhatsApp; em HTTP 429
    (limite de envios) espera e tenta mais uma vez.
    """
    cab = {"Accept": "application/json", "User-Agent": "ConfereSPED"}
    cab.update(cabecalhos or {})
    if isinstance(corpo, (bytes, bytearray)):
        dados = bytes(corpo)
    elif corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        cab.setdefault("Content-Type", "application/json")
    else:
        dados = None
    req = urllib.request.Request(url, data=dados, method=metodo, headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            bruto = r.read() or b"{}"
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", "replace")[:300]
        if e.code == 429 and tentativas > 1:
            espera = min(int(e.headers.get("Retry-After") or 60), 120)
            logging.warning("WhatsApp: limite de envios da API; tentando de novo em %d s", espera)
            time.sleep(espera)
            return pedir(metodo, url, cabecalhos, corpo, tentativas - 1)
        raise ErroWhatsApp(f"HTTP {e.code}: {detalhe}") from None
    except urllib.error.URLError as e:
        raise ErroWhatsApp(f"sem conexão com a API ({e.reason})") from None
    try:
        return json.loads(bruto)
    except ValueError:
        return {"texto": bruto.decode("utf-8", "replace")}


def _api():
    import whatsapp_api
    return whatsapp_api


def lista_grupos_disponivel():
    return bool(getattr(_api(), "LISTA_GRUPOS", False))


def listar_grupos(token):
    return _api().listar_grupos(token)


def enviar_texto(token, para, texto):
    return _api().enviar_texto(token, para, texto)


def numero_e164(txt):
    """'(79) 99999-0000' -> '+5579999990000'. Vazio se não parecer telefone."""
    d = "".join(c for c in str(txt) if c.isdigit())
    if len(d) in (10, 11):                     # DDD + número, sem o 55
        d = "55" + d
    return "+" + d if 12 <= len(d) <= 15 else ""


def destinos():
    """[(descrição, para)] na ordem de tentativa: grupo, depois o número reserva."""
    lista = []
    if config.WHATSAPP_GRUPO.strip():
        lista.append((f"grupo {config.WHATSAPP_GRUPO_NOME or config.WHATSAPP_GRUPO}", config.WHATSAPP_GRUPO.strip()))
    num = numero_e164(getattr(config, "WHATSAPP_NUMERO", ""))
    if num:
        lista.append((f"número reserva {num}", num))
    return lista


def enviar(caminho_pdf, legenda=""):
    """Envia o PDF ao grupo; se falhar (ou não houver grupo), ao número reserva. True se enviou."""
    if not getattr(config, "WHATSAPP_ATIVO", False):
        logging.info("Envio pelo WhatsApp: desligado (o PDF ficou na pasta relatorios).")
        return False
    token = config.WHATSAPP_TOKEN.strip()
    alvos = destinos()
    if not token or not alvos:
        raise ErroWhatsApp("falta a chave da API ou um destino (grupo ou número) — botão WhatsApp na interface")
    logging.info("WhatsApp: enviando o PDF (%s)...", " / ".join(d for d, _p in alvos))
    ultimo_erro = None
    for descricao, para in alvos:
        try:
            _api().enviar_arquivo(token, para, caminho_pdf, legenda)
            logging.info("WhatsApp: PDF enviado para o %s.", descricao)
            return True
        except ErroWhatsApp as e:
            ultimo_erro = e
            logging.warning("WhatsApp: não foi para o %s: %s", descricao, e)
    raise ultimo_erro
