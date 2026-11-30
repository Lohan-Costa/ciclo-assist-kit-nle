"""Pôr o painel PROJECT do projeto do editor à frente (autor, 2026-11-29: ao fechar a cópia de trabalho do "Importar
para o Premiere", o Premiere mostrava o último painel do grupo — o Media Browser no layout dele).

⛔ O ExtendScript não faz isso (`ProjectItem.select()` só destaca — banco `plugins/premiere-cep/api-extendscript.md`).
O caminho é o MENU pelo NOME (decisão do autor: "Menu Janela › Projeto"): Window › Projects › `<projeto>.prproj`
(medido no 23.6.0 Mac, em inglês; em português, Janela › Projetos — os dois são tentados). Sem coordenada de tela.
⚠️ Precisa da permissão de Acessibilidade para o app; sem ela, nada acontece e é registrado. ⬜ Windows: não medido.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)


def _aspas(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace('"', '\\"')


def script_do_menu(prproj: str) -> str:
    nome = _aspas(Path(prproj).name)
    return f'''tell application "System Events"
  set p to first process whose name starts with "Adobe Premiere Pro"
  tell p
    repeat with jan in {{"Window", "Janela"}}
      repeat with sub in {{"Projects", "Projetos"}}
        try
          click menu item "{nome}" of menu 1 of menu item (sub as text) of menu 1 of menu bar item (jan as text) of menu bar 1
          return "ok"
        end try
      end repeat
    end repeat
  end tell
end tell
return "nao achei"'''


def mostrar_projeto(prproj: str) -> bool:
    """True se o menu foi clicado. Nunca levanta: é cortesia de fim de operação."""
    if sys.platform != "darwin" or not prproj:
        return False
    try:
        r = subprocess.run(["osascript", "-e", script_do_menu(prproj)], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.info("o painel do projeto não veio à frente (%s)", e)
        return False
    ok = r.stdout.strip() == "ok"
    if not ok:
        log.info("o painel do projeto não veio à frente: %s %s", r.stdout.strip(), r.stderr.strip()[:200])
    return ok
