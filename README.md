![Lumi](assets/lumi-banner.png)

# Lumi, a pixel art assistant for your desktop (Windows & Linux)

Open source under the [MIT](LICENSE) license. All the code and assets are
right here in this repository, so feel free to study, modify, distribute
and contribute.

*Leia em [português](README.pt-BR.md).*

Lumi is a little assistant in Tamagotchi style that lives on your desktop.
She is a cyan cursor inside a fluffy pixel art cloud. She chats with you,
speaks out loud, changes expressions, walks around the screen and really
acts on your PC using function calling and computer vision.

![Lumi](assets/lumi.ico)

## What she does

She talks to you in a small chat window and answers by voice. Her
expression changes while she talks (happy, sad, surprised, thinking), she
blinks and bounces around like a Tamagotchi, and she walks across the
screen on her own or heads to wherever you asked.

She clicks for real, in three ways. You can describe the target ("click
the send button" and she looks at the screen to find it), give coordinates
("click at (500, 300)") or use pointing mode, where you click the target
and she walks there, animates and clicks it herself.

She also types text (with accents) into fields and boxes, presses Enter
and scrolls pages. She can take a screenshot and describe what is on your
screen when you ask, find elements by description and compute exact
coordinates before clicking. There is a floating cursor you can drag
around for quick clicks, and with a webcam she follows your face with her
eyes (optional).

The chat itself looks like a messenger app, with message balloons for you
and for her and a clean input bar with a round send button.

## Agent mode

For bigger jobs there is agent mode. You give her one task and set a
maximum number of steps (2 to 25). She then looks at the screen, acts,
checks the result and repeats, one step at a time, until the task is done
or the limit is reached. Start it from the right click menu, from the
"agent mode" shortcut in the chat, or by typing "agent: your task here".
There is a Stop button, and the same screen and Enter permission popups
apply along the way.

## How to use

Requires Python 3.8 or newer.

```bash
git clone https://github.com/Felipe057a/lumi-assistente0.git
cd lumi-assistente0
python lumi_assistente.py
```

On the first run a setup window appears. Pick the provider (Z.ai/GLM,
OpenAI, OpenRouter or any compatible URL you type in), paste your API key
and confirm the models. The key is saved only on your computer, in
`%APPDATA%\Lumi\config.json` on Windows or `~/.config/lumi/config.json` on
Linux, never in the code.

### On Linux

Works on X11 sessions. Wayland is not supported yet for the simulated
mouse and keyboard.

```bash
sudo apt install xdotool
pip install pillow
sudo apt install espeak
python lumi_assistente.py
```

xdotool handles the typing (with accents) and the clicks, Pillow lets her
see the screen and espeak gives her a voice (optional).

### Supported providers

Any OpenAI compatible chat completions endpoint works (LM Studio, Ollama
in OpenAI mode, Groq and others). Choose "Compatible (custom URL)" and
enter the full URL ending in `/chat/completions`.

### Optional extras

```bash
pip install pyttsx3
pip install opencv-python
```

pyttsx3 gives her a better local voice and opencv-python enables the
webcam. Without them Lumi uses the system voice (PowerShell on Windows,
espeak on Linux) and skips the webcam.

## Using her

Left click on Lumi to open the chat window. Right click for the menu, with
pointing mode, the floating cursor, the webcam, the AI settings and quit.
Drag her anywhere to move her around.

Example prompts for the chat.

```
click the send button
click at (500, 300)
open the calculator
type good morning in the field
what do you see on the screen?
agent: open the calculator and type 2+2
```

You can follow what she is doing in the chat itself, where each tool shows
up as a message (like `🛠 click_on` or `🛠 look_screen`).

## Permissions

Two things never happen without you confirming in a popup. The first is
looking at your screen, meaning a screenshot sent to the AI. The popup
offers "Always allow", "Just this once" and "Never", plus a "Remember my
choice" checkbox. The second is pressing Enter, with the same popup and
the same logic, because Enter can send something you didn't mean to.

## ⚠️ Warning

Lumi is an AI model reading screenshots and clicking on its own, so it can
make mistakes. It may click the wrong spot, type where it shouldn't and,
as a result, close windows or lose what you were doing (unsaved work, for
example). Use it for tasks you don't mind redoing and be careful near
unsaved work.

## What she does NOT do on your PC

To set expectations right, here is what is out of her reach today.

She does not open programs by name. There is no "open Chrome" tool in the
code, so the closest she gets is clicking the Start menu and icons she can
see on the screen, like a finger would. She does not use keyboard
shortcuts (Ctrl+C, Alt+Tab, Win+D and so on), the only key she presses is
Enter, and only with your permission. She cannot read, move or delete
files, since she only sees the screen, never your disk. She does not run
commands in a terminal, PowerShell or CMD. She does not hear you, input is
keyboard only through the chat window. She never watches your screen
constantly, she only takes a screenshot when she is about to act or when
you ask, always with your permission. And she does not always get it
right, since her vision is an AI model reading a screenshot, so on very
busy screens she may get confused and click wrong (that is what pointing
mode is for).

## Repository structure

```
lumi-assistente0/
├── lumi_assistente.py    # all of Lumi (pet, chat, tools, vision and TTS)
├── assets/
│   └── lumi.ico          # pixel art icon (cloud with a cyan cursor)
├── README.md             # this file
├── README.pt-BR.md       # Portuguese version
├── LICENSE               # MIT
├── requirements.txt      # optional (pyttsx3, opencv-python, pillow on Linux)
└── .gitignore            # protects config.json and local keys
```

The provider and key configuration never lives in the repository. Everyone
who runs Lumi creates their own config on first use, at
`%APPDATA%\Lumi\config.json` (Windows) or `~/.config/lumi/config.json`
(Linux).

## Contributors

**Felipe057a**

## License

MIT. See [LICENSE](LICENSE).
