"""O `MediaComposer2021` (`avid/mc2021.py`) — o MC 2021 com a cara do `MediaComposer`, sem Media Composer.

O relink pede pelo nome do RPC (`Acoes`) e pelos métodos (`abrir_bin`, `fechar_bin`…); aqui trocamos o fio até o
núcleo (`_fazer`) por um gravador e conferimos que cada pedido vira a operação certa do ARO, com os argumentos certos,
e que o MobID vai e volta entre a forma da API e a URN do pyavb. Medido de ponta a ponta no MC 21.12.10 em
2026-12-01 (BL01: 4 de 4 masters online, 18,6 s). Banco: `plugins/avid-panel-sdk/aro-windows.md`.

Rodar:  python tests/test_mc2021.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "plugins" / "media-composer" / "servico"), str(RAIZ / "motor")]

from avid.acoes import Acoes  # noqa: E402
from avid.mc2021 import MediaComposer2021, para_api, para_urn  # noqa: E402
from avid.mcapi import McApiError, McApiNaoImplementado  # noqa: E402

URN = "urn:smpte:umid:060a2b34.01010105.01010f10.13000000.07b30e5e.13758306.b21a04bf.1b65d319"
API = "060a2b340101010501010f1013-000000-07b30e5e13758306-b21a04bf1b65-d319"


def main() -> int:
    falhas: list[str] = []
    casos = 0

    def ok(rotulo, obtido, esperado):
        nonlocal casos
        casos += 1
        certo = obtido == esperado
        print(f"  {'ok  ' if certo else 'FALHA'} {rotulo:<60} -> {obtido!r}")
        if not certo:
            falhas.append(f"{rotulo}: veio {obtido!r}, esperava {esperado!r}")

    ok("URN -> API (os mesmos 64 dígitos, agrupados 26-6-16-12-4)", para_api(URN), API)
    ok("API -> URN (ida e volta)", para_urn(API), URN)
    ok("URN fica URN", para_urn(URN), URN)

    mc = MediaComposer2021()
    pedidos: list[tuple] = []
    respostas = {"versao": [21, 12], "projeto": {"path": r"D:\P\LAB", "nome": "LAB"},
                 "linkar": {"mob_id": URN, "nome": "A001"}}

    def fazer(op, **args):
        pedidos.append((op, args))
        if op == "fechar_bin" and args["caminho"].endswith("ERRO.avb"):
            raise McApiError("não consegui deixar a bin 'ERRO' ativa para fechá-la")
        return respostas.get(op, True)

    mc._fazer = fazer
    with mc as m:
        ok("vivo pelo núcleo", m.esta_vivo(), True)
        ok("projeto: a pasta", m.projeto()["path"], r"D:\P\LAB")
        ok("tem MakeViewerActive (o relink põe no Record)", m.tem("MakeViewerActive"), True)
        ok("não tem ExportFile (export para extrair timeline é vetado)", m.tem("ExportFile"), False)

        a = Acoes(m)
        a.criar_bin("REL_MIDIAS", "REL")
        ok("CreateBin -> criar_bin(nome, subpasta)", pedidos[-1], ("criar_bin", {"nome": "REL_MIDIAS", "subpasta": "REL"}))
        novo = a.link_file(r"D:\O\A001.mov", "REL/REL_MIDIAS.avb")
        ok("LinkFile -> linkar na bin pelo NOME (o destino vem relativo)", pedidos[-1],
           ("linkar", {"caminho": r"D:\O\A001.mov", "bin_nome": "REL_MIDIAS"}))
        ok("LinkFile devolve o MobID na forma da API", novo, API)
        a.salvar()
        ok("Save (1004) -> Save All Bins", pedidos[-1], ("salvar", {}))
        a.comando(6251)
        ok("outro DoCommand -> o comando pelo número", pedidos[-1], ("comando", {"id_do_comando": 6251}))

        m.abrir_bin(r"D:\P\LAB\REL\REL_SEQ.avb")
        m.carregar_no_monitor([API], "Record")
        ok("Record: a URN e a última bin aberta", pedidos[-1], ("carregar_no_record", {"urn": URN, "bin_nome": "REL_SEQ"}))
        try:
            m.carregar_no_monitor([API], "Source")
            ok("Source não existe por aqui", "passou", "McApiNaoImplementado")
        except McApiNaoImplementado:
            ok("Source não existe por aqui", "McApiNaoImplementado", "McApiNaoImplementado")
        try:
            m._chamar("ExportFile", mob_id=API)
            ok("RPC fora da lista levanta", "passou", "McApiNaoImplementado")
        except McApiNaoImplementado as e:
            ok("RPC fora da lista levanta, com o nome", "ExportFile" in str(e), True)
        try:
            m.fechar_bin(r"D:\P\LAB\ERRO.avb")
            ok("fechar que falha não é engolido", "passou", "McApiError")
        except McApiError:
            ok("fechar que falha não é engolido", "McApiError", "McApiError")
        respostas["bin_do_mob"] = r"D:\P\LAB\BIN.avb"
        ok("bin_do_mob pela URN", (m.bin_do_mob(API), pedidos[-1][1]), (r"D:\P\LAB\BIN.avb", {"urn": URN}))

    print(f"\n{casos - len(falhas)}/{casos} casos")
    for f in falhas:
        print(f"  ✗ {f}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
