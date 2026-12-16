"""Abre o ReceitanetBX com o Java completo que vem no pacote do robô.

O Java que vem com o ReceitanetBX não tem o módulo de acessibilidade, então
o robô usa um Java 11 próprio e liga o Access Bridge SÓ nesta execução,
por propriedade de linha de comando. Nada é gravado no perfil do usuário e a
instalação da Receita não é alterada.
"""
import glob
import logging
import os
import re
import subprocess
import time
import zipfile

import config

log = logging.getLogger("lancador")

CLASSE_PADRAO = "br.gov.serpro.receitanetbx.gui.Aplicacao"
PROP_BRIDGE = "-Djavax.accessibility.assistive_technologies=com.sun.java.accessibility.AccessBridge"


class ErroLancador(Exception):
    pass


def pasta_receitanet():
    candidatos = [config.PASTA_RECEITANET] if config.PASTA_RECEITANET else []
    for raiz in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), r"C:\Arquivos de Programas RFB"):
        if raiz:
            candidatos += glob.glob(os.path.join(raiz, "*RFB*", "Receitanet BX"))
            candidatos.append(os.path.join(raiz, "Receitanet BX"))
    for c in candidatos:
        if c and glob.glob(os.path.join(c, "receitanetbx-gui-*.jar")):
            return c
    raise ErroLancador("Instalação do ReceitanetBX não encontrada. Informe a pasta em PASTA_RECEITANET no config.py.")


def _versao(nome):
    return tuple(int(n) for n in re.findall(r"\d+", nome))


def jar_e_classe(pasta):
    """O .jar principal (maior versão) e a classe Main-Class do manifesto."""
    jars = glob.glob(os.path.join(pasta, "receitanetbx-gui-*.jar"))
    jar = max(jars, key=lambda j: _versao(os.path.basename(j)))
    classe = CLASSE_PADRAO
    try:
        with zipfile.ZipFile(jar) as z:
            manifesto = z.read("META-INF/MANIFEST.MF").decode("utf-8", "replace")
        m = re.search(r"^Main-Class:\s*(\S+)", manifesto, re.MULTILINE)
        if m:
            classe = m.group(1)
    except (KeyError, zipfile.BadZipFile, OSError):
        pass
    return os.path.basename(jar), classe


def pasta_jre():
    """Java completo do pacote (jre\\) ou do código-fonte (vendor\\jre\\)."""
    for base in (os.environ.get("RECEITANET_JRE"), os.path.join(config.BASE_DIR, "jre"),
                 os.path.join(config.BASE_DIR, "vendor", "jre")):
        if base and os.path.exists(os.path.join(base, "bin", "javaw.exe")):
            return base
    raise ErroLancador("Java do robô não encontrado (pasta jre). Gere o pacote de novo com o build.bat.")


def _processos_java():
    """[(pid, caminho)] de processos javaw/java em execução."""
    import ponte
    vistos = {}
    for _h, _t, _d, pid in ponte.janelas_visiveis():
        if pid not in vistos:
            vistos[pid] = ponte.caminho_processo(pid)
    return [(pid, c) for pid, c in vistos.items() if os.path.basename(c).lower() in ("javaw.exe", "java.exe")]


def situacao():
    """'robo' se já está aberto pelo robô, 'normal' se aberto pelo atalho, None se fechado."""
    jre = os.path.normcase(pasta_jre())
    rfb = os.path.normcase(pasta_receitanet())
    estado = None
    for _pid, caminho in _processos_java():
        c = os.path.normcase(caminho)
        if c.startswith(jre):
            return "robo"
        if c.startswith(rfb):
            estado = "normal"
    return estado


def abrir(espera=90):
    """Abre o ReceitanetBX pelo Java do robô (se ainda não estiver aberto).

    Devolve True se precisou abrir, False se já estava aberto.
    """
    estado = situacao()
    if estado == "robo":
        return False
    if estado == "normal":
        raise ErroLancador("O ReceitanetBX está aberto pelo atalho normal. Feche-o: o robô precisa "
                           "abri-lo com o Java próprio (os dois não podem rodar juntos).")
    pasta = pasta_receitanet()
    jar, classe = jar_e_classe(pasta)
    javaw = os.path.join(pasta_jre(), "bin", "javaw.exe")
    cmd = [javaw, "-Xms128m", "-Xmx1024m", PROP_BRIDGE, "-classpath", jar, classe]
    log.info("Abrindo o ReceitanetBX (%s, %s)", jar, classe)
    subprocess.Popen(cmd, cwd=pasta, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    fim = time.time() + espera
    while time.time() < fim:
        time.sleep(2)
        if situacao() == "robo":
            time.sleep(3)          # deixa a primeira janela terminar de desenhar
            return True
    raise ErroLancador("O ReceitanetBX não abriu em %d segundos." % espera)
