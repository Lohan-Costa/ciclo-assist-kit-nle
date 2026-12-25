"""Abrir e fechar o Premiere Pro, e um projeto nele — o Premiere como um dos programas do fluxo.

⭐⭐ Pedido do autor (2026-11-01): *"mapear logo os comandos básicos de abrir e fechar os
programas … assim já ganhamos a liberdade de conversar cross NLE"*. O mapa dos três programas
mora em `cicloassist/mcp/ferramentas/programas.py`; aqui, o do Premiere.

Tudo conhecimento do banco (`plugins/premiere-cep/api-extendscript.md`,
`painel-servido-e-identidade.md`, matriz de plataforma §G2):

- ⭐ Abrir com o `.prproj` na LINHA DE COMANDO abre o projeto direto; sem argumento, a tela
  inicial — e a PONTE invisível sobe nas duas (7–9 s no 26.5.2).
- ⭐ Criar é `app.newProject(caminho)` pela ponte, sem diálogo; abrir outro com o Premiere de
  pé é `app.openDocument(caminho, true, true, true)` (sem diálogo de conversão nem de mídia).
- ⛔⛔ **`app.quit()` pela ponte já NÃO fechou o Premiere** (23.2, 2026-10-10) e derrubou a
  ponte junto. ⇒ salva ANTES (chamada separada), pede a saída, e confere o PROCESSO. Se ele
  ficar, `WM_CLOSE` na janela principal (2–3 s na tela inicial do 26.5.2) e, por último,
  encerrar à força — SÓ com o projeto já salvo.
- ⚠️ O caminho vai ao ExtendScript com a barra invertida no Windows (matriz §G2).
- ⛔ Sem a ponte instalada (⚙ › Integrações, ou `tools/integracoes.py --fazer`) o Premiere abre e nada responde: a frase
  diz o gesto.
"""

from __future__ import annotations

import glob
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import premiere_avisos as _avisos
from .nle.premiere import ponte as _ponte

#: Do lançamento à ponte responder. MEDIDO: 7–9 s no 26.5.2 com a ponte do laboratório; numa
#: máquina ocupada, ou com um projeto pesado na linha de comando, passa de um minuto.
PRAZO_DE_ABRIR_S = 240.0
#: Do `app.quit()` ao processo sumir, antes de tentar o `WM_CLOSE`.
PRAZO_DE_SAIR_S = 45.0
#: Depois do `WM_CLOSE`, antes de encerrar à força.
PRAZO_DO_WM_CLOSE_S = 20.0

EXE_WINDOWS = "Adobe Premiere Pro.exe"


class PremiereNaoAbre(RuntimeError):
    """Não deu para abrir, fechar ou falar com o Premiere — a frase diz o gesto."""


def instalados() -> dict[int, str]:
    """Os Premiere instalados, por ANO da pasta (2023, 2026…) → o executável.

    ⛔ Sem a versão BETA (autor, 2026-11-01: "a versão mais atual, excluindo versões beta"): a pasta
    `Adobe Premiere Pro (Beta)` também casa com o padrão, e um projeto aberto nela é convertido para
    um formato que a versão de produção não abre de volta.
    ⚠️ O ano da pasta não é a versão do programa (2023 = 23.x)."""
    if sys.platform == "darwin":
        achados = glob.glob("/Applications/Adobe Premiere Pro */Adobe Premiere Pro *.app")
    else:
        base = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        achados = glob.glob(os.path.join(base, "Adobe", "Adobe Premiere Pro *", EXE_WINDOWS))
    por_ano: dict[int, str] = {}
    for c in achados:
        if "beta" in c.lower():
            continue
        m = re.search(r"Premiere Pro (\d{4})", c)
        if m:
            por_ano[int(m.group(1))] = c
    return por_ano


def beta() -> str:
    """O Premiere BETA instalado (`Adobe Premiere Pro (Beta)`), ou "".

    ⭐ Autor, 2026-11-06: *"pode ajustar o produto para que ele abra o premiere beta"* — só quando
    PEDIDO (`versao="beta"`); sem pedido continua o mais novo de produção (a conversão de
    projeto de `instalados()` continua valendo)."""
    if sys.platform == "darwin":
        achados = glob.glob("/Applications/Adobe Premiere Pro*/Adobe Premiere Pro*.app")
    else:
        base = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        achados = glob.glob(os.path.join(base, "Adobe", "Adobe Premiere Pro*", EXE_WINDOWS))
    return next((c for c in sorted(achados) if "beta" in c.lower()), "")


def e_beta(versao: str | int = "") -> bool:
    return "beta" in str(versao or "").lower()


def executavel(versao: str | int = "") -> str:
    """O Premiere pedido (`versao` = o ano, ex. 2026, ou "beta") ou, sem pedido, o MAIS NOVO de
    produção. "" = não há."""
    if e_beta(versao):
        return beta()
    por_ano = instalados()
    if not por_ano:
        return ""
    if str(versao or "").strip():
        m = re.search(r"\d{4}", str(versao))
        return por_ano.get(int(m.group(0)), "") if m else ""
    return por_ano[max(por_ano)]


def processo_vivo() -> bool:
    """O processo PRINCIPAL do Premiere existe? ⚠️ macOS: o `pgrep` ancorado no executável (o
    `AdobeIPCBroker` e o `crashpad_handler` levam o caminho e ficam vivos — banco)."""
    try:
        if sys.platform == "win32":
            p = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE_WINDOWS}", "/NH"],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL,
                               timeout=10, creationflags=0x08000000)
            return EXE_WINDOWS.lower() in (p.stdout or "").lower()
        p = subprocess.run(["pgrep", "-f", _PROCESSO_MAC], capture_output=True, stdin=subprocess.DEVNULL, timeout=10)
        return p.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


_PROCESSO_MAC = (r"^/Applications/Adobe Premiere Pro [^/]+/Adobe Premiere Pro [^/]+\.app/Contents/MacOS/"
                 r"Adobe Premiere Pro [^/ ]+( |$)")


def pid_mac() -> int | None:
    """O pid do processo PRINCIPAL do Premiere no Mac (o mesmo `pgrep` ancorado de `processo_vivo`)."""
    try:
        p = subprocess.run(["pgrep", "-f", _PROCESSO_MAC], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    num = (p.stdout or "").split()
    return int(num[0]) if num and num[0].isdigit() else None


def _para_o_extendscript(caminho: str) -> str:
    return os.path.normpath(caminho) if sys.platform == "win32" else caminho


def _lancar(exe: str, projeto: str = "") -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-a", exe] + ([projeto] if projeto else []),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP: o Premiere não morre com o serviço.
    subprocess.Popen([exe] + ([projeto] if projeto else []), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x00000008 | 0x00000200, close_fds=True)


def _esperar(condicao, prazo: float, relatar, etapa: str, comeco: float) -> bool:
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return True
        if relatar:
            relatar(etapa, None, f"{int(time.monotonic() - comeco)} s")
        time.sleep(1.0)
    return condicao()


def _esquecer_o_projeto() -> None:
    try:
        from .nle import premiere as _premiere  # noqa: PLC0415
        _premiere.esquecer()
    except Exception:  # noqa: BLE001  — cache de leitura; não pode derrubar o abrir/fechar
        pass


def abrir(projeto: str, relatar=None, prazo: float = PRAZO_DE_ABRIR_S, versao: str = "") -> dict[str, Any]:
    """Abre o Premiere (se fechado) e o `.prproj` `projeto`, CRIANDO-o se não existir.

    Devolve `ja_estava`, `segundos`, `como` (ja_aberto · aberto · criado) e o `caminho`."""
    caminho = _para_o_extendscript(str(Path(projeto).expanduser()))
    comeco = time.monotonic()
    ja_estava = processo_vivo()
    pronta = _ponte.painel_vivo
    vigia = None
    if not ja_estava:
        exe = executavel(versao)
        if not exe:
            anos = ", ".join(str(a) for a in sorted(instalados())) or "nenhum"
            raise PremiereNaoAbre(f"não achei o Premiere Pro {versao or ''} nesta máquina (instalados: {anos})".replace("  ", " "))
        # ⭐⭐ Os avisos de abertura depois de uma queda (Mac; `premiere_avisos`, autor 2026-12-13): a faixa do
        #   Recovery Mode é PREVISTA pela lista que o Premiere deixou; os dois se respondem com o gesto do autor.
        if sys.platform == "darwin":
            a_recuperar = _avisos.projetos_a_recuperar(_avisos.plist_de(exe))
            vigia = _avisos.Vigia(relatar, esperada=bool(a_recuperar))
            if a_recuperar and relatar:
                relatar("abrindo o Premiere", None, "da última vez ele caiu com um projeto aberto: vai avisar")
        # ⭐ Projeto que EXISTE vai na linha de comando; o novo nasce pela ponte.
        _lancar(exe, caminho if os.path.exists(caminho) else "")
        # ⛔ a ponte NOVA, e passada a espera de um long-poll da ponte de um Premiere que
        #   acabou de fechar (`ponte.bateu_desde`)
        lancado = time.monotonic()

        def pronta() -> bool:
            if vigia:
                vigia.passo(pid_mac())
            return (_ponte.bateu_desde(lancado)
                    and time.monotonic() > lancado + _ponte.ESPERA_DO_PAINEL_S + 1)
    if not _esperar(pronta, prazo, relatar, "abrindo o Premiere", comeco):
        raise PremiereNaoAbre(
            "o Premiere não ligou com o Ciclo Assist em "
            f"{int(prazo)} s. Se ele abriu, a ponte pode não estar instalada "
            "(⚙ Configurações › Integrações, e reabrir o Premiere) — ou há um diálogo na tela dele.")
    if relatar:
        relatar("abrindo o projeto no Premiere", None, Path(caminho).name)
    try:
        r = _ponte.chamar("cicloAbrirProjeto", caminho, prazo=180.0)
    except (_ponte.PremiereIndisponivel, _ponte.ExtendScriptFalhou) as e:
        raise PremiereNaoAbre(str(e)) from e
    _esquecer_o_projeto()
    if vigia:
        vigia.passo(pid_mac())          # o aviso que subiu junto com o projeto
    if r.get("ok") is False:
        raise PremiereNaoAbre(f"o Premiere não {'criou' if r.get('como') == 'criado' else 'abriu'} "
                              f"o projeto {caminho}")
    return {"ja_estava": ja_estava, "segundos": round(time.monotonic() - comeco, 1),
            "como": r.get("como") or "", "caminho": r.get("caminho") or caminho,
            "avisos": vigia.feitos if vigia else []}


def _janela_principal() -> int:
    if sys.platform != "win32":
        return 0
    from . import janela as _janela  # noqa: PLC0415
    return _janela.janela_principal(EXE_WINDOWS) or 0


def _wm_close(hwnd: int) -> None:
    import ctypes  # noqa: PLC0415
    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE


def relatorios_de_queda() -> list[int]:
    """Os PIDs do relatório de erro da Adobe PRESO a um Premiere que caiu (Mac: `AdobeCrashReport -p <pid do Premiere>`).

    ⛔⛔ MEDIDO (2026-12-10, Premiere 26.0.2 Mac): o Premiere caiu ao sair e o relatório ficou preso a ele — o processo
    ficou em `UE` (saindo, em espera que não se interrompe), a janela "Salvar projeto" ficou na tela SEM responder a
    clique nem a tecla, e nem o SIGKILL o derrubou. Encerrar o relatório (= "Não enviar") soltou o Premiere em 1 s."""
    if sys.platform == "win32":
        return []
    try:
        saida = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for linha in saida.splitlines():
        pid, _, cmd = linha.strip().partition(" ")
        if pid.isdigit() and "AdobeCrashReport" in cmd and " -p " in cmd and "Premiere" in cmd:
            out.append(int(pid))
    return out


def _encerrar_a_forca() -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/IM", EXE_WINDOWS, "/F"], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=30, creationflags=0x08000000)
    else:
        subprocess.run(["pkill", "-f", "/Contents/MacOS/Adobe Premiere Pro"], capture_output=True, timeout=30)


def fechar(relatar=None) -> dict[str, Any]:
    """Salva TODOS os projetos abertos e fecha o Premiere. Devolve `como` saiu: quit · wm_close · forcado.

    ⛔ Só encerra À FORÇA com TODOS os projetos salvos (ou nenhum aberto): o que o editor não salvou não se perde por um
    gesto nosso. ⛔⛔ (2026-12-10, Mac, 7 projetos abertos) antes só o da FRENTE era salvo e contava como "seguro": o
    Premiere parou no "Salvar projeto" de outro, modificado, e o encerramento à força foi tentado — não pegou só porque o
    SIGTERM não derruba o Premiere com o diálogo aberto. Agora a vigia fica de pé na espera: se o Premiere PERGUNTA, o
    fechar para e diz o quê (a resposta é do editor).
    """
    if not processo_vivo():
        return {"ja_estava_fechado": True, "segundos": 0.0, "caminho": "", "salvo": False, "como": ""}
    comeco = time.monotonic()
    salvo, caminho, sem_ponte, nao_salvos, garantido = False, "", False, [], True
    try:
        r = _ponte.chamar("cicloSalvarTodos", prazo=180.0) or {}
        projetos = list(r.get("projetos") or [])
        salvo = bool(r.get("todos"))
        caminho = next((str(x.get("caminho") or "") for x in projetos if x.get("salvo")), "")
        nao_salvos = [os.path.basename(str(x.get("caminho") or "")) or "(projeto sem nome)" for x in projetos
                      if not x.get("salvo")]
    except _ponte.PremiereIndisponivel:
        sem_ponte = True
    except _ponte.ExtendScriptFalhou as e:
        if "cicloSalvarTodos" not in str(e) and "not a function" not in str(e).lower():
            raise PremiereNaoAbre(f"não consegui salvar os projetos antes de fechar ({e}); "
                                  "não fechei o Premiere") from e
        # a ponte de ANTES (o Premiere aberto antes desta versão): salva o da frente, mas não responde pelos outros
        garantido = False
        try:
            r = _ponte.chamar("cicloSalvar", prazo=120.0) or {}
            salvo, caminho = bool(r.get("salvo")), str(r.get("caminho") or "")
        except _ponte.ExtendScriptFalhou as e2:
            raise PremiereNaoAbre(f"não consegui salvar o projeto antes de fechar ({e2}); "
                                  "não fechei o Premiere") from e2
    seguro = garantido and not sem_ponte and (salvo or not caminho) and not nao_salvos
    como = "quit"
    from .nle.premiere import avisos as _avisos
    with _avisos.vigiando("fechar") as vigia:
        if not sem_ponte:
            try:
                _ponte.chamar("cicloSair", prazo=5.0)
            except (_ponte.PremiereIndisponivel, _ponte.ExtendScriptFalhou):
                pass        # ⚠️ a ponte morre com o Premiere: não ter resposta é o esperado
        _esperar(lambda: not processo_vivo() or bool(vigia.decisoes), 0 if sem_ponte else PRAZO_DE_SAIR_S,
                 relatar, "fechando o Premiere", comeco)
        saiu = not processo_vivo()
        if not saiu and not vigia.decisoes:
            hwnd = _janela_principal()
            if hwnd:
                como = "wm_close"
                _wm_close(hwnd)
                _esperar(lambda: not processo_vivo() or bool(vigia.decisoes), PRAZO_DO_WM_CLOSE_S, relatar,
                         "fechando o Premiere", comeco)
                saiu = not processo_vivo()
        if not saiu and relatorios_de_queda():
            # o Premiere CAIU ao sair e o relatório da Adobe o segura: a janela que ficou na tela não responde mais
            if not seguro:
                raise PremiereNaoAbre(
                    "o Premiere caiu ao sair e o relatório de erro da Adobe o está segurando (a janela que ficou na "
                    "tela não responde mais); nem todos os projetos foram confirmados salvos, então não encerrei nada"
                    + (f" (não salvos: {', '.join(nao_salvos)})" if nao_salvos else "")
                    + ". Feche o relatório (\"Não enviar\") e ele termina de sair.")
            como = "relatorio_de_queda"
            for pid in relatorios_de_queda():
                subprocess.run(["kill", str(pid)], capture_output=True, timeout=10)
            saiu = _esperar(lambda: not processo_vivo(), 15.0, relatar, "fechando o Premiere", comeco)
            if not saiu:
                raise PremiereNaoAbre("o Premiere caiu ao sair e não terminou de sair nem com o relatório de erro fechado")
        if not saiu and vigia.decisoes:
            raise PremiereNaoAbre(
                f"o Premiere está perguntando ({vigia.decisoes[0]['acao']}) — a resposta é do editor, na tela dele; "
                "não fechei à força" + (f" (não salvos: {', '.join(nao_salvos)})" if nao_salvos else ""))
        if not saiu and vigia.desconhecido:
            # ⛔⛔ (2026-12-10, medido) uma janela que a vigia não conhece ESTAVA na tela (o "Salvar projeto" de UM
            #    projeto, de outro tamanho): o encerramento à força derrubou o Premiere com ela aberta. Janela modal na
            #    tela = nunca à força.
            raise PremiereNaoAbre(
                "o Premiere está mostrando uma janela que o Ciclo Assist não conhece (foto em "
                f"{vigia.desconhecido.get('foto') or 'avisos_novos'}) — responda na tela dele; não fechei à força")
        if not saiu:
            if not seguro:
                raise PremiereNaoAbre(
                    "o Premiere não fechou e eu não consegui confirmar que TODOS os projetos abertos estão salvos — "
                    "não encerrei à força. Pode haver um diálogo na tela dele."
                    + (f" Não salvos: {', '.join(nao_salvos)}." if nao_salvos else ""))
            como = "forcado"
            _encerrar_a_forca()
            saiu = _esperar(lambda: not processo_vivo(), 15.0, relatar, "fechando o Premiere", comeco)
            if not saiu:
                raise PremiereNaoAbre("o Premiere não fechou nem à força")
    _esquecer_o_projeto()
    return {"ja_estava_fechado": False, "segundos": round(time.monotonic() - comeco, 1),
            "caminho": caminho, "salvo": salvo, "como": como}
