# Lumi 🌥️🖱️ — Assistente de IA pixelada para o Desktop (Windows)

A Lumi é uma assistente estilo *Tamagotchi* que vive no seu desktop: uma
**setinha de cursor ciano dentro de uma nuvem pixel-art** que conversa com
você, fala, muda de expressão, anda pela tela e **age de verdade no seu PC**
usando *function calling* + visão computacional.

## ✨ O que ela faz

- 💬 **Conversa** numa janelinha de chat (texto) e responde **falando** (TTS)
- 🎭 **Expressões**: feliz, triste, surpresa, pensando, falando (boca animada)
- 🚶 **Anda pela tela**, pisca e fica balançando (estilo Tamagotchi)
- 🖱️ **Clica e digita de verdade** no seu PC — o modelo de IA escolhe sozinho
  quais ferramentas usar: `olhar_tela`, `clicar_em`, `localizar_na_tela`,
  `clicar_coordenada`, `digitar_texto`, `teclar_enter`, `rolar_pagina`
- 👀 **Vê sua tela** (screenshot → modelo de visão) para achar botões e campos
- 🖊️ **Modo apontar**: você clica no alvo e ela vai até lá, anima e clica
- 🕹️ **Cursor flutuante**: mini cursor arrastável para cliques rápidos
- 🔒 **Permissões**: ela só olha a tela ou aperta **Enter** se *você* permitir
  num popup (com "Relembre minha escolha")

## 🚀 Instalação

Requer **Python 3.8+** (testado no Windows 10/11).

```bash
git clone https://github.com/SEU-USUARIO/lumi-assistente.git
cd lumi-assistente
python lumi_assistente.py
```

No **primeiro uso** aparece a tela de configuração: escolha o **provedor**,
cole sua **chave de API** e confirme os modelos. A chave é salva **apenas no
seu computador**, em `%APPDATA%\Lumi\config.json` — nunca no código.

### Provedores suportados

| Provedor | Endpoint (OpenAI-compatible) | Modelos padrão |
|---|---|---|
| Z.ai (GLM) | `api.z.ai/api/paas/v4` | `glm-4.7-flash` / visão `glm-4.6v-flash` |
| OpenAI | `api.openai.com/v1` | `gpt-4o-mini` |
| OpenRouter | `openrouter.ai/api/v1` | `google/gemini-flash-1.5` |
| Compatível (URL própria) | você informa | você informa |

Qualquer endpoint compatível com o formato da API OpenAI funciona
(LM Studio, Ollama com modo OpenAI, Groq etc.) — escolha
**"Compatível (URL própria)"** e informe a URL completa de `/chat/completions`.

### Extras opcionais

```bash
pip install pyttsx3         # voz TTS local melhor (sem PowerShell)
pip install opencv-python   # seguir seu rosto com a webcam
```

Sem eles a Lumi usa TTS do Windows e ignora a webcam.

## 🕹️ Como usar

- **Clique simples nela** → abre a janelinha de conversa
- **Botão direito nela** → menu (clicar onde apontar, cursor flutuante,
  webcam, configurar IA, sair)
- **Arraste** para reposicionar

Exemplos de pedidos no chat:

```
clique no botão enviar
abra a calculadora
pesquise gatos no navegador
escreva bom dia no campo e aperte enter
o que você vê na tela?
clique em (500, 300)
```

## 🔐 Privacidade e segurança

- A **chave de API nunca vai para o código** — fica em
  `%APPDATA%\Lumi\config.json` (fora do repositório)
- Prints de tela e presses de **Enter** sempre passam por um popup de
  confirmação seu
- Os prints são enviados **somente** ao provedor de IA que você configurou

## 📁 Estrutura

```
lumi-assistente/
├── lumi_assistente.py   # app completo (arquivo único)
├── assets/lumi.ico      # ícone pixel-art
├── README.md
├── LICENSE
└── requirements.txt
```

## 📄 Licença

MIT — veja [LICENSE](LICENSE).
