<p align="center"><img src="docs/banner.png" alt="ConfereSPED — conferência automática de SPED no ReceitanetBX"></p>

<p align="center">
  <img alt="Licença MIT" src="https://img.shields.io/badge/licen%C3%A7a-MIT-green">
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="Java Access Bridge" src="https://img.shields.io/badge/Java-Access%20Bridge-E76F00?logo=openjdk&logoColor=white">
  <img alt="Simulação 79/79" src="https://img.shields.io/badge/simula%C3%A7%C3%A3o-79%2F79-brightgreen">
</p>

<p align="center">
  <b>Robô que confere, cliente por cliente, se a EFD ICMS/IPI e a EFD-Contribuições foram
  transmitidas à Receita Federal — e entrega planilha, PDF de pendências e aviso no WhatsApp.</b>
</p>

> [!WARNING]
> **Uso por sua conta e risco.** Este software é fornecido "como está", sem garantia de nenhum tipo.
> O autor **não se responsabiliza** por resultados, decisões, multas, prejuízos ou qualquer dano
> decorrente do uso. Leia a [isenção de responsabilidade](#isenção-de-responsabilidade).

## Sumário

- [O problema](#o-problema)
- [Funcionalidades](#funcionalidades)
- [Como funciona](#como-funciona)
- [Destaques técnicos](#destaques-técnicos)
- [Requisitos](#requisitos)
- [Instalação e build](#instalação-e-build)
- [Como usar](#como-usar)
- [Testes: o ReceitanetBX simulado](#testes-o-receitanetbx-simulado)
- [WhatsApp: você define a API](#whatsapp-você-define-a-api)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Limitações](#limitações)
- [Isenção de responsabilidade](#isenção-de-responsabilidade)
- [Licença](#licença) · [Autor](#autor)

---

## O problema

Todo mês, escritórios de contabilidade precisam confirmar que os SPEDs de cada cliente chegaram à
Receita. No **ReceitanetBX** isso é manual: trocar de perfil para cada CNPJ, escolher o sistema,
preencher datas, pesquisar, ler a tabela e anotar quais meses faltam — repetido para dezenas de
empresas e dois SPEDs por empresa.

O **ConfereSPED** faz esse trabalho sozinho (~30 s por cliente) e entrega só o que precisa de
atenção.

![Tela principal do ConfereSPED durante uma conferência](docs/tela_principal.png)

## Funcionalidades

**Conferência**
- Lê a planilha de clientes e consulta só os de **Lucro Real / Presumido** ativos.
- Entra como **procurador** de cada CNPJ com o certificado do escritório e pesquisa a
  **EFD ICMS/IPI** e a **EFD-Contribuições**.
- Compara os meses entregues com os **prazos legais** e só cobra o que **já venceu**:
  EFD ICMS/IPI até o dia 25 do mês seguinte; EFD-Contribuições até o 10º dia útil do 2º mês
  seguinte, com feriados nacionais (inclusive Carnaval, Sexta-feira Santa e Corpus Christi) calculados para
  qualquer ano.
- Não cobra meses anteriores ao **primeiro SPED** da empresa (empresa aberta no meio do ano).

**Sem falsos positivos**
- **CNPJ com dígito verificador errado** não é consultado (o ReceitanetBX trava com ele) e sai
  como "CNPJ inválido na planilha".
- Empresa **sem nenhuma EFD ICMS/IPI no ano** sai como **Verificar**, não Irregular: empresa só de
  serviço, sem inscrição estadual, não entrega esse SPED.
- **Servidor da Receita fora do ar** ("Nenhum dos servidores respondeu"): pesquisa de novo após
  20 s e 60 s; se persistir, marca **Erro na consulta**, nunca Irregular.
- **Falha passageira na leitura da tela** não derruba o cliente: o robô tolera o elemento que
  falhou ou repete o login/consulta uma vez.

**Relatórios**
- **Planilha** com abas *Irregulares*, *Todas as consultas* e *Arquivos encontrados*.
- **PDF de pendências**: uma linha por empresa que precisa de atenção, com etiquetas coloridas.
- **WhatsApp** (opcional): o PDF vai para um grupo, com número reserva se o grupo falhar.

| Relatório em PDF | Mini-painel durante a conferência |
|:---:|:---:|
| ![PDF de pendências](docs/relatorio_pdf.png) | ![Mini-painel sempre visível](docs/mini_painel.png) |

**Operação**
- Painel ao vivo (progresso, cliente atual, irregulares, tempo restante) e **mini-painel** sempre
  por cima, que deixa o clique passar para o ReceitanetBX.
- Conferência por partes (*do cliente nº / até o nº*), com indicação de onde continuar.
- **F12** para e salva; **Ctrl+Shift+F12** apertado duas vezes para sem salvar (o primeiro aperto só pede confirmação).
- **Roda numa VM por Área de Trabalho Remota** sem bloquear a tela: o botão
  *Iniciar e desconectar RDP* e o atalho **Ctrl+Shift+F11** fecham o RDP mantendo a sessão ativa.

## Como funciona

```mermaid
flowchart LR
    A[Planilha de clientes] --> B{Lucro Real/Presumido,<br/>ativo e CNPJ válido?}
    B -- não --> I[Ignorado]
    B -- sim --> C[Login como procurador<br/>no ReceitanetBX]
    C --> D[Pesquisa EFD ICMS/IPI<br/>e EFD-Contribuições]
    D --> E{Servidor respondeu?}
    E -- não --> D
    E -- sim --> F[Meses entregues x<br/>prazos vencidos]
    F --> G[Planilha + PDF]
    G --> H[WhatsApp]
```

O robô não usa coordenadas fixas de tela. Ele abre o ReceitanetBX com um Java próprio que traz a
**Java Access Bridge** e lê a interface como uma árvore de elementos (botões, listas, tabelas, com
nome e tipo), do mesmo jeito que um leitor de tela faz:

```mermaid
flowchart TB
    GUI["gui.py<br/>interface tkinter"] --> ROBO["robo.py<br/>orquestração"]
    ROBO --> RN["receitanet.py<br/>automação do ReceitanetBX"]
    ROBO --> AN["analise.py · prazos.py<br/>competências e prazos"]
    ROBO --> REL["planilha.py · pdf_irregulares.py<br/>relatórios"]
    ROBO --> WA["whatsapp.py → whatsapp_api.py<br/>envio (API à sua escolha)"]
    RN --> JAB["jab.py<br/>Java Access Bridge"]
    RN --> PONTE["ponte.py · telas.py<br/>janelas, teclado, mouse, monitores"]
    JAB --> RBX[("ReceitanetBX<br/>(Java 11 do robô)")]
    PONTE --> RBX
```

## Destaques técnicos

- **Automação por acessibilidade, não por imagem.** O Java que acompanha o ReceitanetBX não traz
  o módulo de acessibilidade; o build baixa um **JRE 11 completo** (Adoptium) e o robô abre o
  ReceitanetBX com ele, sem alterar a instalação da Receita.
- **Funciona em qualquer monitor e zoom do Windows:** quando precisa clicar, converte as
  coordenadas do Java usando o retângulo da própria janela.
- **Otimizado com medição:** cada etapa é cronometrada no log. O tempo por cliente caiu de ~80 s
  para ~30 s trocando esperas fixas por verificações curtas e relendo menos a tela, sem cortar
  as releituras de segurança.
- **Resiliência a uma interface que muda:** a tabela de resultados é recriada a cada pesquisa e
  chega com atraso; o robô confere se o resultado é do CNPJ logado e se estabilizou antes de ler.
- **PDF sem dependências:** desenhado direto em PDF, com as métricas das fontes embutidas.
- **Executável portátil:** empacotado com PyInstaller; roda em qualquer Windows 64 bits sem
  instalar Python, bibliotecas ou Java.

## Requisitos

- Windows 10 ou 11, 64 bits.
- [ReceitanetBX](https://www.gov.br/receitafederal/) instalado.
- Certificado digital do escritório instalado para o usuário do Windows.
- Procuração eletrônica dos clientes para o escritório.
- Para gerar o executável: Python 3.11+ (64 bits) e internet no primeiro build.

## Instalação e build

```bat
git clone https://github.com/Alexandre-Michael/confere-sped.git
cd confere-sped
build.bat
```

No primeiro build o script baixa as dependências (PyPI) e o JRE 11 (Adoptium), e gera:

| Saída | Para quê |
|---|---|
| `dist\ConfereSPED\ConfereSPED.exe` | O programa (abra de dentro da pasta) |
| `ConfereSPED_portatil.zip` | A mesma pasta compactada, para levar a outro PC |

Builds seguintes preservam relatórios, logs e configurações da versão anterior.

## Como usar

1. Feche o ReceitanetBX aberto pelo atalho normal (o robô abre o dele).
2. Escolha a planilha de clientes. Colunas: **Nome**, **CNPJ**, **Ativo/inativo** e
   **Regime federal** — veja `exemplos/clientes_exemplo.xlsx`.
3. Em **Avançado**, preencha o nome do escritório e parte do nome do certificado
   (vazio = o primeiro da lista). Ano, datas e prazos já vêm no padrão e ficam salvos.
4. Clique em **Iniciar conferência** e não use mouse e teclado até terminar.
5. No fim, a janela volta com o resultado; planilha e PDF ficam em `relatorios\`.

| Atalho / botão | Efeito |
|---|---|
| **F12** | Para ao fim do cliente atual, guardando o que já foi conferido |
| **Ctrl+Shift+F12** (2× em até 5 s) | Para e descarta o relatório desta execução. O 1º aperto só pede confirmação no mini-painel |
| **Iniciar e desconectar RDP** | Fecha a Área de Trabalho Remota sem bloquear a VM (pede administrador) |
| **Ctrl+Shift+F11** | Durante a conferência, fecha o RDP de novo entre um cliente e outro |

> [!IMPORTANT]
> Numa VM, **não feche o RDP pelo X**: isso bloqueia a tela e o robô deixa de enxergar o
> ReceitanetBX. Use o botão ou o Ctrl+Shift+F11.

![Configurações avançadas](docs/tela_avancado.png)

## Testes: o ReceitanetBX simulado

`simulacao/` traz um **ReceitanetBX falso** que se comporta como o real nos pontos difíceis
(tabela recriada a cada pesquisa, resultado com atraso, listas recriadas, mensagens modais,
falhas da Access Bridge e do servidor da Receita). O robô inteiro roda contra ele e o resultado é
comparado com um gabarito:

```bat
simular_casos.bat
```

São **22 cenários / 79 verificações**, entre eles: em dia, atraso, buracos, nada entregue, sem
procuração, data desconhecida, retificadora, resultado de outro CNPJ, inativo, Simples Nacional,
empresa aberta no meio do ano, CNPJ inválido, Receita instável, Receita fora do ar, empresa só de
serviço, falha de leitura no login e RDP conectando no meio do login. Também pelo botão **Simulação de casos** da interface.

## WhatsApp: você define a API

O ConfereSPED não depende de nenhum serviço de WhatsApp. A parte fixa (grupo, número reserva,
tentativas, interface) está em `whatsapp.py`; a chamada da API fica num único arquivo,
**`whatsapp_api.py`**, com três funções para preencher:

```python
def enviar_texto(token, para, texto):              # botão "Enviar teste"
def enviar_arquivo(token, para, caminho, legenda):  # envio do PDF
def listar_grupos(token):                          # opcional (LISTA_GRUPOS = True)
```

- `token` é a chave digitada na interface; `para` é o ID do grupo ou o número (`+5579999990000`).
- `pedir(metodo, url, cabecalhos, corpo)` já faz as chamadas HTTP, sem bibliotecas extras.
- Em caso de erro, levante `ErroWhatsApp("motivo")`: o robô registra e tenta o número reserva.
- Exemplo completo: [`exemplos/whatsapp_api_wasender.py`](exemplos/whatsapp_api_wasender.py)
  (WasenderAPI, com lista de grupos).

A chave fica só no computador (`configuracoes.json`, fora do Git e do zip portátil). APIs não
oficiais podem violar os termos do WhatsApp e levar ao bloqueio do número; a escolha é de quem usa.

<details>
<summary>Janela de configuração do WhatsApp</summary>

![Janela do WhatsApp](docs/whatsapp.png)

</details>

## Estrutura do projeto

```text
confere-sped/
├── gui.py                 # interface, painel ao vivo, mini-painel, atalhos
├── robo.py                # orquestração da conferência e dos relatórios
├── receitanet.py          # automação do ReceitanetBX
├── jab.py                 # Java Access Bridge
├── ponte.py · telas.py    # janelas, teclado, mouse, monitores, RDP
├── lancador.py            # encontra o ReceitanetBX e o abre com o Java do robô
├── analise.py · prazos.py # competências entregues e prazos legais
├── planilha.py            # planilha de clientes e relatório
├── pdf_irregulares.py     # PDF de pendências
├── whatsapp.py            # envio (independente de API)
├── whatsapp_api.py        # ← sua API de WhatsApp
├── config.py              # configurações (a maioria editável na interface)
├── build.py · build.bat   # empacotamento com PyInstaller
├── simulacao/             # ReceitanetBX simulado + casos de teste
├── exemplos/              # planilha de exemplo, exemplo de API de WhatsApp
├── assets/                # logo e ícone
└── docs/                  # imagens deste README
```

## Limitações

- O robô usa a interface do ReceitanetBX: a sessão do Windows precisa estar **desbloqueada**.
- Mudanças grandes em versões futuras do ReceitanetBX podem exigir ajustes.
- O "início" de cada empresa é deduzido pelo primeiro SPED entregue.
- A dispensa da EFD ICMS/IPI (sem inscrição estadual) é sinalizada para verificação, não
  confirmada automaticamente.

## Isenção de responsabilidade

Ao usar este software, você concorda que:

- Ele é fornecido **"como está" (AS IS)**, sem garantia de funcionamento, precisão, disponibilidade
  ou adequação a qualquer finalidade.
- **O autor não se responsabiliza por nada** que resulte do uso, do mau uso ou da impossibilidade
  de uso: conferências erradas ou incompletas, obrigações não entregues, multas, autuações, perda de
  prazos, perda de dados, danos ao computador, bloqueios de acesso ou qualquer outro prejuízo,
  direto ou indireto.
- **Toda conferência deve ser validada por um profissional** antes de qualquer decisão ou cobrança.
  O robô é uma ferramenta de apoio e não substitui a verificação humana nem os sistemas oficiais.
- Você é o único responsável por ter autorização para acessar os dados consultados (certificado
  digital, procurações eletrônicas) e por cumprir as regras de uso dos sistemas da Receita Federal,
  a LGPD e demais leis aplicáveis.
- Projeto independente, **sem qualquer vínculo com a Receita Federal do Brasil**. O ReceitanetBX é
  um programa da Receita Federal; este robô apenas o opera como um usuário faria, e pode parar de
  funcionar a qualquer mudança nele.

Os termos legais completos estão na [licença MIT](LICENSE), que prevalece em caso de dúvida.

## Licença

[MIT](LICENSE) — uso livre, inclusive comercial, mantendo o aviso de copyright. Sem garantia e sem
responsabilidade do autor.

## Autor

Desenvolvido por **Alexandre-Michael** — [github.com/Alexandre-Michael](https://github.com/Alexandre-Michael)
