"""Pôr o painel PROJECT do projeto do editor à frente (autor, 2026-11-29: ao fechar a cópia de trabalho do "Importar
para o Premiere", o Premiere mostrava o último painel do grupo — o Media Browser no layout dele).

⛔ O ExtendScript não faz isso (`ProjectItem.select()` só destaca — banco `plugins/premiere-cep/api-extendscript.md`).
O caminho é o MENU pelo NOME (decisão do autor: "Menu Janela › Projeto"): Window › Projects › `<projeto>.prproj`
(medido no 23.6.0 Mac, em inglês; em português, Janela › Projetos — os dois são tentados). Sem coordenada de tela.
⚠️ Mac: precisa da permissão de Acessibilidade para o app; sem ela, nada acontece e é registrado.
⭐ Windows (medido 2026-11-30, Premiere 26.5.2): o menu do Premiere é NATIVO — o submenu Window › Projects já lista
o projeto aberto sem abrir o menu na tela, e o `WM_COMMAND` com o id do item, mandado à janela de classe
`Premiere Pro`, troca o grupo para o painel Project com o Premiere ATRÁS, sem foco e sem mouse (antes: o Media Browser
na frente; depois: o Project). O item é achado pelo NOME (o id é do menu vivo, não um número fixo).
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


def _limpo(texto: str) -> str:
    """O texto de um item de menu do Windows sem o `&` do atalho e sem o atalho de teclado depois do TAB."""
    return texto.split("	", 1)[0].replace("&", "").strip()


def item_do_projeto(itens_da_barra: list[str], itens_de_janela: list[str], itens_de_projetos: list[str],
                    prproj: str) -> tuple[int, int, int] | None:
    """(índice de Window, índice de Projects, índice do projeto) nos textos dos menus — ou None. Em inglês e em
    português; o projeto pelo nome do arquivo, sem caixa."""
    try:
        i = next(k for k, t in enumerate(itens_da_barra) if _limpo(t) in ("Window", "Janela"))
        j = next(k for k, t in enumerate(itens_de_janela) if _limpo(t) in ("Projects", "Projetos"))
        alvo = Path(prproj).name.lower()
        k = next(k for k, t in enumerate(itens_de_projetos) if _limpo(t).lower() == alvo)
    except StopIteration:
        return None
    return i, j, k


def _mostrar_no_windows(prproj: str) -> bool:
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetMenu.restype = wintypes.HMENU
    u.GetMenu.argtypes = [wintypes.HWND]
    u.GetSubMenu.restype = wintypes.HMENU
    u.GetSubMenu.argtypes = [wintypes.HMENU, ctypes.c_int]
    u.GetMenuItemCount.argtypes = [wintypes.HMENU]
    u.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]
    u.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
    u.GetMenuItemID.restype = ctypes.c_int
    u.FindWindowExW.restype = wintypes.HWND
    u.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

    def textos(menu) -> list[str]:
        out = []
        for k in range(max(0, u.GetMenuItemCount(menu))):
            b = ctypes.create_unicode_buffer(512)
            u.GetMenuStringW(menu, k, b, 512, 0x400)                 # MF_BYPOSITION
            out.append(b.value)
        return out

    # a janela principal do Premiere: a classe "Premiere Pro" (o `MainWindowHandle` é outra, sem título — matriz)
    h = None
    while True:
        h = u.FindWindowExW(None, h, "Premiere Pro", None)
        if not h:
            log.info("o painel do projeto não veio à frente: não achei a janela do Premiere")
            return False
        barra = u.GetMenu(h)
        if barra:
            break
    janela_m = projetos_m = None
    tb = textos(barra)
    i = next((k for k, t in enumerate(tb) if _limpo(t) in ("Window", "Janela")), None)
    if i is not None:
        janela_m = u.GetSubMenu(barra, i)
    tj = textos(janela_m) if janela_m else []
    j = next((k for k, t in enumerate(tj) if _limpo(t) in ("Projects", "Projetos")), None)
    if j is not None:
        projetos_m = u.GetSubMenu(janela_m, j)
    tp = textos(projetos_m) if projetos_m else []
    achado = item_do_projeto(tb, tj, tp, prproj)
    if not achado:
        log.info("o painel do projeto não veio à frente: %s não está em Window › Projects (%s)", Path(prproj).name, tp)
        return False
    ident = u.GetMenuItemID(projetos_m, achado[2])
    if ident <= 0:
        return False
    return bool(u.PostMessageW(h, 0x0111, ident, 0))                 # WM_COMMAND


def mostrar_projeto(prproj: str) -> bool:
    """True se o menu foi acionado. Nunca levanta: é cortesia de fim de operação."""
    if not prproj:
        return False
    if sys.platform == "win32":
        try:
            return _mostrar_no_windows(prproj)
        except Exception as e:  # noqa: BLE001
            log.info("o painel do projeto não veio à frente (%s)", e)
            return False
    if sys.platform != "darwin":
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
