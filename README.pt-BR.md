# Lumi — Assistente de IA pixelada para o Desktop (Windows & Linux)

**Projeto open source** sob licença [MIT](LICENSE): todo o código e os
assets estão aqui no repositório — sinta-se livre para estudar, modificar,
distribuir e contribuir.

*Read this in [English](README.md).*

A Lumi é uma assistente estilo Tamagotchi que vive no seu desktop: uma
**setinha de cursor ciano dentro de uma nuvem pixel-art** que conversa com
você, fala, muda de expressão, anda pela tela e **age de verdade no seu PC**
usando *function calling* + visão computacional.

![Lumi](assets/lumi.ico)

## O que ela faz

- **Conversa** numa janelinha de chat e responde **falando** pelo PC
- **Muda de expressão** (feliz, triste, surpresa, pensando, falando), pisca
  e fica balançando estilo Tamagotchi
- **Anda pela tela** sozinha ou indo até onde você pediu
- **Clica de verdade** no seu PC, de três formas:
  - por descrição: "clique no botão enviar" (ela olha a tela e acha o alvo)
  - por coordenada: "clique em (500, 300)"
  - modo apontar: você clica no alvo e ela vai até lá, anima e clica
- **Digita texto** (com acentos) em campos, janelas e caixinhas
- **Aperta Enter** e **rola a página**
- **Vê sua tela** (print → modelo de visão) e descreve o que está nela
  quando você pedir
- **Acha elementos** pela descrição e calcula as coordenadas antes de clicar
- Tem um **cursor flutuante** que você arrasta para cliques rápidos
- Com webcam, ela **segue seu rosto com os olhos** (opcional)

## Como usar

Requer Python 3.8+.

```bash
git clone https://github.com/Felipe01000001/lumi-assistente.git
cd lumi-assistente
python lumi_assistente.py
```

Na primeira vez aparece a configuração: escolha o **provedor** (Z.ai/GLM,
OpenAI, OpenRouter ou uma URL compatível que você informar), cole sua
**chave de API** e confirme os modelos. A chave é salva só no seu
computador — em `%APPDATA%\Lumi\config.json` no Windows ou
`~/.config/lumi/config.json` no Linux — nunca no código.

### No Linux

Funciona em sessões **X11** (Wayland ainda não é suportado para o mouse e o
teclado simulados):

```bash
sudo apt install xdotool        # digitar texto (com acentos) e cliques
pip install pillow              # para ela enxergar a tela
sudo apt install espeak         # voz (opcional)
python lumi_assistente.py
```

### Provedores suportados

Qualquer endpoint compatível com o formato OpenAI funciona (LM Studio,
Ollama com modo OpenAI, Groq etc.) — escolha **"Compatível (URL própria)"**
e informe a URL completa terminando em `/chat/completions`.

### Extras opcionais

```bash
pip install pyttsx3         # voz TTS local melhor
pip install opencv-python   # seguir seu rosto com a webcam
```

Sem eles, a Lumi usa a voz do sistema (PowerShell no Windows, espeak no
Linux) e ignora a webcam.

## Usando

- **Clique nela** → abre a janelinha de conversa
- **Botão direito nela** → menu (clicar onde apontar, cursor flutuante,
  webcam, configurar IA, sair)
- **Arraste** para mudar ela de lugar

Exemplos de pedidos no chat:

```
clique no botão enviar
clique em (500, 300)
abra a calculadora
escreva bom dia no campo
o que você vê na tela?
```

Você acompanha o que ela está fazendo pelas mensagens da própria conversa
(ex.: `🛠 click_on`, `🛠 look_screen`).

## Permissões

Duas coisas ela nunca faz sem você confirmar num popup:

- **Olhar a tela** (tirar print e enviar para a IA) — popup com
  "Permitir sempre", "Dessa vez" e "Nunca", com a opção
  "Relembre minha escolha"
- **Apertar Enter** — mesmo popup, mesma lógica, porque Enter pode
  enviar algo sem querer

## ⚠️ Aviso

A Lumi é um modelo de IA olhando prints e clicando por conta própria: **ela
pode cometer erros** — clicar no lugar errado, digitar onde não devia e,
com isso, **fechar janelas ou perder o que você estava fazendo**
(sem salvar, por exemplo). Use-a com tarefas que você não se importa de
refazer, e desconfie dela perto de trabalhos não salvos.

## O que ela NÃO faz no PC

Para não criar expectativa errada, o que está fora do alcance dela hoje:

- **Não abre programas pelo nome** — não existe uma ferramenta "abra o
  Chrome" no código; o máximo que acontece é ela tentar clicar no
  menu Iniciar e nos ícones que enxergar na tela, como faria com o dedo
- **Não usa atalhos de teclado** (Ctrl+C, Alt+Tab, Windows+D...) — a única
  tecla que ela aperta é Enter, e só com a sua permissão
- **Não lê, move ou apaga arquivos** — ela não enxerga seu disco, só a tela
- **Não executa comandos** no terminal, PowerShell ou CMD
- **Não escuta você falar** — a entrada é pelo teclado, na janelinha
- **Não fica vigiando a tela** — ela só tira print na hora em que vai
  executar algo ou quando você pede, e sempre com a sua permissão
- **Não acerta sempre** — a visão dela é um modelo de IA lendo um print;
  em telas muito cheias ela pode se confundir e clicar errado (e aí vale
  usar o modo apontar)

## Estrutura do repositório

```
lumi-assistente/
├── lumi_assistente.py    # a Lumi inteira: pet, chat, ferramentas, visão e TTS
├── assets/
│   └── lumi.ico          # ícone pixel-art (nuvem + cursor ciano)
├── README.md             # versão em inglês
├── README.pt-BR.md       # este arquivo
├── LICENSE               # MIT
├── requirements.txt      # opcional: pyttsx3, opencv-python (pillow no Linux)
└── .gitignore            # protege config.json e chaves locais
```

A configuração do provedor e da chave **não fica no repositório** — cada
pessoa que rodar cria a sua em `%APPDATA%\Lumi\config.json` (Windows) ou
`~/.config/lumi/config.json` (Linux) na primeira vez.

## Contribuidores

- **Felipe01000001**

## Licença

MIT — veja [LICENSE](LICENSE).
