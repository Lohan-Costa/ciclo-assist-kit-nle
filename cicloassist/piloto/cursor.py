"""O CURSOR do Ciclo Assist: o editor VÊ onde o app está agindo, sem que o app tome o mouse dele.

⭐ Pedido do autor (2026-11-30), depois de medir o "segundo mouse" do Jump Desktop (banco, matriz F: é DESENHO — uma janela
transparente por cima — e a ação é entrada sintética no MESMO cursor; o Windows tem um cursor por sessão): *"o Ciclo
Assist não deveria ganhar um mouse próprio e ficar visível quando estiver operando? sem atrapalhar o mouse do usuário"* e
*"se puder fazer o mouse se mexer com easy in e easy out… não seria um mouse se movendo linearmente entre ponto a e
ponto b"*.

Como:
- Uma janela LAYERED com alfa por pixel (`UpdateLayeredWindow`): a seta verde-água (o `--teal` do design system) com
  contorno branco e sombra, e a etiqueta "Ciclo Assist". Ela deixa o clique passar e nunca pega o foco
  (`WS_EX_TRANSPARENT | WS_EX_NOACTIVATE`) e fica FORA DAS FOTOS (`WDA_EXCLUDEFROMCAPTURE`) — como a borda.
- O desenho é feito UMA vez (numpy, com supersampling); a animação só move a janela: ease-in-out cúbico, ~60 quadros/s,
  a duração cresce com a distância (0,30–0,85 s).
- `clicar(x, y)` leva o cursor até o ponto (e espera chegar) e mostra um ANEL na ponta: quem chama faz a ação DEPOIS —
  a ação acompanha o cursor, inclusive a que é por MENSAGEM e não mexe no mouse do editor.
- Parado por `APAGA_S`, ele desvanece; a thread sai depois de `SAI_S` (e volta no próximo uso).
- ⛔ O gesto que PASSOU não toca (autor, 2026-12-24: "o mouse só aparece e vai pra posição depois, quando a tela de
  carregamento já está subindo"). MEDIDO: o cursor levava 5,7 s para nascer (a seta redesenhada em cada quadro do anel) e
  o clique só espera `ESPERA_S`. Agora o desenho é feito uma vez por processo, `aquecer()` o prepara antes da operação, e o
  gesto cujo clique já saiu é descartado.
- ⛔⛔ O callback da janela vive no MÓDULO (a lição da `borda.py`, 2026-11-04: o serviço caiu com `0xc0000005` porque a
  classe ficava apontando o callback de uma instância morta).

`CICLOASSIST_SEM_CURSOR=1` desliga; fora do Windows não faz nada.
"""

from __future__ import annotations

import functools
import logging
import math
import os
import queue
import sys
import threading
import time

from . import tela as _tela  # noqa: F401  (declara o DPI antes de qualquer coordenada)

log = logging.getLogger("cicloassist.piloto.cursor")

TEAL = (0x2B, 0xC4, 0xB4)          # --teal (design system "Lohan Costa · Apresentações")
TEAL_FUNDO = (0x1F, 0x8A, 0x80)    # --teal-fill: a etiqueta
ANEL = (0x5E, 0xE0, 0xCF)          # --on-dark-accent: o anel do clique (aparece no fundo escuro do MC)
ROTULO = "Ciclo Assist"
QUADROS_S = 60
APAGA_S = 2.5                      # parado tanto tempo, ele desvanece
ESPERA_S = 2.0                     # quanto o clique espera o cursor chegar
SAI_S = 30.0                       # apagado tanto tempo, a thread sai
PONTA = (26, 26)                   # onde fica a ponta da seta dentro da imagem (sobra para o anel)
TAMANHO = (200, 96)


def ligado() -> bool:
    return sys.platform == "win32" and os.environ.get("CICLOASSIST_SEM_CURSOR") != "1" and "pytest" not in sys.modules


def suavizar(t: float) -> float:
    """Ease-in-out CÚBICO: sai devagar, acelera no meio, freia ao chegar (0 → 0, 0,5 → 0,5, 1 → 1)."""
    t = min(1.0, max(0.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def duracao(de: tuple[int, int], para: tuple[int, int]) -> float:
    """O tempo do trajeto: curto anda rápido, longo não se arrasta (0,30 s parado perto, 0,85 s no máximo)."""
    d = math.hypot(para[0] - de[0], para[1] - de[1])
    return min(0.85, 0.30 + d / 2600.0) if d > 2 else 0.0


def entrar_escala(t: float) -> float:
    """A escala da ENTRADA (autor, 2026-11-30: "uma animação de entrada e saída, talvez de ampliação e redução"): de
    0,35 sobe com um leve passo além (~1,08) e assenta em 1 — o "ease-out back"."""
    t = min(1.0, max(0.0, t))
    c1 = 1.70158
    c3 = c1 + 1
    return 0.35 + 0.65 * (1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2)


#: quadros da entrada (e, ao contrário, da saída): ~0,2 s a 60 quadros/s
QUADROS_DE_ENTRADA = 12


def trajeto(de: tuple[int, int], para: tuple[int, int], quadros_s: int = QUADROS_S) -> list[tuple[int, int]]:
    """Os pontos de cada quadro do movimento, com a suavização (o último é exatamente `para`)."""
    n = max(1, round(duracao(de, para) * quadros_s))
    pontos = []
    for i in range(1, n + 1):
        f = suavizar(i / n)
        pontos.append((round(de[0] + (para[0] - de[0]) * f), round(de[1] + (para[1] - de[1]) * f)))
    return pontos


# ── a API ────────────────────────────────────────────────────────────────────────────────────────────────────────────

_fila: "queue.Queue[tuple]" = queue.Queue()
_trava = threading.Lock()
_thread: threading.Thread | None = None


def _subir() -> None:
    global _thread
    with _trava:
        if _thread and _thread.is_alive():
            return
        _thread = threading.Thread(target=_rodar, name="cursor-do-ciclo-assist", daemon=True)
        _thread.start()


def aquecer() -> None:
    """Prepara o cursor (sem mostrar nada) numa thread: quem vai pilotar chama no começo, bem antes do 1º clique."""
    if ligado():
        _subir()


def ir(x: int, y: int, esperar: bool = True, anel: bool = False) -> None:
    """Leva o cursor do Assist até (x, y) DE TELA. `esperar`: só volta quando ele chegou (a ação vem depois)."""
    if not ligado():
        return
    _subir()
    pronto, passou = threading.Event(), threading.Event()
    _fila.put(("ir", int(x), int(y), anel, pronto, passou))
    if esperar and not pronto.wait(ESPERA_S):
        passou.set()                       # a ação sai agora: mostrar o cursor indo até lá depois seria mentira
        log.info("o cursor não chegou a tempo em (%d, %d): o gesto sai sem ele", x, y)


def clicar(x: int, y: int) -> None:
    """O gesto de clique do Assist: vai até o ponto e mostra o anel. Quem chama faz a ação (real ou por mensagem)."""
    ir(x, y, esperar=True, anel=True)


def esconder() -> None:
    if ligado() and _thread and _thread.is_alive():
        _fila.put(("esconder",))


def _rodar() -> None:
    try:
        _Cursor().rodar()
    except Exception:  # noqa: BLE001 — o cursor é aviso: sem ele o piloto segue
        log.exception("o cursor do Ciclo Assist não subiu")


# ── o desenho (numpy) ────────────────────────────────────────────────────────────────────────────────────────────────

def _seta(escala: int):
    """A máscara da seta em `escala`× (supersampling): o DARDO de cantos arredondados — ponta no alto à esquerda, duas
    abas e o recorte no meio da base (autor, 2026-11-30: uma referência de formato do Noun Project; redesenhado aqui,
    não é o arquivo). Os cantos saem de uma ABERTURA morfológica (encolhe e dilata pelo mesmo raio)."""
    import numpy as np
    pts = [(0, 0), (50.5, 19.0), (31.0, 31.0), (19.0, 50.5)]          # ponta · aba direita · recorte · aba de baixo
    k = 0.62 * escala
    dx, dy = PONTA[0] * escala - 1.2 * escala, PONTA[1] * escala - 1.2 * escala   # a ponta ARREDONDADA cai na PONTA
    poli = [(dx + x * k, dy + y * k) for x, y in pts]
    w, h = TAMANHO[0] * escala, TAMANHO[1] * escala
    yy, xx = np.mgrid[0:h, 0:w]
    px, py = xx + 0.5, yy + 0.5
    dentro = np.zeros((h, w), bool)
    j = len(poli) - 1
    for i in range(len(poli)):
        xi, yi = poli[i]
        xj, yj = poli[j]
        cruza = ((yi > py) != (yj > py)) & (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi)
        dentro ^= cruza
        j = i
    r = round(2.2 * escala)                                           # o raio dos cantos (~2,2 px)
    m = dentro.astype(np.float32)
    return _dilatar(1.0 - _dilatar(1.0 - m, r), r) > 0.5              # abertura: os vértices arredondados


def _reduzir(m, escala: int):
    h, w = m.shape
    return m.reshape(h // escala, escala, w // escala, escala).mean(axis=(1, 3))


def _dilatar(m, r: int):
    import numpy as np
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out = np.maximum(out, np.roll(np.roll(m, dy, 0), dx, 1))
    return out


def _borrar(a, r: int):
    import numpy as np
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge")
    c = np.cumsum(np.cumsum(p, 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


@functools.lru_cache(maxsize=1)
def _camadas():
    """(contorno, miolo, sombra) da seta: a parte CARA do desenho, igual em todos os quadros. Só leitura."""
    import numpy as np
    s = 4
    seta_g = _seta(s).astype(np.float32)
    contorno = _reduzir(_dilatar(seta_g, 2 * s), s)                   # ~2 px de branco em volta
    miolo = _reduzir(seta_g, s)
    return contorno, miolo, _borrar(np.roll(np.roll(contorno, 2, 0), 1, 1), 3) * 0.45


def desenhar(texto_alfa=None, anel: float = 0.0):
    """A imagem BGRA PRÉ-MULTIPLICADA (uint8, `TAMANHO`) do cursor; `anel` 0–1 = o anel do clique crescendo."""
    import numpy as np
    contorno, miolo, sombra = _camadas()
    h, w = miolo.shape
    cor = np.zeros((h, w, 3), np.float32)
    alfa = np.zeros((h, w), np.float32)

    def por(camada_alfa, rgb):
        nonlocal cor, alfa
        a = np.clip(camada_alfa, 0, 1)[..., None]
        cor = cor * (1 - a) + np.array(rgb, np.float32)[None, None, :] * a
        alfa = alfa * (1 - a[..., 0]) + a[..., 0]

    por(sombra, (0, 0, 0))
    if anel > 0:
        yy, xx = np.mgrid[0:h, 0:w]
        r = 6 + 18 * anel
        d = np.hypot(xx + 0.5 - PONTA[0], yy + 0.5 - PONTA[1])
        por(np.clip(2.0 - np.abs(d - r), 0, 1) * (1 - anel * anel) * 0.95, ANEL)      # some devagar no fim
    por(contorno, (255, 255, 255))
    por(miolo, TEAL)
    if texto_alfa is not None:
        th, tw = texto_alfa.shape
        x0, y0 = PONTA[0] + 30, PONTA[1] + 36
        pill = np.zeros((h, w), np.float32)
        ph, pw = th + 8, tw + 18
        yy, xx = np.mgrid[0:ph, 0:pw]
        raio = ph / 2
        cx = np.clip(xx + 0.5, raio, pw - raio)
        dent = np.clip(raio - np.hypot(xx + 0.5 - cx, yy + 0.5 - raio) + 0.5, 0, 1)
        pill[y0:y0 + ph, x0:x0 + pw] = dent[: h - y0, : w - x0]
        por(_borrar(np.roll(pill, 1, 0), 2) * 0.35, (0, 0, 0))
        por(pill, TEAL_FUNDO)
        txt = np.zeros((h, w), np.float32)
        txt[y0 + 4:y0 + 4 + th, x0 + 9:x0 + 9 + tw] = texto_alfa[: h - y0 - 4, : w - x0 - 9]
        por(txt, (255, 255, 255))
    a8 = np.clip(alfa, 0, 1)
    bgra = np.zeros((h, w, 4), np.uint8)
    bgra[..., 0] = np.clip(cor[..., 2] * a8, 0, 255)                     # pré-multiplicado, em BGR
    bgra[..., 1] = np.clip(cor[..., 1] * a8, 0, 255)
    bgra[..., 2] = np.clip(cor[..., 0] * a8, 0, 255)
    bgra[..., 3] = np.clip(a8 * 255, 0, 255)
    return bgra


def escalar(img, f: float, alfa: float = 1.0):
    """A imagem BGRA pré-multiplicada `img` ampliada/reduzida por `f` EM TORNO DA PONTA (a ponta fica no lugar: é ela
    que aponta o alvo), bilinear, e com a opacidade `alfa`."""
    import numpy as np
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sx = (xx + 0.5 - PONTA[0]) / f + PONTA[0] - 0.5
    sy = (yy + 0.5 - PONTA[1]) / f + PONTA[1] - 0.5
    x0, y0 = np.floor(sx).astype(int), np.floor(sy).astype(int)
    fx, fy = (sx - x0)[..., None], (sy - y0)[..., None]
    src = np.pad(img.astype(np.float32), ((1, 1), (1, 1), (0, 0)))

    def pega(yi, xi):
        return src[np.clip(yi + 1, 0, h + 1), np.clip(xi + 1, 0, w + 1)]
    out = (pega(y0, x0) * (1 - fx) * (1 - fy) + pega(y0, x0 + 1) * fx * (1 - fy)
           + pega(y0 + 1, x0) * (1 - fx) * fy + pega(y0 + 1, x0 + 1) * fx * fy)
    return np.clip(out * alfa, 0, 255).astype(np.uint8)


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _u = ctypes.WinDLL("user32", use_last_error=True)
    _g = ctypes.WinDLL("gdi32", use_last_error=True)
    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _LRESULT = ctypes.c_ssize_t
    _WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    _u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _u.DefWindowProcW.restype = _LRESULT
    _u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                   wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    _u.CreateWindowExW.restype = wintypes.HWND
    _u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, wintypes.UINT]
    _u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _u.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    _u.DestroyWindow.argtypes = [wintypes.HWND]
    _u.GetDC.restype = wintypes.HDC
    _u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    _u.PeekMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    _u.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p, wintypes.HDC,
                                       ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p, wintypes.DWORD]
    _u.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT), wintypes.UINT]
    _g.CreateCompatibleDC.restype = wintypes.HDC
    _g.CreateCompatibleDC.argtypes = [wintypes.HDC]
    _g.CreateDIBSection.restype = wintypes.HBITMAP
    _g.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                    wintypes.HANDLE, wintypes.DWORD]
    _g.SelectObject.restype = wintypes.HGDIOBJ
    _g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    _g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    _g.DeleteDC.argtypes = [wintypes.HDC]
    _g.CreateFontW.restype = wintypes.HFONT
    _g.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
    _g.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
    _g.GdiFlush.argtypes = []
    _k.GetModuleHandleW.restype = wintypes.HMODULE

    class _CLASSE(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", _WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
                    ("hIconSm", wintypes.HICON)]

    class _BMI(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
                    ("cores", wintypes.DWORD * 4)]

    class _BLEND(ctypes.Structure):
        _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alfa", ctypes.c_ubyte), ("formato", ctypes.c_ubyte)]

    _CLASSE_NOME = "CicloAssistCursor"
    _WS_EX = 0x08 | 0x80 | 0x08000000 | 0x00080000 | 0x20   # TOPMOST TOOLWINDOW NOACTIVATE LAYERED TRANSPARENT
    _atual: list["_Cursor"] = []

    def _janela_do_processo(hwnd, msg, wp, lp):
        return _u.DefWindowProcW(hwnd, msg, wp, lp)

    _PROC_DO_PROCESSO = _WNDPROC(_janela_do_processo)       # ⛔ UM por processo, nunca solto (ver o cabeçalho)

    def _texto_alfa():
        """A cobertura (0–1) do texto da etiqueta, rasterizado pelo GDI (branco sobre preto, suavizado)."""
        import numpy as np
        w, h = 120, 20
        dc_t = _u.GetDC(None)
        dc = _g.CreateCompatibleDC(dc_t)
        bmi = _BMI(40 + 0, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bmi.biSize = 40
        bits = ctypes.c_void_p()
        bmp = _g.CreateDIBSection(dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        velho = _g.SelectObject(dc, bmp)
        fonte = _g.CreateFontW(-13, 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 4, 0, "Segoe UI")   # ANTIALIASED_QUALITY
        _g.SelectObject(dc, fonte)
        _g.SetBkMode(dc, 1)
        _g.SetTextColor(dc, 0xFFFFFF)
        r = wintypes.RECT(0, 0, w, h)
        _u.DrawTextW(dc, ROTULO, -1, ctypes.byref(r), 0x0 | 0x4 | 0x20 | 0x400)    # DT_CALCRECT
        tw, th = r.right, r.bottom
        r = wintypes.RECT(0, 0, w, h)
        _u.DrawTextW(dc, ROTULO, -1, ctypes.byref(r), 0x0 | 0x4 | 0x20)
        _g.GdiFlush()
        a = np.ctypeslib.as_array((ctypes.c_ubyte * (w * h * 4)).from_address(bits.value)).reshape(h, w, 4)
        cob = a[..., :3].max(axis=2).astype(np.float32) / 255.0
        _g.SelectObject(dc, velho)
        _g.DeleteObject(fonte)
        _g.DeleteObject(bmp)
        _g.DeleteDC(dc)
        _u.ReleaseDC(None, dc_t)
        return cob[: max(th, 1), : max(tw, 1)].copy()

    @functools.lru_cache(maxsize=1)
    def _quadros() -> dict:
        """Todos os quadros, uma vez por processo: a thread sai depois de `SAI_S` e a volta não redesenha nada."""
        try:
            txt = _texto_alfa()
        except Exception:  # noqa: BLE001 — sem o texto, só a seta
            txt = None
        quadros = {k: desenhar(txt, anel=k / 8) for k in range(0, 9)}
        # a ENTRADA: ampliando com um leve passo além, e a opacidade subindo junto (a saída toca ao contrário)
        n = QUADROS_DE_ENTRADA
        for i in range(1, n + 1):
            quadros[("e", i)] = escalar(quadros[0], entrar_escala(i / n), min(1.0, 1.6 * i / n))
        return quadros

    class _Cursor:
        def __init__(self) -> None:
            self.inst = _k.GetModuleHandleW(None)
            wc = _CLASSE(ctypes.sizeof(_CLASSE), 0, _PROC_DO_PROCESSO, 0, 0, self.inst, None, None, None, None,
                         _CLASSE_NOME, None)
            _u.RegisterClassExW(ctypes.byref(wc))          # já registrada (2ª subida): segue — o callback é o mesmo
            self.hwnd = _u.CreateWindowExW(_WS_EX, _CLASSE_NOME, "Ciclo Assist — cursor", 0x80000000,
                                           0, 0, TAMANHO[0], TAMANHO[1], None, None, self.inst, None)
            _u.SetWindowDisplayAffinity(self.hwnd, 0x11)    # WDA_EXCLUDEFROMCAPTURE: fora das fotos
            self.quadros = _quadros()
            self.pos: tuple[int, int] | None = None
            self.visivel = False
            self.alfa = 0
            self.ultimo_uso = time.monotonic()
            self._preparar_dc()

        def _preparar_dc(self) -> None:
            self.dc_tela = _u.GetDC(None)
            self.dc = _g.CreateCompatibleDC(self.dc_tela)
            bmi = _BMI(40, TAMANHO[0], -TAMANHO[1], 1, 32, 0, 0, 0, 0, 0, 0)
            self.bits = ctypes.c_void_p()
            self.bmp = _g.CreateDIBSection(self.dc, ctypes.byref(bmi), 0, ctypes.byref(self.bits), None, 0)
            _g.SelectObject(self.dc, self.bmp)
            self.quadro_atual = -1

        def _por(self, k: int, x: int, y: int, alfa: int) -> None:
            if k != self.quadro_atual:
                img = self.quadros[k]
                ctypes.memmove(self.bits.value, img.ctypes.data, img.nbytes)
                self.quadro_atual = k
            pt_d = wintypes.POINT(x - PONTA[0], y - PONTA[1])
            tam = wintypes.SIZE(TAMANHO[0], TAMANHO[1])
            pt_s = wintypes.POINT(0, 0)
            bl = _BLEND(0, 0, max(0, min(255, alfa)), 1)
            _u.UpdateLayeredWindow(self.hwnd, self.dc_tela, ctypes.byref(pt_d), ctypes.byref(tam), self.dc,
                                   ctypes.byref(pt_s), 0, ctypes.byref(bl), 2)           # ULW_ALPHA
            if not self.visivel:
                _u.ShowWindow(self.hwnd, 4)                                               # SW_SHOWNOACTIVATE
                _u.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
                self.visivel = True

        def _bombear(self) -> None:
            msg = wintypes.MSG()
            while _u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                _u.TranslateMessage(ctypes.byref(msg))
                _u.DispatchMessageW(ctypes.byref(msg))

        def _ir(self, x: int, y: int, anel: bool) -> None:
            if self.pos is None or not self.visivel:
                # aparece perto do mouse do editor e desliza até o alvo (de onde ele "sai" não importa)
                pt = wintypes.POINT()
                _u.GetCursorPos(ctypes.byref(pt))
                self.pos = (pt.x + 40, pt.y + 40)
                for i in range(1, QUADROS_DE_ENTRADA + 1):        # ENTRA ampliando (~0,2 s)
                    self._por(("e", i), *self.pos, 255)
                    time.sleep(1 / QUADROS_S)
                self.alfa = 255
            pontos, inicio, i = trajeto(self.pos, (x, y)), time.monotonic(), 0
            while i < len(pontos):                       # pelo RELÓGIO: com a máquina ocupada pula quadros, não atrasa
                self._por(0, *pontos[i], 255)
                self._bombear()
                proximo = max(i + 1, int((time.monotonic() - inicio) * QUADROS_S))
                time.sleep(max(0.0, inicio + proximo / QUADROS_S - time.monotonic()))
                i = proximo
            self.pos = (x, y)
            self._por(0, x, y, 255)
            if anel:
                for k in range(1, 9):
                    self._por(k, x, y, 255)
                    time.sleep(0.028)
                self._por(0, x, y, 255)
            self.ultimo_uso = time.monotonic()

        def _apagar(self) -> None:
            if not self.visivel or self.pos is None:
                return
            for i in range(QUADROS_DE_ENTRADA, 0, -1):          # SAI reduzindo (a entrada ao contrário)
                self._por(("e", i), *self.pos, 255)
                time.sleep(1 / QUADROS_S)
            self._por(("e", 1), *self.pos, 0)
            _u.ShowWindow(self.hwnd, 0)
            self.visivel = False

        def rodar(self) -> None:
            _atual.append(self)
            try:
                while True:
                    self._bombear()
                    try:
                        cmd = _fila.get(timeout=0.1)
                    except queue.Empty:
                        ocioso = time.monotonic() - self.ultimo_uso
                        if self.visivel and ocioso > APAGA_S:
                            self._apagar()
                        if not self.visivel and ocioso > SAI_S:
                            return
                        continue
                    if cmd[0] == "ir":
                        try:
                            if not cmd[5].is_set():
                                self._ir(cmd[1], cmd[2], cmd[3])
                        finally:
                            cmd[4].set()
                    elif cmd[0] == "esconder":
                        self._apagar()
            finally:
                _atual.remove(self)
                _u.DestroyWindow(self.hwnd)
                _g.DeleteObject(self.bmp)
                _g.DeleteDC(self.dc)
                _u.ReleaseDC(None, self.dc_tela)
