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


def main() -> int:
    pmr.ler_registros = lambda caminho: [("A01.mxf", "x", "urn:smpte:umid:" + M), ("B01.mxf", "x", "urn:smpte:umid:" + OUTRO)]
    seg = lambda arq, urn: {"mob_id": arq, "master_gerenciado": urn}
    plano = {"segmentos": [seg("/m/1/A01.mxf", M.replace(".", "")),          # a Carta guarda sem pontos
                           seg("/m/1/A01.mxf", M.replace(".", "")),          # o mesmo arquivo, outro plano
                           seg("/m/1/B01.mxf", M.replace(".", "")),          # o índice diz OUTRO master: link
                           seg("/m/1/C01.mxf", M.replace(".", "")),          # fora do índice: link
                           {"mob_id": "/m/1/D01.mxf"},                       # sem master da Carta: link
                           seg("offline:/m/1/A01.mxf", M)]}                  # offline nunca
    g = prproj_avid.gerenciados(plano)
    ok("só o arquivo que o índice lista sob o MESMO master", sorted(g), ["/m/1/A01.mxf"])
    ok("a URN como a Carta a guardou", g["/m/1/A01.mxf"], M.replace(".", ""))
    ok("a URN com ou sem pontos é a mesma", prproj_avid._hex_da_urn("urn:smpte:umid:" + M), M.replace(".", ""))
    print(f"{casos - len(falhas)}/{casos} casos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
