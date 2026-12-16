"""Gera a versão portátil (pasta com .exe) do robô. Rode UMA vez, no Windows.

    python build.py

Precisa de: Python 3.11 ou mais novo, 64 bits, e internet no primeiro build.
As bibliotecas vêm de vendor\\wheels (se existir) ou do PyPI. O Java 11 completo (que
abre o ReceitanetBX com acessibilidade) é baixado de api.adoptium.net uma única vez e
guardado em vendor\\jre.
Resultado: dist\\ConfereSPED\\ e ConfereSPED_portatil.zip. Essa pasta roda
em qualquer Windows 64 bits sem instalar Python, bibliotecas ou Java.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(AQUI, ".venv-build")
VENDOR = os.path.join(AQUI, "vendor")
NOME = "ConfereSPED"
JRE = os.path.join(VENDOR, "jre")
URL_JRE = "https://api.adoptium.net/v3/binary/latest/11/ga/windows/x64/jre/hotspot/normal/eclipse"


def passo(msg):
    print(f"\n=== {msg}", flush=True)


def rodar(*cmd):
    print(">", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=AQUI)


def checar_python():
    if os.name != "nt":
        sys.exit("O pacote precisa ser gerado no Windows.")
    if struct.calcsize("P") != 8 or sys.version_info < (3, 11):
        sys.exit(f"Use Python 3.11+ de 64 bits (este é {sys.version.split()[0]}, "
                 f"{struct.calcsize('P') * 8} bits).")


def preparar_venv():
    passo("Ambiente de build e dependências")
    py = os.path.join(VENV, "Scripts", "python.exe")
    if not os.path.exists(py):
        rodar(sys.executable, "-m", "venv", VENV)
    rodas = os.path.join(VENDOR, "wheels")
    try:
        # 1º: pacotes que já vêm no projeto (não precisa de internet)
        rodar(py, "-m", "pip", "install", "--no-index", "--find-links", rodas,
              "-r", "requirements.txt", "pyinstaller")
    except subprocess.CalledProcessError:
        print("Pacotes locais não serviram para este Python; tentando pela internet...")
        rodar(py, "-m", "pip", "install", "-r", "requirements.txt", "pyinstaller")
    # Esta biblioteca trava pywin32<=311, que não existe para Python 3.13+; ela funciona com a 312
    try:
        rodar(py, "-m", "pip", "install", "--no-deps", "--no-index", "--find-links", rodas,
              "-r", "requirements-nodeps.txt")
    except subprocess.CalledProcessError:
        rodar(py, "-m", "pip", "install", "--no-deps", "-r", "requirements-nodeps.txt")
    return py


def _jre_valido(pasta):
    bin_ = os.path.join(pasta, "bin")
    return (os.path.exists(os.path.join(bin_, "javaw.exe"))
            and any(n.lower() == "windowsaccessbridge-64.dll" for n in os.listdir(bin_)))


def _raiz_jre(pasta):
    """Pasta que contém bin\\javaw.exe (o zip da Adoptium tem uma subpasta)."""
    for raiz, _dirs, arqs in os.walk(pasta):
        if "javaw.exe" in arqs and os.path.basename(raiz).lower() == "bin":
            return os.path.dirname(raiz)
    return None


def obter_jre():
    passo("Java 11 completo (com Access Bridge)")
    if os.path.isdir(JRE) and _jre_valido(JRE):
        print("Usando", JRE)
        return
    print("Baixando o Java 11 (api.adoptium.net)...", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        arq = os.path.join(tmp, "jre.zip")
        req = urllib.request.Request(URL_JRE, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        try:
            with urllib.request.urlopen(req, timeout=300) as resp, open(arq, "wb") as dst:
                shutil.copyfileobj(resp, dst)
        except OSError as e:
            sys.exit(f"Não consegui baixar o Java ({e}). Baixe pelo navegador o JRE 11 x64 .zip em "
                     "adoptium.net, extraia em vendor\\jre e rode o build de novo.")
        with zipfile.ZipFile(arq) as z:
            z.extractall(tmp)
        raiz = _raiz_jre(tmp)
        if not raiz or not _jre_valido(raiz):
            sys.exit("O Java baixado não tem o Access Bridge.")
        shutil.copytree(raiz, JRE, dirs_exist_ok=True)
    print("Guardado em", JRE)


def _processos_na_pasta(pasta):
    """Programas rodando a partir da pasta (ConfereSPED.exe, javaw.exe do jre do robô)."""
    import ctypes
    from ctypes import wintypes
    psapi, k32 = ctypes.windll.psapi, ctypes.windll.kernel32
    pids = (wintypes.DWORD * 4096)()
    usado = wintypes.DWORD()
    psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(usado))
    alvo = os.path.normcase(os.path.abspath(pasta)) + os.sep
    achados = []
    for pid in pids[:usado.value // ctypes.sizeof(wintypes.DWORD)]:
        h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                if os.path.normcase(buf.value).startswith(alvo):
                    achados.append(f"{os.path.basename(buf.value)} (PID {pid})")
        finally:
            k32.CloseHandle(h)
    return achados


def _esperar_usuario(motivo):
    print("\n" + "!" * 70 + f"\nATENÇÃO: {motivo}\n" + "!" * 70)
    resp = input("Feche o que está aberto e pressione ENTER para tentar de novo (ou digite S para sair): ")
    if resp.strip().lower() == "s":
        sys.exit("Build cancelado.")


# O que o usuário gerou dentro da pasta do programa e NÃO pode sumir num build novo
GUARDAR = ("configuracoes.json", "relatorios", "saida")
GUARDA = os.path.join(AQUI, "_guardado_entre_builds")


def _guardar_dados(antiga):
    """Tira relatórios, logs e configurações (chave do WhatsApp etc.) da versão antiga."""
    for item in GUARDAR:
        origem, alvo = os.path.join(antiga, item), os.path.join(GUARDA, item)
        if not os.path.exists(origem):
            continue
        os.makedirs(GUARDA, exist_ok=True)
        if os.path.isdir(origem) and os.path.isdir(alvo):       # sobrou de um build que falhou: junta
            shutil.copytree(origem, alvo, dirs_exist_ok=True)
            shutil.rmtree(origem)
        else:
            shutil.move(origem, alvo)


def devolver_dados(destino):
    """Põe relatórios, logs e configurações de volta na pasta nova."""
    if not os.path.isdir(GUARDA):
        return
    for item in GUARDAR:
        origem, alvo = os.path.join(GUARDA, item), os.path.join(destino, item)
        if os.path.isdir(origem):
            shutil.copytree(origem, alvo, dirs_exist_ok=True)
        elif os.path.isfile(origem):
            shutil.copy2(origem, alvo)
    shutil.rmtree(GUARDA)
    print("Relatórios, logs e configurações da versão anterior foram mantidos.")


def liberar_dist():
    """Garante que a versão anterior em dist\\ pode ser substituída; senão, avisa e espera."""
    antiga = os.path.join(AQUI, "dist", NOME)
    while os.path.isdir(antiga):
        abertos = _processos_na_pasta(antiga)
        if abertos:
            _esperar_usuario("o robô está aberto e o build não pode substituí-lo:\n  - "
                             + "\n  - ".join(abertos)
                             + "\n(o javaw.exe é o ReceitanetBX aberto pelo robô)")
            continue
        try:
            _guardar_dados(antiga)
            shutil.rmtree(antiga)
        except OSError as e:
            arq = getattr(e, "filename", "") or str(e)
            dica = ("um relatório aberto no Excel" if any(os.sep + p + os.sep in str(arq)
                                                          for p in ("saida", "relatorios"))
                    else "uma janela do Explorer nessa pasta, o antivírus ou o OneDrive")
            _esperar_usuario(f"não consegui apagar a versão anterior: o arquivo\n  {arq}\n"
                             f"está em uso (provavelmente {dica}).")


def gerar_exe(py):
    passo("Gerando o executável (PyInstaller)")
    liberar_dist()
    distpath = os.path.join(AQUI, "dist")
    rodar(py, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
          "--name", NOME, "--distpath", distpath,
          "--icon", os.path.join(AQUI, "assets", "icone.ico"),
          "--hidden-import", "receitanet",
          "--hidden-import", "pdf_irregulares", "--hidden-import", "whatsapp", "--hidden-import", "whatsapp_api", "--hidden-import", "telas",
          "--collect-submodules", "JABWrapper",
          "--collect-submodules", "simulacao",
          "--hidden-import", "pynput.keyboard._win32",
          "--hidden-import", "pynput.mouse._win32",
          "gui.py")
    destino = os.path.join(distpath, NOME)
    shutil.copy2(os.path.join(AQUI, "README.md"), destino)
    shutil.copy2(os.path.join(AQUI, "LICENSE"), destino)
    shutil.copytree(os.path.join(AQUI, "assets"), os.path.join(destino, "assets"), dirs_exist_ok=True)
    shutil.copytree(JRE, os.path.join(destino, "jre"), dirs_exist_ok=True)
    os.makedirs(os.path.join(destino, "saida"), exist_ok=True)
    os.makedirs(os.path.join(destino, "relatorios"), exist_ok=True)
    return destino


def autotestar(destino):
    passo("Autoteste do executável")
    exe = os.path.join(destino, f"{NOME}.exe")
    r = subprocess.run([exe, "--autoteste"], cwd=destino)
    relatorio = os.path.join(destino, "autoteste.txt")
    if os.path.exists(relatorio):
        with open(relatorio, encoding="utf-8") as f:
            print(f.read())
        os.remove(relatorio)
    if r.returncode != 0:
        sys.exit("Autoteste falhou. Mande a saída acima para ajuste.")


def zipar(destino):
    passo("Compactando")
    base = os.path.join(AQUI, f"{NOME}_portatil")
    arq = shutil.make_archive(base, "zip", os.path.dirname(destino), NOME)
    print("Pronto:", arq)


def main():
    os.chdir(AQUI)
    checar_python()
    py = preparar_venv()
    obter_jre()
    destino = None
    try:
        destino = gerar_exe(py)
        autotestar(destino)
        zipar(destino)              # o .zip sai limpo: sem chave do WhatsApp nem relatórios
    finally:
        if destino and os.path.isdir(destino):
            devolver_dados(destino)
        elif os.path.isdir(GUARDA):
            print(f"\nATENÇÃO: relatórios e configurações da versão anterior estão guardados em\n  {GUARDA}\n"
                  "e voltam sozinhos no próximo build que terminar.")
    print(f"\nVersão nova em: {destino}\nAbra {NOME}.exe dessa pasta (ou copie a pasta/o .zip para outro PC).")


if __name__ == "__main__":
    main()
