# -*- coding: utf-8 -*-
"""
LUMI — Pixel-art AI assistant (Tamagotchi style) for the Desktop (Windows)
==============================================================================
• Pixel pet that walks around the screen, blinks and changes expression
• Small chat window (main window): type and it replies
  via AI (Z.ai/GLM, OpenAI, OpenRouter or compatible API — you pick
  the provider and the key on first use; nothing is stored in the code)
• Speaks through the PC speakers and moves its mouth while talking
• Webcam (optional): follows your face with its eyes
• Commands it REALLY executes:
    "click here"             -> clicks where the mouse is
    "click at (x, y)"        -> walks there, animates and clicks
    "click" (no location)    -> enters pointing mode
    "write <text>"           -> points at the target, clicks the field and types
    "open floating cursor"   -> mini cursor you drag and quick-click
• Assisted click: right-click on it -> "Click where I point"

Optional dependencies (works without them):
  pip install pyttsx3        -> better local TTS voice
  pip install opencv-python  -> follow your face with the webcam

Run:  python lumi_assistente.py
"""

import base64
import ctypes
import json
import math
import os
import queue
import random
import re
import struct
import subprocess
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import urllib.request
import urllib.error
import zlib
import sys

# ----------------------------------------------------------------------------
# PLATFORM: native Windows; Linux via X11 (libX11) + xdotool + Pillow
# ----------------------------------------------------------------------------
IS_WINDOWS = (os.name == "nt")
IS_LINUX = sys.platform.startswith("linux")
if IS_WINDOWS:
    from ctypes import wintypes

# ----------------------------------------------------------------------------
# AI PROVIDER SETUP — asked on first use, saved OUTSIDE the code
# ----------------------------------------------------------------------------
PROVIDERS = {
    "Z.ai (GLM)": {
        "api_url": "https://api.z.ai/api/paas/v4/chat/completions",
        "model_text": "glm-4.7-flash",
        "model_vision": "glm-4.6v-flash",
        "candidates": ["glm-4.7-flash", "glm-4.3-flash", "glm-4.5-flash"],
        "thinking_off": True,
    },
    "OpenAI": {
        "api_url": "https://api.openai.com/v1/chat/completions",
        "model_text": "gpt-4o-mini",
        "model_vision": "gpt-4o-mini",
        "candidates": ["gpt-4o-mini"],
        "thinking_off": False,
    },
    "OpenRouter": {
        "api_url": "https://openrouter.ai/api/v1/chat/completions",
        "model_text": "google/gemini-flash-1.5",
        "model_vision": "google/gemini-flash-1.5",
        "candidates": ["google/gemini-flash-1.5"],
        "thinking_off": False,
    },
    "Compatible (custom URL)": {
        "api_url": "",
        "model_text": "",
        "model_vision": "",
        "candidates": [],
        "thinking_off": False,
    },
}

def _app_dir():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Lumi")
    base = os.environ.get("XDG_CONFIG_HOME") or \
        os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "lumi")


CONFIG_PATH = os.path.join(_app_dir(), "config.json")
ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "assets", "lumi.ico")

API_KEY = ""
API_URL = ""
MODEL_CANDIDATES = []
VISION_MODEL = ""
THINKING_OFF = True


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("api_key") \
                and data.get("api_url"):
            return data
    except Exception:
        pass
    return None


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def apply_config(cfg):
    global API_KEY, API_URL, MODEL_CANDIDATES, VISION_MODEL, THINKING_OFF
    API_KEY = str(cfg.get("api_key", "")).strip()
    API_URL = str(cfg.get("api_url", "")).strip()
    text = str(cfg.get("model_text", "")).strip()
    vision = str(cfg.get("model_vision", "")).strip()
    MODEL_CANDIDATES = ([text] if text else []) + \
        [m for m in cfg.get("candidates", []) if m != text]
    VISION_MODEL = vision or text
    THINKING_OFF = bool(cfg.get("thinking_off"))


def config_dialog(root):
    """Modal dialog for provider + API key. Saves and applies."""
    win = tk.Toplevel(root)
    win.title("Lumi — AI setup")
    win.configure(bg="#202020")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    win.grab_set()
    try:
        if os.path.exists(ICON_PATH):
            win.iconbitmap(ICON_PATH)
    except Exception:
        pass

    tk.Label(win, text="= LUMI = AI setup", bg="#202020",
             fg="#AED581",
             font=("Courier New", 13, "bold")).pack(pady=(12, 4))
    tk.Label(win, text="Choose the provider and paste your API key.\n"
                       "It is saved ONLY on your computer.",
             bg="#202020", fg="#9E9E9E", font=("Courier New", 8),
             justify="center").pack(pady=(0, 10))

    form = tk.Frame(win, bg="#202020")
    form.pack(padx=16, pady=4)

    def lbl(lin, txt):
        tk.Label(form, text=txt, bg="#202020", fg="#E0E0E0",
                 font=("Courier New", 9, "bold")).grid(
            row=lin, column=0, sticky="e", padx=(0, 8), pady=4)

    prov_var = tk.StringVar(value=list(PROVIDERS)[0])
    m_text = tk.StringVar()
    m_vision = tk.StringVar()
    url_var = tk.StringVar()

    lbl(0, "Provider:")
    om = tk.OptionMenu(form, prov_var, *PROVIDERS.keys())
    om.configure(bg="#353535", fg="#E0E0E0", font=("Courier New", 9),
                 activebackground="#454545", activeforeground="#FFFFFF",
                 highlightthickness=0, borderwidth=1)
    om.grid(row=0, column=1, sticky="w", pady=4)

    lbl(1, "API key:")
    key_entry = tk.Entry(form, show="*", width=38, bg="#161616",
                         fg="#AED581", insertbackground="#AED581",
                         font=("Courier New", 9), relief="flat")
    key_entry.grid(row=1, column=1, sticky="w", pady=4)

    lbl(2, "API URL:")
    url_entry = tk.Entry(form, textvariable=url_var, width=38, bg="#161616",
                         fg="#E0E0E0", insertbackground="#E0E0E0",
                         font=("Courier New", 8), relief="flat")
    url_entry.grid(row=2, column=1, sticky="w", pady=4)

    lbl(3, "Model (text):")
    tk.Entry(form, textvariable=m_text, width=38, bg="#161616",
             fg="#E0E0E0", insertbackground="#E0E0E0",
             font=("Courier New", 9), relief="flat").grid(
        row=3, column=1, sticky="w", pady=4)

    lbl(4, "Model (vision):")
    tk.Entry(form, textvariable=m_vision, width=38, bg="#161616",
             fg="#E0E0E0", insertbackground="#E0E0E0",
             font=("Courier New", 9), relief="flat").grid(
        row=4, column=1, sticky="w", pady=4)

    def pick(*_):
        p = PROVIDERS.get(prov_var.get(), {})
        m_text.set(p.get("model_text", ""))
        m_vision.set(p.get("model_vision", ""))
        url_var.set(p.get("api_url", ""))

    prov_var.trace_add("write", pick)
    pick()

    # pre-fill with the current config (if the user opened it again)
    if API_KEY:
        for nome, p in PROVIDERS.items():
            if p.get("api_url") == API_URL or API_URL == p.get("api_url"):
                prov_var.set(nome)
                break
        key_entry.insert(0, API_KEY)
        url_var.set(API_URL)
        m_text.set(MODEL_CANDIDATES[0] if MODEL_CANDIDATES else "")
        m_vision.set(VISION_MODEL)

    erro = tk.Label(win, text="", bg="#202020", fg="#EF5350",
                    font=("Courier New", 8))
    erro.pack()

    def salvar():
        p = PROVIDERS.get(prov_var.get(), {})
        cfg = {
            "provider": prov_var.get(),
            "api_key": key_entry.get().strip(),
            "api_url": (url_var.get().strip() or p.get("api_url", "")),
            "model_text": m_text.get().strip(),
            "model_vision": m_vision.get().strip(),
            "candidates": p.get("candidates", []),
            "thinking_off": p.get("thinking_off", False),
        }
        if not cfg["api_key"]:
            erro.config(text="Paste your API key!")
            return
        if not cfg["api_url"]:
            erro.config(text="Enter the API URL!")
            return
        if not cfg["model_text"]:
            erro.config(text="Enter the text model!")
            return
        save_config(cfg)
        apply_config(cfg)
        win.destroy()

    tk.Button(win, text="Save and chat with Lumi", command=salvar,
              bg="#2E7D32", fg="white", activebackground="#388E3C",
              activeforeground="white", relief="flat", cursor="hand2",
              font=("Courier New", 10, "bold")).pack(pady=(6, 14))
    key_entry.focus_set()
    return win


def ensure_config():
    """Makes sure provider/key exist before starting: asks if missing."""
    cfg = load_config()
    if cfg:
        apply_config(cfg)
        return
    root = tk.Tk()
    root.withdraw()
    config_dialog(root)
    root.mainloop()
    root.destroy()
    if not load_config():
        raise SystemExit("Setup canceled — Lumi needs a provider "
                         "and an API key.")

SYSTEM_PROMPT = (
    "You are Lumi, a pixel-art AI assistant in Tamagotchi style that lives "
    "on the user's computer screen. You have TOOLS to act on the PC: "
    "look_screen (screenshot and description), click_on (clicks an element by "
    "description, with vision), locate_on_screen (finds an element by "
    "description and returns the EXACT pixel coordinates of its box — "
    "use it when you need to compute where to click, click near/outside "
    "something, or know the element size), click_at, write_text, "
    "press_enter, scroll_page and open_pointing_mode. When the user asks for ANY action "
    "on the computer, USE the tools — several in a row if needed (typical "
    "flow: look_screen → click_on → look_screen to check). Then "
    "reply in English, VERY short (1-2 sentences), saying what "
    "you did. Never use markdown. If a tool fails, try another "
    "approach before giving up. IMPORTANT: you NEVER press Enter without "
    "the user confirming in a popup — if the answer is DENIED, do not try "
    "to press Enter again."
)

# tool definitions (OpenAI-compatible chat-completions standard)
TOOLS = [
    {"type": "function", "function": {
        "name": "look_screen",
        "description": "Takes a screenshot of the screen RIGHT NOW and returns "
                       "a description of what is visible (windows, buttons, texts).",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "click_on",
        "description": "Really clicks a screen element identified "
                       "by its description (e.g. 'Send button', 'Chrome "
                       "icon', 'Google search box'). Uses computer "
                       "vision to find the coordinates.",
        "parameters": {"type": "object", "properties": {
            "description": {"type": "string",
                          "description": "clear, visual description of the "
                                         "element to click"}},
            "required": ["description"]}}},
    {"type": "function", "function": {
        "name": "locate_on_screen",
        "description": "Finds a screen element by description using computer "
                       "vision and returns the PIXEL coordinates of its "
                       "box (x1, y1 = corner; x2, y2 = opposite corner; "
                       "center ready to click). Does NOT click — only returns "
                       "the coordinates so you can compute (e.g. click a "
                       "little below, inside the field, on the edge etc.).",
        "parameters": {"type": "object", "properties": {
            "description": {"type": "string",
                          "description": "clear, visual description of the "
                                         "element to locate"}},
            "required": ["description"]}}},
    {"type": "function", "function": {
        "name": "click_at",
        "description": "Clicks at an exact screen coordinate (pixels).",
        "parameters": {"type": "object", "properties": {
            "x": {"type": "integer"}, "y": {"type": "integer"},
            "double": {"type": "boolean",
                      "description": "true for double click"}},
            "required": ["x", "y"]}}},
    {"type": "function", "function": {
        "name": "write_text",
        "description": "Types text into whichever field has focus (click "
                       "the field first with click_on).",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string"},
            "press_enter_key": {"type": "boolean",
                              "description": "true to press Enter "
                                             "after typing"}},
            "required": ["text"]}}},
    {"type": "function", "function": {
        "name": "press_enter",
        "description": "Presses the Enter key.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "scroll_page",
        "description": "Scrolls the page/window with the mouse wheel.",
        "parameters": {"type": "object", "properties": {
            "direction": {"type": "string",
                        "enum": ["up", "down"]},
            "clicks": {"type": "integer",
                        "description": "intensity, default 3"}},
            "required": ["direction"]}}},
    {"type": "function", "function": {
        "name": "open_pointing_mode",
        "description": "Asks the user to point at the click target with the "
                       "mouse (use it when you cannot find the element).",
        "parameters": {"type": "object", "properties": {}}}},
]

# ----------------------------------------------------------------------------
# UTILITIES / WIN32
# ----------------------------------------------------------------------------
TRANS = "#0a0a0a"

PREFS_PATH = os.path.join(_app_dir(), "lumi_prefs.json")


def load_prefs():
    try:
        with open(PREFS_PATH, encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_prefs(prefs):
    try:
        os.makedirs(os.path.dirname(PREFS_PATH), exist_ok=True)
        with open(PREFS_PATH, "w", encoding="utf-8") as f:
            json.dump(prefs, f)
    except Exception:
        pass

def _set_transparent(win):
    """'Cut-out' background: makes the TRANS color invisible (Windows
    color-key; on Linux requires a compositor)."""
    try:
        win.attributes("-transparentcolor", TRANS)
    except Exception:
        pass
    _overlay_catch_mode(win, False)


def _overlay_catch_mode(win, catch):
    """catch=True: window becomes nearly invisible (alpha) but still
    receives ALL clicks — used by the full-screen pointing overlay.
    catch=False: back to the normal color-key transparency."""
    if not IS_WINDOWS:
        return
    for hwnd in _hwnds(win):
        try:
            if catch:
                # LWA_ALPHA = 2: alpha 6/255 — invisible to the eye,
                # still hit-testable, catches every click
                ctypes.windll.user32.SetLayeredWindowAttributes(
                    hwnd, 0, 6, 2)
            else:
                # LWA_COLORKEY = 1: TRANS pixels become invisible+pass-through
                ctypes.windll.user32.SetLayeredWindowAttributes(
                    hwnd, 0x000A0A0A, 0, 1)
        except Exception:
            pass


GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20


def _hwnds(widget):
    """Likely HWNDs of the widget's window (toplevel + parent)."""
    out = []
    try:
        out.append(int(widget.winfo_id(), 0) if isinstance(
            widget.winfo_id(), str) else int(widget.winfo_id()))
    except Exception:
        pass
    try:
        if IS_WINDOWS:
            out.append(int(ctypes.windll.user32.GetParent(widget.winfo_id())))
    except Exception:
        pass
    return list(dict.fromkeys(h for h in out if h))


def set_click_through(widget, enable: bool):
    """Makes the window click-through for the mouse (Windows)."""
    if not IS_WINDOWS:
        return
    for hwnd in _hwnds(widget):
        try:
            getp = getattr(ctypes.windll.user32, "GetWindowLongPtrW",
                           ctypes.windll.user32.GetWindowLongW)
            setp = getattr(ctypes.windll.user32, "SetWindowLongPtrW",
                           ctypes.windll.user32.SetWindowLongW)
            style = getp(hwnd, GWL_EXSTYLE)
            if enable:
                style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
            else:
                style &= ~WS_EX_TRANSPARENT
            setp(hwnd, GWL_EXSTYLE, style)
        except Exception:
            pass


def get_mouse_pos():
    if IS_WINDOWS:
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    try:
        lib, dpy = _x11()
        root = lib.XDefaultRootWindow(dpy)
        r, c = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry = ctypes.c_int(), ctypes.c_int()
        wx, wy = ctypes.c_int(), ctypes.c_int()
        m = ctypes.c_uint()
        if lib.XQueryPointer(dpy, root, ctypes.byref(r), ctypes.byref(c),
                             ctypes.byref(rx), ctypes.byref(ry),
                             ctypes.byref(wx), ctypes.byref(wy),
                             ctypes.byref(m)):
            return rx.value, ry.value
    except Exception:
        pass
    return 0, 0


def real_mouse_click(x: int, y: int, double=False, blocking=False):
    """Moves the cursor and really clicks (native, no pyautogui)."""
    def work():
        try:
            if IS_WINDOWS:
                ctypes.windll.user32.SetCursorPos(int(x), int(y))
            else:
                lib, dpy = _x11()
                root = lib.XDefaultRootWindow(dpy)
                lib.XWarpPointer(dpy, 0, root, 0, 0, 0, 0, int(x), int(y))
                lib.XFlush(dpy)
            time.sleep(0.05)
            for _ in range(2 if double else 1):
                if IS_WINDOWS:
                    ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0)   # DOWN
                    time.sleep(0.05)
                    ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)   # UP
                else:
                    lib, dpy = _x11()
                    lib.XTestFakeButtonEvent(dpy, 1, 1)
                    lib.XFlush(dpy)
                    time.sleep(0.05)
                    lib.XTestFakeButtonEvent(dpy, 1, 0)
                    lib.XFlush(dpy)
                time.sleep(0.09)
        except Exception:
            pass
    if blocking:
        work()
    else:
        threading.Thread(target=work, daemon=True).start()


# ---- really type text (SendInput unicode) ----------------------------------
if IS_WINDOWS:
    PUL = ctypes.POINTER(ctypes.c_ulong)


    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", PUL)]


    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", PUL)]


    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]


    class _INPUTunion(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT),
                    ("hi", HARDWAREINPUT)]


    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUTunion)]



INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002


def _send_unicode(ch, up=False):
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki = KEYBDINPUT(0, ord(ch) & 0xFFFF, flags, 0, None)
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _type_sync(text: str, enter_after=False):
    try:
        if not IS_WINDOWS:
            _type_linux(text, enter_after)
            return
        for ch in text:
            _send_unicode(ch)
            _send_unicode(ch, up=True)
            time.sleep(0.022)
        if enter_after:
            time.sleep(0.15)
            VK_RETURN = 0x0D
            inp = INPUT()
            inp.type = INPUT_KEYBOARD
            inp.union.ki = KEYBDINPUT(VK_RETURN, 0, 0, 0, None)
            ctypes.windll.user32.SendInput(
                1, ctypes.byref(inp), ctypes.sizeof(INPUT))
            time.sleep(0.05)
            inp = INPUT()
            inp.type = INPUT_KEYBOARD
            inp.union.ki = KEYBDINPUT(VK_RETURN, 0, KEYEVENTF_KEYUP,
                                      0, None)
            ctypes.windll.user32.SendInput(
                1, ctypes.byref(inp), ctypes.sizeof(INPUT))
    except Exception:
        pass


def type_text(text: str, enter_after=False, blocking=False):
    """Types text into the focused control (with accents) and presses Enter."""
    if blocking:
        _type_sync(text, enter_after)
    else:
        threading.Thread(target=_type_sync, args=(text, enter_after),
                         daemon=True).start()


# ----------------------------------------------------------------------------
# LINUX (X11): mouse/keyboard without dependencies (libX11); xdotool for unicode
# ----------------------------------------------------------------------------
_x11_lib = None
_x11_disp = None


def _x11():
    global _x11_lib, _x11_disp
    if _x11_lib is None:
        import ctypes.util
        path = ctypes.util.find_library("X11")
        if not path:
            raise RuntimeError("libX11 not found")
        lib = ctypes.CDLL(path)
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XDefaultRootWindow.restype = ctypes.c_ulong
        lib.XWarpPointer.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                     ctypes.c_uint] + [ctypes.c_int] * 6
        lib.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                             ctypes.c_int]
        lib.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                          ctypes.c_int, ctypes.c_ulong]
        lib.XFlush.argtypes = [ctypes.c_void_p]
        lib.XStringToKeysym.argtypes = [ctypes.c_char_p]
        lib.XStringToKeysym.restype = ctypes.c_ulong
        lib.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        lib.XKeysymToKeycode.restype = ctypes.c_uint
        lib.XQueryPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                      ctypes.POINTER(ctypes.c_ulong),
                                      ctypes.POINTER(ctypes.c_ulong),
                                      ctypes.POINTER(ctypes.c_int),
                                      ctypes.POINTER(ctypes.c_int),
                                      ctypes.POINTER(ctypes.c_int),
                                      ctypes.POINTER(ctypes.c_int),
                                      ctypes.POINTER(ctypes.c_uint)]
        _x11_lib = lib
    if _x11_disp is None:
        _x11_disp = _x11_lib.XOpenDisplay(None)
        if not _x11_disp:
            raise RuntimeError("Could not open the X11 display")
    return _x11_lib, _x11_disp


def mouse_scroll(delta):
    """Mouse wheel (delta>0 = up; delta<0 = down)."""
    if IS_WINDOWS:
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, delta, 0)
        return
    try:
        lib, dpy = _x11()
        btn = 4 if delta > 0 else 5
        n = max(1, min(abs(delta) // 120 or 1, 10))
        for _ in range(n):
            lib.XTestFakeButtonEvent(dpy, btn, 1)
            lib.XFlush(dpy)
            lib.XTestFakeButtonEvent(dpy, btn, 0)
            lib.XFlush(dpy)
            time.sleep(0.05)
    except Exception:
        pass


def _type_linux(text, enter_after):
    """Types on Linux: xdotool (correct unicode) or XTest for ASCII."""
    lib, dpy = _x11()
    if text:
        try:
            subprocess.run(["xdotool", "type", "--delay", "22", "--", text],
                           timeout=60, check=True)
        except Exception:
            for ch in text:
                ks = lib.XStringToKeysym(ch.encode())
                kc = lib.XKeysymToKeycode(dpy, ks) if ks else 0
                if kc:
                    lib.XTestFakeKeyEvent(dpy, kc, 1, 0)
                    lib.XFlush(dpy)
                    lib.XTestFakeKeyEvent(dpy, kc, 0, 0)
                    lib.XFlush(dpy)
                time.sleep(0.022)
    if enter_after:
        time.sleep(0.15)
        kc = lib.XKeysymToKeycode(dpy, lib.XStringToKeysym(b"Return"))
        lib.XTestFakeKeyEvent(dpy, kc, 1, 0)
        lib.XFlush(dpy)
        time.sleep(0.05)
        lib.XTestFakeKeyEvent(dpy, kc, 0, 0)
        lib.XFlush(dpy)


EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF"
    "\u2190-\u21FF\u2B00-\u2BFF\uFE0F]"
)


def clean_for_tts(text: str) -> str:
    text = EMOJI_RE.sub("", text)
    text = re.sub(r"[*_`#>|]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:300]


# ----------------------------------------------------------------------------
def api_call_tools(messages):
    """API call with tool_calls support (returns the full dict)."""
    last = None
    # Z.ai's free tier rate-limits aggressively (429 / code 1305):
    # retry with a long, growing backoff before giving up.
    for attempt in range(6):
        body = {
            "model": MODEL_CANDIDATES[0],
            "messages": messages,
            "tools": TOOLS,
            "tool_choice": "auto",
            "max_tokens": 500,
            "temperature": 0.7,
        }
        if THINKING_OFF:
            body["thinking"] = {"type": "disabled"}
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            API_URL, data=payload, method="POST",
            headers={"Authorization": f"Bearer {API_KEY}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8"))
                msg = err.get("error", {}).get("message", "")
            except Exception:
                msg = str(e)
            last = f"{e.code}: {msg}"
            if e.code in (401, 403):
                raise RuntimeError(
                    "your API key was rejected by the provider (error "
                    f"{e.code}). Reopen the settings and enter a valid key.")
            if e.code in (429, 500, 503):
                time.sleep(min(60, 5 * (2 ** attempt)))  # 5,10,20,40,60s
                continue
            raise RuntimeError(last)
        except RuntimeError:
            raise
        except Exception as e:
            last = str(e)
            time.sleep(min(30, 3 * (attempt + 1)))
    raise RuntimeError("the AI service is overloaded right now "
                       "(rate limit). Wait a minute and try again.")


# ----------------------------------------------------------------------------
# SCREEN CAPTURE (native ctypes/GDI — the antivirus blocked PowerShell)
# ----------------------------------------------------------------------------
if IS_WINDOWS:
    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]


    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER),
                    ("bmiColors", wintypes.DWORD * 3)]



def _virtual_screen():
    if not IS_WINDOWS:
        return 0, 0, 0, 0
    u32 = ctypes.windll.user32
    vsx, vsy = u32.GetSystemMetrics(76), u32.GetSystemMetrics(77)
    vsw, vsh = u32.GetSystemMetrics(78), u32.GetSystemMetrics(79)
    if vsw <= 0 or vsh <= 0:
        vsx, vsy = 0, 0
        vsw, vsh = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    return vsx, vsy, vsw, vsh


def _capture_gdi(vsx, vsy, vsw, vsh):
    """Captures via GDI. Returns (w, h, top-down rgb_bytes)."""
    u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
    hdc = u32.GetDC(0)
    mem = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, vsw, vsh)
    old = g32.SelectObject(mem, bmp)
    SRCCOPY, CAPTUREBLT = 0x00CC0020, 0x40000000
    g32.BitBlt(mem, 0, 0, vsw, vsh, hdc, vsx, vsy, SRCCOPY | CAPTUREBLT)

    bi = BITMAPINFO()
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = vsw
    bi.bmiHeader.biHeight = -vsh          # top-down
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 24
    bi.bmiHeader.biCompression = 0        # BI_RGB
    stride = ((vsw * 3 + 3) // 4) * 4     # rows aligned to 4 bytes
    buf = ctypes.create_string_buffer(stride * vsh)
    g32.GetDIBits(mem, bmp, 0, vsh, buf, ctypes.byref(bi), 0)  # BGR

    g32.SelectObject(mem, old)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mem)
    u32.ReleaseDC(0, hdc)

    # remove padding and convert BGR -> RGB
    out = bytearray(vsw * vsh * 3)
    src = memoryview(buf.raw)
    for y in range(vsh):
        srow = src[y * stride: y * stride + vsw * 3]
        row = bytearray(vsw * 3)
        row[0::3] = srow[2::3]   # R
        row[1::3] = srow[1::3]   # G
        row[2::3] = srow[0::3]   # B
        out[y * vsw * 3:(y + 1) * vsw * 3] = row
    return vsw, vsh, bytes(out)


def _png_encode(w, h, rgb):
    """Minimal PNG encoder (8-bit RGB) using pure zlib."""
    raw = bytearray()
    row_len = w * 3
    for y in range(h):
        raw += b"\x00" + rgb[y * row_len:(y + 1) * row_len]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
            chunk(b"IEND", b""))


def _decimate(rgb, w, h, f):
    """Shrinks the image by integer factor f (takes 1 pixel every f)."""
    nw, nh = w // f, h // f
    out = bytearray(nw * nh * 3)
    for y in range(nh):
        srow = rgb[(y * f) * w * 3:(y * f) * w * 3 + w * 3]
        r = srow[0::3][::f]
        g = srow[1::3][::f]
        b = srow[2::3][::f]
        n = min(len(r), nw)
        inter = bytearray(n * 3)
        inter[0::3] = r[:n]
        inter[1::3] = g[:n]
        inter[2::3] = b[:n]
        out[y * nw * 3:y * nw * 3 + n * 3] = inter
    return nw, nh, bytes(out)


def take_screenshot():
    """Screenshot of the screen -> {'b64','w','h','left','top','vw','vh'} (PNG)."""
    vsx, vsy, vsw, vsh = _virtual_screen()
    rgb = None
    try:
        from PIL import ImageGrab  # optional (pip install pillow)
        im = ImageGrab.grab(all_screens=IS_WINDOWS).convert("RGB")
        w, h = im.size
        rgb = im.tobytes()
    except Exception:
        rgb = None
    if rgb is None:
        if not IS_WINDOWS:
            raise RuntimeError("On Linux, install Pillow so I can see "
                               "the screen: pip install pillow")
        w, h, rgb = _capture_gdi(vsx, vsy, vsw, vsh)
    if not IS_WINDOWS:
        vsx, vsy, vsw, vsh = 0, 0, w, h

    # shrink to fit the API (target width ~1280)
    f = max(1, (w + 1279) // 1280)
    if f > 1:
        w, h, rgb = _decimate(rgb, w, h, f)

    png = _png_encode(w, h, rgb)
    return {"b64": base64.b64encode(png).decode(), "w": w, "h": h,
            "left": vsx, "top": vsy, "vw": vsw, "vh": vsh}


def _post_vision(content_parts, max_tokens=500):
    """Calls the vision model (retries on 429 with a long backoff)."""
    last = None
    # Z.ai's free vision model is often overloaded (429 / code 1305):
    # retry patiently before reporting failure to the user.
    for attempt in range(6):
        body = {
            "model": VISION_MODEL,
            "messages": [{"role": "user", "content": content_parts}],
            "max_tokens": max_tokens,
        }
        if THINKING_OFF:
            body["thinking"] = {"type": "disabled"}
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            API_URL, data=payload, method="POST",
            headers={"Authorization": f"Bearer {API_KEY}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"].get("content", "")
        except urllib.error.HTTPError as e:
            body = b""
            try:
                body = e.read()
            except Exception:
                pass
            last = f"{e.code}: {body.decode('utf-8', 'ignore')[:120]}"
            if e.code in (429, 500, 503):
                time.sleep(min(60, 5 * (2 ** attempt)))  # 5,10,20,40,60s
                continue
            raise RuntimeError(f"vision model failed ({last})")
        except Exception as e:
            last = str(e)
            time.sleep(min(30, 3 * (attempt + 1)))
    raise RuntimeError("the vision service is overloaded right now "
                       "(rate limit). Wait a minute and try again.")


def _try_parse_json(s):
    """Several tolerant parsing strategies."""
    try:
        return json.loads(s)
    except Exception:
        pass
    c = re.sub(r",\s*([}\]])", r"\1", s)          # leftover commas
    try:
        return json.loads(c)
    except Exception:
        pass
    try:
        import ast
        return ast.literal_eval(c)                # Python style
    except Exception:
        pass
    c2 = re.sub(r"'([^'\\]*)'", r'"\1"', c)       # single quotes -> double quotes
    try:
        return json.loads(c2)
    except Exception:
        pass
    c3 = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)",
                r'\1"\2"\3', c2)                  # unquoted keys
    try:
        return json.loads(c3)
    except Exception:
        pass
    return None


def _extract_json(text, prefer_key=None):
    """Extracts the first valid dict from the model's response."""
    planos = []
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        obj = _try_parse_json(m.group(0))
        if isinstance(obj, dict):
            if prefer_key and prefer_key in obj:
                return obj
            planos.append(obj)
    if planos:
        return planos[0]
    # 2) largest brace block (nested JSON)
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        obj = _try_parse_json(m.group(0))
        if isinstance(obj, dict):
            return obj
    raise ValueError("Invalid JSON from model: " +
                     text[:150].replace("\n", " "))


def vision_decide(goal, log, shot):
    """Asks the vision model which action to take. Coordinates 0-1000."""
    prompt = (
        "You control the user's PC (Windows) for the assistant Lumi.\n"
        f"GOAL: {goal}\n"
        f"ACTIONS ALREADY DONE: {log or 'none'}\n"
        f"The image is a screenshot of the screen RIGHT NOW ({shot['w']}x{shot['h']}).\n"
        "Reply ONLY with a valid JSON, nothing outside it:\n"
        '{"action":"click"|"double"|"write"|"enter"|"done"|"failed",'
        '"x":<int 0-1000>,"y":<int 0-1000>,"text":"...",'
        '"reply":"<short sentence in English for the user>"}\n'
        "- x,y are NORMALIZED coordinates from 0 to 1000 pointing at the CENTER "
        "of the element in the image.\n"
        "- write: click on the field (x,y) and text = what to type.\n"
        "- done: only if the goal already appears fulfilled on the screen.\n"
        "- failed: if the target does not exist or is impossible; explain in "
        "reply.")
    content = _post_vision([
        {"type": "image_url",
         "image_url": {"url": f"data:image/jpeg;base64,{shot['b64']}"}},
        {"type": "text", "text": prompt},
    ])
    # raw response saved for diagnostics
    try:
        with open(os.path.join(os.environ["TEMP"], "lumi_vision_raw.txt"),
                  "w", encoding="utf-8") as f:
            f.write(content)
    except Exception:
        pass
    return _extract_json(content, prefer_key="action")


def vision_describe(shot):
    content = _post_vision([
        {"type": "image_url",
         "image_url": {"url": f"data:image/jpeg;base64,{shot['b64']}"}},
        {"type": "text", "text":
            "Briefly describe what is on this PC screen, in English, "
            "in at most 3 short sentences. Mention visible windows "
            "and buttons."},
    ], max_tokens=200)
    return content.strip()


def vision_locate(alvo, shot):
    """Asks the vision model for the element's BOX (bounding box).
    Returns a dict with x1,y1,x2,y2 normalized 0-1000 (and action='failed')."""
    NL = chr(10)
    Q = chr(34)
    prompt = (
        "The image is a screenshot of the user's PC screen "
        f"({shot['w']}x{shot['h']})." + NL +
        f"LOCATE the element: {alvo}" + NL +
        "Reply ONLY with a valid JSON, nothing outside it:" + NL +
        "{" + Q + "action" + Q + ":" + Q + "ok" + Q + "," + Q + "box" + Q +
        ":[<x1>,<y1>,<x2>,<y2>]," + Q + "reply" + Q + ":" + Q +
        "<short sentence in English>" + Q + "}" + NL +
        "- box = corners of the SMALLEST rectangle containing the ENTIRE element, "
        "NORMALIZED coordinates from 0 to 1000 (x1,y1 = top-left "
        "corner; x2,y2 = bottom-right corner)." + NL +
        "- If it includes text/button, cover the whole element without "
        "leaving much extra space." + NL +
        "- If the element does NOT exist on screen, reply with failed and "
        "in the reply say what similar thing you see, if any.")
    content = _post_vision([
        {"type": "image_url",
         "image_url": {"url": "data:image/jpeg;base64," + shot["b64"]}},
        {"type": "text", "text": prompt},
    ])
    try:
        with open(os.path.join(os.environ["TEMP"], "lumi_vision_raw.txt"),
                  "w", encoding="utf-8") as f:
            f.write(content)
    except Exception:
        pass
    return _extract_json(content, prefer_key="action")


def _to_real(x_norm, y_norm, shot):
    """Converts the model's normalized coords (0-1000) into real pixels."""
    rx = int(shot["left"] + float(x_norm) / 1000.0 * shot["vw"])
    ry = int(shot["top"] + float(y_norm) / 1000.0 * shot["vh"])
    rx = max(shot["left"], min(rx, shot["left"] + shot["vw"] - 1))
    ry = max(shot["top"], min(ry, shot["top"] + shot["vh"] - 1))
    return rx, ry


# ----------------------------------------------------------------------------
# VOICE (TTS)
# ----------------------------------------------------------------------------
class Speaker:
    def __init__(self):
        self.q = queue.Queue()
        self.busy = False
        threading.Thread(target=self._worker, daemon=True).start()

    def say(self, text):
        text = clean_for_tts(text)
        if text:
            self.q.put(text)

    def _worker(self):
        engine = None
        try:
            import pyttsx3  # opcional
            engine = pyttsx3.init()
            for v in engine.getProperty("voices"):
                vid = (getattr(v, "id", "") or "") + \
                      (getattr(v, "name", "") or "")
                if "en" in vid.lower() or "english" in vid.lower() \
                        or "zira" in vid.lower() or "david" in vid.lower():
                    engine.setProperty("voice", v.id)
                    break
            engine.setProperty("rate", 178)
        except Exception:
            engine = None

        while True:
            text = self.q.get()
            self.busy = True
            try:
                if engine is not None:
                    engine.say(text)
                    engine.runAndWait()
                elif IS_WINDOWS:
                    ps = ("Add-Type -AssemblyName System.Speech; "
                          "$s = New-Object "
                          "System.Speech.Synthesis.SpeechSynthesizer; "
                          "$v = $s.GetInstalledVoices() | "
                          "Where-Object { $_.VoiceInfo.Culture.Name -like "
                          "'en*' } | Select-Object -First 1; "
                          "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
                          "$s.Rate = 2; "
                          f"$s.Speak('{text.replace(chr(39), chr(39) * 2)}'); "
                          "$s.Dispose()")
                    subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                   timeout=90, creationflags=0x08000000)
                else:
                    subprocess.run(["espeak", "-v", "en-us", text],
                                   timeout=60)
            except Exception:
                pass
            finally:
                self.busy = False


# ----------------------------------------------------------------------------
# WEBCAM (optional)
# ----------------------------------------------------------------------------
class EyeTracker:
    def __init__(self):
        self.look = {"x": 0, "y": 0}
        self.active = False
        self.error = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self.active:
            return True, "The webcam is already on!"
        self.error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        time.sleep(1.2)
        if self.error:
            return False, self.error
        return True, "Camera on! I am looking at you."

    def stop(self):
        self._stop.set()
        self.active = False
        self.look["x"] = self.look["y"] = 0

    def _run(self):
        try:
            import cv2  # optional
        except Exception:
            self.error = ("I need the opencv-python package to see you. "
                          "Install it with:  pip install opencv-python")
            return
        cap = None
        try:
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                self.error = "I could not find any connected webcam."
                return
            cascade = cv2.CascadeClassifier(
                cv2.data.haarcascades +
                "haarcascade_frontalface_default.xml")
            self.active = True
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.2)
                    continue
                frame = cv2.resize(frame, (320, 240))
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = cascade.detectMultiScale(gray, 1.2, 5,
                                                 minSize=(60, 60))
                if len(faces) > 0:
                    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                    cx, cy = x + w / 2, y + h / 2
                    self.look["x"] = max(-1, min(1, (cx - 160) / 120))
                    self.look["y"] = max(-1, min(1, (cy - 100) / 100))
                else:
                    self.look["x"] *= 0.9
                    self.look["y"] *= 0.9
                time.sleep(0.08)
        except Exception as e:
            self.error = f"Webcam error: {e}"
        finally:
            self.active = False
            if cap is not None:
                cap.release()


# ----------------------------------------------------------------------------
# RESPONSE EMOTION
# ----------------------------------------------------------------------------
HAPPY_W = ["cool", "great", "nice", "thanks", "😄", "😊", "🎉", "❤",
           "haha", "lol", "congrats", "success"]
SAD_W = ["sorry", "my bad", "sad", "unfortunately", "error", "failed"]
SURPRISED_W = ["wow", "whoa", "oh my", "?!", "amazing", "unbelievable"]


def detect_emotion(text: str) -> str:
    t = text.lower()
    if any(w in t for w in SAD_W):
        return "sad"
    if any(w in t for w in SURPRISED_W):
        return "surprised"
    if any(w in t for w in HAPPY_W):
        return "happy"
    return "neutral"


# ----------------------------------------------------------------------------
# PIXEL PET
# ----------------------------------------------------------------------------
PET_W, PET_H = 96, 128
PX = 4
GW, GH = 16, 23
BODY = "#F5F5F0"
OUTLINE = "#1E1E1E"
INK = "#1E1E1E"
CYAN = "#22D8EE"
CYAN_DARK = "#0E8FA6"
CLOUD = "#FFFFFF"
CLOUD_EDGE = "#8FB8DC"
MOUTH = "#5D4037"
TEAR = "#6FB7FF"
GRAY = "#BDBDBD"
CUR_W, CUR_H = 64, 72

# Cursor sprite (arrow): X = dark outline, # = cyan fill
ARROW = [
    "X..........",
    "XX.........",
    "X#X........",
    "X##X.......",
    "X###X......",
    "X####X.....",
    "X#####X....",
    "X######X...",
    "X#######X..",
    "X########X.",
    "X#####XXXXX",
    "X##X###X...",
    "X#X.X###X..",
    "XX..X###X..",
    "X....X###X.",
    "......X##X.",
    "......X##X.",
    ".......XX..",
]
AX0, AY0 = 3, 3   # cursor offset inside the grid


class LumiApp:
    def __init__(self):
        # MAIN WINDOW = the little chat window (normal, interactive)
        self.root = tk.Tk()
        self.root.title("Lumi — your assistant")
        self.root.geometry("400x540+60+100")
        self.root.configure(bg="#202020")
        self.root.protocol("WM_DELETE_WINDOW", self.hide_chat)

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()

        # ---------------- subsystems ----------------
        self.speaker = Speaker()
        self.eye = EyeTracker()
        self.ui_queue = queue.Queue()
        self.history = []
        self.click_mode = False
        self.pending_type = None     # text to type after the click
        self.perm_modes = {
            "see_screen": load_prefs().get("see_screen", "ask"),
            "press_enter_key": load_prefs().get("press_enter_key", "ask"),
        }

        # ---------------- PET (floating window) ----------------
        self.pet = tk.Toplevel(self.root)
        self.pet.overrideredirect(True)
        self.pet.attributes("-topmost", True)
        _set_transparent(self.pet)
        self.pet.configure(bg=TRANS)
        self.x = float(self.screen_w - PET_W - 80)
        self.y = float(self.screen_h - PET_H - 80)
        self.pet.geometry(f"{PET_W}x{PET_H}+{int(self.x)}+{int(self.y)}")
        self.canvas = tk.Canvas(self.pet, width=PET_W, height=PET_H,
                                bg=TRANS, highlightthickness=0)
        self.canvas.pack()

        self.base_expr = "happy"
        self.blink_until = 0
        self.next_blink = time.time() + random.uniform(2, 5)
        self.phase = 0.0
        self.facing = 1
        self.state = "idle"
        self.walk_target = None
        self.after_walk = None
        self.bubble_text = None
        self.bubble_until = 0
        self.walk_paused = False
        self.next_idle_action = time.time() + random.uniform(6, 10)
        self.click_target = None

        # ---------------- click overlay (full screen) ----------------
        self.overlay = tk.Toplevel(self.root)
        self.overlay.overrideredirect(True)
        self.overlay.geometry(f"{self.screen_w}x{self.screen_h}+0+0")
        self.overlay.attributes("-topmost", True)
        _set_transparent(self.overlay)
        self.ov = tk.Canvas(self.overlay, bg=TRANS, highlightthickness=0)
        self.ov.pack(fill="both", expand=True)
        self.overlay.withdraw()
        self.overlay.bind("<Button-1>", self._on_overlay_click)
        self.overlay.bind("<Escape>", self._cancel_click_mode)
        self.root.bind("<Escape>", self._cancel_click_mode)
        self.pet.bind("<Escape>", self._cancel_click_mode)
        self._select_deadline = 0.0

        # pointing-mode instruction banner (small opaque window)
        self.banner = tk.Toplevel(self.root)
        self.banner.overrideredirect(True)
        self.banner.attributes("-topmost", True)
        self.banner.configure(bg="#1E1E1E")
        tk.Label(self.banner,
                 text=">>  Click the target  (ESC cancels)  <<",
                 bg="#1E1E1E", fg="white",
                 font=("Courier New", 13, "bold"),
                 padx=16, pady=10).pack()
        self.banner.withdraw()

        # ---------------- pet interaction ----------------
        self.canvas.bind("<Button-1>", self._on_pet_press)
        self.canvas.bind("<B1-Motion>", self._on_pet_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_pet_release)
        self.canvas.bind("<Button-3>", self._show_menu)
        self._drag = None

        self.menu = tk.Menu(self.root, tearoff=0, font=("Courier New", 10))
        self.menu.add_command(label="💬  Chat", command=self.show_chat)
        self.menu.add_command(label="🤖  Agent mode (task + max steps)",
                              command=self.open_agent_window)
        self.menu.add_command(label="👆  Click where I point",
                              command=self.start_click_mode)
        self.menu.add_command(label="🕹  Floating cursor",
                              command=self.toggle_float_cursor)
        self.menu.add_command(label="📷  Look at me (webcam)",
                              command=self.toggle_webcam)
        self.menu.add_command(label="⚙  Configure AI (provider/key)",
                              command=lambda: config_dialog(self.root))
        self.menu.add_command(label="🚶  Pause walking",
                              command=self.toggle_walk)
        self.menu.add_separator()
        self.menu.add_command(label="❌  Quit", command=self.quit)

        # ---------------- mini floating cursor ----------------
        self.cursor_win = None

        # ---------------- chat UI ----------------
        self._build_chat()

        self.tick()
        self.pet.after(700, lambda: self.show_bubble("Hi! I'm Lumi"))
        self.pet.after(1000, lambda: self.speaker.say(
            "Hi! I'm Lumi. You can ask: click here, write a text, "
            "or open the floating cursor."))

    # =====================================================================
    # CHAT WINDOW (message balloons + pill input)
    # =====================================================================
    UI_FONT = "Segoe UI"

    def _build_chat(self):
        self.root.configure(bg="#16161C")
        header = tk.Frame(self.root, bg="#1C1C24")
        header.pack(fill="x")
        tk.Label(header, text="☁ LUMI ☁", bg="#1C1C24", fg="#22D8EE",
                 font=(self.UI_FONT, 15, "bold")).pack(pady=8)

        # scrollable canvas that holds the message balloons
        wrap = tk.Frame(self.root, bg="#16161C")
        wrap.pack(fill="both", expand=True, padx=8, pady=(8, 2))
        self.chat_canvas = tk.Canvas(wrap, bg="#16161C",
                                     highlightthickness=0, bd=0)
        self.chat_scroll = tk.Scrollbar(wrap, command=self.chat_canvas.yview,
                                        width=10)
        self.chat_canvas.configure(yscrollcommand=self.chat_scroll.set)
        self.chat_scroll.pack(side="right", fill="y")
        self.chat_canvas.pack(side="left", fill="both", expand=True)
        self.chat_canvas.bind("<Configure>",
                              lambda e: self._redraw_chat(keep_scroll=False))
        self.chat_items = []          # list of [who, text]
        self._tw_after = None
        self._tw_index = None         # index of the message being typed

        def _wheel(e):
            self.chat_canvas.yview_scroll(-1 * (e.delta // 120), "units")
        self.chat_canvas.bind("<MouseWheel>", _wheel)

        # pill-shaped input bar with a round send button
        pill = tk.Canvas(self.root, height=52, bg="#16161C",
                         highlightthickness=0, bd=0)
        pill.pack(fill="x", padx=8, pady=(6, 0))
        self.pill = pill
        self.entry = tk.Entry(
            pill, bg="#26262F", fg="#F2F2F2", relief="flat",
            insertbackground="#22D8EE", font=(self.UI_FONT, 11),
            highlightthickness=0)
        self.entry.bind("<Return>", lambda e: self.send_message())
        self.entry.bind("<Control-a>", lambda e: (self.entry.select_range(0,
                                                                       "end"),
                                                  "break")[1])
        self.entry.bind("<Button-3>", lambda e: self._entry_menu(e))

        # round send button drawn on the canvas
        pill.bind("<Configure>", lambda e: self._layout_pill())
        pill.bind("<Button-1>", self._pill_click)
        pill.bind("<Motion>", self._pill_hover)
        pill.bind("<Leave>", lambda e: self._pill_btn_fill("#3A3A46"))
        self._pill_hovering = False

        self._placeholder = "Type a message..."
        self._has_placeholder = True
        self.entry.insert(0, self._placeholder)
        self.entry.config(fg="#6E6E7A")
        self.entry.bind("<FocusIn>", self._clear_placeholder)
        self.entry.bind("<FocusOut>", self._put_placeholder)

        tk.Label(self.root,
                 text="🤖 agent mode: right click me on screen, "
                      "or type 'agent: <task>'",
                 bg="#16161C", fg="#5A5A66",
                 font=(self.UI_FONT, 8)).pack(pady=(2, 6))

        self._chat_append("sys",
                          "Try 'open notepad', 'click the send button', "
                          "'write good morning and press enter', 'what do "
                          "you see on screen?', 'point' or 'agent: open "
                          "the calculator and type 2+2'")

    def _entry_menu(self, e):
        m = tk.Menu(self.root, tearoff=0, font=(self.UI_FONT, 9))
        m.add_command(label="Paste", command=lambda: self.entry.event_generate(
            "<<Paste>>"))
        m.add_command(label="Copy", command=lambda: self.entry.event_generate(
            "<<Copy>>"))
        m.tk_popup(e.x_root, e.y_root)

    def _layout_pill(self):
        pill = self.pill
        w = pill.winfo_width()
        h = 52
        pill.delete("pill", "btn")
        if w < 60:
            return
        # rounded background
        r = 16
        x1, y1, x2, y2 = 0, 2, w - 10, h - 2
        pts = (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1)
        pill.create_polygon(pts, smooth=True, fill="#26262F", outline="",
                            tags="pill")
        # entry inside the pill
        btn_d = 38                     # button diameter
        ex1, ex2 = 14, w - 14 - btn_d
        pill.create_window(ex1, h // 2, window=self.entry, width=ex2 - ex1,
                           height=30, tags="pill", anchor="w")
        self.entry.configure(justify="left")
        # round send button
        cx = w - 14 - btn_d / 2
        cy = h / 2
        fill = "#22D8EE" if self._pill_hovering else "#3A3A46"
        pill.create_oval(cx - btn_d / 2, cy - btn_d / 2,
                         cx + btn_d / 2, cy + btn_d / 2,
                         fill=fill, outline="", tags="btn")
        pill.create_text(cx, cy, text="➤", fill="#0E1B1E" if
                         self._pill_hovering else "#9A9AA6",
                         font=(self.UI_FONT, 13, "bold"), tags="btn")
        self._btn_center = (cx, cy, btn_d / 2)

    def _pill_hover(self, e):
        cx, cy, r = getattr(self, "_btn_center", (0, 0, 0))
        inside = (e.x - cx) ** 2 + (e.y - cy) ** 2 <= r * r
        if inside != self._pill_hovering:
            self._pill_hovering = inside
            self._layout_pill()

    def _pill_btn_fill(self, color):
        self._pill_hovering = False
        self._layout_pill()

    def _pill_click(self, e):
        cx, cy, r = getattr(self, "_btn_center", (0, 0, 0))
        if (e.x - cx) ** 2 + (e.y - cy) ** 2 <= r * r:
            self.send_message()
        else:
            self.entry.focus_set()

    def show_chat(self):
        self.root.deiconify()
        self.root.lift()
        self.entry.focus_set()

    def hide_chat(self):
        self.root.withdraw()
        self.show_bubble("Back when you call!")

    def _clear_placeholder(self, _ev=None):
        if self._has_placeholder:
            self.entry.delete(0, "end")
            self.entry.config(fg="white")
            self._has_placeholder = False

    def _put_placeholder(self, _ev=None):
        if not self.entry.get():
            self.entry.insert(0, self._placeholder)
            self.entry.config(fg="#777777")
            self._has_placeholder = True

    def _round_rect(self, c, x1, y1, x2, y2, r, fill, tags=()):
        pts = (x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1)
        return c.create_polygon(pts, smooth=True, fill=fill, outline="",
                                tags=tags)

    def _chat_append(self, who, text, typewriter=False):
        # finish any pending typewriter first
        if self._tw_after is not None and self._tw_index is not None:
            try:
                self.root.after_cancel(self._tw_after)
            except Exception:
                pass
            self.chat_items[self._tw_index][1] = self._tw_full
            self._tw_after = None
            self._tw_index = None

        self.chat_items.append([who, text])
        idx = len(self.chat_items) - 1
        if typewriter and who in ("you", "lumi"):
            self._tw_index = idx
            self._tw_full = text
            self.chat_items[idx][1] = ""
            self._tw_pos = [0]

            def step():
                if self._tw_index is None:
                    return
                end = min(self._tw_pos[0] + 2, len(self._tw_full))
                self._tw_pos[0] = end
                self.chat_items[idx][1] = self._tw_full[:end]
                self._redraw_chat()
                if end < len(self._tw_full):
                    self._tw_after = self.root.after(16, step)
                else:
                    self.chat_items[idx][1] = self._tw_full
                    self._tw_after = None
                    self._tw_index = None
                    self._redraw_chat()
            step()
        else:
            self._redraw_chat()

    def _redraw_chat(self, keep_scroll=True):
        c = self.chat_canvas
        c.delete("all")
        w = max(c.winfo_width(), 320)
        pad = 10
        bubble_max = w * 0.72
        font_you = tkfont.Font(family=self.UI_FONT, size=10)
        font_sys = tkfont.Font(family=self.UI_FONT, size=8, slant="italic")
        styles = {
            "you": (font_you, "#EAF4FF", "#2E4A7A", "#6FA8DC"),
            "lumi": (font_you, "#F0F7E6", "#2F4A2C", "#AED581"),
        }
        y = 8
        for i, (who, text) in enumerate(self.chat_items):
            if who == "sys":
                txt = c.create_text(w // 2, y, text=f"— {text} —",
                                    font=font_sys, fill="#8A8A96",
                                    width=w - 2 * pad - 20, justify="center")
                bb = c.bbox(txt)
                y = bb[3] + 10
                continue
            font, fg, bg, namecol = styles[who]
            # word wrap to fit the bubble
            words = text.split(" ")
            lines, cur = [], ""
            for word in words:
                trial = (cur + " " + word).strip()
                if font.measure(trial) <= bubble_max - 24 or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur or " ")
            lw = max(font.measure(ln) for ln in lines)
            bw = min(lw + 24, bubble_max)
            bh = len(lines) * font.metrics("linespace") + 18
            if who == "you":
                x2 = w - pad - 12
                x1 = x2 - bw
            else:
                x1 = pad + 12
                x2 = x1 + bw
            name = "You" if who == "you" else "Lumi"
            c.create_text(x1 if who == "lumi" else x2, y,
                          text=name, font=tkfont.Font(
                              family=self.UI_FONT, size=8, weight="bold"),
                          fill=namecol,
                          anchor="nw" if who == "lumi" else "ne")
            y += 14
            self._round_rect(c, x1, y, x2, y + bh, 12, bg)
            c.create_text((x1 + x2) / 2, y + bh / 2, text="\n".join(lines),
                          font=font, fill=fg, justify="left")
            y += bh + 10
        total = y + 16
        c.configure(scrollregion=(0, 0, w, total))
        c.yview_moveto(1.0)

    # =====================================================================
    # EXECUTABLE COMMANDS (interpreted before the API)
    # =====================================================================
    CLICK_WORDS = ("click", "click on", "press the button", "press ok",
                   "press enter")
    TYPE_WORDS = ("write", "type", "type in", "enter text")

    def try_command(self, text):
        """Instant shortcuts. False = goes to the chat with tools."""
        t = text.lower().strip()

        # ---- agent mode ----
        if t == "agent mode" or t == "agent":
            self.open_agent_window()
            return True
        m = re.match(r"^agent(?: mode)?[:,]\s*(.+)$", t)
        if m:
            self.run_agent_task(m.group(1).strip(), 10)
            return True

        # ---- floating cursor ----
        if "cursor" in t:
            if any(w in t for w in ("float", "mini", "drop", "open",
                                    "activate", "create")):
                self.toggle_float_cursor()
                on = self.cursor_win is not None
                self._local_reply(
                    "Floating cursor on! Drag the little hand and click "
                    "it to click wherever it is." if on else
                    "Floating cursor closed.")
                return True

        # ---- manual pointing mode ----
        if re.search(r"\bpoint\b", t):
            self._local_reply("Pointing mode open: click the target on screen!")
            self.start_click_mode()
            return True

        # ---- click with explicit location (instant, no API) ----
        if any(w in t for w in self.CLICK_WORDS):
            double = "double" in t or "twice" in t
            m = (re.search(r'\(\s*(-?\d+)\s*[,;x ]\s*(-?\d+)\s*\)', t) or
                 re.search(r'x\s*=\s*(-?\d+)\D+y\s*=\s*(-?\d+)', t))
            if m:
                tx, ty = int(m.group(1)), int(m.group(2))
                self._guided_click(tx, ty, double=double)
                self._local_reply(f"Walking to ({tx}, {ty}) to click!")
                return True
            if "center" in t:
                tx, ty = self.screen_w // 2, self.screen_h // 2
                self._guided_click(tx, ty, double=double)
                self._local_reply("Going to click the center of the screen!")
                return True
            if "here" in t or "mouse" in t:
                mx, my = get_mouse_pos()
                self._guided_click(mx, my, double=double)
                self._local_reply("Clicked where your mouse is!")
                return True
            # no explicit location: let the model decide with the tools
            return False

        # ---- describe / look at the screen (direct) ----
        if re.search(r"(look\s+at\s+the\s+screen|what\s+do\s+you\s+(see|"
                     r"are\s*seeing)|describe\s+the\s+screen|"
                     r"screenshot\s+of\s+the\s+screen|what\s+is\s+on\s+the\s+screen)", t):
            self._describe_screen()
            return True

        return False

    def _local_reply(self, text):
        self._chat_append("lumi", text, typewriter=True)
        self.show_bubble(text[:36], secs=4)
        self.speaker.say(text)

    # =====================================================================
    # TOOLS (function calling) — the model decides and executes
    # =====================================================================
    # =====================================================================
    # PERMISSION TO SEE THE SCREEN
    # =====================================================================
    def _ask_permission(self, key, titulo, linha1, linha2):
        """True if allowed. If 'ask', opens the dialog (on the UI
        thread) and blocks the calling thread until answered."""
        modo = self.perm_modes.get(key, "ask")
        if modo == "always":
            return True
        if modo == "never":
            return False
        box = {"ev": threading.Event(), "allow": False}
        self.ui_queue.put(("perm", (box, key, titulo, linha1, linha2)))
        box["ev"].wait(timeout=180)
        return box["allow"]

    def _screen_permission(self):
        return self._ask_permission(
            "see_screen", "Lumi wants to see the screen",
            "Lumi needs to LOOK at the PC screen\nto do what you asked.",
            "It takes a screenshot and sends it to the AI.")

    def _enter_permission(self):
        """To call from a worker thread (tools)."""
        return self._ask_permission(
            "press_enter_key", "Lumi wants to press ENTER",
            "Lumi will press the ENTER key\non whatever is focused on screen.",
            "This may submit something (e.g. a message).")

    def _enter_permission_ui(self):
        """To call from the UI thread (guided flow): modal dialog."""
        modo = self.perm_modes.get("press_enter_key", "ask")
        if modo == "always":
            return True
        if modo == "never":
            return False
        box = {"ev": threading.Event(), "allow": False}
        win = self._build_perm_dialog(
            box, "press_enter_key", "Lumi wants to press ENTER",
            "Lumi will press the ENTER key\non whatever is focused on screen.",
            "This may submit something (e.g. a message).")
        self.root.wait_window(win)
        return box["allow"]

    def _shot_if_allowed(self):
        """Screenshot if allowed; None if the user denied."""
        if not self._screen_permission():
            return None
        return take_screenshot()

    def _build_perm_dialog(self, box, key, titulo, linha1, linha2):
        win = tk.Toplevel(self.root)
        win.title(titulo)
        win.configure(bg="#202020")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        try:
            if os.path.exists(ICON_PATH):
                win.iconbitmap(ICON_PATH)
        except Exception:
            pass
        tk.Label(win, text=linha1,
                 bg="#202020", fg="#AED581",
                 font=("Courier New", 10, "bold")).pack(padx=14, pady=(12, 6))
        tk.Label(win, text=linha2,
                 bg="#202020", fg="#9E9E9E",
                 font=("Courier New", 8)).pack(padx=14, pady=(0, 8))
        lembrar = tk.BooleanVar(value=False)
        tk.Checkbutton(win, text="Remember my choice",
                       variable=lembrar, bg="#202020", fg="#E0E0E0",
                       activebackground="#202020", activeforeground="#E0E0E0",
                       selectcolor="#353535",
                       font=("Courier New", 8)).pack(padx=14, pady=(0, 8))

        def escolha(tipo):
            box["allow"] = tipo in ("always", "once")
            if lembrar.get() and tipo in ("always", "never"):
                self.perm_modes[key] = tipo
                prefs = load_prefs()
                prefs[key] = tipo
                save_prefs(prefs)
            win.destroy()
            box["ev"].set()

        btns = tk.Frame(win, bg="#202020")
        btns.pack(padx=14, pady=(0, 12))
        tk.Button(btns, text="Always allow", width=14,
                  command=lambda: escolha("always"),
                  font=("Courier New", 8, "bold")).grid(row=0, column=0,
                                                        padx=3)
        tk.Button(btns, text="Just this once", width=10,
                  command=lambda: escolha("once"),
                  font=("Courier New", 8, "bold")).grid(row=0, column=1,
                                                        padx=3)
        tk.Button(btns, text="Never", width=8,
                  command=lambda: escolha("never"),
                  font=("Courier New", 8, "bold")).grid(row=0, column=2,
                                                        padx=3)
        win.protocol("WM_DELETE_WINDOW", lambda: escolha("close"))
        x0 = self.root.winfo_x() + 60
        y0 = self.root.winfo_y() + 60
        win.geometry(f"+{x0}+{y0}")
        return win

    def _show_perm_dialog(self, data):
        self._build_perm_dialog(*data)

    def exec_tool(self, name, args):
        """Runs a tool and returns the result (text) to the model."""
        try:
            if name == "look_screen":
                shot = self._shot_if_allowed()
                if shot is None:
                    return ("PERMISSION_DENIED: the user did not allow screen viewing. "
                            "Do not repeat the tool; explain.")
                return vision_describe(shot)

            if name == "click_on":
                alvo = str(args.get("description", ""))[:200]
                shot = self._shot_if_allowed()
                if shot is None:
                    return ("PERMISSION_DENIED: the user did not allow screen viewing. "
                            "Do not repeat the tool; explain.")
                dec = vision_decide(f"Click on the element: {alvo}", "", shot)
                if str(dec.get("action", "")).lower() == "failed":
                    return ("ELEMENT_NOT_FOUND: " +
                            str(dec.get("reply", ""))[:150])
                x, y = dec.get("x"), dec.get("y")
                if x is None or y is None:
                    return ("ELEMENT_NOT_FOUND: the vision model did not "
                            "return coordinates")
                rx, ry = _to_real(x, y, shot)
                self._quick_click_fx(rx, ry)
                real_mouse_click(rx, ry, blocking=True)
                return f"OK: clicked at ({rx}, {ry}) on target '{alvo}'"

            if name == "locate_on_screen":
                alvo = str(args.get("description", ""))[:200]
                shot = self._shot_if_allowed()
                if shot is None:
                    return ("PERMISSION_DENIED: the user did not allow screen viewing. "
                            "Do not repeat the tool; explain.")
                dec = vision_locate(alvo, shot)
                if str(dec.get("action", "")).lower() == "failed":
                    return ("ELEMENT_NOT_FOUND: " +
                            str(dec.get("reply", ""))[:150])
                caixa = dec.get("box")
                if (not isinstance(caixa, (list, tuple)) or
                        len(caixa) != 4):
                    return ("LOCATION_FAILED: the vision model did not "
                            "return the element box")
                try:
                    x1n, y1n, x2n, y2n = (float(v) for v in caixa)
                except (TypeError, ValueError):
                    return "LOCATION_FAILED: invalid box"
                if x2n < x1n:
                    x1n, x2n = x2n, x1n
                if y2n < y1n:
                    y1n, y2n = y2n, y1n
                ax1, ay1 = _to_real(x1n, y1n, shot)
                ax2, ay2 = _to_real(x2n, y2n, shot)
                cx, cy = (ax1 + ax2) // 2, (ay1 + ay2) // 2
                self._quick_click_fx(cx, cy)
                return (f"OK: '{alvo}' is in the box "
                        f"({ax1},{ay1})-({ax2},{ay2}) pixels; "
                        f"center=({cx},{cy}); "
                        f"size={ax2 - ax1}x{ay2 - ay1}px")

            if name == "click_at":
                rx = int(args.get("x", 0))
                ry = int(args.get("y", 0))
                self._quick_click_fx(rx, ry)
                real_mouse_click(rx, ry, double=bool(args.get("double")),
                                 blocking=True)
                return f"OK: clicked at ({rx}, {ry})"

            if name == "write_text":
                txt = str(args.get("text", ""))
                quer_enter = bool(args.get("press_enter_key"))
                if quer_enter and not self._enter_permission():
                    type_text(txt, enter_after=False, blocking=True)
                    return ("OK: typed the text, but the user did NOT "
                            "authorize pressing Enter. Do not insist.")
                type_text(txt, enter_after=quer_enter, blocking=True)
                msg = f"OK: typed '{txt[:40]}'"
                return msg + (" and pressed Enter" if quer_enter else "")

            if name == "press_enter":
                if not self._enter_permission():
                    return ("DENIED: the user did not authorize "
                            "pressing Enter. Do not insist.")
                type_text("", enter_after=True, blocking=True)
                return "OK: pressed Enter"

            if name == "scroll_page":
                delta = 120 * max(1, int(args.get("clicks", 3)))
                if str(args.get("direction", "down")).lower() in ("down",):
                    delta = -delta
                for _ in range(3):
                    mouse_scroll(delta // 3)
                    time.sleep(0.08)
                return "OK: scrolled the page"

            if name == "open_pointing_mode":
                self.ui_queue.put(("point", None))
                return ("OK: pointing mode open; the user will click the "
                        "target on screen")

            return f"unknown tool: {name}"
        except Exception as e:
            return f"ERROR in tool {name}: {e}"

    def chat_tool_loop(self, user_text):
        """Chat with tools: the model may call several, up to 8 rounds."""
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
        for h in self.history[-8:]:
            msgs.append(h)
        msgs.append({"role": "user", "content": user_text})
        try:
            for _ in range(8):
                data = api_call_tools(msgs)
                msg = data["choices"][0]["message"]
                tcs = msg.get("tool_calls")
                if not tcs:
                    return (msg.get("content") or "").strip() or "All done!"
                # passes along the assistant message with the tool requests
                clean = {"role": "assistant",
                         "content": msg.get("content") or "",
                         "tool_calls": tcs}
                msgs.append(clean)
                for tc in tcs:
                    fn = str(tc.get("function", {}).get("name", ""))
                    raw = tc.get("function", {}).get("arguments") or "{}"
                    try:
                        args = json.loads(raw)
                    except Exception:
                        args = _try_parse_json(raw) or {}
                    if not isinstance(args, dict):
                        args = {}
                    self.ui_queue.put(("agent", f"🛠 {fn}"))
                    result = self.exec_tool(fn, args)
                    msgs.append({"role": "tool",
                                 "tool_call_id": tc.get("id", ""),
                                 "content": str(result)[:800]})
                continue
            return ("I used several tools but didn't finish everything. "
                    "Want me to try again?")
        except Exception as e:
            return f"Error while using the tools ({e})"

    # =====================================================================
    # VISION AGENT (the model SEES the screen and acts)
    # =====================================================================
    def _start_vision_agent(self, goal, max_steps=4, open_point_on_fail=True):
        if getattr(self, "agent_busy", False):
            self._local_reply("Hold on, I'm still busy with the previous task!")
            return
        self.agent_busy = True
        self._agent_stop = False
        self.base_expr = "thinking"
        self.show_bubble("Looking at the screen...", secs=8)
        self._chat_append("sys", "👀 I'll look at the screen and do: " + goal)
        threading.Thread(target=self._vision_agent_work,
                         args=(goal, max_steps, open_point_on_fail),
                         daemon=True).start()

    def _vision_agent_work(self, goal, max_steps=4, open_point_on_fail=True):
        log = []
        try:
            for step in range(max_steps):
                if getattr(self, "_agent_stop", False):
                    self.ui_queue.put(("reply",
                                       "Stopped by the user, as requested."))
                    return
                self.ui_queue.put(
                    ("agent", f"Step {step + 1}/{max_steps}: "
                              "looking at the screen..."))
                shot = self._shot_if_allowed()
                if shot is None:
                    self.ui_queue.put(
                        ("reply", "You didn't let me see the screen, so "
                                  "I couldn't do it. Give me permission "
                                  "next time?"))
                    return
                dec = vision_decide(goal, "; ".join(log), shot)
                acao = str(dec.get("action", "")).lower().strip()
                resposta = str(dec.get("reply", "")).strip()

                if acao == "done":
                    self.ui_queue.put(("agent", "Task complete!"))
                    self.ui_queue.put(
                        ("reply", resposta or "All done, I did it!"))
                    return
                if acao == "failed":
                    self.base_expr = "sad"
                    self.ui_queue.put(
                        ("reply",
                         resposta or "I couldn't find that on the screen..."))
                    return

                x, y = dec.get("x"), dec.get("y")
                if x is None or y is None:
                    log.append("step without coordinates")
                    continue
                rx, ry = _to_real(x, y, shot)
                self.ui_queue.put(("agent", f"Action: {acao} at ({rx}, {ry})"))

                if acao == "double":
                    self._quick_click_fx(rx, ry)
                    real_mouse_click(rx, ry, double=True, blocking=True)
                    log.append(f"double click ({rx},{ry})")
                elif acao == "click":
                    self._quick_click_fx(rx, ry)
                    real_mouse_click(rx, ry, blocking=True)
                    log.append(f"clicked ({rx},{ry})")
                elif acao == "write":
                    self._quick_click_fx(rx, ry)
                    real_mouse_click(rx, ry, blocking=True)
                    time.sleep(0.7)
                    txt = str(dec.get("text", ""))
                    type_text(txt, blocking=True)
                    log.append(f"typed '{txt[:25]}'")
                elif acao == "enter":
                    if self._enter_permission():
                        type_text("", enter_after=True, blocking=True)
                        log.append("enter")
                    else:
                        log.append("enter denied by user")
                else:
                    log.append(f"unknown action: {acao}")
                time.sleep(1.4)

            self.base_expr = "sad"
            if open_point_on_fail:
                self.ui_queue.put(
                    ("reply", f"I tried {max_steps} steps and didn't "
                              "finish. I opened the pointing mode so you "
                              "can show me the target!"))
                self.ui_queue.put(("point", None))
            else:
                self.ui_queue.put(
                    ("reply", f"I tried {max_steps} steps and couldn't "
                              "confirm the task is done. Want me to try "
                              "again with more steps?"))
        except Exception as e:
            self.base_expr = "sad"
            if open_point_on_fail:
                self.ui_queue.put(
                    ("reply", f"Couldn't use vision right now ({e}). "
                              "I opened the pointing mode so you can "
                              "guide me!"))
                self.ui_queue.put(("point", None))
            else:
                self.ui_queue.put(
                    ("reply", f"Something went wrong ({e})"))
        finally:
            self.agent_busy = False

    # =====================================================================
    # AGENT MODE (user sets a task and the max steps; Lumi runs it all)
    # =====================================================================
    def open_agent_window(self, task=""):
        if getattr(self, "agent_win", None) is not None and \
                self.agent_win.winfo_exists():
            self.agent_win.lift()
            self.agent_win.focus_set()
            return
        win = tk.Toplevel(self.root)
        self.agent_win = win
        win.title("Lumi agent mode")
        win.geometry("420x250")
        win.configure(bg="#16161C")
        win.resizable(False, False)
        win.attributes("-topmost", True)

        tk.Label(win, text="🤖 Agent mode", bg="#16161C", fg="#22D8EE",
                 font=(self.UI_FONT, 14, "bold")).pack(pady=(14, 2))
        tk.Label(win, text="Give me a task and I'll keep acting on the "
                           "screen until it is done\n(or the step limit "
                           "is reached).", bg="#16161C", fg="#9A9AA6",
                 font=(self.UI_FONT, 9), justify="center").pack(pady=2)

        form = tk.Frame(win, bg="#16161C")
        form.pack(fill="both", expand=True, padx=18, pady=8)
        tk.Label(form, text="Task", bg="#16161C", fg="#E8E8E8",
                 font=(self.UI_FONT, 10, "bold")).pack(anchor="w")
        task_e = tk.Entry(form, bg="#26262F", fg="#F2F2F2", relief="flat",
                          insertbackground="#22D8EE",
                          font=(self.UI_FONT, 11), highlightthickness=0)
        task_e.pack(fill="x", ipady=8, pady=(2, 10))
        if task:
            task_e.insert(0, task)

        row = tk.Frame(form, bg="#16161C")
        row.pack(fill="x")
        tk.Label(row, text="Max steps", bg="#16161C", fg="#E8E8E8",
                 font=(self.UI_FONT, 10, "bold")).pack(side="left")
        steps_v = tk.StringVar(value="10")
        steps = tk.Spinbox(row, from_=2, to=25, width=5, textvariable=steps_v,
                           bg="#26262F", fg="#F2F2F2", relief="flat",
                           insertbackground="#F2F2F2",
                           buttonbackground="#26262F",
                           font=(self.UI_FONT, 10))
        steps.pack(side="left", padx=10, ipady=3)
        self._agent_steps_spin = steps

        def start():
            task_txt = task_e.get().strip()
            if not task_txt:
                return
            try:
                n = max(2, min(25, int(steps_v.get())))
            except Exception:
                n = 10
            win.withdraw()
            self.show_chat()
            self.run_agent_task(task_txt, n)

        btns = tk.Frame(win, bg="#16161C")
        btns.pack(pady=6)
        tk.Button(btns, text="▶  Start", command=start,
                  bg="#22D8EE", fg="#0E1B1E", relief="flat",
                  font=(self.UI_FONT, 11, "bold"), cursor="hand2",
                  activebackground="#4FE4F6", activeforeground="#0E1B1E",
                  padx=18, pady=4).pack(side="left", padx=6)
        tk.Button(btns, text="■  Stop", command=self._stop_agent,
                  bg="#3A3A46", fg="#F2F2F2", relief="flat",
                  font=(self.UI_FONT, 11), cursor="hand2",
                  activebackground="#4A4A58", padx=18, pady=4)\
            .pack(side="left", padx=6)
        task_e.bind("<Return>", lambda e: start())
        task_e.focus_set()

    def run_agent_task(self, task, steps):
        self._chat_append("sys",
                          f"🤖 Agent mode: '{task}' with up to "
                          f"{steps} steps")
        self._start_vision_agent(task, max_steps=steps,
                                 open_point_on_fail=False)

    def _stop_agent(self):
        self._agent_stop = True

    def _describe_screen(self):
        if getattr(self, "agent_busy", False):
            self._local_reply("Wait, I'm busy!")
            return
        self.agent_busy = True
        self.base_expr = "thinking"
        self.show_bubble("Looking...", secs=8)
        self._chat_append("sys", "👀 Taking a screenshot...")

        def work():
            try:
                shot = self._shot_if_allowed()
                if shot is None:
                    self.ui_queue.put(
                        ("reply", "Okay, I won't look at the screen! "
                                  "If you change your mind, just ask again."))
                    return
                desc = vision_describe(shot)
                self.ui_queue.put(("reply", desc))
            except Exception as e:
                self.ui_queue.put(
                    ("reply", f"Couldn't see the screen right now ({e})."))
            finally:
                self.agent_busy = False
        threading.Thread(target=work, daemon=True).start()

    # =====================================================================
    # SENDING A MESSAGE
    # =====================================================================
    def send_message(self):
        if self._has_placeholder:
            return
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self._chat_append("you", text)

        if self.try_command(text):
            return

        # normal path: chat WITH tools (the model decides to act)
        self.history.append({"role": "user", "content": text})
        if len(self.history) > 16:
            self.history = self.history[-16:]
        self.base_expr = "thinking"
        self.show_bubble("Thinking...")

        def work():
            reply = self.chat_tool_loop(text)
            self.ui_queue.put(("reply", reply))
        threading.Thread(target=work, daemon=True).start()

    def _handle_reply(self, reply):
        self.history.append({"role": "assistant", "content": reply})
        if len(self.history) > 16:
            self.history = self.history[-16:]
        self.base_expr = detect_emotion(reply)
        self.show_bubble(reply.split("\n")[0][:36], secs=5)
        self._chat_append("lumi", reply, typewriter=True)
        self.speaker.say(reply)

    # =====================================================================
    # MAIN LOOP
    # =====================================================================
    def tick(self):
        now = time.time()

        # failsafe: pointing mode never stays stuck on screen
        if self.click_mode and now > self._select_deadline:
            self._cancel_click_mode()
            self.show_bubble("Pointing mode canceled")

        try:
            while True:
                kind, data = self.ui_queue.get_nowait()
                if kind == "reply":
                    self._handle_reply(data)
                elif kind == "agent":
                    self.base_expr = "thinking"
                    self._chat_append("sys", data)
                    self.show_bubble(data[:36], secs=3)
                elif kind == "point":
                    self._chat_append(
                        "sys", "Pointing mode open: click the target on screen.")
                    self.start_click_mode()
                elif kind == "perm":
                    self._show_perm_dialog(data)
                elif kind == "error":
                    self.base_expr = "sad"
                    self.show_bubble("Oops, an error happened")
                    self._chat_append("lumi", data)
                    self.speaker.say(data)
        except queue.Empty:
            pass

        expr = self.base_expr
        if self.speaker.busy and expr != "sad":
            expr = "talking"

        if now >= self.next_blink:
            self.blink_until = now + 0.15
            self.next_blink = now + random.uniform(2.5, 6)
        blinking = now < self.blink_until

        self.phase += 0.12

        moving = False
        if self.state in ("walk", "to_click") and self.walk_target is not None:
            tx = self.walk_target
            dx = tx - self.x
            if abs(dx) < 3:
                self.x = float(tx)
                self.state = "idle"
                cb, self.after_walk = self.after_walk, None
                if cb:
                    cb()
            else:
                step = 3.4 if self.state == "to_click" else 2.6
                self.x += step if dx > 0 else -step
                self.facing = 1 if dx > 0 else -1
                moving = True
            bob = abs(math.sin(self.phase)) * 4
            self.pet.geometry(
                f"{PET_W}x{PET_H}+{int(self.x)}+{int(self.y - bob)}")
        elif self.state == "idle":
            self.pet.geometry(
                f"{PET_W}x{PET_H}+{int(self.x)}+"
                f"{int(self.y + math.sin(self.phase) * 3)}")
            if not self.walk_paused and now >= self.next_idle_action:
                self.next_idle_action = now + random.uniform(8, 15)
                margin = 40
                tx = random.randint(margin,
                                    self.screen_w - PET_W - margin)
                self.walk_to(tx)

        self._draw(expr, blinking, moving)

        if self.bubble_text and now > self.bubble_until:
            self.bubble_text = None

        self.root.after(70, self.tick)

    # =====================================================================
    # DRAWING — Tamagotchi-style pixel pet
    # =====================================================================
    def _rect(self, c, ox, oy, gx, gy, col, w=1, h=1):
        c.create_rectangle(ox + gx * PX, oy + gy * PX,
                           ox + (gx + w) * PX, oy + (gy + h) * PX,
                           fill=col, outline="")

    def _draw(self, expr, blinking, moving):
        c = self.canvas
        c.delete("all")

        if self.eye.active:
            lx = int(round(max(-1, min(1, self.eye.look["x"] * 2))))
            ly = int(round(max(-1, min(1, self.eye.look["y"] * 2))))
        else:
            lx = self.facing if moving else 0
            ly = 0

        bob = math.sin(self.phase) * (3 if moving else 2)
        frame = int(self.phase * 2) % 2

        ox = (PET_W - GW * PX) / 2
        oy = PET_H - GH * PX - 8 - bob

        # shadow
        sy = oy + GH * PX + 2
        for i in range(-3, 4):
            c.create_rectangle(ox + (8 + i) * PX, sy,
                               ox + (9 + i) * PX, sy + PX // 2,
                               fill=GRAY, outline="")

        # body: cyan cursor wrapped in a cloud
        arrow = {}
        for j, row in enumerate(ARROW):
            for i, ch in enumerate(row):
                if ch in "X#":
                    arrow[(AX0 + i, AY0 + j)] = ch

        cloud = set()
        for gy in range(GH):
            for gx in range(GW):
                if (gx, gy) in arrow:
                    continue
                for (ax, ay) in arrow:
                    dx, dy = gx - ax, gy - ay
                    if dx * dx + dy * dy <= 5:
                        cloud.add((gx, gy))
                        break

        edge = set()
        for (gx, gy) in cloud:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (gx + dx, gy + dy) not in cloud:
                    edge.add((gx, gy))
                    break

        for (gx, gy) in cloud:
            self._rect(c, ox, oy, gx, gy,
                       CLOUD_EDGE if (gx, gy) in edge else CLOUD)
        for (gx, gy), ch in arrow.items():
            self._rect(c, ox, oy, gx, gy,
                       CYAN_DARK if ch == "X" else CYAN)

        # face on the cursor body
        face = []
        le, re_ = 4 + lx, 7 + lx
        ey = 9 + ly
        if blinking and expr != "happy":
            for ex0 in (le, re_):
                face += [(ex0, ey + 1, INK), (ex0 + 1, ey + 1, INK)]
        elif expr == "happy":
            for ex0 in (le, re_):
                face += [(ex0, ey + 2, INK), (ex0 + 1, ey + 1, INK),
                         (ex0 + 2, ey + 2, INK)]
        elif expr == "surprised":
            for ex0 in (le - 1, re_ - 1):
                for i in range(3):
                    for j in range(3):
                        if i in (0, 2) or j in (0, 2):
                            face.append((ex0 + i, ey - 1 + j, INK))
        else:
            yy = ey - 1 if expr == "thinking" else ey
            for ex0 in (le, re_):
                face += [(ex0, yy, INK), (ex0 + 1, yy, INK),
                         (ex0, yy + 1, INK), (ex0 + 1, yy + 1, INK)]

        mx, my = 6 + lx, 12 + ly
        if expr == "talking":
            if frame == 0:
                face += [(mx - 1, my, MOUTH), (mx, my, MOUTH)]
            else:
                face += [(mx - 1, my, MOUTH), (mx, my, MOUTH),
                         (mx - 1, my + 1, MOUTH), (mx, my + 1, MOUTH)]
        elif expr == "happy":
            face += [(mx - 2, my - 1, INK), (mx - 1, my, INK),
                     (mx, my, INK), (mx + 1, my - 1, INK)]
        elif expr == "sad":
            face += [(mx - 2, my, INK), (mx - 1, my + 1, INK),
                     (mx, my + 1, INK), (mx + 1, my, INK)]
            face.append((re_ + 2, my + 2, TEAR))
        elif expr == "surprised":
            face += [(mx - 1, my, MOUTH), (mx, my, MOUTH),
                     (mx - 1, my + 1, MOUTH), (mx, my + 1, MOUTH)]
        elif expr == "thinking":
            face += [(mx - 1, my - 1, INK), (mx, my, INK)]
        else:
            face += [(mx - 1, my, INK), (mx, my, INK)]

        for gx, gy, col in face:
            self._rect(c, ox, oy, gx, gy, col)

        if expr == "thinking":
            for dgx, dgy in ((14, 7), (15, 4), (15, 1)):
                self._rect(c, ox, oy, dgx, dgy, OUTLINE)

        # trail stretched toward the click target
        if self.state == "clicking" and self.click_target:
            tx0, ty0 = self.click_target
            px, py = ox + 8 * PX, oy + 11 * PX
            dx, dy = tx0 - (self.x + px), ty0 - (self.y + py)
            d = max(1.0, math.hypot(dx, dy))
            ex, ey2 = px + dx / d * 44, py + dy / d * 44
            c.create_line(px, py, ex, ey2, width=9, fill=CYAN_DARK,
                          capstyle="round")
            c.create_line(px, py, ex, ey2, width=4, fill=CYAN,
                          capstyle="round")

        if self.bubble_text:
            txt = self.bubble_text
            bw = min(max(len(txt) * 7 + 20, 80), PET_W - 18)
            cx = PET_W / 2
            by0, by1 = 4, 36
            c.create_rectangle(cx - bw / 2 - 3, by0 - 3,
                               cx + bw / 2 + 3, by1 + 3,
                               fill=OUTLINE, outline="")
            c.create_rectangle(cx - bw / 2, by0, cx + bw / 2, by1,
                               fill="white", outline="")
            c.create_rectangle(cx - 11, by1 - 3, cx + 11, by1 + 9,
                               fill=OUTLINE, outline="")
            c.create_rectangle(cx - 8, by1, cx + 8, by1 + 6,
                               fill="white", outline="")
            c.create_text(cx, (by0 + by1) / 2, text=txt,
                          font=("Courier New", 8, "bold"),
                          fill=OUTLINE, width=bw - 16)

    # =====================================================================
    # PET INTERACTION
    # =====================================================================
    def _on_pet_press(self, ev):
        self._drag = (ev.x, ev.y, self.pet.winfo_x(), self.pet.winfo_y(),
                      time.time(), False)

    def _on_pet_drag(self, ev):
        if self._drag:
            dx = ev.x - self._drag[0]
            dy = ev.y - self._drag[1]
            if abs(dx) + abs(dy) > 5:
                self._drag = (self._drag[0], self._drag[1],
                              self.pet.winfo_x() + dx,
                              self.pet.winfo_y() + dy,
                              self._drag[4], True)
                self.x = float(self.pet.winfo_x())
                self.y = float(self.pet.winfo_y())
                self.pet.geometry(
                    f"{PET_W}x{PET_H}+{int(self.x)}+{int(self.y)}")

    def _on_pet_release(self, ev):
        if self._drag and not self._drag[5] \
                and time.time() - self._drag[4] < 0.35:
            self.show_chat()
        self._drag = None

    def _show_menu(self, ev):
        try:
            self.menu.tk_popup(ev.x_root, ev.y_root)
        finally:
            self.menu.grab_release()

    def walk_to(self, x, after=None):
        self.walk_target = max(0, min(int(x), self.screen_w - PET_W))
        self.state = "walk"
        self.after_walk = after

    def show_bubble(self, text, secs=3.5):
        self.bubble_text = text
        self.bubble_until = time.time() + secs

    def quit(self):
        self.eye.stop()
        self.root.destroy()

    def toggle_walk(self):
        self.walk_paused = not self.walk_paused
        lbl = ("▶  Resume walking" if self.walk_paused
               else "🚶  Pause walking")
        self.menu.entryconfigure(4, label=lbl)

    def toggle_webcam(self):
        if self.eye.active:
            self.eye.stop()
            self.menu.entryconfigure(3, label="📷  Look at me (webcam)")
            self.show_bubble("Bye, camera!")
        else:
            ok, msg = self.eye.start()
            if ok:
                self.menu.entryconfigure(3, label="📷  Turn off webcam")
                self.show_bubble("I can see you!")
            else:
                self.show_bubble(msg.split("(")[0][:30])
            self._chat_append("sys", msg)

    # =====================================================================
    # ASSISTED CLICK (overlay)
    # =====================================================================
    def start_click_mode(self):
        self.click_mode = True
        self._select_deadline = time.time() + 60   # failsafe: 60 s
        self.overlay.deiconify()
        self.overlay.attributes("-topmost", True)
        # switch to alpha mode: nearly invisible but catches EVERY click
        # (color-key would let clicks pass through to the app below)
        self.root.update_idletasks()
        _overlay_catch_mode(self.overlay, True)
        # in pointing mode the overlay MUST receive the click
        set_click_through(self.overlay, False)
        self.ov.delete("all")
        self.banner.update_idletasks()
        bw = self.banner.winfo_reqwidth()
        self.banner.geometry(f"+{self.screen_w // 2 - bw // 2}+18")
        self.banner.deiconify()
        self.overlay.focus_set()

    def _cancel_click_mode(self, _ev=None):
        self.click_mode = False
        self.pending_type = None
        self.ov.delete("all")
        self.overlay.withdraw()
        self.banner.withdraw()
        _overlay_catch_mode(self.overlay, False)
        set_click_through(self.overlay, True)

    def _on_overlay_click(self, ev):
        if not self.click_mode:
            return
        tx, ty = ev.x_root, ev.y_root
        self.click_mode = False
        pending = self.pending_type
        self.pending_type = None
        # closes the full-screen overlay IMMEDIATELY: it never stays mapped
        # during the click animation
        self.ov.delete("all")
        self.overlay.withdraw()
        self.banner.withdraw()
        _overlay_catch_mode(self.overlay, False)
        set_click_through(self.overlay, True)

        if pending:
            payload, enter_after = pending

            def arrived():
                self.state = "clicking"
                self._perform_type(tx, ty, payload, enter_after)
        else:
            def arrived():
                self.state = "clicking"
                self._perform_click(tx, ty)
        self._guided_walk(tx, arrived)

    def _guided_walk(self, tx, arrived):
        target_x = max(0, min(tx - PET_W / 2, self.screen_w - PET_W))
        self.walk_to(target_x, after=arrived)

    def _guided_click(self, tx, ty, double=False):
        """Chat command: walks to (tx, ty), animates and clicks."""
        def arrived():
            self.state = "clicking"
            self._perform_click(tx, ty, double=double)
        self.walk_to(max(0, min(tx - PET_W / 2, self.screen_w - PET_W)),
                     after=arrived)

    def _show_fx_window(self, cx, cy, size=360):
        """Small LOCAL window (never full screen) for the click animation."""
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=TRANS)
        win.geometry(f"{size}x{size}+{int(cx - size / 2)}+"
                     f"{int(cy - size / 2)}")
        cv = tk.Canvas(win, bg=TRANS, highlightthickness=0)
        cv.pack(fill="both", expand=True)
        win.update_idletasks()
        _set_transparent(win)
        set_click_through(win, True)
        win.lift()
        return win, cv

    def _draw_hand(self, cv, x, y):
        """Pixel hand with the little finger touching the point (x, y)."""
        cv.create_rectangle(x - 5, y - 34, x + 5, y - 12,
                            fill=BODY, outline=OUTLINE, width=3)
        cv.create_rectangle(x - 13, y - 30, x + 13, y - 10,
                            fill=BODY, outline=OUTLINE, width=3)

    def _ripple_on(self, cv, x, y, i):
        r = 12 + i * 15
        cv.create_rectangle(x - r, y - r, x + r, y + r,
                            outline="#D32F2F", width=4)
        r2 = r / 2
        cv.create_rectangle(x - r2, y - r2, x + r2, y + r2,
                            outline="#F9A825", width=3)

    def _perform_click(self, tx, ty, double=False):
        self.click_target = (tx, ty)
        win, cv = self._show_fx_window(tx, ty)
        self._draw_hand(cv, 180, 180)

        for i in range(3):
            self.root.after(200 + 130 * i,
                            lambda i=i: self._ripple_on(cv, 180, 180, i))

        self.root.after(380, lambda: real_mouse_click(tx, ty, double=double))

        def done():
            try:
                win.destroy()
            except Exception:
                pass
            self.state = "idle"
            self.click_target = None
            self.base_expr = "happy"
            self.show_bubble("Clicked!")
            self.speaker.say("All done, clicked it!")
        self.root.after(1100, done)

    def _perform_type(self, tx, ty, text, enter_after):
        self._perform_click(tx, ty)

        def typing():
            self.base_expr = "talking"
            self.show_bubble("Typing...", secs=2 + len(text) * 0.03)
            ok_enter = enter_after and self._enter_permission_ui()
            type_text(text, enter_after=ok_enter)

            def done():
                self.state = "idle"
                self.base_expr = "happy"
                msg = f"Wrote '{text[:30]}'" + \
                      (" and pressed Enter!" if ok_enter else "!")
                self.show_bubble("Wrote!")
                self._local_reply(msg)
            self.root.after(900 + int(len(text) * 45), done)

        self.root.after(1150, typing)

    # =====================================================================
    # MINI FLOATING CURSOR
    # =====================================================================
    def toggle_float_cursor(self):
        if self.cursor_win is not None:
            self.cursor_win.destroy()
            self.cursor_win = None
            return
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        _set_transparent(win)
        win.configure(bg=TRANS)
        mx, my = get_mouse_pos()
        win.geometry(f"{CUR_W}x{CUR_H}+{mx - CUR_W // 2}+{my - CUR_H // 2}")
        cv = tk.Canvas(win, width=CUR_W, height=CUR_H, bg=TRANS,
                       highlightthickness=0)
        cv.pack()
        # pixel hand pointing down
        cv.create_rectangle(18, 34, 46, 60, fill=BODY, outline=OUTLINE,
                            width=3)
        cv.create_rectangle(26, 8, 38, 38, fill=BODY, outline=OUTLINE,
                            width=3)
        cv.create_rectangle(28, 14, 32, 18, fill=INK, outline="")
        cv.create_rectangle(33, 14, 37, 18, fill=INK, outline="")

        state = {"drag": None}

        def press(ev):
            state["drag"] = (ev.x, ev.y, win.winfo_x(), win.winfo_y(),
                             time.time(), False)

        def motion(ev):
            d = state["drag"]
            if d:
                dx, dy = ev.x - d[0], ev.y - d[1]
                if abs(dx) + abs(dy) > 4:
                    state["drag"] = (d[0], d[1], win.winfo_x() + dx,
                                     win.winfo_y() + dy, d[4], True)
                    win.geometry(
                        f"{CUR_W}x{CUR_H}+{win.winfo_x()}+{win.winfo_y()}")

        def release(ev):
            d = state["drag"]
            state["drag"] = None
            if not d:
                return
            if not d[5] and time.time() - d[4] < 0.35:
                # quick click: really clicks at the center of the hand
                cx = win.winfo_x() + CUR_W // 2
                cy = win.winfo_y() + CUR_H // 2 + 10
                self._quick_click_fx(cx, cy)
                real_mouse_click(cx, cy)
            elif d[5]:
                # released after dragging: also clicks where it was released
                cx = win.winfo_x() + CUR_W // 2
                cy = win.winfo_y() + CUR_H // 2 + 10
                self._quick_click_fx(cx, cy)
                real_mouse_click(cx, cy)

        cv.bind("<Button-1>", press)
        cv.bind("<B1-Motion>", motion)
        cv.bind("<ButtonRelease-1>", release)

        def menu(ev):
            m = tk.Menu(win, tearoff=0, font=("Courier New", 9))
            m.add_command(label="close cursor",
                          command=self.toggle_float_cursor)
            try:
                m.tk_popup(ev.x_root, ev.y_root)
            finally:
                m.grab_release()
        cv.bind("<Button-3>", menu)

        self.cursor_win = win

    def _quick_click_fx(self, cx, cy):
        win, cv = self._show_fx_window(cx, cy, size=240)
        for i in range(3):
            self.root.after(60 + 90 * i,
                            lambda i=i: self._ripple_on(cv, 120, 120, i))

        def clear():
            try:
                win.destroy()
            except Exception:
                pass
        self.root.after(600, clear)


# ----------------------------------------------------------------------------
def main():
    # DPI-aware: consistent click/capture coordinates on screens with
    # scaling (125%, 150%...)
    if IS_WINDOWS:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    ensure_config()   # asks for provider + API key on first use
    app = LumiApp()
    app.root.mainloop()


if __name__ == "__main__":
    main()
