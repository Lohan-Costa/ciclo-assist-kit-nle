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
    ok("houve link: sair do with fecha o Source Browser que o link abriu", pedidos[-1][0], "fechar_source_browser")

    # sem link, sair do with não pede nada (o Source Browser do editor fica)
    mc2 = MediaComposer2021()
    p2: list = []
    mc2._fazer = lambda op, **a: p2.append(op) or respostas.get(op, True)
    with mc2:
        mc2.abrir_bin(r"D:\P\LAB\X.avb")
    ok("sem link: nada de fechar o Source Browser", "fechar_source_browser" in p2, False)

    # a lista da bin ao vivo (o `mobs_da_bin` do núcleo) e o importar
    mc3 = MediaComposer2021()
    p3: list = []

    def fazer3(op, **a):
        p3.append((op, a))
        return {"mobs_da_bin": [{"nome": "A001", "urn": URN}], "importar": {"ok": True, "novos": ["A001"]}}.get(op)

    mc3._fazer = fazer3
    itens = mc3.itens_da_bin("PASTA/BIN_MIDIAS.avb")
    ok("itens_da_bin: nome e MobID na forma da API", [(i.name, i.mob_id) for i in itens], [("A001", API)])
    ok("itens_da_bin: pela bin (o stem)", p3[-1], ("mobs_da_bin", {"bin_nome": "BIN_MIDIAS"}))
    mc3.importar([r"C:\tmp\masters.aaf"], "PASTA/BIN_MIDIAS.avb", prazo=180.0)
    ok("importar: o AAF na bin pelo nome", p3[-1], ("importar", {"caminhos": [r"C:\tmp\masters.aaf"],
                                                                "bin_nome": "BIN_MIDIAS", "prazo": 180.0}))
    mc3._fazer = lambda op, **a: {"ok": False, "erro": "a bin não ficou com o foco"}
    try:
        mc3.importar(["x.aaf"], "B.avb")
        ok("importar recusado levanta", "passou", "McApiError")
    except McApiError as e:
        ok("importar recusado levanta, com o motivo", "foco" in str(e), True)

    # "Carregar a sequência aberta" (2026-12-02): o Record lido por dentro, e o nome junto (a sequência recém-importada
    # ainda não está em bin salva: sem isto, "o Media Composer não conhece esse mob")
    mc4 = MediaComposer2021()
    mc4._fazer = lambda op, **a: ({"urn": URN, "nome": "BL01 CORTE"} if op == "sequencia_no_record"
                                  else (_ for _ in ()).throw(AssertionError(f"não devia pedir {op}")))
    rec = mc4.sequencia_no_record()
    ok("Record: o MobID na forma da API", rec["mob_id"], API)
    ok("Record: o nome sem ir às bins do disco", mc4.colunas_do_master(API), {"Name": "BL01 CORTE"})
    mc4._fazer = lambda op, **a: None
    ok("Record vazio = None", mc4.sequencia_no_record(), None)

    print(f"\n{casos - len(falhas)}/{casos} casos")
    for f in falhas:
        print(f"  ✗ {f}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
