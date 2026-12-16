"""Robô de conferência de entregas de SPED no ReceitanetBX.

Uso:
    python robo.py clientes.xlsx              # roda tudo
    python robo.py clientes.xlsx --ate 1      # só o 1º cliente (teste)
    python robo.py clientes.xlsx --de 51      # do 51º cliente até o fim
    python robo.py clientes.xlsx --simular    # só mostra quem seria consultado
"""
import argparse
import logging
import os
import sys
import time
from datetime import date, datetime

import config
from analise import competencias_entregues, primeira_competencia
from planilha import Relatorio, formatar_cnpj, ler_clientes
from prazos import competencias_devidas, vencimento


def configurar_log(pasta):
    os.makedirs(pasta, exist_ok=True)
    arq = os.path.join(pasta, f"log_{datetime.now():%Y%m%d_%H%M%S}.txt")
    handlers = [logging.FileHandler(arq, encoding="utf-8")]
    if sys.stdout is not None:          # no .exe sem console, stdout é None
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=handlers)
    return arq


def conferir(cliente, consulta, linhas, mensagens, hoje, rel, inicio=None):
    """Avalia uma pesquisa já feita. `inicio` (ano, mes): 1º SPED entregue do cliente;
    competências anteriores a ele não são cobradas (empresa que começou no meio do ano)."""
    rotulo = consulta["rotulo"]
    for celulas in linhas:
        rel.resultado(cliente, rotulo, celulas)          # tudo o que foi lido, para conferência
    entregues, sem_periodo = competencias_entregues(linhas)
    devidas = competencias_devidas(consulta["chave"], config.ANO, hoje)
    if inicio:
        devidas = [c for c in devidas if c >= inicio]
    faltam = [c for c in devidas if c not in entregues]
    a, m = max(inicio or (config.ANO, 1), (config.ANO, 1))
    desde = f"{m:02d}/{a}"                                # 1º mês cobrado
    comecou_depois = (a, m) > (config.ANO, 1)

    obs, faltantes = [], ""
    if sem_periodo:
        # Não acusa nada sem certeza: se alguma linha não foi entendida, pede verificação
        situacao = "Verificar"
        exemplo = " | ".join(str(c) for c in sem_periodo[0])
        obs.append(f"{len(sem_periodo)} linha(s) sem período reconhecido (veja a aba Arquivos encontrados)."
                   f" Exemplo: {exemplo[:200]}")
        logging.warning("  %s: período não reconhecido em %d linha(s). Exemplo: %s",
                        rotulo, len(sem_periodo), exemplo[:300])
    elif not linhas and consulta["chave"] == "EFD_ICMS_IPI" and faltam:
        # Nenhuma EFD ICMS/IPI no ano: empresa só de serviço, sem inscrição estadual, não entrega.
        # O robô não tem como saber se tem IE: pede verificação em vez de acusar Irregular.
        situacao = "Verificar"
        obs.append("nenhuma EFD ICMS/IPI no ano: confira se a empresa tem inscrição estadual "
                   "(sem IE, não precisa entregar)")
    else:
        for comp in faltam:
            rel.irregular(cliente, rotulo, comp, vencimento(consulta["chave"], *comp))
        situacao = "Irregular" if faltam else "Regular"
        faltantes = ", ".join(f"{m:02d}/{a}" for a, m in faltam)
    if comecou_depois and not devidas:
        obs.append(f"nenhum prazo vencido desde {desde}")
    if not linhas:
        obs.append("pesquisa sem resultados: confira manualmente")
    if mensagens:
        obs.append("mensagens: " + " / ".join(mensagens))
    detalhe = "; ".join(obs)
    rel.execucao(cliente, rotulo, situacao, detalhe, faltantes, len(linhas), desde)
    detalhe = f"{len(linhas)} arquivo(s) na pesquisa" + (f"; conferido desde {desde} (1º SPED encontrado)" if comecou_depois else "") \
        + (f"; faltam: {faltantes}" if faltantes else "") + (f"; {detalhe}" if detalhe else "")
    logging.info("  %s: %s (%s)", rotulo, situacao, detalhe)


_SINAIS_ERRO_SERVIDOR = ("houve um erro ao realizar a pesquisa", "nenhum dos servidores respondeu")


def erro_de_servidor(linhas, mensagens):
    """A pesquisa não trouxe nada porque o servidor da Receita falhou (não é "nada entregue")."""
    return not linhas and any(s in m.lower() for m in mensagens for s in _SINAIS_ERRO_SERVIDOR)


def intervalo(total, de=None, ate=None):
    """(primeiro, último) nº de cliente, de 1 a `total`. Vazio = do início / até o fim."""
    de, ate = de or 1, min(ate or total, total)
    if de < 1 or de > total:
        raise ValueError(f"o cliente inicial deve estar entre 1 e {total}")
    if ate < de:
        raise ValueError(f"o cliente final ({ate}) é menor que o inicial ({de})")
    return de, ate


def resumo_planejado(planilha, hoje, de=None, ate=None):
    """Lê a planilha e registra no log quem e quais meses serão conferidos.

    Devolve (clientes_do_intervalo, ignorados, nº_do_primeiro, total_consultável).
    """
    todos, ignorados = ler_clientes(planilha)
    total = len(todos)
    de, ate = intervalo(total, de, ate) if total else (1, 0)
    clientes = todos[de - 1:ate]
    logging.info("Data de referência: %s | Ano conferido: %s", hoje.strftime("%d/%m/%Y"), config.ANO)
    for c in config.CONSULTAS:
        dev = competencias_devidas(c["chave"], config.ANO, hoje)
        datas = [d.replace("{ano}", str(config.ANO)).replace("{hoje}", hoje.strftime("%d/%m/%Y"))
                 for d in (c["data_inicio"], c["data_fim"])]
        logging.info("%s: pesquisa de %s a %s; cobrando %s", c["rotulo"], *datas,
                     ", ".join(f"{m:02d}/{a}" for a, m in dev) or "nenhuma competência vencida")
    logging.info("%d cliente(s) consultável(is) na planilha, %d ignorado(s)", total, len(ignorados))
    if (de, ate) != (1, total):
        logging.info("Nesta execução: clientes %d a %d (%d)", de, ate, len(clientes))
    for n, c in enumerate(clientes, de):
        logging.info("  %d. %s | %s | %s", n, c.nome, formatar_cnpj(c.cnpj), c.regime)
    for nome, motivo in ignorados:
        logging.info("  (ignorado) %s: %s", nome, motivo)
    return clientes, ignorados, de, total


_RN = None


def _receitanet():
    """Uma única conexão com o Access Bridge por processo (a interface pode rodar várias vezes)."""
    global _RN
    if _RN is None:
        from receitanet import Receitanet
        _RN = Receitanet()
    return _RN


def _antes_de_tentar_de_novo(desde):
    """Pausa antes de repetir um passo que falhou. Se o RDP conectou ou desconectou nesse
    meio-tempo (a tela muda de tamanho e se redesenha), espera a tela assentar primeiro."""
    import telas
    time.sleep(5)
    if telas.estado_tela() != desde:
        logging.info("  (o RDP conectou ou desconectou durante este cliente; esperando a tela assentar)")
    telas.esperar_tela_estavel()


def executar(planilha, hoje, de=None, ate=None, parar=None, cancelar=None, entre_clientes=None):
    """Roda a conferência. `parar` e `cancelar` são threading.Event opcionais.

    parar: termina a consulta atual e para, guardando o que já foi conferido.
    cancelar: para na hora e descarta o relatório desta execução (não salva nada).
    Retorna o caminho do relatório gerado (None se cancelada).
    """
    from receitanet import Cancelado, ErroLogin, ErroReceitanet
    import telas

    clientes, ignorados, primeiro, total = resumo_planejado(planilha, hoje, de, ate)
    os.makedirs(config.PASTA_RELATORIOS, exist_ok=True)
    ultimo = primeiro + len(clientes) - 1
    parte = f"_clientes_{primeiro}-{ultimo}" if (primeiro, ultimo) != (1, total) else ""
    saida = os.path.join(config.PASTA_RELATORIOS,
                         f"SPED_irregulares_{hoje:%Y%m%d}_{datetime.now():%H%M%S}{parte}.xlsx")
    rel = Relatorio(saida)
    if primeiro == 1:                      # em execuções por partes, só a 1ª lista os ignorados
        for nome, motivo in ignorados:
            rel.ignorado(nome, motivo)
    rel.salvar()

    def interrompido():
        if parar is not None and parar.is_set():
            logging.warning("Parada solicitada. O que já foi conferido está salvo.")
            return True
        return False

    rn = _receitanet()
    rn.cancelar = cancelar
    cancelada = parcial = False
    falhas_seguidas = 0                    # erros de login que não são "Sem acesso"
    try:
        for i, cli in enumerate(clientes, primeiro):
            if cancelar is not None and cancelar.is_set():
                raise Cancelado()
            if interrompido():
                logging.warning("Para continuar depois, comece do cliente nº %d.", i)
                parcial = True
                break
            if entre_clientes is not None:          # ex.: fechar o RDP pedido pelo Ctrl+Shift+F11
                entre_clientes()
            logging.info("[%d/%d] %s (%s)", i, total, cli.nome, formatar_cnpj(cli.cnpj))
            t0 = datetime.now()
            tela0 = telas.estado_tela()            # para notar o RDP conectando no meio do cliente
            if hasattr(rn, "zerar_tempos"):
                rn.zerar_tempos()
            rn.garantir_aberto()           # se o ReceitanetBX foi fechado, abre de novo
            try:
                try:
                    rn.fazer_login(cli.cnpj)
                except ErroLogin:
                    raise                  # recusa da Receita (ex.: sem procuração): não adianta repetir
                except Exception as e1:
                    # Falha passageira na leitura da tela (comum logo depois de abrir o ReceitanetBX,
                    # "Failed to get current accessible value"): espera e tenta o login mais uma vez.
                    logging.warning("  Falha no login (%s); tentando de novo em 5 s...", e1)
                    _antes_de_tentar_de_novo(tela0)
                    rn.garantir_aberto()
                    rn.fazer_login(cli.cnpj)
            except Exception as e:
                situacao = "Sem acesso" if isinstance(e, ErroLogin) else "Erro no login"
                logging.error("  %s: %s", situacao, e)
                rel.execucao(cli, "-", situacao, str(e))
                rel.salvar()
                _diagnostico(rn, cli)
                falhas_seguidas = 0 if isinstance(e, ErroLogin) else falhas_seguidas + 1
                if falhas_seguidas >= 3:
                    logging.error("3 erros de login seguidos: o ReceitanetBX parece fechado ou travado. "
                                  "Conferência interrompida; feche o ReceitanetBX e inicie de novo "
                                  "a partir do cliente nº %d.", i - 2)
                    break
                continue
            falhas_seguidas = 0
            completo, feitas = True, []
            for consulta in config.CONSULTAS:
                if interrompido():
                    completo = False
                    break
                try:
                    try:
                        linhas, mensagens = rn.consultar(consulta, hoje, cli.cnpj)
                    except ErroReceitanet:
                        raise              # erro "de verdade" (ex.: resultado de outro CNPJ): não repete
                    except Exception as e1:
                        # mesma ideia do login: uma falha de leitura da tela não condena a consulta
                        logging.warning("  %s: falha (%s); tentando de novo em 5 s...", consulta["rotulo"], e1)
                        _antes_de_tentar_de_novo(tela0)
                        linhas, mensagens = rn.consultar(consulta, hoje, cli.cnpj)
                    tentativas = 1
                    for espera in config.ESPERAS_SERVIDOR:
                        if not erro_de_servidor(linhas, mensagens) or (parar is not None and parar.is_set()):
                            break
                        logging.warning("  %s: o servidor da Receita não respondeu; pesquisando de novo em %d s...",
                                        consulta["rotulo"], espera)
                        for _s in range(espera):
                            if (parar is not None and parar.is_set()) or (cancelar is not None and cancelar.is_set()):
                                break
                            time.sleep(1)
                        linhas, mensagens = rn.consultar(consulta, hoje, cli.cnpj)
                        tentativas += 1
                    if erro_de_servidor(linhas, mensagens):
                        # Não vira "Irregular": a Receita não respondeu, não dá para saber o que foi entregue
                        motivo = f"servidor da Receita não respondeu ({tentativas} tentativa(s)): {mensagens[-1]}"
                        logging.error("  %s: Erro na consulta (%s)", consulta["rotulo"], motivo)
                        rel.execucao(cli, consulta["rotulo"], "Erro na consulta", motivo)
                    else:
                        feitas.append((consulta, linhas, mensagens))
                except Exception as e:
                    logging.exception("  Erro em %s", consulta["rotulo"])
                    rel.execucao(cli, consulta["rotulo"], "Erro na consulta", str(e))
                    _diagnostico(rn, cli)
                rel.salvar()
            # Início do cliente = 1º SPED entregue (o mais antigo entre os sistemas consultados)
            inicio = primeira_competencia(*(linhas for _c, linhas, _m in feitas))
            for consulta, linhas, mensagens in feitas:
                conferir(cli, consulta, linhas, mensagens, hoje, rel, inicio)
            rel.salvar()
            logging.info("  (cliente conferido em %d s: %s)", (datetime.now() - t0).total_seconds(),
                         rn.resumo_tempos() if hasattr(rn, "resumo_tempos") else "")
            if not completo:
                logging.warning("Para continuar depois, comece do cliente nº %d (ficou pela metade).", i)
                parcial = True
                break
    except Cancelado:
        cancelada = True
    except KeyboardInterrupt:
        logging.warning("Interrompido pelo usuário. O que já foi conferido está salvo.")
    finally:
        rn.cancelar = None
        if cancelada:
            try:
                os.remove(saida)
            except OSError:
                pass
            logging.warning("Conferência interrompida sem salvar: o relatório desta execução foi descartado.")
        else:
            rel.salvar()
            logging.info("Relatório: %s", os.path.abspath(saida))
            _pdf_e_whatsapp(rel, saida, hoje, primeiro, ultimo, total, parcial)
    return None if cancelada else saida


def _sistema_curto(rotulo):
    return "Fiscal" if "fiscal" in rotulo.lower() else "Contribuições" if "contrib" in rotulo.lower() else rotulo


def _e(lista):
    return " e ".join([", ".join(lista[:-1]), lista[-1]] if len(lista) > 2 else lista)


def itens_pdf(rel):
    """Uma linha por empresa com tudo que não está regular, a partir de "Todas as consultas".

    Devolve (itens ordenados por gravidade, nº de empresas 100% regulares, nº de empresas).
    """
    empresas = {}
    for r in rel.exec.iter_rows(min_row=2, values_only=True):
        nome, cnpj, _reg, sistema, situacao = (r + (None,) * 5)[:5]
        if not nome:
            continue
        motivo = str(r[8] or "") if len(r) > 8 else ""
        empresas.setdefault((nome, cnpj or ""), []).append((sistema or "-", situacao or "", motivo))

    ordem = {"irregular": 0, "sem_acesso": 1, "erro": 2, "verificar": 3, "ignorado": 4}
    itens, regulares = [], 0
    for (nome, cnpj), linhas in empresas.items():
        por_situacao = {}
        cnpj_invalido = next((m.split(": ", 1)[-1] for _s, sit, m in linhas
                              if sit == "Ignorado" and m.startswith("CNPJ inválido")), None)
        for sistema, situacao, _m in linhas:
            por_situacao.setdefault(situacao, []).append(_sistema_curto(sistema))
        partes, niveis = [], []
        if "Sem acesso" in por_situacao:
            partes.append("Sem acesso (procuração ou perfil)")
            niveis.append("sem_acesso")
        if "Erro no login" in por_situacao:
            partes.append("Erro no login")
            niveis.append("erro")
        if "Ignorado" in por_situacao and cnpj_invalido:
            partes.append(f"CNPJ inválido na planilha ({cnpj_invalido}): não consultado")
            niveis.append("verificar")
        elif "Ignorado" in por_situacao:
            partes.append("Não consultado (inativo)")
            niveis.append("ignorado")
        if "Irregular" in por_situacao:
            s = por_situacao["Irregular"]
            partes.append(f"{_e(s)} irregular" + ("es" if len(s) > 1 else ""))
            niveis.append("irregular")
        if "Erro na consulta" in por_situacao:
            partes.append(f"Erro na consulta: {_e(por_situacao['Erro na consulta'])}")
            niveis.append("erro")
        if "Verificar" in por_situacao:
            partes.append(f"Verificar: {_e(por_situacao['Verificar'])}")
            niveis.append("verificar")
        outros = [s for s in por_situacao if s not in ("Regular", "Sem acesso", "Erro no login", "Ignorado",
                                                        "Irregular", "Erro na consulta", "Verificar")]
        for s in outros:                                  # qualquer situação nova não fica de fora
            partes.append(f"{s}: {_e(por_situacao[s])}")
            niveis.append("verificar")
        if not partes:
            regulares += 1
            continue
        itens.append({"nome": nome, "cnpj": cnpj, "situacao": " · ".join(partes),
                      "nivel": min(niveis, key=ordem.get)})
    itens.sort(key=lambda it: ordem[it["nivel"]])          # estável: mantém a ordem da planilha
    consultados = sum(1 for ls in empresas.values() if not all(s == "Ignorado" for _x, s, _m in ls))
    return itens, regulares, consultados


def _pdf_e_whatsapp(rel, saida, hoje, primeiro, ultimo, total, parcial):
    """PDF das pendências, ao lado da planilha; depois envia (se configurado)."""
    import pdf_irregulares
    import whatsapp
    try:
        itens, regulares, consultados = itens_pdf(rel)
        pdf = pdf_irregulares.gerar(os.path.splitext(saida)[0] + ".pdf", itens, {
            "empresa": config.NOME_ESCRITORIO, "ano": config.ANO,
            "referencia": hoje.strftime("%d/%m/%Y"),
            "intervalo": f"Clientes {primeiro} a {ultimo} de {total}" if (primeiro, ultimo) != (1, total) else "",
            "alerta": ("Conferência interrompida antes do fim: este relatório é PARCIAL. "
                       "Continue de onde parou para completar.") if parcial else "",
            "planilha": os.path.basename(saida), "regulares": regulares, "consultados": consultados,
            "creditos": getattr(config, "CREDITOS_PDF", "")})
        logging.info("PDF das pendências: %s", os.path.abspath(pdf))
    except Exception as e:
        logging.exception("Não consegui gerar o PDF das pendências: %s", e)
        return
    try:
        n_irr = sum(1 for it in itens if it["nivel"] == "irregular")
        legenda = (f"📊 *Conferência de SPED {config.ANO}* — {config.NOME_ESCRITORIO}\n"
                   f"Referência: {hoje:%d/%m/%Y}"
                   + (f" · clientes {primeiro} a {ultimo} de {total}" if (primeiro, ultimo) != (1, total) else "")
                   + (" · *PARCIAL*" if parcial else "") + "\n"
                   f"✅ Em dia: {regulares}   ❌ Irregulares: {n_irr}   ⚠️ Outras pendências: {len(itens) - n_irr}\n"
                   f"Detalhes na planilha {os.path.basename(saida)} (pasta relatorios).")
        whatsapp.enviar(pdf, legenda)
    except Exception as e:
        logging.error("Não consegui enviar o PDF pelo WhatsApp: %s (o PDF ficou na pasta saida)", e)


def testar_conexao():
    """Abre o ReceitanetBX pelo robô (se preciso) e grava a árvore de elementos da tela."""
    os.makedirs(config.PASTA_SAIDA, exist_ok=True)
    destino = os.path.join(config.PASTA_SAIDA, f"arvore_{datetime.now():%Y%m%d_%H%M%S}.txt")
    rn = _receitanet()
    rn.janela_frente()
    logging.info("Janelas do ReceitanetBX visíveis pelo Access Bridge: %d", len(rn.janelas()))
    rn.despejar_arvore(destino)
    logging.info("Árvore da tela gravada em %s", destino)
    return destino


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("planilha", nargs="?")
    ap.add_argument("--de", type=int, help="nº do primeiro cliente a consultar (padrão: 1)")
    ap.add_argument("--ate", type=int, help="nº do último cliente a consultar (padrão: o último)")
    ap.add_argument("--simular", action="store_true", help="não abre o ReceitanetBX")
    ap.add_argument("--hoje", help="data de referência dd/mm/aaaa (padrão: hoje)")
    args = ap.parse_args()

    configurar_log(config.PASTA_SAIDA)
    hoje = datetime.strptime(args.hoje, "%d/%m/%Y").date() if args.hoje else date.today()

    if os.name == "nt":
        import ponte
        ponte.ligar_dpi()
    if not args.planilha:
        ap.error("informe a planilha de clientes")
    elif args.simular:
        resumo_planejado(args.planilha, hoje, args.de, args.ate)
    else:
        executar(args.planilha, hoje, args.de, args.ate)


def _diagnostico(rn, cli):
    try:
        caminho = os.path.join(config.PASTA_SAIDA, f"diagnostico_{cli.cnpj}_{datetime.now():%H%M%S}.txt")
        rn.despejar_arvore(caminho)
        logging.info("  Diagnóstico da tela salvo em %s", caminho)
    except Exception as e:
        logging.warning("  Não consegui salvar o diagnóstico: %s", e)


if __name__ == "__main__":
    main()
