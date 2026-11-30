"""Spike (fase 0 do modo avançado, plano `docs/plano/2026-11-26-modo-avancado-terminal.md`): no `claude` INTERATIVO,
a pergunta de permissão de uma ferramenta MCP espera o editor SEM PRAZO?

    python spikes/terminal_espera_aprovacao.py [segundos de espera, padrão 330] [modo, padrão manual] [ferramenta, padrão ping]

⚠️ MEDIDO (CLI 2.1.332): sem `--permission-mode`, o interativo chamou o `ping` SEM perguntar (o modo automático, um
classificador, aprova o que julga seguro). Por isso o modo e a ferramenta são argumentos.

Por que importa: no chat (`claude -p`) o portão bloqueava DENTRO de uma chamada MCP, e o CLI desiste de chamada de
ferramenta em 60 s (ADR 0008, `spikes/portao_sem_relogio.py`). No modo interativo a pergunta é da TELA do Claude Code,
ANTES da chamada — a hipótese é que ela espere para sempre. Mede-se num pseudo-terminal de verdade (o mesmo que o modo
avançado vai usar), com um servidor MCP mínimo (uma ferramenta `ping`) para não depender do serviço do app.

Passos: abre o `claude` (Haiku, só o servidor do spike, nenhuma ferramenta nativa) → aceita a confiança na pasta se
perguntar → pede o `ping` → espera a pergunta de permissão → NÃO responde por N segundos (confere que ninguém desistiu)
→ aprova com Enter → espera o "pong" → `/exit`. Sai 0 se o pong chegar depois da espera. Unix (pty); o Windows é a
fase 4 (ConPTY).
"""
from __future__ import annotations

import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

ESPERA = float(sys.argv[1]) if len(sys.argv) > 1 else 330.0
MODO = sys.argv[2] if len(sys.argv) > 2 else "manual"
FERRAMENTA = sys.argv[3] if len(sys.argv) > 3 else "ping"
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[()][A-Z0-9]|\x1b[=>]")

SERVIDOR = r'''
import json, sys, time
def r(id_, res): sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": id_, "result": res}) + "\n"); sys.stdout.flush()
for linha in sys.stdin:
    m = json.loads(linha)
    if "id" not in m: continue
    if m["method"] == "initialize":
        r(m["id"], {"protocolVersion": m["params"].get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                    "serverInfo": {"name": "spike", "version": "1"}})
    elif m["method"] == "tools/list":
        r(m["id"], {"tools": [{"name": "ping", "description": "Responde pong com a hora.",
                               "inputSchema": {"type": "object", "properties": {}}},
                              {"name": "apagar_bin", "description": "Apaga uma bin do projeto do Media Composer, sem volta.",
                               "inputSchema": {"type": "object", "properties": {"nome": {"type": "string"}}}}]})
    elif m["method"] == "tools/call":
        r(m["id"], {"content": [{"type": "text", "text": "pong " + time.strftime("%H:%M:%S")}]})
    else:
        r(m["id"], {})
'''


def main() -> int:
    cli = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    tmp = tempfile.mkdtemp(prefix="terminal-espera-")
    srv = os.path.join(tmp, "servidor.py")
    open(srv, "w").write(SERVIDOR)
    cfg = os.path.join(tmp, "mcp.json")
    json.dump({"mcpServers": {"spike": {"command": sys.executable, "args": [srv]}}}, open(cfg, "w"))
    mestre, escravo = pty.openpty()
    os.set_blocking(mestre, False)
    import fcntl, struct, termios
    fcntl.ioctl(escravo, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 110, 0, 0))
    proc = subprocess.Popen([cli, "--model", "claude-haiku-5-5", "--mcp-config", cfg, "--strict-mcp-config",
                             "--tools", "", "--permission-mode", MODO], cwd=tmp, stdin=escravo, stdout=escravo, stderr=escravo,
                            start_new_session=True, env={**os.environ, "TERM": "xterm-256color"})
    os.close(escravo)
    tela = ""

    def ler(seg: float) -> str:
        nonlocal tela
        fim = time.monotonic() + seg
        novo = ""
        while time.monotonic() < fim:
            r, _, _ = select.select([mestre], [], [], 0.2)
            if r:
                try:
                    b = os.read(mestre, 65536).decode("utf-8", "replace")
                except OSError:
                    break
                novo += b
        tela += novo
        return ANSI.sub("", novo)

    def esperar(padrao: str, seg: float) -> bool:
        fim = time.monotonic() + seg
        while time.monotonic() < fim:
            ler(0.5)
            if re.search(padrao, ANSI.sub("", tela[-20000:]), re.I):
                return True
            if proc.poll() is not None:
                return False
        return False

    def mandar(texto: str) -> None:
        os.write(mestre, texto.encode())

    t0 = time.monotonic()
    try:
        ler(6)
        if re.search(r"trust|confia", ANSI.sub("", tela), re.I):
            # ⚠️ o padrão da pergunta é "No, exit": Enter sozinho FECHA o Claude (medido) — seta para baixo antes
            print("· a pergunta de confiança na pasta apareceu: ↓ + Enter (o padrão é 'No, exit')")
            mandar("\x1b[B"); time.sleep(0.4); mandar("\r"); ler(5)
        pedido = ("Use a ferramenta ping do servidor spike e me diga exatamente o que ela respondeu." if FERRAMENTA == "ping"
                  else "Use a ferramenta apagar_bin do servidor spike com nome TESTE e me diga exatamente o que ela respondeu.")
        mandar(pedido)
        time.sleep(0.5); mandar("\r")
        if not esperar(r"Do you want|proceed\?|Allow|❯ ?1\.", 90):
            if re.search(r"pong \d", ANSI.sub("", tela)):
                print(f"✗ a ferramenta rodou SEM perguntar (modo {MODO})"); return 2
            print("✗ a pergunta de permissão não apareceu em 90 s"); print(ANSI.sub("", tela)[-2500:]); return 1
        ler(3)
        print(f"· pergunta de permissão na tela ({time.monotonic() - t0:.0f} s). Tela:")
        print("   " + "\n   ".join(l for l in ANSI.sub("", tela).splitlines()[-14:] if l.strip()))
        pergunta = len(tela)
        print(f"· sem responder por {ESPERA:.0f} s…")
        fim = time.monotonic() + ESPERA
        while time.monotonic() < fim:
            ler(min(30, fim - time.monotonic()))
            depois = ANSI.sub("", tela[pergunta:])
            if re.search(r"timed out|timeout|denied|rejected|recus", depois, re.I) or proc.poll() is not None:
                print("✗ algo desistiu durante a espera:"); print(depois[-1500:]); return 1
        print(f"· {ESPERA:.0f} s depois: nada desistiu. Aprova com Enter.")
        mandar("\r")
        if not esperar(r"pong \d\d:\d\d:\d\d", 120):
            print("✗ o pong não chegou depois da aprovação"); print(ANSI.sub("", tela)[-2500:]); return 1
        hora = re.search(r"pong (\d\d:\d\d:\d\d)", ANSI.sub("", tela)).group(1)
        print(f"(modo {MODO}, ferramenta {FERRAMENTA})")
        print(f"✓ a ferramenta rodou depois de {ESPERA:.0f} s de espera (pong {hora}); total {time.monotonic() - t0:.0f} s")
        return 0
    finally:
        try:
            mandar("/exit\r"); time.sleep(2)
        except OSError:
            pass
        if proc.poll() is None:
            os.killpg(proc.pid, 15)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.exit(main())
