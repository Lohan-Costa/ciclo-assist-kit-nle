"""O ARO do Media Composer no Windows: injetar a ciclo_aro.dll no MC aberto e conversar com ela (laboratório).

    py aro_win.py injetar [caminho.dll]      # LoadLibraryW por CreateRemoteThread (mesmo usuário, sem administrador)
    py aro_win.py ping
    py aro_win.py "CALL * GetProjectName 0"   # qualquer linha do protocolo (ver ciclo_aro.c)

A DLL, injetada, desvia o LoadLibraryW do exe para si mesma e chama o MC_AROstart(12345) na thread principal (só no
build medido, 21.12.10.56256, com o prólogo conferido). O MC então a "carrega" como a AvidRemoteObjects364.dll que a
Avid não distribui e registra nela as ~740 funções do ARO.
"""
from __future__ import annotations

import ctypes
import os
import socket
import sys
from ctypes import wintypes

PORTA = 17890
DLL_PADRAO = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CicloAssist-build", "aro", "ciclo_aro.dll")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = wintypes.HANDLE
k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualAllocEx.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD)
k32.WriteProcessMemory.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                   ctypes.POINTER(ctypes.c_size_t))
k32.GetModuleHandleW.restype = wintypes.HMODULE
k32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
k32.GetProcAddress.restype = ctypes.c_void_p
k32.GetProcAddress.argtypes = (wintypes.HMODULE, ctypes.c_char_p)
k32.CreateRemoteThread.restype = wintypes.HANDLE
k32.CreateRemoteThread.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                                   ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
k32.GetExitCodeThread.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
k32.CloseHandle.argtypes = (wintypes.HANDLE,)


def pid_do_mc() -> int | None:
    import subprocess
    saida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq AvidMediaComposer.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, text=True).stdout
    for linha in saida.splitlines():
        partes = [p.strip('"') for p in linha.split('","')]
        if len(partes) > 1 and partes[0].lower() == "avidmediacomposer.exe":
            return int(partes[1])
    return None


def injetar(dll: str = DLL_PADRAO) -> int:
    dll = os.path.abspath(dll)
    if not os.path.isfile(dll):
        raise SystemExit(f"DLL não encontrada: {dll}")
    pid = pid_do_mc()
    if not pid:
        raise SystemExit("o Media Composer não está aberto")
    PROCESS_ALL = 0x1F0FFF
    h = k32.OpenProcess(PROCESS_ALL, False, pid)
    if not h:
        raise SystemExit(f"OpenProcess falhou: {ctypes.get_last_error()}")
    try:
        dados = (dll + "\0").encode("utf-16-le")
        mem = k32.VirtualAllocEx(h, None, len(dados), 0x3000, 0x04)
        escrito = ctypes.c_size_t(0)
        if not k32.WriteProcessMemory(h, mem, dados, len(dados), ctypes.byref(escrito)):
            raise SystemExit(f"WriteProcessMemory falhou: {ctypes.get_last_error()}")
        loadlib = k32.GetProcAddress(k32.GetModuleHandleW("kernel32.dll"), b"LoadLibraryW")
        tid = wintypes.DWORD(0)
        th = k32.CreateRemoteThread(h, None, 0, loadlib, mem, 0, ctypes.byref(tid))
        if not th:
            raise SystemExit(f"CreateRemoteThread falhou: {ctypes.get_last_error()}")
        k32.WaitForSingleObject(th, 15000)
        cod = wintypes.DWORD(0)
        k32.GetExitCodeThread(th, ctypes.byref(cod))
        k32.CloseHandle(th)
        print(f"injetada no pid {pid}: LoadLibraryW -> {cod.value:#x} (os 32 bits de baixo do HMODULE; 0 = falhou)")
        return pid
    finally:
        k32.CloseHandle(h)


def falar(linha: str, prazo: float = 30.0) -> str:
    with socket.create_connection(("127.0.0.1", PORTA), timeout=prazo) as s:
        s.sendall((linha.strip() + "\n").encode("utf-8"))
        partes = []
        while True:
            b = s.recv(65536)
            if not b:
                break
            partes.append(b)
            if b"END\n" in b"".join(partes)[-8:]:
                break
    return b"".join(partes).decode("utf-8", "replace")


def _objs(resp: str, rotulo: str) -> list[int]:
    import re
    return [int(x) for x in re.findall(rf'OUT\[12\] obj "{rotulo}" = (\d+)', resp)]


def _urn(cru: str) -> str:
    """O MobID cru do MC (32 bytes) está na ordem interna = `bytes_le` do pyavb (medido no Mac 25.12 e no Win 21.12)."""
    from avb.mobid import MobID
    return str(MobID(bytes_le=bytes.fromhex(cru)))


def ler_selecao() -> dict:
    """A seleção da timeline do MC 2021, por dentro: a sequência e o master de cada segmento selecionado.

    MediaComposerApp.TimelineWindow -> SEL (direto, 1-based) -> LINKS por componente (desce em efeito e collapse) ->
    GetParent até o grupo de trilhas de tipo 0 (a sequência) -> MOBID. Conferido contra o .avb (pyavb) em 2026-11-30."""
    import re
    tl = _objs(falar("CALL MediaComposerApp TimelineWindow 0"), "objectID")
    if not tl:
        return {"erro": "sem janela de timeline"}
    sel = falar(f"SEL {tl[0]}")
    n = int(re.search(r"NUMSEL (-?\d+)", sel).group(1)) if "NUMSEL" in sel else -1
    comps = [int(c) for i, c in re.findall(r"COMP (\d+) (\d+)", sel) if int(c)]
    comps = list(dict.fromkeys(comps))  # com 1 selecionado, i=0 e i=1 devolvem o mesmo (Mac e Win)
    masters, segmentos, seq = [], [], None
    for c in comps:
        mobs = re.findall(r"MOB ([0-9a-f]{64})", falar(f"LINKS {c}"))
        tipo = re.search(r'OUT\[13\] \([^,]+, (\d+), "type"', falar(f"CALL AComponent GetType {c}"))
        segmentos.append({"componente": c, "tipo": int(tipo.group(1)) if tipo else None,
                          "masters": [_urn(m) for m in mobs]})
        for m in mobs:
            if _urn(m) not in masters:
                masters.append(_urn(m))
        if seq is None:  # sobe até a sequência: grupo de trilhas de tipo 0
            atual = c
            for _ in range(12):
                pai = _objs(falar(f"CALL AComponent GetParent {atual}"), "parent")
                if not pai:
                    break
                atual = pai[0]
                tg = re.search(r"OUT\[1\] bool \S+ = (\d)", falar(f"CALL AComponent IsTrackGroup {atual}"))
                tp = re.search(r'OUT\[13\] \([^,]+, (\d+), "type"', falar(f"CALL AComponent GetType {atual}"))
                if tg and tg.group(1) == "1" and tp and tp.group(1) == "0":
                    cru = re.search(r"MOB ([0-9a-f]{64})", falar(f"MOBID {atual}"))
                    nome = re.search(r'"name" = "(.*)"', falar(f"CALL AComponent GetName {atual}"))
                    seq = {"nome": nome.group(1) if nome else "", "mob_id": _urn(cru.group(1)) if cru else None}
                    break
    return {"numsel": n, "sequencia": seq, "masters": masters, "segmentos": segmentos}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    if sys.argv[1] == "injetar":
        injetar(sys.argv[2] if len(sys.argv) > 2 else DLL_PADRAO)
    elif sys.argv[1] == "selecao":
        import json, time
        t = time.time()
        r = ler_selecao()
        r["segundos"] = round(time.time() - t, 2)
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif sys.argv[1] == "ping":
        print(falar("PING"))
    else:
        print(falar(" ".join(sys.argv[1:])))
