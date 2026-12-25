"""Os avisos que sobem ao ABRIR o Premiere depois de uma queda — saber ANTES e responder com o gesto do autor (Mac).

Banco: `plugins/premiere-cep/avisos-de-abertura.md` (Premiere 2027, macOS 15.6.1, medido 2026-12-13). Autor, 13/12:
*"mais importante que saber lidar com as janelas é saber quando elas sobem"* — e o gesto de cada uma:

- **A faixa vermelha** do Recovery Mode ("Premiere quit unexpectedly while a project was open." · Reopen · ×): o gesto
  é o **×**. ⭐ PREVISTA: com o Premiere fechado, a chave `RecoveryOpenProjectInfos` do plist
  `com.Adobe.Premiere Pro.<NN>.0` cheia = ela sobe (~2 s depois do lançamento). Com o MESMO projeto na linha de
  comando ela não sobe (medido). O × esvazia a lista (esquecer a recuperação); o Reopen nunca — abriria a cópia do
  projeto que caiu, que pode ser OUTRO.
  ⛔ Ela é uma janela de camada **101**, sem título e FORA da acessibilidade: só se vê pelo Window Server, e o × é um
  clique de mouse (o Premiere na frente, conferido pelo `lsappinfo` antes).
- **O diálogo do macOS** ("…foi forçado a encerrar durante a reabertura das janelas" · Não Reabrir · Reabrir): o gesto
  é o **Não Reabrir**. É do AppKit: botão por NOME pela acessibilidade, sem mouse nem foco. Prever: `pendente`.

⛔ Uma tentativa por janela: clique que não pegou não se repete (regra do piloto) — vira frase para o editor.
⛔ Só existe enquanto o `premiere_app.abrir` espera: nada fica vigiando depois (autor, 2026-11-15).
"""

from __future__ import annotations

import json
import plistlib
import re
import subprocess
import sys
import time
from pathlib import Path

#: O botão "não reabrir" do diálogo do AppKit, no idioma do macOS. ✅ o pt-BR medido; os outros, `hipotese`.
NAO_REABRIR = ("Não Reabrir", "Don't Reopen", "No volver a abrir")
#: A faixa medida: 492×49 pontos, camada 101, sem título, centrada embaixo. A folga cobre outro idioma/escala.
CAMADA_DA_FAIXA = 101
LARGURA_DA_FAIXA = (360, 680)
ALTURA_DA_FAIXA = (36, 66)
#: O × fica a 27 pontos da borda direita, no meio da altura (465, 24 numa faixa de 492×49).
X_DO_FECHAR_DA_DIREITA = 27


def _app_de(exe: str) -> Path | None:
    """O `.app` a partir do que o `premiere_app` chama de executável no Mac (o próprio `.app`)."""
    p = Path(exe)
    while p != p.parent:
        if p.suffix == ".app":
            return p
        p = p.parent
    return None


def plist_de(exe: str) -> Path | None:
    """`~/Library/Preferences/com.Adobe.Premiere Pro.<NN>.0.plist` da versão do `.app` (27.0.0 → 27.0). O ano da pasta
    não é a versão: lê-se o `CFBundleShortVersionString`."""
    app = _app_de(exe)
    if not app:
        return None
    try:
        with open(app / "Contents" / "Info.plist", "rb") as f:
            versao = str(plistlib.load(f).get("CFBundleShortVersionString") or "")
    except (OSError, plistlib.InvalidFileException):
        return None
    m = re.match(r"(\d+)", versao)
    return Path.home() / "Library" / "Preferences" / f"com.Adobe.Premiere Pro.{m.group(1)}.0.plist" if m else None


def projetos_a_recuperar(plist: Path | None) -> list[dict]:
    """A lista que o Premiere deixou ao morrer com projeto aberto: [{mProjectPath, mProjectRecoveryPath, …}]. Vazia =
    fechou direito (ou nunca abriu projeto). Lida só com o Premiere FECHADO (aberto, ela lista o projeto atual)."""
    if not plist:
        return []
    try:
        with open(plist, "rb") as f:
            bruto = plistlib.load(f).get("RecoveryOpenProjectInfos") or ""
        lista = json.loads(bruto) if isinstance(bruto, str) and bruto.strip() else []
    except (OSError, ValueError, plistlib.InvalidFileException):
        return []
    return [x for x in lista if isinstance(x, dict)] if isinstance(lista, list) else []


def e_a_faixa(j: dict, pid: int) -> bool:
    """A faixa vermelha, pelo que o Window Server diz da janela (sem foto): do Premiere, camada 101, sem título, do
    tamanho medido."""
    esq, topo, dir_, base = j["ret"]
    return (j["pid"] == pid and j["camada"] == CAMADA_DA_FAIXA and not j.get("titulo")
            and LARGURA_DA_FAIXA[0] <= dir_ - esq <= LARGURA_DA_FAIXA[1]
            and ALTURA_DA_FAIXA[0] <= base - topo <= ALTURA_DA_FAIXA[1])


def ponto_do_fechar(ret: tuple[int, int, int, int]) -> tuple[float, float]:
    esq, topo, dir_, base = ret
    return dir_ - X_DO_FECHAR_DA_DIREITA, topo + (base - topo) / 2


def _osa(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10,
                          stdin=subprocess.DEVNULL)


def _processo(pid: int) -> str:
    return f'tell application "System Events" to tell (first process whose unix id is {pid})'


class Vigia:
    """Responde os avisos de abertura enquanto o `abrir` espera. `passo(pid)` a cada volta da espera; `feitos` diz o
    que aconteceu (para o resultado e para o editor)."""

    def __init__(self, relatar=None, esperada: bool = False):
        self.relatar = relatar
        self.esperada = esperada
        self.feitos: list[str] = []
        self._tentou_faixa = False
        self._tentou_dialogo = False

    def _contar(self, frase: str) -> None:
        self.feitos.append(frase)
        if self.relatar:
            self.relatar("abrindo o Premiere", None, frase)

    def passo(self, pid: int | None) -> None:
        if not pid or sys.platform != "darwin":
            return
        try:
            self._dialogo(pid)
            self._faixa(pid)
        except Exception as e:  # noqa: BLE001  — o aviso não pode derrubar o abrir; vira frase
            self._contar(f"não consegui responder um aviso do Premiere ({type(e).__name__}: {e})")
            self._tentou_faixa = self._tentou_dialogo = True

    # ── o diálogo do AppKit: pelo nome do botão ──────────────────────────────────────────────────────────────────
    def _dialogo(self, pid: int) -> None:
        if self._tentou_dialogo:
            return
        r = _osa(f"{_processo(pid)} to get name of every button of every window")
        nomes = set(re.split(r",\s*", r.stdout.strip())) if r.returncode == 0 else set()
        botao = next((b for b in NAO_REABRIR if b in nomes), None)
        if not botao:
            return
        self._tentou_dialogo = True
        for i in range(1, 4):
            c = _osa(f'{_processo(pid)} to click button "{botao}" of window {i}')
            if c.returncode == 0:
                self._contar(f'o macOS perguntou se reabria as janelas do Premiere (ele caiu da última vez): "{botao}"')
                return
        self._contar(f'o macOS perguntou se reabria as janelas do Premiere e o "{botao}" não pegou — responda na tela')

    # ── a faixa vermelha: o × com o mouse ────────────────────────────────────────────────────────────────────────
    def _faixa(self, pid: int) -> None:
        if self._tentou_faixa:
            return
        from .piloto import olhos_mac as O  # noqa: PLC0415
        faixa = next((j for j in O._todas_cg() if e_a_faixa(j, pid)), None)
        if not faixa:
            return
        self._tentou_faixa = True
        _osa(f"{_processo(pid)} to set frontmost to true")
        time.sleep(1.0)
        if O._pid_da_frente() != pid:
            self._contar("o Premiere avisou que caiu com um projeto aberto (faixa vermelha); não consegui trazê-lo à "
                         "frente para fechar o aviso — feche no ×")
            return
        from .piloto import maos_mac as M  # noqa: PLC0415
        M.soltar_freio()
        try:
            M.clicar(*ponto_do_fechar(faixa["ret"]))
        except M.Parado:
            self._contar("o Premiere avisou que caiu com um projeto aberto; o editor mexeu no mouse e eu parei — "
                         "feche o aviso no ×")
            return
        time.sleep(1.5)
        if any(e_a_faixa(j, pid) for j in O._todas_cg()):
            self._contar("o Premiere avisou que caiu com um projeto aberto; o × não fechou o aviso — feche na tela")
        else:
            self._contar("o Premiere avisou que caiu com um projeto aberto da última vez: fechei o aviso (×), sem "
                         "reabrir a cópia de recuperação")
