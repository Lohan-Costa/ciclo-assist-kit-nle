"""O PREMIERE INVISÍVEL do `importSequences`: a porcentagem real da espera e o processo que sobra.

MEDIDO com o REA (2026-11-29, 23.6.0 Mac arm64; banco `plugins/premiere-cep/api-extendscript.md` §PProHeadless): o
`importSequences` não tem progresso interno nenhum — a thread principal do Premiere espera o Dynamic Link, e quem
trabalha é um `PProHeadless` aberto NA HORA por cada chamada. Ele (1) carrega os plugins (~5,6 s) e (2) abre, um a um, os
arquivos de mídia do `.prproj` importado (`BE::Media::CheckMediaInfo`, ~0,25 s cada, em ritmo constante), e termina junto
com o retorno. Daí a fração de fora, sem injetar nada: os caminhos do `.prproj` que o processo novo já abriu (`lsof`).

⚠️ Ele NÃO fecha depois (14 vivos numa sessão do Premiere, 16–550 MB). O autor decidiu (2026-11-29) fechar o da NOSSA
chamada — e foi MEDIDO que isso piora: o Dynamic Link abre OUTRO na hora (98 % de CPU por ~12 s, 540 MB) e ele RELÊ o
projeto importado (as mídias da C07 abertas de novo). Por isso `fechar_no_fim` nasce False; `fechar` fica para quando
houver um jeito educado (fechar a sessão do Dynamic Link) — e se os órfãos saem com o Premiere ainda é `pendente`.

Windows: `pendente` (sem `lsof`; os handles do processo) — o vigia não relata fração e não fecha nada lá.
"""

from __future__ import annotations

import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
import unicodedata
from typing import Callable

from ...descompactar import GrandeDemais, gunzip

log = logging.getLogger(__name__)

#: o executável do servidor de Dynamic Link do Premiere (todas as versões: `…/Contents/PProHeadless.app/…`)
PADRAO = "PProHeadless.app/Contents/MacOS/PProHeadless$"
#: de quanto em quanto o vigia olha (cada `lsof -p` custa ~50 ms, medido)
PASSO_S = 0.3
#: SIGTERM, e quanto esperar antes do SIGKILL
ESPERA_DO_FIM_S = 3.0

SUPORTADO = sys.platform == "darwin"

_CAMINHO = re.compile(r"<ActualMediaFilePath>([^<]*)</ActualMediaFilePath>")


def _norm(caminho: str) -> str:
    return unicodedata.normalize("NFC", caminho).casefold()


def midias_do_prproj(prproj: str) -> set[str]:
    """Os `ActualMediaFilePath` do `.prproj` (gzip ou XML puro), normalizados — o 100 % da fração."""
    try:
        with open(prproj, "rb") as f:
            cru = f.read()
        texto = (gunzip(cru) if cru[:2] == b"\x1f\x8b" else cru).decode("utf-8", "replace")
    except (OSError, EOFError, GrandeDemais):
        return set()
    return {_norm(c.replace("&amp;", "&")) for c in _CAMINHO.findall(texto) if c.strip()}


def pids() -> set[int]:
    if not SUPORTADO:
        return set()
    try:
        r = subprocess.run(["pgrep", "-f", PADRAO], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {int(x) for x in r.stdout.split() if x.isdigit()}


def abertos(pid: int) -> set[str] | None:
    """Os arquivos que o processo `pid` tem abertos, normalizados (None = o processo não existe mais)."""
    try:
        r = subprocess.run(["lsof", "-Fn", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    linhas = [ln[1:] for ln in r.stdout.splitlines() if ln.startswith("n/")]
    if r.returncode and not linhas:
        return None
    return {_norm(x) for x in linhas}


def _vivo(pid: int) -> bool:
    # ⛔ `os.kill(pid, 0)` MATA no Windows (matriz); aqui só se chega no Mac
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def fechar(pid: int) -> bool:
    """SIGTERM no `PProHeadless` `pid`; SIGKILL se não sair em `ESPERA_DO_FIM_S`. True = não existe mais."""
    if not SUPORTADO:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except OSError as e:
        log.warning("não consegui fechar o Premiere invisível %s: %s", pid, e)
        return False
    fim = time.monotonic() + ESPERA_DO_FIM_S
    while time.monotonic() < fim:
        if not _vivo(pid):
            return True
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return True
    time.sleep(0.2)
    return not _vivo(pid)


class Vigia:
    """Enquanto o bloco roda (o `cicloImportarSequencias`), acha o `PProHeadless` NOVO e relata
    `relatar(fase, feito, de)`: fase `abrindo` (o processo ainda não abriu mídia: sem fração) ou `conferindo`
    (feito de `de` mídias do `.prproj`). Ao sair, fecha o processo novo só se `fechar_no_fim` (desligado: ver o topo).

    `relatar` roda na thread do vigia; erros nele são engolidos (a barra é cortesia: nunca derruba a importação)."""

    def __init__(self, prproj: str, relatar: Callable[[str, int | None, int | None], None] | None = None,
                 fechar_no_fim: bool = False) -> None:
        self.esperados = midias_do_prproj(prproj)
        self.relatar = relatar
        self.fechar_no_fim = fechar_no_fim
        self.pid: int | None = None
        self.vistos: set[str] = set()
        self.relato: dict = {"suportado": SUPORTADO, "midias": len(self.esperados)}
        self._antes: set[int] = set()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._t0 = 0.0

    def __enter__(self) -> "Vigia":
        if not SUPORTADO:
            return self
        self._antes = pids()
        self._t0 = time.monotonic()
        self._thread = threading.Thread(target=self._vigiar, name="vigia-pproheadless", daemon=True)
        self._thread.start()
        return self

    def _dizer(self, fase: str, feito: int | None, de: int | None) -> None:
        if self.relatar:
            try:
                self.relatar(fase, feito, de)
            except Exception:  # noqa: BLE001 — cortesia
                log.debug("relatar do vigia falhou", exc_info=True)

    def _vigiar(self) -> None:
        de = len(self.esperados) or None
        self._dizer("abrindo", None, None)
        while not self._parar.is_set():
            if self.pid is None:
                novos = pids() - self._antes
                if novos:
                    self.pid = min(novos)
                    self.relato["pid"] = self.pid
                    self.relato["achado_em_s"] = round(time.monotonic() - self._t0, 2)
            if self.pid is not None:
                ab = abertos(self.pid)
                if ab is None:
                    break
                antes = len(self.vistos)
                self.vistos |= ab & self.esperados
                if self.vistos and "primeira_midia_s" not in self.relato:
                    self.relato["primeira_midia_s"] = round(time.monotonic() - self._t0, 2)
                if len(self.vistos) != antes:
                    self._dizer("conferindo", len(self.vistos), de)
            self._parar.wait(PASSO_S)

    def __exit__(self, *exc) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(5)
        self.relato["conferidas"] = len(self.vistos)
        self.relato["segundos"] = round(time.monotonic() - self._t0, 2) if self._t0 else None
        # ⛔ só com a chamada de VOLTA e sem erro: num prazo estourado o Premiere ainda pode estar esperando por ele
        if self.fechar_no_fim and self.pid is not None and exc[0] is None:
            self.relato["fechado"] = fechar(self.pid)
            log.info("Premiere invisível %s fechado: %s", self.pid, self.relato["fechado"])
