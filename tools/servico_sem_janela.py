"""O Ciclo Assist SEM JANELA, para um cliente MCP de fora (o app do Claude) — pedido do autor para a aula de 2026-11-20.

    .venv-win\\Scripts\\python tools\\servico_sem_janela.py iniciar   # sobe o serviço (7824) e o Sincronizar (7817)
    .venv-win\\Scripts\\python tools\\servico_sem_janela.py estado
    .venv-win\\Scripts\\python tools\\servico_sem_janela.py parar

A janela do app não abre: quem conversa é o app do Claude, pela ponte `tools/ponte_mcp_stdio.py`, que lê o endereço
do MCP em `<dados>/mcp_externo.json` (arquivo do usuário). O segredo do endereço é sorteado AQUI a cada `iniciar` e
entra no serviço por `CICLOASSIST_SEGREDO_MCP` (`servico/http.py`).

- ⛔ Com o app do Ciclo Assist aberto as portas estão ocupadas: recusa e diz por quê (dois serviços na 7824 é o defeito
  medido em 2026-09-12 — o velho responde tudo, calado).
- ⛔ Os processos sobem sem console (CREATE_NO_WINDOW) e com o log num arquivo: nada aparece na tela.
- ⭐ Sobe só o que FALTA (2026-12-24): a janela que abre por cima troca só o serviço e usa os outros dois; ao fechar, eles
  ficam, e recusar por isso deixava o MCP fora do ar para sempre. O motor que já atende só é adotado se PROVAR ser o
  Ciclo Assist (o desafio do `/health` com o plugin-token). O serviço na 7824 continua sendo recusa.
- ⛔ `parar` olha o COMANDO de cada processo antes de matar: o que não se reconhece fica (o PID é reciclado, a porta pode
  ser de outro programa).
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from cicloassist.servico import config, nucleo  # noqa: E402

PORTA_SERVICO = 7824
PORTA_SINCRONIZAR = 7817
PORTA_CONFORMAR = 7823
SEM_CONSOLE = 0x0800_0000 if os.name == "nt" else 0


#: o que o comando de cada um tem de ter (com `/`), para `parar` saber que é nosso
ASSINATURAS = {
    "servico": "-m cicloassist.servico",
    "sincronizar": "modulos/sincronizar/servidor/servidor.py",
    "conformar": "media-composer/servico/main.py",
}


def _python(raiz: Path) -> Path:
    return raiz / (".venv-win/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def arquivo() -> Path:
    return config.pasta() / "mcp_externo.json"


def _atende(porta: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=0.5):
            return True
    except OSError:
        return False


def _vivo(pid: int) -> bool:
    if os.name == "nt":
        saida = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in saida
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _powershell(comando: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", comando], capture_output=True,
                          text=True, creationflags=SEM_CONSOLE).stdout or ""


def _comando(pid: int) -> str:
    """A linha de comando do processo, com `/`; vazio se ele não existe ou não dá para ler."""
    if os.name == "nt":
        saida = _powershell(f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine")
    else:
        saida = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(int(pid))], capture_output=True, text=True).stdout
    return (saida or "").strip().replace("\\", "/")


def _quem_ouve(porta: int) -> list[int]:
    if os.name == "nt":
        saida = _powershell(f"(Get-NetTCPConnection -State Listen -LocalPort {porta} -ErrorAction SilentlyContinue).OwningProcess")
    else:
        saida = subprocess.run(["lsof", "-t", "-nP", f"-iTCP:{porta}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
    return sorted({int(x) for x in (saida or "").split() if x.isdigit()})


def _provou(porta: int) -> bool:
    """O motor da porta responde ao desafio com o plugin-token (P1 de 2026-12-13)? ⚠️ Sem resposta (ocupado) se pergunta
    de novo: só a recusa é definitiva."""
    try:
        token = nucleo.caminho().read_text(encoding="utf-8").strip()
    except OSError:
        token = ""
    if not token:
        return False
    for _ in range(3):
        r = nucleo.porta_provada(porta, "/health", token)
        if r is not None:
            return r
        time.sleep(0.5)
    return False


def _encerrar(nome: str, pid: int) -> bool:
    if ASSINATURAS.get(nome, "\0") not in _comando(pid):
        print(f"{nome} ({pid}): não reconheço esse processo como do Ciclo Assist; não mexo nele")
        return False
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, 15)
        except ProcessLookupError:
            return False
    print(f"{nome} ({pid}) parado")
    return True


def _ler() -> dict:
    try:
        return json.loads(arquivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def iniciar() -> int:
    if _atende(PORTA_SERVICO):
        print(f"a porta {PORTA_SERVICO} já atende: o app do Ciclo Assist (ou outro serviço sem janela) está aberto. "
              "Feche-o (ou rode `parar`) antes.")
        return 1
    no_ar = []
    for nome, porta in (("sincronizar", PORTA_SINCRONIZAR), ("conformar", PORTA_CONFORMAR)):
        if not _atende(porta):
            continue
        if not _provou(porta):
            print(f"quem atende a porta {porta} ({nome}) não provou ser o Ciclo Assist desta versão. Feche o app e abra de "
                  "novo (ou rode `parar` e `iniciar`); se repetir, outro programa está usando a porta.")
            return 1
        no_ar.append(nome)
    segredo = secrets.token_urlsafe(32)
    logs = config.pasta() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    amb = dict(os.environ, CICLOASSIST_SEGREDO_MCP=segredo, PYTHONIOENCODING="utf-8", GRPC_ENABLE_FORK_SUPPORT="0")
    sinc = RAIZ / "modulos" / "sincronizar"
    conf = RAIZ / "modulos" / "conformar"
    comandos = {
        "servico": [str(_python(RAIZ)), "-m", "cicloassist.servico"],
        "sincronizar": [str(_python(sinc)), str(sinc / "servidor" / "servidor.py")],
        # ⭐ 2026-12-08 (aula): o Conformar (De Lá Pra Cá, 7823) para o `conformar_no_resolve` pelo app do Claude; sem o MC
        #   aberto ele não pode se fechar sozinho (`--nao-sair-com-o-mc`)
        "conformar": [str(_python(conf)), str(conf / "plugins" / "media-composer" / "servico" / "main.py"),
                      "--nao-sair-com-o-mc"],     # o mesmo de `cicloassist.delapraca.comando_do_motor`
    }
    for nome in no_ar:
        comandos.pop(nome)               # já está no ar e provou quem é: não sobe outro
    pids = {}
    for nome, cmd in comandos.items():
        if not Path(cmd[0]).is_file():
            print(f"falta o Python de {nome}: {cmd[0]}")
            return 1
        log = open(logs / f"sem_janela_{nome}.log", "ab")
        p = subprocess.Popen(cmd, cwd=str(RAIZ), env=amb, stdin=subprocess.DEVNULL, stdout=log,
                             stderr=subprocess.STDOUT, creationflags=SEM_CONSOLE)
        pids[nome] = p.pid
    t = time.time()
    while time.time() - t < 90:
        # ⛔ MEDIDO (2026-12-08, véspera da aula): o Conformar novo nasceu com a 7823 ainda presa pelo velho, morreu
        #   ("Address already in use") e este script disse "no ar" assim mesmo. As TRÊS portas, ou não está no ar.
        if _atende(PORTA_SERVICO) and _atende(PORTA_SINCRONIZAR) and _atende(PORTA_CONFORMAR):
            break
        mortos = [n for n, pid in pids.items() if not _vivo(pid)]
        if mortos:
            print(f"{mortos} morreu na partida — ver {logs}\\sem_janela_*.log")
            return 1
        time.sleep(0.5)
    else:
        print(f"as portas não abriram em 90 s — ver {logs}\\sem_janela_*.log")
        return 1
    # ⭐ o papel "externo" (2026-12-08): o app do Claude é o editor falando direto — a pasta que ele dá vale (anexos.py)
    dados = {"url": f"http://127.0.0.1:{PORTA_SERVICO}/mcp/{segredo}/externo", "pids": pids, "desde": time.time()}
    tmp = arquivo().with_suffix(".tmp")
    # ⛔ A url leva o segredo do MCP: nasce 0600 e com O_EXCL, como em `servico/__main__._publicar_mcp_externo` (2026-12-24)
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(dados, f)
    os.replace(tmp, arquivo())
    print(f"no ar em {time.time() - t:.1f} s: serviço {pids['servico']} (7824), Sincronizar {pids.get('sincronizar', 'já no ar')} (7817), "
          f"Conformar {pids.get('conformar', 'já no ar')} (7823)")
    return 0


def parar() -> int:
    d = _ler()
    for nome, pid in (d.get("pids") or {}).items():
        if _vivo(pid):
            _encerrar(nome, pid)
    try:
        arquivo().unlink()
    except FileNotFoundError:
        pass
    # ⭐ o que não está na lista de pids: o Conformar que o serviço subiu (`delapraca.subir_motor`), e os dois motores
    #   depois que a janela passou por cima (o serviço DELA regrava o arquivo só com o pid dela, 2026-12-24). Quem ouve a
    #   porta e tem o nosso comando sai também; o filho da janela (`--pai`) não: ela o religaria, e ele sai com ela.
    #   E só se devolve com as portas LIVRES (a corrida de 2026-12-08).
    for nome, porta in (("sincronizar", PORTA_SINCRONIZAR), ("conformar", PORTA_CONFORMAR)):
        for pid in _quem_ouve(porta):
            if "--pai" not in _comando(pid):
                _encerrar(nome, pid)
    fim = time.time() + 20
    while time.time() < fim and any(_atende(p) for p in (PORTA_SERVICO, PORTA_SINCRONIZAR, PORTA_CONFORMAR)):
        time.sleep(0.3)
    return 0


def estado() -> int:
    d = _ler()
    vivos = {n: _vivo(p) for n, p in (d.get("pids") or {}).items()}
    print(json.dumps({"arquivo": bool(d), "processos": vivos, "7824": _atende(PORTA_SERVICO),
                      "7817": _atende(PORTA_SINCRONIZAR), "7823": _atende(PORTA_CONFORMAR)}, ensure_ascii=False))
    return 0 if d and all(vivos.values()) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    acao = sys.argv[1] if len(sys.argv) > 1 else "estado"
    raise SystemExit({"iniciar": iniciar, "parar": parar, "estado": estado}.get(acao, estado)())
