"""Exemplo pronto de whatsapp_api.py para a WasenderAPI (https://wasenderapi.com).

Para usar: copie este arquivo por cima do whatsapp_api.py (na pasta principal).
Na interface, a chave é a API Key da sessão (WasenderAPI → sua sessão → API Key).

Como a WasenderAPI funciona:
  1. POST /api/upload com o PDF -> devolve "publicUrl" (válido por 24 h)
  2. POST /api/send-message com to=<grupo@g.us ou +55...>, text, documentUrl, fileName
"""
import os

from whatsapp import ErroWhatsApp, pedir

LISTA_GRUPOS = True
BASE = "https://www.wasenderapi.com/api"
_links = {}                   # PDF já enviado -> link (sobe uma vez para grupo e número)


def _wasender(metodo, caminho, token, corpo=None, tipo="application/json"):
    resp = pedir(metodo, BASE + caminho, {"Authorization": f"Bearer {token}", "Content-Type": tipo}, corpo)
    if isinstance(resp, dict) and resp.get("success") is False:
        raise ErroWhatsApp(resp.get("message") or str(resp)[:300])
    return resp


def enviar_texto(token, para, texto):
    _wasender("POST", "/send-message", token, {"to": para, "text": texto})


def enviar_arquivo(token, para, caminho, legenda):
    chave = (caminho, os.path.getmtime(caminho))
    if chave not in _links:
        with open(caminho, "rb") as f:
            resp = _wasender("POST", "/upload", token, f.read(), tipo="application/pdf")
        url = resp.get("publicUrl") or (resp.get("data") or {}).get("publicUrl")
        if not url:
            raise ErroWhatsApp(f"o upload não devolveu o link do arquivo: {str(resp)[:200]}")
        _links[chave] = url
    _wasender("POST", "/send-message", token, {"to": para, "text": legenda, "documentUrl": _links[chave],
                                               "fileName": os.path.basename(caminho)})


def _grupos_em(obj):
    """[(nome, id)] em qualquer lugar da resposta (o id é o campo que termina em @g.us)."""
    if isinstance(obj, dict):
        gid = next((v for v in obj.values() if isinstance(v, str) and v.endswith("@g.us")), None)
        if gid:
            nome = next((obj[c] for c in ("name", "subject", "groupName", "title") if obj.get(c)), "(sem nome)")
            return [(str(nome), gid)]
        return [g for v in obj.values() for g in _grupos_em(v)]
    if isinstance(obj, list):
        return [g for x in obj for g in _grupos_em(x)]
    return []


def listar_grupos(token):
    grupos, vistos = [], set()
    for pagina in range(1, 51):            # pede páginas até não vir grupo novo
        novos = [g for g in _grupos_em(_wasender("GET", f"/groups?page={pagina}&limit=100", token))
                 if g[1] not in vistos]
        if not novos:
            break
        vistos.update(g[1] for g in novos)
        grupos += novos
    return grupos
