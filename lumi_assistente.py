# -*- coding: utf-8 -*-
"""
LUMI — Assistente de IA pixelada (estilo Tamagotchi) para o Desktop (Windows)
==============================================================================
• Bichinho pixelado que anda pela tela, pisca e muda de expressão
• Janelinha de conversa (janela principal): digite e ela responde
  via IA (Z.ai/GLM, OpenAI, OpenRouter ou API compatível — você escolhe
  o provedor e a chave no primeiro uso; nada fica no código)
• Fala pelo alto-falante do PC e mexe a boca enquanto fala
• Webcam (opcional): segue seu rosto com os olhos
• Comandos que ela EXECUTA de verdade:
    "clique aqui"            -> clica onde está o mouse
    "clique em (x, y)"       -> anda até lá, anima e clica
    "clique" (sem local)     -> entra no modo apontar
    "escreva <texto>"        -> aponta o alvo, clica no campo e digita
    "abrir cursor flutuante" -> mini cursor que você arrasta e clica rápido
• Clique assistido: botão direito nela -> "Clicar onde eu apontar"

Dependências opcionais (funciona sem elas):
  pip install pyttsx3        -> voz TTS local melhor
  pip install opencv-python  -> seguir seu rosto com a webcam

Execute:  python lumi_assistente.py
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
import urllib.request
import urllib.error
import zlib
import sys

# ----------------------------------------------------------------------------
# PLATAFORMA: Windows nativo; Linux via X11 (libX11) + xdotool + Pillow
# ----------------------------------------------------------------------------
IS_WINDOWS = (os.name == "nt")
IS_LINUX = sys.platform.startswith("linux")
if IS_WINDOWS:
    from ctypes import wintypes

# ----------------------------------------------------------------------------
# CONFIGURAÇÃO DO PROVEDOR DE IA — pedida no 1º uso, salva FORA do código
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
    "Compatível (URL própria)": {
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
_working_model = None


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
    """Diálogo (modal) de provedor + chave de API. Salva e aplica."""
    win = tk.Toplevel(root)
    win.title("Lumi — configuração da IA")
    win.configure(bg="#202020")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    win.grab_set()
    try:
        if os.path.exists(ICON_PATH):
            win.iconbitmap(ICON_PATH)
    except Exception:
        pass

    tk.Label(win, text="= LUMI = configuração da IA", bg="#202020",
             fg="#AED581",
             font=("Courier New", 13, "bold")).pack(pady=(12, 4))
    tk.Label(win, text="Escolha o provedor e cole sua chave de API.\n"
                       "Ela fica salva APENAS no seu computador.",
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

    lbl(0, "Provedor:")
    om = tk.OptionMenu(form, prov_var, *PROVIDERS.keys())
    om.configure(bg="#353535", fg="#E0E0E0", font=("Courier New", 9),
                 activebackground="#454545", activeforeground="#FFFFFF",
                 highlightthickness=0, borderwidth=1)
    om.grid(row=0, column=1, sticky="w", pady=4)

    lbl(1, "Chave de API:")
    key_entry = tk.Entry(form, show="*", width=38, bg="#161616",
                         fg="#AED581", insertbackground="#AED581",
                         font=("Courier New", 9), relief="flat")
    key_entry.grid(row=1, column=1, sticky="w", pady=4)

    lbl(2, "URL da API:")
    url_entry = tk.Entry(form, textvariable=url_var, width=38, bg="#161616",
                         fg="#E0E0E0", insertbackground="#E0E0E0",
                         font=("Courier New", 8), relief="flat")
    url_entry.grid(row=2, column=1, sticky="w", pady=4)

    lbl(3, "Modelo (texto):")
    tk.Entry(form, textvariable=m_text, width=38, bg="#161616",
             fg="#E0E0E0", insertbackground="#E0E0E0",
             font=("Courier New", 9), relief="flat").grid(
        row=3, column=1, sticky="w", pady=4)

    lbl(4, "Modelo (visão):")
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

    # pré-preenche com a config atual (se o usuário abriu de novo)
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
            "provedor": prov_var.get(),
            "api_key": key_entry.get().strip(),
            "api_url": (url_var.get().strip() or p.get("api_url", "")),
            "model_text": m_text.get().strip(),
            "model_vision": m_vision.get().strip(),
            "candidates": p.get("candidates", []),
            "thinking_off": p.get("thinking_off", False),
        }
        if not cfg["api_key"]:
            erro.config(text="Cole a sua chave de API!")
            return
        if not cfg["api_url"]:
            erro.config(text="Informe a URL da API!")
            return
        if not cfg["model_text"]:
            erro.config(text="Informe o modelo de texto!")
            return
        save_config(cfg)
        apply_config(cfg)
        win.destroy()

    tk.Button(win, text="Salvar e conversar com a Lumi", command=salvar,
              bg="#2E7D32", fg="white", activebackground="#388E3C",
              activeforeground="white", relief="flat", cursor="hand2",
              font=("Courier New", 10, "bold")).pack(pady=(6, 14))
    key_entry.focus_set()
    return win


def ensure_config():
    """Garante provedor/chave antes de iniciar: pede se ainda não houver."""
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
        raise SystemExit("Configuração cancelada — a Lumi precisa de um "
                         "provedor e de uma chave de API.")

SYSTEM_PROMPT = (
    "Você é a Lumi, uma assistente de IA pixelada estilo Tamagotchi que vive "
    "na tela do computador do usuário. Você tem FERRAMENTAS para agir no PC: "
    "olhar_tela (print e descrição), clicar_em (clica num elemento pela "
    "descrição, com visão), localizar_na_tela (acha um elemento pela "
    "descrição e devolve as coordenadas EXATAS em pixels da caixa dele — "
    "use quando precisar calcular onde clicar, clicar perto/fora de algo, "
    "ou saber o tamanho do elemento), clicar_coordenada, digitar_texto, "
    "teclar_enter, rolar_pagina e abrir_modo_apontar. Quando o usuário pedir QUALQUER ação "
    "no computador, USE as ferramentas — várias seguidas se precisar (fluxo "
    "típico: olhar_tela → clicar_em → olhar_tela para conferir). Depois "
    "responda em português do Brasil, MUITO curto (1-2 frases), dizendo o "
    "que fez. Nunca use markdown. Se uma ferramenta falhar, tente outra "
    "abordagem antes de desistir. IMPORTANTE: você NUNCA aperta Enter sem "
    "o usuário confirmar num popup — se a resposta for NEGADO, não tente "
    "apertar Enter de novo."
)

# definição das ferramentas (padrão OpenAI/z.ai)
TOOLS = [
    {"type": "function", "function": {
        "name": "olhar_tela",
        "description": "Tira um print da tela AGORA e devolve a descrição "
                       "do que está visível (janelas, botões, textos).",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "clicar_em",
        "description": "Clica de verdade num elemento da tela identificado "
                       "pela descrição (ex.: 'botão Enviar', 'ícone do "
                       "Chrome', 'caixa de pesquisa do Google'). Usa visão "
                       "computacional para achar as coordenadas.",
        "parameters": {"type": "object", "properties": {
            "descricao": {"type": "string",
                          "description": "descrição clara e visual do "
                                         "elemento a clicar"}},
            "required": ["descricao"]}}},
    {"type": "function", "function": {
        "name": "localizar_na_tela",
        "description": "Acha um elemento da tela pela descrição usando visão "
                       "computacional e devolve as coordenadas em PIXELS da "
                       "caixa dele (x1, y1 = canto; x2, y2 = canto oposto; "
                       "centro pronto para clique). NÃO clica — só retorna "
                       "as coordenadas para você calcular (ex.: clicar um "
                       "pouco abaixo, dentro do campo, na borda etc.).",
        "parameters": {"type": "object", "properties": {
            "descricao": {"type": "string",
                          "description": "descrição clara e visual do "
                                         "elemento a localizar"}},
            "required": ["descricao"]}}},
    {"type": "function", "function": {
        "name": "clicar_coordenada",
        "description": "Clica numa coordenada exata da tela (pixels).",
        "parameters": {"type": "object", "properties": {
            "x": {"type": "integer"}, "y": {"type": "integer"},
            "duplo": {"type": "boolean",
                      "description": "true para duplo clique"}},
            "required": ["x", "y"]}}},
    {"type": "function", "function": {
        "name": "digitar_texto",
        "description": "Digita texto no campo que estiver em foco (clique "
                       "no campo primeiro com clicar_em).",
        "parameters": {"type": "object", "properties": {
            "texto": {"type": "string"},
            "apertar_enter": {"type": "boolean",
                              "description": "true para apertar Enter "
                                             "depois de digitar"}},
            "required": ["texto"]}}},
    {"type": "function", "function": {
        "name": "teclar_enter",
        "description": "Aperta a tecla Enter.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "rolar_pagina",
        "description": "Rola a página/janela com a rodinha do mouse.",
        "parameters": {"type": "object", "properties": {
            "direcao": {"type": "string",
                        "enum": ["cima", "baixo"]},
            "cliques": {"type": "integer",
                        "description": "intensidade, padrão 3"}},
            "required": ["direcao"]}}},
    {"type": "function", "function": {
        "name": "abrir_modo_apontar",
        "description": "Pede para o usuário apontar com o mouse o alvo do "
                       "clique (use quando não encontrar o elemento).",
        "parameters": {"type": "object", "properties": {}}}},
]

# ----------------------------------------------------------------------------
# UTILIDADES / WIN32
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
    """Fundo 'recortado' (Windows; no Linux exige compositor)."""
    try:
        _set_transparent(win)
        return True
    except Exception:
        return False


GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20


def _hwnds(widget):
    """HWNDs prováveis da janela do widget (toplevel + pai)."""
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
    """Torna a janela 'atravessável' pelo mouse (Windows)."""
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
    """Move o cursor e clica de verdade (nativo, sem pyautogui)."""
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


# ---- digitar texto de verdade (SendInput unicode) --------------------------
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
    """Digita texto no que estiver em foco (com acentos) e aperta Enter."""
    if blocking:
        _type_sync(text, enter_after)
    else:
        threading.Thread(target=_type_sync, args=(text, enter_after),
                         daemon=True).start()


# ----------------------------------------------------------------------------
# LINUX (X11): mouse/teclado sem dependencias (libX11); xdotool p/ unicode
# ----------------------------------------------------------------------------
_x11_lib = None
_x11_disp = None


def _x11():
    global _x11_lib, _x11_disp
    if _x11_lib is None:
        import ctypes.util
        path = ctypes.util.find_library("X11")
        if not path:
            raise RuntimeError("libX11 nao encontrada")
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
            raise RuntimeError("Nao consegui abrir o display X11")
    return _x11_lib, _x11_disp


def mouse_scroll(delta):
    """Rodinha do mouse (delta>0 = cima; delta<0 = baixo)."""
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
    """Digita no Linux: xdotool (unicode correto) ou XTest p/ ASCII."""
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
# API z.ai
# ----------------------------------------------------------------------------
def chat_with_zai(history):
    global _working_model
    models = ([_working_model] if _working_model else []) + MODEL_CANDIDATES
    last_err = None
    for model in models:
        for attempt in range(3):
            body = {
                "model": model,
                "messages": [{"role": "system",
                              "content": SYSTEM_PROMPT}] + history,
                "max_tokens": 300,
                "temperature": 0.8,
            }
            if THINKING_OFF:
                body["thinking"] = {"type": "disabled"}
            payload = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                API_URL, data=payload, method="POST",
                headers={
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                _working_model = model
                content = data["choices"][0]["message"].get("content", "")
                if content.strip():
                    return content.strip()
                return "Hmm, meus pensamentos vieram vazios... pode repetir?"
            except urllib.error.HTTPError as e:
                try:
                    err = json.loads(e.read().decode("utf-8"))
                    msg = err.get("error", {}).get("message", "")
                except Exception:
                    msg = str(e)
                last_err = f"{e.code}: {msg}"
                if e.code == 429:
                    time.sleep(3)
                    continue
                if e.code != 400:
                    break
            except Exception as e:
                last_err = str(e)
                break
    raise RuntimeError(f"API falhou ({last_err})")


def api_call_tools(messages):
    """Chamada à API com suporte a tool_calls (retorna o dict completo)."""
    last = None
    for attempt in range(5):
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
            if e.code in (429, 500, 503):
                time.sleep(3 + attempt * 2)
                continue
            raise RuntimeError(last)
        except Exception as e:
            last = str(e)
            time.sleep(2)
    raise RuntimeError(f"API falhou ({last})")


# ----------------------------------------------------------------------------
# CAPTURA DE TELA (ctypes/GDI nativo — o antivírus bloqueava o PowerShell)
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
    """Captura via GDI. Retorna (w, h, rgb_bytes top-down)."""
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
    stride = ((vsw * 3 + 3) // 4) * 4     # linhas alinhadas em 4 bytes
    buf = ctypes.create_string_buffer(stride * vsh)
    g32.GetDIBits(mem, bmp, 0, vsh, buf, ctypes.byref(bi), 0)  # BGR

    g32.SelectObject(mem, old)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mem)
    u32.ReleaseDC(0, hdc)

    # remove padding e converte BGR -> RGB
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
    """Encoder PNG mínimo (8-bit RGB) usando zlib puro."""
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
    """Reduz a imagem por fator inteiro f (pega 1 pixel a cada f)."""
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
    """Print da tela -> {'b64','w','h','left','top','vw','vh'} (PNG)."""
    vsx, vsy, vsw, vsh = _virtual_screen()
    rgb = None
    try:
        from PIL import ImageGrab  # opcional (pip install pillow)
        im = ImageGrab.grab(all_screens=IS_WINDOWS).convert("RGB")
        w, h = im.size
        rgb = im.tobytes()
    except Exception:
        rgb = None
    if rgb is None:
        if not IS_WINDOWS:
            raise RuntimeError("No Linux, instale o Pillow para eu ver "
                               "a tela: pip install pillow")
        w, h, rgb = _capture_gdi(vsx, vsy, vsw, vsh)
    if not IS_WINDOWS:
        vsx, vsy, vsw, vsh = 0, 0, w, h

    # reduz para caber na API (largura alvo ~1280)
    f = max(1, (w + 1279) // 1280)
    if f > 1:
        w, h, rgb = _decimate(rgb, w, h, f)

    png = _png_encode(w, h, rgb)
    return {"b64": base64.b64encode(png).decode(), "w": w, "h": h,
            "left": vsx, "top": vsy, "vw": vsw, "vh": vsh}


def _post_vision(content_parts, max_tokens=500):
    """Chama o modelo de visão (com retentativa p/ 429)."""
    last = None
    for attempt in range(7):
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
                time.sleep(4 + attempt * 3)   # 4,7,10,13,16,19 s
                continue
            raise RuntimeError(f"modelo de visão falhou ({last})")
        except Exception as e:
            last = str(e)
            time.sleep(2)
    raise RuntimeError(f"modelo de visão sobrecarregado ({last})")


def _try_parse_json(s):
    """Várias estratégias de parsing tolerante."""
    try:
        return json.loads(s)
    except Exception:
        pass
    c = re.sub(r",\s*([}\]])", r"\1", s)          # vírgulas sobrando
    try:
        return json.loads(c)
    except Exception:
        pass
    try:
        import ast
        return ast.literal_eval(c)                # estilo Python
    except Exception:
        pass
    c2 = re.sub(r"'([^'\\]*)'", r'"\1"', c)       # aspas simples -> duplas
    try:
        return json.loads(c2)
    except Exception:
        pass
    c3 = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)",
                r'\1"\2"\3', c2)                  # chaves sem aspas
    try:
        return json.loads(c3)
    except Exception:
        pass
    return None


def _extract_json(text, prefer_key=None):
    """Extrai o primeiro dict válido da resposta do modelo."""
    planos = []
    for m in re.finditer(r"\{[^{}]*\}", text, re.S):
        obj = _try_parse_json(m.group(0))
        if isinstance(obj, dict):
            if prefer_key and prefer_key in obj:
                return obj
            planos.append(obj)
    if planos:
        return planos[0]
    # 2) maior bloco entre chaves (JSON aninhado)
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        obj = _try_parse_json(m.group(0))
        if isinstance(obj, dict):
            return obj
    raise ValueError("JSON invalido do modelo: " +
                     text[:150].replace("\n", " "))


def vision_decide(goal, log, shot):
    """Pergunta ao modelo de visão qual ação tomar. Coordenadas 0-1000."""
    prompt = (
        "Voce controla o PC do usuario (Windows) para a assistente Lumi.\n"
        f"OBJETIVO: {goal}\n"
        f"ACOES JA FEITAS: {log or 'nenhuma'}\n"
        f"A imagem e um print da tela AGORA ({shot['w']}x{shot['h']}).\n"
        "Responda SOMENTE com um JSON valido, nada fora dele:\n"
        '{"acao":"clicar"|"duplo"|"escrever"|"enter"|"concluido"|"falhou",'
        '"x":<int 0-1000>,"y":<int 0-1000>,"texto":"...",'
        '"resposta":"<frase curta em portugues para o usuario>"}\n'
        "- x,y sao coordenadas NORMALIZADAS de 0 a 1000 apontando o CENTRO "
        "do elemento na imagem.\n"
        "- escrever: clique no campo (x,y) e texto = o que digitar.\n"
        "- concluido: apenas se o objetivo ja aparece cumprido na tela.\n"
        "- falhou: se o alvo nao existe ou e impossivel; explique na "
        "resposta.")
    content = _post_vision([
        {"type": "image_url",
         "image_url": {"url": f"data:image/jpeg;base64,{shot['b64']}"}},
        {"type": "text", "text": prompt},
    ])
    # resposta bruta salva para diagnóstico
    try:
        with open(os.path.join(os.environ["TEMP"], "lumi_vision_raw.txt"),
                  "w", encoding="utf-8") as f:
            f.write(content)
    except Exception:
        pass
    return _extract_json(content, prefer_key="acao")


def vision_describe(shot):
    content = _post_vision([
        {"type": "image_url",
         "image_url": {"url": f"data:image/jpeg;base64,{shot['b64']}"}},
        {"type": "text", "text":
            "Descreva brevemente o que ha nesta tela do PC, em portugues, "
            "em no maximo 3 frases curtas. Mencione janelas e botoes "
            "visiveis."},
    ], max_tokens=200)
    return content.strip()


def vision_locate(alvo, shot):
    """Pede ao modelo de visao a CAIXA (bounding box) do elemento.
    Retorna dict com x1,y1,x2,y2 normalizados 0-1000 (e acao='falhou')."""
    NL = chr(10)
    Q = chr(34)
    prompt = (
        "A imagem e um print da tela do PC do usuario "
        f"({shot['w']}x{shot['h']})." + NL +
        f"LOCALIZE o elemento: {alvo}" + NL +
        "Responda SOMENTE com um JSON valido, nada fora dele:" + NL +
        "{" + Q + "acao" + Q + ":" + Q + "ok" + Q + "," + Q + "caixa" + Q +
        ":[<x1>,<y1>,<x2>,<y2>]," + Q + "resposta" + Q + ":" + Q +
        "<frase curta em portugues>" + Q + "}" + NL +
        "- caixa = cantos do MENOR retangulo que contem TODO o elemento, "
        "coordenadas NORMALIZADAS de 0 a 1000 (x1,y1 = canto superior "
        "esquerdo; x2,y2 = canto inferior direito)." + NL +
        "- Se incluir texto/botao, cubra o elemento inteiro sem sobrar "
        "muito espaco." + NL +
        "- Se o elemento NAO existir na tela, responda com acao falhou e "
        "na resposta diga o que voce ve de parecido, se houver.")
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
    return _extract_json(content, prefer_key="acao")


def _to_real(x_norm, y_norm, shot):
    """Converte coords normalizadas (0-1000) do modelo em pixels reais."""
    rx = int(shot["left"] + float(x_norm) / 1000.0 * shot["vw"])
    ry = int(shot["top"] + float(y_norm) / 1000.0 * shot["vh"])
    rx = max(shot["left"], min(rx, shot["left"] + shot["vw"] - 1))
    ry = max(shot["top"], min(ry, shot["top"] + shot["vh"] - 1))
    return rx, ry


# ----------------------------------------------------------------------------
# VOZ (TTS)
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
                if "pt" in vid.lower() or "portug" in vid.lower() \
                        or "maria" in vid.lower():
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
                          "$s.Rate = 2; "
                          f"$s.Speak('{text.replace(chr(39), chr(39) * 2)}'); "
                          "$s.Dispose()")
                    subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                   timeout=90, creationflags=0x08000000)
                else:
                    subprocess.run(["espeak", "-v", "pt-br", text],
                                   timeout=60)
            except Exception:
                pass
            finally:
                self.busy = False


# ----------------------------------------------------------------------------
# WEBCAM (opcional)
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
            return True, "A webcam já está ligada!"
        self.error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        time.sleep(1.2)
        if self.error:
            return False, self.error
        return True, "Câmera ligada! Estou olhando para você."

    def stop(self):
        self._stop.set()
        self.active = False
        self.look["x"] = self.look["y"] = 0

    def _run(self):
        try:
            import cv2  # opcional
        except Exception:
            self.error = ("Preciso do pacote opencv-python para te ver. "
                          "Instale com:  pip install opencv-python")
            return
        cap = None
        try:
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                self.error = "Não encontrei nenhuma webcam conectada."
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
            self.error = f"Erro na webcam: {e}"
        finally:
            self.active = False
            if cap is not None:
                cap.release()


# ----------------------------------------------------------------------------
# EMOÇÃO DA RESPOSTA
# ----------------------------------------------------------------------------
HAPPY_W = ["legal", "ótimo", "otimo", "obrigad", "😄", "😊", "🎉", "❤",
           "haha", "kkk", "parabéns", "sucesso"]
SAD_W = ["sinto muito", "desculp", "triste", "infelizmente", "erro", "falhou"]
SURPRISED_W = ["uau", "nossa", "wow", "?!", "incrível", "caramba"]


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

# Sprite do cursor (setinha): X = contorno escuro, # = preenchimento ciano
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
AX0, AY0 = 3, 3   # offset do cursor dentro da grade


class LumiApp:
    def __init__(self):
        # JANELA PRINCIPAL = a janelinha de conversa (normal, interativa)
        self.root = tk.Tk()
        self.root.title("Lumi — sua assistente")
        self.root.geometry("400x540+60+100")
        self.root.configure(bg="#202020")
        self.root.protocol("WM_DELETE_WINDOW", self.hide_chat)

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()

        # ---------------- subsistemas ----------------
        self.speaker = Speaker()
        self.eye = EyeTracker()
        self.ui_queue = queue.Queue()
        self.history = []
        self.click_mode = False
        self.pending_type = None     # texto a digitar após o clique
        self.perm_modes = {
            "ver_tela": load_prefs().get("ver_tela", "perguntar"),
            "apertar_enter": load_prefs().get("apertar_enter", "perguntar"),
        }

        # ---------------- PET (janela flutuante) ----------------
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

        # ---------------- overlay de cliques (tela toda) ----------------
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

        # ---------------- interação com o pet ----------------
        self.canvas.bind("<Button-1>", self._on_pet_press)
        self.canvas.bind("<B1-Motion>", self._on_pet_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_pet_release)
        self.canvas.bind("<Button-3>", self._show_menu)
        self._drag = None

        self.menu = tk.Menu(self.root, tearoff=0, font=("Courier New", 10))
        self.menu.add_command(label="💬  Conversar", command=self.show_chat)
        self.menu.add_command(label="👆  Clicar onde eu apontar",
                              command=self.start_click_mode)
        self.menu.add_command(label="🕹  Cursor flutuante",
                              command=self.toggle_float_cursor)
        self.menu.add_command(label="📷  Olhar para mim (webcam)",
                              command=self.toggle_webcam)
        self.menu.add_command(label="⚙  Configurar IA (provedor/chave)",
                              command=lambda: config_dialog(self.root))
        self.menu.add_command(label="🚶  Pausar caminhada",
                              command=self.toggle_walk)
        self.menu.add_separator()
        self.menu.add_command(label="❌  Sair", command=self.quit)

        # ---------------- mini cursor flutuante ----------------
        self.cursor_win = None

        # ---------------- UI da conversa ----------------
        self._build_chat()

        self.tick()
        self.pet.after(700, lambda: self.show_bubble("Oi! Sou a Lumi"))
        self.pet.after(1000, lambda: self.speaker.say(
            "Olá! Sou a Lumi. Pode pedir: clique aqui, escreva um texto, "
            "ou abrir o cursor flutuante."))

    # =====================================================================
    # JANELINHA DE CONVERSA
    # =====================================================================
    def _build_chat(self):
        header = tk.Frame(self.root, bg="#1E1E1E")
        header.pack(fill="x")
        tk.Label(header, text="= LUMI =", bg="#1E1E1E", fg="#AED581",
                 font=("Courier New", 15, "bold")).pack(pady=8)

        self.log = tk.Text(
            self.root, bg="#111111", fg="#E8E8E8", wrap="word",
            font=("Courier New", 10), state="disabled", relief="flat",
            padx=12, pady=10, insertbackground="#E8E8E8",
            selectbackground="#4A7EBB")
        self.log.pack(fill="both", expand=True, padx=10, pady=(10, 6))

        self.log.tag_config("you", foreground="#82B1FF",
                            font=("Courier New", 10, "bold"))
        self.log.tag_config("lumi", foreground="#AED581",
                            font=("Courier New", 10, "bold"))
        self.log.tag_config("msg", foreground="#E8E8E8",
                            spacing1=2, spacing3=8)
        self.log.tag_config("sys", foreground="#8A8A8A",
                            font=("Courier New", 9, "italic"))

        entry_frame = tk.Frame(self.root, bg="#666666", bd=0)
        entry_frame.pack(fill="x", padx=10, pady=(0, 4))
        self.entry = tk.Entry(
            entry_frame, bg="#2A2A2A", fg="white", relief="flat",
            insertbackground="white", font=("Courier New", 12))
        self.entry.pack(fill="x", padx=2, pady=2, ipady=9)
        self.entry.bind("<Return>", lambda e: self.send_message())

        self._placeholder = "  > Digite aqui e aperte Enter..."
        self._has_placeholder = True
        self.entry.insert(0, self._placeholder)
        self.entry.config(fg="#777777")
        self.entry.bind("<FocusIn>", self._clear_placeholder)
        self.entry.bind("<FocusOut>", self._put_placeholder)

        tk.Button(self.root, text="[ ENVIAR ]", command=self.send_message,
                  bg="#558B2F", fg="white", relief="flat",
                  font=("Courier New", 12, "bold"),
                  activebackground="#689F38", activeforeground="white",
                  cursor="hand2").pack(fill="x", padx=10, pady=(4, 10),
                                       ipady=6)

        self._chat_append("sys",
                          "Tenho FERRAMENTAS! Peca: 'abra o bloco de notas' | "
                          "'clique no botao enviar' | 'escreva bom dia e de "
                          "enter' | 'rola a pagina pra cima' | 'o que voce "
                          "ve na tela?' | 'apontar' | 'abrir cursor "
                          "flutuante'")

    def show_chat(self):
        self.root.deiconify()
        self.root.lift()
        self.entry.focus_set()

    def hide_chat(self):
        self.root.withdraw()
        self.show_bubble("Volto quando chamar!")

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

    def _chat_append(self, who, text, typewriter=False):
        log = self.log
        # se há um "máquina de escrever" pendente, finaliza-o imediatamente
        if getattr(self, "_tw_after", None):
            try:
                self.root.after_cancel(self._tw_after)
            except Exception:
                pass
            self._tw_after = None
        if getattr(self, "_tw_rest", None):
            log.configure(state="normal")
            log.insert("end", self._tw_rest, "msg")
            log.configure(state="disabled")
            self._tw_rest = None

        log.configure(state="normal")
        if who == "sys":
            log.insert("end", f"— {text} —\n", "sys")
            log.configure(state="disabled")
            log.see("end")
            return
        name = "Você" if who == "you" else "Lumi"
        tag = "you" if who == "you" else "lumi"
        log.insert("end", f"{name}:  ", tag)
        if typewriter:
            idx = [0]
            self._tw_rest = None

            def step():
                log.configure(state="normal")
                end = min(idx[0] + 2, len(text))
                log.insert("end", text[idx[0]:end], "msg")
                log.configure(state="disabled")
                log.see("end")
                idx[0] = end
                if end < len(text):
                    self._tw_rest = text[idx[0]:]
                    self._tw_after = self.root.after(18, step)
                else:
                    self._tw_after = None
                    self._tw_rest = None
            self._tw_rest = text
            step()
        else:
            log.insert("end", f"{text}\n", "msg")
            log.configure(state="disabled")
            log.see("end")

    # =====================================================================
    # COMANDOS EXECUTÁVEIS (interpretados antes da API)
    # =====================================================================
    CLICK_WORDS = ("clique", "clica", "clicar", "click", "aperte o botao",
                   "aperte o botão")
    TYPE_WORDS = ("escreva", "escreve", "digite", "digita", "escrever",
                  "digitar")

    def try_command(self, text):
        """Atalhos instantâneos. False = vai para o chat com ferramentas."""
        t = text.lower().strip()

        # ---- cursor flutuante ----
        if "cursor" in t:
            if any(w in t for w in ("flutuante", "mini", "soltar", "abrir",
                                    "ativar", "criar")):
                self.toggle_float_cursor()
                on = self.cursor_win is not None
                self._local_reply(
                    "Cursor flutuante ativado! Arraste a mãozinha e clique "
                    "nela para clicar onde ela estiver." if on else
                    "Cursor flutuante fechado.")
                return True

        # ---- modo apontar manual ----
        if re.search(r"\bapontar\b", t):
            self._local_reply("Modo apontar aberto: clique no alvo na tela!")
            self.start_click_mode()
            return True

        # ---- clique com local explícito (instantâneo, sem API) ----
        if any(w in t for w in self.CLICK_WORDS):
            double = "duplo" in t or "duas vezes" in t
            m = (re.search(r'\(\s*(-?\d+)\s*[,;x ]\s*(-?\d+)\s*\)', t) or
                 re.search(r'x\s*=\s*(-?\d+)\D+y\s*=\s*(-?\d+)', t))
            if m:
                tx, ty = int(m.group(1)), int(m.group(2))
                self._guided_click(tx, ty, double=double)
                self._local_reply(f"Andando até ({tx}, {ty}) para clicar!")
                return True
            if "centro" in t:
                tx, ty = self.screen_w // 2, self.screen_h // 2
                self._guided_click(tx, ty, double=double)
                self._local_reply("Indo clicar no centro da tela!")
                return True
            if "aqui" in t or "mouse" in t:
                mx, my = get_mouse_pos()
                self._guided_click(mx, my, double=double)
                self._local_reply("Cliquei onde está o seu mouse!")
                return True
            # sem local explícito: deixa o modelo decidir com as ferramentas
            return False

        # ---- descrever / olhar a tela (direto) ----
        if re.search(r"(ve[jé]\s+a\s+tela|o\s+que\s+voc[eê]\s+(v[eé]|t[aá]\s*"
                     r"vendo|est[aá]\s*vendo)|descreva\s+a\s+tela|"
                     r"print\s+da\s+tela|o\s+que\s+t[aá]\s+na\s+tela)", t):
            self._describe_screen()
            return True

        return False

    def _local_reply(self, text):
        self._chat_append("lumi", text, typewriter=True)
        self.show_bubble(text[:36], secs=4)
        self.speaker.say(text)

    # =====================================================================
    # FERRAMENTAS (function calling) — o modelo decide e executa
    # =====================================================================
    # =====================================================================
    # PERMISSÃO PARA VER A TELA
    # =====================================================================
    def _ask_permission(self, key, titulo, linha1, linha2):
        """True se permitido. Se 'perguntar', abre o diálogo (na thread da
        UI) e bloqueia a thread chamante até responder."""
        modo = self.perm_modes.get(key, "perguntar")
        if modo == "sempre":
            return True
        if modo == "nunca":
            return False
        box = {"ev": threading.Event(), "allow": False}
        self.ui_queue.put(("perm", (box, key, titulo, linha1, linha2)))
        box["ev"].wait(timeout=180)
        return box["allow"]

    def _screen_permission(self):
        return self._ask_permission(
            "ver_tela", "Lumi quer ver a tela",
            "Lumi precisa OLHAR a tela do PC\npara executar o que você pediu.",
            "Ela tira um print e envia para a IA.")

    def _enter_permission(self):
        """Para chamar de thread de trabalho (ferramentas)."""
        return self._ask_permission(
            "apertar_enter", "Lumi quer apertar ENTER",
            "Lumi vai apertar a tecla ENTER\nno que estiver em foco na tela.",
            "Isso pode enviar algo (ex.: uma mensagem).")

    def _enter_permission_ui(self):
        """Para chamar da thread da UI (fluxo guiado): diálogo modal."""
        modo = self.perm_modes.get("apertar_enter", "perguntar")
        if modo == "sempre":
            return True
        if modo == "nunca":
            return False
        box = {"ev": threading.Event(), "allow": False}
        win = self._build_perm_dialog(
            box, "apertar_enter", "Lumi quer apertar ENTER",
            "Lumi vai apertar a tecla ENTER\nno que estiver em foco na tela.",
            "Isso pode enviar algo (ex.: uma mensagem).")
        self.root.wait_window(win)
        return box["allow"]

    def _shot_if_allowed(self):
        """Print da tela se permitido; None se o usuário negou."""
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
        tk.Checkbutton(win, text="Relembre minha escolha",
                       variable=lembrar, bg="#202020", fg="#E0E0E0",
                       activebackground="#202020", activeforeground="#E0E0E0",
                       selectcolor="#353535",
                       font=("Courier New", 8)).pack(padx=14, pady=(0, 8))

        def escolha(tipo):
            box["allow"] = tipo in ("sempre", "vez")
            if lembrar.get() and tipo in ("sempre", "nunca"):
                self.perm_modes[key] = tipo
                prefs = load_prefs()
                prefs[key] = tipo
                save_prefs(prefs)
            win.destroy()
            box["ev"].set()

        btns = tk.Frame(win, bg="#202020")
        btns.pack(padx=14, pady=(0, 12))
        tk.Button(btns, text="Permitir sempre", width=14,
                  command=lambda: escolha("sempre"),
                  font=("Courier New", 8, "bold")).grid(row=0, column=0,
                                                        padx=3)
        tk.Button(btns, text="Dessa vez", width=10,
                  command=lambda: escolha("vez"),
                  font=("Courier New", 8, "bold")).grid(row=0, column=1,
                                                        padx=3)
        tk.Button(btns, text="Nunca", width=8,
                  command=lambda: escolha("nunca"),
                  font=("Courier New", 8, "bold")).grid(row=0, column=2,
                                                        padx=3)
        win.protocol("WM_DELETE_WINDOW", lambda: escolha("fechar"))
        x0 = self.root.winfo_x() + 60
        y0 = self.root.winfo_y() + 60
        win.geometry(f"+{x0}+{y0}")
        return win

    def _show_perm_dialog(self, data):
        self._build_perm_dialog(*data)

    def exec_tool(self, name, args):
        """Executa uma ferramenta e devolve o resultado (texto) ao modelo."""
        try:
            if name == "olhar_tela":
                shot = self._shot_if_allowed()
                if shot is None:
                    return ("PERMISSAO_NEGADA: o usuario nao deixou ver a "
                            "tela. Nao repita a ferramenta; explique.")
                return vision_describe(shot)

            if name == "clicar_em":
                alvo = str(args.get("descricao", ""))[:200]
                shot = self._shot_if_allowed()
                if shot is None:
                    return ("PERMISSAO_NEGADA: o usuario nao deixou ver a "
                            "tela. Nao repita a ferramenta; explique.")
                dec = vision_decide(f"Clique no elemento: {alvo}", "", shot)
                if str(dec.get("acao", "")).lower() == "falhou":
                    return ("ELEMENTO_NAO_ENCONTRADO: " +
                            str(dec.get("resposta", ""))[:150])
                x, y = dec.get("x"), dec.get("y")
                if x is None or y is None:
                    return ("ELEMENTO_NAO_ENCONTRADO: o modelo de visao nao "
                            "retornou coordenadas")
                rx, ry = _to_real(x, y, shot)
                self._quick_click_fx(rx, ry)
                real_mouse_click(rx, ry, blocking=True)
                return f"OK: cliquei em ({rx}, {ry}) no alvo '{alvo}'"

            if name == "localizar_na_tela":
                alvo = str(args.get("descricao", ""))[:200]
                shot = self._shot_if_allowed()
                if shot is None:
                    return ("PERMISSAO_NEGADA: o usuario nao deixou ver a "
                            "tela. Nao repita a ferramenta; explique.")
                dec = vision_locate(alvo, shot)
                if str(dec.get("acao", "")).lower() == "falhou":
                    return ("ELEMENTO_NAO_ENCONTRADO: " +
                            str(dec.get("resposta", ""))[:150])
                caixa = dec.get("caixa")
                if (not isinstance(caixa, (list, tuple)) or
                        len(caixa) != 4):
                    return ("LOCALIZACAO_FALHOU: o modelo de visao nao "
                            "retornou a caixa do elemento")
                try:
                    x1n, y1n, x2n, y2n = (float(v) for v in caixa)
                except (TypeError, ValueError):
                    return "LOCALIZACAO_FALHOU: caixa invalida"
                if x2n < x1n:
                    x1n, x2n = x2n, x1n
                if y2n < y1n:
                    y1n, y2n = y2n, y1n
                ax1, ay1 = _to_real(x1n, y1n, shot)
                ax2, ay2 = _to_real(x2n, y2n, shot)
                cx, cy = (ax1 + ax2) // 2, (ay1 + ay2) // 2
                self._quick_click_fx(cx, cy)
                return (f"OK: '{alvo}' esta na caixa "
                        f"({ax1},{ay1})-({ax2},{ay2}) pixels; "
                        f"centro=({cx},{cy}); "
                        f"tamanho={ax2 - ax1}x{ay2 - ay1}px")

            if name == "clicar_coordenada":
                rx = int(args.get("x", 0))
                ry = int(args.get("y", 0))
                self._quick_click_fx(rx, ry)
                real_mouse_click(rx, ry, double=bool(args.get("duplo")),
                                 blocking=True)
                return f"OK: cliquei em ({rx}, {ry})"

            if name == "digitar_texto":
                txt = str(args.get("texto", ""))
                quer_enter = bool(args.get("apertar_enter"))
                if quer_enter and not self._enter_permission():
                    type_text(txt, enter_after=False, blocking=True)
                    return ("OK: digitei o texto, mas o usuario NAO "
                            "autorizou apertar Enter. Nao insista.")
                type_text(txt, enter_after=quer_enter, blocking=True)
                msg = f"OK: digitei '{txt[:40]}'"
                return msg + (" e apertei Enter" if quer_enter else "")

            if name == "teclar_enter":
                if not self._enter_permission():
                    return ("NEGADO: o usuario nao autorizou apertar "
                            "Enter. Nao insista.")
                type_text("", enter_after=True, blocking=True)
                return "OK: apertei Enter"

            if name == "rolar_pagina":
                delta = 120 * max(1, int(args.get("cliques", 3)))
                if str(args.get("direcao", "baixo")).lower() in ("baixo",
                                                                 "down"):
                    delta = -delta
                for _ in range(3):
                    mouse_scroll(delta // 3)
                    time.sleep(0.08)
                return "OK: rolei a pagina"

            if name == "abrir_modo_apontar":
                self.ui_queue.put(("point", None))
                return ("OK: modo apontar aberto; o usuario vai clicar no "
                        "alvo na tela")

            return f"ferramenta desconhecida: {name}"
        except Exception as e:
            return f"ERRO na ferramenta {name}: {e}"

    def chat_tool_loop(self, user_text):
        """Conversa com ferramentas: o modelo pode chamar varias ate 8 rodas."""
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
                    return (msg.get("content") or "").strip() or "Prontinho!"
                # repassa a mensagem do assistente com os pedidos de tool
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
            return ("Usei várias ferramentas mas não concluí tudo. "
                    "Quer que eu tente de novo?")
        except Exception as e:
            return f"Deu erro ao usar as ferramentas ({e})"

    # =====================================================================
    # AGENTE DE VISÃO (o modelo VÊ a tela e executa)
    # =====================================================================
    def _start_vision_agent(self, goal):
        if getattr(self, "agent_busy", False):
            self._local_reply("Calma, ainda estou fazendo a terea anterior!")
            return
        self.agent_busy = True
        self.base_expr = "thinking"
        self.show_bubble("Vendo a tela...", secs=8)
        self._chat_append("sys", "👀 Vou olhar a tela e executar: " + goal)
        threading.Thread(target=self._vision_agent_work, args=(goal,),
                         daemon=True).start()

    def _vision_agent_work(self, goal):
        log = []
        try:
            for step in range(4):
                self.ui_queue.put(
                    ("agent", f"Passo {step + 1}/4: olhando a tela..."))
                shot = self._shot_if_allowed()
                if shot is None:
                    self.ui_queue.put(
                        ("reply", "Você não me deixou ver a tela, então "
                                  "não consegui fazer. Me dá permissão "
                                  "na próxima?"))
                    return
                dec = vision_decide(goal, "; ".join(log), shot)
                acao = str(dec.get("acao", "")).lower().strip()
                resposta = str(dec.get("resposta", "")).strip()

                if acao == "concluido":
                    self.ui_queue.put(("agent", "Tarefa concluída!"))
                    self.ui_queue.put(
                        ("reply", resposta or "Prontinho, consegui!"))
                    return
                if acao == "falhou":
                    self.base_expr = "sad"
                    self.ui_queue.put(
                        ("reply",
                         resposta or "Não encontrei isso na tela..."))
                    return

                x, y = dec.get("x"), dec.get("y")
                if x is None or y is None:
                    log.append("passo sem coordenadas")
                    continue
                rx, ry = _to_real(x, y, shot)
                self.ui_queue.put(("agent", f"Acao: {acao} em ({rx}, {ry})"))

                if acao == "duplo":
                    self._quick_click_fx(rx, ry)
                    real_mouse_click(rx, ry, double=True, blocking=True)
                    log.append(f"duplo clique ({rx},{ry})")
                elif acao in ("clicar", "click"):
                    self._quick_click_fx(rx, ry)
                    real_mouse_click(rx, ry, blocking=True)
                    log.append(f"clicou ({rx},{ry})")
                elif acao == "escrever":
                    self._quick_click_fx(rx, ry)
                    real_mouse_click(rx, ry, blocking=True)
                    time.sleep(0.7)
                    txt = str(dec.get("texto", ""))
                    type_text(txt, blocking=True)
                    log.append(f"escreveu '{txt[:25]}'")
                elif acao == "enter":
                    if self._enter_permission():
                        type_text("", enter_after=True, blocking=True)
                        log.append("enter")
                    else:
                        log.append("enter negado pelo usuario")
                else:
                    log.append(f"acao desconhecida: {acao}")
                time.sleep(1.4)

            self.base_expr = "sad"
            self.ui_queue.put(
                ("reply", "Tentei 4 passos e não concluí. Abri o modo "
                          "apontar para você me mostrar o alvo!"))
            self.ui_queue.put(("point", None))
        except Exception as e:
            self.base_expr = "sad"
            self.ui_queue.put(
                ("reply", f"Não consegui usar a visão agora ({e}). "
                          "Abri o modo apontar para você me guiar!"))
            self.ui_queue.put(("point", None))
        finally:
            self.agent_busy = False

    def _describe_screen(self):
        if getattr(self, "agent_busy", False):
            self._local_reply("Espera, estou ocupada!")
            return
        self.agent_busy = True
        self.base_expr = "thinking"
        self.show_bubble("Olhando...", secs=8)
        self._chat_append("sys", "👀 Tirando um print da tela...")

        def work():
            try:
                shot = self._shot_if_allowed()
                if shot is None:
                    self.ui_queue.put(
                        ("reply", "Tudo bem, não vou olhar a tela! "
                                  "Se mudar de ideia, é só pedir de novo."))
                    return
                desc = vision_describe(shot)
                self.ui_queue.put(("reply", desc))
            except Exception as e:
                self.ui_queue.put(
                    ("reply", f"Não consegui ver a tela agora ({e})."))
            finally:
                self.agent_busy = False
        threading.Thread(target=work, daemon=True).start()

    # =====================================================================
    # ENVIO DE MENSAGEM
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

        # caminho normal: conversa COM ferramentas (o modelo decide agir)
        self.history.append({"role": "user", "content": text})
        if len(self.history) > 16:
            self.history = self.history[-16:]
        self.base_expr = "thinking"
        self.show_bubble("Pensando...")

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
    # LAÇO PRINCIPAL
    # =====================================================================
    def tick(self):
        now = time.time()

        # falha segura: modo apontar nunca fica preso na tela
        if self.click_mode and now > self._select_deadline:
            self._cancel_click_mode()
            self.show_bubble("Modo apontar cancelado")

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
                        "sys", "Modo apontar aberto: clique no alvo na tela.")
                    self.start_click_mode()
                elif kind == "perm":
                    self._show_perm_dialog(data)
                elif kind == "error":
                    self.base_expr = "sad"
                    self.show_bubble("Ops, deu erro")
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
    # DESENHO — bichinho pixelado estilo Tamagotchi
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

        # sombra
        sy = oy + GH * PX + 2
        for i in range(-3, 4):
            c.create_rectangle(ox + (8 + i) * PX, sy,
                               ox + (9 + i) * PX, sy + PX // 2,
                               fill=GRAY, outline="")

        # corpo: cursor ciano envolto por uma nuvem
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

        # rosto no corpo do cursor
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

        # rastro esticado na direção do alvo do clique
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
    # INTERAÇÃO COM O PET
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
        lbl = ("▶  Retomar caminhada" if self.walk_paused
               else "🚶  Pausar caminhada")
        self.menu.entryconfigure(4, label=lbl)

    def toggle_webcam(self):
        if self.eye.active:
            self.eye.stop()
            self.menu.entryconfigure(3, label="📷  Olhar para mim (webcam)")
            self.show_bubble("Tchau, camera!")
        else:
            ok, msg = self.eye.start()
            if ok:
                self.menu.entryconfigure(3, label="📷  Desligar webcam")
                self.show_bubble("Estou te vendo!")
            else:
                self.show_bubble(msg.split("(")[0][:30])
            self._chat_append("sys", msg)

    # =====================================================================
    # CLIQUE ASSISTIDO (overlay)
    # =====================================================================
    def start_click_mode(self):
        self.click_mode = True
        self._select_deadline = time.time() + 60   # falha segura: 60 s
        self.overlay.deiconify()
        self.overlay.attributes("-topmost", True)
        # reaplica a cor transparente com a janela já mapeada (fix confiável)
        _set_transparent(self.overlay)
        # no modo apontar o overlay PRECISA receber o clique
        self.root.update_idletasks()
        set_click_through(self.overlay, False)
        self.ov.delete("all")
        sw, sh = self.screen_w, self.screen_h
        self.ov.create_rectangle(sw / 2 - 310, 18, sw / 2 + 310, 66,
                                 fill="#1E1E1E", outline="#F5F5F0", width=3)
        self.ov.create_text(
            sw / 2, 42,
            text=">>  Clique no alvo  (ESC cancela)  <<",
            fill="white", font=("Courier New", 13, "bold"))
        self.overlay.focus_set()

    def _cancel_click_mode(self, _ev=None):
        self.click_mode = False
        self.pending_type = None
        self.ov.delete("all")
        self.overlay.withdraw()
        set_click_through(self.overlay, True)

    def _on_overlay_click(self, ev):
        if not self.click_mode:
            return
        tx, ty = ev.x_root, ev.y_root
        self.click_mode = False
        pending = self.pending_type
        self.pending_type = None
        # fecha o overlay de tela cheia IMEDIATAMENTE: ele nunca fica mapeado
        # durante a animação do clique
        self.ov.delete("all")
        self.overlay.withdraw()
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
        """Comando por chat: anda até (tx, ty), anima e clica."""
        def arrived():
            self.state = "clicking"
            self._perform_click(tx, ty, double=double)
        self.walk_to(max(0, min(tx - PET_W / 2, self.screen_w - PET_W)),
                     after=arrived)

    def _show_fx_window(self, cx, cy, size=360):
        """Janelinha LOCAL (nunca tela cheia) para a animação do clique."""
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
        """Mãozinha pixelada com o dedinho tocando o ponto (x, y)."""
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
            self.show_bubble("Cliquei!")
            self.speaker.say("Prontinho, cliquei!")
        self.root.after(1100, done)

    def _perform_type(self, tx, ty, text, enter_after):
        self._perform_click(tx, ty)

        def typing():
            self.base_expr = "talking"
            self.show_bubble("Digitando...", secs=2 + len(text) * 0.03)
            ok_enter = enter_after and self._enter_permission_ui()
            type_text(text, enter_after=ok_enter)

            def done():
                self.state = "idle"
                self.base_expr = "happy"
                msg = f"Escrevi '{text[:30]}'" + \
                      (" e apertei Enter!" if ok_enter else "!")
                self.show_bubble("Escrevi!")
                self._local_reply(msg)
            self.root.after(900 + int(len(text) * 45), done)

        self.root.after(1150, typing)

    # =====================================================================
    # MINI CURSOR FLUTUANTE
    # =====================================================================
    def toggle_float_cursor(self):
        if self.cursor_win is not None:
            self.cursor_win.destroy()
            self.cursor_win = None
            return
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-transparentcolor", TRANS)
        win.configure(bg=TRANS)
        mx, my = get_mouse_pos()
        win.geometry(f"{CUR_W}x{CUR_H}+{mx - CUR_W // 2}+{my - CUR_H // 2}")
        cv = tk.Canvas(win, width=CUR_W, height=CUR_H, bg=TRANS,
                       highlightthickness=0)
        cv.pack()
        # mãozinha pixelada apontando para baixo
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
                # clique rápido: clica de verdade no centro da mãozinha
                cx = win.winfo_x() + CUR_W // 2
                cy = win.winfo_y() + CUR_H // 2 + 10
                self._quick_click_fx(cx, cy)
                real_mouse_click(cx, cy)
            elif d[5]:
                # soltou depois de arrastar: também clica onde soltou
                cx = win.winfo_x() + CUR_W // 2
                cy = win.winfo_y() + CUR_H // 2 + 10
                self._quick_click_fx(cx, cy)
                real_mouse_click(cx, cy)

        cv.bind("<Button-1>", press)
        cv.bind("<B1-Motion>", motion)
        cv.bind("<ButtonRelease-1>", release)

        def menu(ev):
            m = tk.Menu(win, tearoff=0, font=("Courier New", 9))
            m.add_command(label="fechar cursor",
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
    # DPI-aware: coordenadas de clique/captura consistentes em telas com
    # escala (125%, 150%...)
    if IS_WINDOWS:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    ensure_config()   # pede provedor + chave de API no primeiro uso
    app = LumiApp()
    app.root.mainloop()


if __name__ == "__main__":
    main()
