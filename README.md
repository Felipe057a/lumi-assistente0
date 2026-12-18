# Lumi — Pixel-art AI assistant for your desktop (Windows & Linux)

**Open-source project** under the [MIT](LICENSE) license: all the code and
assets live in this repository — feel free to study, modify, distribute and
contribute.

*Leia em [português](README.pt-BR.md).*

Lumi is a Tamagotchi-style assistant that lives on your desktop: a **cyan
cursor inside a fluffy pixel-art cloud** that chats with you, speaks out
loud, changes expressions, walks around the screen and **actually acts on
your PC** using function calling + computer vision.

![Lumi](assets/lumi.ico)

## What it does

- **Chats** in a small chat window and answers **by voice** (TTS)
- **Changes expressions** (happy, sad, surprised, thinking, talking), blinks
  and bounces around like a Tamagotchi
- **Walks across the screen** on its own or heading to wherever you asked
- **Really clicks** on your PC, three ways:
  - by description: "click the send button" (it looks at the screen and
    finds the target)
  - by coordinates: "click at (500, 300)"
  - pointing mode: you click the target and it walks there, animates and
    clicks
- **Types text** (with accents) into fields, windows and boxes
- **Presses Enter** and **scrolls** pages
- **Sees your screen** (screenshot → vision model) and describes what is on
  it when you ask
- **Finds elements** by description and computes exact coordinates before
  clicking
- Has a **floating cursor** you can drag around for quick clicks
- With a webcam, it **follows your face with its eyes** (optional)

## How to use

Requires Python 3.8+.

```bash
git clone https://github.com/Felipe01000001/lumi-assistente.git
cd lumi-assistente
python lumi_assistente.py
```

On the first run a setup window appears: pick the **provider** (Z.ai/GLM,
OpenAI, OpenRouter, or any compatible URL you type in), paste your **API
key** and confirm the models. The key is saved only on your computer —
`%APPDATA%\Lumi\config.json` on Windows or `~/.config/lumi/config.json` on
Linux — never in the code.

### On Linux

Works on **X11** sessions (Wayland is not supported yet for the simulated
mouse/keyboard):

```bash
sudo apt install xdotool        # typing (with accents) and clicks
pip install pillow              # so it can see the screen
sudo apt install espeak         # voice (optional)
python lumi_assistente.py
```

### Supported providers

Any OpenAI-compatible chat-completions endpoint works (LM Studio, Ollama's
OpenAI mode, Groq, etc.) — choose **"Compatible (custom URL)"** and enter the
full URL ending in `/chat/completions`.

### Optional extras

```bash
pip install pyttsx3         # better local TTS voice
pip install opencv-python   # follow your face with the webcam
```

Without them, Lumi uses the system voice (PowerShell on Windows, espeak on
Linux) and skips the webcam.

## Using it

- **Left-click Lumi** → opens the chat window
- **Right-click Lumi** → menu (click where I point, floating cursor,
  webcam, configure AI, quit)
- **Drag** to move her around

Example prompts in the chat:

```
click the send button
click at (500, 300)
open the calculator
type good morning in the field
what do you see on the screen?
```

You can follow what she is doing through the messages in the chat itself
(e.g. `🛠 click_on`, `🛠 look_screen`).

## Permissions

Two things she never does without you confirming in a popup:

- **Looking at the screen** (taking a screenshot and sending it to the AI) —
  popup with "Always allow", "Just this once" and "Never", plus a
  "Remember my choice" checkbox
- **Pressing Enter** — same popup, same logic, because Enter can send
  something you didn't mean to

## ⚠️ Warning

Lumi is an AI model reading screenshots and clicking on its own: **it can
make mistakes** — clicking the wrong spot, typing where it shouldn't and,
as a result, **closing windows or losing what you were doing** (unsaved
work, for example). Use it for tasks you don't mind redoing, and be careful
near unsaved work.

## What it does NOT do on your PC

To set expectations right, what is out of its reach today:

- **Does not open programs by name** — there is no "open Chrome" tool in
  the code; the closest it gets is clicking the Start menu and icons it can
  see on the screen, like a finger would
- **Does not use keyboard shortcuts** (Ctrl+C, Alt+Tab, Win+D...) — the only
  key it presses is Enter, and only with your permission
- **Does not read, move or delete files** — it cannot see your disk, only
  the screen
- **Does not run commands** in a terminal, PowerShell or CMD
- **Does not hear you** — input is keyboard only, through the chat window
- **Does not watch your screen constantly** — it only takes a screenshot
  when it is about to act or when you ask, always with your permission
- **Does not always get it right** — its vision is an AI model reading a
  screenshot; on very busy screens it may get confused and click wrong
  (that's what pointing mode is for)

## Repository structure

```
lumi-assistente/
├── lumi_assistente.py    # all of Lumi: pet, chat, tools, vision and TTS
├── assets/
│   └── lumi.ico          # pixel-art icon (cloud + cyan cursor)
├── README.md             # this file
├── README.pt-BR.md       # Portuguese version
├── LICENSE               # MIT
├── requirements.txt      # optional: pyttsx3, opencv-python (pillow on Linux)
└── .gitignore            # protects config.json and local keys
```

The provider/key configuration **never lives in the repository** — everyone
who runs it creates their own in `%APPDATA%\Lumi\config.json` (Windows) or
`~/.config/lumi/config.json` (Linux) on first use.

## Contributors

- **Felipe01000001**

## License

MIT — see [LICENSE](LICENSE).
