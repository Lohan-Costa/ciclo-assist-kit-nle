"""Os AVISOS conhecidos do Media Composer, respondidos desde o LANÇAMENTO — sem esperar um prazo estourar.

⭐⭐ Pedido do autor (2026-11-30): "as mensagens que aparecem atrapalhando o Media Composer fazem você se perder… precisamos
prever as possíveis janelas… a tela de trial e internet, e a janela de conflito de teclado deviam ser super conhecidas".
Antes, o `abrir` só conhecia o aviso de teclado (pelo título e pela forma); o trial e a licença ficavam para o agente do
piloto, chamado só quando o laço desistia — e o foco disputado com outra janela fazia o "não deixou pôr na frente".

Como:
- Cada janela VISÍVEL do MC que não é a principal nem a Select Project é fotografada pelo `PrintWindow` (vale COBERTA por
  outra janela, sem foco) e comparada com o catálogo (`avisos_do_mc/catalogo.json` + a foto de referência `.npy`, em
  cinza): o título igual, a mesma proporção, uma escala de monitor (0,75–1,34) e a diferença média abaixo do limite,
  sem a barra de título. O que leva CLIQUE precisa também ter o mesmo desenho de letras e botões (`semelhanca`).
- A resposta é um CLIQUE POR MENSAGEM no ponto do catálogo (fração da janela): não precisa de foco nem mexe no cursor.
  MEDIDO (2026-11-30, MC 24.6 Ultimate, Windows, trial): Continue do trial, OK da licença e "Don't warn me again" do
  teclado responderam assim com o terminal por cima; a Select Project chegou em 26 s. Não sumiu em 3 s: foco e o clique
  de verdade (`maos.clicar`), uma vez.
- O que não bate com nada e é MODAL fica guardado em foto (`<dados>/piloto/avisos_novos/`) para o autor ensinar — e
  segue para o agente do piloto, como antes.

⛔ Nada aqui age sozinho fora de uma operação: quem chama é o laço do `abrir`/`fechar` (a regra da família: nada age na
máquina depois que a pilotagem termina).
"""

from __future__ import annotations

import ctypes
import json
import logging
import struct
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import janela as _janela
from ..piloto import maos

log = logging.getLogger("cicloassist.avid.avisos")

EXE = "AvidMediaComposer.exe"
PASTA = Path(__file__).with_name("avisos_do_mc")
#: janelas do MC que NUNCA são aviso: a principal (o título começa assim e ela é grande) e a Select Project
NAO_SAO_AVISO = ("Select Project",)
BARRA_DE_TITULO = 0.12          # a fração de cima que não entra na comparação (o título muda; o conteúdo não)


@dataclass
class Entrada:
    nome: str
    titulo: str
    largura: int
    altura: int
    clique: tuple[float, float] | None        # fração da janela; None = só esperar
    acao: str                                  # o que o clique faz, em palavras (vai ao log e ao relato)
    limite: float = 14.0
    so_quando: str = ""                        # vale só neste contexto ("fechar" …); "" = sempre
    so_titulo: bool = False                    # o título é ÚNICO: reconhece sem comparar a foto
    especial: str = ""                         # resposta que não é um clique ("taxa_do_projeto", "decisao")
    pasta: Path | None = None                  # o catálogo de onde ela veio (o do MC, o do Premiere…)
    _foto: np.ndarray | None = None

    def foto(self) -> np.ndarray | None:
        if self._foto is None:
            f = (self.pasta or PASTA) / f"{self.nome}.npy"
            self._foto = np.load(f) if f.is_file() else None
        return self._foto


def catalogo(pasta: Path | None = None) -> list[Entrada]:
    """As entradas do catálogo em `pasta` (padrão: o do MC). O do Premiere: `nle/premiere/avisos_do_premiere`."""
    pasta = pasta or PASTA
    try:
        dados = json.loads((pasta / "catalogo.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("catálogo de avisos ilegível (%s)", e)
        return []
    return [Entrada(d["nome"], d["titulo"], int(d["largura"]), int(d["altura"]),
                    tuple(d["clique"]) if d.get("clique") else None, d.get("acao", ""),
                    float(d.get("limite", 14.0)), d.get("so_quando", ""), bool(d.get("so_titulo")),
                    d.get("especial", ""), pasta) for d in dados]


# ── a foto de UMA janela, em cinza (PrintWindow) ─────────────────────────────────────────────────────────────────────

def _user32():
    return ctypes.WinDLL("user32", use_last_error=True)


def _gdi32():
    return ctypes.WinDLL("gdi32", use_last_error=True)


def foto_da_janela(hwnd: int) -> np.ndarray | None:
    """A janela inteira em cinza (uint8), mesmo coberta; None se ela não responde (o PrintWindow travaria — piloto)."""
    if sys.platform != "win32":
        return None
    # ⛔⛔ DLLs PRÓPRIAS: declarar `argtypes`/`restype` no `ctypes.windll` compartilhado mudou as funções para o
    #    `piloto/tela.py` também — a foto da tela quebrou com OverflowError no BitBlt (2026-11-30).
    u, g = _user32(), _gdi32()
    u.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                      wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    u.GetWindowDC.restype = wintypes.HDC
    u.GetWindowDC.argtypes = [wintypes.HWND]
    g.CreateCompatibleDC.restype = wintypes.HDC
    g.CreateCompatibleDC.argtypes = [wintypes.HDC]
    u.IsHungAppWindow.argtypes = [wintypes.HWND]
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    g.SelectObject.restype = wintypes.HGDIOBJ
    g.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    g.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_uint]
    g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
                            ctypes.c_void_p, ctypes.c_uint]
    g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    g.DeleteDC.argtypes = [wintypes.HDC]
    u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    r_ = ctypes.c_size_t(0)
    if u.IsHungAppWindow(wintypes.HWND(hwnd)) or not u.SendMessageTimeoutW(hwnd, 0, 0, 0, 0x0002, 2000,
                                                                            ctypes.byref(r_)):
        return None
    r = wintypes.RECT()
    u.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None
    dc_j = u.GetWindowDC(hwnd)
    dc = g.CreateCompatibleDC(dc_j)
    bmp = g.CreateCompatibleBitmap(dc_j, w, h)
    try:
        g.SelectObject(dc, bmp)
        u.PrintWindow(hwnd, dc, 2)                                       # PW_RENDERFULLCONTENT
        cab = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        if not g.GetDIBits(dc, bmp, 0, h, buf, cab, 0):
            return None
    finally:
        g.DeleteObject(bmp)
        g.DeleteDC(dc)
        u.ReleaseDC(hwnd, dc_j)
    bgr = np.frombuffer(buf.raw, np.uint8).reshape(h, w, 4)[:, :, :3].astype(np.float32)
    return (bgr[:, :, 2] * 0.299 + bgr[:, :, 1] * 0.587 + bgr[:, :, 0] * 0.114).astype(np.uint8)


# ── reconhecer ───────────────────────────────────────────────────────────────────────────────────────────────────────

def _no_tamanho(img: np.ndarray, w: int, h: int) -> np.ndarray:
    ys = (np.arange(h) * img.shape[0] / h).astype(int)
    xs = (np.arange(w) * img.shape[1] / w).astype(int)
    return img[ys][:, xs]


def diferenca(img: np.ndarray, ref: np.ndarray) -> float | None:
    """A diferença média (0–255) de `img` contra `ref`, sem a barra de título; None se a forma não é a mesma.

    ⛔ Só escala de MONITOR (0,75–1,34) e a mesma proporção (±3 %): no piloto da família um aviso de 482×113 bateu com um
    de 753×179 a 0,64 e o cão de guarda clicou no vazio por 10 min (2026-10-13)."""
    sx, sy = img.shape[1] / ref.shape[1], img.shape[0] / ref.shape[0]
    if abs(sx - sy) > 0.03 * max(sx, sy) or not 0.75 <= sx <= 1.34:
        return None
    a = _no_tamanho(img, ref.shape[1], ref.shape[0]).astype(np.int16)
    corte = int(ref.shape[0] * BARRA_DE_TITULO)
    return float(np.abs(a[corte:] - ref[corte:].astype(np.int16)).mean())


#: o mínimo de `semelhanca` para um aviso que leva clique (medido abaixo)
TRACO = 0.65


def _media(a: np.ndarray, raio: int) -> np.ndarray:
    """A média de cada ponto com os vizinhos até `raio` (borda repetida)."""
    k, b = 2 * raio + 1, np.pad(a.astype(np.float64), raio, mode="edge")
    for eixo in (0, 1):
        c = np.cumsum(b, axis=eixo)
        c = np.concatenate([np.zeros_like(np.take(c, [0], eixo)), c], eixo)
        n = c.shape[eixo]
        b = (np.take(c, range(k, n), eixo) - np.take(c, range(0, n - k), eixo)) / k
    return b


def semelhanca(img: np.ndarray, ref: np.ndarray) -> float:
    """Correlação (−1 a 1) só do DESENHO (letras, ícones, botões), sem o fundo nem a barra de título.

    ⛔ A diferença média sozinha se engana entre avisos pequenos e escuros: "Effect does not apply" passava por "Leave the
    application?". MEDIDO (2026-12-24, 619 fotos reais, ESTE redimensionamento): o mesmo aviso, 0,80–1,00 (o piso é o
    Leave a 125 %); aquele engano, 0,44; os outros pares, até 0,25. ⚠️ O piloto da família redimensiona melhor e usa 0,85."""
    corte = int(ref.shape[0] * BARRA_DE_TITULO)
    def traco(a: np.ndarray) -> np.ndarray:
        a = a[corte:].astype(np.float64)
        t = _media(np.abs(a - _media(a, 12)), 2)
        return t - t.mean()
    y = traco(ref)
    if float(np.abs(y).max()) < 1e-6:
        return 1.0                                      # a referência não tem desenho: só a média pode dizer
    x = traco(_no_tamanho(img, ref.shape[1], ref.shape[0]))
    norma = float(np.sqrt((x * x).sum() * (y * y).sum()))
    return float((x * y).sum()) / norma if norma > 1e-6 else 0.0


def reconhecer(img: np.ndarray, titulo: str, entradas: list[Entrada], contexto: str = "") -> Entrada | None:
    melhor, nota = None, 1e9
    for e in entradas:
        if e.titulo.strip() != titulo.strip() or (e.so_quando and e.so_quando != contexto):
            continue
        if e.so_titulo:
            return e
        ref = e.foto()
        if ref is None:
            continue
        d = diferenca(img, ref)
        if d is not None and d < e.limite and d < nota:
            # quem só espera ou só avisa (barra, decisão) tem texto que muda e não clica: vale a diferença média
            if e.clique is not None and semelhanca(img, ref) < TRACO:
                continue
            melhor, nota = e, d
    return melhor


# ── responder ────────────────────────────────────────────────────────────────────────────────────────────────────────

def _candidatas() -> list[tuple[int, str, tuple[int, int, int, int]]]:
    """As janelas do MC que podem ser aviso: visíveis, não a principal (grande, título "Avid Media Composer …"), não a
    Select Project, não menu (popup)."""
    out = []
    for h, t, r in _janela.janelas(EXE):
        w, a = r[2] - r[0], r[3] - r[1]
        if w < 100 or a < 60 or t.strip() in NAO_SAO_AVISO or _janela.e_painel(t) or _janela.e_popup(h):
            continue
        if not _janela.aviso(r) and t.strip() != "Avid Media Composer Activation":
            continue                                   # janela grande = de trabalho (a principal, o Composer…)
        out.append((h, t, r))
    return out


def _e_barra(titulo: str, r: tuple[int, int, int, int]) -> bool:
    """A barra de carregar do MC tem o MESMO título do aviso de teclado ("AvidMediaComposer"); a forma separa: barra
    402×125 (3,2:1), aviso 518×190 (2,7:1) — `abrir._forma_de_barra`. ⛔ Com TEXTO ("Reading 'Ciclo Media Settings'",
    MC 21.12, 2026-12-02) ela passa do filtro de foto vazia e era guardada como aviso DESCONHECIDO a cada abertura."""
    return titulo.strip() == "AvidMediaComposer" and (r[2] - r[0]) / max(r[3] - r[1], 1) >= 3.0


_desconhecidas_guardadas: dict[int, Path | None] = {}

#: há quanto tempo o aviso precisa estar na tela sem ser reconhecido para virar "desconhecido". MEDIDO (2026-12-24, MC
#: 24.6): em 2 de 6 aberturas o trial foi fotografado antes de terminar de desenhar; 0,4 s depois era reconhecido.
PERSISTE_S = 1.0
_sem_nome_desde: dict[int, float] = {}


def _persistiu(vistas: set[int]) -> set[int]:
    """Das janelas sem nome NESTA passada, as que já estão assim há `PERSISTE_S`. A que saiu (sumiu ou foi reconhecida)
    recomeça do zero: o Windows reusa o número da janela."""
    agora = time.monotonic()
    for h in [h for h in _sem_nome_desde if h not in vistas]:
        del _sem_nome_desde[h]
    return {h for h in vistas if agora - _sem_nome_desde.setdefault(h, agora) >= PERSISTE_S}


def _guardar_desconhecida(hwnd: int, titulo: str, img: np.ndarray) -> Path | None:
    """O modal que ninguém conhece, em BMP cinza, para o autor ensinar (e o nome no log)."""
    if hwnd in _desconhecidas_guardadas:
        return _desconhecidas_guardadas[hwnd]          # a mesma janela: a foto que já foi guardada
    _desconhecidas_guardadas[hwnd] = None
    try:
        from ..servico import config as _config  # noqa: PLC0415
        pasta = _config.pasta() / "piloto" / "avisos_novos"
        pasta.mkdir(parents=True, exist_ok=True)
        f = pasta / f"{time.strftime('%Y%m%d-%H%M%S')}_{titulo.strip().replace(' ', '_')[:30]}_{img.shape[1]}x{img.shape[0]}"
        np.save(f.with_suffix(".npy"), img)
        h, w = img.shape
        linha = (w + 3) & ~3
        pal = b"".join(struct.pack("<BBBB", i, i, i, 0) for i in range(256))
        corpo = b"".join(img[y].tobytes() + b"\0" * (linha - w) for y in range(h - 1, -1, -1))
        f.with_suffix(".bmp").write_bytes(b"BM" + struct.pack("<IHHI", 54 + 1024 + len(corpo), 0, 0, 54 + 1024)
                                          + struct.pack("<IiiHHIIiiII", 40, w, h, 1, 8, 0, len(corpo), 2835, 2835,
                                                        256, 0) + pal + corpo)
        log.warning("aviso DESCONHECIDO do Media Composer (%r, %dx%d): foto em %s", titulo, w, h, f.with_suffix(".bmp"))
        _desconhecidas_guardadas[hwnd] = f.with_suffix(".bmp")
        return f.with_suffix(".bmp")
    except OSError as e:
        log.warning("não guardei a foto do aviso desconhecido (%s)", e)
        return None


def _sumiu(hwnd: int, prazo: float) -> bool:
    limite = time.monotonic() + prazo
    while time.monotonic() < limite:
        if not _user32().IsWindowVisible(wintypes.HWND(hwnd)):
            return True
        time.sleep(0.1)
    return False


#: os itens da lista "Select ▾" do "Audio Start-Time Options", em ordem (MC 24.6 Windows, 2026-11-30)
ITENS_DA_TAXA = ["Select", "23.98", "24", "25", "29.97 DF", "29.97 NDF", "30 DF", "30 NDF"]


def taxa_da_lista(fps_num: int, fps_den: int, drop: bool = False) -> str:
    """A taxa do projeto como a lista do "Audio Start-Time Options" a escreve; "" se ela não tem (50, 59.94, 60…)."""
    if fps_den == 1001 and fps_num == 24000:
        return "23.98"
    if fps_den == 1001 and fps_num == 30000:
        return "29.97 DF" if drop else "29.97 NDF"
    if fps_den == 1 and fps_num in (24, 25):
        return str(fps_num)
    if fps_den == 1 and fps_num == 30:
        return "30 DF" if drop else "30 NDF"
    return ""


def _responder_start_time(h: int, r: tuple[int, int, int, int], taxa: str, relatar=None) -> bool:
    """"Audio Start-Time Options" (o `LinkFile` de um BWF com start time FICA PENDURADO até a resposta): a TAXA DO
    PROJETO na lista e **OK to All** (regra do autor, banco `protocolos/avb/escrita.md`).

    ⭐ MEDIDO (2026-11-30, MC 24.6 Windows, 382×239): a lista é um botão de menu do Avid — por MENSAGEM não abre, e digitar
    não escolhe. Com FOCO: clique real abre um popup (classe `…QWindowPopup…`) SEM item destacado; a 1ª seta destaca o
    1º item ("Select") — o autor viu —, então o item `i` pede `i + 1` setas e Enter. OK e OK to All ficam cinza até a
    escolha. Sem a taxa do projeto (não lida, ou 50/59.94/60, que a lista não tem): não responde — fica para o editor."""
    if taxa not in ITENS_DA_TAXA[1:]:
        log.warning("Audio Start-Time Options na tela sem a taxa do projeto na lista (%r): fica para o editor", taxa)
        return False
    if relatar:
        relatar("respondendo ao aviso do Media Composer: Audio Start-Time Options", None, f"{taxa} + OK to All")
    w, a = r[2] - r[0], r[3] - r[1]
    if not _janela.focar(h):
        return False
    time.sleep(0.4)
    try:
        maos.clicar(h, r[0] + int(w * 0.218), r[1] + int(a * 0.431))          # abre a lista
        limite = time.monotonic() + 3.0
        while time.monotonic() < limite and not any(_janela.e_popup(x) for x, _t, _r in _janela.janelas(EXE)):
            time.sleep(0.1)
        time.sleep(0.3)
        for _ in range(ITENS_DA_TAXA.index(taxa) + 1):
            maos.tecla(h, 0x28)                                                  # VK_DOWN
            time.sleep(0.15)
        maos.tecla(h, maos.VK_RETURN)
        time.sleep(0.6)
        maos.clicar(h, r[0] + int(w * 0.477), r[1] + int(a * 0.900))          # OK to All
    except maos.ForaDeFoco as e:
        log.info("o Audio Start-Time Options perdeu o foco no meio (%s)", e)
        return False
    return _sumiu(h, 5.0)


def resolver(contexto: str = "", relatar=None, taxa: str = "") -> list[str]:
    """Uma passada: cada aviso CONHECIDO na tela é respondido (por mensagem; se não sumir, foco e clique de verdade).
    Devolve as ações feitas (ex. ["trial: Continue"]). O desconhecido MODAL que persiste (`PERSISTE_S`) é guardado em
    foto e fica na tela."""
    if sys.platform != "win32":
        return []
    entradas = catalogo()
    titulos = {e.titulo.strip() for e in entradas} | set(TITULOS_DE_AVISO)
    feitos: list[str] = []
    sem_nome: dict[int, tuple[str, np.ndarray]] = {}
    for h, t, r in _candidatas():
        if t.strip() not in titulos:
            continue              # painel solto ("Bins.3", "Timeline"…): nem foto — a vigia roda a cada 0,7 s
        img = foto_da_janela(h)
        if img is None or float(img.std()) < 3.0:
            continue          # sem foto, ou ainda SEM DESENHO (toda preta: medido na barra de carregar, 2026-11-30)
        e = reconhecer(img, t, entradas, contexto)
        if e is None:
            if not _e_barra(t, r) and _janela.habilitada(h) and t.strip() in ("Avid Media Composer", "AvidMediaComposer",
                                                       "Avid Media Composer Activation"):
                sem_nome[h] = (t, img)
            continue
        if e.especial == "taxa_do_projeto":
            if _responder_start_time(h, r, taxa, relatar):
                feitos.append(f"{e.nome}: {e.acao} ({taxa})")
            continue
        if e.clique is None:                   # barra de progresso, splash: só esperar
            continue
        x = r[0] + int((r[2] - r[0]) * e.clique[0])
        y = r[1] + int((r[3] - r[1]) * e.clique[1])
        log.info("aviso conhecido %r (%s): %s por mensagem em (%d, %d)", e.nome, t, e.acao, x, y)
        if relatar:
            relatar(f"respondendo ao aviso do Media Composer: {e.nome}", None, e.acao)
        maos.msg_clicar(h, x, y)
        if not _sumiu(h, 3.0):
            log.info("o aviso %r não sumiu pela mensagem: foco e clique", e.nome)
            if _janela.focar(h):
                time.sleep(0.3)
                try:
                    maos.clicar(h, x, y)
                except maos.ForaDeFoco as erro:
                    log.info("o clique de verdade no aviso %r não saiu (%s)", e.nome, erro)
            if not _sumiu(h, 3.0):
                log.warning("o aviso %r continua na tela depois do clique em %s", e.nome, e.acao)
                continue
        feitos.append(f"{e.nome}: {e.acao}")
    for h in _persistiu(set(sem_nome)):
        _guardar_desconhecida(h, *sem_nome[h])
    return feitos


def aprender(hwnd: int, nome: str, clique: tuple[float, float] | None, acao: str, so_quando: str = "",
             limite: float = 14.0) -> Entrada:
    """Põe no catálogo a janela `hwnd` que está na tela AGORA (desenvolvimento: `tools/aprender_aviso_do_mc.py`)."""
    img = foto_da_janela(hwnd)
    if img is None:
        raise RuntimeError("a janela não respondeu à foto")
    buf = ctypes.create_unicode_buffer(256)
    _user32().GetWindowTextW(wintypes.HWND(hwnd), buf, 256)
    PASTA.mkdir(exist_ok=True)
    np.save(PASTA / f"{nome}.npy", img)
    dados = []
    if (PASTA / "catalogo.json").is_file():
        dados = [d for d in json.loads((PASTA / "catalogo.json").read_text(encoding="utf-8")) if d["nome"] != nome]
    d = {"nome": nome, "titulo": buf.value, "largura": img.shape[1], "altura": img.shape[0],
         "clique": list(clique) if clique else None, "acao": acao, "limite": limite, "so_quando": so_quando,
         "aprendido": time.strftime("%Y-%m-%d")}
    dados.append(d)
    (PASTA / "catalogo.json").write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return catalogo()[-1]


# ── a VIGIA durante uma operação longa ───────────────────────────────────────────────────────────────────────────────

#: os títulos que um aviso MODAL do MC usa (o de teclado/barra, os de decisão, o da ativação)
TITULOS_DE_AVISO = ("AvidMediaComposer", "Avid Media Composer", "Avid Media Composer Activation")


def modal_desconhecido(entradas: list[Entrada] | None = None, contexto: str = "") -> tuple[int, str, np.ndarray] | None:
    """(hwnd, título, foto) do aviso MODAL do MC na tela que o catálogo não conhece, ou None. Modal = habilitado, com
    título de aviso, e a principal DESABILITADA (o aviso bloqueia as outras janelas — `socorro._modal`)."""
    if sys.platform != "win32":
        return None
    entradas = entradas if entradas is not None else catalogo()
    principal = _janela.janela_principal(EXE, "Avid Media Composer")
    if principal and _janela.habilitada(principal):
        return None                                     # nada bloqueando: um painel solto, a barra que só anda
    for h, t, _r in _candidatas():
        if t.strip() not in TITULOS_DE_AVISO or not _janela.habilitada(h) or _e_barra(t, _r):
            continue
        img = foto_da_janela(h)
        if img is None or float(img.std()) < 3.0:
            continue
        if reconhecer(img, t, entradas, contexto) is None:
            return h, t, img
    return None


class Vigia:
    """Uma thread que responde aos avisos conhecidos e DIZ o desconhecido, enquanto a operação roda (`vigiando`)."""

    def __init__(self, contexto: str, relatar=None, intervalo: float = 0.7):
        import threading
        self.contexto, self.relatar, self.intervalo = contexto, relatar, intervalo
        self.taxa = ""
        self.feitos: list[str] = []
        self.desconhecido: dict | None = None
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._correr, name=f"vigia-avisos-mc-{contexto}", daemon=True)

    @staticmethod
    def _ler_taxa() -> str:
        """⛔ A taxa do projeto é lida no COMEÇO: com um aviso na tela a API do MC fica muda (banco, matriz F)."""
        try:
            from .mcapi import MediaComposer
            with MediaComposer() as m:
                p = m.projeto()
                f = p.get("fps") or {}
                return taxa_da_lista(int(f.get("num") or 0), int(f.get("den") or 1), bool(p.get("drop_frame")))
        except Exception as e:  # noqa: BLE001 — sem a taxa, o start time fica para o editor
            log.info("vigia: sem a taxa do projeto (%s)", e)
            return ""

    def _correr(self) -> None:
        visto_desde, visto_h = 0.0, 0
        self.taxa = self._ler_taxa()
        while not self._parar.is_set():
            try:
                feitos = resolver(self.contexto, self.relatar, self.taxa)
                self.feitos += feitos
                d = None if feitos else modal_desconhecido(contexto=self.contexto)
                if d is None:
                    visto_desde, visto_h = 0.0, 0
                elif d[0] != visto_h:
                    visto_desde, visto_h = time.monotonic(), d[0]
                elif time.monotonic() - visto_desde >= 2.0 and (self.desconhecido or {}).get("hwnd") != d[0]:
                    foto = _guardar_desconhecida(d[0], d[1], d[2])
                    self.desconhecido = {"hwnd": d[0], "titulo": d[1], "foto": str(foto or ""),
                                         "tamanho": f"{d[2].shape[1]}x{d[2].shape[0]}"}
                    log.warning("operação %r: aviso desconhecido do MC na tela (%s %s)", self.contexto, d[1],
                                self.desconhecido["tamanho"])
                    if self.relatar:
                        self.relatar("o Media Composer está mostrando um aviso que o Ciclo Assist não conhece — "
                                     "responda na tela dele", None, d[1])
                    from ..piloto import leitura as _leitura  # noqa: PLC0415
                    self.desconhecido["frase"] = _leitura.dizer("Media Composer", foto or "", d[1], self.relatar)
            except maos.Parado:
                return
            except Exception as e:  # noqa: BLE001 — a vigia nunca derruba a operação
                log.info("vigia dos avisos: %s", e)
            self._parar.wait(self.intervalo)

    def __enter__(self) -> "Vigia":
        if sys.platform == "win32":
            self._thread.start()
        return self

    def __exit__(self, *_exc) -> bool:
        # ⛔ a regra da família: nada age na máquina depois que a operação termina — a thread para AQUI
        self._parar.set()
        if self._thread.is_alive():
            self._thread.join(5.0)
        return False


def vigiando(contexto: str, relatar=None) -> Vigia:
    """`with avisos.vigiando("importar", relatar) as v:` — durante a operação longa no MC (montar a bin, importar, linkar),
    os avisos conhecidos são respondidos e o desconhecido é dito na hora (`v.desconhecido`), em vez de a API ficar
    calada até um prazo estourar (autor, 2026-11-30)."""
    return Vigia(contexto, relatar)
