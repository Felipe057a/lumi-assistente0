# Lumi, assistente de IA pixelada para o desktop (Windows & Linux)

Projeto open source sob a licença [MIT](LICENSE). Todo o código e os assets
estão aqui no repositório, então sinta se livre para estudar, modificar,
distribuir e contribuir.

*Read this in [English](README.md).*

A Lumi é uma assistente estilo Tamagotchi que vive no seu desktop. Ela é
uma setinha de cursor ciano dentro de uma nuvem de pixel art. Conversa com
você, fala, muda de expressão, anda pela tela e age de verdade no seu PC
usando *function calling* e visão computacional.

![Lumi](assets/lumi.ico)

## O que ela faz

Ela conversa com você numa janelinha de chat e responde falando pelo PC. A
expressão dela muda enquanto fala (feliz, triste, surpresa, pensando), ela
pisa os olhos e fica balançando estilo Tamagotchi, e anda pela tela sozinha
ou indo até onde você pediu.

Ela clica de verdade, de três formas. Você pode descrever o alvo ("clique
no botão enviar" e ela olha a tela para achar), passar coordenadas
("clique em (500, 300)") ou usar o modo apontar, onde você clica no alvo e
ela vai até lá, anima e clica sozinha.

Ela também digita texto (com acentos) em campos e caixinhas, aperta Enter
e rola a página. Consegue tirar um print e descrever o que está na sua
tela quando você pedir, achar elementos pela descrição e calcular as
coordenadas certinhas antes de clicar. Tem um cursor flutuante que você
arrasta para cliques rápidos, e com webcam ela segue seu rosto com os
olhos (opcional).

O chat em si ficou com cara de aplicativo de mensagens, com balões de
mensagens para você e para ela e uma barra de digitação limpa com um
botão redondo de enviar.

## Modo agente

Para tarefas maiores existe o modo agente. Você dá uma tarefa só e define
um número máximo de passos (2 a 25). Aí ela olha a tela, age, confere o
resultado e repete, um passo por vez, até concluir a tarefa ou atingir o
limite. Comece pelo menu do botão direito, pelo atalho "agent mode" no
chat ou digitando "agent: sua tarefa aqui". Existe um botão de parar, e
os mesmos popups de permissão de tela e de Enter valem pelo caminho.

## Como usar

Requer Python 3.8 ou mais novo.

```bash
git clone https://github.com/Felipe057a/lumi-assistente0.git
cd lumi-assistente0
python lumi_assistente.py
```

Na primeira execução aparece a janela de configuração. Escolha o provedor
(Z.ai/GLM, OpenAI, OpenRouter ou uma URL compatível que você informar),
cole sua chave de API e confirme os modelos. A chave fica salva só no seu
computador, em `%APPDATA%\Lumi\config.json` no Windows ou
`~/.config/lumi/config.json` no Linux, nunca no código.

### No Linux

Funciona em sessões X11. Wayland ainda não é suportado para o mouse e o
teclado simulados.

```bash
sudo apt install xdotool
pip install pillow
sudo apt install espeak
python lumi_assistente.py
```

O xdotool cuida da digitação (com acentos) e dos cliques, o Pillow permite
que ela enxergue a tela e o espeak dá uma voz para ela (opcional).

### Provedores suportados

Qualquer endpoint compatível com o formato OpenAI funciona (LM Studio,
Ollama com modo OpenAI, Groq e outros). Escolha "Compatível (URL própria)"
e informe a URL completa terminando em `/chat/completions`.

### Extras opcionais

```bash
pip install pyttsx3
pip install opencv-python
```

O pyttsx3 dá uma voz local melhor e o opencv-python liga a webcam. Sem
eles, a Lumi usa a voz do sistema (PowerShell no Windows, espeak no Linux)
e ignora a webcam.

## Usando

Clique nela com o botão esquerdo para abrir a janelinha de conversa. Com o
botão direito abre o menu, com modo apontar, cursor flutuante, webcam,
configurar IA e sair. Arraste para mudar ela de lugar.

Exemplos de pedidos para o chat.

```
clique no botão enviar
clique em (500, 300)
abra a calculadora
escreva bom dia no campo
o que você vê na tela?
agent: abra a calculadora e digite 2+2
```

Você acompanha o que ela está fazendo pela própria conversa, onde cada
ferramenta aparece como mensagem (como `🛠 click_on` ou `🛠 look_screen`).

## Permissões

Duas coisas nunca acontecem sem você confirmar num popup. A primeira é
olhar a sua tela, ou seja, tirar um print e enviar para a IA. O popup
oferece "Permitir sempre", "Dessa vez" e "Nunca", além da caixinha
"Relembre minha escolha". A segunda é apertar Enter, com o mesmo popup e a
mesma lógica, porque Enter pode enviar algo sem querer.

## ⚠️ Aviso

A Lumi é um modelo de IA olhando prints e clicando por conta própria, então
ela pode cometer erros. Pode clicar no lugar errado, digitar onde não devia
e, com isso, fechar janelas ou perder o que você estava fazendo (trabalho
sem salvar, por exemplo). Use com tarefas que você não se importa de
refazer e desconfie dela perto de trabalhos não salvos.

## O que ela NÃO faz no PC

Para não criar expectativa errada, aqui vai o que está fora do alcance dela
hoje.

Ela não abre programas pelo nome. Não existe uma ferramenta "abra o Chrome"
no código, então o máximo que acontece é ela tentar clicar no menu Iniciar
e nos ícones que enxergar na tela, como faria com o dedo. Ela não usa
atalhos de teclado (Ctrl+C, Alt+Tab, Windows+D e por aí vai), a única tecla
que aperta é Enter, e só com a sua permissão. Ela não lê, move nem apaga
arquivos, porque só enxerga a tela, nunca o seu disco. Ela não executa
comandos no terminal, PowerShell ou CMD. Ela não escuta você falar, a
entrada é só pelo teclado, na janelinha. Ela nunca fica vigiando a tela,
só tira print na hora em que vai executar algo ou quando você pede, sempre
com a sua permissão. E ela não acerta sempre, já que a visão dela é um
modelo de IA lendo um print, então em telas muito cheias pode se confundir
e clicar errado (para isso existe o modo apontar).

## Estrutura do repositório

```
lumi-assistente0/
├── lumi_assistente.py    # a Lumi inteira (pet, chat, ferramentas, visão e TTS)
├── assets/
│   └── lumi.ico          # ícone em pixel art (nuvem com cursor ciano)
├── README.md             # versão em inglês
├── README.pt-BR.md       # este arquivo
├── LICENSE               # MIT
├── requirements.txt      # opcional (pyttsx3, opencv-python, pillow no Linux)
└── .gitignore            # protege config.json e chaves locais
```

A configuração do provedor e da chave nunca fica no repositório. Cada
pessoa que rodar a Lumi cria a sua na primeira execução, em
`%APPDATA%\Lumi\config.json` (Windows) ou `~/.config/lumi/config.json`
(Linux).

## Contribuidores

**Felipe057a**

## Licença

MIT. Veja [LICENSE](LICENSE).
