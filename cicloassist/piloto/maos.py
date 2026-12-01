"""Clique e tecla — o mínimo, copiado do `piloto/maos_windows.py` da família.

⛔⛔ **Antes de cada gesto, a janela da frente é conferida** (`ForaDeFoco`). Tecla que cai na
janela errada vira atalho de outro programa — e o Ctrl+S no editor de texto do editor, ou uma
letra no MC, é o pior modo de falha: agir no programa errado, calado (banco: o caminho digitado
que virou Lift na timeline, 2026-10-13).
⛔ **F12 apertado = parar** (`Parado`), o freio da família. Sem borda aqui: os gestos do Assist
são curtos (um clique, uma tecla), e o editor vê a operação no cartão do chat.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

from . import tela as _tela  # noqa: F401  (declara o DPI antes de qualquer coordenada)

if sys.platform == "win32":
    _u = ctypes.windll.user32
    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
    _u.GetAncestor.restype = wintypes.HWND
    # ⚠️ O bit "apertada desde a última consulta" vem SUJO na 1ª consulta de um processo (banco,
    #    piloto `maos_windows.py`): uma leitura descartada aqui, senão a 1ª operação pararia sozinha.
    _u.GetAsyncKeyState(0x7B)


class ForaDeFoco(RuntimeError):
    pass


class Parado(RuntimeError):
    pass


VK_CONTROL, VK_ESC, VK_F12 = 0x11, 0x1B, 0x7B
VK_TAB, VK_RETURN, VK_SPACE = 0x09, 0x0D, 0x20


class _MOUSE(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _TECLA(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", _MOUSE), ("ki", _TECLA), ("pad", ctypes.c_byte * 32)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _enviar(*itens: _INPUT) -> None:
    arr = (_INPUT * len(itens))(*itens)
    _u.SendInput(len(itens), arr, ctypes.sizeof(_INPUT))


def _mouse(x: int, y: int, flags: int) -> _INPUT:
    vx, vy, vw, vh = (_u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    ax = int((x - vx) * 65535 / max(vw - 1, 1))
    ay = int((y - vy) * 65535 / max(vh - 1, 1))
    i = _INPUT(type=0)
    i.u.mi = _MOUSE(ax, ay, 0, flags | 0x8000 | 0x4000, 0, 0)  # ABSOLUTE | VIRTUALDESK
    return i


def _tecla_input(vk: int, solta: bool) -> _INPUT:
    i = _INPUT(type=1)
    i.u.ki = _TECLA(vk, 0, 2 if solta else 0, 0, 0)
    return i


def freio() -> None:
    """Levanta `Parado` se o F12 foi apertado desde a última olhada."""
    if sys.platform == "win32" and _u.GetAsyncKeyState(VK_F12) & 0x8001:
        raise Parado("o F12 foi apertado — parei")


def da_frente() -> int:
    h = _u.GetForegroundWindow()
    return int(_u.GetAncestor(h, 2) or h or 0)  # GA_ROOT


def exigir_frente(hwnd: int) -> None:
    freio()
    if da_frente() != hwnd:
        raise ForaDeFoco("a janela da frente mudou — não vou agir em outro programa")


def _mostrar(x: int, y: int) -> None:
    """O cursor do Ciclo Assist vai até o ponto ANTES da ação (o editor vê onde o app age) — `piloto/cursor.py`."""
    try:
        from . import cursor
        cursor.clicar(x, y)
    except Exception:  # noqa: BLE001 — o cursor é aviso: sem ele o gesto segue
        pass


def clicar(hwnd: int, x: int, y: int) -> None:
    """Clique em (x, y) DE TELA, só com `hwnd` na frente."""
    exigir_frente(hwnd)
    _mostrar(x, y)
    exigir_frente(hwnd)
    _enviar(_mouse(x, y, 0x0001))                 # MOVE
    time.sleep(0.08)
    _enviar(_mouse(x, y, 0x0002), _mouse(x, y, 0x0004))  # DOWN, UP


def clicar_direito(hwnd: int, x: int, y: int) -> None:
    """Clique com o botão DIREITO em (x, y) de tela (abre menu de contexto), só com `hwnd` na frente."""
    exigir_frente(hwnd)
    _mostrar(x, y)
    exigir_frente(hwnd)
    _enviar(_mouse(x, y, 0x0001))                 # MOVE
    time.sleep(0.08)
    _enviar(_mouse(x, y, 0x0008), _mouse(x, y, 0x0010))  # RIGHTDOWN, RIGHTUP


def digitar(hwnd: int, texto: str) -> None:
    """Texto pelo teclado como UNICODE (`KEYEVENTF_UNICODE`): independe do layout do teclado,
    que é justamente o que o aviso de idioma do MC denuncia. Confere a frente a cada letra."""
    for c in texto:
        exigir_frente(hwnd)
        aperta, solta = _INPUT(type=1), _INPUT(type=1)
        aperta.u.ki = _TECLA(0, ord(c), 0x0004, 0, 0)
        solta.u.ki = _TECLA(0, ord(c), 0x0004 | 0x0002, 0, 0)
        _enviar(aperta, solta)
        time.sleep(0.02)


def tecla(hwnd: int, vk: int, *mods: int) -> None:
    """Uma tecla com modificadores, só com `hwnd` na frente."""
    exigir_frente(hwnd)
    _enviar(*[_tecla_input(m, False) for m in mods], _tecla_input(vk, False),
            _tecla_input(vk, True), *[_tecla_input(m, True) for m in reversed(mods)])


# ── clique por MENSAGEM: sem foco, sem mover o cursor ───────────────────────────────────────────────────────────────

def _u_msg():
    """Um `user32` PRÓPRIO para o clique por mensagem: tipos declarados no `ctypes.windll` compartilhado vazam para o
    resto do app (a foto da tela quebrou assim, 2026-11-30)."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.ChildWindowFromPointEx.restype = wintypes.HWND
    u.ChildWindowFromPointEx.argtypes = [wintypes.HWND, wintypes.POINT, ctypes.c_uint]
    u.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    u.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
    return u


def _filha_sob(top: int, x_tela: int, y_tela: int) -> tuple[int, int, int]:
    """A janela-filha MAIS FUNDA sob o ponto de tela e o ponto no cliente dela (copiado do piloto da família)."""
    u = _u_msg()
    h = top
    while True:
        pt = wintypes.POINT(x_tela, y_tela)
        u.ScreenToClient(h, ctypes.byref(pt))
        c = u.ChildWindowFromPointEx(h, pt, 1 | 2 | 4)   # pula invisível, desabilitada e transparente
        if not c or c == h:
            return h, pt.x, pt.y
        h = c


def msg_clicar(top: int, x_tela: int, y_tela: int) -> None:
    """Clique por MENSAGEM (`WM_LBUTTONDOWN/UP` à filha sob o ponto) em (x, y) DE TELA — sem pôr a janela na frente.

    ⭐ MEDIDO (2026-11-30, MC 24.6 Windows): responde aos avisos de abertura do MC (o Continue do trial, o OK da
    licença, o "Don't warn me again" do teclado) com o TERMINAL por cima e sem foco — onde o caminho por foco falhava
    ("o Windows não deixou pôr o aviso na frente"). ⚠️ A timeline do MC só aceita com ele ATIVO (banco, matriz F)."""
    freio()
    _mostrar(x_tela, y_tela)          # ⭐ o clique por mensagem não mexe no mouse do editor — o cursor do Assist mostra
    _u = _u_msg()
    h, x, y = _filha_sob(top, x_tela, y_tela)
    lp = (y & 0xFFFF) << 16 | (x & 0xFFFF)
    _u.PostMessageW(h, 0x0200, 0, lp)                   # WM_MOUSEMOVE
    time.sleep(0.05)
    _u.PostMessageW(h, 0x0201, 0x0001, lp)              # WM_LBUTTONDOWN, MK_LBUTTON
    _u.PostMessageW(h, 0x0202, 0, lp)                   # WM_LBUTTONUP
    time.sleep(0.3)
