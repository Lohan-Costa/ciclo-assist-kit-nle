"""Os AVISOS do Premiere (Windows), vigiados enquanto uma operação longa roda — o molde de `avid/avisos.py`.

⭐ Pedido do autor (2026-11-29, reafirmado em 30/11): *"são várias [janelas] que podem aparecer… inclusive render e poder
acompanhar o andamento"*. As três classes que ele aprovou:
- **andamento** — a janela do render traz o progresso no TÍTULO: `Rendering : 31.16%` (MEDIDO, 27.0.0 Windows, 30/11:
  `#32770` 468×330, "Rendering 8 of 13 video previews", "Rendering frame 1142 of 9819", o tempo estimado e [Cancel]).
  Lido pelo título, sem foto e sem clique, e relatado como fração.
- **decisão** — "Save project — Save changes to '<p>.prproj' before closing?" [Save · Don't Save · Cancel] (`#32770` SEM
  título, 514×298; os filhos são do kit da Adobe, "DroverLord", SEM TEXTO ⇒ reconhecido PELA FOTO): a vigia NUNCA
  escolhe — diz ao editor.
- **só OK** — o aviso informativo com um botão: fecha (por MENSAGEM — medido: o Premiere aceita o clique por mensagem nos
  diálogos dele) e registra.
- Desconhecido e MODAL (a principal desabilitada): a foto vai para `<dados>/piloto/avisos_novos` e o editor é avisado.

O catálogo mora em `avisos_do_premiere/` (o mesmo formato do do MC; `tools/aprender_aviso_do_mc.py --nle premiere`).
⛔ A vigia vive SÓ enquanto a operação roda (a regra da família).
"""

from __future__ import annotations

import ctypes
import logging
import re
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from ... import janela as _janela
from ...avid import avisos as _base
from ...piloto import maos

log = logging.getLogger("cicloassist.nle.premiere.avisos")

EXE = "Adobe Premiere Pro.exe"
PASTA = Path(__file__).with_name("avisos_do_premiere")
#: "Rendering : 31.16%" — o andamento no título (o render; outros diálogos de progresso do Premiere usam o mesmo molde)
ANDAMENTO = re.compile(r"^\s*(?P<o_que>[^:%]+?)\s*:\s*(?P<pct>\d+(?:[.,]\d+)?)\s*%\s*$")


def andamento_do_titulo(titulo: str) -> tuple[str, float] | None:
    """("Rendering", 0.3116) do título `Rendering : 31.16%`, ou None."""
    m = ANDAMENTO.match(titulo or "")
    if not m:
        return None
    return m.group("o_que"), min(1.0, float(m.group("pct").replace(",", ".")) / 100.0)


#: a forma da janela de PROGRESSO do Premiere (título + texto + barra + Cancel): "Open Project" e "Save Project" medidas
#: com 506×191 (27.0.0 Windows, 100 %). Uma janela COM TÍTULO nessa forma é andamento, não aviso (a decisão "salvar ao
#: fechar" vem SEM título).
FORMA_DE_PROGRESSO = (506, 191)


def e_progresso(titulo: str, ret: tuple[int, int, int, int]) -> bool:
    w, a = ret[2] - ret[0], ret[3] - ret[1]
    if not (titulo or "").strip() or a <= 0:
        return False
    p_w, p_a = FORMA_DE_PROGRESSO
    escala = w / p_w
    return 0.75 <= escala <= 1.34 and abs(w / a - p_w / p_a) <= 0.03 * (p_w / p_a)


# ── o MAC (2026-12-10): o Premiere não mostra os diálogos dele à Acessibilidade; o Window Server diz dono, camada e tamanho.
#    Catálogo próprio (`avisos_do_premiere/mac.json`), reconhecido pela GEOMETRIA: sem título, na camada do painel modal
#    (8) e no tamanho medido (±6 %). ⛔ Só a DECISÃO e o DESCONHECIDO: a vigia do Mac não clica em nada — uma confusão de
#    reconhecimento vira, no máximo, uma frase errada, nunca um gesto.

CATALOGO_MAC = PASTA / "mac.json"
#: a camada do painel modal do macOS (`kCGModalPanelWindowLevel`): a dos diálogos do Premiere
CAMADA_MODAL = 8


def _catalogo_mac() -> list[dict]:
    import json
    try:
        return json.loads(CATALOGO_MAC.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("catálogo de avisos do Premiere no Mac ilegível (%s)", e)
        return []


def dialogos_mac() -> list[tuple[int, str, tuple[int, int, int, int]]]:
    """(número da janela, título, retângulo em pontos) dos diálogos MODAIS do Premiere na tela do Mac."""
    from ...piloto import olhos_mac
    out = []
    for w in olhos_mac._todas_cg():
        r = w["ret"]
        larg, alt = r[2] - r[0], r[3] - r[1]
        if (str(w.get("dono") or "").startswith("Adobe Premiere") and w.get("camada") == CAMADA_MODAL
                and (w.get("alfa") or 0) > 0 and 150 <= larg <= 1400 and 80 <= alt <= 900):
            out.append((int(w["hwnd"]), str(w.get("titulo") or ""), r))
    return out


def reconhecer_mac(titulo: str, ret: tuple[int, int, int, int], catalogo: list[dict]) -> dict | None:
    larg, alt = ret[2] - ret[0], ret[3] - ret[1]
    for e in catalogo:
        if (e.get("titulo") or "") != (titulo or ""):
            continue
        if abs(larg - e["largura"]) <= 0.06 * e["largura"] and abs(alt - e["altura"]) <= 0.06 * e["altura"]:
            return e
    return None


def _foto_desconhecida_mac(numero: int, titulo: str) -> str:
    """A foto da janela `numero` (só ela) em `<dados>/piloto/avisos_novos/`, para o autor ensinar."""
    import subprocess
    try:
        from ...servico import config as _config  # noqa: PLC0415
        pasta = _config.pasta() / "piloto" / "avisos_novos"
        pasta.mkdir(parents=True, exist_ok=True)
        f = pasta / f"{time.strftime('%Y%m%d-%H%M%S')}_premiere_{(titulo or 'sem_titulo').replace(' ', '_')[:30]}.png"
        subprocess.run(["screencapture", "-x", "-o", "-l", str(numero), str(f)], timeout=10, check=False)
        return str(f) if f.is_file() else ""
    except Exception:  # noqa: BLE001 — a foto é ajuda, nunca derruba a vigia
        return ""


def _classe(h: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    ctypes.WinDLL("user32").GetClassNameW(wintypes.HWND(h), buf, 128)
    return buf.value


def _principal() -> int:
    return next((h for h, _t, _r in _janela.janelas(EXE) if _classe(h) == "Premiere Pro"), 0)


def _dialogos() -> list[tuple[int, str, tuple[int, int, int, int]]]:
    """Os diálogos do Premiere na tela: `#32770` visíveis, de tamanho de diálogo (o render, o salvar, os avisos)."""
    out = []
    for h, t, r in _janela.janelas(EXE):
        w, a = r[2] - r[0], r[3] - r[1]
        if _classe(h) == "#32770" and 150 <= w <= 1400 and 80 <= a <= 900:
            out.append((h, t, r))
    return out


class Vigia:
    """A thread que olha os diálogos do Premiere durante a operação (`vigiando`)."""

    def __init__(self, contexto: str, relatar=None, intervalo: float = 0.7):
        self.contexto, self.relatar, self.intervalo = contexto, relatar, intervalo
        self.feitos: list[str] = []
        self.decisoes: list[dict] = []
        self.desconhecido: dict | None = None
        self.andamento: tuple[str, float] | None = None
        self._ditos: set[int] = set()
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._correr, name=f"vigia-avisos-premiere-{contexto}", daemon=True)

    def _dizer(self, frase: str, fracao: float | None = None, detalhe: str = "") -> None:
        if self.relatar:
            try:
                self.relatar(frase, fracao, detalhe)
            except Exception:  # noqa: BLE001 — o relato nunca derruba a vigia
                pass

    def passada(self) -> None:
        """Uma volta (também chamada pelos testes)."""
        entradas = _base.catalogo(PASTA)
        principal = _principal()
        bloqueado = bool(principal) and not _janela.habilitada(principal)
        for h, t, r in _dialogos():
            a = andamento_do_titulo(t)
            if a is not None:
                self.andamento = a
                self._dizer(f"o Premiere: {a[0].lower()}", a[1], t)
                continue
            if not _janela.habilitada(h):
                continue
            if e_progresso(t, r) and not any(x.titulo.strip() == t.strip() and x.especial != "andamento" for x in entradas):
                if h not in self._ditos:                       # progresso de molde conhecido, com outro título: só diz
                    self._ditos.add(h)
                    self._dizer(f"o Premiere: {t.lower()}", None, t)
                continue
            img = _base.foto_da_janela(h)
            if img is None or float(img.std()) < 3.0:
                continue
            e = _base.reconhecer(img, t, entradas, self.contexto)
            if e is not None and e.especial == "andamento":     # progresso sem % no título ("Open Project"): só diz
                if h not in self._ditos:
                    self._ditos.add(h)
                    self._dizer(f"o Premiere: {e.acao}", None, t)
                continue
            if e is not None and e.especial == "decisao":
                if h not in self._ditos:
                    self._ditos.add(h)
                    self.decisoes.append({"nome": e.nome, "acao": e.acao})
                    log.info("operação %r: o Premiere pergunta %r — fica para o editor", self.contexto, e.nome)
                    self._dizer(f"o Premiere está perguntando ({e.acao}) — responda na tela dele", None, e.nome)
                continue
            if e is not None and e.clique:
                x = r[0] + int((r[2] - r[0]) * e.clique[0])
                y = r[1] + int((r[3] - r[1]) * e.clique[1])
                log.info("aviso conhecido do Premiere %r: %s por mensagem", e.nome, e.acao)
                maos.msg_clicar(h, x, y)
                if _base._sumiu(h, 3.0):
                    self.feitos.append(f"{e.nome}: {e.acao}")
                    self._dizer(f"respondi ao aviso do Premiere: {e.nome}", None, e.acao)
                continue
            if e is None and bloqueado and h not in self._ditos:
                self._ditos.add(h)
                foto = _base._guardar_desconhecida(h, t or "Premiere", img)
                self.desconhecido = {"hwnd": h, "titulo": t, "foto": str(foto or ""),
                                     "tamanho": f"{img.shape[1]}x{img.shape[0]}"}
                log.warning("operação %r: aviso DESCONHECIDO do Premiere (%r %s)", self.contexto, t,
                            self.desconhecido["tamanho"])
                self._dizer("o Premiere está mostrando um aviso que o Ciclo Assist não conhece — responda na tela dele",
                            None, t)
                from ...piloto import leitura as _leitura
                self.desconhecido["frase"] = _leitura.dizer("Premiere", foto or "", t, self._dizer)

    def passada_mac(self) -> None:
        """Uma volta no Mac: a decisão dita ao editor (sem escolher por ele) e o desconhecido fotografado e dito."""
        cat = _catalogo_mac()
        for n, t, r in dialogos_mac():
            if n in self._ditos:
                continue
            self._ditos.add(n)
            e = reconhecer_mac(t, r, cat)
            if e is not None and e.get("especial") == "andamento":       # "Salvando projeto…": só diz
                self._dizer(f"o Premiere: {e['acao']}", None, e["nome"])
                continue
            if e is not None and e.get("especial") == "decisao":
                self.decisoes.append({"nome": e["nome"], "acao": e["acao"]})
                log.info("operação %r: o Premiere pergunta %r — fica para o editor", self.contexto, e["nome"])
                self._dizer(f"o Premiere está perguntando ({e['acao']}) — responda na tela dele", None, e["nome"])
                continue
            foto = _foto_desconhecida_mac(n, t)
            self.desconhecido = {"hwnd": n, "titulo": t, "foto": foto, "tamanho": f"{r[2] - r[0]}x{r[3] - r[1]}"}
            log.warning("operação %r: aviso DESCONHECIDO do Premiere no Mac (%r %s) — foto em %s", self.contexto, t,
                        self.desconhecido["tamanho"], foto)
            self._dizer("o Premiere está mostrando um aviso que o Ciclo Assist não conhece — responda na tela dele",
                        None, t)

    def _correr(self) -> None:
        while not self._parar.is_set():
            try:
                self.passada_mac() if sys.platform == "darwin" else self.passada()
            except maos.Parado:
                return
            except Exception as e:  # noqa: BLE001 — a vigia nunca derruba a operação
                log.info("vigia do Premiere: %s", e)
            self._parar.wait(self.intervalo)

    def __enter__(self) -> "Vigia":
        if sys.platform in ("win32", "darwin"):
            self._thread.start()
        return self

    def __exit__(self, *_exc) -> bool:
        self._parar.set()                       # ⛔ nada age depois que a operação termina
        if self._thread.is_alive():
            self._thread.join(5.0)
        return False


def vigiando(contexto: str, relatar=None) -> Vigia:
    """`with avisos.vigiando("importar", relatar) as v:` — o andamento dos diálogos de progresso, a decisão dita ao editor,
    o aviso só-OK respondido e o desconhecido dito na hora."""
    return Vigia(contexto, relatar)
