"""A mídia GERENCIADA (OP-Atom do Avid MediaFiles) vai pelo master que o MC conhece, não pelo LinkFile.

Rodar:

    .venv/bin/python tests/test_gerenciados.py        (Windows: .venv-win/Scripts/python)

`prproj_avid.gerenciados`: só entra o arquivo que o ÍNDICE da pasta (`msmFMID.pmr`) lista sob o MESMO master que a
Carta guardou — o resto segue pelo link (2026-11-27, PRODA_CORTE pela Carta: o LinkFile recusava a OP-Atom do MC).
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "plugins" / "media-composer" / "servico"), str(RAIZ / "motor"), str(RAIZ)]

import prproj_avid  # noqa: E402
from media import pmr  # noqa: E402

casos, falhas = 0, []


def ok(nome, obtido, esperado):
    global casos
    casos += 1
    passou = obtido == esperado
    print(f"  {'✓' if passou else '✗'} {nome}" + ("" if passou else f": {obtido!r} ≠ {esperado!r}"))
    if not passou:
        falhas.append(nome)


M = "060a2b34.01010105.01010f10.13000000.7384e69e.61c65b89.05693d00.00000001"
OUTRO = "060a2b34.01010105.01010f10.13000000.00000000.00000000.00000000.00000002"


class _Item:
    def __init__(self, mob_id):
        self.mob_id = mob_id


class _MC:
    """O MC falso: o `CreateClips` só cria o master pela pasta `/m/2` (a OUTRA cópia) — como o 24.6 Windows com a
    PRAIA, o 47 SFX-LAB e o 29 SFX-AMBIENTE (2026-11-30)."""
    def __init__(self, ok_na_pasta):
        self.bin, self.ok, self.chamadas = [], ok_na_pasta, []

    def _chamar(self, metodo, _timeout=0, **campos):
        self.chamadas.append((campos["media_folder_path"], tuple(campos["media_file_path"])))
        if campos["media_folder_path"] == self.ok:
            self.bin.append(_Item("urn:smpte:umid:" + M))

    def itens_da_bin(self, destino, flags):
        return list(self.bin)

    def tem(self, metodo):          # os MCs com a API (o 2021 não tem: `_criar_clipes`, 2026-12-01)
        return True


def outras_copias():
    import os
    from types import SimpleNamespace
    prproj_avid.time.sleep = lambda s: None
    os.path.isfile = lambda caminho: True
    copias = {"urn:smpte:umid:" + M: ["/m/1/A01.mxf", "/m/1/A02.mxf", "/m/2/X01.mxf", "/m/2/X02.mxf"]}
    pmr.raizes_de_midia = lambda: ["/m"]
    pmr.indice_de = lambda raizes: SimpleNamespace(por_master=copias)
    mc = _MC("/m/2")
    mapa, voltam, sobram = prproj_avid.trazer_gerenciados(mc, {"/m/1/A01.mxf": M.replace(".", "")}, "B/B_MIDIAS.avb",
                                                          lambda *a: None)
    ok("o master que não veio pela cópia pedida vem pela OUTRA", sorted(mapa), ["/m/1/A01.mxf"])
    ok("nada volta para o LinkFile", voltam, [])
    ok("a outra cópia é pedida com TODOS os arquivos dela na pasta", mc.chamadas[-1], ("/m/2", ("X01.mxf", "X02.mxf")))
    mc = _MC("/m/1")                                          # a outra cópia na MESMA pasta (o 29 SFX-AMBIENTE)
    mc._chamar = (lambda orig: lambda metodo, _timeout=0, **c: orig(metodo, **c) if "A02.mxf" in c["media_file_path"]
                  else mc.chamadas.append((c["media_folder_path"], tuple(c["media_file_path"]))))(mc._chamar)
    mapa, voltam, _ = prproj_avid.trazer_gerenciados(mc, {"/m/1/A01.mxf": M.replace(".", "")}, "B/B_MIDIAS.avb",
                                                     lambda *a: None)
    ok("a outra cópia na MESMA pasta também é tentada", (sorted(mapa), voltam), (["/m/1/A01.mxf"], []))
    mc = _MC("/nenhuma")
    mapa, voltam, _ = prproj_avid.trazer_gerenciados(mc, {"/m/1/A01.mxf": M.replace(".", "")}, "B/B_MIDIAS.avb",
                                                     lambda *a: None)
    ok("sem cópia que sirva, volta para o link (como antes)", (mapa, voltam), ({}, ["/m/1/A01.mxf"]))


def main() -> int:
    pmr.ler_registros = lambda caminho: [("A01.mxf", "x", "urn:smpte:umid:" + M), ("B01.mxf", "x", "urn:smpte:umid:" + OUTRO)]
    # fora do índice: o master lido do PRÓPRIO arquivo (o `.pmr` fica para trás) — só o E01 tem o master certo
    pmr._ler_do_arquivo = lambda caminho: (("urn:smpte:umid:" + M) if caminho.name == "E01.mxf" else None, None)
    seg = lambda arq, urn: {"mob_id": arq, "master_gerenciado": urn}
    plano = {"segmentos": [seg("/m/1/A01.mxf", M.replace(".", "")),          # a Carta guarda sem pontos
                           seg("/m/1/A01.mxf", M.replace(".", "")),          # o mesmo arquivo, outro plano
                           seg("/m/1/B01.mxf", M.replace(".", "")),          # o índice diz OUTRO master: link
                           seg("/m/1/C01.mxf", M.replace(".", "")),          # fora do índice: link
                           seg("/m/1/E01.mxf", M.replace(".", "")),          # fora do índice, o ARQUIVO diz o master
                           {"mob_id": "/m/1/D01.mxf"},                       # sem master da Carta: link
                           seg("offline:/m/1/A01.mxf", M)]}                  # offline nunca
    g = prproj_avid.gerenciados(plano)
    ok("o que o índice (ou o próprio arquivo) diz ser do MESMO master", sorted(g), ["/m/1/A01.mxf", "/m/1/E01.mxf"])
    ok("a URN como a Carta a guardou", g["/m/1/A01.mxf"], M.replace(".", ""))
    ok("a URN com ou sem pontos é a mesma", prproj_avid._hex_da_urn("urn:smpte:umid:" + M), M.replace(".", ""))
    outras_copias()
    print(f"{casos - len(falhas)}/{casos} casos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
