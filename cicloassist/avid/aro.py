"""O ARO — o servidor interno de automação de testes da Avid — como canal com o Media Composer por DENTRO.

Para o que a API gRPC (9100) não cobre: o MC 2021, que nem tem a API, e a SELEÇÃO DA TIMELINE, que nenhuma versão
da API entrega. Quem fala com o MC é uma biblioteca NOSSA no lugar da `AvidRemoteObjects364` que a Avid não distribui:
- macOS (MC 25.12): `modulos/conformar/tools/aro/aro_servidor.c` (dylib no caminho fixo da Avid);
- Windows (MC 2021.12.10): `modulos/conformar/tools/aro/windows/ciclo_aro.c`, INJETADA no MC aberto (sem
  administrador) — ela desvia o carregador do MC para si e liga o ARO.
As duas escutam `127.0.0.1:17890` e falam o MESMO protocolo de linha (`PING` → `PONG…`; `SELMOB` → `SEQ`/`MOB`/`COUNT`;
tudo termina em `END`). A do Windows tem também `CALL <classe> <método> <alvo> [nome=valor…]` (as 655 funções).

Banco: `plugins/avid-panel-sdk/aro-windows.md` (Windows) e `arrastar.md` §ARO (Mac). Nada aqui depende do ARO
existir: sem ele, as funções devolvem `None` e quem chama segue pelo caminho que tinha.
"""

from __future__ import annotations

import os
import re
import socket
import sys
from pathlib import Path

PORTA = 17890
_SO_WINDOWS = sys.platform == "win32"


def _comando(linha: str, porta: int | None = None, prazo: float = 20.0) -> str | None:
    """Uma linha ao canal; a resposta até `END`, ou `None` se ninguém escuta."""
    try:
        s = socket.create_connection(("127.0.0.1", porta or PORTA), timeout=2.0)
    except OSError:
        return None
    try:
        s.settimeout(prazo)
        s.sendall((linha.strip() + "\n").encode("utf-8"))
        buf = b""
        while not buf.rstrip().endswith(b"END"):
            d = s.recv(65536)
            if not d:
                break
            buf += d
        return buf.decode("utf-8", "replace")
    except OSError:
        return None
    finally:
        s.close()


def disponivel(porta: int | None = None) -> bool:
    """A biblioteca do ARO está carregada no MC e escutando?"""
    r = _comando("PING", porta, prazo=5.0)
    return bool(r and "PONG" in r)


def para_urn(cru_hex: str) -> str | None:
    """MobID cru do ARO (64 hex na ordem interna do MC = o `bytes_le` do pyavb) → a URN externa, a do `.avb`.

    Medido nos dois sistemas: Mac 25.12 (contra a API gRPC) e Windows 21.12.10 (contra o `.avb` lido pelo pyavb)."""
    h = (cru_hex or "").strip().lower()
    if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
        return None
    try:
        from avb.mobid import MobID

        return str(MobID(bytes_le=bytes.fromhex(h)))
    except Exception:  # noqa: BLE001 — MobID inválido vira "não sei", nunca uma identidade errada
        return None


def ler_selecao(porta: int | None = None) -> dict | None:
    """A seleção da timeline: `{"mob_id": <sequência>|None, "masters": [URN…], "clipes": n, "erro": str|None}`.

    `masters` são as FONTES dos segmentos selecionados, sem repetir — também dentro de efeito, efeito empilhado e
    Collapse (o `VisitLinks` desce até cada `ASourceClip`). Filler e título (sem master) não entram. `None` = o canal
    não respondeu."""
    r = _comando("SELMOB", porta)
    if r is None:
        return None
    seq, masters, erro = None, [], None
    for linha in r.splitlines():
        if linha.startswith("SEQ "):
            seq = para_urn(linha[4:])
        elif linha.startswith("MOB "):
            u = para_urn(linha[4:].split()[0])
            if u:
                masters.append(u)
        elif linha.startswith("ERR"):
            erro = linha[3:].strip() or "erro do ARO"
    masters = list(dict.fromkeys(masters))
    return {"mob_id": seq, "masters": masters, "clipes": len(masters), "erro": erro}


# --------------------------------------------------------------------------------- só Windows (a DLL tem o CALL)

def _chamar(classe: str, metodo: str, alvo: int = 0, **args: object) -> str | None:
    partes = [f"CALL {classe} {metodo} {alvo}"]
    for k, v in args.items():
        if isinstance(v, str):
            partes.append(f"{k}=s:{v.replace(' ', '%20')}")
        else:
            partes.append(f"{k}={int(v)}")  # type: ignore[arg-type]
    return _comando(" ".join(partes))


def _objeto(resposta: str | None, rotulo: str) -> int | None:
    m = re.search(rf'OUT\[12\] obj "{rotulo}" = (\d+)', resposta or "")
    return int(m.group(1)) if m else None


def comando(id_do_comando: int) -> bool | None:
    """O DoCommand do MC 2021: `AApplication.BroadcastNickNum` — síncrono e SEM foco (medido: Collapse 6251; Undo 1030
    com o MC atrás do terminal). Os IDs são os do catálogo do DoCommand do 25.x (o mesmo número em cada item de menu).

    ⚠️ Como o DoCommand, age no ESTADO atual do MC (seleção, marcas) e não diz se fez — confira depois. `None` = sem
    canal ou sem o `CALL` (a dylib do Mac não o tem)."""
    app = _objeto(_chamar("global", "GetApplication"), "application")
    if app is None:
        return None
    r = _chamar("AApplication", "BroadcastNickNum", app, nickNum=id_do_comando)
    return bool(r and "FIM" in r and "ERR" not in r)


def item_de_menu(menu: str, item: str) -> bool | None:
    """Executa um item de menu do MC (`ABartender.SelectMenuItem`), com o MC em segundo plano. Só o 1º nível de cada
    menu (os submenus, como File › Input, não se acham pelo nome). `False` = o item não existe ou está desligado."""
    bt = _objeto(_chamar("global", "GetBartender"), "ABartender")
    if bt is None:
        return None
    r = _chamar("ABartender", "SelectMenuItem", bt, menuName=menu, itemName=item) or ""
    return '"found" = 1' in r and '"enabled" = 1' in r


def dll_padrao() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", "")) / "CicloAssist-build" / "aro" / "ciclo_aro.dll"


def injetar(pid: int, dll: Path | None = None) -> bool:
    """Põe a `ciclo_aro.dll` no MC aberto (`LoadLibraryW` por `CreateRemoteThread`; mesmo usuário, sem administrador).

    A DLL confere sozinha a build do MC (só a medida liga o ARO). ⚠️ Uma vez dentro, ela fica até o MC fechar: o
    servidor do MC guarda ponteiros para ela. Só Windows."""
    if not _SO_WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes

    dll = Path(dll or dll_padrao())
    if not dll.is_file():
        return False
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.VirtualAllocEx.restype = ctypes.c_void_p
    k32.VirtualAllocEx.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD)
    k32.WriteProcessMemory.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                       ctypes.POINTER(ctypes.c_size_t))
    k32.GetModuleHandleW.restype = wintypes.HMODULE
    k32.GetProcAddress.restype = ctypes.c_void_p
    k32.GetProcAddress.argtypes = (wintypes.HMODULE, ctypes.c_char_p)
    k32.CreateRemoteThread.restype = wintypes.HANDLE
    k32.CreateRemoteThread.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                                       ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
    h = k32.OpenProcess(0x1F0FFF, False, pid)
    if not h:
        return False
    try:
        dados = (str(dll) + "\0").encode("utf-16-le")
        mem = k32.VirtualAllocEx(h, None, len(dados), 0x3000, 0x04)
        n = ctypes.c_size_t(0)
        if not mem or not k32.WriteProcessMemory(h, mem, dados, len(dados), ctypes.byref(n)):
            return False
        loadlib = k32.GetProcAddress(k32.GetModuleHandleW("kernel32.dll"), b"LoadLibraryW")
        th = k32.CreateRemoteThread(h, None, 0, loadlib, mem, 0, None)
        if not th:
            return False
        k32.WaitForSingleObject(th, 15000)
        cod = wintypes.DWORD(0)
        k32.GetExitCodeThread(th, ctypes.byref(cod))
        k32.CloseHandle(th)
        return cod.value != 0
    finally:
        k32.CloseHandle(h)


def caminho_do_projeto() -> Path | None:
    """O `.avp` do projeto aberto, pelo ARO (`ProjectWindow` → `GetProject` → `AProject.GetPathName`). Só Windows."""
    pw = _objeto(_chamar("MediaComposerApp", "ProjectWindow"), "objectID")
    proj = _objeto(_chamar("ProjectWindow", "GetProject", pw), "project") if pw else None
    m = re.search(r'"path" = "(.*)"', _chamar("AProject", "GetPathName", proj) or "") if proj else None
    return Path(m.group(1)) if m and m.group(1) else None


def nomes_pelas_bins(pasta: Path, urns: list[str], teto: int = 400) -> dict[str, str]:
    """Os nomes dos mobs pelas `.avb` da pasta do projeto (pyavb) — o MC 2021 não tem a API que os dá.

    Para assim que achar todos; `teto` limita as bins lidas (projeto grande: o que ficar sem nome fica sem nome)."""
    return {u: d["nome"] for u, d in mobs_nas_bins(pasta, urns, teto).items()}


def mobs_nas_bins(pasta: Path, urns: list[str], teto: int = 400) -> dict[str, dict]:
    """`{urn: {"nome", "tipo" (MasterMob, CompositionMob, SourceMob), "bin"}}` pelas `.avb` da pasta (pyavb).

    A bin é a do item VISÍVEL (`user_placed`) quando houver; a cópia escondida (dependência) só vale se não houver
    outra. Para assim que achar todos os visíveis; `teto` limita as bins lidas."""
    import avb

    faltam = {u for u in urns if u}
    achados: dict[str, dict] = {}
    # os `._*` (o AppleDouble do macOS no exFAT) não são bins: fora da leitura e do teto
    for n, arq in enumerate(sorted(p for p in Path(pasta).rglob("*.avb") if not p.name.startswith("._"))):
        if not faltam or n >= teto:
            break
        try:
            with avb.open(str(arq)) as f:
                for item in f.content.items:
                    mob = item.mob
                    u = str(mob.mob_id)
                    if u in faltam or (u in achados and not achados[u]["visivel"] and item.user_placed):
                        achados[u] = {"nome": mob.name or "", "tipo": mob.mob_type, "bin": arq.stem, "arquivo": str(arq),
                                      "visivel": bool(item.user_placed)}
                        if item.user_placed:
                            faltam.discard(u)
        except Exception:  # noqa: BLE001 — bin aberta/estragada não derruba a leitura das outras
            continue
    return achados


def selecao_conferida(salvar: bool = True) -> dict:
    """A seleção da timeline na forma da rota `/mc/selecao-aro` do Conformar, para o MC SEM a API gRPC (o 2021).

    ⭐ O auto-teste troca de juiz: no 25.x a API conferia o MobID da sequência; aqui a sequência tem de existir como
    `CompositionMob` e CADA master tem de existir nas `.avb` do projeto (pyavb) — prova o canal, a conversão do MobID e
    os masters, não só a sequência. Sequência nova ainda não salva não está no disco: com `salvar`, o serviço manda
    "Save All Bins" (o que o autosave do MC faria) e lê de novo."""
    import time

    sel = ler_selecao()
    if sel is None and garantir():
        sel = ler_selecao()
    if sel is None:
        return {"ok": False, "aro": False, "erro": "o canal interno do Media Composer (ARO) não respondeu"}
    if sel.get("erro"):
        return {"ok": False, "aro": True, "erro": sel["erro"]}
    if not sel["masters"]:
        return {"ok": False, "aro": True, "erro": "nada selecionado na timeline (ou a seleção não tem master)"}
    avp = caminho_do_projeto()
    if not avp or not avp.parent.is_dir():
        return {"ok": False, "aro": True, "validado": False, "erro": "não consegui saber a pasta do projeto aberto"}
    urns = [sel["mob_id"], *sel["masters"]]
    achados = mobs_nas_bins(avp.parent, urns)
    if salvar and any(u not in achados for u in urns):
        item_de_menu("File", "Save All Bins")
        time.sleep(1.0)
        achados = mobs_nas_bins(avp.parent, urns)
    seq = achados.get(sel["mob_id"] or "")
    if not seq or seq["tipo"] != "CompositionMob":
        return {"ok": False, "aro": True, "validado": False,
                "erro": "a sequência da timeline não está nas bins do projeto (versão do MC não verificada?)"}
    faltam = [u for u in sel["masters"] if u not in achados]
    if faltam:
        return {"ok": False, "aro": True, "validado": False,
                "erro": f"{len(faltam)} master(s) da seleção não estão nas bins do projeto — salve as bins e tente de novo"}
    nomes = sorted({achados[u]["nome"] for u in sel["masters"]} - {""})
    return {"ok": True, "aro": True, "validado": True, "mob_id": sel["mob_id"], "nome": seq["nome"],
            "colunas": {"Name": seq["nome"]}, "bin": seq["bin"], "masters": sel["masters"], "nomes": nomes,
            "clipes": sel["clipes"], "juiz": "bins"}


def versao_do_mc() -> tuple[int, int] | None:
    """(major, minor) pelo ARO (`MediaComposerApp.GetVersionInfo`): 21, 12 no 2021. A API gRPC só existe do 2023 em diante."""
    r = _chamar("MediaComposerApp", "GetVersionInfo") or ""
    a, b = re.search(r'"major" = (\d+)', r), re.search(r'"minor" = (\d+)', r)
    return (int(a.group(1)), int(b.group(1))) if a and b else None


BUILDS_MEDIDOS = {"21.12.10.56256"}  # onde a DLL injetada liga o ARO (a própria DLL confere de novo)


def _versao_do_arquivo(exe: str) -> str | None:
    import ctypes

    v = ctypes.WinDLL("version")
    n = v.GetFileVersionInfoSizeW(exe, None)
    if not n:
        return None
    buf = ctypes.create_string_buffer(n)
    if not v.GetFileVersionInfoW(exe, 0, n, buf):
        return None
    p, tam = ctypes.c_void_p(), ctypes.c_uint()
    if not v.VerQueryValueW(buf, "\\", ctypes.byref(p), ctypes.byref(tam)):
        return None
    ms, ls = ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32))[2], ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32))[3]
    return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"


def _mc_aberto() -> tuple[int, str] | None:
    """(pid, caminho do exe) do MC aberto, ou None. Só Windows."""
    import subprocess

    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-Process AvidMediaComposer -ErrorAction SilentlyContinue | "
                        "Select-Object -First 1 | ForEach-Object { \"$($_.Id)|$($_.Path)\" }"],
                       capture_output=True, text=True, timeout=15, creationflags=0x08000000)
    linha = (r.stdout or "").strip()
    if "|" not in linha:
        return None
    pid, caminho = linha.split("|", 1)
    return int(pid), caminho


def garantir(prazo: float = 8.0) -> bool:
    """O canal no ar: se não responde e é o MC 2021 medido no Windows, injeta a DLL e espera o `PONG`.

    Não mexe no projeto (só põe a biblioteca no processo). Fora da build medida ou sem a DLL, só responde False."""
    if disponivel():
        return True
    if not _SO_WINDOWS or not dll_padrao().is_file():
        return False
    mc = _mc_aberto()
    if not mc or _versao_do_arquivo(mc[1]) not in BUILDS_MEDIDOS:
        return False
    # ⛔ (2026-12-01) só com o PROJETO aberto: injetada durante a abertura, a DLL se prendia à tela de abertura (que
    #   também se chama "Avid Media Composer") e, morta ela, todo pedido dava "a thread principal não respondeu"
    from .. import janela as _janela

    if not any(t.startswith("Avid Media Composer") and " - " in t and "Select Project" not in t
               for _h, t, _r in _janela.janelas("AvidMediaComposer.exe")):
        return False
    if not injetar(mc[0]):
        return False
    import time

    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if disponivel():
            return True
        time.sleep(0.3)
    return False


# ------------------------------------------------------------------ importar no MC sem a API (o 2021) — só Windows

def _mobs_da_bin(janela: int) -> dict[int, str]:
    r = _chamar("BinWindow", "GetAllMobs", janela) or ""
    ids = [int(x) for x in re.findall(r"OUT\[12\] obj \S+ = (\d+)", r)]
    nomes = {}
    for i in ids:
        m = re.search(r'"name" = "(.*)"', _chamar("AComponent", "GetName", i) or "")
        nomes[i] = m.group(1) if m else ""
    return nomes


def _seletor_de_importar(prazo: float) -> int | None:
    """O diálogo nativo "Select files to Import" (`#32770`) do MC, quando aparece."""
    import time

    from .. import janela as _janela

    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        for h, titulo, _r in _janela.janelas("AvidMediaComposer.exe"):
            if titulo == "Select files to Import":
                return h
        time.sleep(0.25)
    return None


def _caminho_no_seletor(dialogo: int, texto: str) -> None:
    """O caminho direto no campo "File name" (combo 1148 → o Edit dentro) e OK — por mensagem, sem teclado."""
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL("user32")
    u.GetDlgItem.restype = wintypes.HWND
    combo = u.GetDlgItem(dialogo, 1148)
    filhos: list[int] = []
    cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(lambda h, _: filhos.append(h) or True)
    if combo:
        u.EnumChildWindows(combo, cb, 0)
    buf = ctypes.create_unicode_buffer(32)
    edit = next((h for h in filhos if u.GetClassNameW(h, buf, 32) and buf.value == "Edit"), 0) or u.GetDlgItem(dialogo, 1152)
    if not edit:
        raise RuntimeError("o seletor de importar não tem o campo do caminho")
    envia = u.SendMessageW
    envia.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR]
    envia(edit, 0x000C, 0, texto)                 # WM_SETTEXT
    u.PostMessageW(dialogo, 0x0111, 1, 0)         # WM_COMMAND IDOK


def _focar_bin_pelo_conteiner(jan: int, nome: str) -> bool:
    """Põe à frente o contêiner nativo do MC ("Bins.N" ou a principal) em que a bin `nome` é a janela ativa do Qt.
    Devolve se ficou (o título ativo do Qt é o da bin). Não deixa o foco devolvido: quem chama decide."""
    import time

    from .. import janela as _janela

    _chamar("AWindow", "SelectAndShow", jan)
    candidatas = [h for h, t, _r in _janela.janelas("AvidMediaComposer.exe") if t.startswith("Bins")]
    principal = _janela.janela_principal("AvidMediaComposer.exe", "Avid Media Composer")
    for h in [*candidatas, *([principal] if principal else [])]:
        if not _janela.focar(h):
            continue
        for _ in range(2):
            m = re.search(r'"winTitle" = "(.*)"', _chamar("global", "GetActiveWindowTitle") or "")
            if m and m.group(1).removeprefix("* ").strip() == nome:
                return True
            _chamar("AWindow", "SelectAndShow", jan)
            time.sleep(0.3)
    return False


def importar(caminhos: list[str], bin_nome: str, prazo: float = 120.0) -> dict:
    """Importa arquivos (AAF, mídia) numa bin do MC pelo ARO — o caminho do MC 2021, sem `ImportFile`.

    Receita MEDIDA (2026-12-01, MC 21.12.10): o "Import Media…" (DoCommand 1021) só abre o seletor com o MC em
    PRIMEIRO PLANO e uma BIN ATIVA; sem isso volta calado. O comando fica preso no modal até ele fechar — por isso roda
    numa thread. Nenhum clique: o foco é Win32 e o caminho entra por WM_SETTEXT.

    ⛔ O MC importa na bin ATIVA. `AWindow.SelectAndShow` ativa a bin que é a aba visível do contêiner, mas NÃO uma
    bin escondida/recém-criada (medido: o AAF caiu na outra bin). A conferência é o `AWindow.IsActiveWindow` da bin
    pedida (o título ativo do Qt NÃO serve: com a bin encaixada, a janela ativa do Qt é a principal). Não ativou →
    recusa: nunca importar no lugar errado."""
    import threading
    import time

    from .. import janela as _janela

    if not _SO_WINDOWS:
        return {"ok": False, "erro": "importar pelo ARO é só no Windows (MC 2021)"}
    if not garantir():
        return {"ok": False, "erro": "o canal interno do Media Composer (ARO) não está ligado"}
    pw = _objeto(_chamar("MediaComposerApp", "ProjectWindow"), "objectID")
    jan = _objeto(_chamar("ProjectWindow", "OpenOrCreateBinUsingName", pw, name=bin_nome), "window") if pw else None
    if not jan:
        return {"ok": False, "erro": f"não consegui abrir a bin {bin_nome!r}"}
    quem_estava = _janela.da_frente()
    principal = _janela.janela_principal("AvidMediaComposer.exe", "Avid Media Composer")
    if not _janela.focar(principal):
        return {"ok": False, "erro": "o Windows não deixou pôr o Media Composer na frente"}
    time.sleep(0.4)
    ativa = False
    for _ in range(4):
        _chamar("AWindow", "SelectAndShow", jan)
        time.sleep(0.25)
        m = re.search(r'"active" = (\d+)', _chamar("AWindow", "IsActiveWindow", jan) or "")
        if m and int(m.group(1)):
            ativa = True
            break
    if not ativa:
        if quem_estava:
            _janela.focar(quem_estava)
        return {"ok": False, "erro": (f"o Media Composer não deixou a bin {bin_nome!r} ativa; não importei para não "
                                      "cair noutra bin — ponha essa bin na frente no Media Composer e peça de novo")}
    # o 1021 age no foco do QT (a janela ativa do Qt), não no "ativo" do MC. Receita MEDIDA (2026-12-01): um clique
    # SINTÉTICO do Qt num `BinView` (o mouse do editor não se mexe) põe o foco no contêiner de bins; aí o
    # `SelectAndShow` leva o foco à bin pedida. (⛔ NÃO usar `global.BinWindowRectangle`: dispara o assert
    # "brHdl != NULL" do binMan.c.) Bin que não é aba de um contêiner não vem — e a conferência abaixo recusa.
    _chamar("global", "QtWidgetLeftClick", widgetName="BinView", clicks=1)
    time.sleep(0.3)
    for _ in range(4):
        _chamar("AWindow", "SelectAndShow", jan)
        time.sleep(0.4)
        t_ = re.search(r'"winTitle" = "(.*)"', _chamar("global", "GetActiveWindowTitle") or "")
        if t_ and t_.group(1).removeprefix("* ").strip() == bin_nome:
            break
    titulo = re.search(r'"winTitle" = "(.*)"', _chamar("global", "GetActiveWindowTitle") or "")
    if not titulo or titulo.group(1).removeprefix("* ").strip() != bin_nome:
        # ⭐ bin aberta pelo NOME vira contêiner FLUTUANTE ("Bins.N"): focar o contêiner nativo em que ela é a bin
        #   ativa do Qt (a receita do fechar_bin, medida em 2026-12-01)
        if _focar_bin_pelo_conteiner(jan, bin_nome):
            titulo = re.search(r'"winTitle" = "(.*)"', _chamar("global", "GetActiveWindowTitle") or "")
    if not titulo or titulo.group(1).removeprefix("* ").strip() != bin_nome:
        if quem_estava:
            _janela.focar(quem_estava)
        return {"ok": False, "erro": (f"a bin {bin_nome!r} não ficou com o foco no Media Composer; não importei para "
                                      "não cair noutra bin")}
    antes = _mobs_da_bin(jan)
    resultado: dict = {}
    t = threading.Thread(target=lambda: resultado.update(ok=comando(1021)), daemon=True)
    t.start()
    try:
        dlg = _seletor_de_importar(10.0)
        if not dlg:
            return {"ok": False, "erro": "o Media Composer não abriu o seletor de importar (bin ativa? MC na frente?)"}
        texto = caminhos[0] if len(caminhos) == 1 else " ".join(f'"{c}"' for c in caminhos)
        _caminho_no_seletor(dlg, texto)
        t.join(prazo)
        if t.is_alive():
            return {"ok": False, "erro": "a importação não terminou no prazo — há um aviso na tela do Media Composer?"}
    finally:
        if quem_estava:
            _janela.focar(quem_estava)
    depois = _mobs_da_bin(jan)
    # o GetAllMobs devolve mais de um objeto por clipe (medido: 2 por master) — conta-se pelo NOME
    novos = list(dict.fromkeys(n for i, n in depois.items() if i not in antes))
    return {"ok": bool(novos), "bin": bin_nome, "novos": novos,
            **({} if novos else {"erro": "a bin não ganhou nada (o arquivo foi recusado?)"})}

# ------------------------------------------------------------------ mover clipes entre bins (o 2021) — só Windows

def _visiveis(janela: int) -> dict[int, str]:
    """Os itens que o editor VÊ na bin. ⛔ Não o `GetAllMobs`: ele traz também os SourceMobs escondidos (o arquivo de
    mídia por trás de cada master) — mover um deles o deixa VISÍVEL na bin de destino (medido em 2026-12-01)."""
    r = _chamar("BinWindow", "GetDisplayedMobs", janela) or ""
    nomes = {}
    for i in (int(x) for x in re.findall(r"OUT\[12\] obj \S+ = (\d+)", r)):
        m = re.search(r'"name" = "(.*)"', _chamar("AComponent", "GetName", i) or "")
        nomes[i] = m.group(1) if m else ""
    return nomes


def _bin_existe(nome: str) -> bool | None:
    """O `.avb` está na pasta do projeto (em qualquer subpasta)? None = não deu para saber o projeto."""
    proj = caminho_do_projeto()
    if not proj or not proj.parent.is_dir():
        return None
    return any(p.stem == nome for p in proj.parent.rglob("*.avb"))


def mover_clipes(nomes: list[str], de: str, para: str) -> dict:
    """Move itens de uma bin para outra pelo `BinWindow.MoveMob(mob, bin)` — por objeto, sem seleção, sem foco, sem
    clique (o `MoveClipsFromBinToBin` exige o item SELECIONADO e não moveu nem assim). O MC leva junto, escondidos,
    os mobs de que o item depende (como no arrasto). A origem precisa existir (o `OpenOrCreateBinUsingName` criaria uma
    bin vazia); o destino é criado se faltar. Salva as bins no fim."""
    if not _SO_WINDOWS:
        return {"ok": False, "erro": "mover pelo ARO é só no Windows (MC 2021)"}
    if de == para:
        return {"ok": False, "erro": "a bin de origem e a de destino são a mesma"}
    if not garantir():
        return {"ok": False, "erro": "o canal interno do Media Composer (ARO) não está ligado"}
    if _bin_existe(de) is False:
        return {"ok": False, "erro": f"não existe a bin {de!r} no projeto aberto"}
    pw = _objeto(_chamar("MediaComposerApp", "ProjectWindow"), "objectID")
    if not pw:
        return {"ok": False, "erro": "o Media Composer não tem projeto aberto"}
    ja = _objeto(_chamar("ProjectWindow", "OpenOrCreateBinUsingName", pw, name=de), "window")
    jb = _objeto(_chamar("ProjectWindow", "OpenOrCreateBinUsingName", pw, name=para), "window")
    if not ja or not jb:
        return {"ok": False, "erro": f"não consegui abrir a bin {de if not ja else para!r}"}
    origem = _visiveis(ja)
    por_nome: dict[str, list[int]] = {}
    for i, n in origem.items():
        por_nome.setdefault(n, []).append(i)
    # ⛔ o clipe que JÁ está no destino, mesmo escondido (dependência de uma sequência que foi para lá), sai DUPLICADO:
    # o MoveMob o marca visível sem tirar a entrada velha (medido em 2026-12-01: duas entradas do mesmo master no .avb)
    no_destino = {int(x) for x in re.findall(r"OUT\[12\] obj \S+ = (\d+)", _chamar("BinWindow", "GetAllMobs", jb) or "")}
    movidos, falhas, ausentes = [], [], []
    for nome in dict.fromkeys(nomes):
        ids = por_nome.get(nome)
        if not ids:
            ausentes.append(nome)
            continue
        for i in ids:  # nomes repetidos na bin: todos os que têm o nome
            if i in no_destino:
                falhas.append({"nome": nome, "erro": f"já está na bin {para!r} (escondido, por uma sequência que usa "
                                                      "o clipe); mover o duplicaria"})
                continue
            r = _comando(f"CALL BinWindow MoveMob {ja} mob={i} bin={jb}") or ""
            erro = re.search(r'OUT\[19\] \("([^"]*)"', r)
            (falhas.append({"nome": nome, "erro": erro.group(1)}) if erro else movidos.append(nome))
    destino = set(_visiveis(jb).values())
    nao_chegaram = [n for n in dict.fromkeys(movidos) if n not in destino]
    if movidos:
        item_de_menu("File", "Save All Bins")
    return {"ok": bool(movidos) and not nao_chegaram and not falhas, "de": de, "para": para,
            "movidos": list(dict.fromkeys(movidos)), "nao_achados": ausentes, "falhas": falhas,
            **({"erro": "o Media Composer aceitou, mas não aparecem no destino: " + ", ".join(nao_chegaram)}
               if nao_chegaram else {}),
            **({} if movidos or falhas else {"erro": "nenhum dos nomes está visível na bin " + repr(de)})}


# ------------------------------------------------------------------ o relink do Conformar no 2021 — só Windows
# As operações que o `MediaComposer2021` do Conformar pede pelo núcleo (`POST /nucleo/avid/aro/fazer`): o que o relink
# faz pela API gRPC nos MCs novos (CreateBin, LinkFile, OpenBin, CloseBin, Save, LoadMobsIntoViewer), aqui pelo ARO.
# Receitas e medidas: banco `plugins/avid-panel-sdk/aro-windows.md` §"O LINK SEM COORDENADA DE FOTO" (2026-12-01).

def _g(metodo: str, **args: object) -> str:
    return _chamar("global", metodo, 0, **args) or ""


def _retangulo(widget: str) -> dict[str, int] | None:
    r = {k: int(v) for k, v in re.findall(r'"(\w+)" = (-?\d+)', _g("GetQtWidgetRect", widget=widget))}
    return r if {"top", "bottom", "left", "right"} <= set(r) else None


def _clicar(x: int, y: int) -> None:
    """Clique SINTÉTICO do Qt em coordenadas de tela (o mouse do editor não se mexe)."""
    _g("ClickAtCoordinates", xPoint=x, yPoint=y, clickButton=1, numClicks=1)


def _sem_marca(titulo: str) -> str:
    """O título de uma bin com alteração não salva vem com "* " na frente (medido: "* ARO VAZIA")."""
    return titulo[2:] if titulo.startswith("* ") else titulo


def _titulo_ativo() -> str:
    m = re.search(r'"winTitle" = "(.*)"', _g("GetActiveWindowTitle"))
    return _sem_marca(m.group(1)) if m else ""


def _mobid_do_objeto(obj: int) -> str | None:
    cru = re.search(r"MOB ([0-9a-f]{64})", _comando(f"MOBID {obj}") or "")
    return para_urn(cru.group(1)) if cru else None


def _janela_da_bin(nome: str) -> int | None:
    """A BinWindow da bin `nome` — ABRE a bin se estiver fechada (`OpenBinUsingName` acha em subpasta)."""
    pw = _objeto(_chamar("MediaComposerApp", "ProjectWindow"), "objectID")
    jan = _objeto(_chamar("ProjectWindow", "OpenBinUsingName", pw, name=nome), "window") if pw else None
    if not jan:
        return None
    m = re.search(r'"title" = "(.*)"', _chamar("AWindow", "GetTitle", jan) or "")
    return jan if m and _sem_marca(m.group(1)) == nome else None


def projeto() -> dict:
    avp = caminho_do_projeto()
    if not avp:
        raise RuntimeError("o Media Composer não tem projeto aberto")
    return {"path": str(avp.parent), "nome": avp.stem}


def salvar() -> bool:
    return bool(item_de_menu("File", "Save All Bins"))


def bin_do_mob(urn: str) -> str | None:
    """O `.avb` onde o mob está VISÍVEL (o `GetBinFromMob` da API) — pelas bins do disco, depois de salvar."""
    avp = caminho_do_projeto()
    if not avp:
        return None
    salvar()
    achado = mobs_nas_bins(avp.parent, [urn]).get(urn)
    return achado["arquivo"] if achado else None


def nome_do_mob(urn: str) -> str | None:
    """O nome do mob pelas bins do DISCO, SEM salvar (leitura: o `GetMobInfo` que o 2021 não tem). O arrasto de um item
    da bin é de algo que o editor está vendo, e a bin já está no disco; um item novo, ainda não salvo, volta `None`."""
    avp = caminho_do_projeto()
    if not avp:
        return None
    achado = mobs_nas_bins(avp.parent, [urn]).get(urn)
    if achado and achado.get("nome"):
        return achado["nome"]
    # ⭐ a sequência recém-importada (ainda não salva) carregada no Record: o "Carregar a sequência aberta" do Conformar
    #   lê o Record e pede o nome em seguida, noutro pedido (medido 2026-12-02: sem isto, "não conhece esse mob")
    try:
        rec = sequencia_no_record()
    except RuntimeError:
        rec = None
    return rec["nome"] if rec and rec["urn"] == urn and rec.get("nome") else None


def mobs_da_bin(bin_nome: str) -> list[dict]:
    """O que a bin `bin_nome` MOSTRA agora, ao vivo: [{nome, urn}] (o `GetListOfBinItems` que o 2021 não tem). Abre a
    bin se estiver fechada. Masters e sequências juntos — quem pede filtra pelo MobID que espera."""
    jan = _janela_da_bin(bin_nome)
    if not jan:
        raise RuntimeError(f"a bin {bin_nome!r} não abriu")
    saida = []
    for i, nome in _visiveis(jan).items():
        urn = _mobid_do_objeto(i)
        if urn:
            saida.append({"nome": nome, "urn": urn})
    return saida


def _stems_no_projeto(nome: str) -> list[Path]:
    avp = caminho_do_projeto()
    return [p for p in avp.parent.rglob("*.avb") if p.stem == nome] if avp else []


def criar_bin(nome: str, subpasta: str = "") -> str:
    """Bin VAZIA gravada pelo pyavb em `<projeto>/<subpasta>/<nome>.avb` e aberta pelo MC (o `CreateBin` da API não
    existe no 2021). ⛔ O MC abre por NOME: outra bin com o mesmo nome em outra pasta seria a aberta — recusa."""
    import random

    import avb

    avp = caminho_do_projeto()
    if not avp:
        raise RuntimeError("o Media Composer não tem projeto aberto")
    destino = (avp.parent / subpasta / f"{nome}.avb") if subpasta else avp.parent / f"{nome}.avb"
    outros = [p for p in _stems_no_projeto(nome) if p.resolve() != destino.resolve()]
    if outros:
        raise RuntimeError(f"já existe outra bin chamada {nome!r} no projeto ({outros[0]}) — o 2021 abre bin pelo nome")
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        f = avb.open()
        try:
            f.content.uid = random.getrandbits(63)
            f.write(str(destino))
        finally:
            f.close()
    if not _janela_da_bin(nome):
        raise RuntimeError(f"o Media Composer não abriu a bin {nome!r}")
    return str(destino)


def abrir_bin(caminho: str) -> bool:
    nome = Path(caminho).stem
    if len(_stems_no_projeto(nome)) > 1:
        raise RuntimeError(f"há mais de uma bin chamada {nome!r} no projeto — o 2021 abre bin pelo nome")
    if not _janela_da_bin(nome):
        raise RuntimeError(f"o Media Composer não abriu a bin {nome!r}")
    return True


def fechar_bin(caminho: str) -> bool:
    """Fecha a bin: salva tudo, põe à frente o contêiner nativo em que ela é a bin ativa do Qt e dá o "Close" (1003).
    ⛔ Nunca o `global.CloseActiveWindow` (fecharia a janela principal com a bin encaixada). ⛔ Não fecha às cegas:
    sem achar o contêiner em que o título do Qt é o da bin, recusa."""
    import time

    from .. import janela as _janela

    nome = Path(caminho).stem
    jan = _janela_da_bin(nome)            # aberta agora se estava fechada: fechar dá no mesmo
    if not jan:
        raise RuntimeError(f"não achei a bin {nome!r} no Media Composer")
    salvar()
    quem_estava = _janela.da_frente()
    try:
        _chamar("AWindow", "SelectAndShow", jan)
        candidatas = [h for h, t, _r in _janela.janelas("AvidMediaComposer.exe") if t.startswith("Bins")]
        principal = _janela.janela_principal("AvidMediaComposer.exe", "Avid Media Composer")
        for h in [*candidatas, *([principal] if principal else [])]:
            if not _janela.focar(h) or _titulo_ativo() != nome:
                continue
            comando(1003)
            time.sleep(0.6)
            if _titulo_ativo() != nome:
                return True
        raise RuntimeError(f"não consegui deixar a bin {nome!r} ativa para fechá-la")
    finally:
        if quem_estava:
            _janela.focar(quem_estava)


def gravar_bin(caminho: str, prazo: float = 30.0) -> dict:
    """Leva ao DISCO uma bin que o MC abriu de um arquivo escrito POR FORA (o Sincronizar, o relink).

    ⛔ MEDIDO (2026-12-01, MC 21.12.10): a bin escrita pelo pyavb e aberta fica LIMPA aos olhos do MC — nem o "Save All
    Bins" nem o "Close" a gravam (a `M06.avb` ficou com 7 KB, sem os masters que o MC só põe ao salvar; o Subclipar
    recusa "ainda não foi salva"). Renomear um item e devolver o nome (`BinWindow.ChangeMobName`) a deixa com `*`, e
    aí o "Save All Bins" grava (7 KB → 158 KB). Devolve `{antes, depois}` em bytes."""
    import os
    import time

    nome = Path(caminho).stem
    jan = _janela_da_bin(nome)
    if not jan:
        raise RuntimeError(f"a bin {nome!r} não abriu")
    antes = os.path.getsize(caminho) if os.path.isfile(caminho) else 0
    itens = _visiveis(jan)
    if itens:
        i, n = next(iter(itens.items()))
        _chamar("BinWindow", "ChangeMobName", jan, mob=i, newName=f"{n} ·")
        _chamar("BinWindow", "ChangeMobName", jan, mob=i, newName=n)
    salvar()
    fim = time.monotonic() + prazo
    depois = antes
    while time.monotonic() < fim:
        time.sleep(0.5)
        depois = os.path.getsize(caminho) if os.path.isfile(caminho) else 0
        if depois != antes:
            time.sleep(0.5)
            break
    return {"antes": antes, "depois": depois}


def _source_browser() -> int | None:
    import time

    from .. import janela as _janela

    def achar() -> int | None:
        return next((h for h, t, _r in _janela.janelas("AvidMediaComposer.exe") if t == "Source Browser"), None)

    h = achar()
    if not h:
        item_de_menu("Tools", "Source Browser")
        for _ in range(20):
            time.sleep(0.3)
            h = achar()
            if h:
                _SB["aberto_por_nos"] = True
                break
    return h


#: o Source Browser foi aberto POR NÓS (o link)? Só esse se fecha no fim — o que o editor abriu fica
_SB: dict = {"aberto_por_nos": False}


def fechar_source_browser() -> bool:
    """Fecha o Source Browser que o link abriu (`WM_CLOSE` na janela dele: some em ~0,3 s, sem diálogo — medido no
    21.12.10, 2026-12-01). O que o editor tinha aberto antes fica. Devolve se fechou."""
    import ctypes
    import time

    from .. import janela as _janela

    if not _SB["aberto_por_nos"]:
        return False
    h = next((h for h, t, _r in _janela.janelas("AvidMediaComposer.exe") if t == "Source Browser"), None)
    _SB["aberto_por_nos"] = False
    if not h:
        return False
    ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)          # WM_CLOSE
    for _ in range(20):
        time.sleep(0.25)
        if not any(t == "Source Browser" for _h, t, _r in _janela.janelas("AvidMediaComposer.exe")):
            return True
    return False


def linkar(caminho: str, bin_nome: str, prazo: float = 60.0) -> dict:
    """AMA-link de UM arquivo na bin `bin_nome` pelo Source Browser — o `LinkFile` do 2021. Devolve `{mob_id, nome}`.

    Nada de coordenada de foto: as posições vêm do MC (`GetQtWidgetRect`), a linha certa é levada ao topo pela busca e
    tudo é conferido antes do Link (o arquivo existe na lista, a 1ª linha está selecionada, a bin de destino é a
    pedida) e depois (o item novo tem o NOME do arquivo). O mouse e o teclado do editor não são usados; o Source
    Browser vem à frente durante o link e o foco volta a quem estava."""
    import time

    from .. import janela as _janela

    arq = Path(caminho)
    if not arq.is_file():
        raise RuntimeError(f"o arquivo não existe: {caminho}")
    jan = _janela_da_bin(bin_nome)
    if not jan:
        raise RuntimeError(f"a bin {bin_nome!r} não abriu")
    # ⛔ as janelas do APP saem da frente durante o link (2026-12-01): a Carta FIXADA no topo cobria a metade direita do
    #    Source Browser, e o clique sintético na 1ª linha caía nela — "a linha não ficou selecionada", 1 offline na C04
    from ..piloto import espaco as _espaco
    with _espaco.tela_livre("CICLO ASSIST  ·  o Media Composer está linkando a mídia  ·  não mexa"):
        return _linkar(arq, bin_nome, jan, prazo)


def _sob_o_ponto_e_do_mc(x: int, y: int) -> bool:
    """A janela de topo sob (x, y) é do Media Composer? O clique sintético do Qt vai a quem estiver por cima."""
    from .. import janela as _janela
    return _janela.exe_da_janela(_janela.raiz_em(x, y) or 0).lower() == "avidmediacomposer.exe"


def _linkar(arq: Path, bin_nome: str, jan: int, prazo: float) -> dict:
    import time

    from .. import janela as _janela

    quem_estava = _janela.da_frente()
    try:
        sb = _source_browser()
        if not sb or not _janela.focar(sb) or "Source Browser" not in _titulo_ativo():
            raise RuntimeError("o Source Browser não ficou à frente")
        _g("SetQtComboBox", widgetHierarchy="BinPopupBox_m_targetBin", selection=bin_nome)
        if f'"text" = "{bin_nome}"' not in _g("GetQtWidgetText", widgetName="BinPopupBox_m_targetBin"):
            raise RuntimeError(f"o Source Browser não aceitou a bin {bin_nome!r} como destino")
        # ⛔ pasta, nunca o arquivo: caminho de arquivo abre um modal ("Please check the path") que trava o canal
        _g("SetSourceWindowPath", navigationPaneId="PathNavigationToolBar_m_pathBreadCrumb", path=str(arq.parent))
        achou = False
        for _ in range(20):
            time.sleep(0.3)
            if "columnText" in _g("GetSourceBrowserWindowColumnText", viewId="TextView_m_textView",
                                  clipName=arq.name, column="Name"):
                achou = True
                break
        if not achou:
            raise RuntimeError(f"o Source Browser não mostrou {arq.name}")
        _g("QtSetText", widgetName="FindLineEdit_m_findEdit", text=arq.name)   # leva o achado à 1ª linha
        time.sleep(0.8)
        cab, lista, botao = (_retangulo(w) for w in ("TextViewHeader_m_header", "TextView_m_textView",
                                                      "QPushButton_m_addToBinBtn"))
        if not (cab and lista and botao):
            raise RuntimeError("não achei a lista ou o botão Link do Source Browser")
        y1 = cab["bottom"] + 11
        bx, by = (botao["left"] + botao["right"]) // 2, (botao["top"] + botao["bottom"]) // 2
        for px, py in (((lista["left"] + lista["right"]) // 2, y1), (bx, by)):
            if not _sob_o_ponto_e_do_mc(px, py):
                raise RuntimeError("outra janela cobre o Source Browser (a lista ou o botão Link) — nada foi linkado")
        _clicar((lista["left"] + lista["right"]) // 2, y1)
        time.sleep(0.4)
        sel = re.search(r'"yPoint" = (-?\d+)', _g("GetSelectedQTreeViewItemCoords", viewId="TextView_m_textView"))
        if not sel or abs(int(sel.group(1)) - y1) > 10:
            raise RuntimeError(f"a linha de {arq.name} não ficou selecionada — nada foi linkado")
        antes = set(_visiveis(jan))
        _clicar(bx, by)
        fim = time.monotonic() + prazo
        novos: dict[int, str] = {}
        while time.monotonic() < fim and not novos:
            time.sleep(0.5)
            novos = {i: n for i, n in _visiveis(jan).items() if i not in antes}
        if not novos:
            raise RuntimeError(f"o Media Composer não linkou {arq.name} no prazo")
        # ⛔ o item novo aparece na bin ANTES de ganhar o nome (medido: nome "" no 1º link de uma bin nova) — esperar
        # o nome antes de julgar, senão um link certo vira "falha" e o master fica órfão na bin
        certo = [i for i, n in novos.items() if n == arq.stem]
        espera = time.monotonic() + 8.0
        while not certo and time.monotonic() < espera and any(not n for n in novos.values()):
            time.sleep(0.4)
            novos = {i: n for i, n in _visiveis(jan).items() if i not in antes}
            certo = [i for i, n in novos.items() if n == arq.stem]
        if not certo:
            raise RuntimeError(f"o link trouxe {', '.join(novos.values())}, não {arq.stem} — confira a bin {bin_nome!r}")
        urn = _mobid_do_objeto(certo[0])
        if not urn:
            raise RuntimeError(f"linkado, mas sem MobID: {arq.stem}")
        return {"mob_id": urn, "nome": arq.stem}
    finally:
        if quem_estava:
            _janela.focar(quem_estava)


def carregar_no_record(urn: str, bin_nome: str) -> bool:
    """A sequência `urn` (da bin `bin_nome`) no monitor Record: `ComposerWindow.GetRecMon` → `MonPane.SetComposition`."""
    jan = _janela_da_bin(bin_nome)
    alvo = next((i for i in (_visiveis(jan) if jan else {}) if _mobid_do_objeto(i) == urn), None)
    if not alvo:
        raise RuntimeError(f"a sequência não está visível na bin {bin_nome!r}")
    cw = _objeto(_chamar("MediaComposerApp", "ComposerWindow"), "objectID")
    rec = _objeto(_chamar("ComposerWindow", "GetRecMon", cw), "objectID") if cw else None
    if not rec:
        raise RuntimeError("não achei o monitor Record")
    return '"ok" = 1' in (_comando(f"CALL MonPane SetComposition {rec} mob={alvo}") or "")


def sequencia_no_record() -> dict | None:
    """O que está no monitor RECORD — `{urn, nome}` —, ou None com ele vazio: `ComposerWindow.GetRecMon` →
    `MonPane.GetMob` (1 ms, MC 21.12.10, 2026-12-02). É o `GetViewerMobs` que o 2021 não tem: o botão "Carregar a
    sequência aberta" do Conformar. O nome vem do objeto (`AComponent.GetName`), não das bins do disco — uma sequência
    recém-importada ainda não está salva em bin nenhuma."""
    cw = _objeto(_chamar("MediaComposerApp", "ComposerWindow"), "objectID")
    rec = _objeto(_chamar("ComposerWindow", "GetRecMon", cw), "objectID") if cw else None
    if not rec:
        raise RuntimeError("não achei o monitor Record")
    mob = _objeto(_chamar("MonPane", "GetMob", rec), "mob")
    if not mob:
        return None
    urn = _mobid_do_objeto(mob)
    if not urn:
        return None
    m = re.search(r'"name" = "(.*)"', _chamar("AComponent", "GetName", mob) or "")
    return {"urn": urn, "nome": m.group(1) if m else ""}


#: a lista FECHADA do que o núcleo executa a pedido de um módulo (`/nucleo/avid/aro/fazer`)
_OPERACOES = {
    "versao": lambda: versao_do_mc(), "projeto": projeto, "salvar": salvar, "comando": comando,
    "bin_do_mob": bin_do_mob, "nome_do_mob": nome_do_mob, "criar_bin": criar_bin, "abrir_bin": abrir_bin, "fechar_bin": fechar_bin,
    "linkar": linkar, "carregar_no_record": carregar_no_record, "importar": importar, "gravar_bin": gravar_bin,
    "mobs_da_bin": mobs_da_bin, "fechar_source_browser": fechar_source_browser,
    "sequencia_no_record": sequencia_no_record,
}


def fazer(op: str, args: dict | None = None) -> object:
    """Executa uma operação da lista fechada. Levanta `ValueError` (op desconhecida/argumento errado) ou
    `RuntimeError` (o MC recusou/não fez)."""
    fn = _OPERACOES.get(op)
    if fn is None:
        raise ValueError(f"operação desconhecida: {op!r}")
    if not _SO_WINDOWS:
        raise RuntimeError("o canal ARO por dentro é só no Windows (MC 2021)")
    if not garantir():
        raise RuntimeError("o canal interno do Media Composer (ARO) não está ligado")
    try:
        return fn(**(args or {}))
    except TypeError as e:
        raise ValueError(f"argumentos inválidos para {op}: {e}") from None
